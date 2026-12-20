// Which network the board uses (feature 006, T018; research R8, spec FR-011 to FR-013).
// Decisions only, with the clock passed in: board_net.cpp calls the Wi-Fi driver.
#pragma once

#include <cstdint>

namespace elevator {

/// How long joining the configured network may take before the board opens its own.
constexpr std::uint32_t STATION_TIMEOUT_MS = 15000;
/// While joining, try again this often: the Wi-Fi driver makes one attempt per call.
constexpr std::uint32_t STATION_RETRY_MS = 5000;

struct ApSettings {
    const char* ssid;
    const char* password;
};

/// The access point's name and password from secrets.h (nullptr when not defined there). A
/// password that WPA2 cannot use (under 8 or over 63 characters) is replaced by the
/// placeholder, and *warning says so; otherwise *warning is nullptr.
ApSettings choose_access_point(const char* ssid, const char* password, const char** warning);

enum class NetMode : std::uint8_t { AccessPoint, Joining, Station };

/// What the caller must do now.
enum class NetAction : std::uint8_t { None, StartAccessPoint, JoinNetwork };

/// The board's own access point, or station mode when an SSID is configured. Never leaves
/// the board without a network: a join that fails opens the access point, until a reboot.
class NetPlan {
public:
    /// station_ssid may be nullptr or empty: access point only.
    explicit NetPlan(const char* station_ssid);

    NetAction begin(std::uint32_t now_ms);
    /// Call often. connected: whether the station link is up; ignored in access point mode.
    NetAction update(bool connected, std::uint32_t now_ms);
    NetMode mode() const { return mode_; }

private:
    NetAction join(std::uint32_t now_ms);

    bool use_station_;
    NetMode mode_ = NetMode::AccessPoint;
    std::uint32_t joining_since_ms_ = 0;
    std::uint32_t last_try_ms_ = 0;
};

}  // namespace elevator
