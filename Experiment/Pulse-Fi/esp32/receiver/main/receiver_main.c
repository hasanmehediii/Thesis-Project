/* Original CSI acquisition firmware. Processing is deferred to the laptop. */
#include <fcntl.h>
#include <errno.h>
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
#define DATA_READY BIT1
#define CSI_READY BIT2
typedef struct {
    uint32_t sequence;
    uint32_t epoch, epoch_reason;
    int64_t time_us;
    uint32_t hardware_time;
    uint8_t mac[6];
    int channel, secondary, bandwidth, sig_mode, mcs, stbc, rssi, noise, frame_type, rate, aggregation;
    bool first_invalid;
    uint16_t length;
    int8_t bytes[PULSEFI_MAX_CSI_BYTES];
} csi_record_t;

static QueueHandle_t records;
static EventGroupHandle_t network_events;
static portMUX_TYPE peer_lock = portMUX_INITIALIZER_UNLOCKED;
static bool peer_ready;
static uint8_t peer_mac[6];
static bool csi_reconfiguring;
static uint32_t boot_id;
static _Atomic uint32_t callbacks_seen, source_rejects, eligible, oversized;
static _Atomic uint32_t enqueued, queue_drops, written, reconnects, udp_received;
static _Atomic uint32_t network_generation, hello_sent, socket_errors, invalid_probes;
static _Atomic uint32_t tx_boot_id, udp_last_sequence, udp_sequence_gaps, udp_duplicates, udp_reordered, tx_restarts;
static _Atomic uint32_t last_udp_ms, last_csi_ms, max_udp_gap_us, max_csi_gap_us, csi_gaps_over_50ms;
static _Atomic uint32_t serial_write_errors, max_tx_lateness_us;
static _Atomic bool tx_seen;
static _Atomic uint32_t acquisition_epoch, acquisition_reason, csi_configured_ms;
static _Atomic uint32_t measurement_csi, profile_rejects, reconfigure_rejects;
static _Atomic uint32_t csi_reconfigurations, csi_recovery_attempts, csi_recovery_failures;
static _Atomic uint32_t recovery_attempts_connection, last_csi_config_error;

static const wifi_csi_config_t csi_settings = {
    .lltf_en=true, .htltf_en=false, .stbc_htltf2_en=false,
    .ltf_merge_en=false, .channel_filter_en=false, .manu_scale=false, .shift=0, .dump_ack_en=false};

