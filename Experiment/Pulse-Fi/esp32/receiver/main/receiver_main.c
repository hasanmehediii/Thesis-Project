/* Original CSI acquisition firmware. Processing is deferred to the laptop. */
#include <fcntl.h>
#include <inttypes.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "esp_err.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_random.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "lwip/sockets.h"
#include "nvs_flash.h"
#include "pulsefi_config.h"

#define IP_READY BIT0
typedef struct {
    uint32_t sequence;
    int64_t time_us;
    uint32_t hardware_time;
    uint8_t mac[6];
    int channel, secondary, bandwidth, sig_mode, mcs, stbc, rssi, noise, frame_type;
    bool first_invalid;
    uint16_t length;
    int8_t bytes[PULSEFI_MAX_CSI_BYTES];
} csi_record_t;

static QueueHandle_t records;
static EventGroupHandle_t network_events;
static portMUX_TYPE peer_lock = portMUX_INITIALIZER_UNLOCKED;
static bool peer_ready;
static uint8_t peer_mac[6];
static uint32_t boot_id;
static _Atomic uint32_t callbacks_seen, source_rejects, eligible, oversized;
static _Atomic uint32_t enqueued, queue_drops, written, reconnects, udp_received;

static void on_csi(void *unused, wifi_csi_info_t *info)
{
    (void)unused;
    const int64_t time_us = esp_timer_get_time();
    atomic_fetch_add(&callbacks_seen, 1);
    if (info == NULL || info->buf == NULL) return;
    bool accepted;
    portENTER_CRITICAL(&peer_lock);
    accepted = peer_ready && memcmp(info->mac, peer_mac, 6) == 0;
    portEXIT_CRITICAL(&peer_lock);
    if (!accepted) {
        atomic_fetch_add(&source_rejects, 1);
        return;
    }
    const uint32_t sequence = atomic_fetch_add(&eligible, 1);
    if (info->len == 0 || info->len > PULSEFI_MAX_CSI_BYTES || info->len % 2) {
        atomic_fetch_add(&oversized, 1);
        return;
    }
    csi_record_t record = {
        .sequence = sequence, .time_us = time_us,
        .hardware_time = info->rx_ctrl.timestamp,
        .channel = info->rx_ctrl.channel, .secondary = info->rx_ctrl.secondary_channel,
        .bandwidth = info->rx_ctrl.cwb ? 40 : 20,
        .sig_mode = info->rx_ctrl.sig_mode, .mcs = info->rx_ctrl.mcs,
        .stbc = info->rx_ctrl.stbc, .rssi = info->rx_ctrl.rssi,
        .noise = info->rx_ctrl.noise_floor,
        .frame_type = info->hdr ? (info->hdr[0] >> 2) & 3 : -1,
        .first_invalid = info->first_word_invalid, .length = info->len,
    };
    memcpy(record.mac, info->mac, 6);
    memcpy(record.bytes, info->buf, info->len);
    if (xQueueSend(records, &record, 0) == pdTRUE) atomic_fetch_add(&enqueued, 1);
    else atomic_fetch_add(&queue_drops, 1);
}

static void write_serial(void *unused)
{
    (void)unused;
    const char hex[] = "0123456789abcdef";
    int64_t last_report = 0;
    while (1) {
        csi_record_t record;
        if (xQueueReceive(records, &record, pdMS_TO_TICKS(100)) == pdTRUE) {
            char line[1024];
            int used = snprintf(line, sizeof(line),
                "CSI_V1,%08" PRIx32 ",%" PRIu32 ",%" PRId64 ",%" PRIu32
                ",%02x:%02x:%02x:%02x:%02x:%02x,%d,%d,%d,%d,%d,%d,%d,%d,%u,%d,%d,",
                boot_id, record.sequence, record.time_us, record.hardware_time,
                record.mac[0], record.mac[1], record.mac[2], record.mac[3],
                record.mac[4], record.mac[5], record.channel, record.secondary,
                record.bandwidth, record.sig_mode, record.mcs, record.stbc,
                record.rssi, record.noise, (unsigned)record.length,
                record.first_invalid ? 1 : 0, record.frame_type);
            if (used < 0 || used + 2 * record.length + 2 > sizeof(line)) abort();
            for (unsigned i = 0; i < record.length; ++i) {
                const uint8_t value = (uint8_t)record.bytes[i];
                line[used++] = hex[value >> 4];
                line[used++] = hex[value & 15];
            }
            line[used++] = '\n';
            fwrite(line, 1, used, stdout);
            fflush(stdout);
            atomic_fetch_add(&written, 1);
        }
        const int64_t now = esp_timer_get_time();
        if (now - last_report >= 1000000) {
            printf("STATS_V1 {\"boot_id\":\"%08" PRIx32 "\",\"device_time_us\":%" PRId64
                ",\"callbacks_seen\":%" PRIu32 ",\"source_rejects\":%" PRIu32
                ",\"eligible\":%" PRIu32 ",\"oversized\":%" PRIu32
                ",\"enqueued\":%" PRIu32 ",\"queue_drops\":%" PRIu32
                ",\"written\":%" PRIu32 ",\"udp_received\":%" PRIu32
                ",\"reconnects\":%" PRIu32 "}\n",
                boot_id, now, atomic_load(&callbacks_seen), atomic_load(&source_rejects),
                atomic_load(&eligible), atomic_load(&oversized), atomic_load(&enqueued),
                atomic_load(&queue_drops), atomic_load(&written), atomic_load(&udp_received),
                atomic_load(&reconnects));
            fflush(stdout);
            last_report = now;
        }
    }
}

