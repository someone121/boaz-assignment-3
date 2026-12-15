# Feature 005 (GUI) - PR notes

Feature 005 adds the graphical front end for assignment items 8, 10 and 12. The GUI was moved to
Track B by agreement with the partner (see the Context section of `specs/005-gui/spec.md`).

## Shared-file edits

- `pyproject.toml`: added `assignment_3.gui` to `[tool.coverage.run] source` and the `gui` pytest
  marker ("needs a Tk root; skips when Tk cannot start") (task T001).
- `config/demo_3cars.config.json`: new default building for the window (task T007).

## Validation

- Frame time (T028, SC-002, `uv run --no-sync pytest -m slow tests/gui/test_frame_time.py -s`,
  development machine, 2026-12-15): median of 200 frames (`advance` + `frame_view` + paint),
  limit 40 ms:

  | Building | ×1 | ×64 |
  |---|---|---|
  | example (`contracts/example.config.json` + example requests) | 1.28 ms | 2.40 ms |
  | demo (`config/demo_3cars.config.json`, 4 manual passengers) | 1.23 ms | 0.96 ms |

## Follow-ups

- Done in T018: the strict `xfail` on `test_all_planned_modules_exist` was removed when
  `dialogs.py` landed.
