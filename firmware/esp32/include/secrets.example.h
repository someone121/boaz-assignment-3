// Example Wi-Fi settings for the dispatch firmware (feature 006).
//
// Copy this file to include/secrets.h and edit the copy. secrets.h is git-ignored:
// never commit real credentials. If secrets.h is missing, the firmware uses these
// placeholders and logs a warning at boot.
#pragma once

// The board's own access point (default mode). The PC joins this network and
// connects to 192.168.4.1:5000. The password needs at least 8 characters.
#define AP_SSID "elevator-dispatch"
#define AP_PASSWORD "change-me-please"

// Optional: join an existing network instead (station mode). If it cannot join
// within 15 s, the board falls back to its own access point.
// #define STA_SSID "your-network"
// #define STA_PASSWORD "your-password"
