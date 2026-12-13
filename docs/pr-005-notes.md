# Feature 005 (GUI) - PR notes

Feature 005 adds the graphical front end for assignment items 8, 10 and 12. The GUI was moved to
Track B by agreement with the partner (see the Context section of `specs/005-gui/spec.md`).

## Shared-file edits

- `pyproject.toml`: added `assignment_3.gui` to `[tool.coverage.run] source` and the `gui` pytest
  marker ("needs a Tk root; skips when Tk cannot start") (task T001).
- `config/demo_3cars.config.json`: new default building for the window (task T007).

## Validation

None yet.

## Follow-ups

- US6 (`dialogs.py`): remove the strict `xfail` on `test_all_planned_modules_exist` in
  `tests/gui/test_layering.py` once the last planned gui module exists.
