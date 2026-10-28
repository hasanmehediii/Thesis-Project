idf_component_register(
    SRCS "transmitter_main.c"
    INCLUDE_DIRS "../../common"
    PRIV_REQUIRES esp_wifi esp_event esp_netif esp_timer lwip nvs_flash freertos
)
