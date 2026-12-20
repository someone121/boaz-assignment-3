// T012: the stop planner against Python's sweep.py (feature 006, research R4): the same
// stops in the same order, and the same times bit for bit.
#include <unity.h>

#include <cstring>

#include "../support/builders.h"
#include "cases.h"
#include "sweep.h"

using namespace elevator;

static SimulationConfigIn example;
static StopPlan plan;
static PlannedStop stops[MAX_PLAN_STOPS];

void setUp() {  // E1 and E2 of contracts/example.config.json
    example.elevator_count = 0;
    builders::add_elevator(example, "E1", -2, 20);
    ElevatorConfig& e1 = example.elevators[0];
    e1.max_speed_floors_per_s = 0.8;
    e1.acceleration_floors_per_s2 = 0.3;
    e1.door_open_s = 2.0;
    e1.door_close_s = 2.5;
    e1.boarding_time_s.mean = 1.2;
    builders::add_elevator(example, "E2", 0, 20);
    ElevatorConfig& e2 = example.elevators[1];
    const std::int32_t floors[] = {0, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20};
    Floors::from_list(floors, 12, &e2.floors);
    e2.max_speed_floors_per_s = 1.2;
    e2.acceleration_floors_per_s2 = 0.4;
    e2.door_open_s = 1.8;
    e2.door_close_s = 2.2;
    e2.boarding_time_s.mean = 1.0;
}
void tearDown() {}

static bool same_bits(double a, double b) { return std::memcmp(&a, &b, sizeof a) == 0; }

static void test_every_plan_matches_python() {
    int checked = 0;
    for (const SweepCase& c : kSweepCases) {
        TEST_ASSERT_TRUE_MESSAGE(
            estimate_plan(example.elevators[c.elevator], c.start_floor, c.start_dir, c.start_time,
                          c.riders, c.rider_count, c.waiting, c.waiting_count, &plan,
                          stops) == PlanStatus::Ok,
            c.name);
        TEST_ASSERT_EQUAL_INT_MESSAGE(c.stop_count, plan.stop_count, c.name);
        for (int i = 0; i < c.stop_count; ++i) {
            TEST_ASSERT_EQUAL_INT_MESSAGE(c.stops[i].floor, stops[i].floor, c.name);
            TEST_ASSERT_EQUAL_INT_MESSAGE(c.stops[i].alighting, stops[i].alighting, c.name);
            TEST_ASSERT_EQUAL_INT_MESSAGE(c.stops[i].boarding, stops[i].boarding, c.name);
            TEST_ASSERT_TRUE_MESSAGE(same_bits(c.stops[i].arrive_s, stops[i].arrive_s), c.name);
            TEST_ASSERT_TRUE_MESSAGE(same_bits(c.stops[i].open_s, stops[i].open_s), c.name);
            TEST_ASSERT_TRUE_MESSAGE(same_bits(c.stops[i].depart_s, stops[i].depart_s), c.name);
        }
        const int passengers = c.rider_count + c.waiting_count;
        TEST_ASSERT_EQUAL_INT_MESSAGE(passengers, plan.dropoff_count, c.name);
        for (int i = 0; i < passengers; ++i) {
            double time_s = 0.0;
            TEST_ASSERT_TRUE_MESSAGE(plan.dropoff_of(c.dropoffs[i].seq, &time_s), c.name);
            TEST_ASSERT_TRUE_MESSAGE(same_bits(c.dropoffs[i].time_s, time_s), c.name);
        }
        ++checked;
    }
    TEST_ASSERT_TRUE(checked >= 15);
}

static void test_refusals() {
    const WaitingPassenger same_floor[] = {{0, 12, 12}};
    const WaitingPassenger unserved[] = {{0, 12, 5}};
    const Rider unserved_rider[] = {{0, 5}};
    const ElevatorConfig& e2 = example.elevators[1];
    TEST_ASSERT_TRUE(estimate_plan(e2, 0, Direction::None, 0.0, nullptr, 0, same_floor, 1, &plan) ==
                     PlanStatus::SameFloor);
    TEST_ASSERT_TRUE(estimate_plan(e2, 0, Direction::None, 0.0, nullptr, 0, unserved, 1, &plan) ==
                     PlanStatus::FloorNotServed);
    TEST_ASSERT_TRUE(estimate_plan(e2, 0, Direction::None, 0.0, unserved_rider, 1, nullptr, 0, &plan) ==
                     PlanStatus::FloorNotServed);
    TEST_ASSERT_TRUE(estimate_plan(e2, 0, Direction::None, 0.0, unserved_rider, MAX_PLANNED + 1, nullptr,
                                   0, &plan) == PlanStatus::TooMany);
}

static void test_the_fullest_plan_fits() {
    static WaitingPassenger waiting[MAX_PLANNED];
    for (int i = 0; i < MAX_PLANNED; ++i) {
        waiting[i] = {static_cast<std::uint32_t>(i), i % 20, (i + 7) % 20};
    }
    TEST_ASSERT_TRUE(estimate_plan(example.elevators[0], 3, Direction::Up, 0.0, nullptr, 0, waiting,
                                   MAX_PLANNED, &plan, stops) == PlanStatus::Ok);
    TEST_ASSERT_EQUAL_INT(MAX_PLANNED, plan.dropoff_count);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_every_plan_matches_python);
    RUN_TEST(test_refusals);
    RUN_TEST(test_the_fullest_plan_fits);
    return UNITY_END();
}
