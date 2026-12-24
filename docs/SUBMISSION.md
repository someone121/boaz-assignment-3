# Where to find each assignment item

| # | Item | Where |
|---|---|---|
| 1 | Repository | this repository; setup in the [README](../README.md#setup) |
| 2 | The optimization problem | [feature 001 spec, Problem Definition](../specs/001-core-model-and-config/spec.md#problem-definition-assignment-item-2); in Hebrew: [spec-source.md](spec-source.md), section 2 |
| 3 | High-level design | [spec-source.md](spec-source.md), sections 1, 4 and 5 (Hebrew); packages in the [README](../README.md#repository-layout) |
| 4 | Low-level design: classes, methods, parameters | [model](../specs/001-core-model-and-config/contracts/python-api.md), [generator](../specs/002-request-generator/contracts/generator-api.md), [engine](../specs/003-simulation-engine/contracts/engine-api.md), [dispatch interface](../specs/003-simulation-engine/contracts/dispatch-api.md), [dispatchers](../specs/004-dispatchers/contracts/dispatch-api-004.md) |
| 5 | The allocation method | [feature 004 spec](../specs/004-dispatchers/spec.md); code in `src/assignment_3/dispatch/cost_insertion.py` |
| 6 | Simulation parameters in JSON, agreed by the class | [elevator-contract.schema.json](../contracts/elevator-contract.schema.json), [CONTRACT.md](CONTRACT.md), [example](../contracts/example.config.json); our own run settings: [runtime-config.md](runtime-config.md) |
| 7 | Request list and generator | `python -m assignment_3.generator`; samples in [data/samples](../data/samples/README.md) |
| 8 | Simulation and GUI | `python -m assignment_3.engine` and `python -m assignment_3.gui`; see the [README](../README.md) |
| 9 | Testing strategy | [spec-source.md](spec-source.md), section 7 (Hebrew); tests in `tests/` and `firmware/esp32/test/`; run on every push by `.github/workflows/ci.yml` |
| 10 | Output file | [file formats](../specs/003-simulation-engine/contracts/files.md): `output.csv` has one line each for ASSIGN, PICKUP and DROPOFF, with the elevator id |
| 11 | ESP32 over Wi-Fi | `firmware/esp32/`, [message format](../specs/004-dispatchers/contracts/esp32-wire.md), [guide](../specs/006-esp32-firmware/quickstart.md) |
| 12 | Results | [RESULTS.md](RESULTS.md) |

## Five-minute demo

```powershell
uv sync

# 1. Generate an hour of lunch traffic (item 7)
uv run python -m assignment_3.generator --config contracts/example.config.json --runtime data/samples/lunch.runtime.json --out data/requests.csv

# 2. Simulate it without a window; writes data/output.csv (items 8 and 10)
uv run python -m assignment_3.engine --config contracts/example.config.json --requests data/requests.csv --runtime data/samples/lunch.runtime.json --out data/

# 3. Watch the same run in the window (item 8)
uv run python -m assignment_3.gui --config contracts/example.config.json --requests data/requests.csv --runtime data/samples/lunch.runtime.json
```

With the board switched on and the PC on its Wi-Fi network, choose **Remote** as the method in the window: the ESP32
then makes every decision (item 11). The **ESP32** line in the panel shows whether it is connected and how many calls
it answered.