static void on_csi(void *unused, wifi_csi_info_t *info)
{
    (void)unused;
    const int64_t time_us = esp_timer_get_time();
    atomic_fetch_add(&callbacks_seen, 1);
    if (info == NULL || info->buf == NULL) return;
    bool accepted, changing;
    uint32_t epoch, reason;
    portENTER_CRITICAL(&peer_lock);
    accepted = peer_ready && memcmp(info->mac, peer_mac, 6) == 0;
    changing = csi_reconfiguring;
    epoch = atomic_load(&acquisition_epoch);
    reason = atomic_load(&acquisition_reason);
    portEXIT_CRITICAL(&peer_lock);
    if (!accepted) {
        atomic_fetch_add(&source_rejects, 1);
        return;
    }
    if (changing) {
        atomic_fetch_add(&reconfigure_rejects, 1);
        return;
    }
    const uint32_t sequence = atomic_fetch_add(&eligible, 1);
    if (info->len == 0 || info->len > PULSEFI_MAX_CSI_BYTES || info->len % 2) {
        atomic_fetch_add(&oversized, 1);
        return;
    }
    const int frame_type = info->hdr ? (info->hdr[0] >> 2) & 3 : -1;
    const bool measurement = pf_measurement_profile(info->len, info->rx_ctrl.sig_mode,
        info->rx_ctrl.cwb ? 40 : 20, info->rx_ctrl.secondary_channel, info->rx_ctrl.stbc,
        frame_type, info->rx_ctrl.aggregation);
    static int64_t previous_csi_us;
    if (measurement && previous_csi_us) {
        const int64_t elapsed = time_us - previous_csi_us;
        const uint32_t gap = elapsed > UINT32_MAX ? UINT32_MAX : (uint32_t)elapsed;
        if (gap > atomic_load(&max_csi_gap_us)) atomic_store(&max_csi_gap_us, gap);
        if (elapsed > PULSEFI_CSI_GAP_US) atomic_fetch_add(&csi_gaps_over_50ms, 1);
    }
    if (measurement) {
        previous_csi_us = time_us;
        atomic_store(&last_csi_ms, (uint32_t)(time_us / 1000));
        atomic_fetch_add(&measurement_csi, 1);
    } else atomic_fetch_add(&profile_rejects, 1);
    csi_record_t record = {
        .sequence = sequence, .time_us = time_us,
        .epoch = epoch, .epoch_reason = reason,
        .hardware_time = info->rx_ctrl.timestamp,
        .channel = info->rx_ctrl.channel, .secondary = info->rx_ctrl.secondary_channel,
        .bandwidth = info->rx_ctrl.cwb ? 40 : 20,
        .sig_mode = info->rx_ctrl.sig_mode, .mcs = info->rx_ctrl.mcs,
        .stbc = info->rx_ctrl.stbc, .rssi = info->rx_ctrl.rssi,
        .noise = info->rx_ctrl.noise_floor,
        .frame_type = frame_type, .rate = info->rx_ctrl.rate, .aggregation = info->rx_ctrl.aggregation,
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
    uint32_t reported_epoch = 0;
    while (1) {
        csi_record_t record;
        if (xQueueReceive(records, &record, pdMS_TO_TICKS(100)) == pdTRUE) {
            if (record.epoch != reported_epoch) {
                printf("EVENT_V1 {\"type\":\"acquisition_epoch\",\"boot_id\":\"%08" PRIx32
                    "\",\"epoch\":%" PRIu32 ",\"reason\":\"%s\",\"device_time_us\":%" PRId64 "}\n",
                    boot_id, record.epoch, record.epoch_reason==1 ? "association" :
                    record.epoch_reason==2 ? "udp_without_measurement_csi" : "configuration_retry", record.time_us);
                reported_epoch = record.epoch;
            }
            char line[1024];
            int used = snprintf(line, sizeof(line),
                "CSI_V2,%08" PRIx32 ",%" PRIu32 ",%" PRIu32 ",%" PRId64 ",%" PRIu32
                ",%02x:%02x:%02x:%02x:%02x:%02x,%d,%d,%d,%d,%d,%d,%d,%d,%u,%d,%d,%d,%d,",
                boot_id, record.epoch, record.sequence, record.time_us, record.hardware_time,
                record.mac[0], record.mac[1], record.mac[2], record.mac[3],
                record.mac[4], record.mac[5], record.channel, record.secondary,
                record.bandwidth, record.sig_mode, record.mcs, record.stbc,
                record.rssi, record.noise, (unsigned)record.length,
                record.first_invalid ? 1 : 0, record.frame_type, record.rate, record.aggregation);
            if (used < 0 || used + 2 * record.length + 2 > sizeof(line)) abort();
            for (unsigned i = 0; i < record.length; ++i) {
                const uint8_t value = (uint8_t)record.bytes[i];
                line[used++] = hex[value >> 4];
                line[used++] = hex[value & 15];
            }
            line[used++] = '\n';
            const size_t output = fwrite(line, 1, used, stdout);
            if (fflush(stdout) == 0 && output == used) atomic_fetch_add(&written, 1);
            else atomic_fetch_add(&serial_write_errors, 1);
        }
        const int64_t now = esp_timer_get_time();
        if (now - last_report >= 1000000) {
            const uint32_t now_ms = (uint32_t)(now / 1000);
            const uint32_t csi_age = now_ms - atomic_load(&last_csi_ms);
            const uint32_t udp_age = now_ms - atomic_load(&last_udp_ms);
            const bool stalled = atomic_load(&udp_received) > 0 && udp_age < 1000 && csi_age > PULSEFI_CSI_STALL_MS;
            printf("STATS_V1 {\"boot_id\":\"%08" PRIx32 "\",\"device_time_us\":%" PRId64
                ",\"callbacks_seen\":%" PRIu32 ",\"source_rejects\":%" PRIu32
                ",\"eligible\":%" PRIu32 ",\"oversized\":%" PRIu32
                ",\"enqueued\":%" PRIu32 ",\"queue_drops\":%" PRIu32
                ",\"written\":%" PRIu32 ",\"udp_received\":%" PRIu32
                ",\"reconnects\":%" PRIu32 ",\"firmware\":\"%s\",\"tx_seen\":%s"
                ",\"tx_boot_id\":\"%08" PRIx32 "\",\"tx_last_sequence\":%" PRIu32
                ",\"udp_sequence_gaps\":%" PRIu32 ",\"udp_duplicates\":%" PRIu32
                ",\"udp_reordered\":%" PRIu32 ",\"tx_restarts\":%" PRIu32
                ",\"hello_sent\":%" PRIu32 ",\"socket_errors\":%" PRIu32
                ",\"invalid_probes\":%" PRIu32 ",\"max_udp_gap_us\":%" PRIu32
                ",\"max_csi_gap_us\":%" PRIu32 ",\"csi_gaps_over_50ms\":%" PRIu32
                ",\"last_udp_age_ms\":%" PRIu32 ",\"last_csi_age_ms\":%" PRIu32
                ",\"csi_stalled\":%s,\"serial_write_errors\":%" PRIu32
                ",\"max_tx_lateness_us\":%" PRIu32 ",\"target_probe_rate_hz\":%d,\"configured_channel\":%d"
                ",\"acquisition_epoch\":%" PRIu32 ",\"measurement_csi\":%" PRIu32
                ",\"profile_rejects\":%" PRIu32 ",\"reconfigure_rejects\":%" PRIu32
                ",\"csi_reconfigurations\":%" PRIu32 ",\"csi_recovery_attempts\":%" PRIu32
                ",\"csi_recovery_failures\":%" PRIu32 ",\"last_csi_config_error\":%" PRIu32
                ",\"recovery_attempts_connection\":%" PRIu32 ",\"phy_policy\":\"%s\""
                ",\"11b_disabled\":true,\"ampdu_enabled\":%s}\n",
                boot_id, now, atomic_load(&callbacks_seen), atomic_load(&source_rejects),
                atomic_load(&eligible), atomic_load(&oversized), atomic_load(&enqueued),
                atomic_load(&queue_drops), atomic_load(&written), atomic_load(&udp_received),
                atomic_load(&reconnects), PULSEFI_VERSION, atomic_load(&tx_seen) ? "true" : "false",
                atomic_load(&tx_boot_id), atomic_load(&udp_last_sequence), atomic_load(&udp_sequence_gaps),
                atomic_load(&udp_duplicates), atomic_load(&udp_reordered), atomic_load(&tx_restarts),
                atomic_load(&hello_sent), atomic_load(&socket_errors), atomic_load(&invalid_probes),
                atomic_load(&max_udp_gap_us), atomic_load(&max_csi_gap_us), atomic_load(&csi_gaps_over_50ms),
                udp_age, csi_age, stalled ? "true" : "false", atomic_load(&serial_write_errors),
                atomic_load(&max_tx_lateness_us), PULSEFI_PROBE_RATE_HZ, PULSEFI_CHANNEL,
                atomic_load(&acquisition_epoch), atomic_load(&measurement_csi), atomic_load(&profile_rejects),
                atomic_load(&reconfigure_rejects), atomic_load(&csi_reconfigurations),
                atomic_load(&csi_recovery_attempts), atomic_load(&csi_recovery_failures),
                atomic_load(&last_csi_config_error), atomic_load(&recovery_attempts_connection),
                PULSEFI_PHY_POLICY, PULSEFI_AMPDU_JSON);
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
        xEventGroupClearBits(network_events, DATA_READY | CSI_READY);
        atomic_fetch_add(&network_generation, 1);
        portENTER_CRITICAL(&peer_lock);
        memcpy(peer_mac, connection->bssid, 6);
        peer_ready = true;
        csi_reconfiguring = true;
        portEXIT_CRITICAL(&peer_lock);
    } else if (base == WIFI_EVENT && event == WIFI_EVENT_STA_DISCONNECTED) {
        xEventGroupClearBits(network_events, IP_READY | DATA_READY | CSI_READY);
        atomic_fetch_add(&network_generation, 1);
        portENTER_CRITICAL(&peer_lock);
        peer_ready = false;
        csi_reconfiguring = true;
        portEXIT_CRITICAL(&peer_lock);
        atomic_fetch_add(&reconnects, 1);
        ESP_ERROR_CHECK(esp_wifi_connect());
    } else if (base == IP_EVENT && event == IP_EVENT_STA_GOT_IP) {
        const ip_event_got_ip_t *got_ip = data;
        if (!(xEventGroupGetBits(network_events) & IP_READY) || !got_ip || got_ip->ip_changed) {
            xEventGroupClearBits(network_events, DATA_READY | CSI_READY);
            atomic_fetch_add(&network_generation, 1);
        }
        xEventGroupSetBits(network_events, IP_READY);
    }
}

static void send_hello(void *unused)
{
    (void)unused;
    while (1) {
        xEventGroupWaitBits(network_events, IP_READY | DATA_READY | CSI_READY, pdFALSE, pdTRUE, portMAX_DELAY);
        const uint32_t generation = atomic_load(&network_generation);
        esp_netif_ip_info_t ip;
        if (esp_netif_get_ip_info(esp_netif_get_handle_from_ifkey("WIFI_STA_DEF"), &ip) != ESP_OK ||
            ip.ip.addr == 0 || generation != atomic_load(&network_generation)) {
            vTaskDelay(pdMS_TO_TICKS(100));
            continue;
        }
        const int fd = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
        if (fd < 0) {
            atomic_fetch_add(&socket_errors, 1);
            vTaskDelay(pdMS_TO_TICKS(500));
            continue;
        }
        const struct sockaddr_in sender = {.sin_family = AF_INET,
            .sin_port = htons(PULSEFI_CONTROL_PORT), .sin_addr.s_addr = ip.gw.addr};
        const EventBits_t required = IP_READY | DATA_READY | CSI_READY;
        while ((xEventGroupGetBits(network_events) & required) == required && generation == atomic_load(&network_generation)) {
            const int count = sendto(fd, PULSEFI_HELLO, strlen(PULSEFI_HELLO), MSG_DONTWAIT,
                (const struct sockaddr *)&sender, sizeof(sender));
            if (count == strlen(PULSEFI_HELLO)) atomic_fetch_add(&hello_sent, 1);
            else atomic_fetch_add(&socket_errors, 1);
            vTaskDelay(pdMS_TO_TICKS(PULSEFI_HELLO_INTERVAL_MS));
        }
        close(fd);
    }
}

static void receive_probes(void *unused)
{
    (void)unused;
    pf_sequence_t sequence_state = {0};
    while (1) {
        xEventGroupWaitBits(network_events, IP_READY, pdFALSE, pdTRUE, portMAX_DELAY);
        const uint32_t generation = atomic_load(&network_generation);
        esp_netif_ip_info_t ip;
        if (esp_netif_get_ip_info(esp_netif_get_handle_from_ifkey("WIFI_STA_DEF"), &ip) != ESP_OK ||
            ip.ip.addr == 0 || generation != atomic_load(&network_generation)) {
            vTaskDelay(pdMS_TO_TICKS(100));
            continue;
        }
        const int fd = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
        if (fd < 0) {
            atomic_fetch_add(&socket_errors, 1);
            vTaskDelay(pdMS_TO_TICKS(500));
            continue;
        }
        const struct timeval timeout = {.tv_sec = 0, .tv_usec = 200000};
        if (setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout)) < 0) {
            atomic_fetch_add(&socket_errors, 1);
            close(fd);
            vTaskDelay(pdMS_TO_TICKS(500));
            continue;
        }
        const struct sockaddr_in local = {
            .sin_family = AF_INET, .sin_port = htons(PULSEFI_UDP_PORT),
            .sin_addr.s_addr = htonl(INADDR_ANY),
        };
        if (bind(fd, (const struct sockaddr *)&local, sizeof(local)) < 0) {
            atomic_fetch_add(&socket_errors, 1);
            close(fd); vTaskDelay(pdMS_TO_TICKS(500)); continue;
        }
        if (generation != atomic_load(&network_generation) || !(xEventGroupGetBits(network_events) & IP_READY)) {
            close(fd);
            continue;
        }
        xEventGroupSetBits(network_events, DATA_READY);
        const struct sockaddr_in sender = {
            .sin_family = AF_INET, .sin_port = htons(PULSEFI_UDP_PORT),
            .sin_addr.s_addr = ip.gw.addr,
        };
        int64_t previous_udp_us = 0;
        while ((xEventGroupGetBits(network_events) & IP_READY) && generation == atomic_load(&network_generation)) {
            char payload[PULSEFI_PROBE_BYTES + 2];
            struct sockaddr_in source;
            socklen_t address_len = sizeof(source);
            const int count = recvfrom(fd, payload, sizeof(payload) - 1, 0,
                                      (struct sockaddr *)&source, &address_len);
            if (count < 0) {
                if (errno == EAGAIN || errno == EWOULDBLOCK) continue;
                atomic_fetch_add(&socket_errors, 1);
                break; /* Reopen a failed socket; do not keep a stale descriptor across reconnects. */
            }
            if (count != PULSEFI_PROBE_BYTES || source.sin_addr.s_addr != sender.sin_addr.s_addr || source.sin_port != sender.sin_port) {
                atomic_fetch_add(&invalid_probes, 1);
                continue;
            }
            payload[count] = '\0';
            pf_probe_t probe;
            if (!pf_decode_probe(payload, (size_t)count, &probe)) {
                atomic_fetch_add(&invalid_probes, 1);
                continue;
            }
            const int64_t now = esp_timer_get_time();
            if (previous_udp_us) {
                const int64_t elapsed = now - previous_udp_us;
                const uint32_t gap = elapsed > UINT32_MAX ? UINT32_MAX : (uint32_t)elapsed;
                if (gap > atomic_load(&max_udp_gap_us)) atomic_store(&max_udp_gap_us, gap);
            }
            previous_udp_us = now;
            atomic_store(&last_udp_ms, (uint32_t)(now / 1000));
            pf_track_sequence(&sequence_state, probe.boot, probe.sequence);
            atomic_store(&tx_seen, sequence_state.seen);
            atomic_store(&tx_boot_id, sequence_state.boot);
            atomic_store(&udp_last_sequence, sequence_state.sequence);
            atomic_store(&udp_sequence_gaps, sequence_state.gaps);
            atomic_store(&udp_duplicates, sequence_state.duplicates);
            atomic_store(&udp_reordered, sequence_state.reordered);
            atomic_store(&tx_restarts, sequence_state.restarts);
            const int64_t lateness = probe.sent_us - probe.scheduled_us;
            const uint32_t late = lateness > UINT32_MAX ? UINT32_MAX : (uint32_t)lateness;
            if (late > atomic_load(&max_tx_lateness_us)) atomic_store(&max_tx_lateness_us, late);
            atomic_fetch_add(&udp_received, 1);
        }
        xEventGroupClearBits(network_events, DATA_READY);
        close(fd);
    }
}

