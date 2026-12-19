#include "net_config.h"

#include <cstring>

namespace elevator {

namespace {

// The same public placeholders as include/secrets.example.h.
constexpr const char* kPlaceholderSsid = "elevator-dispatch";
constexpr const char* kPlaceholderPassword = "change-me-please";
constexpr std::size_t kMinPassword = 8;
constexpr std::size_t kMaxPassword = 63;

bool empty(const char* text) { return text == nullptr || text[0] == '\0'; }

}  // namespace

ApSettings choose_access_point(const char* ssid, const char* password, const char** warning) {
    ApSettings chosen{empty(ssid) ? kPlaceholderSsid : ssid, password};
    *warning = nullptr;
    const std::size_t length = empty(password) ? 0 : std::strlen(password);
    if (length == 0) {
        *warning = "warning: no AP_PASSWORD in include/secrets.h, using the public placeholder";
    } else if (length < kMinPassword || length > kMaxPassword) {
        *warning = "warning: AP_PASSWORD needs 8 to 63 characters, using the public placeholder";
    }
    if (*warning != nullptr) chosen.password = kPlaceholderPassword;
    return chosen;
}

NetPlan::NetPlan(const char* station_ssid) : use_station_(!empty(station_ssid)) {}

NetAction NetPlan::begin(std::uint32_t now_ms) {
    if (use_station_) return join(now_ms);
    mode_ = NetMode::AccessPoint;
    return NetAction::StartAccessPoint;
}

NetAction NetPlan::update(bool connected, std::uint32_t now_ms) {
    switch (mode_) {
        case NetMode::AccessPoint:
            break;
        case NetMode::Joining:
            if (connected) {
                mode_ = NetMode::Station;
            } else if (now_ms - joining_since_ms_ >= STATION_TIMEOUT_MS) {  // right across a wrap
                mode_ = NetMode::AccessPoint;
                return NetAction::StartAccessPoint;
            } else if (now_ms - last_try_ms_ >= STATION_RETRY_MS) {
                last_try_ms_ = now_ms;
                return NetAction::JoinNetwork;
            }
            break;
        case NetMode::Station:
            if (!connected) return join(now_ms);
            break;
    }
    return NetAction::None;
}

NetAction NetPlan::join(std::uint32_t now_ms) {
    mode_ = NetMode::Joining;
    joining_since_ms_ = now_ms;
    last_try_ms_ = now_ms;
    return NetAction::JoinNetwork;
}

}  // namespace elevator
