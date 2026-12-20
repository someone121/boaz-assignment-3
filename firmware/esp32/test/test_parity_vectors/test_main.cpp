// T009: replays every file of parity/vectors/ through the whole wire-to-answer path
// (feature 006, FR-017, SC-001; research R9 "Per vector file"). Answers must equal Python's.
#include <unity.h>

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <string>

#include "core_limits.h"
#include "dispatchers.h"
#include "session.h"

using namespace elevator;

namespace {

alignas(16) std::uint8_t arena[JSON_ARENA_BYTES];
MessageReader reader(arena, sizeof arena);
Model model;
Settings settings;

// The session takes its dispatcher source once, so the self-test swaps this instead.
DispatcherSource active_source = dispatcher_for;
Dispatcher* current_source(Algorithm algorithm) { return active_source(algorithm); }
Session session(reader, model, settings, current_source, nullptr);

struct ReplayResult {
    int requests = 0;
    int mismatches = 0;
};

// parity/vectors/, from this file's own path: firmware/esp32/test/test_parity_vectors/.
std::string vectors_dir() {
    std::string path = __FILE__;
    for (char& c : path) {
        if (c == '\\') c = '/';
    }
    const std::string here = "test/test_parity_vectors/test_main.cpp";
    const std::size_t at = path.rfind(here);
    return (at == std::string::npos ? std::string() : path.substr(0, at)) + "../../parity/vectors/";
}

std::string text_after(const std::string& line, const std::string& key) {
    const std::size_t at = line.find(key);
    return at == std::string::npos ? std::string() : line.substr(at + key.size());
}

bool starts_with(const std::string& text, const char* prefix) { return text.rfind(prefix, 0) == 0; }

// The header chooses the algorithm through the console's Settings; it is never fed in.
void apply_header(const std::string& header) {
    settings = Settings();
    const std::string name = text_after(header, "\"algorithm\":\"");
    if (starts_with(name, "FCFS\"")) {
        settings.stage_algorithm(Algorithm::Fcfs);
    } else if (starts_with(name, "SCAN\"")) {
        settings.stage_algorithm(Algorithm::Scan);
    } else if (starts_with(name, "CostInsertion\"")) {
        settings.stage_algorithm(Algorithm::CostInsertion);
        const std::string alpha = text_after(header, "\"alpha\":");
        TEST_ASSERT_FALSE_MESSAGE(alpha.empty(), "CostInsertion header without alpha");
        TEST_ASSERT_TRUE(settings.stage_alpha(std::strtod(alpha.c_str(), nullptr)));
    } else {
        TEST_FAIL_MESSAGE(("unknown algorithm in header: " + header).c_str());
    }
}

void print_mismatch(const std::string& file, const std::string& expected, const std::string& actual,
                    const std::string& gap) {
    const bool near_tie = gap.find("\"near_tie\":true") != std::string::npos;
    std::printf("MISMATCH %s %s expected=%s actual=%s near_tie=%s\n", file.c_str(),
                reader.request().request_id, expected.c_str(),
                actual.empty() ? "(no answer)" : actual.substr(0, actual.size() - 1).c_str(),
                near_tie ? "true" : "false");
}

ReplayResult replay(const std::string& file, DispatcherSource source, bool print) {
    static char out[RESPONSE_BYTES];
    std::ifstream in(vectors_dir() + file, std::ios::binary);
    TEST_ASSERT_TRUE_MESSAGE(in.good(), ("cannot open " + vectors_dir() + file).c_str());
    std::string line;
    TEST_ASSERT_TRUE(static_cast<bool>(std::getline(in, line)));
    TEST_ASSERT_TRUE(starts_with(line, "{\"parity_vector\":1,"));
    active_source = source;
    session.reset();
    apply_header(line);

    ReplayResult result;
    while (std::getline(in, line)) {
        const std::size_t n = session.on_line(line.data(), line.size(), out, sizeof out);
        const std::string actual(out, n);
        TEST_ASSERT_TRUE_MESSAGE(reader.classified(), line.substr(0, 120).c_str());
        if (reader.kind() != LineKind::Request) {
            TEST_ASSERT_EQUAL_STRING("", actual.c_str());  // only a Request is ever answered
            continue;
        }
        ++result.requests;
        std::string expected;
        std::string gap;
        TEST_ASSERT_TRUE(static_cast<bool>(std::getline(in, expected)));
        TEST_ASSERT_TRUE(static_cast<bool>(std::getline(in, gap)));
        TEST_ASSERT_TRUE(starts_with(gap, "{\"score_gap\":"));
        if (actual == expected + "\n") continue;
        ++result.mismatches;
        if (print) print_mismatch(file, expected, actual, gap);
    }
    return result;
}

void check(const char* file) {
    const ReplayResult result = replay(file, dispatcher_for, true);
    TEST_ASSERT_TRUE_MESSAGE(result.requests > 0, file);
    TEST_ASSERT_EQUAL_INT_MESSAGE(0, result.mismatches, file);
}

// Always answers the same elevator: the last one, or the first when pick_first is set.
class WrongDispatcher : public Dispatcher {
public:
    void configure(Model&) override {}
    AssignStatus assign(const RequestIn&, const ElevatorStateIn*, int count, int* chosen) override {
        *chosen = pick_first ? 0 : count - 1;
        return AssignStatus::Ok;
    }
    bool pick_first = false;
};
WrongDispatcher wrong;
Dispatcher* wrong_source(Algorithm) { return &wrong; }

}  // namespace

void setUp() {}
void tearDown() {}

static void test_harness_reports_a_wrong_dispatcher() {
    const ReplayResult result = replay("fcfs_basic.jsonl", wrong_source, false);
    TEST_ASSERT_TRUE(result.requests > 0);
    TEST_ASSERT_TRUE(result.mismatches > 0);
    wrong.pick_first = true;  // and the lucky right answers are not counted
    TEST_ASSERT_TRUE(replay("fcfs_basic.jsonl", wrong_source, false).mismatches < result.requests);
}

#define VECTOR_TEST(name) \
    static void test_##name() { check(#name ".jsonl"); }
VECTOR_TEST(fcfs_basic)
VECTOR_TEST(fcfs_edge)
VECTOR_TEST(fcfs_example)
VECTOR_TEST(fcfs_soak)
VECTOR_TEST(scan_basic)
VECTOR_TEST(scan_edge)
VECTOR_TEST(scan_example)
VECTOR_TEST(scan_soak)
VECTOR_TEST(costins_a0_alpha_design)
VECTOR_TEST(costins_a1_alpha_design)
VECTOR_TEST(costins_a1_basic)
VECTOR_TEST(costins_a1_edge)
VECTOR_TEST(costins_a1_example)
VECTOR_TEST(costins_a1_example_soak)
VECTOR_TEST(costins_a1_soak)

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_harness_reports_a_wrong_dispatcher);
    RUN_TEST(test_fcfs_basic);
    RUN_TEST(test_fcfs_edge);
    RUN_TEST(test_fcfs_example);
    RUN_TEST(test_fcfs_soak);
    RUN_TEST(test_scan_basic);
    RUN_TEST(test_scan_edge);
    RUN_TEST(test_scan_example);
    RUN_TEST(test_scan_soak);
    RUN_TEST(test_costins_a0_alpha_design);
    RUN_TEST(test_costins_a1_alpha_design);
    RUN_TEST(test_costins_a1_basic);
    RUN_TEST(test_costins_a1_edge);
    RUN_TEST(test_costins_a1_example);
    RUN_TEST(test_costins_a1_example_soak);
    RUN_TEST(test_costins_a1_soak);
    return UNITY_END();
}
