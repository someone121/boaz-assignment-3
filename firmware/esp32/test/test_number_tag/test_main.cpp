// T004: number quoting before ArduinoJson (feature 006, research R2).
// Every JSON number outside a string becomes a string holding the same text, so the
// reader can convert it with strtod and get Python's exact double.
#include <unity.h>

#include <cstring>
#include <string>

#include "core_limits.h"
#include "number_tag.h"

using elevator::QuoteStatus;

void setUp() {}
void tearDown() {}

static char out[elevator::QUOTED_LINE_BYTES];

static QuoteStatus quote(const std::string& in, std::string* result, size_t capacity = sizeof out) {
    size_t len = 0;
    const QuoteStatus status = elevator::quote_numbers(in.data(), in.size(), out, capacity, &len);
    if (status == QuoteStatus::Ok) {
        TEST_ASSERT_EQUAL_size_t(std::strlen(out), len);
        result->assign(out, len);
    }
    return status;
}

static void assert_quoted(const char* in, const char* expected) {
    std::string result;
    TEST_ASSERT_TRUE_MESSAGE(quote(in, &result) == QuoteStatus::Ok, in);
    TEST_ASSERT_EQUAL_STRING(expected, result.c_str());
}

static void assert_bad_number(const char* in) {
    std::string result;
    TEST_ASSERT_TRUE_MESSAGE(quote(in, &result) == QuoteStatus::BadNumber, in);
}

static void test_numbers_outside_strings_are_quoted() {
    assert_quoted(R"({"a":0.8,"b":[1,-2,3e5]})", R"({"a":"0.8","b":["1","-2","3e5"]})");
    assert_quoted(R"({ "x" : -0.5e-3 , "y" : 2.5E+3 })", R"({ "x" : "-0.5e-3" , "y" : "2.5E+3" })");
    assert_quoted("[0,-0,10,1.25]", R"(["0","-0","10","1.25"])");
}

static void test_text_inside_strings_is_untouched() {
    assert_quoted(R"({"id":"a\"1\\2é 3.5","n":2})", R"({"id":"a\"1\\2é 3.5","n":"2"})");
    assert_quoted(R"({"request_id":"r-12","src":3})", R"({"request_id":"r-12","src":"3"})");
    assert_quoted(R"(["ends with backslash\\",7])", R"(["ends with backslash\\","7"])");
}

static void test_literals_are_untouched() {
    assert_quoted("[true,false,null,1]", R"([true,false,null,"1"])");
}

static void test_number_grammar_failures_are_bad_numbers() {
    const char* bad[] = {"[01]", "[1.]",  "[.5]",       "[+1]",        "[1e]", "[1e+]",
                         "[-]",  "[NaN]", "[Infinity]", "[-Infinity]", "[1x]", "[0x10]",
                         "[--1]"};
    for (const char* line : bad) {
        assert_bad_number(line);
    }
}

static void test_is_json_number_follows_the_grammar() {
    const char* good[] = {"0", "-0", "7", "10", "1.25", "1E5", "1e-7", "2.5E+3", "-0.0"};
    for (const char* text : good) {
        TEST_ASSERT_TRUE_MESSAGE(elevator::is_json_number(text, std::strlen(text)), text);
    }
    const char* bad[] = {"", "01", "1.", ".5", "+1", "1e", "-", "inf", "nan", "0x10", "1 ", " 1"};
    for (const char* text : bad) {
        TEST_ASSERT_FALSE_MESSAGE(elevator::is_json_number(text, std::strlen(text)), text);
    }
}

static void test_worst_case_line_fits_the_quoted_buffer() {
    // The longest line of one-digit queue entries: each "1," becomes "\"1\",".
    std::string line = R"({"queue":[1)";
    while (line.size() + 4 <= static_cast<size_t>(elevator::MAX_LINE_BYTES)) {
        line += ",1";
    }
    line += "]}";
    TEST_ASSERT_TRUE(line.size() <= static_cast<size_t>(elevator::MAX_LINE_BYTES));
    std::string result;
    TEST_ASSERT_TRUE(quote(line, &result) == QuoteStatus::Ok);
    TEST_ASSERT_TRUE(result.size() < static_cast<size_t>(elevator::QUOTED_LINE_BYTES));
}

