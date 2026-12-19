// T024: bad input never breaks the board (feature 006, SC-005, spec US4 scenarios 1-4).
// Two vector files are replayed through the framer and the session, in odd packet sizes, with
// bad lines before every group and inside a broken copy of it. The broken copy may never be
// answered; the clean group after it must still get Python's answer.
#include <unity.h>

#include <algorithm>
#include <cstdint>
#include <fstream>
#include <string>
#include <vector>

#include "core_limits.h"
#include "dispatchers.h"
#include "framer.h"
#include "session.h"

using namespace elevator;

namespace {

std::vector<std::string> logs;
void log_line(const char* text) { logs.push_back(text); }

alignas(16) std::uint8_t arena[JSON_ARENA_BYTES];
MessageReader reader(arena, sizeof arena);
Model model;
Settings settings;
Session session(reader, model, settings, dispatcher_for, log_line);
LineFramer framer;

/// Everything the client would receive.
class Client : public LineSink {
public:
    void on_line(const char* line, std::size_t len) override {
        static char out[RESPONSE_BYTES];
        received.append(out, session.on_line(line, len, out, sizeof out));
    }
    void on_line_too_long() override { session.on_line_too_long(); }
    std::string received;
};
Client client;

struct Noise {
    std::string line;
    std::string reason;  ///< The log line it must cause.
};

const std::string kLongId(MAX_ID_BYTES + 1, 'x');

/// Lines that belong to no group: on their own they change nothing.
const std::vector<Noise> kJunk = {
    {"hello", "dropped: bad number"},  // a bare word is refused by the number check
    {"{\"request_id\":\"R\",\"time_s\":", "dropped: not json"},
    {std::string("\x00\xff\x01\x80", 4), "dropped: bad number"},
    {"{\"request_id\":\"R\",\"time_s\":01,\"src\":0,\"dst\":1}", "dropped: bad number"},
    {"{\"request_id\":\"R\",\"time_s\":NaN,\"src\":0,\"dst\":1}", "dropped: bad number"},
    {"}{", "dropped: not json"},
    {"{\"a\":1}", "dropped: unknown message"},
    {"[1,2,3]", "dropped: unknown message"},
    {std::string(MAX_LINE_BYTES + 1, ' ') + "{}", "dropped: line too long"},
    {std::string(5 * MAX_LINE_BYTES, '['), "dropped: line too long"},
};

/// Requests without their states.
const std::vector<Noise> kRequests = {
    {"{\"request_id\":\"N\",\"time_s\":0.0,\"src\":0,\"dst\":8}", "dropped: missing states"},
    {"{\"request_id\":\"" + kLongId + "\",\"time_s\":0.0,\"src\":0,\"dst\":8}", "dropped: id too long"},
    {"{\"request_id\":\"N\",\"time_s\":0.0,\"src\":\"zero\",\"dst\":8}", "dropped: request refused: src"},
};

/// States that break the group they arrive in.
const std::vector<Noise> kStates = {
    {"{\"elevator_id\":\"NOPE\",\"time_s\":0.0,\"floor\":0,\"queue\":[]}", "dropped: unknown elevator NOPE"},
    {"{\"elevator_id\":\"" + kLongId + "\",\"time_s\":0.0,\"floor\":0,\"queue\":[]}", "dropped: id too long"},
    {"{\"elevator_id\":\"A\",\"time_s\":0.0,\"floor\":\"zero\",\"queue\":[]}", "dropped: state refused: floor"},
};

const std::vector<Noise> kConfigs = {
    {"{\"seed\":1,\"building\":{}}", "dropped: config refused: "},
    {"{\"seed\":1,\"building\":7}", "dropped: config refused: "},
};

int bad_lines = 0;
std::size_t packet = 0;

/// Sends one line, cut into packets of changing size.
void send(const std::string& line) {
    const std::string bytes = line + "\n";
    for (std::size_t at = 0; at < bytes.size();) {
        const std::size_t size = std::min<std::size_t>(1 + packet++ % 97, bytes.size() - at);
        framer.feed(bytes.data() + at, size, client);
        at += size;
    }
}

/// Sends one bad line: exactly its reason is logged, and nothing goes to the client.
void send_bad(const Noise& noise) {
    logs.clear();
    send(noise.line);
    ++bad_lines;
    const std::string shown = noise.line.substr(0, 60);
    TEST_ASSERT_EQUAL_INT_MESSAGE(1, static_cast<int>(logs.size()), shown.c_str());
    TEST_ASSERT_EQUAL_STRING_MESSAGE(noise.reason.c_str(), logs[0].substr(0, noise.reason.size()).c_str(),
                                     shown.c_str());
    TEST_ASSERT_EQUAL_STRING_MESSAGE("", client.received.c_str(), shown.c_str());
}

/// Sends a copy of the group with a bad line in it: no answer is allowed.
void send_broken_group(const std::vector<std::string>& states, const std::string& request, int round) {
    const std::size_t place = static_cast<std::size_t>(round) % states.size();
    const std::size_t turn = static_cast<std::size_t>(round) / 3;  // so that each kind uses all its lines
    for (std::size_t i = 0; i < states.size(); ++i) {
        send(states[i]);
        if (i != place) continue;
        const int kind = round % 3;
        if (kind == 0) {
            send_bad(kJunk[turn % kJunk.size()]);
        } else if (kind == 1) {
            send_bad(kStates[turn % kStates.size()]);
        } else if (i + 1 < states.size()) {
            send_bad({states[i], "dropped: duplicate state "});
        } else {
            send_bad(kJunk[0]);
        }
    }
    send_bad({request, "dropped: missing states"});
}

std::string vectors_dir() {
    std::string path = __FILE__;
    std::replace(path.begin(), path.end(), '\\', '/');
    const std::size_t at = path.rfind("test/test_robustness/test_main.cpp");
    return (at == std::string::npos ? std::string() : path.substr(0, at)) + "../../parity/vectors/";
}

void replay_with_noise(const char* file, Algorithm algorithm) {
    std::ifstream in(vectors_dir() + file, std::ios::binary);
    std::string line;
    TEST_ASSERT_TRUE_MESSAGE(static_cast<bool>(std::getline(in, line)), file);  // the header
    settings = Settings();
    settings.stage_algorithm(algorithm);
    session.reset();
    framer.reset();
    client.received.clear();
    bad_lines = 0;
    int answered = 0;
    std::vector<std::string> states;
    while (std::getline(in, line)) {
        if (line.rfind("{\"seed\":", 0) == 0) {
            for (const Noise& config : kConfigs) send_bad(config);
            for (const Noise& junk : kJunk) send_bad(junk);
            send_bad({"{\"elevator_id\":\"A\",\"time_s\":0.0,\"floor\":0,\"queue\":[]}", "dropped: not configured"});
            send_bad({kRequests[0].line, "dropped: not configured"});
            send(line);
            TEST_ASSERT_TRUE(session.configured());
            continue;
        }
        if (line.rfind("{\"elevator_id\":", 0) == 0) {
            states.push_back(line);
            continue;
        }
        const std::string request = line;
        std::string expected;
        std::string gap;
        std::getline(in, expected);
        std::getline(in, gap);
        const std::size_t round = static_cast<std::size_t>(answered);
        send_bad(kJunk[round % kJunk.size()]);
        send_bad(kRequests[round % kRequests.size()]);
        send_broken_group(states, request, answered);
        for (const std::string& state : states) send(state);
        TEST_ASSERT_EQUAL_STRING_MESSAGE("", client.received.c_str(), request.c_str());
        send(request);
        TEST_ASSERT_EQUAL_STRING_MESSAGE((expected + "\n").c_str(), client.received.c_str(), request.c_str());
        client.received.clear();
        states.clear();
        ++answered;
    }
    TEST_ASSERT_TRUE(answered > 0);
}

}  // namespace

void setUp() {}
void tearDown() {}

static void test_fcfs_edge_with_noise() { replay_with_noise("fcfs_edge.jsonl", Algorithm::Fcfs); }

static void test_costins_edge_with_noise() {
    replay_with_noise("costins_a1_edge.jsonl", Algorithm::CostInsertion);
    TEST_ASSERT_TRUE(bad_lines >= 100);  // SC-005
}

static void test_client_that_leaves_in_the_middle_of_a_line() {
    replay_with_noise("fcfs_edge.jsonl", Algorithm::Fcfs);
    framer.feed("{\"elevator_id\":\"E1", 17, client);  // and then the client is gone
    framer.reset();
    session.reset();
    replay_with_noise("fcfs_edge.jsonl", Algorithm::Fcfs);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_fcfs_edge_with_noise);
    RUN_TEST(test_costins_edge_with_noise);
    RUN_TEST(test_client_that_leaves_in_the_middle_of_a_line);
    return UNITY_END();
}