static esp_err_t configure_csi(uint32_t reason, uint32_t generation)
{
    xEventGroupClearBits(network_events, CSI_READY);
    portENTER_CRITICAL(&peer_lock);
    csi_reconfiguring = true;
    atomic_fetch_add(&acquisition_epoch, 1);
    atomic_store(&acquisition_reason, reason);
    portEXIT_CRITICAL(&peer_lock);
    esp_err_t error = esp_wifi_set_csi(false);
    if (error == ESP_OK) error = esp_wifi_set_csi_config(&csi_settings);
    if (error == ESP_OK) error = esp_wifi_set_csi(true);
    if (generation != atomic_load(&network_generation) || !(xEventGroupGetBits(network_events) & IP_READY)) {
        error = ESP_ERR_INVALID_STATE;
    }
    atomic_store(&last_csi_config_error, (uint32_t)error);
    atomic_store(&csi_configured_ms, (uint32_t)(esp_timer_get_time()/1000));
    atomic_fetch_add(&csi_reconfigurations, 1);
    if (error != ESP_OK) atomic_fetch_add(&csi_recovery_failures, 1);
    portENTER_CRITICAL(&peer_lock);
    csi_reconfiguring = error != ESP_OK || generation != atomic_load(&network_generation);
    portEXIT_CRITICAL(&peer_lock);
    if (error == ESP_OK) xEventGroupSetBits(network_events, CSI_READY);
    return error;
}

