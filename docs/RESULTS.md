# Results (assignment item 12)

## In short

- **CostInsertion, our main method, had the lowest average total time in 21 of 24 test cases.** The other three went to
  FCFS, by 0.6% to 4.7%.
- In the four-car building it beat FCFS in all 12 cases, by 1% to 21%. The gain is largest under the heaviest load.
- In the example building the gain is small (9% at best), because there is often no choice to make: car E2 stops only at
  floor 0 and floors 10 to 20, so for many trips only E1 is possible.
- SCAN was the slowest in every case.
- The ESP32 gives exactly the same answers as Python, over Wi-Fi, in 88 ms or less.

## What was measured

Total time = DROPOFF − ASSIGN, the time from the call to arriving at the destination. This is what the assignment asks
to minimize. It is measured from the passenger's first call, also when a full car made them call again.

Each case is one hour of generated traffic. All three methods got the same `requests.csv`. Every passenger was
delivered in all 72 runs.

| Building | Floors | Cars | Seed |
|---|---|---|---|
| example (`contracts/example.config.json`) | −2 to 20 | 2, one of them serving only some floors | 42 |
| four-car (`tests/engine/fixtures/four_cars.config.json`) | 0 to 19 | 4, one of them serving floors 0 to 9 | 11 |

## Average total time (seconds)

The last column compares CostInsertion (`alpha` = 1) with FCFS; negative is better.

| Building | Traffic | Requests per second | FCFS | SCAN | CostInsertion | Against FCFS |
|---|---|---|---|---|---|---|
| example | `up_peak` | 0.05 | 47.9 | 78.5 | **46.7** | −2.5% |
| example | `up_peak` | 0.1 | 71.8 | 154.1 | **65.8** | −8.4% |
| example | `up_peak` | 0.2 | 233.8 | 369.3 | **232.2** | −0.7% |
| example | `down_peak` | 0.05 | 51.7 | 91.7 | **47.0** | −9.1% |
| example | `down_peak` | 0.1 | 74.9 | 307.9 | **72.7** | −2.9% |
| example | `down_peak` | 0.2 | 235.6 | 935.1 | **228.3** | −3.1% |
| example | `lunch` | 0.05 | 46.3 | 68.7 | **45.5** | −1.6% |
| example | `lunch` | 0.1 | 69.5 | 140.5 | **68.2** | −1.9% |
| example | `lunch` | 0.2 | 137.6 | 479.0 | **134.6** | −2.2% |
| example | `inter_floor` | 0.05 | **65.2** | 111.4 | 65.6 | +0.6% |
| example | `inter_floor` | 0.1 | **136.1** | 234.2 | 138.4 | +1.7% |
| example | `inter_floor` | 0.2 | **726.5** | 931.2 | 760.5 | +4.7% |
| four-car | `up_peak` | 0.05 | 20.7 | 26.1 | **19.8** | −4.1% |
| four-car | `up_peak` | 0.1 | 22.6 | 43.5 | **21.1** | −6.6% |
| four-car | `up_peak` | 0.2 | 28.5 | 61.8 | **25.1** | −11.7% |
| four-car | `down_peak` | 0.05 | 20.9 | 34.2 | **20.7** | −1.3% |
| four-car | `down_peak` | 0.1 | 23.1 | 66.2 | **21.9** | −4.9% |
| four-car | `down_peak` | 0.2 | 30.6 | 93.2 | **26.8** | −12.4% |
| four-car | `lunch` | 0.05 | 19.3 | 22.5 | **17.3** | −10.4% |
| four-car | `lunch` | 0.1 | 20.9 | 34.7 | **18.9** | −9.8% |
| four-car | `lunch` | 0.2 | 27.1 | 51.5 | **23.0** | −15.1% |
| four-car | `inter_floor` | 0.05 | 18.0 | 28.0 | **16.3** | −9.4% |
| four-car | `inter_floor` | 0.1 | 20.4 | 44.0 | **18.3** | −10.4% |
| four-car | `inter_floor` | 0.2 | 35.0 | 83.0 | **27.6** | −21.1% |

## What we learned

1. **The method matters when there is a choice.** With four cars, counting the delay to passengers already assigned
   groups similar trips together and saves stops. With one possible car, every method gives the same answer.
2. **No method fixes an overloaded building.** The example building cannot keep up with 0.2 requests per second in
   `up_peak`, `down_peak` and `inter_floor`: hundreds of boardings fail because the car is full, and waiting times grow
   to minutes. It needs more capacity, not a better method.
3. **CostInsertion is not always best.** It decides one call at a time and never changes an earlier decision. In the
   example building's `inter_floor` traffic it was slightly worse than FCFS.
4. **SCAN loses because it looks only at direction and distance.** It ignores how many stops a car already has, so it
   keeps filling the same car. At the highest load in the example building that gave up to 2,930 failed boardings.

**Limits.** This table uses one seed per building, so differences of a few percent can be chance. An earlier comparison
with four seeds per case and a different four-car building showed the same picture: CostInsertion 12% to 33% better with
four cars, about level in the example building ([pr-004-notes.md](pr-004-notes.md)). It also showed why `alpha` = 1 is
the default: `alpha` = 0 ignores passengers already assigned and sometimes loses to FCFS.

## The ESP32 (item 11)

Measured on an ESP32-S3 over Wi-Fi on 2026-12-19 ([pr-006-notes.md](pr-006-notes.md)).

| Check | Result |
|---|---|
| Recorded test messages (15 files, 950 requests) | 0 different answers, 0 missing |
| Full simulation with CostInsertion, SCAN and FCFS | `output.csv` identical to the Python run, 0 fallbacks |
| Slowest answer | 88 ms (limit 200 ms) |
| 422 damaged lines mixed into the messages | ignored; no wrong answer, no restart |

Not tested on the board: losing a home network while running in station mode. That is covered only by tests on the PC.

## Repeat a run

```powershell
uv sync
'{"traffic": {"profile": "lunch", "arrival_rate_per_s": 0.2}, "dispatcher": {"name": "CostInsertion"}}' | Out-File run.runtime.json -Encoding ascii
uv run python -m assignment_3.generator --config tests/engine/fixtures/four_cars.config.json --runtime run.runtime.json --out data/requests.csv
uv run python -m assignment_3.engine --config tests/engine/fixtures/four_cars.config.json --requests data/requests.csv --runtime run.runtime.json --out data/
```

The program prints the averages and writes them to `data/metrics.json`. This example gives an average total of 23.0 s.
Change the profile (`up_peak`, `down_peak`, `lunch`, `inter_floor`), the rate or the method (`FCFS`, `SCAN`,
`CostInsertion`) to get the other rows.
