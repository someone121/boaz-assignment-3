// Small builders shared by the algorithm tests (feature 006). Every elevator moves at
// 1 floor/s and 1 floor/s^2 with 1 s doors and 1 s mean boarding, so a trip of d >= 1
// floors takes d + 1 seconds and the expected times can be checked by hand.
#pragma once

#include <cstdint>
#include <cstring>
#include <initializer_list>

#include "contract_input.h"
#include "model.h"

namespace builders {

inline void add_elevator(elevator::SimulationConfigIn& config, const char* id, int lowest, int highest) {
    elevator::ElevatorConfig& e = config.elevators[config.elevator_count++];
    e = elevator::ElevatorConfig{};
    std::strcpy(e.id, id);
    elevator::Floors::from_range(lowest, highest, &e.floors);
    e.max_persons = 4;
    e.max_weight_kg = 300.0;
    e.door_open_s = e.door_close_s = 1.0;
    e.max_speed_floors_per_s = e.acceleration_floors_per_s2 = 1.0;
    e.boarding_time_s.mean = 1.0;
}

inline elevator::ElevatorStateIn state(const char* id, int floor, std::initializer_list<int> queue = {},
                                       double time_s = 0.0) {
    elevator::ElevatorStateIn s;
    std::strcpy(s.elevator_id, id);
    s.floor = floor;
    s.time_s = time_s;
    for (int stop : queue) s.queue[s.queue_len++] = stop;
    return s;
}

inline elevator::ElevatorStateIn with_persons(elevator::ElevatorStateIn s, int persons) {
    s.has_persons = true;
    s.persons = persons;
    return s;
}

inline elevator::RequestIn request(int src, int dst, double time_s = 0.0) {
    elevator::RequestIn r;
    std::strcpy(r.request_id, "r");
    r.src = src;
    r.dst = dst;
    r.time_s = time_s;
    return r;
}

}  // namespace builders
