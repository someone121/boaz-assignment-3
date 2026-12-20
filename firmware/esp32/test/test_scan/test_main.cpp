// T014: SCAN (feature 006; counterpart of dispatch/scan.py).
#include <unity.h>

#include "../support/builders.h"
#include "scan.h"

using namespace elevator;
using builders::request;
using builders::state;

static SimulationConfigIn config;
static Model model;
static ScanDispatcher scan;

void setUp() {
    config.elevator_count = 0;
    builders::add_elevator(config, "E10", 0, 20);
    builders::add_elevator(config, "E2", 0, 20);
    model.configure(config, Algorithm::Scan, 1.0);
    scan.configure(model);
}
void tearDown() {}

static int choose(const ElevatorStateIn& first, const ElevatorStateIn& second, int src, int dst = 0) {
    const ElevatorStateIn states[] = {first, second};
    int chosen = -1;
    TEST_ASSERT_TRUE(scan.assign(request(src, dst), states, 2, &chosen) == AssignStatus::Ok);
    return chosen;
}

static void test_moving_toward_beats_a_nearer_idle_one() {
    TEST_ASSERT_EQUAL_INT(1, choose(state("E10", 6), state("E2", 1, {9}), 6));
    TEST_ASSERT_EQUAL_INT(1, choose(state("E10", 6), state("E2", 12, {3}), 6));
}

static void test_nearest_of_the_moving_group() {
    TEST_ASSERT_EQUAL_INT(1, choose(state("E10", 1, {9}), state("E2", 4, {9}), 6));
}

static void test_an_elevator_that_passed_or_reached_the_source_is_not_moving_toward_it() {
    TEST_ASSERT_EQUAL_INT(0, choose(state("E10", 5), state("E2", 7, {9}), 4));
    // At the reported floor: neither moves toward it, so the nearest (distance 0) wins.
    TEST_ASSERT_EQUAL_INT(1, choose(state("E10", 5), state("E2", 6, {9}), 6));
}

static void test_nearest_fallback_ties_to_config_order() {
    TEST_ASSERT_EQUAL_INT(1, choose(state("E10", 0), state("E2", 9), 8));
    TEST_ASSERT_EQUAL_INT(0, choose(state("E10", 2), state("E2", 6), 4));
    TEST_ASSERT_TRUE(scan.last_decision().near_tie);
}

static void test_same_floor_is_answered_as_python_does() {
    TEST_ASSERT_EQUAL_INT(0, choose(state("E10", 4), state("E2", 9), 4, 4));
}

static void test_refusals() {
    const ElevatorStateIn states[] = {state("E10", 0), state("E2", 0)};
    int chosen = -1;
    TEST_ASSERT_TRUE(scan.assign(request(0, 30), states, 2, &chosen) == AssignStatus::NoElevator);
    TEST_ASSERT_TRUE(scan.assign(request(0, 3), states, 1, &chosen) == AssignStatus::StatesMismatch);
    ScanDispatcher fresh;
    TEST_ASSERT_TRUE(fresh.assign(request(0, 3), states, 2, &chosen) == AssignStatus::NotConfigured);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_moving_toward_beats_a_nearer_idle_one);
    RUN_TEST(test_nearest_of_the_moving_group);
    RUN_TEST(test_an_elevator_that_passed_or_reached_the_source_is_not_moving_toward_it);
    RUN_TEST(test_nearest_fallback_ties_to_config_order);
    RUN_TEST(test_same_floor_is_answered_as_python_does);
    RUN_TEST(test_refusals);
    return UNITY_END();
}
