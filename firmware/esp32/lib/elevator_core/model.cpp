// Device-side model (feature 006). See model.h.
#include "model.h"

#include <algorithm>
#include <cstring>
#include <type_traits>

namespace elevator {

static_assert(std::is_trivially_copyable<Model>::value, "Model must stay plain data");

FloorsStatus Floors::from_range(std::int32_t lowest, std::int32_t highest, Floors* out) {
    if (highest < lowest) return FloorsStatus::Reversed;
    out->is_range = true;
    out->lowest = lowest;
    out->highest = highest;
    out->count = 0;
    return FloorsStatus::Ok;
}

FloorsStatus Floors::from_list(const std::int32_t* values, int count, Floors* out) {
    if (count <= 0) return FloorsStatus::Empty;
    if (count > MAX_LIST_FLOORS) return FloorsStatus::TooMany;
    // Sorted in a scratch buffer so a refused list leaves *out untouched. Static, not on
    // the stack: the board's loop task has little stack, and everything is single-threaded.
    static std::int32_t scratch[MAX_LIST_FLOORS];
    std::copy(values, values + count, scratch);
    std::sort(scratch, scratch + count);
    if (std::adjacent_find(scratch, scratch + count) != scratch + count) {
        return FloorsStatus::Repeated;
    }
    std::copy(scratch, scratch + count, out->listed);
    out->is_range = false;
    out->count = count;
    out->lowest = scratch[0];
    out->highest = scratch[count - 1];
    return FloorsStatus::Ok;
}

void Floors::clear() {
    is_range = true;
    lowest = 1;  // the empty range: contains() is false for every floor
    highest = 0;
    count = 0;
}

bool Floors::contains(std::int32_t floor) const {
    if (is_range) return lowest <= floor && floor <= highest;
    return std::binary_search(listed, listed + count, floor);
}

void Model::reset() {
    // Plain data (checked above), so clearing the bytes is a complete reset without a
    // ~100 KB temporary on the stack.
    std::memset(static_cast<void*>(this), 0, sizeof *this);
    algorithm = Algorithm::CostInsertion;
    alpha = 1.0;
    building_floors.clear();
    for (ElevatorConfig& elevator : elevators) elevator.floors.clear();
}

void Model::configure(const SimulationConfigIn& config, Algorithm chosen, double chosen_alpha) {
    reset();
    algorithm = chosen;
    alpha = chosen_alpha;
    building_floors = config.floors;
    elevator_count = config.elevator_count;
    std::copy(config.elevators, config.elevators + config.elevator_count, elevators);
    configured = true;
}

int Model::index_of(const char* id) const {
    for (int i = 0; i < elevator_count; ++i) {
        if (std::strcmp(elevators[i].id, id) == 0) return i;
    }
    return -1;
}

}  // namespace elevator
