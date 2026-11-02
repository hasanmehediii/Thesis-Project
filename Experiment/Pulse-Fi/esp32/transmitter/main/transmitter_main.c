/* Original timed UDP source. Control, scheduled sends and serial IO use separate tasks. */
#include <errno.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdatomic.h>
#include <stdio.h>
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
#include "freertos/task.h"
#include "lwip/sockets.h"
#include "nvs_flash.h"
#include "pulsefi_config.h"

static TaskHandle_t probe_task;
static portMUX_TYPE peer_lock = portMUX_INITIALIZER_UNLOCKED;
static struct sockaddr_in peer;
static int64_t last_hello_us = -PULSEFI_PEER_TIMEOUT_US;
static uint32_t boot_id;
static _Atomic uint32_t sent, send_errors, skipped_deadlines, would_block;
static _Atomic uint32_t hello_received, control_errors, last_send_errno;
static _Atomic uint32_t max_lateness_us, max_send_gap_us;

static bool copy_peer(struct sockaddr_in *destination, int64_t now)
{
    portENTER_CRITICAL(&peer_lock);
    *destination = peer;
    const bool active = peer.sin_port != 0 && now - last_hello_us < PULSEFI_PEER_TIMEOUT_US;
    portEXIT_CRITICAL(&peer_lock);
    return active;
}

static void on_deadline(void *unused)
{
    (void)unused;
    xTaskNotifyGive(probe_task); /* No network, formatting or serial work in the timer callback. */
}

static void listen_hello(void *unused)
{
    (void)unused;
    const struct sockaddr_in local = {.sin_family = AF_INET,
        .sin_port = htons(PULSEFI_CONTROL_PORT), .sin_addr.s_addr = htonl(INADDR_ANY)};
    while (1) {
        const int fd = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
        if (fd < 0) {
            atomic_fetch_add(&control_errors, 1);
            vTaskDelay(pdMS_TO_TICKS(250));
            continue;
        }
        const struct timeval timeout = {.tv_sec=1, .tv_usec=0};
        if (setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof(timeout)) < 0 ||
            bind(fd,(const struct sockaddr *)&local,sizeof(local)) < 0) {
            atomic_fetch_add(&control_errors,1);
            close(fd);
            vTaskDelay(pdMS_TO_TICKS(250));
            continue;
        }
        while (1) {
            char message[64];
            struct sockaddr_in candidate;
            socklen_t size = sizeof(candidate);
            const int count = recvfrom(fd,message,sizeof(message),0,(struct sockaddr *)&candidate,&size);
            if (count < 0) {
                if (errno == EAGAIN || errno == EWOULDBLOCK) continue;
                atomic_fetch_add(&control_errors,1);
                break; /* Reopen a failed control socket instead of retrying the same broken fd. */
            }
            if (count == (int)strlen(PULSEFI_HELLO) && memcmp(message,PULSEFI_HELLO,count) == 0) {
                candidate.sin_port = htons(PULSEFI_UDP_PORT);
                portENTER_CRITICAL(&peer_lock);
                peer = candidate;
                last_hello_us = esp_timer_get_time();
                portEXIT_CRITICAL(&peer_lock);
                atomic_fetch_add(&hello_received,1);
            }
        }
        close(fd);
        vTaskDelay(pdMS_TO_TICKS(100));
    }
}

static void report_stats(void *unused)
{
    (void)unused;
    while (1) {
        vTaskDelay(pdMS_TO_TICKS(1000));
        const int64_t now = esp_timer_get_time();
        struct sockaddr_in destination;
        const bool active = copy_peer(&destination, now);
        printf("TX_STATS_V1 {\"boot_id\":\"%08" PRIx32 "\",\"firmware\":\"%s\","
            "\"device_time_us\":%" PRId64 ",\"peer_active\":%s,\"sent\":%" PRIu32
            ",\"send_errors\":%" PRIu32 ",\"would_block\":%" PRIu32
            ",\"skipped_deadlines\":%" PRIu32 ",\"max_lateness_us\":%" PRIu32
            ",\"max_send_gap_us\":%" PRIu32 ",\"last_send_errno\":%" PRIu32
            ",\"hello_received\":%" PRIu32 ",\"control_errors\":%" PRIu32
            ",\"target_hz\":%d,\"interval_us\":%d,\"channel\":%d,"
            "\"phy_policy\":\"%s\",\"11b_disabled\":true,\"ampdu_enabled\":%s}\n",
            boot_id, PULSEFI_VERSION, now, active ? "true" : "false",
            atomic_load(&sent), atomic_load(&send_errors), atomic_load(&would_block),
            atomic_load(&skipped_deadlines), atomic_load(&max_lateness_us),
            atomic_load(&max_send_gap_us), atomic_load(&last_send_errno),
            atomic_load(&hello_received), atomic_load(&control_errors),
            PULSEFI_PROBE_RATE_HZ, PULSEFI_PROBE_INTERVAL_US, PULSEFI_CHANNEL,
            PULSEFI_PHY_POLICY, PULSEFI_AMPDU_JSON);
        fflush(stdout);
    }
}

