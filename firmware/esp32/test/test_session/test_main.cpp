// T008: Settings and the Session state machine (feature 006, data-model.md "Session state
// machine", contracts/device-server.md "Per line"), with a fake dispatcher that records calls.
#include <unity.h>

#include <cmath>
#include <cstdint>
#include <string>
#include <vector>

#include "core_limits.h"
#include "dispatchers.h"
#include "session.h"

using namespace elevator;

namespace {

// Answers the elevator at `answer` and counts its calls.
class FakeDispatcher : public Dispatcher {
public:
    void configure(Model& model) override {
        ++configures;
        configured_alpha = model.alpha;
    }
    AssignStatus assign(const RequestIn& request, const ElevatorStateIn* states, int count,
                        int* chosen) override {
        ++assigns;
        src = request.src;
        state_count = count;
        floors.clear();
        for (int i = 0; i < count; ++i) floors.push_back(states[i].floor);
        *chosen = answer;
        return status;
    }
    int configures = 0;
    int assigns = 0;
    int answer = 1;
    int src = 0;
    int state_count = 0;
    double configured_alpha = -1.0;
    AssignStatus status = AssignStatus::Ok;
    std::vector<int> floors;
};

FakeDispatcher fake;
Algorithm asked = Algorithm::Fcfs;
bool no_dispatcher = false;
bool real_dispatchers = false;
std::string last_log;

Dispatcher* source(Algorithm algorithm) {
    asked = algorithm;
    if (real_dispatchers) return dispatcher_for(algorithm);
    return no_dispatcher ? nullptr : &fake;
}
void log_line(const char* text) { last_log = text; }

alignas(16) std::uint8_t arena[JSON_ARENA_BYTES];
MessageReader reader(arena, sizeof arena);
Model model;
Settings settings;
Session session(reader, model, settings, source, log_line);
char out[RESPONSE_BYTES];

std::string elevator_json(const std::string& id) {
    return "{\"id\":\"" + id +
           R"(","floors":{"min":0,"max":9},"initial_floor":0,"max_weight_kg":1000,"max_persons":9,)"
           R"("door_open_s":1,"door_close_s":1,"max_speed_floors_per_s":1,)"
           R"("acceleration_floors_per_s2":1,"boarding_time_s":{"mean":1,"std":0,"min":0}})";
}
const std::string kConfig = R"({"seed":1,"building":{"floors":{"min":0,"max":9},"elevators":[)" +
                            elevator_json("E1") + "," + elevator_json("E2") + "]}}";

std::string state(const std::string& id, int floor = 0) {
    return "{\"elevator_id\":\"" + id + "\",\"time_s\":0,\"floor\":" + std::to_string(floor) +
           ",\"queue\":[]}";
}
std::string request(const std::string& id = "r1", int src = 0) {
    return "{\"request_id\":\"" + id + "\",\"time_s\":0,\"src\":" + std::to_string(src) + ",\"dst\":5}";
}
// Feeds one line and returns what would go to the client.
std::string send(const std::string& line) {
    const std::size_t n = session.on_line(line.data(), line.size(), out, sizeof out);
    return std::string(out, n);
}
std::string answer(const std::string& id, const std::string& elevator = "E2") {
    return "{\"request_id\":\"" + id + "\",\"elevator_id\":\"" + elevator + "\"}\n";
}
void expect_text(const std::string& expected, const std::string& actual) {
    TEST_ASSERT_EQUAL_STRING(expected.c_str(), actual.c_str());
}
void expect_log(const char* expected) { TEST_ASSERT_EQUAL_STRING(expected, last_log.c_str()); }
void expect_full_group_answered(const std::string& id) {
    expect_text("", send(state("E1")));
    expect_text("", send(state("E2")));
    expect_text(answer(id), send(request(id)));
}
void configure() {
    expect_text("", send(kConfig));
    TEST_ASSERT_TRUE(session.configured());
}

}  // namespace

