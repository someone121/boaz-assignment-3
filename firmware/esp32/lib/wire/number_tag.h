// Number quoting before ArduinoJson (feature 006, research R2).
//
// ArduinoJson 7.2+ may store a short decimal as a 32-bit float, and its conversion is
// not documented as correctly rounded, so it cannot give Python's exact double. This
// pass rewrites every JSON number outside a string as a JSON string holding the same
// text (0.8 becomes "0.8"). The message reader then converts that text with strtod,
// which is correctly rounded on both targets.
#pragma once

#include <cstddef>
#include <cstdint>

namespace elevator {

/// Result of quote_numbers().
enum class QuoteStatus : std::uint8_t {
    Ok,         ///< The quoted copy is in the output buffer.
    BadNumber,  ///< A number token breaks the strict JSON grammar, or an unknown bare word.
    TooLong,    ///< The quoted copy does not fit the output buffer.
};

/// Returns true when text[0, len) is exactly one JSON number:
/// -?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?
bool is_json_number(const char* text, std::size_t len);

/// Copies in[0, in_len) to out, quoting every number outside a string.
///
/// Text inside strings (escapes included) and the literals true, false and null are
/// copied unchanged; the JSON structure itself is left for ArduinoJson to check. Any
/// other bare word outside a string (NaN, Infinity, ...) is a bad number, and so is a NUL
/// byte anywhere (it would cut the line short for C-string readers). Tokens glued together
/// (1true, 1"a") are copied as they are; ArduinoJson rejects them afterwards. On Ok, out
/// holds the copy followed by a terminator, *out_len its length without the
/// terminator. On failure the content of out is unspecified. Uses no heap.
QuoteStatus quote_numbers(const char* in, std::size_t in_len, char* out, std::size_t out_capacity,
                          std::size_t* out_len);

}  // namespace elevator
