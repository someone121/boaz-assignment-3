# Implementation Plan: ESP32 Status in the Simulation Window

**Branch**: `009-esp32-status` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

**Assignment items**: 8, 9, 11

## Summary

`RemoteDispatcher` already counts its answers (`stats()`) and knows its link state. A small display-free module,
`gui/link.py`, turns them into one line of text; `RunSession` owns it and `FiguresPanel` shows it below "Method".

## Technical Context

Python 3.11, standard-library tkinter; no dependency added. Tests: pytest, with the existing fake board
(`tests/dispatch/fake_esp32.py`).

## Constitution Check

| Principle | Check | Status |
|---|---|---|
| I. Contract First | No message, schema or runtime key changes. | PASS |
| II. Determinism | Read-only; nothing feeds back into a choice. | PASS |
| III. Layers | Only `gui` changes; it uses the public `RemoteDispatcher` from the dispatch package root. | PASS |
| IV. Dispatcher | Not touched. | PASS |
| V. Test-First | Each task starts with a failing test. | PASS |
| VI. Traceability | Items 8, 9, 11. | PASS |
| VII. Simplicity | One small module. This completes required item 11; it is not Phase 2 work. | PASS |

## Decisions

- **D1 Counts per run**: `LinkStats` is never reset, so `LinkMonitor.restart` remembers the totals at the start of a
  run and shows the difference. *Rejected*: resetting the counters, because 004's FR-025 says they are never reset.
- **D2 "Not answering"**: the link state stays `UP` after a timeout, so it alone would hide a board that was switched
  off. The monitor compares two reads: if only the fallback count grew, the computer answered the latest calls.
- **D3 Texts** (value of an "ESP32" row):

| Link | Calls in this run | Text | Warning |
|---|---|---|---|
| up | none | `connected, no calls yet` | no |
| up | all answered | `connected, 12 answers` | no |
| up | some missed, latest answered | `connected, 10 of 12 answered` | no |
| up | latest not answered | `not answering, 10 of 12 answered` | yes |
| down | board answered some | `disconnected, 10 of 12 answered` | yes |
| down | board answered none | `not connected, PC decides` | yes |

No data model, contract or research file: there is no stored data, external interface or open question.