void setUp() {
    fake = FakeDispatcher();
    no_dispatcher = false;
    real_dispatchers = false;
    settings = Settings();
    session.reset();
    last_log.clear();
}
void tearDown() {}

static void test_settings_stage_only_valid_values() {
    Settings s;
    TEST_ASSERT_TRUE(s.algorithm == Algorithm::CostInsertion);
    TEST_ASSERT_TRUE(s.alpha == 1.0);
    TEST_ASSERT_FALSE(s.pending);
    TEST_ASSERT_FALSE(s.stage_alpha(-1.0));
    TEST_ASSERT_FALSE(s.stage_alpha(std::nan("")));
    TEST_ASSERT_FALSE(s.stage_alpha(HUGE_VAL));
    TEST_ASSERT_FALSE(s.pending);
    TEST_ASSERT_TRUE(s.alpha == 1.0);
    TEST_ASSERT_TRUE(s.stage_alpha(0.0));
    TEST_ASSERT_TRUE(s.pending);
}

static void test_unconfigured_drops_states_and_requests() {
    expect_text("", send(state("E1")));
    expect_log("dropped: not configured");
    last_log.clear();
    expect_text("", send(request()));
    expect_log("dropped: not configured");
    TEST_ASSERT_EQUAL_INT(0, fake.assigns);
}

static void test_config_then_group_is_answered_once() {
    configure();
    expect_log("configured: 2 elevators, algo=costins alpha=1");
    TEST_ASSERT_EQUAL_INT(1, fake.configures);
    expect_full_group_answered("r1");
    TEST_ASSERT_EQUAL_INT(1, fake.assigns);
    expect_text("", send(request("r2")));  // READY: no states since the last Request
    expect_log("dropped: missing states");
    TEST_ASSERT_EQUAL_INT(1, fake.assigns);
}

static void test_states_are_matched_by_id_in_any_order() {
    configure();
    send(state("E2", 7));
    send(state("E1", 3));
    expect_text(answer("r1"), send(request()));
    TEST_ASSERT_EQUAL_INT(2, fake.state_count);
    TEST_ASSERT_EQUAL_INT(3, fake.floors[0]);  // handed over in config order
    TEST_ASSERT_EQUAL_INT(7, fake.floors[1]);
}

static void test_bad_config_discards_the_old_model() {
    configure();
    std::string bad = kConfig;
    bad.replace(bad.find("\"max_persons\":9"), 15, "\"max_persons\":0");
    expect_text("", send(bad));
    expect_log("dropped: config refused: max_persons");
    TEST_ASSERT_FALSE(session.configured());
    TEST_ASSERT_EQUAL_INT(0, model.elevator_count);
    send(state("E1"));
    send(state("E2"));
    expect_text("", send(request()));
    expect_log("dropped: not configured");
    configure();
    expect_full_group_answered("r2");
}

static void test_config_over_limits_names_the_limit() {
    std::string list = elevator_json("K0");
    for (int i = 1; i <= MAX_ELEVATORS; ++i) list += "," + elevator_json("K" + std::to_string(i));
    send(R"({"seed":1,"building":{"floors":{"min":0,"max":9},"elevators":[)" + list + "]}}");
    expect_log("dropped: config over limits: elevators");
    TEST_ASSERT_FALSE(session.configured());
}

static void test_incomplete_group_is_not_answered() {
    configure();
    send(state("E1"));
    expect_text("", send(request()));
    expect_log("dropped: missing states");
    expect_full_group_answered("r2");
}

static void test_unknown_id_invalidates_the_group() {
    configure();
    send(state("E1"));
    send(state("E2"));
    send(state("E9"));
    expect_log("dropped: unknown elevator E9");
    expect_text("", send(request()));
    expect_full_group_answered("r2");
}

static void test_duplicate_inside_an_incomplete_group_means_no_answer() {
    configure();
    send(state("E1"));
    send(state("E1"));
    expect_log("dropped: duplicate state E1");
    send(state("E2"));
    expect_text("", send(request()));
    TEST_ASSERT_EQUAL_INT(0, fake.assigns);
    expect_full_group_answered("r2");
}

