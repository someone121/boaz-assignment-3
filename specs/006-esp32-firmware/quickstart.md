# Quickstart: ESP32 Dispatch Firmware (006)

Validation guide for the finished feature. Windows PowerShell commands from the repository root unless stated. PlatformIO's CLI is `"$env:USERPROFILE\.platformio\penv\Scripts\pio.exe"` (not on PATH); below it is written `pio`.

## 0. Prerequisites

- The board: ESP32-S3 (4 MB flash, 2 MB PSRAM) on USB; it shows up as "USB Serial Device (COMn)" (it was COM16).
- PlatformIO Core with the `espressif32` platform (installed).
- For host tests on Windows: a **64-bit** gcc (MSYS2 UCRT64 or WinLibs) on PATH, or WSL. The old 32-bit `C:\MinGW` gcc 6.3 is refused on purpose by the core's floating-point guard ([research R3](research.md#r3-floating-point-on-every-target)).

## 1. Secrets

```powershell
Copy-Item firmware/esp32/include/secrets.example.h firmware/esp32/include/secrets.h
```

Edit `secrets.h`: set the access-point password (≥ 8 characters); optionally `STA_SSID` / `STA_PASSWORD`. `git status` must not list `secrets.h`.

## 2. Host tests (no board) — US1, FR-017

```powershell
pio test -d firmware/esp32 -e native
```

Expected: all suites pass; `test_parity_vectors` reports 15 files, 0 mismatches (SC-001). In WSL the same command works with `pio` from a Linux PlatformIO install.

## 3. Build and flash — FR-019

```powershell
pio run -d firmware/esp32 -e esp32s3
pio run -d firmware/esp32 -e esp32s3 -t upload --upload-port COM16
pio device monitor -p COM16
```

Expected log: `[dispatch] fp self-test ok` (the `strtod` bit patterns of research R2), then `[dispatch] algo=costins alpha=1 ... net=ap ssid=elevator-dispatch ip=192.168.4.1 port=5000 client=no configured=no` (FR-010).

## 4. Console — US3, FR-009

In the monitor type `show`, then `algo scan`, then `show` (`pending=yes`); reset the board (`ctrl+T ctrl+R` in the monitor, or the reset button) and check `algo=scan` survives. Type `alpha -1` → `error: ...`, nothing changes. Set back `algo costins`, `alpha 1`.

## 5. Connect the PC

Join the Wi-Fi `elevator-dispatch` from the PC. `Test-NetConnection 192.168.4.1 -Port 5000` must succeed.

## 6. Hardware parity — US2, SC-002, SC-003, SC-004

```powershell
uv run python scripts/esp32_parity.py vectors
uv run python scripts/esp32_parity.py run --algo CostInsertion --alpha 1
uv run python scripts/esp32_parity.py run --algo SCAN
uv run python scripts/esp32_parity.py run --algo FCFS
```

Set the board's algorithm from the console before each `run` (the tool prompts in `vectors` mode). Expected: 15 files, 0 mismatches, 0 missing; each run identical with 0 fallbacks; latency max < 200 ms in `run`, and answer time max < 200 ms for every file in `vectors` (including the soak files).

## 7. Robustness — US4, SC-005

```powershell
pio test -d firmware/esp32 -e native -f test_session
```

plus `pio test -d firmware/esp32 -e native -f test_robustness` (100+ bad lines on the host), then on the board:

```powershell
uv run python scripts/esp32_parity.py vectors --noise --files "parity/vectors/*_edge.jsonl"
```

Expected: 0 mismatches, 0 missing, 0 unexpected; the serial log shows `dropped:` reasons and no reboot.

## 8. CI

Push the branch: the `firmware-native` job (host tests) and the `firmware` job (board build) are green.
