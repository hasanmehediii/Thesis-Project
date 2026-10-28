#pragma once

/* Original lab configuration. Both projects include this same file. */
#define PULSEFI_VERSION "0.2.1"
/* ESP32 supports b/g/n together; the g/n-only mask is rejected at runtime. */
#define PULSEFI_WIFI_PROTOCOLS (WIFI_PROTOCOL_11B | WIFI_PROTOCOL_11G | WIFI_PROTOCOL_11N)
#define PULSEFI_SSID "PulseFi-Lab"
#define PULSEFI_PASSWORD "pulsefi-lab-32"
#define PULSEFI_CHANNEL 6
#define PULSEFI_UDP_PORT 5500
#define PULSEFI_PROBE_INTERVAL_US 12500
#define PULSEFI_HELLO "PULSEFI_HELLO_V1"
#define PULSEFI_MAX_CSI_BYTES 256
#define PULSEFI_QUEUE_LENGTH 64
