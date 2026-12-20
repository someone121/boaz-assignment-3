# ESP32 wire protocol (feature 004 side; item 11)

This is the protocol between `RemoteDispatcher` (the client, on the PC) and the ESP32 firmware (the server, a later
feature). It carries only **class-contract messages**. No envelope, type tag or extra key is added (constitution I).

## Transport

- TCP. The ESP32 listens on `esp32.port` at `esp32.host` (runtime_config, defaults `192.168.4.1:5000`).
- The text is UTF-8. Each message is one compact JSON object (no spaces, no newline inside it) followed by `\n`.
  The receiver also accepts `\r\n`.
- There is one connection per configured run. The client never reconnects in the middle of a run (spec clarify Q3).
  Every `configure` closes the previous connection and opens a new one, so a late reply from an earlier run can
  never be read as an answer (request ids repeat when the same requests are replayed).
- A reply line is at most 4096 bytes (`MAX_LINE_BYTES`, without its line ending). A longer line is `malformed`, and
  the client drops the connection, because the stream cannot be resynchronised.
- The engine closes the connection at the end of `run_to_completion` (a headless run). A manual request after that is answered by the local
  fallback (`not_connected`) until the next `configure` (a reset). A run stepped with `advance` (the GUI) keeps the
  connection, so passengers added by hand after the last delivery are still answered by the ESP32.

## Message flow

```text
client                                   server (ESP32)
  ── SimulationConfig ─────────────────►   (re)initialize model; no reply
  ── ElevatorState (×N, config order) ─►   update model
  ── Request ──────────────────────────►   choose
  ◄──────────────────────────── Response   {"request_id": ..., "elevator_id": ...}
  ── ElevatorState ×N, Request ... (repeat)
  ── SimulationConfig (on reset) ──────►   full reset of the model
```

How the server tells the messages apart, by their keys:

| Message | Distinguishing key |
|---|---|
| `SimulationConfig` | `building` |
| `ElevatorState` | `queue` |
| `Request` | `src` |

The client sends `persons` and `load_kg` in every state.

## Timing and failures (client side)

- The client waits for the `Response` until `timeout_ms` after it starts sending the states.
- A reply line whose `request_id` is not the current request is discarded (a stale reply).
- If no matching reply arrives before the deadline, the local fallback answers and the reason is `timeout`. The
  connection stays open.
- A reply line that is not JSON (any parser error) or not a contract `Response`, or a matching reply whose elevator does not serve both `src` and `dst`
  (rule 8), is replaced by the fallback's answer (reason `malformed` or `rule8`).
- If the connection is closed or reset, the fallback answers, and every later request up to the next `configure`
  is answered locally with no I/O.

## What the firmware must do (for the later feature)

- Answer each `Request` with exactly one `Response` line, after all the `ElevatorState` lines that precede it.
- Run the same algorithm and arithmetic as the Python one (research R3) and pass every vector in `parity/vectors/`:
  the strict set and the real set. Follow the "C++ requirements for the firmware feature" in
  [parity-vectors.md](parity-vectors.md): doubles, `ARDUINOJSON_USE_DOUBLE 1`, correctly rounded parsing,
  `std::sqrt`, `-ffp-contract=off`.
- Never send or expect `score_gap` lines. They exist only in vector files.
- Algorithm selection and `alpha` are configured on the device; they are not sent over the wire.