static void test_copy_that_does_not_fit_is_too_long() {
    std::string result;
    TEST_ASSERT_TRUE(quote("[1,2,3]", &result, 8) == QuoteStatus::TooLong);  // needs 13 + 1
    TEST_ASSERT_TRUE(quote("[1]", &result, 5) == QuoteStatus::TooLong);      // needs 5 + 1
}

static void test_exact_fit_is_accepted() {
    std::string result;
    TEST_ASSERT_TRUE(quote("[1]", &result, 6) == QuoteStatus::Ok);  // 5 bytes and the terminator
    TEST_ASSERT_EQUAL_STRING(R"(["1"])", result.c_str());
}

static void test_string_edge_cases() {
    assert_quoted(R"(["a\"",1])", R"(["a\"","1"])");           // escaped quote, then a number
    assert_quoted(R"(["abc\)", R"(["abc\)");                    // backslash as the last byte
    assert_quoted(R"(["1)", R"(["1)");                          // unterminated: left to ArduinoJson
    assert_quoted(R"({"a":-0.5e+2})", R"({"a":"-0.5e+2"})");    // no spaces around the token
    assert_quoted(R"([1,[2],{"k":3}])", R"(["1",["2"],{"k":"3"}])");
}

static void test_glued_tokens_are_copied_for_arduinojson_to_refuse() {
    assert_quoted(R"([1true])", R"(["1"true])");
    assert_quoted(R"([1"a"])", R"(["1""a"])");
    assert_quoted("[true1]", R"([true"1"])");  // a bare word is letters only: true, then 1
    assert_bad_number("[e]");
}

static void test_nul_byte_is_refused_anywhere() {
    std::string result;
    TEST_ASSERT_TRUE(quote(std::string("{\"a\":1}\0junk", 12), &result) == QuoteStatus::BadNumber);
    TEST_ASSERT_TRUE(quote(std::string("[\"a\0b\"]", 7), &result) == QuoteStatus::BadNumber);
    TEST_ASSERT_TRUE(quote(std::string("[\"a\\\0\"]", 7), &result) == QuoteStatus::BadNumber);
}

static void test_capacity_edges() {
    std::string result;
    TEST_ASSERT_TRUE(quote("[12]", &result, 4) == QuoteStatus::TooLong);  // fails inside the token
    TEST_ASSERT_TRUE(quote("[12]", &result, 0) == QuoteStatus::TooLong);
    TEST_ASSERT_TRUE(quote("", &result, 1) == QuoteStatus::Ok);           // just the terminator
}

static void test_empty_line_is_ok() {
    std::string result = "unchanged";
    TEST_ASSERT_TRUE(quote("", &result) == QuoteStatus::Ok);
    TEST_ASSERT_EQUAL_STRING("", result.c_str());
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_numbers_outside_strings_are_quoted);
    RUN_TEST(test_text_inside_strings_is_untouched);
    RUN_TEST(test_literals_are_untouched);
    RUN_TEST(test_number_grammar_failures_are_bad_numbers);
    RUN_TEST(test_is_json_number_follows_the_grammar);
    RUN_TEST(test_worst_case_line_fits_the_quoted_buffer);
    RUN_TEST(test_copy_that_does_not_fit_is_too_long);
    RUN_TEST(test_exact_fit_is_accepted);
    RUN_TEST(test_string_edge_cases);
    RUN_TEST(test_glued_tokens_are_copied_for_arduinojson_to_refuse);
    RUN_TEST(test_nul_byte_is_refused_anywhere);
    RUN_TEST(test_capacity_edges);
    RUN_TEST(test_empty_line_is_ok);
    return UNITY_END();
}
