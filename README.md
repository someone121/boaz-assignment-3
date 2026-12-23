# Elevators or Not to Be — smart elevator dispatch

I2SE Exercise 3, Ariel University. A deterministic elevator simulator (Python) with a live window and
interchangeable dispatch algorithms, which also run on an ESP32 over Wi-Fi (C++).

- **Start here:** [docs/SUBMISSION.md](docs/SUBMISSION.md) shows where each of the 12 assignment items is and has a
  five-minute demo.
- **Results** (item 12): [docs/RESULTS.md](docs/RESULTS.md).

![The simulator window: three elevators, waiting passengers and the control panel](docs/images/gui-night-tower.png)

- **Problem definition** (assignment item 2): the optimization problem the dispatchers solve is stated in
  [specs/001-core-model-and-config/spec.md — Problem Definition](specs/001-core-model-and-config/spec.md#problem-definition-assignment-item-2)
  (FR-001).
- **Class contract** (frozen, never edited): [contracts/elevator-contract.schema.json](contracts/elevator-contract.schema.json),
  documented in [docs/CONTRACT.md](docs/CONTRACT.md).
- **Runtime parameters** (everything that is not in `config.json`): [docs/runtime-config.md](docs/runtime-config.md).

## The `assignment_3.model` package (feature 001)

The shared foundation for the simulator, the dispatchers and the GUI.
The data model is immutable, validated on input, and deterministic. The full API is in
[specs/001-core-model-and-config/contracts/python-api.md](specs/001-core-model-and-config/contracts/python-api.md).

| Area | What it gives you |
|---|---|
| Building model | `Floors`, `Elevator`, `Building`, `SimulationConfig`: which elevators serve which floors, in `config.json` order |
| `config.json` | `load_simulation_config`: strict JSON, then the contract schema, then contract semantic rules 1–5 and 7. Every violation is reported at once, with its JSON path |
| Messages | `Request`, `Response`, `ElevatorState` (contract sections 8–10), plus rules 6 and 8 (`request_violations`, `response_violations`) |
| Run-time domain | `Passenger` (keeps its original request id across re-requests), `Stop` |
| `runtime_config.json` | `load_runtime_config`: optional user file merged over `config/runtime_config.default.json` |
| Randomness | `SimulationRandom(seed)`, `boarding_time`, `passenger_weight`: values keyed on (seed, original request id), independent of call order; named sub-streams for sequential needs |

```python
from assignment_3.model import SimulationRandom, load_runtime_config, load_simulation_config

config = load_simulation_config("contracts/example.config.json")
runtime = load_runtime_config()  # or load_runtime_config("runtime_config.json")
rng = SimulationRandom(config.seed)
config.building.eligible_elevators(0, 15)  # elevators that stop at both floors
```

## The request generator (feature 002)

Makes a `requests.csv` from the building and the traffic settings (`up_peak`, `down_peak`, `lunch`, `inter_floor`).
The same inputs always give the same file. Ready samples are in [data/samples](data/samples/README.md).

```powershell
uv run python -m assignment_3.generator --config contracts/example.config.json --runtime data/samples/lunch.runtime.json --out data/requests.csv
```

## The headless simulator (feature 003)

`python -m assignment_3.engine` runs one simulation from `config.json` (contract), `requests.csv` and an
optional `runtime_config.json`, and writes three files into the output folder (default `data/`):

| File | Contents |
|---|---|
| `output.csv` | `request_id,time_s,src,dst,elevator_id,event,floor`: exactly ASSIGN, PICKUP, DROPOFF per served request |
| `failed_requests.csv` | each failed boarding (car full by persons or weight) and the re-request id that replaced it |
| `metrics.json` | counts, and avg/max/p95 of wait, ride and total, measured from each passenger's original call |

```powershell
uv run python -m assignment_3.engine --config contracts/example.config.json `
    --requests tests/engine/fixtures/small_requests.csv `
    --runtime tests/engine/fixtures/fcfs.runtime.json --out data/
```

Without `--runtime`, the default runtime selects CostInsertion (`alpha` = 1).

It prints a short summary (dispatcher, seed, end time, counts and the wait/ride/total table). Exit code 0 is
success, 1 is an input or run error (an `error: ...` message listing every problem, nothing written) and 2 is a usage error. The same
seed and inputs always give byte-identical files, whatever the step sizes. File formats:
[specs/003-simulation-engine/contracts/files.md](specs/003-simulation-engine/contracts/files.md).

### The engine for the GUI

The GUI (feature 005) drives the same engine through `assignment_3.engine`: `load_engine(...)`, then
`advance(dt_s)`, `snapshot()` (a frozen view of the cars, waiting passengers and live metrics),
`add_request(src, dst)` (ids `M1`, `M2`, ...), `reset(config=None)`, `run_to_completion()` and
`write_outputs(folder)`. The exact interface, with a fake engine to build against, is
[specs/003-simulation-engine/contracts/engine-api.md](specs/003-simulation-engine/contracts/engine-api.md).
Dispatchers implement `configure` and `assign` from
[specs/003-simulation-engine/contracts/dispatch-api.md](specs/003-simulation-engine/contracts/dispatch-api.md).
## Dispatchers (feature 004)

`assignment_3.dispatch` holds four interchangeable dispatchers behind one `Dispatcher` interface
(`configure`, then `assign`). Pick one with `dispatcher.name` in `runtime_config.json`:

| Name | Rule |
|---|---|
| `FCFS` | the eligible elevator that becomes free first |
| `SCAN` | an elevator already moving toward the caller that has not passed it, else the nearest one |
| `CostInsertion` | the elevator with the smallest added cost: the new passenger's time plus `alpha` × the delay caused to passengers already assigned (default, `alpha` = 1) |
| `Remote` | asks the ESP32 over TCP; on a timeout, a lost link or an invalid answer, the local `dispatcher.fallback` answers |

- Every `assign` needs exactly one `ElevatorState` per configured elevator: an unknown, missing or duplicate
  `elevator_id` raises `ElevatorStatesMismatchError`. The engine always sends exactly the configured elevators.
- `create_dispatcher(params, *, esp32=None)`: `Remote` needs the `esp32` settings (host, port,
  `timeout_ms`). This keyword is an additive change to 003's registry (SI-1), approved by the 003 owner.
- Golden parity vectors for the firmware are in `parity/vectors/`. Regenerate them with
  `uv run python scripts/regenerate_parity_vectors.py --out $env:TEMP\vectors`, then compare with
  `git diff --no-index --exit-code parity/vectors $env:TEMP\vectors` (no output means identical).
- The firmware's C++ requirements:
  [specs/004-dispatchers/contracts/parity-vectors.md — C++ requirements](specs/004-dispatchers/contracts/parity-vectors.md#c-requirements-for-the-firmware-feature).
- Full guide: [specs/004-dispatchers/quickstart.md](specs/004-dispatchers/quickstart.md).

## GUI (feature 005)

`assignment_3.gui` shows the simulation live in a tkinter window (assignment items 8, 10, 12). It runs
the same engine as the headless simulator, so a run played in the window and saved when finished gives
the same `output.csv` as the command line.

```powershell
uv run --no-sync python -m assignment_3.gui                      # the 3-elevator demo building, no requests
uv run --no-sync python -m assignment_3.gui --config contracts/example.config.json `
    --requests tests/dispatch/fixtures/example.requests.csv     # the example building
```

Options: `--config` (default `config/demo_3cars.config.json`), `--requests`, `--runtime`. Invalid input
prints every problem and exits with status 2; if Tk cannot start the exit status is 3.

Controls:

- **Start / Pause / Resume**, **Faster / Slower** (×1/8 to ×64).
- **Method selector**: FCFS, SCAN, CostInsertion or Remote (item 12). Switching on a started run asks
  first, then restarts at 0:00 with the same building and requests.
- **Add passenger**: pick source and destination in the panel, or click a floor.
- **Click an elevator** to open its inspector (floor, direction, doors, load, planned stops, riders).
- **Add elevator / Edit elevator / Remove elevator / Reset**: 1 to 8 elevators; Edit changes the floors
  of the inspected elevator. Every change is checked against the contract rules and restarts the run.
- **Load requests / Save results**: run another `requests.csv`; write `output.csv`,
  `failed_requests.csv` and `metrics.json` to a folder you choose (item 10).
- The panel shows the time, the state, the method, the counts, the average wait, a chart of the average
  total time and the request list.
- **ESP32 status** (only with Remote): `connected, 12 answers` means the board made every decision, and
  `connected, 10 of 12 answered` that the PC made two of them. An orange `not connected`, `disconnected` or
  `no valid answer` means the PC made the latest decision; after switching the board on, press Reset to
  connect again.

How to read the building (the "night tower" look, feature 007): every elevator has one colour, used for its
id, cabin, waiting passengers, request rows and planned stops (small triangles right of the shaft). A
cabin shows its doors (closed, half open, open), the direction, the number of persons inside and two
bars: persons (white) and load (orange). Slanted lines mark floors an elevator does not serve.

If Tk fails with "Can't find a usable init.tcl", a `TCL_LIBRARY` variable points to another Python's
Tcl. For the current shell: `Remove-Item Env:TCL_LIBRARY`. Full guide and manual demo checklist:
[specs/005-gui/quickstart.md](specs/005-gui/quickstart.md).

## Firmware (feature 006)

The `Remote` dispatcher's other side: an ESP32-S3 (PlatformIO board `lolin_s3_mini`, 4 MB flash) that runs the same
FCFS, SCAN and CostInsertion as Python and gives the same answers. It is a TCP server on port 5000, one client at a
time, one JSON object per line. By default it opens its own Wi-Fi network, `elevator-dispatch`, at `192.168.4.1`.

`pio` below is `"$env:USERPROFILE\.platformio\penv\Scripts\pio.exe"`; replace `COM16` with the board's port.

```powershell
# 1. Your own Wi-Fi password: edit the copy. It is git-ignored; never commit it.
Copy-Item firmware/esp32/include/secrets.example.h firmware/esp32/include/secrets.h

# 2. Build, flash, and open the board's console
pio run -d firmware/esp32 -e esp32s3 -t upload --upload-port COM16
pio device monitor -p COM16
```

Console commands: `show`, `algo fcfs|scan|costins`, `alpha <number>`, `help`. A choice is stored on the board and
applies from the next `SimulationConfig`, so one run always has one algorithm.

```powershell
# 3. With the PC on the board's network: does the board answer exactly like Python?
uv run python scripts/esp32_parity.py vectors
uv run python scripts/esp32_parity.py run --algo CostInsertion --alpha 1

# Without a board (Linux, WSL or a 64-bit gcc): the same C++ against the same recorded answers
pio test -d firmware/esp32 -e native
```

Full guide: [quickstart](specs/006-esp32-firmware/quickstart.md). Contracts:
[device server](specs/006-esp32-firmware/contracts/device-server.md),
[console](specs/006-esp32-firmware/contracts/console.md),
[parity tool](specs/006-esp32-firmware/contracts/parity-tool.md).

## Setup

Python 3.11+ and [uv](https://docs.astral.sh/uv/). From the repository root (Windows PowerShell):

```powershell
uv sync
```

## Quickstart

Full guides: [feature 001](specs/001-core-model-and-config/quickstart.md) and
[feature 003](specs/003-simulation-engine/quickstart.md).

```powershell
# Tests, coverage, lint
uv run pytest
uv run pytest --cov --cov-report=term-missing   # model, dispatch and engine
uv run pytest -m slow                            # performance tests (SC-004, SC-005)
uv run ruff check .
uv run ruff format --check .

# Load the contract example: prints 42 Ariel Tower ['E1', 'E2'] ['E1']
uv run python -c "from assignment_3.model import load_simulation_config as L; c = L('contracts/example.config.json'); print(c.seed, c.building.name, [e.id for e in c.building.eligible_elevators(0, 15)], [e.id for e in c.building.eligible_elevators(0, 5)])"

# Resolved runtime defaults: prints config/runtime_config.default.json
uv run python -c "from assignment_3.model import load_runtime_config as R; import json; print(json.dumps(R().to_dict(), indent=2))"

# Keyed randomness: the same two numbers in every run; seed 43 gives different ones
uv run python -c "from assignment_3.model import *; r=SimulationRandom(42); c=load_simulation_config('contracts/example.config.json'); w=load_runtime_config().passenger_weight_kg; print(boarding_time(r,'R17',c.building.elevator('E1').boarding_time_s), passenger_weight(r,'R17',w))"

# The frozen contract is untouched (needs a local main branch): no output, exit code 0
git diff --exit-code main -- contracts/
```

## Repository layout

| Path | Contents |
|---|---|
| `src/assignment_3/model/` | the domain model, loaders, validation and randomness (feature 001) |
| `src/assignment_3/dispatch/` | the `Dispatcher` interface, registry and motion helpers (feature 003); FCFS, SCAN, CostInsertion, RemoteDispatcher and parity vectors (feature 004) |
| `src/assignment_3/engine/` | the simulation engine, output writers, metrics and the command line (feature 003) |
| `src/assignment_3/generator/` | the request generator and its command line (feature 002) |
| `src/assignment_3/gui/` | the tkinter window (features 005 and 007) |
| `tests/` | `unit/` per model module, `dispatch/`, `engine/` (with fixtures and golden files), `contract/` for the schema, the semantic rules, the engine API and the frozen-contract guard |
| `contracts/` | the frozen class contract and its example config |
| `config/` | runtime config schema and committed defaults |
| `specs/NNN-name/` | one Spec Kit folder per feature: spec, plan, research, data model, tasks |
| `docs/` | assignment, design source, contract and runtime-config docs, handoff note |
| `firmware/esp32/` | ESP32 dispatcher (PlatformIO, feature 006) |
| `parity/` | recorded answers that Python and the firmware must both give |
| `scripts/` | tools run by hand, such as the hardware parity check |

## How we work

Planning goes through Spec Kit (`/speckit-specify` … `/speckit-implement`). Implementation is test-first
with a code review per task: one feature per branch, a commit after every task. See [CLAUDE.md](CLAUDE.md).
