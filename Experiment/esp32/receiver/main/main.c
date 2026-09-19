#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "esp_log.h"
#include "esp_now.h"
#include "esp_timer.h"
#include "experiment.h"

#define MAX_CSI_BYTES 128  // Only LLTF, HT20: 64 complex entries.

typedef struct {
    uint32_t rx_id;
    uint32_t dropped;
    int64_t time_us;
    int rssi;
    uint16_t length;
    bool first_word_invalid;
    int8_t samples[MAX_CSI_BYTES];
} sample_t;

static QueueHandle_t samples;

static void on_csi(void *context, wifi_csi_info_t *info)
{
    (void)context;
    // These counters are owned exclusively by the Wi-Fi callback task.
    static uint32_t rx_id, dropped;
    if (!info || !info->buf || memcmp(info->mac, EXP_TX_MAC, 6) != 0) {
        return;
    }
    ++rx_id;
    if (info->len == 0 || info->len > MAX_CSI_BYTES || info->len % 2 != 0) {
        ++dropped;
        return;
    }
    sample_t sample = {
        .rx_id = rx_id,
        .dropped = dropped,
        .time_us = esp_timer_get_time(),
        .rssi = info->rx_ctrl.rssi,
        .length = info->len,
        .first_word_invalid = info->first_word_invalid,
    };
    // Driver memory is only valid during this callback. Copy, never retain it.
    memcpy(sample.samples, info->buf, info->len);
    if (xQueueSend(samples, &sample, 0) != pdTRUE) {
        ++dropped;
    }
}

static void serial_output(void *context)
{
    (void)context;
    sample_t sample;
    puts("type,rx_id,time_us,rssi,channel,len,first_word_invalid,dropped,csi");
    while (true) {
        if (xQueueReceive(samples, &sample, pdMS_TO_TICKS(5000)) != pdTRUE) {
            ESP_LOGW("RX", "No CSI for 5 seconds; check TX power/channel/MAC");
            continue;
        }
        printf("CSI,%" PRIu32 ",%" PRId64 ",%d,%d,%u,%d,%" PRIu32 ",\"[",
               sample.rx_id, sample.time_us, sample.rssi, EXP_CHANNEL,
               (unsigned)sample.length, sample.first_word_invalid, sample.dropped);
        for (unsigned i = 0; i < sample.length; ++i) {
            printf("%s%d", i ? "," : "", sample.samples[i]);
        }
        puts("]\"");
    }
}

void app_main(void)
{
    samples = xQueueCreate(64, sizeof(sample_t));
    if (!samples) {
        ESP_LOGE("RX", "Cannot allocate CSI queue");
        abort();
    }
    experiment_wifi_init();
    ESP_ERROR_CHECK(esp_now_init());
    wifi_csi_config_t csi = {
        .lltf_en = true,
        .htltf_en = false,
        .stbc_htltf2_en = false,
        .ltf_merge_en = false,
        .channel_filter_en = false,
        .manu_scale = false,
        .shift = 0,
    };
    ESP_ERROR_CHECK(esp_wifi_set_csi_config(&csi));
    ESP_ERROR_CHECK(esp_wifi_set_csi_rx_cb(on_csi, NULL));
    ESP_ERROR_CHECK(esp_wifi_set_promiscuous(true));
    ESP_LOGI("RX", "Listening on channel %d; serial 460800 baud", EXP_CHANNEL);
    if (xTaskCreate(serial_output, "csi_serial", 4096, NULL, 4, NULL) != pdPASS) {
        ESP_LOGE("RX", "Cannot start serial task");
        abort();
    }
    ESP_ERROR_CHECK(esp_wifi_set_csi(true));
}
