#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <esp_err.h>
#include <esp_arduino_version.h>

#if ESP_ARDUINO_VERSION_MAJOR < 3
#error "This sketch requires ESP32 Arduino core 3.x (Boards Manager)."
#endif

#define WIFI_CHANNEL 1
#define SEND_INTERVAL_MS 100  // 10 packets per second

const uint8_t BROADCAST_MAC[6] = {
  0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF
};

const uint32_t PACKET_MAGIC = 0x43534931; // Identifies our CSI experiment

struct TxPacket {
  uint32_t magic;
  uint32_t sequence;
};

uint32_t sequenceNumber = 0;

void requireOK(const char *step, esp_err_t result) {
  Serial.printf("%s: %s\n", step, esp_err_to_name(result));
  Serial.flush();
  if (result != ESP_OK) {
    Serial.println("STOP: Fix this step before continuing.");
    while (true) delay(1000);
  }
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("\n=== ESP32 CSI TRANSMITTER ===");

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

  esp_now_peer_info_t peer = {};
  memcpy(peer.peer_addr, BROADCAST_MAC, sizeof(BROADCAST_MAC));
  peer.channel = WIFI_CHANNEL;
  peer.ifidx = WIFI_IF_STA;
  peer.encrypt = false;
  requireOK("Add broadcast peer", esp_now_add_peer(&peer));

  esp_now_rate_config_t rate = {};
  rate.phymode = WIFI_PHY_MODE_HT20;
  rate.rate = WIFI_PHY_RATE_MCS0_LGI;
  rate.ersu = false;
  rate.dcm = false;
  requireOK("Set HT20/MCS0 peer rate", esp_now_set_peer_rate_config(BROADCAST_MAC, &rate));

  Serial.print("TX MAC: ");
  Serial.println(WiFi.macAddress());
  Serial.println("TX READY | Channel 1 | HT20 | MCS0 | 10 packets/s");
}

void loop() {
  TxPacket packet = {PACKET_MAGIC, ++sequenceNumber};
  esp_err_t err = esp_now_send(BROADCAST_MAC, reinterpret_cast<const uint8_t *>(&packet), sizeof(packet));

  if (err == ESP_OK) {
    // Queued for transmission. Only the receiver confirms actual arrival.
    Serial.printf("TX queued: %lu\n", (unsigned long)sequenceNumber);
  } else {
    Serial.printf("TX ERROR: %s\n", esp_err_to_name(err));
  }
  delay(SEND_INTERVAL_MS);
}
