#include "client_slot.h"

#include <cstdio>

namespace elevator {

bool ClientSlot::accept(const char* ip) {
    const bool replaced = active_;
    char text[2 * kIpBytes + 32];
    if (replaced) {
        std::snprintf(text, sizeof text, "client replaced %s by %s", ip_, ip);
    } else {
        std::snprintf(text, sizeof text, "client connected %s", ip);
    }
    std::snprintf(ip_, sizeof ip_, "%s", ip);
    active_ = true;
    reset_ = true;
    if (log_ != nullptr) log_(text);
    return replaced;
}

void ClientSlot::close() {
    if (!active_) return;
    active_ = false;
    reset_ = true;
    if (log_ != nullptr) log_("client closed");
}

bool ClientSlot::take_reset() {
    const bool wanted = reset_;
    reset_ = false;
    return wanted;
}

}  // namespace elevator
