// T011: the rules every algorithm shares (feature 006; counterpart of dispatch/common.py).
#include <unity.h>

#include <cmath>

#include "../support/builders.h"
#include "common.h"

using namespace elevator;
using builders::request;
using builders::state;
using builders::with_persons;

static SimulationConfigIn config;
static Model model;
static const ElevatorStateIn* ordered[MAX_ELEVATORS];

void setUp() {  // E10 is listed before E2, so text order and config order differ
    config.elevator_count = 0;
    builders::add_elevator(config, "E10", 0, 20);
    builders::add_elevator(config, "E2", 0, 20);
    builders::add_elevator(config, "LOW", 0, 5);
    model.configure(config, Algorithm::Fcfs, 1.0);
}
void tearDown() {}

static void test_states_are_ordered_by_config() {
    const ElevatorStateIn states[] = {state("LOW", 1), state("E10", 2), state("E2", 3)};
    TEST_ASSERT_TRUE(index_states(model, states, 3, ordered));
    TEST_ASSERT_EQUAL_INT(2, ordered[0]->floor);
    TEST_ASSERT_EQUAL_INT(3, ordered[1]->floor);
    TEST_ASSERT_EQUAL_INT(1, ordered[2]->floor);
}

static void test_wrong_states_are_refused() {
    const ElevatorStateIn unknown[] = {state("E10", 0), state("E2", 0), state("E3", 0)};
    const ElevatorStateIn duplicate[] = {state("E10", 0), state("E2", 0), state("E2", 0)};
    const ElevatorStateIn extra[] = {state("E10", 0), state("E2", 0), state("LOW", 0), state("E2", 0)};
    TEST_ASSERT_FALSE(index_states(model, unknown, 3, ordered));
    TEST_ASSERT_FALSE(index_states(model, duplicate, 3, ordered));
    TEST_ASSERT_FALSE(index_states(model, unknown, 2, ordered));  // LOW is missing
    TEST_ASSERT_FALSE(index_states(model, extra, 4, ordered));
}

static void test_room_needs_both_limits() {
    ElevatorStateIn s = state("E10", 0);
    TEST_ASSERT_TRUE(has_room(model.elevators[0], s));  // absent counts as room
    TEST_ASSERT_TRUE(has_room(model.elevators[0], with_persons(s, 3)));
    TEST_ASSERT_FALSE(has_room(model.elevators[0], with_persons(s, 4)));
    s.has_load_kg = true;
    s.load_kg = 299.5;
    TEST_ASSERT_TRUE(has_room(model.elevators[0], s));
    s.load_kg = 300.0;
    TEST_ASSERT_FALSE(has_room(model.elevators[0], s));
}

static void test_direction_is_the_first_other_floor() {
    TEST_ASSERT_TRUE(direction(state("E2", 5)) == Direction::None);
    TEST_ASSERT_TRUE(direction(state("E2", 5, {5})) == Direction::None);
    TEST_ASSERT_TRUE(direction(state("E2", 5, {5, 8, 1})) == Direction::Up);
    TEST_ASSERT_TRUE(direction(state("E2", 5, {1, 8})) == Direction::Down);
}

static void expect_candidates(const CandidateList& list, std::initializer_list<int> expected) {
    TEST_ASSERT_EQUAL_INT(static_cast<int>(expected.size()), list.count);
    int i = 0;
    for (int index : expected) TEST_ASSERT_EQUAL_INT(index, list.index[i++]);
}

static void test_candidates_serve_both_floors_and_prefer_room() {
    ElevatorStateIn states[] = {state("E10", 0), state("E2", 0), state("LOW", 0)};
    TEST_ASSERT_TRUE(index_states(model, states, 3, ordered));
    expect_candidates(candidates(model, request(0, 5), ordered), {0, 1, 2});
    expect_candidates(candidates(model, request(0, 6), ordered), {0, 1});
    expect_candidates(candidates(model, request(6, 0), ordered), {0, 1});
    expect_candidates(candidates(model, request(0, 21), ordered), {});
    states[0] = with_persons(states[0], 4);
    expect_candidates(candidates(model, request(0, 6), ordered), {1});
    states[1] = with_persons(states[1], 4);  // all eligible full: every eligible one again
    expect_candidates(candidates(model, request(0, 6), ordered), {0, 1});
}

static void test_smallest_score_wins_and_ties_go_to_config_order() {
    const double scores[] = {3.0, 1.0, 1.0};
    TEST_ASSERT_EQUAL_INT(1, pick_min(scores, 3));
    const double tie[] = {2.0, 2.0};
    TEST_ASSERT_EQUAL_INT(0, pick_min(tie, 2));  // E10 before E2, although "E2" < "E10" is false
}

static void test_decision_reports_the_two_best() {
    Decision d;
    const double scores[] = {4.0, 2.0, 3.0};
    TEST_ASSERT_TRUE(make_decision(scores, 3, &d));
    TEST_ASSERT_TRUE(d.best == 2.0 && d.second == 3.0 && d.has_second && !d.near_tie);
    const double tie[] = {0.0, 0.0};
    TEST_ASSERT_TRUE(make_decision(tie, 2, &d));
    TEST_ASSERT_TRUE(d.near_tie);
    TEST_ASSERT_TRUE(make_decision(scores, 1, &d));
    TEST_ASSERT_TRUE(!d.has_second && !d.near_tie);
    const double bad[] = {1.0, HUGE_VAL};
    TEST_ASSERT_FALSE(make_decision(bad, 2, &d));
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_states_are_ordered_by_config);
    RUN_TEST(test_wrong_states_are_refused);
    RUN_TEST(test_room_needs_both_limits);
    RUN_TEST(test_direction_is_the_first_other_floor);
    RUN_TEST(test_candidates_serve_both_floors_and_prefer_room);
    RUN_TEST(test_smallest_score_wins_and_ties_go_to_config_order);
    RUN_TEST(test_decision_reports_the_two_best);
    return UNITY_END();
}
