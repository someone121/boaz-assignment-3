// T015: CostInsertion and its passenger book (feature 006; counterpart of
// dispatch/cost_insertion.py; data-model.md "RememberedPassenger").
#include <unity.h>

#include "../support/builders.h"
#include "cost_insertion.h"

using namespace elevator;
using builders::request;
using builders::state;
using builders::with_persons;

static SimulationConfigIn config;
static Model model;
static CostInsertionDispatcher costins;
static PassengerBook book;
static int chosen;

static void configure(double alpha) {
    model.configure(config, Algorithm::CostInsertion, alpha);
    costins.configure(model);
}

void setUp() {
    config.elevator_count = 0;
    builders::add_elevator(config, "E10", 0, 20);
    builders::add_elevator(config, "E2", 0, 20);
    configure(1.0);
    book = PassengerBook();
    chosen = -1;
}
void tearDown() {}

static RememberedPassenger passenger(std::uint32_t seq, int src, int dst, Phase phase = Phase::Waiting) {
    RememberedPassenger p;
    p.seq = seq;
    p.src = src;
    p.dst = dst;
    p.phase = phase;
    return p;
}

static void test_the_65th_drops_the_earliest() {
    for (int i = 0; i < MAX_REMEMBERED_PER_ELEVATOR; ++i) book_add(book, passenger(i, 1, 2));
    TEST_ASSERT_EQUAL_INT(64, book.count);
    TEST_ASSERT_EQUAL_UINT32(0, book.entries[0].seq);
    book_add(book, passenger(64, 3, 4));
    TEST_ASSERT_EQUAL_INT(64, book.count);
    TEST_ASSERT_EQUAL_UINT32(1, book.entries[0].seq);
    TEST_ASSERT_EQUAL_UINT32(64, book.entries[63].seq);
}

static void test_reconcile_removes_delivered_and_reclassifies() {
    book_add(book, passenger(0, 1, 9));                 // delivered: 9 is not in the queue
    book_add(book, passenger(1, 3, 7));                 // still waiting: 3 comes before 7
    book_add(book, passenger(2, 2, 7));                 // picked up: no 2 left
    book_add(book, passenger(3, 3, 7, Phase::Riding));  // back to waiting
    book_add(book, passenger(4, 7, 3));                 // 7 comes only after 3
    book_reconcile(book, state("E10", 0, {3, 7}));
    TEST_ASSERT_EQUAL_INT(4, book.count);
    TEST_ASSERT_EQUAL_UINT32(1, book.entries[0].seq);
    TEST_ASSERT_TRUE(book.entries[0].phase == Phase::Waiting);
    TEST_ASSERT_TRUE(book.entries[1].phase == Phase::Riding);
    TEST_ASSERT_TRUE(book.entries[2].phase == Phase::Waiting);
    TEST_ASSERT_TRUE(book.entries[3].phase == Phase::Riding);
    book_reconcile(book, state("E10", 0, {3, 7, 3}));  // a later 3 makes 7->3 possible again
    TEST_ASSERT_TRUE(book.entries[3].phase == Phase::Waiting);
    book_reconcile(book, state("E10", 0));
    TEST_ASSERT_EQUAL_INT(0, book.count);
}

static void test_persons_drops_the_earliest_riders_only() {
    book_add(book, passenger(0, 1, 7));
    book_add(book, passenger(1, 3, 7));
    book_add(book, passenger(2, 2, 7));
    const ElevatorStateIn s = state("E10", 0, {3, 7});  // 0 and 2 ride, 1 waits
    book_reconcile(book, s);
    TEST_ASSERT_EQUAL_INT(3, book.count);  // persons absent: nobody is dropped
    book_reconcile(book, with_persons(s, 1));
    TEST_ASSERT_EQUAL_INT(2, book.count);
    TEST_ASSERT_EQUAL_UINT32(1, book.entries[0].seq);
    TEST_ASSERT_EQUAL_UINT32(2, book.entries[1].seq);
    book_reconcile(book, with_persons(s, -3));  // a negative count means none
    TEST_ASSERT_EQUAL_INT(1, book.count);
    TEST_ASSERT_EQUAL_UINT32(1, book.entries[0].seq);
}

