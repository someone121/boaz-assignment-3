// T007: reading contract lines and writing Response (feature 006, data-model.md
// SimulationConfigIn, ElevatorConfig, Floors, ElevatorStateIn, RequestIn, Response;
// research R2, R5, R6).
#include <unity.h>

#include <cstdint>
#include <cstring>
#include <string>

#include "core_limits.h"
#include "messages.h"
#include "real_numbers.h"

using elevator::LineKind;
using elevator::MessageReader;
using elevator::ReadStatus;

alignas(16) static std::uint8_t arena[elevator::JSON_ARENA_BYTES];
static MessageReader reader(arena, sizeof arena);

void setUp() {}
void tearDown() {}

// The example building, as in parity/vectors/fcfs_example.jsonl.
static const std::string kConfig =
    R"({"seed":42,"building":{"name":"Ariel Tower","address":"1 Science Park, Ariel",)"
    R"("floors":{"min":-2,"max":20},"metadata":{"building_type":"office","lobby_floor":0,)"
    R"("occupants":900,"timezone":"Asia/Jerusalem"},"elevators":[{"id":"E1","floors":{"min":-2,"max":20},)"
    R"("initial_floor":0,"max_weight_kg":1000.0,"max_persons":13,"door_open_s":2.0,"door_close_s":2.5,)"
    R"("max_speed_floors_per_s":0.8,"acceleration_floors_per_s2":0.3,)"
    R"("boarding_time_s":{"mean":1.2,"std":0.3,"min":0.3}},{"id":"E2",)"
    R"("floors":[0,10,11,12,13,14,15,16,17,18,19,20],"initial_floor":10,"max_weight_kg":1600.0,)"
    R"("max_persons":20,"door_open_s":1.8,"door_close_s":2.2,"max_speed_floors_per_s":1.2,)"
    R"("acceleration_floors_per_s2":0.4,"boarding_time_s":{"mean":1.0,"std":0.2,"min":0.3}}]}})";
static const std::string kState =
    R"({"elevator_id":"E1","time_s":12.5,"floor":3,"queue":[5,-1,7],"persons":2,"load_kg":150.5})";
static const std::string kRequest = R"({"request_id":"r1","time_s":3.25,"src":0,"dst":7})";

static std::string with(std::string text, const std::string& from, const std::string& to) {
    const std::size_t at = text.find(from);
    TEST_ASSERT_TRUE_MESSAGE(at != std::string::npos, from.c_str());
    return text.replace(at, from.size(), to);
}

static ReadStatus read(const std::string& line) { return reader.read(line.data(), line.size()); }

static void expect(ReadStatus expected, const std::string& line) {
    TEST_ASSERT_EQUAL_STRING_MESSAGE(elevator::to_string(expected), elevator::to_string(read(line)),
                                     line.substr(0, 120).c_str());
}

static std::uint64_t bits(double value) {
    std::uint64_t out = 0;
    std::memcpy(&out, &value, sizeof out);
    return out;
}

// ---- classification -------------------------------------------------------------------

static void test_lines_are_classified_by_key_in_order() {
    expect(ReadStatus::Ok, kConfig);
    TEST_ASSERT_TRUE(reader.kind() == LineKind::SimulationConfig);
    expect(ReadStatus::Ok, kState);
    TEST_ASSERT_TRUE(reader.kind() == LineKind::ElevatorState);
    expect(ReadStatus::Ok, kRequest);
    TEST_ASSERT_TRUE(reader.kind() == LineKind::Request);
    // queue is checked before src: a line with both is an ElevatorState.
    expect(ReadStatus::Ok, with(kState, R"("floor":3)", R"("floor":3,"src":1)"));
    TEST_ASSERT_TRUE(reader.kind() == LineKind::ElevatorState);
    // building is checked first, even when its value is null.
    expect(ReadStatus::WrongType, R"({"src":1,"building":null})");
}

