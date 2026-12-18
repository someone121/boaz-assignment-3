# Elevators or Not to Be — smart elevator dispatch

I2SE Exercise 3, Ariel University. Planned: a deterministic elevator simulator (Python) with
interchangeable dispatch algorithms, one of which runs on an ESP32 (C++).

**Status:** only the core model (feature 001, `assignment_3.model`) is implemented. The simulator,
dispatchers and the ESP32 firmware follow below; the GUI is feature 005.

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

## Dispatchers (feature 004)

`assignment_3.dispatch` holds four interchangeable dispatchers behind one `Dispatcher` interface
(`configure`, then `assign`). Pick one with `dispatcher.name` in `runtime_config.json`:

| Name | Rule |
|---|---|
| `FCFS` | the eligible elevator that becomes free first |
| `SCAN` | an elevator already moving toward the caller that has not passed it, else the nearest one |
| `CostInsertion` | the elevator with the smallest added cost: the new passenger's time plus `alpha` × the delay caused to passengers already assigned (default, `alpha` = 1) |
| `Remote` | asks the ESP32 over TCP; on a timeout, a lost link or an invalid answer, the local `dispatcher.fallback` answers |

- `create_dispatcher(params, *, esp32=None)`: `Remote` needs the `esp32` settings (host, port,
  `timeout_ms`). This keyword is a shared-interface change to 003's registry (SI-1, needs partner approval).
- Golden parity vectors for the firmware are in `parity/vectors/`. Regenerate them with
  `uv run python scripts/regenerate_parity_vectors.py --out $env:TEMP\vectors`, then compare with
  `git diff --no-index --exit-code parity/vectors $env:TEMP\vectors` (no output means identical).
- The firmware's C++ requirements:
  [specs/004-dispatchers/contracts/parity-vectors.md — C++ requirements](specs/004-dispatchers/contracts/parity-vectors.md#c-requirements-for-the-firmware-feature).
- Full guide: [specs/004-dispatchers/quickstart.md](specs/004-dispatchers/quickstart.md).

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

Full guide: [specs/001-core-model-and-config/quickstart.md](specs/001-core-model-and-config/quickstart.md).

```powershell
# Tests, coverage, lint
uv run pytest
uv run pytest --cov=assignment_3.model --cov-report=term-missing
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
| `tests/` | `unit/` per module, `contract/` for the schema, the semantic rules and the frozen-contract guard |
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
