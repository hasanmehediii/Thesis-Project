#include <inttypes.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_log.h"
#include "esp_now.h"
#include "experiment.h"

void app_main(void)
{
    experiment_wifi_init();
    ESP_ERROR_CHECK(esp_wifi_set_mac(WIFI_IF_STA, EXP_TX_MAC));
    ESP_ERROR_CHECK(esp_now_init());

    esp_now_peer_info_t broadcast = {
        .peer_addr = {0xff, 0xff, 0xff, 0xff, 0xff, 0xff},
        .channel = EXP_CHANNEL,
        .ifidx = WIFI_IF_STA,
        .encrypt = false,
    };
    ESP_ERROR_CHECK(esp_now_add_peer(&broadcast));
    // HT20/MCS0 provides OFDM training fields for CSI extraction.
    esp_now_rate_config_t rate = {
        .phymode = WIFI_PHY_MODE_HT20,
        .rate = WIFI_PHY_RATE_MCS0_LGI,
    };
    ESP_ERROR_CHECK(esp_now_set_peer_rate_config(broadcast.peer_addr, &rate));
    ESP_LOGI("TX", "Channel %d, interval %d ms, MAC 02:43:53:49:00:01",
             EXP_CHANNEL, EXP_INTERVAL_MS);

    uint32_t sequence = 0, submitted = 0, errors = 0;
    TickType_t wake = xTaskGetTickCount();
    while (true) {
        // This counter is a payload, not a CSI measurement.
        esp_err_t err = esp_now_send(broadcast.peer_addr,
                                   (const uint8_t *)&sequence, sizeof(sequence));
        if (err == ESP_OK) {
            ++submitted;
        } else {
            ++errors;
            ESP_LOGW("TX", "Send rejected: %s", esp_err_to_name(err));
        }
        if (++sequence % 250 == 0) {
            // Accepted by the local driver does not prove reception at RX.
            ESP_LOGI("TX", "submitted=%" PRIu32 ", errors=%" PRIu32,
                     submitted, errors);
        }
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(EXP_INTERVAL_MS));
    }
}