static void send_probes(void *unused)
{
    (void)unused;
    const int fd = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    ESP_ERROR_CHECK(fd < 0 ? ESP_FAIL : ESP_OK);
    const struct sockaddr_in local = {.sin_family = AF_INET,
        .sin_port = htons(PULSEFI_UDP_PORT), .sin_addr.s_addr = htonl(INADDR_ANY)};
    ESP_ERROR_CHECK(bind(fd, (const struct sockaddr *)&local, sizeof(local)) < 0 ? ESP_FAIL : ESP_OK);
    const esp_timer_create_args_t timer_args = {
        .callback = on_deadline, .name = "pulsefi_probe", .skip_unhandled_events = true};
    esp_timer_handle_t timer;
    ESP_ERROR_CHECK(esp_timer_create(&timer_args, &timer));
    int64_t deadline = esp_timer_get_time() + PULSEFI_PROBE_INTERVAL_US;
    ESP_ERROR_CHECK(esp_timer_start_periodic(timer, PULSEFI_PROBE_INTERVAL_US));
    uint32_t sequence = 0;
    int64_t previous_send_us = 0;
    bool was_active = false;
    while (1) {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        const int64_t now = esp_timer_get_time();
        const pf_deadline_t plan = pf_plan_deadline(now, deadline, PULSEFI_PROBE_INTERVAL_US);
        if (!plan.due) continue;
        deadline = plan.next_us;
        atomic_fetch_add(&skipped_deadlines, plan.skipped);
        if (plan.lateness_us > atomic_load(&max_lateness_us)) atomic_store(&max_lateness_us, plan.lateness_us);
        struct sockaddr_in destination;
        const bool active = copy_peer(&destination, now);
        if (!active) { was_active = false; continue; }
        char payload[PULSEFI_PROBE_BYTES] = {0};
        const int used = snprintf(payload, sizeof(payload),
            "PULSEFI_PROBE_V2,%08" PRIx32 ",%" PRIu32 ",%" PRId64 ",%" PRId64,
            boot_id, sequence++, now, plan.scheduled_us);
        ESP_ERROR_CHECK(used < 0 || used >= sizeof(payload) ? ESP_FAIL : ESP_OK);
        const int count = sendto(fd, payload, sizeof(payload), MSG_DONTWAIT,
            (const struct sockaddr *)&destination, sizeof(destination));
        if (count == sizeof(payload)) {
            if (was_active && previous_send_us) {
                const uint32_t gap = (uint32_t)(now - previous_send_us);
                if (gap > atomic_load(&max_send_gap_us)) atomic_store(&max_send_gap_us, gap);
            }
            previous_send_us = now;
            was_active = true;
            atomic_fetch_add(&sent, 1);
        } else {
            const int error = count < 0 ? errno : 0;
            atomic_fetch_add(&send_errors, 1);
            atomic_store(&last_send_errno, error);
            if (error == EAGAIN || error == EWOULDBLOCK) atomic_fetch_add(&would_block, 1);
        }
    }
}

void app_main(void)
{
    boot_id = esp_random();
    ESP_ERROR_CHECK(nvs_flash_init());
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    ESP_ERROR_CHECK(esp_netif_create_default_wifi_ap() ? ESP_OK : ESP_FAIL);
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
#ifdef CONFIG_PULSEFI_DISABLE_AMPDU
    init.ampdu_tx_enable = 0;
    init.ampdu_rx_enable = 0;
#endif
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_AP));
    wifi_config_t config = {0};
    memcpy(config.ap.ssid, PULSEFI_SSID, sizeof(PULSEFI_SSID));
    memcpy(config.ap.password, PULSEFI_PASSWORD, sizeof(PULSEFI_PASSWORD));
    config.ap.ssid_len = strlen(PULSEFI_SSID);
    config.ap.channel = PULSEFI_CHANNEL;
    config.ap.authmode = WIFI_AUTH_WPA2_PSK;
    config.ap.max_connection = 1;
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &config));
    ESP_ERROR_CHECK(esp_wifi_set_protocol(WIFI_IF_AP, PULSEFI_WIFI_PROTOCOLS));
    ESP_ERROR_CHECK(esp_wifi_config_11b_rate(WIFI_IF_AP, true));
    ESP_ERROR_CHECK(esp_wifi_set_bandwidth(WIFI_IF_AP, WIFI_BW20));
    ESP_ERROR_CHECK(esp_wifi_start());
    uint8_t mac[6];
    ESP_ERROR_CHECK(esp_wifi_get_mac(WIFI_IF_AP, mac));
    printf("BOOT_V1 {\"role\":\"transmitter\",\"boot_id\":\"%08" PRIx32
        "\",\"firmware\":\"%s\",\"sdk\":\"%s\",\"channel\":%d,\"probe_rate_hz\":%d,"
        "\"interval_us\":%d,\"probe_bytes\":%d,\"data_port\":%d,\"control_port\":%d,"
        "\"phy_policy\":\"%s\",\"11b_disabled\":true,\"ampdu_enabled\":%s,"
        "\"ap_mac\":\"%02x:%02x:%02x:%02x:%02x:%02x\"}\n",
        boot_id, PULSEFI_VERSION, esp_get_idf_version(), PULSEFI_CHANNEL, PULSEFI_PROBE_RATE_HZ,
        PULSEFI_PROBE_INTERVAL_US, PULSEFI_PROBE_BYTES, PULSEFI_UDP_PORT, PULSEFI_CONTROL_PORT,
        PULSEFI_PHY_POLICY, PULSEFI_AMPDU_JSON,
        mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
    fflush(stdout);
    ESP_ERROR_CHECK(xTaskCreatePinnedToCore(listen_hello, "hello_rx", 4096, NULL, 4, NULL, PULSEFI_APP_CORE) == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
    ESP_ERROR_CHECK(xTaskCreatePinnedToCore(report_stats, "tx_stats", 4096, NULL, 2, NULL, PULSEFI_APP_CORE) == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
    ESP_ERROR_CHECK(xTaskCreatePinnedToCore(send_probes, "probe_sender", 4096, NULL, 8, &probe_task, PULSEFI_APP_CORE) == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
}
