idf_component_register(
    SRCS "main.c" "hal_esp32s3.c" "web_server_esp32.c" "wifi_ap_esp32.c" "ble_gatt_esp32.c" "console_esp32.c"
    INCLUDE_DIRS "."
    REQUIRES switchbot_core driver esp_adc esp_timer esp_http_server nvs_flash esp_wifi esp_netif esp_event bt app_update
    EMBED_TXTFILES "../web/index.html"
)
