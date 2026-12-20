#include "messages.h"

#include <ArduinoJson.h>

#include <cmath>
#include <cstdlib>
#include <cstring>

#include "bounded_writer.h"
#include "number_tag.h"

namespace elevator {

namespace {

using ArduinoJson::DeserializationError;
using ArduinoJson::JsonArrayConst;
using ArduinoJson::JsonDocument;
using ArduinoJson::JsonObjectConst;
using ArduinoJson::JsonPairConst;
using ArduinoJson::JsonString;
using ArduinoJson::JsonVariantConst;

// Scratch for one floor list while it is checked (single-threaded, so one is enough).
std::int32_t g_list_values[MAX_LIST_FLOORS];

#define RETURN_IF_BAD(expr)                          \
    do {                                             \
        const ReadStatus status_ = (expr);           \
        if (status_ != ReadStatus::Ok) return status_; \
    } while (0)

// The field being read, so a refused line can be logged with it (contracts/console.md).
const char* g_field = "";

template <typename Object>  // JsonObjectConst or JsonVariantConst
JsonVariantConst at(Object object, const char* name) {
    g_field = name;
    return object[name];
}

bool has_key(JsonObjectConst object, const char* name) {
    for (JsonPairConst pair : object) {
        if (std::strcmp(pair.key().c_str(), name) == 0) return true;
    }
    return false;
}

// A number field: after quoting it is a string holding one JSON number.
ReadStatus number_text(JsonVariantConst value, JsonString* out) {
    if (value.isNull()) return ReadStatus::MissingField;
    if (!value.is<JsonString>()) return ReadStatus::WrongType;  // bool, object, array
    const JsonString text = value.as<JsonString>();
    if (!is_json_number(text.c_str(), text.size())) return ReadStatus::WrongType;
    *out = text;
    return ReadStatus::Ok;
}

ReadStatus read_double(JsonVariantConst value, double* out) {
    JsonString text;
    RETURN_IF_BAD(number_text(value, &text));
    return parse_double_text(text.c_str(), text.size(), out) ? ReadStatus::Ok : ReadStatus::BadValue;
}

ReadStatus read_int(JsonVariantConst value, std::int32_t* out) {
    JsonString text;
    RETURN_IF_BAD(number_text(value, &text));
    return parse_int_text(text.c_str(), text.size(), out) ? ReadStatus::Ok : ReadStatus::BadValue;
}

ReadStatus read_positive(JsonVariantConst value, double* out) {
    RETURN_IF_BAD(read_double(value, out));
    return *out > 0.0 ? ReadStatus::Ok : ReadStatus::BadValue;
}

ReadStatus read_not_negative(JsonVariantConst value, double* out) {
    RETURN_IF_BAD(read_double(value, out));
    return *out >= 0.0 ? ReadStatus::Ok : ReadStatus::BadValue;
}

// An id: a string of 1 to MAX_ID_BYTES bytes with no NUL inside (a C string cannot hold one).
ReadStatus read_id(JsonVariantConst value, char* out) {
    if (value.isNull()) return ReadStatus::MissingField;
    if (!value.is<JsonString>()) return ReadStatus::WrongType;
    const JsonString text = value.as<JsonString>();
    if (text.size() == 0) return ReadStatus::BadValue;
    if (text.size() > static_cast<std::size_t>(MAX_ID_BYTES)) return ReadStatus::IdTooLong;
    if (std::strlen(text.c_str()) != text.size()) return ReadStatus::BadValue;
    std::memcpy(out, text.c_str(), text.size());
    out[text.size()] = '\0';
    return ReadStatus::Ok;
}

ReadStatus floors_status(FloorsStatus status) {
    switch (status) {
        case FloorsStatus::Ok:
            return ReadStatus::Ok;
        case FloorsStatus::TooMany:
            return ReadStatus::OverLimits;
        case FloorsStatus::Empty:
        case FloorsStatus::Repeated:
        case FloorsStatus::Reversed:
            break;
    }
    return ReadStatus::BadValue;
}

// Floors: {"min": a, "max": b} or a list of floors (floors.py).
ReadStatus read_floors(JsonVariantConst value, Floors* out) {
    if (value.isNull()) return ReadStatus::MissingField;
    if (value.is<JsonObjectConst>()) {
        std::int32_t lowest = 0;
        std::int32_t highest = 0;
        RETURN_IF_BAD(read_int(at(value, "min"), &lowest));
        RETURN_IF_BAD(read_int(at(value, "max"), &highest));
        g_field = "floors";
        return floors_status(Floors::from_range(lowest, highest, out));
    }
    if (!value.is<JsonArrayConst>()) return ReadStatus::WrongType;
    const JsonArrayConst list = value.as<JsonArrayConst>();
    if (list.size() > static_cast<std::size_t>(MAX_LIST_FLOORS)) return ReadStatus::OverLimits;
    int count = 0;
    for (JsonVariantConst floor : list) RETURN_IF_BAD(read_int(floor, &g_list_values[count++]));
    return floors_status(Floors::from_list(g_list_values, count, out));
}

ReadStatus read_elevator(JsonVariantConst value, ElevatorConfig* out) {
    if (value.isNull()) return ReadStatus::MissingField;
    if (!value.is<JsonObjectConst>()) return ReadStatus::WrongType;
    *out = ElevatorConfig{};
    RETURN_IF_BAD(read_id(at(value, "id"), out->id));
    RETURN_IF_BAD(read_floors(at(value, "floors"), &out->floors));
    RETURN_IF_BAD(read_int(at(value, "initial_floor"), &out->initial_floor));
    RETURN_IF_BAD(read_positive(at(value, "max_weight_kg"), &out->max_weight_kg));
    RETURN_IF_BAD(read_int(at(value, "max_persons"), &out->max_persons));
    if (out->max_persons < 1) return ReadStatus::BadValue;
    RETURN_IF_BAD(read_not_negative(at(value, "door_open_s"), &out->door_open_s));
    RETURN_IF_BAD(read_not_negative(at(value, "door_close_s"), &out->door_close_s));
    RETURN_IF_BAD(read_positive(at(value, "max_speed_floors_per_s"), &out->max_speed_floors_per_s));
    RETURN_IF_BAD(read_positive(at(value, "acceleration_floors_per_s2"), &out->acceleration_floors_per_s2));
    const JsonVariantConst boarding = at(value, "boarding_time_s");
    if (boarding.isNull()) return ReadStatus::MissingField;
    if (!boarding.is<JsonObjectConst>()) return ReadStatus::WrongType;
    RETURN_IF_BAD(read_not_negative(at(boarding, "mean"), &out->boarding_time_s.mean));
    RETURN_IF_BAD(read_not_negative(at(boarding, "std"), &out->boarding_time_s.std));
    return read_not_negative(at(boarding, "min"), &out->boarding_time_s.min);
}

ReadStatus read_config(JsonObjectConst root, SimulationConfigIn* out) {
    const JsonVariantConst building = at(root, "building");
    if (!building.is<JsonObjectConst>()) return ReadStatus::WrongType;  // present, so not missing
    JsonString seed;
    RETURN_IF_BAD(number_text(at(root, "seed"), &seed));  // type only: never converted

    out->elevator_count = 0;
    RETURN_IF_BAD(read_floors(at(building, "floors"), &out->floors));
    const JsonVariantConst elevators = at(building, "elevators");
    if (elevators.isNull()) return ReadStatus::MissingField;
    if (!elevators.is<JsonArrayConst>()) return ReadStatus::WrongType;
    const JsonArrayConst list = elevators.as<JsonArrayConst>();
    if (list.size() == 0) return ReadStatus::BadValue;
    if (list.size() > static_cast<std::size_t>(MAX_ELEVATORS)) return ReadStatus::OverLimits;
    int count = 0;
    for (JsonVariantConst elevator : list) {
        ElevatorConfig& config = out->elevators[count];
        RETURN_IF_BAD(read_elevator(elevator, &config));
        for (int earlier = 0; earlier < count; ++earlier) {
            if (std::strcmp(out->elevators[earlier].id, config.id) != 0) continue;
            g_field = "id";
            return ReadStatus::DuplicateId;
        }
        ++count;
    }
    out->elevator_count = count;
    return ReadStatus::Ok;
}

ReadStatus read_state(JsonObjectConst root, ElevatorStateIn* out) {
    out->queue_len = 0;
    out->has_persons = false;
    out->has_load_kg = false;
    RETURN_IF_BAD(read_id(at(root, "elevator_id"), out->elevator_id));
    RETURN_IF_BAD(read_double(at(root, "time_s"), &out->time_s));
    RETURN_IF_BAD(read_int(at(root, "floor"), &out->floor));
    const JsonVariantConst queue = at(root, "queue");
    if (!queue.is<JsonArrayConst>()) return queue.isNull() ? ReadStatus::MissingField : ReadStatus::WrongType;
    const JsonArrayConst list = queue.as<JsonArrayConst>();
    if (list.size() > static_cast<std::size_t>(MAX_QUEUE)) return ReadStatus::OverLimits;
    int count = 0;
    for (JsonVariantConst floor : list) RETURN_IF_BAD(read_int(floor, &out->queue[count++]));
    out->queue_len = count;
    // persons and load_kg are optional: absent or null both mean "not reported".
    if (!at(root, "persons").isNull()) {
        RETURN_IF_BAD(read_int(at(root, "persons"), &out->persons));
        out->has_persons = true;
    }
    if (!at(root, "load_kg").isNull()) {
        RETURN_IF_BAD(read_double(at(root, "load_kg"), &out->load_kg));
        out->has_load_kg = true;
    }
    return ReadStatus::Ok;
}

ReadStatus read_request(JsonObjectConst root, RequestIn* out) {
    RETURN_IF_BAD(read_id(at(root, "request_id"), out->request_id));
    RETURN_IF_BAD(read_double(at(root, "time_s"), &out->time_s));
    RETURN_IF_BAD(read_int(at(root, "src"), &out->src));
    return read_int(at(root, "dst"), &out->dst);
}

#undef RETURN_IF_BAD

// An ArduinoJson custom reader over the quoted line that remembers how far the parser
// read, so bytes after the first value can be refused as Python's json.loads does.
class LineReader {
public:
    LineReader(const char* text, std::size_t len) : text_(text), len_(len) {}

