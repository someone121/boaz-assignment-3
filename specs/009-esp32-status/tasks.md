# Tasks: ESP32 Status in the Simulation Window

**Input**: [spec.md](spec.md), [plan.md](plan.md). Tests first, then a code review.

- [ ] T001 [US1] `LinkStatus` and `LinkMonitor` in `src/assignment_3/gui/link.py`, tests in `tests/gui/test_link.py` with the fake board; list the module in `tests/gui/test_layering.py` (FR-001 to FR-004, SC-002; items 9, 11)
- [ ] T002 [US1] `RunSession.link_status()` in `src/assignment_3/gui/session.py`, restarted with every run; tests in `tests/gui/test_link.py` (FR-004, FR-005; items 8, 11)
- [ ] T003 [US1] The "ESP32" row of `FiguresPanel` in `src/assignment_3/gui/panel.py`, fed by `src/assignment_3/gui/app.py`; smoke tests in `tests/gui/test_link.py` (FR-001, FR-003, FR-005, SC-001, SC-003; items 8, 11)
- [ ] T004 Screenshot check, `README.md` and `docs/SUBMISSION.md`, full test run (FR-006; items 8, 9, 11)

**Order**: T001 → T002 → T003 → T004.
