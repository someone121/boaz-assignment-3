# Quickstart: Night Tower Look

```powershell
Remove-Item Env:TCL_LIBRARY, Env:TK_LIBRARY -ErrorAction SilentlyContinue
uv run --no-sync pytest tests/gui
uv run --no-sync pytest -m slow tests/gui/test_frame_time.py -s
uv run --no-sync python -m assignment_3.gui
```

1. The tests pass and the median frame is under 40 ms (SC-001, SC-002, SC-003, SC-006).
2. The window opens with every control, the cards, the chart and at least five request rows (SC-004).
3. Add passengers and press Start: doors open and close, figures use the car colours, the chart grows.
4. Press Reset: the chart is empty and reads `—`.
5. Open `contracts/example.config.json`, then add cars up to 8: nothing overlaps (SC-005).