    int read() { return pos_ < len_ ? static_cast<unsigned char>(text_[pos_++]) : -1; }

    std::size_t readBytes(char* out, std::size_t n) {
        std::size_t copied = 0;
        while (copied < n && pos_ < len_) out[copied++] = text_[pos_++];
        return copied;
    }

    bool only_whitespace_left() const {
        for (std::size_t i = pos_; i < len_; ++i) {
            const char c = text_[i];
            if (c != ' ' && c != '\t' && c != '\r' && c != '\n') return false;
        }
        return true;
    }

private:
    const char* text_;
    std::size_t len_;
    std::size_t pos_ = 0;
};

bool put_json_string(BoundedWriter& writer, const char* text) {
    static const char kHex[] = "0123456789abcdef";
    if (!writer.put('"')) return false;
    for (const char* p = text; *p != '\0'; ++p) {
        const unsigned char c = static_cast<unsigned char>(*p);
        bool ok = true;
        if (c == '"' || c == '\\') {
            ok = writer.put('\\') && writer.put(static_cast<char>(c));
        } else if (c < 0x20) {
            const char escaped[] = {'\\', 'u', '0', '0', kHex[c >> 4], kHex[c & 0xF]};
            ok = writer.put(escaped, sizeof escaped);
        } else {
            ok = writer.put(static_cast<char>(c));  // UTF-8 bytes go out as they are
        }
        if (!ok) return false;
    }
    return writer.put('"');
}

}  // namespace

const char* to_string(ReadStatus status) {
    switch (status) {
        case ReadStatus::Ok: return "ok";
        case ReadStatus::NotJson: return "not json";
        case ReadStatus::BadNumber: return "bad number";
        case ReadStatus::LineTooLong: return "line too long";
        case ReadStatus::NoMemory: return "no memory";
        case ReadStatus::UnknownMessage: return "unknown message";
        case ReadStatus::MissingField: return "missing field";
        case ReadStatus::WrongType: return "wrong type";
        case ReadStatus::BadValue: return "bad value";
        case ReadStatus::IdTooLong: return "id too long";
        case ReadStatus::OverLimits: return "over limits";
        case ReadStatus::DuplicateId: return "duplicate id";
    }
    return "unknown status";
}

MessageReader::MessageReader(void* arena, std::size_t arena_bytes) : arena_(arena, arena_bytes) {}

ReadStatus MessageReader::read(const char* line, std::size_t len) {
    classified_ = false;
    if (len > static_cast<std::size_t>(MAX_LINE_BYTES)) return ReadStatus::LineTooLong;
    std::size_t quoted_len = 0;
    switch (quote_numbers(line, len, quoted_, sizeof quoted_, &quoted_len)) {
        case QuoteStatus::Ok: break;
        case QuoteStatus::BadNumber: return ReadStatus::BadNumber;
        case QuoteStatus::TooLong: return ReadStatus::LineTooLong;
    }

    arena_.reset();
    JsonDocument doc(&arena_);  // destroyed before the next reset
    LineReader input(quoted_, quoted_len);
    const DeserializationError error = deserializeJson(doc, input);
    if (error == DeserializationError::NoMemory) return ReadStatus::NoMemory;
    if (error || !input.only_whitespace_left()) return ReadStatus::NotJson;
    if (doc.overflowed()) return ReadStatus::NoMemory;
    if (!doc.is<JsonObjectConst>()) return ReadStatus::UnknownMessage;
    const JsonObjectConst root = doc.as<JsonObjectConst>();

    ReadStatus status = ReadStatus::UnknownMessage;
    if (has_key(root, "building")) {
        kind_ = LineKind::SimulationConfig;
        status = read_config(root, &config_);
    } else if (has_key(root, "queue")) {
        kind_ = LineKind::ElevatorState;
        status = read_state(root, &state_);
    } else if (has_key(root, "src")) {
        kind_ = LineKind::Request;
        status = read_request(root, &request_);
    }
    classified_ = status != ReadStatus::UnknownMessage;
    field_ = g_field;
    return status;
}

bool parse_double_text(const char* text, std::size_t len, double* out) {
    if (len > MAX_NUMBER_TEXT || !is_json_number(text, len)) return false;
    char* end = nullptr;
    const double value = std::strtod(text, &end);  // correctly rounded on both targets (R2)
    if (end != text + len || !std::isfinite(value)) return false;
    *out = value;
    return true;
}

bool parse_int_text(const char* text, std::size_t len, std::int32_t* out) {
    double value = 0.0;
    if (!parse_double_text(text, len, &value)) return false;
    if (value < -2147483648.0 || value > 2147483647.0) return false;
    const std::int32_t whole = static_cast<std::int32_t>(value);
    if (static_cast<double>(whole) != value) return false;  // 4.0 is 4; 4.5 is refused
    *out = whole;
    return true;
}

std::size_t write_response(const char* request_id, const char* elevator_id, char* out,
                           std::size_t capacity) {
    if (capacity == 0) return 0;
    BoundedWriter writer(out, capacity);
    const bool ok = writer.put("{\"request_id\":") && put_json_string(writer, request_id) &&
                    writer.put(",\"elevator_id\":") && put_json_string(writer, elevator_id) &&
                    writer.put("}\n");
    if (!ok) {
        out[0] = '\0';
        return 0;
    }
    return writer.finish();
}

}  // namespace elevator
