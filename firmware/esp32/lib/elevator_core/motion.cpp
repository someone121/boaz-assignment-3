#include "motion.h"

#include <cmath>

namespace elevator {

double stopping_distance(double speed, double acceleration) {
    return speed * speed / (2.0 * acceleration);
}

double travel_time(double distance, double max_speed, double acceleration) {
    if (distance == 0.0) return 0.0;
    if (distance >= max_speed * max_speed / acceleration) {
        return distance / max_speed + max_speed / acceleration;
    }
    return 2.0 * std::sqrt(distance / acceleration);
}

double floor_distance(std::int32_t a, std::int32_t b) {
    const std::int64_t difference = static_cast<std::int64_t>(a) - b;
    return static_cast<double>(difference < 0 ? -difference : difference);
}

}  // namespace elevator