static void test_answer_is_remembered_with_one_counter() {
    const ElevatorStateIn first[] = {state("E10", 0), state("E2", 9)};
    TEST_ASSERT_TRUE(costins.assign(request(0, 5), first, 2, &chosen) == AssignStatus::Ok);
    TEST_ASSERT_EQUAL_INT(0, chosen);
    const ElevatorStateIn second[] = {state("E10", 0, {0, 5}), state("E2", 9)};
    TEST_ASSERT_TRUE(costins.assign(request(9, 12), second, 2, &chosen) == AssignStatus::Ok);
    TEST_ASSERT_EQUAL_INT(1, chosen);
    TEST_ASSERT_EQUAL_INT(1, model.book[0].count);
    TEST_ASSERT_EQUAL_INT(1, model.book[1].count);
    TEST_ASSERT_EQUAL_UINT32(1, model.book[1].entries[0].seq);
    TEST_ASSERT_EQUAL_UINT32(2, model.next_seq);
}

static void test_a_refusal_has_still_reconciled() {
    book_add(model.book[0], passenger(0, 0, 5));
    book_add(model.book[1], passenger(1, 0, 5));
    model.next_seq = 2;
    const ElevatorStateIn states[] = {state("E10", 5), state("E2", 0, {0, 5})};
    TEST_ASSERT_TRUE(costins.assign(request(0, 30), states, 2, &chosen) == AssignStatus::NoElevator);
    TEST_ASSERT_EQUAL_INT(0, model.book[0].count);
    TEST_ASSERT_EQUAL_INT(1, model.book[1].count);
    TEST_ASSERT_EQUAL_UINT32(2, model.next_seq);
    // Wrong states are refused before anything changes.
    TEST_ASSERT_TRUE(costins.assign(request(0, 3), states, 1, &chosen) == AssignStatus::StatesMismatch);
    TEST_ASSERT_EQUAL_INT(1, model.book[1].count);
}

static void test_same_floor_gets_no_answer_and_is_not_remembered() {
    const ElevatorStateIn states[] = {state("E10", 0), state("E2", 0)};
    TEST_ASSERT_TRUE(costins.assign(request(4, 4), states, 2, &chosen) == AssignStatus::SameFloor);
    TEST_ASSERT_EQUAL_INT(0, model.book[0].count + model.book[1].count);
    TEST_ASSERT_EQUAL_UINT32(0, model.next_seq);
}

// Three riders go from 0 to 10 in E10; E2 is idle at 17. A new 5 -> 8 trip costs 14 s in E10
// and delays each rider by 8 s, or costs 21 s in E2.
static int choose_with_alpha(double alpha) {
    configure(alpha);
    for (int i = 0; i < 3; ++i) book_add(model.book[0], passenger(i, 0, 10));
    model.next_seq = 3;
    const ElevatorStateIn states[] = {with_persons(state("E10", 0, {10}), 3), state("E2", 17)};
    TEST_ASSERT_TRUE(costins.assign(request(5, 8), states, 2, &chosen) == AssignStatus::Ok);
    return chosen;
}

static void test_alpha_weighs_the_delay_of_others() {
    TEST_ASSERT_EQUAL_INT(0, choose_with_alpha(0.0));
    TEST_ASSERT_TRUE(costins.last_decision().best == 14.0 && costins.last_decision().second == 21.0);
    TEST_ASSERT_EQUAL_INT(1, choose_with_alpha(1.0));
    TEST_ASSERT_TRUE(costins.last_decision().best == 21.0 && costins.last_decision().second == 38.0);
}

static void test_overflow_gets_no_answer_and_is_not_remembered() {
    for (int i = 0; i < 2; ++i) model.elevators[i].door_open_s = model.elevators[i].door_close_s = 1e308;
    const ElevatorStateIn states[] = {state("E10", 0), state("E2", 0)};
    TEST_ASSERT_TRUE(costins.assign(request(0, 5), states, 2, &chosen) == AssignStatus::NotFinite);
    TEST_ASSERT_EQUAL_INT(0, model.book[0].count + model.book[1].count);
    TEST_ASSERT_EQUAL_UINT32(0, model.next_seq);
}

static void test_not_configured() {
    const ElevatorStateIn states[] = {state("E10", 0), state("E2", 0)};
    CostInsertionDispatcher fresh;
    TEST_ASSERT_TRUE(fresh.assign(request(0, 3), states, 2, &chosen) == AssignStatus::NotConfigured);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_the_65th_drops_the_earliest);
    RUN_TEST(test_reconcile_removes_delivered_and_reclassifies);
    RUN_TEST(test_persons_drops_the_earliest_riders_only);
    RUN_TEST(test_answer_is_remembered_with_one_counter);
    RUN_TEST(test_a_refusal_has_still_reconciled);
    RUN_TEST(test_same_floor_gets_no_answer_and_is_not_remembered);
    RUN_TEST(test_alpha_weighs_the_delay_of_others);
    RUN_TEST(test_overflow_gets_no_answer_and_is_not_remembered);
    RUN_TEST(test_not_configured);
    return UNITY_END();
}
