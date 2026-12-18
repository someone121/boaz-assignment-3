// T021: the console commands, replies and the show line (feature 006, contracts/console.md).
#include <unity.h>

#include <string>

#include "console.h"

using namespace elevator;

static Settings settings;
static BoardStatus status;
static bool changed;

void setUp() {
    settings = Settings();
    status = BoardStatus();
    changed = false;
}
void tearDown() {}

static std::string run(const std::string& line) {
    char reply[CONSOLE_REPLY_BYTES];
    changed = run_command(line.c_str(), settings, status, reply, sizeof reply);
    return reply;
}

static void expect(const char* expected, const std::string& line) {
    TEST_ASSERT_EQUAL_STRING_MESSAGE(expected, run(line).c_str(), line.c_str());
}

static void test_algo_stages_each_algorithm() {
    expect("ok: algo=scan (applies at next SimulationConfig)", "algo scan");
    TEST_ASSERT_TRUE(changed);
    TEST_ASSERT_TRUE(settings.pending);
    TEST_ASSERT_TRUE(settings.algorithm == Algorithm::Scan);
    expect("ok: algo=fcfs (applies at next SimulationConfig)", "algo fcfs");
    TEST_ASSERT_TRUE(settings.algorithm == Algorithm::Fcfs);
    expect("ok: algo=costins (applies at next SimulationConfig)", "algo costins");
    TEST_ASSERT_TRUE(settings.algorithm == Algorithm::CostInsertion);
}

static void test_keywords_ignore_case_and_extra_spaces() {
    expect("ok: algo=scan (applies at next SimulationConfig)", "  ALGO \t Scan  ");
    expect("ok: alpha=2 (applies at next SimulationConfig)", "Alpha 2");
}

static void test_alpha_is_stored_for_any_algorithm_and_shown_exactly() {
    settings.algorithm = Algorithm::Fcfs;
    expect("ok: alpha=0.10000000000000001 (applies at next SimulationConfig)", "alpha 0.1");
    TEST_ASSERT_TRUE(settings.alpha == 0.1);
    TEST_ASSERT_TRUE(changed && settings.pending);
    expect("ok: alpha=0 (applies at next SimulationConfig)", "alpha 0");
}

static void test_bad_values_change_nothing() {
    const char* const kAlpha = "error: alpha needs a finite number >= 0";
    for (const char* line : {"alpha -1", "alpha abc", "alpha 1e400", "alpha 0.5x", "alpha nan", "alpha inf",
                             "alpha", "alpha 1 2"}) {
        expect(kAlpha, line);
        TEST_ASSERT_FALSE(changed);
    }
    for (const char* line : {"algo lifo", "algo", "algo scan fcfs", "algo costinsertion"}) {
        expect("error: algo needs fcfs, scan or costins", line);
        TEST_ASSERT_FALSE(changed);
    }
    for (const char* line : {"reboot", "shows", "?", "show me", "help me"}) {
        expect("error: unknown command, try help", line);
        TEST_ASSERT_FALSE(changed);
    }
    TEST_ASSERT_FALSE(settings.pending);
    TEST_ASSERT_TRUE(settings.alpha == 1.0 && settings.algorithm == Algorithm::CostInsertion);
}

static void test_help_and_empty_line() {
    expect("commands: show | algo fcfs|scan|costins | alpha <number >= 0> | help", "help");
    expect("", "");
    expect("", "   ");
    TEST_ASSERT_FALSE(changed);
}

static void test_show_line() {
    expect("algo=costins alpha=1 applied_algo=costins applied_alpha=1 pending=no net=ap ssid= ip=0.0.0.0 "
           "port=0 client=no configured=no",
           "show");
    run("algo scan");
    run("alpha 0.1");
    status.applied_algorithm = Algorithm::Fcfs;
    status.applied_alpha = 0.5;
    status.net = "sta";
    status.ssid = "home";
    status.ip = "10.0.0.7";
    status.port = 5000;
    status.client = status.configured = true;
    expect("algo=scan alpha=0.10000000000000001 applied_algo=fcfs applied_alpha=0.5 pending=yes net=sta "
           "ssid=home ip=10.0.0.7 port=5000 client=yes configured=yes",
           "SHOW");
    TEST_ASSERT_FALSE(changed);
}

static std::string type(ConsoleInput& input, const std::string& text) {
    std::string lines;
    for (char c : text) {
        if (input.push(c)) lines += std::string("[") + input.line() + "]";
    }
    return lines;
}

static void test_input_collects_lines() {
    ConsoleInput input;
    TEST_ASSERT_EQUAL_STRING("[show][algo scan][]", type(input, "show\nalgo scan\r\n\n").c_str());
    TEST_ASSERT_EQUAL_STRING("", type(input, "al").c_str());
    TEST_ASSERT_EQUAL_STRING("[alpha 1]", type(input, "pha 1\n").c_str());
}

static void test_input_refuses_a_long_line_whole() {
    ConsoleInput input;
    const std::string longest(79, 'a');
    TEST_ASSERT_EQUAL_STRING(("[" + longest + "]").c_str(), type(input, longest + "\n").c_str());
    TEST_ASSERT_EQUAL_STRING("[?][show]", type(input, longest + "a algo scan\nshow\n").c_str());
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_algo_stages_each_algorithm);
    RUN_TEST(test_keywords_ignore_case_and_extra_spaces);
    RUN_TEST(test_alpha_is_stored_for_any_algorithm_and_shown_exactly);
    RUN_TEST(test_bad_values_change_nothing);
    RUN_TEST(test_help_and_empty_line);
    RUN_TEST(test_show_line);
    RUN_TEST(test_input_collects_lines);
    RUN_TEST(test_input_refuses_a_long_line_whole);
    return UNITY_END();
}
