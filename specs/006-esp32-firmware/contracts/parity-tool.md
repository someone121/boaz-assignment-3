# Contract: hardware parity tool `scripts/esp32_parity.py` (FR-018)

Runs on the PC (Windows PowerShell or any OS) with the project's environment: `uv run python scripts/esp32_parity.py <mode> [options]`.

## Modes

### `vectors`

```text
uv run python scripts/esp32_parity.py vectors [--host 192.168.4.1] [--port 5000] [--files GLOB]
```

- Groups `parity/vectors/*.jsonl` by algorithm and alpha (from each header). Before each group it prints the console command to type (for example `algo scan`, or `algo costins` + `alpha 0`) and waits for Enter.
- For each file: one new TCP connection; sends only the contract lines (`SimulationConfig`, `ElevatorState`, `Request`) in file order, never the header, `Response` or `score_gap` lines (the header's `building` key would look like a `SimulationConfig`); after each `Request`, reads one line with a 2 s guard timeout; compares it with the expected `Response` (parsed JSON, exact string equality of both fields).
- Output per file: `<file>: <n> requests, <m> mismatches, <k> missing`; per mismatch: `request_id expected actual near_tie`.
- Exit code 0 only when every file has 0 mismatches and 0 missing.

### `run`

```text
uv run python scripts/esp32_parity.py run [--algo FCFS|SCAN|CostInsertion] [--alpha 1.0] [--config contracts/example.config.json] [--requests <csv>] [--timeout-ms 200]
```

- Runs the simulation twice through the engine's public loader: with the local dispatcher, and with `RemoteDispatcher` whose fallback is the same algorithm.
- Compares the two `output.csv` byte for byte and prints `RemoteDispatcher.stats()`: remote answers, fallbacks by reason (`timeout`, `malformed`, `rule8`, `closed`), latency min / avg / max in ms.
- Exit code 0 only when the files are identical and there are 0 fallbacks.

## Not done by the tool

- It never changes the board's settings itself (the console is the operator's).
- It writes outputs only to a temporary folder it prints; nothing in `data/`.