static void on_network(void *unused, esp_event_base_t base, int32_t event, void *data)
{
    (void)unused;
    if (base == WIFI_EVENT && event == WIFI_EVENT_STA_START) {
        ESP_ERROR_CHECK(esp_wifi_connect());
    } else if (base == WIFI_EVENT && event == WIFI_EVENT_STA_CONNECTED) {
        const wifi_event_sta_connected_t *connection = data;
        portENTER_CRITICAL(&peer_lock);
        memcpy(peer_mac, connection->bssid, 6);
        peer_ready = true;
        portEXIT_CRITICAL(&peer_lock);
    } else if (base == WIFI_EVENT && event == WIFI_EVENT_STA_DISCONNECTED) {
        xEventGroupClearBits(network_events, IP_READY);
        portENTER_CRITICAL(&peer_lock);
        peer_ready = false;
        portEXIT_CRITICAL(&peer_lock);
        atomic_fetch_add(&reconnects, 1);
        ESP_ERROR_CHECK(esp_wifi_connect());
    } else if (base == IP_EVENT && event == IP_EVENT_STA_GOT_IP) {
        xEventGroupSetBits(network_events, IP_READY);
    }
}

static void receive_probes(void *unused)
{
    (void)unused;
    while (1) {
        xEventGroupWaitBits(network_events, IP_READY, pdFALSE, pdTRUE, portMAX_DELAY);
        esp_netif_ip_info_t ip;
        ESP_ERROR_CHECK(esp_netif_get_ip_info(esp_netif_get_handle_from_ifkey("WIFI_STA_DEF"), &ip));
        const int fd = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
        if (fd < 0) { vTaskDelay(pdMS_TO_TICKS(1000)); continue; }
        const struct timeval timeout = {.tv_sec = 0, .tv_usec = 200000};
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout));
        const struct sockaddr_in local = {
            .sin_family = AF_INET, .sin_port = htons(PULSEFI_UDP_PORT),
            .sin_addr.s_addr = htonl(INADDR_ANY),
        };
        if (bind(fd, (const struct sockaddr *)&local, sizeof(local)) < 0) {
            close(fd); vTaskDelay(pdMS_TO_TICKS(1000)); continue;
        }
        const struct sockaddr_in sender = {
            .sin_family = AF_INET, .sin_port = htons(PULSEFI_UDP_PORT),
            .sin_addr.s_addr = ip.gw.addr,
        };
        int64_t last_hello = -10000000;
        while (xEventGroupGetBits(network_events) & IP_READY) {
            const int64_t now = esp_timer_get_time();
            if (now - last_hello >= 1000000) {
                sendto(fd, PULSEFI_HELLO, strlen(PULSEFI_HELLO), 0,
                       (const struct sockaddr *)&sender, sizeof(sender));
                last_hello = now;
            }
            char payload[96];
            struct sockaddr_in source;
            socklen_t address_len = sizeof(source);
            const int count = recvfrom(fd, payload, sizeof(payload), 0,
                                      (struct sockaddr *)&source, &address_len);
            const char prefix[] = "PULSEFI_PROBE_V1,";
            if (count >= sizeof(prefix) - 1 && source.sin_addr.s_addr == sender.sin_addr.s_addr
                && source.sin_port == sender.sin_port
                && memcmp(payload, prefix, sizeof(prefix) - 1) == 0) {
                atomic_fetch_add(&udp_received, 1);
            }
        }
        close(fd);
    }
}

void app_main(void)
{
    boot_id = esp_random();
    records = xQueueCreate(PULSEFI_QUEUE_LENGTH, sizeof(csi_record_t));
    network_events = xEventGroupCreate();
    ESP_ERROR_CHECK(records && network_events ? ESP_OK : ESP_ERR_NO_MEM);
    printf("BOOT_V1 {\"role\":\"receiver\",\"boot_id\":\"%08" PRIx32
        "\",\"firmware\":\"%s\",\"sdk\":\"%s\",\"baud\":921600,"
        "\"ltf\":\"lltf_only\",\"target_probe_rate_hz\":80}\n",
        boot_id, PULSEFI_VERSION, esp_get_idf_version());
    ESP_ERROR_CHECK(nvs_flash_init());
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    ESP_ERROR_CHECK(esp_netif_create_default_wifi_sta() ? ESP_OK : ESP_FAIL);
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_network, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_network, NULL));
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    wifi_config_t config = {0};
    memcpy(config.sta.ssid, PULSEFI_SSID, sizeof(PULSEFI_SSID));
    memcpy(config.sta.password, PULSEFI_PASSWORD, sizeof(PULSEFI_PASSWORD));
    config.sta.channel = PULSEFI_CHANNEL;
    config.sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &config));
    ESP_ERROR_CHECK(esp_wifi_set_protocol(WIFI_IF_STA, PULSEFI_WIFI_PROTOCOLS));
    ESP_ERROR_CHECK(esp_wifi_set_bandwidth(WIFI_IF_STA, WIFI_BW20));
    ESP_ERROR_CHECK(esp_wifi_start());
    ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));
    const wifi_csi_config_t csi = {
        .lltf_en = true, .htltf_en = false, .stbc_htltf2_en = false,
        .ltf_merge_en = false, .channel_filter_en = false, .manu_scale = false,
        .shift = 0, .dump_ack_en = false,
    };
    ESP_ERROR_CHECK(esp_wifi_set_csi_rx_cb(on_csi, NULL));
    ESP_ERROR_CHECK(esp_wifi_set_csi_config(&csi));
    ESP_ERROR_CHECK(esp_wifi_set_csi(true));
    ESP_ERROR_CHECK(xTaskCreate(write_serial, "serial_writer", 4096, NULL, 3, NULL)
                    == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
    ESP_ERROR_CHECK(xTaskCreate(receive_probes, "probe_receiver", 4096, NULL, 4, NULL)
                    == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
}