static void test_other_lines_are_refused() {
    expect(ReadStatus::UnknownMessage, R"({"x":1})");
    expect(ReadStatus::UnknownMessage, "[1,2]");
    expect(ReadStatus::NotJson, R"({"src":)");
    expect(ReadStatus::NotJson, R"({"request_id":"r1")");
    expect(ReadStatus::BadNumber, R"({"src":NaN})");
    expect(ReadStatus::BadNumber, R"({"src":01})");
    expect(ReadStatus::LineTooLong, std::string(elevator::MAX_LINE_BYTES + 1, ' '));
}

// ---- SimulationConfig -----------------------------------------------------------------

static void test_valid_config_is_read_exactly() {
    expect(ReadStatus::Ok, kConfig);
    const elevator::SimulationConfigIn& config = reader.config();
    TEST_ASSERT_EQUAL_INT(2, config.elevator_count);
    TEST_ASSERT_TRUE(config.floors.contains(-2) && config.floors.contains(20));
    const elevator::ElevatorConfig& e1 = config.elevators[0];
    const elevator::ElevatorConfig& e2 = config.elevators[1];
    TEST_ASSERT_EQUAL_STRING("E1", e1.id);
    TEST_ASSERT_EQUAL_STRING("E2", e2.id);
    TEST_ASSERT_TRUE(e1.floors.is_range);
    TEST_ASSERT_EQUAL_INT(12, e2.floors.count);
    TEST_ASSERT_TRUE(e2.floors.contains(0) && e2.floors.contains(15));
    TEST_ASSERT_FALSE(e2.floors.contains(5));
    TEST_ASSERT_EQUAL_INT32(10, e2.initial_floor);
    TEST_ASSERT_EQUAL_INT32(13, e1.max_persons);
    TEST_ASSERT_EQUAL_HEX64(bits(1000.0), bits(e1.max_weight_kg));
    TEST_ASSERT_EQUAL_HEX64(bits(2.5), bits(e1.door_close_s));
    TEST_ASSERT_EQUAL_HEX64(bits(0x1.999999999999ap-1), bits(e1.max_speed_floors_per_s));
    TEST_ASSERT_EQUAL_HEX64(bits(0x1.3333333333333p-2), bits(e1.acceleration_floors_per_s2));
    TEST_ASSERT_EQUAL_HEX64(bits(0x1.3333333333333p+0), bits(e1.boarding_time_s.mean));
}

static void test_integers_accept_whole_floats_only() {
    expect(ReadStatus::Ok, with(kConfig, R"("max_persons":13)", R"("max_persons":13.0)"));
    TEST_ASSERT_EQUAL_INT32(13, reader.config().elevators[0].max_persons);
    expect(ReadStatus::BadValue, with(kConfig, R"("max_persons":13)", R"("max_persons":13.5)"));
    expect(ReadStatus::WrongType, with(kConfig, R"("max_persons":13)", R"("max_persons":true)"));
    expect(ReadStatus::BadValue, with(kConfig, R"("max_persons":13)", R"("max_persons":1e10)"));
}

static void test_elevator_value_checks() {
    expect(ReadStatus::BadValue, with(kConfig, R"("max_persons":13)", R"("max_persons":0)"));
    expect(ReadStatus::BadValue, with(kConfig, R"("max_weight_kg":1000.0)", R"("max_weight_kg":0)"));
    expect(ReadStatus::Ok, with(kConfig, R"("door_open_s":2.0)", R"("door_open_s":0)"));
    expect(ReadStatus::BadValue, with(kConfig, R"("door_open_s":2.0)", R"("door_open_s":-1)"));
    expect(ReadStatus::BadValue, with(kConfig, R"("door_close_s":2.5)", R"("door_close_s":-0.5)"));
    expect(ReadStatus::BadValue,
           with(kConfig, R"("max_speed_floors_per_s":0.8)", R"("max_speed_floors_per_s":0)"));
    expect(ReadStatus::BadValue, with(kConfig, R"("acceleration_floors_per_s2":0.3)",
                                      R"("acceleration_floors_per_s2":-0.3)"));
    expect(ReadStatus::BadValue,
           with(kConfig, R"("boarding_time_s":{"mean":1.2)", R"("boarding_time_s":{"mean":-1.2)"));
    expect(ReadStatus::Ok,
           with(kConfig, R"("boarding_time_s":{"mean":1.2)", R"("boarding_time_s":{"mean":0)"));
    expect(ReadStatus::BadValue,
           with(kConfig, R"("max_speed_floors_per_s":0.8)", R"("max_speed_floors_per_s":1e400)"));
}

