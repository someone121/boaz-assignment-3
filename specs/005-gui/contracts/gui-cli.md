# Contract: the GUI command — feature 005

- **Assignment items**: 8 (open the visual simulation), 10 (save outputs from it).
- **Requirements**: FR-001, FR-002, FR-003.

## Command

```powershell
uv run python -m assignment_3.gui [--config PATH] [--requests PATH] [--runtime PATH]
```

| Option | Default | Meaning |
|---|---|---|
| `--config PATH` | `config/demo_3cars.config.json` | Building (`config.json`: `seed` + `building` only, class contract). Any valid file opens, including `contracts/example.config.json`. |
| `--requests PATH` | none | `requests.csv` (`request_id,time_s,src,dst`). Without it the run has no file requests. |
| `--runtime PATH` | none | `runtime_config.json`; missing keys take the committed defaults. Gives the starting method, `alpha`, the Remote settings and `gui.speed_factor`. |
| `-h`, `--help` | — | Usage, exit status 0. |

## Behaviour

1. Loads the runtime configuration, the building and (if given) the requests through the existing loaders and builds
   the engine (research R1), all before any window opens.
2. On success: opens the window, paused at time 0; exits with status 0 when the window is closed.
3. On invalid input: prints every problem the loaders report to standard error, one per line, with the file name
   and, for request rows, the line number; opens no window; exit status **2**.
4. When Tk cannot start (for example a broken `TCL_LIBRARY`): prints a readable message naming the cause and the
   fix (see quickstart), exit status **3**.
5. Never writes a configuration file. Output files are written only by Save results, to the folder the user picks.

## Exit statuses

| Status | Meaning |
|---|---|
| 0 | Window closed normally (or `--help`). |
| 2 | Invalid command line or invalid input files; nothing opened. |
| 3 | The windowing toolkit could not start. |
