idf_component_register(
    SRCS "board_check.c"
    INCLUDE_DIRS "."
    PRIV_REQUIRES esp_system esp_hw_support esp_timer spi_flash freertos heap
)