static void test_required_fields() {
    expect(ReadStatus::MissingField, with(kConfig, R"("initial_floor":0,)", ""));
    expect(ReadStatus::MissingField, with(kConfig, R"("seed":42,)", ""));
    expect(ReadStatus::MissingField, with(kConfig, R"("id":"E1",)", ""));
    expect(ReadStatus::MissingField, R"({"building":{}, "seed":1})");
    expect(ReadStatus::WrongType, R"({"building":5,"seed":1})");
}

static void test_seed_is_only_checked_to_be_a_number() {
    expect(ReadStatus::Ok, with(kConfig, R"("seed":42)", R"("seed":123456789012345678901234567890)"));
    expect(ReadStatus::WrongType, with(kConfig, R"("seed":42)", R"("seed":"abc")"));
    expect(ReadStatus::WrongType, with(kConfig, R"("seed":42)", R"("seed":true)"));
}

static void test_ids() {
    const std::string longest(elevator::MAX_ID_BYTES, 'L');
    expect(ReadStatus::Ok, with(kConfig, R"("id":"E1")", "\"id\":\"" + longest + "\""));
    TEST_ASSERT_EQUAL_STRING(longest.c_str(), reader.config().elevators[0].id);
    expect(ReadStatus::IdTooLong, with(kConfig, R"("id":"E1")", "\"id\":\"" + longest + "L\""));
    expect(ReadStatus::BadValue, with(kConfig, R"("id":"E1")", R"("id":"")"));
    expect(ReadStatus::BadValue, with(kConfig, R"("id":"E1")", R"("id":"E\u00001")"));
    expect(ReadStatus::DuplicateId, with(kConfig, R"("id":"E1")", R"("id":"E2")"));
}

static void test_unknown_extra_keys_are_ignored() {
    expect(ReadStatus::Ok, with(kConfig, R"("initial_floor":0,)", R"("initial_floor":0,"extra":{"x":[1,2.5]},)"));
}

static void test_floor_sets() {
    const std::string e1_floors = R"("id":"E1","floors":{"min":-2,"max":20})";
    expect(ReadStatus::BadValue, with(kConfig, e1_floors, R"("id":"E1","floors":{"min":5,"max":4})"));
    expect(ReadStatus::BadValue, with(kConfig, e1_floors, R"("id":"E1","floors":[1,2,1])"));
    expect(ReadStatus::BadValue, with(kConfig, e1_floors, R"("id":"E1","floors":[])"));
    expect(ReadStatus::BadValue, with(kConfig, e1_floors, R"("id":"E1","floors":[1.5])"));
    expect(ReadStatus::WrongType, with(kConfig, e1_floors, R"("id":"E1","floors":"x")"));
    expect(ReadStatus::MissingField, with(kConfig, e1_floors, R"("id":"E1","floors":{"min":1})"));
    expect(ReadStatus::Ok, with(kConfig, e1_floors, R"("id":"E1","floors":[5.0,4])"));
    TEST_ASSERT_EQUAL_INT32(4, reader.config().elevators[0].floors.listed[0]);

    std::string many = R"("id":"E1","floors":[0)";
    for (int floor = 1; floor <= elevator::MAX_LIST_FLOORS; ++floor) many += "," + std::to_string(floor);
    expect(ReadStatus::OverLimits, with(kConfig, e1_floors, many + "]"));
}

