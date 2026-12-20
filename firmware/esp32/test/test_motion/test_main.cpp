// T010: motion.h against Python's motion.py, bit for bit (research R4).
#include <unity.h>

#include <cstring>

#include "cases.h"
#include "motion.h"

void setUp() {}
void tearDown() {}

static bool same_bits(double a, double b) { return std::memcmp(&a, &b, sizeof a) == 0; }

static void test_every_case_matches_python() {
    int checked = 0;
    for (const MotionCase& c : kMotionCases) {
        TEST_ASSERT_TRUE(same_bits(c.travel_s, elevator::travel_time(c.distance, c.max_speed, c.acceleration)));
        TEST_ASSERT_TRUE(same_bits(c.stopping, elevator::stopping_distance(c.max_speed, c.acceleration)));
        ++checked;
    }
    TEST_ASSERT_TRUE(checked >= 20);
}

static void test_zero_distance_and_tolerance() {
    TEST_ASSERT_TRUE(same_bits(0.0, elevator::travel_time(0.0, 0.8, 0.3)));
    TEST_ASSERT_TRUE(elevator::STOP_TOLERANCE == 1e-9);
}

static void test_floor_distance_never_overflows() {
    TEST_ASSERT_TRUE(elevator::floor_distance(-2, 20) == 22.0);
    TEST_ASSERT_TRUE(elevator::floor_distance(20, -2) == 22.0);
    TEST_ASSERT_TRUE(elevator::floor_distance(INT32_MIN, INT32_MAX) == 4294967295.0);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_every_case_matches_python);
    RUN_TEST(test_zero_distance_and_tolerance);
    RUN_TEST(test_floor_distance_never_overflows);
    return UNITY_END();
}
