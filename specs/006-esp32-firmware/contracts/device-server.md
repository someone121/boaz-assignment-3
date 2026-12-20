# Contract: device server behaviour (server side of esp32-wire.md)

This is the device's side of feature 004's [esp32-wire.md](../../004-dispatchers/contracts/esp32-wire.md). It adds nothing to the wire; it fixes how the server reacts to every input. The session state machine is in [data-model.md](../data-model.md#session-state-machine-wiresession).

## Listening

- Network: own access point `elevator-dispatch` at `192.168.4.1` (default), or station mode when `secrets.h` sets `STA_SSID` (falls back to the access point after 15 s).
- TCP port 5000. One client. A new connection replaces the current one; the session restarts UNCONFIGURED. No idle timeout.

## Per line

| Input line | Session effect | Written to client |
|---|---|---|
| `SimulationConfig`, valid and within limits | model reset; pending console settings applied; → READY | nothing |
| `SimulationConfig`, invalid or over limits | model discarded; → UNCONFIGURED | nothing |
| `ElevatorState`, valid, known id, first for that id since the last `Request` | stored in the collection | nothing |
| `ElevatorState` whose id is already collected, when the collection is complete or invalid | starts a new collection with this state | nothing |
| `ElevatorState`, invalid, unknown id, or a repeat inside an incomplete valid group | collection marked invalid | nothing |
| `Request`, not configured, collection incomplete or invalid, or id > 63 bytes | collection cleared; book untouched | nothing |
| `Request` otherwise | CostInsertion reconciles every elevator's passengers (always, even if the request is then refused); the algorithm decides; collection cleared | one `Response` line, or nothing when no elevator serves `src` and `dst`, or (CostInsertion only) `src == dst`; only an answered passenger is remembered |
| not JSON, bad number, unknown message, too long | if COLLECTING: collection marked invalid | nothing |

- Lines are processed in arrival order and each `Request` is answered before the next line is read, so an answer is never sent after a newer `Request` has been read (spec FR-004).
- The `Response` is `{"request_id":...,"elevator_id":...}` in that key order, compact, `\n`-terminated, written in one call, Nagle off.

## Guarantees

- Same answers as Python for every stream with zero fallbacks (spec SC-003); proven by all 15 parity vectors on the host and on the board.
- The device never writes anything except `Response` lines to the client.
