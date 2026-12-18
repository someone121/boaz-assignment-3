// Reading contract lines and writing Response (feature 006, data-model.md "Contract
// messages", research R2, R5, R6).
//
// One MessageReader turns a framed line into a SimulationConfigIn, an ElevatorStateIn or
// a RequestIn, checking only what the algorithms need and never refusing what Python
// accepts. Numbers are quoted first (number_tag.h) and converted with strtod, so every
// double is Python's. All storage is inside the reader or the caller's arena.
#pragma once

#include <cstddef>
#include <cstdint>

#include "arena.h"
#include "core_limits.h"
#include "model.h"

namespace elevator {

/// Which message a line holds, decided by key in this order: building, queue, src.
enum class LineKind : std::uint8_t { SimulationConfig, ElevatorState, Request };

/// Result of MessageReader::read(); anything but Ok means the line is dropped.
enum class ReadStatus : std::uint8_t {
    Ok,
    NotJson,         ///< ArduinoJson could not parse the line.
    BadNumber,       ///< A number breaks the JSON grammar (or a bare word, or a NUL byte).
    LineTooLong,     ///< Over MAX_LINE_BYTES, or its quoted copy does not fit.
    NoMemory,        ///< The arena is full.
    UnknownMessage,  ///< Not an object with building, queue or src.
    MissingField,    ///< A required field is absent (or null).
    WrongType,       ///< A field has the wrong JSON type.
    BadValue,        ///< A field has the right type but a refused value.
    IdTooLong,       ///< An id over MAX_ID_BYTES.
    OverLimits,      ///< More elevators, list floors or queue entries than the limits allow.
    DuplicateId,     ///< Two elevators share an id.
};

/// Short lowercase reason, used in the board's "dropped:" log lines.
const char* to_string(ReadStatus status);

/// The SimulationConfig fields the algorithms use.
struct SimulationConfigIn {
    Floors floors;
    int elevator_count = 0;
    ElevatorConfig elevators[MAX_ELEVATORS];
};

/// One ElevatorState line.
struct ElevatorStateIn {
    char elevator_id[ID_BUFFER_BYTES] = {};
    double time_s = 0.0;
    std::int32_t floor = 0;
    std::int32_t queue[MAX_QUEUE] = {};
    int queue_len = 0;
    bool has_persons = false;  ///< Absent or null counts as room (004 FR-003).
    std::int32_t persons = 0;
    bool has_load_kg = false;  ///< Absent or null counts as room.
    double load_kg = 0.0;
};

/// One Request line.
struct RequestIn {
    char request_id[ID_BUFFER_BYTES] = {};
    double time_s = 0.0;
    std::int32_t src = 0;
    std::int32_t dst = 0;
};

/// Reads contract lines. Large (tens of KB): keep it static.
class MessageReader {
public:
    /// arena: the static buffer behind ArduinoJson (JSON_ARENA_BYTES on the board),
    /// aligned to alignof(std::max_align_t).
    MessageReader(void* arena, std::size_t arena_bytes);
    MessageReader(const MessageReader&) = delete;
    MessageReader& operator=(const MessageReader&) = delete;

    /// Reads one framed line (without its ending). On Ok, kind() says which of
    /// config(), state() or request() now holds it; the other two are untouched. After any
    /// other status, the struct of the line's kind may be half written: use none of it.
    ReadStatus read(const char* line, std::size_t len);

    LineKind kind() const { return kind_; }
    const SimulationConfigIn& config() const { return config_; }
    const ElevatorStateIn& state() const { return state_; }
    const RequestIn& request() const { return request_; }
    /// Arena bytes the last line used (tests check the worst case fits).
    std::size_t arena_used() const { return arena_.used(); }

private:
    char quoted_[QUOTED_LINE_BYTES];
    ArenaAllocator arena_;
    LineKind kind_ = LineKind::Request;
    SimulationConfigIn config_;
    ElevatorStateIn state_;
    RequestIn request_;
};

/// Longest number text converted. Python prints at most about 25 characters; the cap keeps
/// newlib's strtod off the heap for absurd digit strings.
constexpr std::size_t MAX_NUMBER_TEXT = 64;

/// Parses text[0, len), one JSON number followed by a byte that cannot continue it (a
/// terminator in practice), to Python's double. False if it is not a finite number or is
/// longer than MAX_NUMBER_TEXT.
bool parse_double_text(const char* text, std::size_t len, double* out);

/// Parses a whole number within int32, written as 4 or 4.0 (Python's _int).
bool parse_int_text(const char* text, std::size_t len, std::int32_t* out);

/// Room for any Response: two ids of MAX_ID_BYTES, each byte escaped to at most 6.
constexpr int RESPONSE_BYTES = 1024;

/// Writes {"request_id":"...","elevator_id":"..."} and "\n" (key order of the contract),
/// escaping as JSON requires. Returns the length, or 0 (and writes nothing useful) when
/// it does not fit.
std::size_t write_response(const char* request_id, const char* elevator_id, char* out,
                           std::size_t capacity);

}  // namespace elevator
