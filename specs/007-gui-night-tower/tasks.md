# Tasks: Night Tower Look

**Input**: [spec.md](spec.md), [plan.md](plan.md), [data-model.md](data-model.md). Tests first, then a code review.

## Phase 1: Foundation

- [x] T001 Night palette and `shade()` in `src/assignment_3/gui/theme.py`, with contrast tests in `tests/gui/test_theme.py`: `Theme.sky`, `Theme.skyline`, `Theme.shaft`, `Theme.door`, `Theme.accent`, `Theme.ink`, `Theme.card` as in data-model.md (FR-006, SC-003; item 8)
- [x] T002 Header, label and waiting columns, doorway and figure geometry in `src/assignment_3/gui/layout.py`, tests in `tests/gui/test_layout.py` (FR-005, SC-005; item 8)

## Phase 2: User Story 1 - the building (P1)

- [x] T003 [P] [US1] `Scene` in `src/assignment_3/gui/scene.py`, tests in `tests/gui/test_scene.py`: `Scene.bands`, `Scene.buildings`, `Scene.windows`, `Scene.stars` as in data-model.md (FR-002; item 8)
- [ ] T004 [US1] Scene, shafts, cabins with doors, figures and stops in `src/assignment_3/gui/canvas_view.py`, smoke tests in `tests/gui/test_tk_smoke.py` (FR-002 to FR-006; item 8)

## Phase 3: User Story 2 - the panel (P2)

- [ ] T005 [US2] ttk styles, start size and panel order in `src/assignment_3/gui/app.py`; cards, compact controls and row colours in `src/assignment_3/gui/panel.py`; smoke tests (FR-001, FR-006 to FR-008, SC-004; item 8)

## Phase 4: User Story 3 - the chart (P3)

- [x] T006 [P] [US3] `Trend` in `src/assignment_3/gui/trend.py`, tests in `tests/gui/test_trend.py`: `Trend.samples`, `Trend.latest` as in data-model.md (FR-009, FR-010; item 12)
- [ ] T007 [US3] `TrendChart` in `src/assignment_3/gui/panel.py`, fed from `src/assignment_3/gui/app.py`; smoke tests (FR-009, FR-010; item 12)

## Phase 5: Checks

- [ ] T008 Quickstart, frame time, screenshots of the demo, example and 8-car buildings; `README.md` and `docs/pr-007-notes.md` (SC-001 to SC-006; items 8, 9)

**Order**: T001, T002 → T003, T004 → T005 → T006, T007 → T008. T003 and T006 touch only their own files.
FR-011 (no dependency, no images) is checked in T008 by the diff.
