// Smoke test for the host (native) environment (feature 006, task T001).
// Proves the Unity runner, the C++17 standard and IEEE-754 doubles are in place
// before any real module is written.
#include <unity.h>

#include <limits>

void setUp() {}
void tearDown() {}

static void test_toolchain_is_cpp17_with_ieee_doubles() {
    TEST_ASSERT_TRUE(__cplusplus >= 201703L);
    TEST_ASSERT_TRUE(std::numeric_limits<double>::is_iec559);
    TEST_ASSERT_EQUAL_INT(8, static_cast<int>(sizeof(double)));
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_toolchain_is_cpp17_with_ieee_doubles);
    return UNITY_END();
}
