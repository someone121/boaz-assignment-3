# Results (assignment item 12)

## In short

- **CostInsertion, our main method, had the lowest average total time in 21 of 24 test cases.** The other three went to
  FCFS, by 0.6% to 4.7%.
- In the four-car building it beat FCFS in all 12 cases, by 1% to 21%. The gain is largest under the heaviest load.
- In the example building the gain is small (9% at best), because there is often no choice to make: car E2 stops only at
  floor 0 and floors 10 to 20, so for many trips only E1 is possible.
- **Waiting is shorter too.** CostInsertion had the lowest average wait in 22 of 24 cases (the other two are
  `inter_floor` in the example building).
- **The slowest passengers are not always helped.** On p95 total time (the slowest 1 in 20 passengers)
  CostInsertion was lower than FCFS in 17 cases, equal in 3 and higher in 4 (all 4 in the example building).
- **Three more seeds give the same picture.** Over 4 seeds per building, CostInsertion beat FCFS in all 48
  four-car runs (by 1.3% to 22.2%) and in 36 of 48 example runs; 4 of the other 12 were exact ties.
- SCAN was the slowest in every case, with every seed.
- The ESP32 gives exactly the same answers as Python, over Wi-Fi, in 88 ms or less.

## What was measured

Total time = DROPOFF − ASSIGN, the time from the call to arriving at the destination. This is what the assignment asks
to minimize. Wait = PICKUP − ASSIGN, the time until the passenger is picked up. Both are measured from the passenger's
first call, also when a full car made them call again. Every figure below comes from the `metrics.json` of its run:
the average, and the p95 (95th percentile, nearest rank: 1 passenger in 20 took longer).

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

## Waiting time (seconds)

The same 72 runs. The smallest value in each group is in bold.

| Building | Traffic | Requests per second | FCFS avg | SCAN avg | CostInsertion avg | FCFS p95 | SCAN p95 | CostInsertion p95 |
|---|---|---|---|---|---|---|---|---|
| example | `up_peak` | 0.05 | 25.3 | 43.5 | **24.1** | 75.5 | 104.7 | **71.8** |
| example | `up_peak` | 0.1 | 40.5 | 98.1 | **37.0** | 110.9 | 226.0 | **104.3** |
| example | `up_peak` | 0.2 | 184.4 | 313.4 | **182.6** | 637.8 | 916.7 | **630.6** |
| example | `down_peak` | 0.05 | 29.4 | 57.2 | **25.9** | 72.3 | 131.5 | **65.4** |
| example | `down_peak` | 0.1 | 46.8 | 250.3 | **45.7** | 118.8 | 1267.5 | **111.0** |
| example | `down_peak` | 0.2 | 191.6 | 875.9 | **184.4** | 1011.6 | 3528.9 | **845.2** |
| example | `lunch` | 0.05 | 24.5 | 40.6 | **24.5** | **73.9** | 105.4 | 74.8 |
| example | `lunch` | 0.1 | 43.6 | 92.2 | **42.9** | 122.1 | 232.1 | **113.5** |
| example | `lunch` | 0.2 | 94.1 | 423.0 | **91.7** | 239.8 | 1928.8 | **229.7** |
| example | `inter_floor` | 0.05 | 40.2 | 77.5 | **40.0** | **114.6** | 169.7 | 117.8 |
| example | `inter_floor` | 0.1 | **89.5** | 169.2 | 91.9 | **239.3** | 385.2 | 242.4 |
| example | `inter_floor` | 0.2 | **657.3** | 856.9 | 691.0 | **2765.9** | 2989.9 | 2802.4 |
| four-car | `up_peak` | 0.05 | 8.6 | 11.0 | **7.3** | 14.0 | 33.5 | **13.0** |
| four-car | `up_peak` | 0.1 | 9.9 | 19.5 | **8.0** | 22.2 | 59.1 | **13.5** |
| four-car | `up_peak` | 0.2 | 12.8 | 27.8 | **10.1** | 31.3 | 83.4 | **25.0** |
| four-car | `down_peak` | 0.05 | 9.0 | 18.1 | **8.5** | **13.5** | 45.3 | **13.5** |
| four-car | `down_peak` | 0.1 | 10.7 | 38.6 | **9.5** | 22.6 | 87.4 | **19.9** |
| four-car | `down_peak` | 0.2 | 15.9 | 55.6 | **12.8** | 36.5 | 149.8 | **31.0** |
| four-car | `lunch` | 0.05 | 7.3 | 9.0 | **5.2** | 13.0 | 30.8 | **12.0** |
| four-car | `lunch` | 0.1 | 8.6 | 17.0 | **6.5** | 19.5 | 52.6 | **13.7** |
| four-car | `lunch` | 0.2 | 13.1 | 26.1 | **9.4** | 31.4 | 78.1 | **25.2** |
| four-car | `inter_floor` | 0.05 | 7.5 | 15.1 | **5.8** | 12.5 | 44.9 | **11.0** |
| four-car | `inter_floor` | 0.1 | 9.5 | 26.6 | **7.5** | 21.0 | 74.4 | **18.4** |
| four-car | `inter_floor` | 0.2 | 21.0 | 52.2 | **14.8** | 49.8 | 151.1 | **37.0** |

