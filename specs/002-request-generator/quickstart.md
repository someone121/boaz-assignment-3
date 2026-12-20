# Quickstart: Request Generator (feature 002, item 7)

Validation guide. Commands are for PowerShell on the Windows development machine, from the repository root.
API and CLI details: [contracts/generator-api.md](contracts/generator-api.md); rules: [data-model.md](data-model.md).

## 1. Prerequisites

```powershell
uv sync
uv run pytest tests/generator -q      # all green
uv run ruff check; uv run ruff format --check
```

## 2. Generate with the defaults (up_peak, 0.2/s, 3600 s)

```powershell
uv run python -m assignment_3.generator --config contracts/example.config.json --out data/requests.csv
Get-Content data/requests.csv -TotalCount 3
```

Expected: exit code 0; one line `wrote <n> requests (up_peak) to data\requests.csv` with `n` near 720; the first
line of the file is exactly `request_id,time_s,src,dst`, then `R1,…`, `R2,…` with two-decimal times.

## 3. Determinism

```powershell
uv run python -m assignment_3.generator --config contracts/example.config.json --out data/a.csv
uv run python -m assignment_3.generator --config contracts/example.config.json --out data/b.csv
(Get-FileHash data/a.csv).Hash -eq (Get-FileHash data/b.csv).Hash   # True
```

## 4. Each profile

Write a runtime file with only the traffic section, for example `data/lunch.runtime.json`:

```json
{ "traffic": { "profile": "lunch" } }
```

```powershell
uv run python -m assignment_3.generator --config contracts/example.config.json --runtime data/lunch.runtime.json --out data/lunch.csv
```

Expected: about 45% of rows start at floor 0 (the example's lobby) and about 45% end there. The committed samples in
`data/samples/` (seed 42, one per profile) are made this way.

## 5. Errors

```powershell
uv run python -m assignment_3.generator --config does-not-exist.json; $LASTEXITCODE        # 1, "error: ..."
uv run python -m assignment_3.generator; $LASTEXITCODE                                       # 2, usage
```

A runtime file with `{"traffic": {"arrival_rate_per_s": 1000, "duration_s": 3600}}` → exit 1, message names
3,600,000 and the 1,000,000 limit; no file is written.

## 6. With the simulator (once feature 003 is on `main`)

```powershell
uv run python -m assignment_3.engine --config contracts/example.config.json --requests data/samples/up_peak.requests.csv --runtime tests/engine/fixtures/fcfs.runtime.json --out data/
```

Expected: exit 0, no request problems reported (SC-001).
