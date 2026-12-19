# Feature 006 (ESP32 dispatch firmware): notes for the pull request

Working notes collected task by task, for the PR description and the reviewers.

## Shared-file edits

Files outside `firmware/`, `scripts/esp32_parity.py`, `tests/scripts/` and `specs/006-esp32-firmware/` that this feature touches.

| File | Task | Change | Why |
|---|---|---|---|
| `.github/workflows/ci.yml` | T002 | Brought unchanged from `005-gui` (PR #4), then: the `firmware` job builds `-e esp32s3` explicitly; new job `firmware-native` runs `pio test -e native`; both jobs now fail when `firmware/esp32/platformio.ini` is missing instead of skipping green. | FR-017, FR-019: the host tests and the board build run in CI. When PR #4 and this branch both merge, keep this version of the `firmware` jobs. |
| `README.md` | T026 | New "Firmware (feature 006)" section; repository layout updated. | Setup, console and hardware check in one place. |
| `parity/README.md` | T026 | "proposed 31-byte `request_id` limit" is now "63-byte". | It contradicted rule 9 of parity-vectors.md. Text only, no vector changed. |

## Local environment

- Board build: Windows, PlatformIO Core 6.2.0 (`%USERPROFILE%\.platformio\penv\Scripts\pio.exe`).
- Host tests: WSL Ubuntu, g++ 13.3, PlatformIO in `~/.venvs/pio` (the Windows 32-bit MinGW gcc is refused on purpose; quickstart §0).
- Avast Web Shield's HTTPS scanning breaks PlatformIO downloads (certificate not trusted by Python). Fixed with Web Shield exceptions for `*.platformio.org`, `github.com` and `objects.githubusercontent.com`.

## Hardware checks

Recorded by the tasks that need the board (T019, T020, T023, T025, T027).

- 2026-12-18 (T007): arena use and free RAM measured on the board; figures in research R5.
- 2026-12-18 (T015): a temporary sketch (not in the repo) replayed all 15 files of `parity/vectors/` over USB through the real session: 950 requests, 0 mismatches. A generated worst case (16 elevators, 64 remembered passengers each, 1,064 requests) also gave 0 mismatches against Python, at most 70 ms per answer. The Wi-Fi/TCP path is not covered by this; it comes with T019 and T020.
- 2026-12-18 (T019, T020, T023), **over TCP on the board itself, not over the air**: the PC's only internet link is its Wi-Fi, so it did not join `elevator-dispatch` yet. Instead a temporary build (not in the repo) ran the real `main.cpp` and `board_net.cpp` next to a small task that connects to `127.0.0.1:5000` on the board and carries the bytes over USB to the unchanged `scripts/esp32_parity.py`:
  - `vectors`: 15 of 15 files, 0 mismatches, 0 missing, slowest answer 12.3 ms (USB included);
  - `run`: CostInsertion, SCAN and FCFS all identical `output.csv`, 0 fallbacks, slowest answer 54.2 ms;
  - console: every command, refused values change nothing, and `algo scan` + `alpha 0.1` survive a reset;
  - boot log shows `net=ap ssid=elevator-dispatch ip=192.168.4.1 port=5000`.
- 2026-12-18 (T025), same loopback build: `vectors --noise` on `costins_a1_edge`, `fcfs_edge`, `scan_edge` and `costins_a1_soak`: 286 requests, 0 mismatches, 0 missing, 0 unexpected; 1,235 bad lines logged as `dropped:`, no reboot, and the simulation run straight after was identical.
- 2026-12-19 (T019, T020, T023, T025), **over the air**: the PC joined `elevator-dispatch` and ran the unchanged tool against the real firmware at `192.168.4.1:5000`.
  - `vectors`: 15 of 15 files, 950 requests, 0 mismatches, 0 missing, slowest answer 25.0 ms (SC-002, SC-004).
  - `run`: CostInsertion, SCAN and FCFS all identical `output.csv`, 0 fallbacks, slowest answer 30.8 ms (SC-003, SC-004).
  - `vectors --noise` on the three edge files: 0 mismatches, 0 missing, 0 unexpected; 422 bad lines logged as `dropped:` (SC-005).
  - Wi-Fi drop with a client connected: the PC left and re-joined, the board replaced the old client and answered `fcfs_edge` correctly. No reboot during any of these checks.
- 2026-12-19 (T027), own `secrets.h`: built and flashed with an own access point password. The boot log shows `fp self-test ok` and no placeholder warning; `git status` does not list `secrets.h`.
- 2026-12-19 (T027), power cycle: after `algo scan`, the board was unplugged and plugged back in; `show` still said `algo=scan`. It was then set back to `costins`.
- 2026-12-19 (T027), **over the air with the own password**: the PC joined in 4.3 s; `vectors`: 15 of 15 files, 950 requests, 0 mismatches, 0 missing, slowest answer 51.6 ms; `run` with CostInsertion: identical `output.csv`, 200 of 200 remote answers, 0 fallbacks, slowest answer 35.2 ms; no reboot.
- 2026-12-19 (T019), **station mode on a home network**: the board joined 3.8 s after a reset (`net=sta`, address from the router). `vectors`: 15 of 15 files, 950 requests, 0 mismatches, 0 missing, slowest answer 36.6 ms; `run`: CostInsertion, SCAN and FCFS all identical `output.csv`, 0 fallbacks, slowest answer 87.9 ms; no reboot.
- Still open (T019): losing the existing network and the fallback to the board's own access point are tested on the host only.
- Flashing works over USB on COM16. Avast still blocks `release-assets.githubusercontent.com` and `*.contabostorage.com`, so PlatformIO prints certificate errors for three optional filesystem tools (mkspiffs, mklittlefs, mkfatfs); the upload succeeds without them.

## Validation

T027, quickstart §0–§8, 2026-12-19. Details of each board check are in "Hardware checks" above.

| Step | Result |
|---|---|
| §0 Prerequisites | ESP32-S3 on COM16; PlatformIO on Windows for the board, in WSL for the host tests |
| §1 Secrets | Own access point password in `secrets.h`; git ignores the file. The optional `STA_SSID` was not set |
| §2 Host tests | 167 of 167 passed, including the parity vectors (SC-001) |
| §3 Build and flash | Uploaded and verified; boot log shows `fp self-test ok` and the expected status line |
| §4 Console | `algo scan` gives `pending=yes` and survives a reset and a power cycle; `alpha -1` is refused and changes nothing |
| §5 Connect the PC | Joined with the own password; port 5000 reachable |
| §6 Hardware parity | `vectors`: 950 requests, 0 mismatches, 0 missing (SC-002). `run`: identical, 0 fallbacks (SC-003); CostInsertion repeated with the own password, SCAN and FCFS from the run earlier that day. Every answer under 200 ms (SC-004) |
| §7 Robustness | Host suites passed in §2. On the board, `--noise` on the edge files: 0 mismatches, 0 missing, 0 unexpected, no reboot (SC-005); run earlier that day with the same firmware code and the placeholder password |
| §8 CI | `firmware` and `firmware-native` green on 643b590; only documentation changed since |

Not covered: losing the existing network, and the fallback, in station mode on the board (T019).