static void test_elevator_count_limits() {
    const std::size_t start = kConfig.find(R"({"id":"E1")");
    const std::size_t end = kConfig.find(R"(,{"id":"E2")");
    const std::string one = kConfig.substr(start, end - start);
    std::string list;
    for (int i = 0; i <= elevator::MAX_ELEVATORS; ++i) {
        if (i > 0) list += ",";
        list += with(one, R"("id":"E1")", "\"id\":\"K" + std::to_string(i) + "\"");
    }
    const std::size_t open = kConfig.find(R"("elevators":[)") + std::strlen(R"("elevators":[)");
    const std::size_t close = kConfig.rfind("]}}");
    const std::string over = kConfig.substr(0, open) + list + kConfig.substr(close);
    TEST_ASSERT_TRUE(over.size() <= static_cast<std::size_t>(elevator::MAX_LINE_BYTES));
    expect(ReadStatus::OverLimits, over);
    expect(ReadStatus::BadValue, kConfig.substr(0, open) + kConfig.substr(close));
}

// ---- ElevatorState --------------------------------------------------------------------

static void test_state_fields() {
    expect(ReadStatus::Ok, kState);
    const elevator::ElevatorStateIn& state = reader.state();
    TEST_ASSERT_EQUAL_STRING("E1", state.elevator_id);
    TEST_ASSERT_EQUAL_HEX64(bits(12.5), bits(state.time_s));
    TEST_ASSERT_EQUAL_INT32(3, state.floor);
    TEST_ASSERT_EQUAL_INT(3, state.queue_len);
    const std::int32_t queue[] = {5, -1, 7};
    TEST_ASSERT_EQUAL_INT32_ARRAY(queue, state.queue, 3);
    TEST_ASSERT_TRUE(state.has_persons);
    TEST_ASSERT_EQUAL_INT32(2, state.persons);
    TEST_ASSERT_TRUE(state.has_load_kg);
    TEST_ASSERT_EQUAL_HEX64(bits(150.5), bits(state.load_kg));
}

static void test_state_absent_or_null_capacity_counts_as_absent() {
    expect(ReadStatus::Ok, R"({"elevator_id":"E1","time_s":0,"floor":0,"queue":[]})");
    TEST_ASSERT_FALSE(reader.state().has_persons);
    TEST_ASSERT_FALSE(reader.state().has_load_kg);
    TEST_ASSERT_EQUAL_INT(0, reader.state().queue_len);
    expect(ReadStatus::Ok, with(with(kState, R"("persons":2)", R"("persons":null)"),
                                R"("load_kg":150.5)", R"("load_kg":null)"));
    TEST_ASSERT_FALSE(reader.state().has_persons);
    TEST_ASSERT_FALSE(reader.state().has_load_kg);
}

static void test_state_refusals() {
    std::string long_queue = R"("queue":[0)";
    for (int i = 1; i <= elevator::MAX_QUEUE; ++i) long_queue += ",1";
    expect(ReadStatus::OverLimits, with(kState, R"("queue":[5,-1,7])", long_queue + "]"));
    expect(ReadStatus::BadValue, with(kState, R"("queue":[5,-1,7])", R"("queue":[1.5])"));
    expect(ReadStatus::WrongType, with(kState, R"("queue":[5,-1,7])", R"("queue":3)"));
    expect(ReadStatus::MissingField, with(kState, R"("floor":3,)", ""));
    expect(ReadStatus::BadValue, with(kState, R"("persons":2)", R"("persons":2.5)"));
    expect(ReadStatus::IdTooLong, with(kState, R"("elevator_id":"E1")",
                                        "\"elevator_id\":\"" + std::string(64, 'x') + "\""));
}

// ---- Request --------------------------------------------------------------------------

static void test_request_fields() {
    expect(ReadStatus::Ok, with(kRequest, R"("src":0)", R"("src":2.0)"));
    const elevator::RequestIn& request = reader.request();
    TEST_ASSERT_EQUAL_STRING("r1", request.request_id);
    TEST_ASSERT_EQUAL_HEX64(bits(3.25), bits(request.time_s));
    TEST_ASSERT_EQUAL_INT32(2, request.src);
    TEST_ASSERT_EQUAL_INT32(7, request.dst);
}

