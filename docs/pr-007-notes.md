# Feature 007 (night tower look) - PR notes

A new look for feature 005's window (assignment item 8), chosen by the user from three mockups. Built on `005-gui`.

## What changed

- `src/assignment_3/gui/` only: `theme`, `layout`, `canvas_view`, `panel`, `app`; new display-free `scene`, `trend`.
- The engine, the dispatchers, the model, `contracts/` and `pyproject.toml` are unchanged. No dependency, no images.
- New figure: a chart of the engine's own average total time (`LiveMetrics.avg_total_s`). The window only samples it.
- A long message now scrolls inside its area, so it cannot push the controls out of the window.
- The window opens at 1100×760 (was 960×720).

## Changes to feature 005's tests

| Test | Change | Why |
|---|---|---|
| `test_layout.py::test_floor_y_absolute_value` | top offset 30 px instead of 12 px | the car ids now have their own header |
| `test_tk_smoke.py::test_redraw_after_resize_replaces_the_static_items` | compares item counts at the same size | a bigger sky has more lit windows |
| `test_layering.py` | `scene` and `trend` listed as display-free | new modules |

## Shared-file edits

- `README.md`: the GUI section explains the new drawing.

## Validation (Windows 11, 2026-12-20)

- Frame time (`pytest -m slow tests/gui/test_frame_time.py -s`, limit 40 ms): example 1.52 ms (×1) and 1.61 ms (×64),
  demo 1.22 ms (×1) and 1.05 ms (×64).
- Coverage of `assignment_3.gui`: 96%.
- Looked at in the real window: the demo building, the example building, 30 floors with 8 cars, the three dialogs and a
  long error message.
