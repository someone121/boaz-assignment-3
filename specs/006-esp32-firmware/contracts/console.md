# Contract: USB serial console (FR-009, FR-010)

The console is on the board's native USB port (USB-Serial/JTAG; any baud setting). It is for the operator only; nothing on it is a contract message. Input is one command per line (`\n` or `\r\n`), case-insensitive keywords, words separated by spaces.

## Commands

| Command | Effect | Reply |
|---|---|---|
| `show` | none | `algo=<name> alpha=<value> applied_algo=<name> applied_alpha=<value> pending=<yes|no> net=<ap|sta> ssid=<ssid> ip=<ip> port=<port> client=<yes|no> configured=<yes|no>` |
| `algo fcfs` / `algo scan` / `algo costins` | stores the algorithm in NVS; applied at the next `SimulationConfig` | `ok: algo=<name> (applies at next SimulationConfig)` |
| `alpha <number>` | stores alpha (finite, ≥ 0, parsed with `strtod`, whole token must be consumed) | `ok: alpha=<value> (applies at next SimulationConfig)` |
| `help` | none | the command list |

- Anything else, or an invalid value (`alpha -1`, `alpha abc`, `algo lifo`), replies `error: <reason>` and changes nothing.
- `alpha` is stored even when the algorithm is not `costins` (it applies whenever CostInsertion is chosen).
- After a boot, a stored choice other than the defaults shows `pending=yes`: it is applied at the first `SimulationConfig`.
- `<value>` is printed with `%.17g`, so the operator sees the exact double.

## Log lines (board → console)

Every log line starts with `[dispatch] `. The board logs:

- at boot and on every applied change: the `show` line (FR-010);
- `client connected <ip>` / `client replaced <old-ip> by <new-ip>` / `client closed`;
- `configured: <n> elevators, algo=<name> alpha=<value>`;
- `dropped: <reason>` for every dropped line or unanswered request, where `<reason>` is one of `not json`, `bad number`, `line too long`, `unknown message`, `not configured`, `config refused: <field>`, `config over limits: <limit>`, `state refused: <field>`, `unknown elevator <id>`, `duplicate state <id>`, `missing states`, `id too long`, `no elevator serves <src>-><dst>`, `request refused: <field>`, `src equals dst` (CostInsertion only), `no plan`, `score not finite`, `no memory` (a line too big for the JSON arena), `algorithm <name> is not in this build`;
- `warning: <text>` for a missing `secrets.h`, an unusable password, unusable stored settings, or settings that could not be stored.

Logs never go to the TCP client (spec FR-004).