## p95 total time (seconds)

The time within which 95% of the passengers arrived. The smallest value is in bold; equal values are all bold.

| Building | Traffic | Requests per second | FCFS | SCAN | CostInsertion |
|---|---|---|---|---|---|
| example | `up_peak` | 0.05 | 107.2 | 148.7 | **103.4** |
| example | `up_peak` | 0.1 | 149.2 | 299.8 | **141.6** |
| example | `up_peak` | 0.2 | 708.5 | 967.2 | **702.6** |
| example | `down_peak` | 0.05 | 102.2 | 179.1 | **83.2** |
| example | `down_peak` | 0.1 | **152.8** | 1289.4 | 154.9 |
| example | `down_peak` | 0.2 | 1027.2 | 3599.7 | **877.3** |
| example | `lunch` | 0.05 | **105.1** | 147.6 | **105.1** |
| example | `lunch` | 0.1 | **138.4** | 296.2 | 156.0 |
| example | `lunch` | 0.2 | 294.7 | 1954.0 | **283.1** |
| example | `inter_floor` | 0.05 | 160.2 | 238.7 | **159.2** |
| example | `inter_floor` | 0.1 | **318.7** | 481.6 | 322.1 |
| example | `inter_floor` | 0.2 | **2868.4** | 3066.2 | 2913.4 |
| four-car | `up_peak` | 0.05 | **28.5** | 55.0 | **28.5** |
| four-car | `up_peak` | 0.1 | 36.7 | 94.1 | **32.3** |
| four-car | `up_peak` | 0.2 | 51.1 | 135.7 | **45.9** |
| four-car | `down_peak` | 0.05 | **30.0** | 64.0 | **30.0** |
| four-car | `down_peak` | 0.1 | 37.8 | 130.4 | **37.0** |
| four-car | `down_peak` | 0.2 | 55.8 | 196.2 | **49.3** |
| four-car | `lunch` | 0.05 | 29.0 | 45.2 | **26.0** |
| four-car | `lunch` | 0.1 | 34.5 | 78.5 | **29.0** |
| four-car | `lunch` | 0.2 | 49.7 | 104.2 | **41.4** |
| four-car | `inter_floor` | 0.05 | 25.5 | 62.2 | **22.0** |
| four-car | `inter_floor` | 0.1 | 34.3 | 96.0 | **32.3** |
| four-car | `inter_floor` | 0.2 | 69.8 | 194.7 | **54.2** |

## The same cases with four seeds

Each case was run again with seeds 1, 2 and 3 (the seed decides both the generated traffic and each passenger's
weight and boarding time), so each row below has 4 runs per method: the seed above plus 3 more. The table shows the
average total time, its mean and its range over the 4 seeds, and how many of the 4 seeds CostInsertion was lower.
All 288 runs delivered every passenger.

