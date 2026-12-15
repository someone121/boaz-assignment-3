// T005: line framer (feature 006, data-model.md LineFramer, FR-001, FR-014).
#include <unity.h>

#include <string>
#include <vector>

#include "core_limits.h"
#include "framer.h"

namespace {

struct Recorder : elevator::LineSink {
    std::vector<std::string> lines;
    int too_long = 0;

    void on_line(const char* line, std::size_t len) override { lines.emplace_back(line, len); }
    void on_line_too_long() override { ++too_long; }
};

elevator::LineFramer framer;
Recorder sink;

void feed(const std::string& data) { framer.feed(data.data(), data.size(), sink); }

}  // namespace

void setUp() {
    framer.reset();
    sink = Recorder{};
}
void tearDown() {}

static void test_line_split_over_several_feeds() {
    feed(R"({"src":)");
    feed("3,");
    TEST_ASSERT_EQUAL_size_t(0, sink.lines.size());
    feed("\"dst\":5}\n");
    TEST_ASSERT_EQUAL_size_t(1, sink.lines.size());
    TEST_ASSERT_EQUAL_STRING(R"({"src":3,"dst":5})", sink.lines[0].c_str());
}

static void test_several_lines_in_one_feed() {
    feed("a\nbb\nccc\nunfinished");
    TEST_ASSERT_EQUAL_size_t(3, sink.lines.size());
    TEST_ASSERT_EQUAL_STRING("a", sink.lines[0].c_str());
    TEST_ASSERT_EQUAL_STRING("bb", sink.lines[1].c_str());
    TEST_ASSERT_EQUAL_STRING("ccc", sink.lines[2].c_str());
    feed("\n");
    TEST_ASSERT_EQUAL_STRING("unfinished", sink.lines[3].c_str());
}

static void test_crlf_ending_is_stripped() {
    feed("one\r\ntwo\n");
    TEST_ASSERT_EQUAL_size_t(2, sink.lines.size());
    TEST_ASSERT_EQUAL_STRING("one", sink.lines[0].c_str());
    TEST_ASSERT_EQUAL_STRING("two", sink.lines[1].c_str());
}

static void test_empty_lines_are_ignored() {
    feed("\n\r\n\nx\n\n");
    TEST_ASSERT_EQUAL_size_t(1, sink.lines.size());
    TEST_ASSERT_EQUAL_STRING("x", sink.lines[0].c_str());
    TEST_ASSERT_EQUAL_INT(0, sink.too_long);
}

static void test_longest_line_is_accepted() {
    const std::string longest(elevator::MAX_LINE_BYTES, 'a');
    feed(longest + "\n" + longest + "\r\n");
    TEST_ASSERT_EQUAL_size_t(2, sink.lines.size());
    TEST_ASSERT_EQUAL_size_t(longest.size(), sink.lines[0].size());
    TEST_ASSERT_EQUAL_size_t(longest.size(), sink.lines[1].size());
    TEST_ASSERT_EQUAL_INT(0, sink.too_long);
}

static void test_over_long_line_is_dropped_whole_once() {
    feed(std::string(elevator::MAX_LINE_BYTES + 1, 'b') + "\n");
    TEST_ASSERT_EQUAL_INT(1, sink.too_long);
    TEST_ASSERT_EQUAL_size_t(0, sink.lines.size());

    // Much longer, in pieces: still one event, and nothing of it leaks into the next line.
    for (int i = 0; i < 5; ++i) feed(std::string(elevator::MAX_LINE_BYTES, 'c'));
    feed("tail\nnext\n");
    TEST_ASSERT_EQUAL_INT(2, sink.too_long);
    TEST_ASSERT_EQUAL_size_t(1, sink.lines.size());
    TEST_ASSERT_EQUAL_STRING("next", sink.lines[0].c_str());
}

static void test_one_byte_over_with_crlf_is_too_long() {
    feed(std::string(elevator::MAX_LINE_BYTES + 1, 'd') + "\r\n");
    TEST_ASSERT_EQUAL_INT(1, sink.too_long);
    TEST_ASSERT_EQUAL_size_t(0, sink.lines.size());
}

static void test_reset_drops_a_partial_line() {
    feed("partial");
    framer.reset();
    feed("whole\n");
    TEST_ASSERT_EQUAL_size_t(1, sink.lines.size());
    TEST_ASSERT_EQUAL_STRING("whole", sink.lines[0].c_str());
}

static void test_reset_ends_discarding() {
    feed(std::string(elevator::MAX_LINE_BYTES + 10, 'e'));
    TEST_ASSERT_EQUAL_INT(1, sink.too_long);
    framer.reset();  // a new client: its first line is framed normally
    feed("fresh\n");
    TEST_ASSERT_EQUAL_size_t(1, sink.lines.size());
    TEST_ASSERT_EQUAL_STRING("fresh", sink.lines[0].c_str());
}

static void test_limit_edges() {
    const std::string longest(elevator::MAX_LINE_BYTES, 'f');
    feed(longest + "\r\n");                                          // exactly MAX with CRLF
    feed(std::string(elevator::MAX_LINE_BYTES + 1, 'g') + "\n");     // MAX + 1 with LF
    feed(std::string(elevator::MAX_LINE_BYTES + 2, 'h') + "\r\n");   // MAX + 2 with CRLF
    TEST_ASSERT_EQUAL_size_t(1, sink.lines.size());
    TEST_ASSERT_EQUAL_size_t(longest.size(), sink.lines[0].size());
    TEST_ASSERT_EQUAL_INT(2, sink.too_long);
}

static void test_over_long_line_with_newline_in_its_own_chunk() {
    feed(std::string(elevator::MAX_LINE_BYTES, 'i'));
    feed(std::string(10, 'i'));
    feed("\n");
    feed("ok\n");
    TEST_ASSERT_EQUAL_INT(1, sink.too_long);
    TEST_ASSERT_EQUAL_size_t(1, sink.lines.size());
    TEST_ASSERT_EQUAL_STRING("ok", sink.lines[0].c_str());
}

static void test_carriage_return_edges_and_empty_feed() {
    feed("");
    feed("\r\n");          // a lone CR line is empty after stripping
    feed("abc\r\r\n");     // only one CR is the ending
    TEST_ASSERT_EQUAL_size_t(1, sink.lines.size());
    TEST_ASSERT_EQUAL_STRING("abc\r", sink.lines[0].c_str());
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_line_split_over_several_feeds);
    RUN_TEST(test_several_lines_in_one_feed);
    RUN_TEST(test_crlf_ending_is_stripped);
    RUN_TEST(test_empty_lines_are_ignored);
    RUN_TEST(test_longest_line_is_accepted);
    RUN_TEST(test_over_long_line_is_dropped_whole_once);
    RUN_TEST(test_one_byte_over_with_crlf_is_too_long);
    RUN_TEST(test_reset_drops_a_partial_line);
    RUN_TEST(test_reset_ends_discarding);
    RUN_TEST(test_limit_edges);
    RUN_TEST(test_over_long_line_with_newline_in_its_own_chunk);
    RUN_TEST(test_carriage_return_edges_and_empty_feed);
    return UNITY_END();
}
