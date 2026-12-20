// Floating-point guard of the dispatch core (feature 006, research R2 and R3).
//
// The board must compute exactly the doubles Python computes (parity-vectors.md rules
// 1-7). Two layers protect that:
//   - at compile time, a target that evaluates doubles in wider registers (for example
//     32-bit x87) or does not use IEEE-754 doubles fails to build;
//   - at run time, fp_self_test() checks parsing, rounding, fused multiply-add and the
//     square root on the real target. The board runs it at boot (task T020).
#pragma once

#include <cfloat>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <limits>

static_assert(FLT_EVAL_METHOD == 0,
              "doubles must be evaluated as doubles (no x87 extended precision); "
              "use a 64-bit host compiler (quickstart section 0)");
static_assert(std::numeric_limits<double>::is_iec559, "doubles must be IEEE-754 binary64");
static_assert(sizeof(double) == 8, "doubles must be 64-bit");

namespace elevator {

namespace fp_detail {

inline bool same_bits(double a, double b) {
    std::uint64_t x = 0;
    std::uint64_t y = 0;
    std::memcpy(&x, &a, sizeof x);
    std::memcpy(&y, &b, sizeof y);
    return x == y;
}

}  // namespace fp_detail

/// Checks, on the running target, that doubles behave exactly as in Python.
///
/// Returns true when every check passes: decimal parsing is correctly rounded, sums
/// are rounded to double, a multiply followed by an add is not fused, and std::sqrt
/// is correctly rounded. Uses no heap and no I/O.
inline bool fp_self_test() {
    using fp_detail::same_bits;
    // Parsing: Python's (0.8).hex(), (1.2).hex(), (0.3).hex(). The volatile pointers keep
    // a compiler from evaluating strtod at build time, so the target's own libc is tested.
    const char* volatile point_eight = "0.8";
    const char* volatile one_point_two = "1.2";
    const char* volatile point_three = "0.3";
    if (!same_bits(std::strtod(point_eight, nullptr), 0x1.999999999999ap-1)) return false;
    if (!same_bits(std::strtod(one_point_two, nullptr), 0x1.3333333333333p+0)) return false;
    if (!same_bits(std::strtod(point_three, nullptr), 0x1.3333333333333p-2)) return false;
    // volatile keeps the compiler from folding the arithmetic at build time.
    volatile double tenth = 0.1;
    volatile double fifth = 0.2;
    if (!same_bits(tenth + fifth, 0x1.3333333333334p-2)) return false;
    // (1 + 2^-30)^2 - 1 is 2^-29 when the product is rounded before the subtraction; a fused
    // multiply-add gives 2^-29 + 2^-60. This only bites on a target with FMA instructions
    // (an x86-64 host built with -mfma and contraction on); the ESP32-S3 computes doubles
    // in software and never fuses them. -ffp-contract=off is the real protection.
    volatile double near_one = 1.0 + 0x1p-30;
    const double product = near_one * near_one;
    if (!same_bits(product - 1.0, 0x1p-29)) return false;
    // Python: math.sqrt(2.0).hex().
    volatile double two = 2.0;
    if (!same_bits(std::sqrt(two), 0x1.6a09e667f3bcdp+0)) return false;
    return true;
}

}  // namespace elevator
