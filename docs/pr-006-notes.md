# Feature 006 (ESP32 dispatch firmware): notes for the pull request

Working notes collected task by task, for the PR description and the reviewers.

## Shared-file edits

Files outside `firmware/`, `scripts/esp32_parity.py`, `tests/scripts/` and `specs/006-esp32-firmware/` that this feature touches.

| File | Task | Change | Why |
|---|---|---|---|
| `.github/workflows/ci.yml` | T002 | Brought unchanged from `005-gui` (PR #4), then: the `firmware` job builds `-e esp32s3` explicitly; new job `firmware-native` runs `pio test -e native`; both jobs now fail when `firmware/esp32/platformio.ini` is missing instead of skipping green. | FR-017, FR-019: the host tests and the board build run in CI. When PR #4 and this branch both merge, keep this version of the `firmware` jobs. |

## Local environment

- Board build: Windows, PlatformIO Core 6.2.0 (`%USERPROFILE%\.platformio\penv\Scripts\pio.exe`).
- Host tests: WSL Ubuntu, g++ 13.3, PlatformIO in `~/.venvs/pio` (the Windows 32-bit MinGW gcc is refused on purpose; quickstart §0).
- Avast Web Shield's HTTPS scanning breaks PlatformIO downloads (certificate not trusted by Python). Fixed with Web Shield exceptions for `*.platformio.org`, `github.com` and `objects.githubusercontent.com`.

## Hardware checks

Recorded by the tasks that need the board (T019, T020, T023, T025, T027).

- 2026-12-18 (T007): arena use and free RAM measured on the board; figures in research R5.
- 2026-12-18 (T015): a temporary sketch (not in the repo) replayed all 15 files of `parity/vectors/` over USB through the real session: 950 requests, 0 mismatches. A generated worst case (16 elevators, 64 remembered passengers each, 1,064 requests) also gave 0 mismatches against Python, at most 70 ms per answer. The Wi-Fi/TCP path is not covered by this; it comes with T019 and T020.
- Flashing works over USB on COM16. Avast still blocks `release-assets.githubusercontent.com` and `*.contabostorage.com`, so PlatformIO prints certificate errors for three optional filesystem tools (mkspiffs, mklittlefs, mkfatfs); the upload succeeds without them.

## Validation

Filled in by T027 (quickstart §0–§8).
