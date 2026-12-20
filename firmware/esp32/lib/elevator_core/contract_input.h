// The contract's input messages as plain data (feature 006, data-model.md). They live in the
// core so that the algorithms never depend on JSON; lib/wire fills them.
#pragma once

#include <cstdint>

#include "core_limits.h"
#include "model.h"

namespace elevator {

/// One ElevatorState line.
struct ElevatorStateIn {
    char elevator_id[ID_BUFFER_BYTES] = {};
    double time_s = 0.0;
    std::int32_t floor = 0;
    std::int32_t queue[MAX_QUEUE] = {};
    int queue_len = 0;
    bool has_persons = false;  ///< Absent or null counts as room (004 FR-003).
    std::int32_t persons = 0;
    bool has_load_kg = false;  ///< Absent or null counts as room.
    double load_kg = 0.0;
};

/// One Request line.
struct RequestIn {
    char request_id[ID_BUFFER_BYTES] = {};
    double time_s = 0.0;
    std::int32_t src = 0;
    std::int32_t dst = 0;
};

}  // namespace elevator
