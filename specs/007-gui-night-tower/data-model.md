# Data Model: Night Tower Look

| Entity.field | Type | Rule |
|---|---|---|
| `Scene.bands` | tuple of `(y0, y1, colour)` | cover the full height, top to bottom, no gaps |
| `Scene.buildings` | tuple of `(x0, y0, x1, y1)` | inside the canvas, standing on its bottom edge |
| `Scene.windows` | tuple of `(x0, y0, x1, y1)` | each inside a building |
| `Scene.stars` | tuple of `(x, y)` | inside the canvas, above every building |
| `Trend.samples` | tuple of `(time_s, value_s)` | at most 240; times strictly increasing |
| `Trend.latest` | float or `None` | the engine's last `avg_total_s`, unchanged |
| `Theme.sky` | tuple of colours | text readable on each (≥ 4.5:1) |
| `Theme.skyline`, `Theme.shaft` | colour | text readable on each (≥ 4.5:1) |
| `Theme.door` | colour | lit cabin inside; door leaves and figures readable on it (≥ 4.5:1) |
| `Theme.accent`, `Theme.ink` | colour | ink readable on the accent and on every car colour (≥ 4.5:1) |
| `Theme.card` | colour | text and muted text readable on it (≥ 4.5:1) |

Nothing is stored in a file. `FrameView` and its parts (feature 005) are unchanged.
