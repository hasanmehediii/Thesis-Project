/* Original timed UDP probe source. No external example application is used. */
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include "esp_err.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lwip/sockets.h"
#include "nvs_flash.h"
#include "pulsefi_config.h"

static TaskHandle_t probe_task;

static void on_deadline(void *unused)
{
    (void)unused;
    xTaskNotifyGive(probe_task);
}

static void send_probes(void *unused)
{
    (void)unused;
    const int fd = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    ESP_ERROR_CHECK(fd < 0 ? ESP_FAIL : ESP_OK);
    const struct sockaddr_in local = {
        .sin_family = AF_INET,
        .sin_port = htons(PULSEFI_UDP_PORT),
        .sin_addr.s_addr = htonl(INADDR_ANY),
    };
    ESP_ERROR_CHECK(bind(fd, (const struct sockaddr *)&local, sizeof(local)) < 0
                        ? ESP_FAIL : ESP_OK);
    ESP_ERROR_CHECK(fcntl(fd, F_SETFL, O_NONBLOCK) < 0 ? ESP_FAIL : ESP_OK);

    struct sockaddr_in peer = {0};
    int64_t last_hello = -10000000;
    int64_t last_report = 0;
    uint32_t sequence = 0, sent = 0, errors = 0, skipped_deadlines = 0;
    const esp_timer_create_args_t timer_args = {
        .callback = on_deadline,
        .name = "pulsefi_probe",
        .skip_unhandled_events = true,
    };
    esp_timer_handle_t timer;
    ESP_ERROR_CHECK(esp_timer_create(&timer_args, &timer));
    ESP_ERROR_CHECK(esp_timer_start_periodic(timer, PULSEFI_PROBE_INTERVAL_US));

    while (1) {
        const uint32_t ticks = ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        if (ticks > 1) skipped_deadlines += ticks - 1;
        const int64_t now = esp_timer_get_time();
        for (int attempt = 0; attempt < 4; ++attempt) {
            char message[64];
            struct sockaddr_in candidate;
            socklen_t address_len = sizeof(candidate);
            const int count = recvfrom(fd, message, sizeof(message), 0,
                                      (struct sockaddr *)&candidate, &address_len);
            if (count < 0) break;
            if (count == (int)strlen(PULSEFI_HELLO)
                && memcmp(message, PULSEFI_HELLO, count) == 0) {
                peer = candidate;
                last_hello = now;
            }
        }
        const bool peer_active = now - last_hello < 5000000;
        if (peer_active) {
            char payload[96];
            const int size = snprintf(payload, sizeof(payload),
                                      "PULSEFI_PROBE_V1,%" PRIu32 ",%" PRId64,
                                      sequence++, now);
            const int result = sendto(fd, payload, size, 0,
                                      (const struct sockaddr *)&peer, sizeof(peer));
            if (result == size) ++sent; else ++errors;
        }
        if (now - last_report >= 1000000) {
            printf("TX_V1 peer_active=%s sent=%" PRIu32 " send_errors=%" PRIu32
                   " skipped_deadlines=%" PRIu32 " target_hz=80\n",
                   peer_active ? "true" : "false", sent, errors, skipped_deadlines);
            last_report = now;
        }
    }
}

void app_main(void)
{
    ESP_ERROR_CHECK(nvs_flash_init());
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_t *netif = esp_netif_create_default_wifi_ap();
    ESP_ERROR_CHECK(netif == NULL ? ESP_FAIL : ESP_OK);
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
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
    ESP_ERROR_CHECK(esp_wifi_set_bandwidth(WIFI_IF_AP, WIFI_BW20));
    ESP_ERROR_CHECK(esp_wifi_start());
    uint8_t mac[6];
    ESP_ERROR_CHECK(esp_wifi_get_mac(WIFI_IF_AP, mac));
    printf("BOOT_V1 {\"role\":\"transmitter\",\"firmware\":\"%s\","
           "\"ssid\":\"%s\",\"channel\":%d,\"probe_rate_hz\":80,"
           "\"ap_mac\":\"%02x:%02x:%02x:%02x:%02x:%02x\"}\n",
           PULSEFI_VERSION, PULSEFI_SSID, PULSEFI_CHANNEL,
           mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
    ESP_ERROR_CHECK(xTaskCreate(send_probes, "probe_sender", 4096, NULL, 5,
                               &probe_task) == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
}