static void test_a_repeat_after_an_invalid_group_starts_a_new_one() {
    configure();
    send(state("E1", 1));
    send(state("E1", 2));  // invalid now
    send(state("E1", 3));  // data-model.md "Starting a new group"
    send(state("E2", 4));
    expect_text(answer("r1"), send(request()));
    TEST_ASSERT_EQUAL_INT(3, fake.floors[0]);
}

static void test_ids_cannot_forge_log_lines() {
    configure();
    send(state("x\\n[dispatch] boot\\u001b\\u007f%s"));
    expect_log("dropped: unknown elevator x?[dispatch] boot??%s");
}

static void test_reconfigure_empties_the_real_passenger_book() {
    real_dispatchers = true;
    configure();
    expect_text("", send(state("E1")));
    expect_text("", send(state("E2")));
    expect_text(answer("r1", "E1"), send(request()));
    TEST_ASSERT_EQUAL_INT(1, model.book[0].count);
    configure();
    TEST_ASSERT_EQUAL_INT(0, model.book[0].count);
    TEST_ASSERT_EQUAL_UINT32(0, model.next_seq);
}

static void test_bad_state_invalidates_the_group() {
    configure();
    send(R"({"elevator_id":"E1","time_s":0,"floor":1.5,"queue":[]})");  // first line of the group
    expect_log("dropped: state refused: floor");
    send(state("E1"));
    send(state("E2"));
    expect_text("", send(request()));
    TEST_ASSERT_EQUAL_INT(0, fake.assigns);
    expect_full_group_answered("r2");
}

static void test_garbage_spoils_only_a_group_in_progress() {
    configure();
    expect_text("", send("garbage"));  // READY: nothing to spoil
    expect_log("dropped: bad number");
    expect_full_group_answered("r1");
    send(state("E1"));
    expect_text("", send("{"));
    expect_log("dropped: not json");
    send(state("E2"));
    expect_text("", send(request("r2")));
    expect_full_group_answered("r3");
    send(state("E1"));
    session.on_line_too_long();
    expect_log("dropped: line too long");
    send(state("E2"));
    expect_text("", send(request("r4")));
    expect_full_group_answered("r5");
    expect_text("", send(R"({"x":1})"));
    expect_log("dropped: unknown message");
}

static void test_full_group_after_a_lost_request_is_answered() {
    configure();
    send(state("E1", 1));
    send(state("E2", 1));
    expect_text("", send("{\"request_id\":\"r1\",\"src\":"));  // the Request itself was broken
    send(state("E1", 4));
    send(state("E2", 5));
    expect_text(answer("r2"), send(request("r2")));
    TEST_ASSERT_EQUAL_INT(4, fake.floors[0]);  // the new group, not the old one
    TEST_ASSERT_EQUAL_INT(5, fake.floors[1]);
    // The same when the Request never arrived at all.
    send(state("E1", 1));
    send(state("E2", 1));
    send(state("E1", 6));
    send(state("E2", 7));
    expect_text(answer("r3"), send(request("r3")));
    TEST_ASSERT_EQUAL_INT(6, fake.floors[0]);
}

static void test_refused_request_clears_the_group() {
    configure();
    const std::string longest(MAX_ID_BYTES, 'L');
    expect_full_group_answered(longest);
    send(state("E1"));
    send(state("E2"));
    expect_text("", send(request(longest + "L")));
    expect_log("dropped: id too long");
    expect_text("", send(request("r2")));  // its states are gone
    expect_log("dropped: missing states");
    send(state("E1"));
    send(state("E2"));
    expect_text("", send(R"({"request_id":"r3","time_s":0,"src":0})"));
    expect_log("dropped: request refused: dst");
    expect_full_group_answered("r4");
}

