// The contract's motion model (feature 006; counterpart of dispatch/motion.py). Every
// expression keeps Python's operation order, so the doubles are identical.
#pragma once

#include <cstdint>

namespace elevator {

/// Floors a target may lie inside the stopping distance and still count as reachable.
constexpr double STOP_TOLERANCE = 1e-9;

/// Floors needed to stop from speed at deceleration acceleration (> 0).
double stopping_distance(double speed, double acceleration);

/// Seconds from rest to rest over distance (>= 0) floors. Both limits must be > 0, which
/// the message reader checks.
double travel_time(double distance, double max_speed, double acceleration);

/// Python's float(abs(a - b)); cannot overflow int32.
double floor_distance(std::int32_t a, std::int32_t b);

}  // namespace elevator
