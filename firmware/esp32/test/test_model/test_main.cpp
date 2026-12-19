// T006: model types and Floors (feature 006, data-model.md Floors, ElevatorConfig, Model).
// Mirrors src/assignment_3/model/floors.py: a range is never expanded, a list is sorted
// and refuses repeats, membership is exact.
#include <unity.h>

#include <cstdint>
#include <cstring>
#include <string>
#include <type_traits>

#include "core_limits.h"
#include "model.h"

using elevator::Floors;
using elevator::FloorsStatus;

void setUp() {}
void tearDown() {}

static Floors floors;  // ~1 KB: kept off the stack, as on the board

static void test_range_membership_at_ends_and_outside() {
    TEST_ASSERT_TRUE(Floors::from_range(-2, 7, &floors) == FloorsStatus::Ok);
    TEST_ASSERT_TRUE(floors.contains(-2));
    TEST_ASSERT_TRUE(floors.contains(0));
    TEST_ASSERT_TRUE(floors.contains(7));
    TEST_ASSERT_FALSE(floors.contains(-3));
    TEST_ASSERT_FALSE(floors.contains(8));
}

static void test_single_floor_range_and_reversed_range() {
    TEST_ASSERT_TRUE(Floors::from_range(4, 4, &floors) == FloorsStatus::Ok);
    TEST_ASSERT_TRUE(floors.contains(4));
    TEST_ASSERT_FALSE(floors.contains(5));
    TEST_ASSERT_TRUE(Floors::from_range(5, 4, &floors) == FloorsStatus::Reversed);
}

static void test_range_is_never_expanded() {
    TEST_ASSERT_TRUE(Floors::from_range(-1000000, 1000000, &floors) == FloorsStatus::Ok);
    TEST_ASSERT_TRUE(floors.is_range);
    TEST_ASSERT_EQUAL_INT(0, floors.count);
    TEST_ASSERT_TRUE(floors.contains(999999));
    TEST_ASSERT_EQUAL_INT32(-1000000, floors.lowest);
    TEST_ASSERT_EQUAL_INT32(1000000, floors.highest);
}

static void test_list_in_any_order_is_sorted() {
    const std::int32_t given[] = {12, -1, 5, 0};
    TEST_ASSERT_TRUE(Floors::from_list(given, 4, &floors) == FloorsStatus::Ok);
    TEST_ASSERT_FALSE(floors.is_range);
    TEST_ASSERT_EQUAL_INT(4, floors.count);
    const std::int32_t sorted[] = {-1, 0, 5, 12};
    TEST_ASSERT_EQUAL_INT32_ARRAY(sorted, floors.listed, 4);
    TEST_ASSERT_EQUAL_INT32(-1, floors.lowest);
    TEST_ASSERT_EQUAL_INT32(12, floors.highest);
}

static void test_list_membership_is_exact() {
    const std::int32_t given[] = {0, 5, 12};
    TEST_ASSERT_TRUE(Floors::from_list(given, 3, &floors) == FloorsStatus::Ok);
    TEST_ASSERT_TRUE(floors.contains(0));
    TEST_ASSERT_TRUE(floors.contains(5));
    TEST_ASSERT_TRUE(floors.contains(12));
    TEST_ASSERT_FALSE(floors.contains(1));
    TEST_ASSERT_FALSE(floors.contains(11));
    TEST_ASSERT_FALSE(floors.contains(-1));
    TEST_ASSERT_FALSE(floors.contains(13));
}

static void test_list_refusals() {
    const std::int32_t repeated[] = {3, 1, 3};
    TEST_ASSERT_TRUE(Floors::from_list(repeated, 3, &floors) == FloorsStatus::Repeated);
    TEST_ASSERT_TRUE(Floors::from_list(repeated, 0, &floors) == FloorsStatus::Empty);

    static std::int32_t many[elevator::MAX_LIST_FLOORS + 1];
    for (int i = 0; i <= elevator::MAX_LIST_FLOORS; ++i) many[i] = i;
    TEST_ASSERT_TRUE(Floors::from_list(many, elevator::MAX_LIST_FLOORS + 1, &floors) ==
                     FloorsStatus::TooMany);
    TEST_ASSERT_TRUE(Floors::from_list(many, elevator::MAX_LIST_FLOORS, &floors) ==
                     FloorsStatus::Ok);
    TEST_ASSERT_TRUE(floors.contains(elevator::MAX_LIST_FLOORS - 1));
    TEST_ASSERT_FALSE(floors.contains(elevator::MAX_LIST_FLOORS));
}

static elevator::Model model;  // ~100 KB: static, as on the board

static void test_model_is_plain_static_data() {
    static_assert(std::is_trivially_copyable<elevator::Model>::value,
                  "the model owns no heap memory");
    TEST_ASSERT_TRUE(sizeof(elevator::Model) < 160u * 1024u);  // research R5 budget
}

