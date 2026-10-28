/* Original Pulse-Fi bring-up application. No Wi-Fi or CSI acquisition yet. */
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>

#include "esp_chip_info.h"
#include "esp_err.h"
#include "esp_flash.h"
#include "esp_mac.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "sdkconfig.h"

static void print_mac(const char *label, esp_mac_type_t interface)
{
    uint8_t mac[6];
    ESP_ERROR_CHECK(esp_read_mac(mac, interface));
    printf("BOARD_CHECK_V1 %s=%02x:%02x:%02x:%02x:%02x:%02x\n",
           label,
           (unsigned)mac[0], (unsigned)mac[1], (unsigned)mac[2],
           (unsigned)mac[3], (unsigned)mac[4], (unsigned)mac[5]);
}

void app_main(void)
{
    esp_chip_info_t chip;
    esp_chip_info(&chip);

    printf("\nBOARD_CHECK_V1 application=pulse_fi_board_check version=0.1.0\n");
    printf("BOARD_CHECK_V1 target=%s sdk=%s cores=%u chip_model_id=%u "
           "chip_revision=%u.%u reset_reason_id=%u\n",
           CONFIG_IDF_TARGET, esp_get_idf_version(),
           (unsigned)chip.cores, (unsigned)chip.model,
           (unsigned)(chip.revision / 100), (unsigned)(chip.revision % 100),
           (unsigned)esp_reset_reason());

    print_mac("wifi_sta_mac", ESP_MAC_WIFI_STA);
    print_mac("wifi_ap_mac", ESP_MAC_WIFI_SOFTAP);

    uint32_t flash_bytes = 0;
    const esp_err_t flash_result = esp_flash_get_size(NULL, &flash_bytes);
    if (flash_result == ESP_OK) {
        printf("BOARD_CHECK_V1 detected_flash_bytes=%" PRIu32 "\n", flash_bytes);
    } else {
        printf("BOARD_CHECK_V1 flash_query_error=%s\n",
               esp_err_to_name(flash_result));
    }

    printf("BOARD_CHECK_V1 console_baud=%d wifi_started=false csi_enabled=false\n",
           CONFIG_ESP_CONSOLE_UART_BAUDRATE);

    uint32_t sequence = 0;
    TickType_t deadline = xTaskGetTickCount();
    while (1) {
        printf("BOARD_CHECK_V1 sequence=%" PRIu32 " uptime_ms=%" PRId64
               " free_heap_bytes=%" PRIu32 " minimum_free_heap_bytes=%" PRIu32
               "\n",
               sequence++, esp_timer_get_time() / 1000,
               esp_get_free_heap_size(), esp_get_minimum_free_heap_size());
        fflush(stdout);
        vTaskDelayUntil(&deadline, pdMS_TO_TICKS(1000));
    }
}
