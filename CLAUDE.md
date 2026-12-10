# Project: "Elevators or Not to Be" – Smart Elevator Dispatch (I2SE Ex3, Ariel University)

## Sources of truth (read before any planning)
1. docs/assignment.pdf – the 12 required items. Every feature must trace to an item number.
2. docs/spec-source.md – our approved design. Do not contradict it; if something is unclear, ask.
3. contracts/elevator-contract.schema.json – the class-wide JSON contract (JSON Schema 2020-12).
   It is FROZEN. Never edit it, never add fields to config.json. Its documentation is docs/CONTRACT.md
   and a valid example is contracts/example.config.json.

## Workflow
- Planning ONLY through Spec Kit: /speckit-constitution -> specify -> clarify -> plan -> tasks -> analyze -> implement.
  Do not use ECC's /plan for this repo.
- Implementation uses ECC: test-first (TDD) for every task, then a code-review pass before marking a task done.
- One feature = one branch = one specs/NNN-name folder. Never commit directly to main.
- Commit after every task. Push the branch to origin at the end of every phase and whenever
  the user stops for the day. Open a pull request only when the user asks.
- Stop and ask the user when: the contract seems to require a change, a spec decision is ambiguous,
  or a task would touch files owned by the other track.
- The development machine is Windows (PowerShell). Use commands that work there.

## Fixed technical decisions
- Simulator: Python 3.11+, managed with uv. Tests: pytest. Lint/format: ruff. Validation: jsonschema.
- GUI: tkinter + Canvas only (no pygame). GUI and headless share the same engine.
- Single-threaded, fully deterministic simulation: the same seed + inputs => byte-identical output.csv.
- All randomness comes from one seeded RNG passed in explicitly (no global random).
- Firmware: ESP32, PlatformIO, Arduino framework, C++, ArduinoJson v7, WiFi TCP, one JSON object per line.
- All dispatchers implement the same Dispatcher interface (Strategy pattern), in the contract's message order:
  configure(config: SimulationConfig) -> None  (once per run and on every reset, before anything else), then
  assign(request, elevator_states) -> Response(request_id, elevator_id). assign before configure is an error.
  Algorithms: FCFS, SCAN, CostInsertion (main), RemoteDispatcher (ESP32, timeout + fallback to local).
- Dispatchers keep an internal model of the elevators (contract sections 8 and 10) and must be deterministic:
  the same sequence of messages (SimulationConfig, ElevatorState, Request) gives the same Responses in Python and on the ESP32.

## Formats (exact)
- config.json: only `seed` and `building`, validated against the contract schema.
- runtime_config.json: everything else (traffic profile, arrival rate, duration, passenger weight
  distribution, dispatcher name + alpha, ESP host/port/timeout_ms, GUI defaults).
- requests.csv header: request_id,time_s,src,dst  (UTF-8, comma, '.' decimal, sorted by time_s then request_id)
- output.csv header: request_id,time_s,src,dst,elevator_id,event,floor  with events ASSIGN, PICKUP, DROPOFF.
- ASSIGN is logged at the request's time_s. wait = PICKUP-ASSIGN, ride = DROPOFF-PICKUP, total = DROPOFF-ASSIGN.

## Domain rules
- Units: floors, floors/s, floors/s^2 (acceleration == deceleration), seconds.
- Per-passenger random values are keyed on (seed, ORIGINAL request_id), independent of draw order
  (never a shared sequential stream); a re-request "<original>-k" uses the original id.
- boarding_time_s ~ Normal(mean, std) of the serving elevator, truncated at min (keyed as above).
- Passenger weight is not in the CSV: Normal(mean, std) from runtime_config, clamped to [min, max] (keyed as above).
- Capacity = BOTH max_persons and max_weight_kg. A full elevator at src => passenger re-requests
  with id "<original>-2", "<original>-3"...; metrics are measured from the ORIGINAL time_s.
  The failed original request is overwritten: it is removed from output.csv and saved to data/failed_requests.csv
  with header request_id,time_s,src,dst,elevator_id,fail_time_s,reason,new_request_id
  (reason: FULL_PERSONS or FULL_WEIGHT). output.csv then keeps exactly 3 rows per served request.
- An elevator may serve only a subset of floors; a dispatcher must only pick elevators that stop at src AND dst.
- Enforce the 8 semantic validation rules from the contract (section 13) in code, each with a test.
- Before each Request, send the ElevatorState of every elevator, so the dispatcher's internal model matches the simulator.
  The engine always fills the optional persons and load_kg fields (needed for the capacity check).
- FCFS: the elevator that becomes free first (tie: the elevator listed first in config.json; ids are never compared as text). SCAN: an elevator already moving toward src that has not
  passed it; otherwise the nearest one. All dispatchers only consider elevators that stop at src and dst and have room.

## Quality bar
- Every public class/method has type hints and a docstring.
- Every task ends with: tests green, ruff clean, tasks.md checkbox ticked, short commit (conventional commits).
- Post-run invariants checked in tests: every passenger delivered, no capacity breach, no floor jumps,
  arrival time > call time.
