# Contract: hardware parity tool `scripts/esp32_parity.py` (FR-018)

Runs on the PC (Windows PowerShell or any OS) with the project's environment: `uv run python scripts/esp32_parity.py <mode> [options]`.

## Modes

### `vectors`

```text
uv run python scripts/esp32_parity.py vectors [--host 192.168.4.1] [--port 5000] [--files GLOB] [--yes] [--noise]
```

- Groups `parity/vectors/*.jsonl` by algorithm and alpha (from each header). Before each group it prints the console command to type (for example `algo scan`, or `algo costins` + `alpha 0`) and waits for Enter.
- For each file: one new TCP connection; sends only the contract lines (`SimulationConfig`, `ElevatorState`, `Request`) in file order, never the header, `Response` or `score_gap` lines (the header's `building` key would look like a `SimulationConfig`); after each `Request`, reads one line with a 2 s guard timeout; compares it with the expected `Response` (parsed JSON, exact string equality of both fields).
- Answer time: for each `Request`, the time from starting to send that group's states to receiving the reply line (the same span `RemoteDispatcher` measures). Reported per file as min / avg / max in ms (SC-004, including the soak files).
- `--yes`: skip the Enter prompt before each group (for tests and CI-style runs).
- Lines that arrive within 0.1 s after a file's last answer are counted as `unexpected`, with or without `--noise`.
- `--noise`: before each configuration and each group, also sends a fixed, deterministic set of bad lines (not JSON, bad numbers, unknown messages, an over-long line, an id over 63 bytes, unknown and duplicate states). Before each group it also sends a broken copy of that group, with a bad line inside and its own request id. No answer is expected to any of them; any line received in reply is counted as `unexpected`. Mismatches and missing answers are still counted on the valid requests (US4, SC-005). The answer times then include the handling of the bad lines, so SC-004 is measured without `--noise`.
- Output per file: `<file>: <n> requests, <m> mismatches, <k> missing[, <u> unexpected], time min/avg/max <a>/<b>/<c> ms`; per mismatch: `request_id expected actual near_tie`.
- Exit code 0 only when every file has 0 mismatches, 0 missing and 0 unexpected.

### `run`

```text
uv run python scripts/esp32_parity.py run [--algo FCFS|SCAN|CostInsertion] [--alpha 1.0] [--config contracts/example.config.json] [--requests <csv>] [--timeout-ms 200]
```

- Runs the simulation twice through the engine's public loader: with the local dispatcher, and with `RemoteDispatcher` whose fallback is the same algorithm.
- Compares the two `output.csv` byte for byte and prints `RemoteDispatcher.stats()`: remote answers, fallbacks by reason (`timeout`, `malformed`, `rule8`, `closed`), latency min / avg / max in ms.
- Exit code 0 only when the files are identical and there are 0 fallbacks.

- A run without any request is an error, not a success.

## Not done by the tool

- It never changes the board's settings itself (the console is the operator's).
- It writes outputs only to a temporary folder it prints; nothing in `data/`.