static void maintain_csi(void *unused)
{
    (void)unused;
    uint32_t generation = UINT32_MAX;
#ifdef CONFIG_PULSEFI_CSI_RECOVERY
    uint32_t last_attempt_ms = 0;
    unsigned attempts = 0;
#endif
    while (1) {
        vTaskDelay(pdMS_TO_TICKS(250));
        if (!(xEventGroupGetBits(network_events) & IP_READY)) continue;
#ifdef CONFIG_PULSEFI_CSI_RECOVERY
        const uint32_t now = (uint32_t)(esp_timer_get_time()/1000);
#endif
        const uint32_t current = atomic_load(&network_generation);
        if (generation != current) {
            generation = current;
#ifdef CONFIG_PULSEFI_CSI_RECOVERY
            attempts = 0;
            last_attempt_ms = now;
#endif
            atomic_store(&recovery_attempts_connection, 0);
            configure_csi(1, generation); /* Association failures are reported, not a reboot loop. */
            continue;
        }
#ifdef CONFIG_PULSEFI_CSI_RECOVERY
        const bool enabled = (xEventGroupGetBits(network_events) & CSI_READY) != 0;
        const bool retry_error = !enabled && attempts < PULSEFI_RECOVERY_LIMIT &&
            (uint32_t)(now-last_attempt_ms) >= PULSEFI_RECOVERY_COOLDOWN_MS;
        const bool stalled = pf_recovery_due(true, atomic_load(&udp_received) > 0, now,
            atomic_load(&last_udp_ms), atomic_load(&last_csi_ms), atomic_load(&csi_configured_ms),
            last_attempt_ms, attempts, PULSEFI_RECOVERY_LIMIT,
            PULSEFI_CSI_STALL_MS, PULSEFI_RECOVERY_COOLDOWN_MS);
        if (retry_error || stalled) {
            ++attempts;
            last_attempt_ms = now;
            atomic_store(&recovery_attempts_connection, attempts);
            atomic_fetch_add(&csi_recovery_attempts, 1);
            configure_csi(retry_error ? 3 : 2, generation);
        }
#endif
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
        "\"ltf\":\"lltf_only\",\"target_probe_rate_hz\":%d,\"channel\":%d,"
        "\"probe_bytes\":%d,\"data_port\":%d,\"control_port\":%d,"
        "\"phy_policy\":\"%s\",\"11b_disabled\":true,\"ampdu_enabled\":%s,\"serial_protocol\":\"CSI_V2\"}\n",
        boot_id, PULSEFI_VERSION, esp_get_idf_version(), PULSEFI_PROBE_RATE_HZ,
        PULSEFI_CHANNEL, PULSEFI_PROBE_BYTES, PULSEFI_UDP_PORT, PULSEFI_CONTROL_PORT,
        PULSEFI_PHY_POLICY, PULSEFI_AMPDU_JSON);
    ESP_ERROR_CHECK(nvs_flash_init());
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    ESP_ERROR_CHECK(esp_netif_create_default_wifi_sta() ? ESP_OK : ESP_FAIL);
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_network, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_network, NULL));
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
#ifdef CONFIG_PULSEFI_DISABLE_AMPDU
    init.ampdu_tx_enable = 0;
    init.ampdu_rx_enable = 0;
#endif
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
    ESP_ERROR_CHECK(esp_wifi_config_11b_rate(WIFI_IF_STA, true));
    ESP_ERROR_CHECK(esp_wifi_set_bandwidth(WIFI_IF_STA, WIFI_BW20));
    ESP_ERROR_CHECK(esp_wifi_start());
    ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));
    ESP_ERROR_CHECK(esp_wifi_set_csi_rx_cb(on_csi, NULL));
    ESP_ERROR_CHECK(xTaskCreatePinnedToCore(write_serial, "serial_writer", 6144, NULL, 3, NULL, PULSEFI_APP_CORE)
                    == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
    ESP_ERROR_CHECK(xTaskCreatePinnedToCore(receive_probes, "probe_receiver", 4096, NULL, 5, NULL, PULSEFI_APP_CORE)
                    == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
    ESP_ERROR_CHECK(xTaskCreatePinnedToCore(send_hello, "hello_tx", 4096, NULL, 4, NULL, PULSEFI_APP_CORE)
                    == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
    ESP_ERROR_CHECK(xTaskCreatePinnedToCore(maintain_csi, "csi_health", 4096, NULL, 6, NULL, PULSEFI_APP_CORE)
                    == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
}