static void test_model_reset_is_complete() {
    model.configured = true;
    model.elevator_count = 2;
    model.next_seq = 41;
    model.algorithm = elevator::Algorithm::Fcfs;
    model.alpha = 0.0;
    model.book[1].count = 7;
    std::strcpy(model.elevators[0].id, "E1");

    model.reset();

    TEST_ASSERT_FALSE(model.configured);
    TEST_ASSERT_EQUAL_INT(0, model.elevator_count);
    TEST_ASSERT_EQUAL_UINT32(0, model.next_seq);
    TEST_ASSERT_EQUAL_INT(0, model.book[1].count);
    TEST_ASSERT_EQUAL_STRING("", model.elevators[0].id);
    TEST_ASSERT_TRUE(model.algorithm == elevator::Algorithm::CostInsertion);
    TEST_ASSERT_EQUAL_DOUBLE(1.0, model.alpha);
}

static void test_index_of_compares_whole_ids_only() {
    model.reset();
    model.elevator_count = 3;
    std::strcpy(model.elevators[0].id, "E10");
    std::strcpy(model.elevators[1].id, "E2");
    std::strcpy(model.elevators[2].id, "E1");
    TEST_ASSERT_EQUAL_INT(2, model.index_of("E1"));
    TEST_ASSERT_EQUAL_INT(0, model.index_of("E10"));
    TEST_ASSERT_EQUAL_INT(1, model.index_of("E2"));
    TEST_ASSERT_EQUAL_INT(-1, model.index_of("E"));
    TEST_ASSERT_EQUAL_INT(-1, model.index_of("E100"));
    TEST_ASSERT_EQUAL_INT(-1, model.index_of(""));
}

static void test_refused_list_leaves_output_unchanged() {
    const std::int32_t good[] = {2, 4};
    TEST_ASSERT_TRUE(Floors::from_list(good, 2, &floors) == FloorsStatus::Ok);
    const std::int32_t repeated[] = {9, 1, 9};
    TEST_ASSERT_TRUE(Floors::from_list(repeated, 3, &floors) == FloorsStatus::Repeated);
    TEST_ASSERT_TRUE(Floors::from_list(repeated, -1, &floors) == FloorsStatus::Empty);
    TEST_ASSERT_EQUAL_INT(2, floors.count);
    TEST_ASSERT_EQUAL_INT32(2, floors.listed[0]);
    TEST_ASSERT_EQUAL_INT32(4, floors.listed[1]);
    TEST_ASSERT_TRUE(floors.contains(4));
    TEST_ASSERT_FALSE(floors.contains(9));
}

static void test_one_element_list_and_extreme_range() {
    const std::int32_t one[] = {-7};
    TEST_ASSERT_TRUE(Floors::from_list(one, 1, &floors) == FloorsStatus::Ok);
    TEST_ASSERT_TRUE(floors.contains(-7));
    TEST_ASSERT_FALSE(floors.contains(-6));
    TEST_ASSERT_TRUE(Floors::from_range(INT32_MIN, INT32_MAX, &floors) == FloorsStatus::Ok);
    TEST_ASSERT_EQUAL_INT(0, floors.count);  // a range after a list clears the list
    TEST_ASSERT_TRUE(floors.contains(INT32_MIN));
    TEST_ASSERT_TRUE(floors.contains(INT32_MAX));
}

static void test_reset_empties_every_floor_set() {
    const std::int32_t listed[] = {0, 3};
    TEST_ASSERT_TRUE(Floors::from_list(listed, 2, &model.elevators[0].floors) == FloorsStatus::Ok);
    TEST_ASSERT_TRUE(Floors::from_range(0, 9, &model.building_floors) == FloorsStatus::Ok);
    model.reset();
    TEST_ASSERT_TRUE(model.elevators[0].floors.is_range);
    TEST_ASSERT_EQUAL_INT(0, model.elevators[0].floors.count);
    TEST_ASSERT_EQUAL_INT32(0, model.elevators[0].floors.listed[0]);
    TEST_ASSERT_FALSE(model.elevators[0].floors.contains(0));
    TEST_ASSERT_FALSE(model.building_floors.contains(0));
    TEST_ASSERT_FALSE(model.elevators[15].floors.contains(0));
}

static void test_index_of_ignores_unused_slots_and_takes_longest_id() {
    model.reset();
    std::strcpy(model.elevators[0].id, "E1");
    std::strcpy(model.elevators[1].id, "STALE");  // beyond elevator_count
    model.elevator_count = 1;
    TEST_ASSERT_EQUAL_INT(-1, model.index_of("STALE"));
    const std::string longest(elevator::MAX_ID_BYTES, 'L');
    std::strcpy(model.elevators[0].id, longest.c_str());
    TEST_ASSERT_EQUAL_INT(0, model.index_of(longest.c_str()));
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_range_membership_at_ends_and_outside);
    RUN_TEST(test_single_floor_range_and_reversed_range);
    RUN_TEST(test_range_is_never_expanded);
    RUN_TEST(test_list_in_any_order_is_sorted);
    RUN_TEST(test_list_membership_is_exact);
    RUN_TEST(test_list_refusals);
    RUN_TEST(test_model_is_plain_static_data);
    RUN_TEST(test_model_reset_is_complete);
    RUN_TEST(test_index_of_compares_whole_ids_only);
    RUN_TEST(test_refused_list_leaves_output_unchanged);
    RUN_TEST(test_one_element_list_and_extreme_range);
    RUN_TEST(test_reset_empties_every_floor_set);
    RUN_TEST(test_index_of_ignores_unused_slots_and_takes_longest_id);
    return UNITY_END();
}
