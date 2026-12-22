# Quickstart: Live Simulation Window (GUI) — feature 005

How to check feature 005 end to end on the development machine (Windows, PowerShell). Interfaces:
[gui-cli.md](contracts/gui-cli.md), [session-api.md](contracts/session-api.md). Types: [data-model.md](data-model.md).

## 0. Prerequisites

- Python 3.11 with uv, the project synced (`uv sync`).
- Tk must start. Check:

  ```powershell
  uv run --no-sync python -c "import tkinter; r = tkinter.Tk(); r.destroy(); print('Tk OK')"
  ```

  If it fails with "Can't find a usable init.tcl", a `TCL_LIBRARY` variable points to another Python's Tcl
  (research R9). For this shell only: `Remove-Item Env:TCL_LIBRARY`. Permanently: delete the user variable
  `TCL_LIBRARY` (or point it to `...\Python311\tcl\tcl8.6`). The logic tests (§1) do not need Tk.

## 1. Automatic checks

```powershell
uv run --no-sync pytest tests/gui                      # view model, session, cars, pace, layout, theme, CLI
uv run --no-sync pytest                                # whole default suite stays green
uv run --no-sync pytest --cov=assignment_3.gui --cov-report=term-missing tests/gui   # >= 80% (SC-006)
uv run --no-sync ruff check . ; uv run --no-sync ruff format --check .
```

Expected: all green. Tests marked `gui` (they open a hidden Tk root) skip with the reason when Tk cannot start;
every other GUI test runs without a display.

Key tests and what they prove:

| Test area | Proves |
|---|---|
| view model on recorded snapshots | SC-001: what is drawn equals the engine's report (cars, doors, stops, waiting, riders, bars, figures, inspector) |
| window-driven run vs headless | SC-003: irregular frame times, pauses and speed changes give a byte-identical `output.csv`, for FCFS, SCAN and CostInsertion |
| session commands with a stand-in engine | confirmations, refusals, FAILED → only Reset (FR-025, FR-029, FR-036), no error escapes (SC-008) |
| car list | first-car copy, smallest free `E<n>`, 1–8 cars, 001 rules on edited floors (FR-026–FR-028) |
| theme | every colour pair ≥ 4.5:1 (SC-007) |
| demo building | `config/demo_3cars.config.json` passes the schema and the 8 rules (FR-002) |

## 2. Open the window

```powershell
uv run --no-sync python -m assignment_3.gui                                         # 3-elevator demo, no requests
uv run --no-sync python -m assignment_3.gui --config contracts/example.config.json `
    --requests tests/dispatch/fixtures/example.requests.csv                        # example building
uv run --no-sync python -m assignment_3.gui --config contracts/example.config.json --requests missing.csv
#   expected: the problem printed, no window, exit status 2 ($LASTEXITCODE)
```

## 3. Manual demo checklist (item 8)

On the example building with `example.requests.csv`:

1. The window shows floors -2..20, two shafts (E1, E2); E2's floors 1–9 and -2..-1 are marked not served.
2. Start: cars accelerate and decelerate smoothly; doors open and close; planned stops are marked on each shaft;
   capacity bars move; waiting passengers appear at floors with their car's colour.
3. Pause / Resume / Faster / Slower: time stops and resumes; speed label goes ×1/8 … ×64.
4. Click floor 3, choose 9: passenger `M1` appears at floor 3 and is delivered. Click floor 3, choose 3: refused
   with the reason.
5. Click an elevator: the inspector shows id, floor, direction, door, load, stops and riders, updating live.
6. Method selector: switch to FCFS, confirm: restart at 0:00, panel says FCFS. Switch to Remote with no ESP32: the
   run still plays (fallback answers).
7. Add elevator: the dialog shows a copy of E1 as `E3`; confirm: three shafts, restart at 0:00. Edit E3's floors to
   exclude its starting floor: refused with rule 3. Remove elevator: back to two elevators.
8. Load requests: pick another `requests.csv`: restart with it; pick an invalid file: the problems are shown, the run
   is unchanged.
9. Save results to a new folder: `output.csv`, `failed_requests.csv`, `metrics.json` are there.
10. Let a run finish without manual passengers, save, and compare with headless:

    ```powershell
    uv run --no-sync python -m assignment_3.engine --config contracts/example.config.json `
        --requests tests/dispatch/fixtures/example.requests.csv --out out-headless
    Compare-Object (Get-Content out-headless/output.csv) (Get-Content <saved folder>/output.csv)   # no output
    ```

## 4. Expected results summary

- §1 all green, coverage ≥ 80% on `assignment_3.gui`, ruff clean.
- §2 the window opens for the demo and the example building; invalid input exits with status 2.
- §3 every step behaves as described; no error closes the window; after an engine failure only Reset is enabled.
