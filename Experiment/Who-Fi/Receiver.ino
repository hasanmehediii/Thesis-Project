#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <esp_err.h>
#include <esp_arduino_version.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>

#if ESP_ARDUINO_VERSION_MAJOR < 3
#error "This sketch requires ESP32 Arduino core 3.x (Boards Manager)."
#endif

#define WIFI_CHANNEL 1
#define MAX_CSI_BYTES 384
#define CSI_PRINT_INTERVAL_MS 200 // Up to 5 CSI records per second

const uint32_t PACKET_MAGIC = 0x43534931; // Must match transmitter

struct TxPacket {
  uint32_t magic;
  uint32_t sequence;
};

struct CsiSample {
  uint32_t timestampMs;
  uint8_t mac[6];
  int8_t rssi;
  bool firstWordInvalid;
  uint16_t length;
  int8_t data[MAX_CSI_BYTES];
};

QueueHandle_t csiQueue = nullptr;
volatile uint32_t espNowRx = 0;
volatile uint32_t csiAll = 0;
volatile uint32_t csiFromTx = 0;
volatile uint32_t queueDrops = 0;
volatile uint32_t lastSequence = 0;
volatile bool senderKnown = false;
uint8_t senderMac[6] = {};

void printMac(const uint8_t *mac) {
  for (int i = 0; i < 6; ++i) {
    if (i) Serial.print(':');
    if (mac[i] < 16) Serial.print('0');
    Serial.print(mac[i], HEX);
  }
}

void requireOK(const char *step, esp_err_t result) {
  Serial.printf("%s: %s\n", step, esp_err_to_name(result));
  Serial.flush();
  if (result != ESP_OK) {
    Serial.println("STOP: Fix this step before continuing.");
    while (true) delay(1000);
  }
}

void onEspNowReceive(const esp_now_recv_info_t *info,
                     const uint8_t *payload, int length) {
  if (!info || !payload || length != sizeof(TxPacket)) return;

  TxPacket packet;
  memcpy(&packet, payload, sizeof(packet));
  if (packet.magic != PACKET_MAGIC) return;

  if (!senderKnown) {
    memcpy(senderMac, info->src_addr, 6);
    senderKnown = true;
  }

  if (memcmp(info->src_addr, senderMac, 6) == 0) {
    ++espNowRx;
    lastSequence = packet.sequence;
  }
}

void onCsi(void *context, wifi_csi_info_t *info) {
  if (!info || !info->buf || info->len <= 0) return;

  ++csiAll; // All frames, including unrelated Wi-Fi traffic

  if (!senderKnown || memcmp(info->mac, senderMac, 6) != 0) {
    return;
  }
  ++csiFromTx;

  static uint32_t lastQueuedMs = 0;
  uint32_t now = millis();
  if (now - lastQueuedMs < CSI_PRINT_INTERVAL_MS) return;
  lastQueuedMs = now;

  CsiSample sample = {};
  sample.timestampMs = now;
  memcpy(sample.mac, info->mac, 6);
  sample.rssi = info->rx_ctrl.rssi;
  sample.firstWordInvalid = info->first_word_invalid;
  sample.length = info->len > MAX_CSI_BYTES ? MAX_CSI_BYTES : info->len;
  memcpy(sample.data, info->buf, sample.length);

  // The CSI callback runs in the Wi-Fi task: never block on Serial here.
  if (xQueueSend(csiQueue, &sample, 0) != pdTRUE) {
    ++queueDrops;
  }
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("\n=== ESP32 CSI RECEIVER ===");

#if defined(CONFIG_ESP_WIFI_CSI_ENABLED) && CONFIG_ESP_WIFI_CSI_ENABLED
  Serial.println("CSI enabled in ESP32 core build: YES");
#else
  Serial.println("WARNING: CSI not enabled in this ESP32 core build.");
#endif

  csiQueue = xQueueCreate(4, sizeof(CsiSample));
  if (!csiQueue) {
    Serial.println("STOP: Could not create CSI queue.");
    while (true) delay(1000);
  }

  if (!WiFi.mode(WIFI_STA)) {
    Serial.println("STOP: Wi-Fi STA mode failed.");
    while (true) delay(1000);
  }
  WiFi.disconnect();

  requireOK("Disable Wi-Fi sleep", esp_wifi_set_ps(WIFI_PS_NONE));
  requireOK("Set 802.11 b/g/n", esp_wifi_set_protocol(
    WIFI_IF_STA, WIFI_PROTOCOL_11B | WIFI_PROTOCOL_11G | WIFI_PROTOCOL_11N));
  requireOK("Set HT20 bandwidth", esp_wifi_set_bandwidth(WIFI_IF_STA, WIFI_BW_HT20));
  requireOK("Set Wi-Fi channel 1", esp_wifi_set_channel(WIFI_CHANNEL, WIFI_SECOND_CHAN_NONE));
  requireOK("Initialize ESP-NOW", esp_now_init());
  requireOK("Register ESP-NOW RX", esp_now_register_recv_cb(onEspNowReceive));
  requireOK("Enable promiscuous mode", esp_wifi_set_promiscuous(true));

  wifi_csi_config_t config = {};
  config.lltf_en = true;
  config.htltf_en = true;
  config.stbc_htltf2_en = true;
  config.ltf_merge_en = true;
  config.channel_filter_en = true;
  config.manu_scale = false;
  config.shift = false;

  requireOK("Set CSI configuration", esp_wifi_set_csi_config(&config));
  requireOK("Register CSI callback", esp_wifi_set_csi_rx_cb(onCsi, nullptr));
  requireOK("Enable CSI capture", esp_wifi_set_csi(true));

  Serial.println("RX READY | Channel 1 | HT20 | 115200 baud");
  Serial.println("Power on transmitter AFTER seeing RX READY.");
  Serial.println("CSI_DATA,timestamp_ms,mac,rssi,length,first_word_invalid,data");
}

void loop() {
  CsiSample sample;
  if (xQueueReceive(csiQueue, &sample, 0) == pdTRUE) {
    Serial.print("CSI_DATA,");
    Serial.print(sample.timestampMs);
    Serial.print(',');
    printMac(sample.mac);
    Serial.print(',');
    Serial.print(sample.rssi);
    Serial.print(',');
    Serial.print(sample.length);
    Serial.print(',');
    Serial.print(sample.firstWordInvalid ? 1 : 0);
    Serial.print(",\"[");
    for (uint16_t i = 0; i < sample.length; ++i) {
      if (i) Serial.print(',');
      Serial.print((int)sample.data[i]);
    }
    Serial.println("]\"");
  }

  static uint32_t lastStatus = 0;
  if (millis() - lastStatus >= 1000) {
    lastStatus = millis();
    Serial.printf("STATUS | ESP-NOW RX: %lu | CSI all: %lu | CSI from TX: %lu | Dropped: %lu | Last seq: %lu\n",
                  (unsigned long)espNowRx,
                  (unsigned long)csiAll,
                  (unsigned long)csiFromTx,
                  (unsigned long)queueDrops,
                  (unsigned long)lastSequence);
    if (senderKnown && espNowRx == 1) {
      Serial.print("Discovered sender MAC: ");
      printMac(senderMac);
      Serial.println();
    }
  }
  delay(1);
}