static void test_dispatcher_refusal_sends_nothing() {
    configure();
    fake.status = AssignStatus::NoElevator;
    send(state("E1"));
    send(state("E2"));
    expect_text("", send(request("r1", 3)));
    expect_log("dropped: no elevator serves 3->5");
    fake.status = AssignStatus::SameFloor;
    send(state("E1"));
    send(state("E2"));
    expect_text("", send(request()));
    expect_log("dropped: src equals dst");
    fake.status = AssignStatus::Ok;
    expect_full_group_answered("r2");
}

static void test_settings_apply_only_at_the_next_config() {
    configure();
    TEST_ASSERT_TRUE(asked == Algorithm::CostInsertion);
    settings.stage_algorithm(Algorithm::Scan);
    TEST_ASSERT_TRUE(settings.stage_alpha(0.25));
    expect_full_group_answered("r1");
    TEST_ASSERT_TRUE(model.algorithm == Algorithm::CostInsertion);
    TEST_ASSERT_TRUE(settings.pending);
    configure();
    TEST_ASSERT_TRUE(asked == Algorithm::Scan);
    TEST_ASSERT_TRUE(model.algorithm == Algorithm::Scan);
    TEST_ASSERT_TRUE(fake.configured_alpha == 0.25);
    TEST_ASSERT_FALSE(settings.pending);
    expect_log("configured: 2 elevators, algo=scan alpha=0.25");
}

static void test_refused_config_keeps_the_staged_setting() {
    settings.stage_algorithm(Algorithm::Fcfs);
    send(R"({"building":{},"seed":1})");
    TEST_ASSERT_TRUE(settings.pending);
    configure();
    TEST_ASSERT_TRUE(model.algorithm == Algorithm::Fcfs);
}

static void test_reset_forgets_the_client_but_not_the_settings() {
    settings.stage_algorithm(Algorithm::Fcfs);
    configure();
    send(state("E1"));
    session.reset();
    TEST_ASSERT_FALSE(session.configured());
    expect_text("", send(request()));
    expect_log("dropped: not configured");
    configure();
    TEST_ASSERT_TRUE(asked == Algorithm::Fcfs);
    expect_full_group_answered("r1");
}

static void test_reconfigure_in_a_group_is_a_full_reset() {
    configure();
    send(state("E1"));
    configure();
    send(state("E2"));
    expect_text("", send(request()));
    expect_log("dropped: missing states");
}

static void test_missing_algorithm_leaves_the_board_unconfigured() {
    no_dispatcher = true;
    send(kConfig);
    TEST_ASSERT_FALSE(session.configured());
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_settings_stage_only_valid_values);
    RUN_TEST(test_unconfigured_drops_states_and_requests);
    RUN_TEST(test_config_then_group_is_answered_once);
    RUN_TEST(test_states_are_matched_by_id_in_any_order);
    RUN_TEST(test_bad_config_discards_the_old_model);
    RUN_TEST(test_config_over_limits_names_the_limit);
    RUN_TEST(test_incomplete_group_is_not_answered);
    RUN_TEST(test_unknown_id_invalidates_the_group);
    RUN_TEST(test_duplicate_inside_an_incomplete_group_means_no_answer);
    RUN_TEST(test_a_repeat_after_an_invalid_group_starts_a_new_one);
    RUN_TEST(test_ids_cannot_forge_log_lines);
    RUN_TEST(test_reconfigure_empties_the_real_passenger_book);
    RUN_TEST(test_bad_state_invalidates_the_group);
    RUN_TEST(test_garbage_spoils_only_a_group_in_progress);
    RUN_TEST(test_full_group_after_a_lost_request_is_answered);
    RUN_TEST(test_refused_request_clears_the_group);
    RUN_TEST(test_dispatcher_refusal_sends_nothing);
    RUN_TEST(test_settings_apply_only_at_the_next_config);
    RUN_TEST(test_refused_config_keeps_the_staged_setting);
    RUN_TEST(test_reset_forgets_the_client_but_not_the_settings);
    RUN_TEST(test_reconfigure_in_a_group_is_a_full_reset);
    RUN_TEST(test_missing_algorithm_leaves_the_board_unconfigured);
    return UNITY_END();
}