| Building | Traffic | Requests per second | FCFS, mean (range) | CostInsertion, mean (range) | Against FCFS, mean (range) | CostInsertion lower |
|---|---|---|---|---|---|---|
| example | `up_peak` | 0.05 | 46.2 (42.5–49.8) | 44.0 (40.2–46.7) | −4.9% (−7.4% to −2.5%) | 4 of 4 |
| example | `up_peak` | 0.1 | 70.9 (60.1–78.2) | 65.3 (54.6–76.4) | −8.0% (−12.4% to −2.2%) | 4 of 4 |
| example | `up_peak` | 0.2 | 196.2 (142.4–238.9) | 195.9 (138.3–239.6) | −0.3% (−2.9% to +2.3%) | 2 of 4 |
| example | `down_peak` | 0.05 | 51.3 (45.2–56.2) | 45.9 (41.2–50.8) | −10.5% (−14.4% to −8.8%) | 4 of 4 |
| example | `down_peak` | 0.1 | 75.6 (65.0–84.8) | 70.1 (58.7–78.8) | −7.4% (−9.7% to −2.9%) | 4 of 4 |
| example | `down_peak` | 0.2 | 219.8 (140.1–276.6) | 202.7 (119.6–284.2) | −9.1% (−21.3% to +2.7%) | 3 of 4 |
| example | `lunch` | 0.05 | 45.0 (40.2–47.0) | 41.3 (36.0–45.5) | −8.2% (−16.6% to −1.6%) | 4 of 4 |
| example | `lunch` | 0.1 | 70.0 (59.6–78.8) | 67.2 (56.6–77.3) | −4.0% (−7.0% to −1.9%) | 4 of 4 |
| example | `lunch` | 0.2 | 139.8 (124.1–157.9) | 136.0 (116.7–159.3) | −2.9% (−6.0% to +0.9%) | 3 of 4 |
| example | `inter_floor` | 0.05 | 72.8 (65.2–84.5) | 71.3 (65.6–83.4) | −2.0% (−7.7% to +0.6%) | 2 of 4 |
| example | `inter_floor` | 0.1 | 144.1 (136.1–156.7) | 143.5 (138.4–156.7) | −0.4% (−3.2% to +1.7%) | 1 of 4 |
| example | `inter_floor` | 0.2 | 747.8 (709.8–844.3) | 754.1 (701.2–844.3) | +0.9% (−1.2% to +4.7%) | 1 of 4 |
| four-car | `up_peak` | 0.05 | 20.9 (20.6–21.3) | 20.1 (19.7–20.6) | −3.8% (−4.4% to −3.3%) | 4 of 4 |
| four-car | `up_peak` | 0.1 | 22.0 (20.9–22.6) | 20.6 (19.7–21.1) | −6.1% (−6.8% to −5.1%) | 4 of 4 |
| four-car | `up_peak` | 0.2 | 28.7 (27.6–30.0) | 24.9 (23.4–26.0) | −13.2% (−15.3% to −11.7%) | 4 of 4 |
| four-car | `down_peak` | 0.05 | 21.0 (20.6–21.4) | 20.3 (19.9–20.7) | −3.4% (−5.3% to −1.3%) | 4 of 4 |
| four-car | `down_peak` | 0.1 | 22.6 (21.8–23.1) | 21.3 (20.4–21.9) | −5.8% (−6.3% to −4.9%) | 4 of 4 |
| four-car | `down_peak` | 0.2 | 30.6 (29.3–32.1) | 26.6 (25.7–27.3) | −13.0% (−14.9% to −12.3%) | 4 of 4 |
| four-car | `lunch` | 0.05 | 19.4 (19.2–19.4) | 17.1 (16.5–17.4) | −11.6% (−15.1% to −10.3%) | 4 of 4 |
| four-car | `lunch` | 0.1 | 20.5 (19.8–20.9) | 18.2 (17.3–18.9) | −11.1% (−12.4% to −9.8%) | 4 of 4 |
| four-car | `lunch` | 0.2 | 27.3 (25.6–28.7) | 23.1 (22.3–23.5) | −15.2% (−17.9% to −13.1%) | 4 of 4 |
| four-car | `inter_floor` | 0.05 | 17.8 (17.2–18.3) | 16.1 (15.7–16.5) | −9.5% (−9.9% to −9.1%) | 4 of 4 |
| four-car | `inter_floor` | 0.1 | 19.7 (19.3–20.4) | 17.6 (17.3–18.3) | −10.4% (−11.9% to −9.0%) | 4 of 4 |
| four-car | `inter_floor` | 0.2 | 34.5 (31.3–35.9) | 27.8 (26.2–29.5) | −19.4% (−22.2% to −16.3%) | 4 of 4 |

SCAN was the slowest in all 96 seed runs, so it is left out of this table.

## What we learned

1. **The method matters when there is a choice.** With four cars, counting the delay to passengers already assigned
   groups similar trips together and saves stops. With one possible car, every method gives the same answer.
2. **No method fixes an overloaded building.** The example building cannot keep up with 0.2 requests per second in
   `up_peak`, `down_peak` and `inter_floor`: hundreds of boardings fail because the car is full, and waiting times grow
   to minutes. It needs more capacity, not a better method.
3. **CostInsertion is not always best.** It decides one call at a time and never changes an earlier decision. In the
   example building's `inter_floor` traffic it was slightly worse than FCFS.
4. **Better on average does not mean better for everyone.** In the example building CostInsertion sometimes gave a
   higher p95 total than FCFS while its average was lower (`lunch` at 0.1: 156.0 s against 138.4 s). Grouping trips
   helps most passengers, but a passenger whose car takes on extra stops can arrive later.
5. **SCAN loses because it looks only at direction and distance.** It ignores how many stops a car already has, so it
   keeps filling the same car. At the highest load in the example building that gave up to 2,930 failed boardings.

**Limits.** The first three tables use one seed per building. The four-seed table shows how much that matters: in the
four-car building the gain over FCFS is steady (every seed within a few percent of the mean), while in the example
building single cases swing from −21% to +5%, so a difference of a few percent there can be chance. Four seeds are still
few; the ranges are the observed minimum and maximum, not confidence intervals. An earlier comparison with a different
four-car building ([pr-004-notes.md](pr-004-notes.md)) showed the same picture, and why `alpha` = 1 is the default:
`alpha` = 0 ignores passengers already assigned and sometimes loses to FCFS.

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

To rerun every case at once, with the three extra seeds (288 runs, about 5 minutes):

```powershell
uv run python scripts/item12_results.py --extra-seeds 1 2 3
```

It does the same as the two commands above for each case and writes one row per run (average and p95 of wait and
total, from each run's `metrics.json`) to [results/item12_runs.csv](results/item12_runs.csv), the file these tables
were made from.
