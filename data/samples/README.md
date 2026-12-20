# Sample request files (feature 002, item 7)

One `requests.csv` per traffic profile, generated from `contracts/example.config.json` (seed 42, lobby floor 0)
with the runtime defaults (0.2 requests/s for 3600 s) and only the profile changed. They are ready inputs for full
simulator runs (feature 004). `tests/generator/test_samples.py` regenerates each file and checks it is identical.

| Profile | Requests | Last call (s) | From lobby | To lobby | Between other floors |
|---|---|---|---|---|---|
| `up_peak` | 719 | 3599.75 | 84.7% | 4.5% | 10.8% |
| `down_peak` | 719 | 3599.75 | 5.3% | 83.9% | 10.8% |
| `lunch` | 719 | 3599.75 | 46.0% | 43.1% | 10.8% |
| `inter_floor` | 726 | 3593.21 | 4.8% | 4.5% | 90.6% |

Target shares (spec FR-008): `up_peak` 85/5/10, `down_peak` 5/85/10, `lunch` 45/45/10; `inter_floor` is uniform
over all servable pairs. The three lobby profiles use the same arrival times: they consume the random stream in the
same way (research R2), so only the trips differ, which makes them a fair comparison.

Regenerate (PowerShell, repository root):

```powershell
foreach ($p in 'up_peak','down_peak','lunch','inter_floor') {
  uv run python -m assignment_3.generator --config contracts/example.config.json --runtime "data/samples/$p.runtime.json" --out "data/samples/$p.requests.csv"
}
```
