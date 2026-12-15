// T003: floating-point guard and fixed limits (feature 006, research R2, R3, R5).
// The expected bits are Python's: (0.8).hex() == 0x1.999999999999ap-1, and so on.
#include <unity.h>

#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <limits>

#include "core_limits.h"
#include "fp_guard.h"

void setUp() {}
void tearDown() {}

static std::uint64_t bits(double value) {
    std::uint64_t out = 0;
    std::memcpy(&out, &value, sizeof out);
    return out;
}

static void assert_same_bits(double expected, double actual) {
    TEST_ASSERT_EQUAL_HEX64(bits(expected), bits(actual));
}

static void test_strtod_gives_pythons_doubles() {
    // volatile pointers: the library's strtod runs, not a compile-time evaluation.
    const char* volatile texts[] = {"0.8", "1.2", "0.3"};
    assert_same_bits(0x1.999999999999ap-1, std::strtod(texts[0], nullptr));
    assert_same_bits(0x1.3333333333333p+0, std::strtod(texts[1], nullptr));
    assert_same_bits(0x1.3333333333333p-2, std::strtod(texts[2], nullptr));
}

static void test_doubles_are_ieee754() {
    TEST_ASSERT_TRUE(std::numeric_limits<double>::is_iec559);
}

static void test_sum_is_rounded_to_double_not_extended() {
    volatile double a = 0.1;
    volatile double b = 0.2;
    assert_same_bits(0x1.3333333333334p-2, a + b);  // Python: (0.1 + 0.2).hex()
}

static void test_multiply_add_is_not_fused() {
    // (1 + 2^-30)^2 - 1: separate rounding gives 2^-29; a fused multiply-add keeps 2^-60 too.
    volatile double a = 1.0 + 0x1p-30;
    double product = a * a;
    assert_same_bits(0x1p-29, product - 1.0);
}

static void test_self_test_passes_on_this_target() {
    TEST_ASSERT_TRUE(elevator::fp_self_test());
}

static void test_limits_match_research_r5() {
    TEST_ASSERT_EQUAL_INT(16, elevator::MAX_ELEVATORS);
    TEST_ASSERT_EQUAL_INT(256, elevator::MAX_LIST_FLOORS);
    TEST_ASSERT_EQUAL_INT(256, elevator::MAX_QUEUE);
    TEST_ASSERT_EQUAL_INT(64, elevator::MAX_REMEMBERED_PER_ELEVATOR);  // Python's constant
    TEST_ASSERT_EQUAL_INT(63, elevator::MAX_ID_BYTES);                 // parity-vectors rule 9
    TEST_ASSERT_EQUAL_INT(64, elevator::ID_BUFFER_BYTES);              // id plus terminator
    TEST_ASSERT_EQUAL_INT(8192, elevator::MAX_LINE_BYTES);
    TEST_ASSERT_EQUAL_INT(3 * 8192, elevator::QUOTED_LINE_BYTES);      // research R2 worst case
    TEST_ASSERT_EQUAL_INT(64 * 1024, elevator::JSON_ARENA_BYTES);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_strtod_gives_pythons_doubles);
    RUN_TEST(test_doubles_are_ieee754);
    RUN_TEST(test_sum_is_rounded_to_double_not_extended);
    RUN_TEST(test_multiply_add_is_not_fused);
    RUN_TEST(test_self_test_passes_on_this_target);
    RUN_TEST(test_limits_match_research_r5);
    return UNITY_END();
}
