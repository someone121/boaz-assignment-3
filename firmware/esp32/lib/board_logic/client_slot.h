// Who the board's one TCP client is (feature 006, T018; contracts/device-server.md
// "Listening"). Decisions only: board_net.cpp owns the sockets.
#pragma once

#include "log_fn.h"

namespace elevator {

/// Holds at most one client. Every change of client asks for a session reset.
class ClientSlot {
public:
    explicit ClientSlot(LogFn log) : log_(log) {}

    /// A client connected from ip. True when an older client was replaced and must be stopped.
    bool accept(const char* ip);
    /// The client is gone. Does nothing when there is none.
    void close();

    bool active() const { return active_; }
    /// True once after each change of client: the session and the framer must start clean.
    bool take_reset();

private:
    static constexpr int kIpBytes = 46;  // the longest IPv6 text and its terminator

    LogFn log_;
    bool active_ = false;
    bool reset_ = false;
    char ip_[kIpBytes] = {};
};

}  // namespace elevator
