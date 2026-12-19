# Feature 005 (GUI) - PR notes

Feature 005 adds the graphical front end for assignment items 8, 10 and 12. The GUI was moved to
Track B by agreement with the partner (see the Context section of `specs/005-gui/spec.md`).

## Shared-file edits

- `pyproject.toml`: added `assignment_3.gui` to `[tool.coverage.run] source` and the `gui` pytest
  marker ("needs a Tk root; skips when Tk cannot start") (task T001).
- `config/demo_3cars.config.json`: new default building for the window (task T007).
- `README.md`: new "GUI (feature 005)" section (command, controls, method selector, `TCL_LIBRARY`
  note, link to the quickstart) (task T029).
- `.github/workflows/ci.yml` (new, not a spec task): on every push and PR, run ruff, run the test
  suite with an 80% coverage gate (Ubuntu under xvfb, plus Windows, py3.11 and py3.13), run the slow
  tests, check that two runs of the example give a byte-identical `output.csv`, and build the ESP32
  firmware once `firmware/esp32/platformio.ini` exists.
- `.github/workflows/release.yml` (new, not a spec task): on a `v*` tag, rerun CI, build the
  wheel and sdist, a sample run and the firmware, and attach them with `SHA256SUMS.txt` to a GitHub
  Release.

## Ownership

The GUI started as Track A work and moved to Track B (Ron) by agreement with the partner (Liel);
see the Context section of `specs/005-gui/spec.md`. Ron also implemented feature 003's Phase 5
(the engine API the window needs) on `003-phase5-engine-api`, for Liel to review. Feature 005 edits no
file in `engine/`, `dispatch/`, `model/` or `contracts/`.

## Validation

- Frame time (T028, SC-002, `uv run --no-sync pytest -m slow tests/gui/test_frame_time.py -s`,
  development machine, 2026-12-15): median of 200 frames (`advance` + `frame_view` + paint),
  limit 40 ms:

  | Building | ×1 | ×64 |
  |---|---|---|
  | example (`contracts/example.config.json` + example requests) | 2.01 ms | 1.94 ms |
  | demo (`config/demo_3cars.config.json`, 40 manual passengers plus one every 20 frames, run still busy at the end) | 1.73 ms | 1.32 ms |

- Coverage (T030, SC-006, `uv run --no-sync pytest --cov=assignment_3.gui --cov-report=term-missing
  tests/gui -m "not slow"`, 2026-12-15): **96%** of `assignment_3.gui` (lines and branches; target 80%).

  | Module | Cover | Module | Cover |
  |---|---|---|---|
  | `app.py` | 88% | `messages.py` | 100% |
  | `canvas_view.py` | 98% | `pace.py` | 95% |
  | `cars.py` | 100% | `panel.py` | 94% |
  | `cli.py` | 97% | `session.py` | 99% |
  | `dialogs.py` | 95% | `theme.py` | 100% |
  | `layout.py` | 100% | `view_model.py` | 99% |
  | `__main__.py` | 0% (runs only as `python -m`) | `__init__.py` | 100% |

  The uncovered lines of `app.py` are mostly `run_window` (the real `mainloop`) and the default
  `messagebox` / `filedialog` wrappers, which the tests replace.

- Quickstart §0–§2 (T031, PowerShell, 2026-12-15):
  - §0 `import tkinter` check prints `Tk OK`.
  - §1 whole default suite: 10679 passed, 33 deselected (`slow`); ruff check and format clean;
    `git diff --exit-code main -- contracts/` gives no output (exit 0).
  - §2 the window opens and stays up for the demo and for the example building with
    `example.requests.csv`; `--requests missing.csv` prints `error: File problem` /
    `No such file or directory (missing.csv)` and exits with status 2. At the start size (960×720)
    the panel asks for 735 px; the request list shrinks to fit and every control stays visible.
  - §3 (manual demo checklist, SC-005), 2026-12-19, example building with `example.requests.csv`:
    - Steps 1–8: walked through by Ron at the window, who reported that everything worked.
    - Steps 9–10: done by a script that played the real window to the end at ×64 with CostInsertion
      and saved. `output.csv` and `failed_requests.csv` are byte-identical to the headless run, and
      `metrics.json` is there.
- Remote method with the real ESP32 (feature 006 firmware, over its own Wi-Fi), 2026-12-19, same script:
  - Full run: the board answered 300 of 300 requests, 0 fallbacks, slowest answer 43.0 ms;
    `output.csv` identical to the headless CostInsertion run. The board's log shows the client and
    `configured: 2 elevators, algo=costins alpha=1`.
  - Second run, the PC left the board's Wi-Fi at 1008 s: the board answered the first 124 requests,
    the local fallback the other 176. The run finished with an identical `output.csv`.

## Follow-ups

- Done in T018: the strict `xfail` on `test_all_planned_modules_exist` was removed when
  `dialogs.py` landed.
