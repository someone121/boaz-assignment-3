# Golden outputs (T009, SC-003)

Each file is the expected `output.csv` of `<config>.<requests>` from `tests/engine/fixtures/`, run with the FCFS
dispatcher (`fcfs.runtime.json`). The engine must match every time to 0.01 s.

## Common parameters

Every elevator: acceleration `a = 1` floor/s², top speed `vmax = 2` floors/s, boarding time exactly 1 s
(`mean 1, std 0, min 0.5`, so `max(0.5, 1 + 0·z) = 1`). Doors open in 2 s and close in 2 s, except in
`zero_doors` (0 s and 0 s).

Trip time from rest over `d` floors (research R3): `d/2 + 2` when `d ≥ vmax²/a = 4`, else `2·sqrt(d)`.

| d | time (s) |
|---|---|
| 1 | 2·√1 = 2 |
| 2 | 2·√2 = 2.828427 |
| 3 | 2·√3 = 3.464102 |
| 6 | 6/2 + 2 = 5 |
| 7 | 7/2 + 2 = 5.5 |
| 8 | 8/2 + 2 = 6 |
| 9 | 9/2 + 2 = 6.5 |

A stop: doors open (`door_open_s`), PICKUP/DROPOFF at fully open, dwell = boarding times of everyone who alights
or boards, doors close (`door_close_s`), then the car leaves. ASSIGN is at the call time on `src`.

## one_car.short_trip — `R1, 0.00, 1 → 2`, car idle at 0

| Step | Time |
|---|---|
| ASSIGN | 0.00 |
| travel 0 → 1 (d = 1) | 0 + 2 = 2.00 |
| doors open | 2 + 2 = **4.00 PICKUP** |
| dwell (1 boards) | 5.00 |
| doors close | 7.00 |
| travel 1 → 2 (d = 1) | 9.00 |
| doors open | **11.00 DROPOFF** |

## one_car.long_trip — `R1, 0.00, 3 → 9` (the ride has a cruise phase)

| Step | Time |
|---|---|
| ASSIGN | 0.00 |
| travel 0 → 3 (d = 3) | 3.464102 |
| doors open | 5.464102 → **5.46 PICKUP** |
| dwell, close | 6.464102, 8.464102 |
| travel 3 → 9 (d = 6, cruise) | 13.464102 |
| doors open | 15.464102 → **15.46 DROPOFF** |

## one_car.own_floor — `R1, 1.00, 0 → 7`, request at the idle car's floor

| Step | Time |
|---|---|
| ASSIGN | 1.00 |
| doors open at once | 1 + 2 = **3.00 PICKUP** |
| dwell, close | 4.00, 6.00 |
| travel 0 → 7 (d = 7) | 11.50 |
| doors open | **13.50 DROPOFF** |

## one_car.empty — header only

No requests: the run ends at time 0 and `output.csv` has only its header.

## two_cars_subsets.two_cars — floor subsets

E1 serves 0–5 and starts at 0; E2 serves 0, 6, 7, 8, 9 and starts at 9. Both requests are at 0.00; each has exactly
one eligible elevator (rule 6 / FR-011), so FCFS has no choice.

- `R1, 0 → 8`: only E2. Travel 9 → 0 (d = 9) 6.5; open **8.50 PICKUP**; dwell 9.5; close 11.5; travel 0 → 8
  (d = 8) 17.5; open **19.50 DROPOFF**.
- `R2, 1 → 3`: only E1. Travel 0 → 1 2.0; open **4.00 PICKUP**; dwell 5; close 7; travel 1 → 3 (d = 2)
  9.828427; open 11.828427 → **11.83 DROPOFF**.

Rows are ordered by ASSIGN time, then id: R1, then R2.

## zero_doors.short_trip — `R1, 0.00, 1 → 2`, doors take no time

| Step | Time |
|---|---|
| ASSIGN | 0.00 |
| travel 0 → 1, doors open in 0 s | **2.00 PICKUP** |
| dwell (1 boards), doors close in 0 s | 3.00 |
| travel 1 → 2 | 5.00 → **5.00 DROPOFF** |