static void test_request_refusals() {
    const std::string longest(elevator::MAX_ID_BYTES, 'L');
    expect(ReadStatus::Ok, with(kRequest, R"("r1")", "\"" + longest + "\""));
    TEST_ASSERT_EQUAL_STRING(longest.c_str(), reader.request().request_id);
    expect(ReadStatus::IdTooLong, with(kRequest, R"("r1")", "\"" + longest + "L\""));
    expect(ReadStatus::BadValue, with(kRequest, R"("r1")", R"("")"));
    expect(ReadStatus::WrongType, with(kRequest, R"("src":0)", R"("src":"a")"));
    expect(ReadStatus::MissingField, with(kRequest, R"(,"dst":7)", ""));
    expect(ReadStatus::BadValue, with(kRequest, R"("time_s":3.25)", R"("time_s":1e400)"));
}

// ---- Response -------------------------------------------------------------------------

static char response[elevator::RESPONSE_BYTES];

static void test_response_is_the_contract_line() {
    const std::size_t len = elevator::write_response("r1", "E2", response, sizeof response);
    TEST_ASSERT_EQUAL_STRING("{\"request_id\":\"r1\",\"elevator_id\":\"E2\"}\n", response);
    TEST_ASSERT_EQUAL_size_t(std::strlen(response), len);
}

static void test_response_echoes_long_ids() {
    const char* forty = "3f2b8c1e-9a4d-4e7b-b6c5-1d2e3f4a5b6c-123";  // costins_a1_edge
    const std::string longest(elevator::MAX_ID_BYTES, 'L');
    elevator::write_response(forty, "E1", response, sizeof response);
    TEST_ASSERT_EQUAL_STRING((std::string("{\"request_id\":\"") + forty + "\",\"elevator_id\":\"E1\"}\n").c_str(),
                             response);
    elevator::write_response(longest.c_str(), longest.c_str(), response, sizeof response);
    TEST_ASSERT_EQUAL_STRING(
        ("{\"request_id\":\"" + longest + "\",\"elevator_id\":\"" + longest + "\"}\n").c_str(), response);
}

static void test_response_escapes_json_specials() {
    elevator::write_response("a\"b\\c\x01\xc3\xa9", "E1", response, sizeof response);
    TEST_ASSERT_EQUAL_STRING("{\"request_id\":\"a\\\"b\\\\c\\u0001\xc3\xa9\",\"elevator_id\":\"E1\"}\n",
                             response);
}

static void test_response_that_does_not_fit_writes_nothing() {
    TEST_ASSERT_EQUAL_size_t(0, elevator::write_response("r1", "E2", response, 20));
}

// ---- numbers and memory ---------------------------------------------------------------

static void test_real_vector_numbers_parse_to_pythons_bits() {
    int checked = 0;
    for (const RealNumber& number : kRealNumbers) {
        double value = 0.0;
        TEST_ASSERT_TRUE_MESSAGE(elevator::parse_double_text(number.text, std::strlen(number.text), &value),
                                 number.text);
        TEST_ASSERT_EQUAL_HEX64_MESSAGE(number.bits, bits(value), number.text);
        // The same text through a whole message: quoting, ArduinoJson, then strtod.
        const std::string line = std::string(R"({"request_id":"r","time_s":)") + number.text +
                                 R"(,"src":0,"dst":1})";
        TEST_ASSERT_TRUE_MESSAGE(read(line) == ReadStatus::Ok, number.text);
        TEST_ASSERT_EQUAL_HEX64_MESSAGE(number.bits, bits(reader.request().time_s), number.text);
        ++checked;
    }
    TEST_ASSERT_TRUE(checked > 800);
}

static void test_arena_exhaustion_is_a_bad_line_not_a_crash() {
    alignas(16) static std::uint8_t small[256];
    static MessageReader tiny(small, sizeof small);
    TEST_ASSERT_TRUE(tiny.read(kConfig.data(), kConfig.size()) == ReadStatus::NoMemory);
    TEST_ASSERT_TRUE(tiny.read(kConfig.data(), kConfig.size()) == ReadStatus::NoMemory);
    expect(ReadStatus::Ok, kConfig);  // the real reader is unaffected
}

