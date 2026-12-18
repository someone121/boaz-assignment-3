// T013: FCFS (feature 006; counterpart of dispatch/fcfs.py).
#include <unity.h>

#include "../support/builders.h"
#include "fcfs.h"

using namespace elevator;
using builders::request;
using builders::state;
using builders::with_persons;

static SimulationConfigIn config;
static Model model;
static FcfsDispatcher fcfs;
static int chosen;

void setUp() {
    config.elevator_count = 0;
    builders::add_elevator(config, "E10", 0, 20);
    builders::add_elevator(config, "E2", 0, 20);
    model.configure(config, Algorithm::Fcfs, 1.0);
    fcfs.configure(model);
    chosen = -1;
}
void tearDown() {}

static void test_free_time_adds_travel_and_doors_per_stop() {
    const ElevatorConfig& e = model.elevators[0];
    TEST_ASSERT_TRUE(FcfsDispatcher::free_time(e, state("E10", 4, {}, 10.0)) == 10.0);
    // 10 + (3+1) + 2, then + (2+1) + 2
    TEST_ASSERT_TRUE(FcfsDispatcher::free_time(e, state("E10", 0, {3, 5}, 10.0)) == 21.0);
}

static void test_first_free_wins() {
    const ElevatorStateIn states[] = {state("E10", 0, {9}), state("E2", 0, {3})};
    TEST_ASSERT_TRUE(fcfs.assign(request(1, 8), states, 2, &chosen) == AssignStatus::Ok);
    TEST_ASSERT_EQUAL_INT(1, chosen);
    TEST_ASSERT_TRUE(fcfs.last_decision().best == 6.0 && fcfs.last_decision().second == 12.0);
}

static void test_tie_goes_to_the_first_listed() {
    const ElevatorStateIn states[] = {state("E2", 0), state("E10", 9)};
    TEST_ASSERT_TRUE(fcfs.assign(request(1, 8), states, 2, &chosen) == AssignStatus::Ok);
    TEST_ASSERT_EQUAL_INT(0, chosen);
    TEST_ASSERT_TRUE(fcfs.last_decision().near_tie);
}

static void test_full_elevator_is_skipped() {
    const ElevatorStateIn states[] = {with_persons(state("E10", 0), 4), state("E2", 0, {3})};
    TEST_ASSERT_TRUE(fcfs.assign(request(1, 8), states, 2, &chosen) == AssignStatus::Ok);
    TEST_ASSERT_EQUAL_INT(1, chosen);
}

static void test_same_floor_is_answered_as_python_does() {
    const ElevatorStateIn states[] = {state("E10", 0), state("E2", 0)};
    TEST_ASSERT_TRUE(fcfs.assign(request(4, 4), states, 2, &chosen) == AssignStatus::Ok);
}

static void test_refusals() {
    const ElevatorStateIn states[] = {state("E10", 0), state("E2", 0)};
    TEST_ASSERT_TRUE(fcfs.assign(request(0, 30), states, 2, &chosen) == AssignStatus::NoElevator);
    TEST_ASSERT_TRUE(fcfs.assign(request(0, 3), states, 1, &chosen) == AssignStatus::StatesMismatch);
    FcfsDispatcher fresh;
    TEST_ASSERT_TRUE(fresh.assign(request(0, 3), states, 2, &chosen) == AssignStatus::NotConfigured);
    const ElevatorStateIn late[] = {state("E10", 0, {}, 1e308), state("E2", 0, {5}, 1e308)};
    model.elevators[1].door_open_s = model.elevators[1].door_close_s = 1e308;
    TEST_ASSERT_TRUE(fcfs.assign(request(0, 3), late, 2, &chosen) == AssignStatus::NotFinite);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_free_time_adds_travel_and_doors_per_stop);
    RUN_TEST(test_first_free_wins);
    RUN_TEST(test_tie_goes_to_the_first_listed);
    RUN_TEST(test_full_elevator_is_skipped);
    RUN_TEST(test_same_floor_is_answered_as_python_does);
    RUN_TEST(test_refusals);
    return UNITY_END();
}
