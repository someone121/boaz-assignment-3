// The board's Wi-Fi and its one TCP client (feature 006, T019; contracts/device-server.md
// "Listening"). Glue only: NetPlan and ClientSlot (lib/board_logic) take every decision.
#pragma once

#include <cstddef>

#include "log_fn.h"

namespace board_net {

constexpr int kPort = 5000;

/// Starts the network of include/secrets.h (or of the public placeholders) and the server.
void begin(elevator::LogFn log);

/// Call in every loop: follows the Wi-Fi link and accepts clients. True when the board's
/// network or address changed, so that the caller logs it.
bool poll();

/// True once after each change of client: the framer and the session must start clean.
bool take_reset();

/// The bytes the client has sent, at most capacity; 0 when there are none. Never waits.
std::size_t read(char* out, std::size_t capacity);

/// Sends one Response to the client in one call.
void write(const char* data, std::size_t len);

bool has_client();
const char* net_name();  ///< "ap" or "sta".
const char* ssid();
const char* ip();

}  // namespace board_net