static void test_bytes_after_the_object_are_refused() {
    expect(ReadStatus::NotJson, kRequest + kRequest);
    expect(ReadStatus::NotJson, kRequest + " [1]");
    expect(ReadStatus::NotJson, kRequest + " 5");
    expect(ReadStatus::Ok, kRequest + " \t ");
}

static void test_overlong_number_text_is_refused() {
    const std::string digits(elevator::MAX_NUMBER_TEXT + 1, '1');
    expect(ReadStatus::BadValue, with(kRequest, R"("time_s":3.25)", "\"time_s\":" + digits));
    double value = 0.0;
    TEST_ASSERT_FALSE(elevator::parse_double_text(digits.c_str(), digits.size(), &value));
}

// The fullest legal line: an ignored key holding as many distinct numbers as fit.
static std::string full_line(int first) {
    std::string line = R"({"request_id":"r","time_s":0,"src":0,"dst":1,"extra":[)";
    for (int n = first;; ++n) {
        const std::string next = std::to_string(n) + ",";
        if (line.size() + next.size() + 2 > static_cast<std::size_t>(elevator::MAX_LINE_BYTES)) break;
        line += next;
    }
    line.back() = ']';
    return line + "}";
}

// ArduinoJson's slots and the arena's headers are twice as big on a 64-bit host, so this
// uses twice the board's arena. On the board itself the first line takes 52,744 of the
// 65,536 bytes (measured, research R5).
static void test_fullest_lines_fit_the_arena() {
    alignas(16) static std::uint8_t host_arena[2 * elevator::JSON_ARENA_BYTES];
    static MessageReader host_reader(host_arena, sizeof host_arena);
    for (const std::string& line : {full_line(1000), full_line(10000000)}) {
        TEST_ASSERT_EQUAL_STRING("ok", elevator::to_string(host_reader.read(line.data(), line.size())));
        TEST_ASSERT_TRUE(host_reader.arena_used() > 0);
    }
    // A long string grows through reallocate.
    expect(ReadStatus::Ok, with(kRequest, R"("r1")", "\"r1\",\"note\":\"" + std::string(7000, 'n') + "\""));
}

static void test_reader_recovers_after_errors() {
    expect(ReadStatus::NotJson, R"({"building":{)");
    expect(ReadStatus::Ok, kConfig);
    TEST_ASSERT_EQUAL_INT(2, reader.config().elevator_count);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_lines_are_classified_by_key_in_order);
    RUN_TEST(test_other_lines_are_refused);
    RUN_TEST(test_valid_config_is_read_exactly);
    RUN_TEST(test_integers_accept_whole_floats_only);
    RUN_TEST(test_elevator_value_checks);
    RUN_TEST(test_required_fields);
    RUN_TEST(test_seed_is_only_checked_to_be_a_number);
    RUN_TEST(test_ids);
    RUN_TEST(test_unknown_extra_keys_are_ignored);
    RUN_TEST(test_floor_sets);
    RUN_TEST(test_elevator_count_limits);
    RUN_TEST(test_state_fields);
    RUN_TEST(test_state_absent_or_null_capacity_counts_as_absent);
    RUN_TEST(test_state_refusals);
    RUN_TEST(test_request_fields);
    RUN_TEST(test_request_refusals);
    RUN_TEST(test_response_is_the_contract_line);
    RUN_TEST(test_response_echoes_long_ids);
    RUN_TEST(test_response_escapes_json_specials);
    RUN_TEST(test_response_that_does_not_fit_writes_nothing);
    RUN_TEST(test_real_vector_numbers_parse_to_pythons_bits);
    RUN_TEST(test_arena_exhaustion_is_a_bad_line_not_a_crash);
    RUN_TEST(test_bytes_after_the_object_are_refused);
    RUN_TEST(test_overlong_number_text_is_refused);
    RUN_TEST(test_fullest_lines_fit_the_arena);
    RUN_TEST(test_reader_recovers_after_errors);
    return UNITY_END();
}
