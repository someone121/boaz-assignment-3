# Implementation Plan: Night Tower Look

**Branch**: `007-gui-night-tower` | **Date**: 2026-12-20 | **Spec**: [spec.md](spec.md)

**Assignment items**: 8, 9, 12

## Summary

Restyle feature 005's Tk layer. `RunSession`, `CarList`, pace and messages are untouched. Two small display-free
modules are added (`scene`, `trend`); `theme` and `layout` get new values (`Theme.door` becomes the light inside a cabin); `canvas_view`, `panel` and `app` are
redrawn. The painter still creates items once and then only moves them.

## Technical Context

**Language/Version**: Python 3.11. **Dependencies**: standard-library tkinter/ttk (`clam` theme); none added.
**Testing**: pytest; display-free logic without Tk, `gui`-marked smoke tests with Tk. **Platform**: Windows 11, Linux CI.
**Performance**: median frame under 40 ms (005's slow test). **Scale**: 30 floors, 8 cars.

## Constitution Check

| Principle | Check | Status |
|---|---|---|
| I. Contract First | No contract, `config.json` or runtime key is touched. | PASS |
| II. Determinism | The skyline comes from fixed integer arithmetic, no random source. Engine use is unchanged. | PASS |
| III. Layers | Only `gui` changes; it reads the public `Snapshot`. The average comes from `LiveMetrics.avg_total_s`. | PASS |
| IV. Dispatcher | Not touched. | PASS |
| V. Test-First | Each task starts with a failing test. | PASS |
| VI. Traceability | Items 8, 9, 12. | PASS |
| VII. Simplicity | Standard library, no images, two small modules. | PASS |

## Decisions (research)

- **D1 Doors**: the engine reports a state, not a fraction. Leaves cover the doorway fully (CLOSED), half (OPENING,
  CLOSING) or only its edges (OPEN). *Rejected*: animating by elapsed time, because the window would guess timing.
- **D2 Figures**: one oval (head) and one round-capped line (body). *Rejected*: images (DPI, files, recolouring).
- **D3 Sky**: opaque horizontal bands; Tk has no alpha. The tower has no wall fill, so the skyline shows between shafts.
- **D4 Contrast**: shafts, sky bands and skyline colours are all theme fields, so the tests check text against each.
- **D5 Waiting area**: a fixed column between the floor labels and the first shaft, so figures never cross a shaft.
- **D6 Speed**: a floor is repainted only when its `FloorView` changed.
- **D7 Trend**: samples at least 1 s apart; above 240 points every second one is dropped and the gap doubles. A time
  that goes back, or an average of `None`, means a new run and clears it.
- **D8 Row colours**: `RequestList.update` gets a car-to-colour map from the frame's `CarView`s.
- **D9 Start size**: 1100×760 with a 300 px panel (005: 960×720 with 280 px, where the list was squeezed).

## Project Structure

```text
src/assignment_3/gui/
├── theme.py        # changed: NIGHT colours (DARK keeps its name), shade()
├── layout.py       # changed: header, label column, waiting column, door and figure geometry
├── scene.py        # new, display-free: the night background
├── trend.py        # new, display-free: chart samples and points
├── canvas_view.py  # changed: scene, shafts, cabins, figures
├── panel.py        # changed: cards, chart, compact controls, row colours
└── app.py          # changed: ttk styles, start size, panel order, trend
tests/gui/          # test_scene.py, test_trend.py new; theme, layout, smoke, layering extended
docs/pr-007-notes.md
```

Data model: [data-model.md](data-model.md). Checks to run: [quickstart.md](quickstart.md). No external interface is
added, so there is no `contracts/` folder.
