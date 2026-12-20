// Fixed limits of the dispatch firmware (feature 006, research R5, FR-015).
//
// Every table is statically sized from these constants; the board never allocates
// per line or per request. A message that exceeds a limit is refused at configure
// or on arrival, never truncated.
//
// Named core_limits.h, not limits.h: lib/elevator_core is on the include path, and a
// file called limits.h would shadow the C standard header.
#pragma once

namespace elevator {

/// Elevators in one building (the example and parity buildings have 2, the GUI demo 3).
constexpr int MAX_ELEVATORS = 16;
/// Entries in one explicit floor list; a {min,max} range is stored as two ints, never expanded.
constexpr int MAX_LIST_FLOORS = 256;
/// Floors in one ElevatorState.queue.
constexpr int MAX_QUEUE = 256;
/// CostInsertion's remembered passengers per elevator (parity-vectors.md rule 8; Python's constant).
constexpr int MAX_REMEMBERED_PER_ELEVATOR = 64;
/// Longest request_id or elevator id in bytes (parity-vectors.md rule 9).
constexpr int MAX_ID_BYTES = 63;
/// Storage for one id: the bytes plus the terminator.
constexpr int ID_BUFFER_BYTES = MAX_ID_BYTES + 1;
/// Longest accepted line, without its newline (the longest vector line is 828 bytes).
constexpr int MAX_LINE_BYTES = 8192;
/// Buffer for a line after number quoting: each number grows by two quotes, so the worst
/// case (one-digit numbers separated by commas) needs at most three times the line (research R2).
constexpr int QUOTED_LINE_BYTES = 3 * MAX_LINE_BYTES;
/// Static arena behind the ArduinoJson document (research R2, R5).
constexpr int JSON_ARENA_BYTES = 64 * 1024;

}  // namespace elevator
