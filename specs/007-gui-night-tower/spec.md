# Feature Specification: Night Tower Look for the Simulation Window

**Feature Branch**: `007-gui-night-tower`

**Created**: 2026-12-20

**Status**: Approved direction (the user chose "Night tower" from three mockups on 2026-12-20)

**Assignment items**: 8 (the simulator window); 9 for its tests; 12 for the trend chart (seeing a method's result live)

**Input**: A visual redesign of feature 005's window: a night scene, cabins with moving doors, passenger figures,
stat cards and a small trend chart. Nothing about the simulation, its results or the available commands changes.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A building that looks alive (Priority: P1)

A viewer of the demo sees a tower at night: a dark sky with a skyline, lit cabins whose doors open and close, and
small people waiting on the floors and riding in the cabins. Every car has its own colour, and its passengers and
planned stops use that colour, so the viewer can follow "who takes whom" without an explanation.

**Why this priority**: the building is most of the window and what an audience looks at.

**Independent Test**: open the demonstration building, add passengers and play the run.

**Acceptance Scenarios**:

1. **Given** any run, **When** a car's doors are closed, moving or open, **Then** the cabin shows closed, half-open
   or fully open door leaves.
2. **Given** passengers waiting for different cars on one floor, **When** the floor is drawn, **Then** there is one
   figure per passenger in the colour of the assigned car, up to the limit, then `+N`.
3. **Given** a car with passengers, **When** it is drawn, **Then** the number inside is always readable, and figures
   are visible through the open doors.
4. **Given** a 30-floor building or 8 cars, **When** it is drawn, **Then** nothing overlaps, and floors too low for a
   figure show dots instead.

### User Story 2 - A panel that reads at a glance (Priority: P2)

A viewer reads the time, the state and the three main counts from a distance. The main button stands out, and every
control of feature 005 is still there under the same name.

**Why this priority**: the figures support the demo, but the building already carries it.

**Independent Test**: open the window at its starting size and read every figure and control without scrolling.

**Acceptance Scenarios**:

1. **Given** the window at its starting size, **When** it opens, **Then** the time, the cards for waiting, riding and
   delivered, all controls and at least five request rows are visible.
2. **Given** the request list, **When** it shows a passenger, **Then** the row uses the colour of that passenger's car.
3. **Given** a disabled control, **When** it is drawn, **Then** it is visibly different from an enabled one.

### User Story 3 - See how the method is doing (Priority: P3)

A viewer sees a small line of the average total time over the run, to see whether the chosen method keeps up.

**Why this priority**: a useful extra for comparing methods (item 12), not needed to follow the run.

**Independent Test**: play a run until several passengers are delivered and compare the last value with the engine's.

**Acceptance Scenarios**:

1. **Given** no passenger delivered yet, **When** the chart is drawn, **Then** it is empty and the value reads `—`.
2. **Given** delivered passengers, **When** time passes, **Then** the line grows and the value equals the engine's
   current average total time.
3. **Given** a reset, a method change, a car change or a new request file, **When** the run restarts, **Then** the
   line starts again from empty.

### Edge Cases

- **Very small window**: the drawing shrinks; cabins and text stay inside the canvas and nothing raises an error.
- **Many passengers inside**: at most as many figures as fit; the count always shows the real number.
- **Very long runs**: the chart keeps a bounded number of points and still covers the whole run.
- **Missing font**: the window falls back to the system's default font.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Every requirement of feature 005 (FR-001 to FR-037) MUST stay true; no command, label or rule is removed.
- **FR-002**: The canvas MUST show a night sky with a skyline that does not move or change while playing, and is the
  same every time for the same window size.
- **FR-003**: Each cabin MUST show three distinct door pictures: closed, half open (while opening or closing) and
  open. They follow the engine's reported door state only; the window computes no door timing.
- **FR-004**: Each cabin MUST always show its direction, the number of persons inside, and its persons and load bars.
- **FR-005**: Waiting passengers MUST be drawn as figures in the colour of their assigned car, at most 8 per floor plus
  `+N`, with the total number next to them. Where a floor is too low for a figure, dots are drawn.
- **FR-006**: One colour per car MUST be used for its id, cabin, planned stops, waiting passengers and request rows.
- **FR-007**: The panel MUST show the simulated time as its largest text, and waiting, riding and delivered as cards.
- **FR-008**: The run button (Start, Pause, Resume) MUST be the only control in the accent colour.
- **FR-009**: The panel MUST show a chart of the average total time reported by the engine, over simulated time, and
  its current value. The window MUST NOT compute this average itself.
- **FR-010**: The chart MUST restart when the run restarts and MUST hold a bounded number of points.
- **FR-011**: The redesign MUST NOT add a dependency or image files.

### Key Entities

- **Scene**: the fixed night background for one canvas size (sky bands, buildings, lit windows, stars, moon).
- **Trend**: the sampled average total time of the current run.

## Success Criteria *(mandatory)*

- **SC-001**: A run played in the window still saves files byte-identical to the run without a window.
- **SC-002**: The window still refreshes at least 25 times per second on the example and demonstration buildings.
- **SC-003**: All text and state markers have a contrast ratio of at least 4.5:1 against every background they can
  appear on, including the skyline.
- **SC-004**: At the starting size, all controls, all figures and at least five request rows are visible.
- **SC-005**: Buildings with 30 floors and with 8 cars are drawn without overlapping cabins, labels or figures.
- **SC-006**: All tests of feature 005 pass; a test is changed only where it fixed an old measurement of the look.

## Assumptions

- The window keeps a dark theme, as 005 FR-012 requires.
- The trend chart was part of the mockup the user accepted.
- Track B owns the window (agreed in feature 005); no file of the other track is touched.
- This branch is built on `005-gui`, which is not on `main` yet.
