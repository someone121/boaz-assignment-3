# Feature Specification: Live Simulation Window (GUI)

**Feature Branch**: `005-gui`

**Created**: 2026-12-13

**Status**: Draft

**Input**: User description: "005-gui"

**Assignment items**: **8** (a visual simulation that shares the engine with headless mode, with a control panel)
and **10** (the window can save the run's output files in the class format).

## Context

Feature 003 (by the partner) built the simulation engine and fixed a public interface for driving it step by step:
advance time, take a picture of the current state, add a passenger by hand, restart with a different list of
elevators, and save the output files ([engine-api.md](../003-simulation-engine/contracts/engine-api.md)). Feature 004
added the dispatchers. This feature is the window that shows that engine live, as required by item 8 and described in
[spec-source.md §4](../../docs/spec-source.md):

- the building and its elevators, moving smoothly with acceleration and deceleration;
- the passengers waiting at each floor and the passengers inside each car;
- a side control panel for adding and removing elevators, adding a passenger by hand, pausing, slowing down and
  speeding up, a live list of requests and passenger counts, a timer, and a live average waiting time.

The window never simulates anything itself. It only asks the engine to advance and draws what the engine reports, so
a run shown in the window and the same run done headless give the same results.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Watch a run live (Priority: P1)

The user opens the window with a building and a list of requests. They see every floor of the building, one shaft
per elevator, and each car at its starting floor. When the run starts, the cars move between floors, speeding up and
slowing down, and stop with their doors opening and closing. Passengers appear at their floor when they call, wait
there, get into the car assigned to them, ride, and leave at their destination.

**Why this priority**: this is the heart of item 8. Without it there is no GUI; every other story adds controls to
this view.

**Independent Test**: open the window on the example building with a short request list and let it play. Check that
the cars, doors, waiting passengers and riders shown always match what the engine reports at that moment, and that
the run ends with everyone delivered.

**Acceptance Scenarios**:

1. **Given** a building and a request list, **When** the window opens, **Then** it shows every floor of the building
   in order (including basement floors such as -2), one shaft per elevator in the order of `config.json`, each car at
   its starting floor with its doors closed, the simulated time at 0, and the run not yet started.
2. **Given** a running simulation, **When** a car travels between floors, **Then** it is drawn at its exact,
   in-between position, so its motion is continuous and visibly speeds up after leaving and slows down before
   stopping; it never jumps over a floor.
3. **Given** a car that stops, **When** its doors open and close, **Then** the window shows the door state
   (opening, open, closing, closed), and the car is never shown moving with its doors not closed.
4. **Given** passengers waiting at a floor, **When** the window draws that floor, **Then** it shows how many are
   waiting there, and for each the car assigned to them.
5. **Given** a car with riders, **When** the window draws that car, **Then** it shows the number of riders against
   the car's person limit, the load against its weight limit, and the direction it is going.
6. **Given** an elevator that serves only some floors, **When** the window draws its shaft, **Then** the floors it
   does not stop at are visibly marked as not served.
7. **Given** a run in which every passenger has been delivered and every car is idle, **When** the window shows it,
   **Then** it says the run is finished and the timer stops.

---

### User Story 2 - Control the pace (Priority: P1)

During a demonstration the user pauses the simulation to explain a moment, then resumes it, and slows it down or
speeds it up so that a long run can be shown in a few minutes or a single stop can be followed closely.

**Why this priority**: pause and speed control are explicitly listed in item 8's control panel, and without them a
live demo of a one-hour run is not practical.

**Independent Test**: start a run, pause it, check that nothing moves and the timer stands still, resume, then press
"faster" and "slower" and check how much simulated time passes per second of real time.

**Acceptance Scenarios**:

1. **Given** the window has just opened, **When** the user presses Start, **Then** the simulation runs at the
   starting speed taken from `runtime_config.json` (`gui.speed_factor`, simulated seconds per real second).
2. **Given** a running simulation, **When** the user presses Pause, **Then** simulated time, cars and passengers
   stop, and the Pause control becomes Resume. **When** they press Resume, **Then** the run continues exactly from
   where it stopped.
3. **Given** a running or paused simulation, **When** the user presses Faster (or Slower), **Then** the speed doubles
   (or halves), within the limits ×1/8 to ×64, and the current speed is shown.
4. **Given** the same building, requests and runtime settings, **When** a run is played in the window with any mix
   of pauses and speed changes, **Then** the finished run's results are identical to the headless run of the same
   inputs.

---

### User Story 3 - Follow the numbers live (Priority: P2)

While the run plays, the user sees a timer, the passengers waiting and riding, how many were delivered, and the
average waiting time so far, plus a list of the requests currently in progress.

**Why this priority**: item 8 lists the live request list, the passenger counts, the timer and the live average
waiting time. They also make the demo meaningful: they show the effect of the allocation method.

**Independent Test**: play a run and check every number in the panel against the engine's figures at the same
moment.

**Acceptance Scenarios**:

1. **Given** a run at any moment, **When** the panel is shown, **Then** it shows the simulated time (as minutes and
   seconds), and the numbers of passengers waiting at floors, riding in cars, delivered, failed boarding attempts,
   and requests whose call time has not come yet.
2. **Given** no passenger has been picked up yet, **When** the panel shows the average waiting time, **Then** it
   shows that there is no value yet (not zero). **Given** passengers have been picked up, **Then** it shows the
   average waiting time so far, measured from each passenger's original call.
3. **Given** a run at any moment, **When** the user looks at the request list, **Then** it lists every passenger now
   waiting or riding, with their request id, source and destination floors, assigned car, and whether they are
   waiting or riding. A re-request after a full car is shown with its new id (for example `R17-2`).
4. **Given** the panel, **When** the run is shown, **Then** it also names the allocation method in use (for example
   "CostInsertion").

---

### User Story 4 - Add a passenger by hand (Priority: P2)

During a demo the user adds a passenger: they pick a source floor and a destination floor and submit. The new
passenger appears at once at the source floor, is assigned to a car, and is served like everyone else.

**Why this priority**: item 8 asks for adding a request by hand during a demonstration; it is the way to show the
allocation method reacting live.

**Independent Test**: during a run, add a passenger from floor 3 to floor 9; check that they appear at floor 3 with
an id `M1`, a car is assigned, and they are delivered to floor 9. Then try floor 3 to floor 3 and check it is refused.

**Acceptance Scenarios**:

1. **Given** a running or paused run, **When** the user picks a source and a destination floor and submits, **Then**
   a passenger with the next manual id (`M1`, `M2`, …) appears at the source floor at the current simulated time,
   with their assigned car, and the user sees the new id.
2. **Given** the floor pickers, **When** the user opens them, **Then** they offer only the floors of the building.
3. **Given** a request with the same source and destination, or between two floors that no elevator serves together,
   or a passenger too heavy for every car that serves both floors, **When** the user submits it, **Then** it is
   refused with a readable reason, and nothing else changes.
4. **Given** a finished run, **When** the user adds a passenger, **Then** the run is no longer finished, plays on
   (if not paused) until that passenger is delivered, and the timer runs again.

---

### User Story 5 - Change the number of elevators (Priority: P3)

Before a run, or by restarting one, the user adds or removes elevators to show how the number of cars changes the
waiting times. The run starts again from time 0 with the new list of elevators and the same requests.

**Why this priority**: item 8 asks for adding and removing elevators, but only before a run or with a reset; it is
the least used control in a demo.

**Independent Test**: open the window on a 3-car building, remove one car, check that the run restarts at time 0
with 2 shafts; add two cars, check there are 4 shafts with unique ids; check that every request is still served.

**Acceptance Scenarios**:

1. **Given** the window, **When** the user presses Add elevator, **Then** a new car is added at the end of the list
   with a new id not used by any other car (for example `E4`) and the same parameters and served floors as the last
   car in the list, and the run restarts from time 0.
2. **Given** a building with more than one car, **When** the user presses Remove elevator, **Then** the last car in
   the list is removed and the run restarts from time 0.
3. **Given** a run that has started (time above 0), **When** the user adds or removes a car, **Then** the window
   first asks for confirmation that the run will restart; if the user cancels, nothing changes.
4. **Given** a removal that would leave some request without any elevator that stops at both its floors, **When** the
   user confirms it, **Then** the change is refused with the reason, and the current run and list of cars are kept
   unchanged.
5. **Given** a building with one car (or with the maximum of 8), **When** the window shows the controls, **Then**
   Remove elevator (or Add elevator) is unavailable.
6. **Given** any moment, **When** the user presses Reset, **Then** the run restarts from time 0 with the current list
   of cars and the same requests, and manual ids start again at `M1`.

---

### User Story 6 - Save the results (Priority: P3)

After a run (or in the middle of one) the user saves the output files of the run so far, to analyse them later or to
compare them with a headless run.

**Why this priority**: item 10 requires the simulator's output in the class format; the headless command already
writes it, so saving from the window is a convenience for demos.

**Independent Test**: play a run to the end in the window, save the results to a folder, and compare `output.csv`
with the headless output of the same inputs.

**Acceptance Scenarios**:

1. **Given** a run at any moment, **When** the user chooses Save results and picks a folder, **Then** `output.csv`,
   `failed_requests.csv` and `metrics.json` are written there, and the window says where.
2. **Given** a finished run without manual passengers, **When** it is saved, **Then** `output.csv` is byte-identical
   to the headless run of the same inputs.
3. **Given** the files cannot be written (for example a read-only folder), **When** the user saves, **Then** the
   window shows the reason, no partial files are left, and the run is not affected.

---

### Edge Cases

- **Invalid input files at start**: an invalid `config.json`, `requests.csv` or `runtime_config.json` is reported
  with every problem the loaders find, and the window does not open a run (it exits with a clear message).
- **No request file**: the window opens with an empty building, ready for passengers added by hand.
- **No configuration given**: the window opens a committed 3-elevator demonstration building (item 8's default of
  3 elevators).
- **Dispatcher error**: if the dispatcher answers with an elevator that breaks the contract's rule 8, the engine
  stops; the window shows the error, stops advancing, and offers only Reset (and Save results).
- **Slow external dispatcher**: with the ESP32 dispatcher, one assignment may take up to its timeout; the picture may
  pause for that moment, but no simulated time is lost and the run stays correct.
- **Tall buildings**: a building of up to 30 floors fits the window height without scrolling; floor labels stay
  readable.
- **Crowded floors and cars**: when more passengers wait at a floor (or ride a car) than fit in the drawing, the
  window shows the exact number instead of drawing every one.
- **Very high speed**: at ×64 a frame covers many seconds of simulated time; the picture shows the state at the end
  of each frame, and nothing is skipped in the results.
- **Window closed during a run**: the window closes at once; nothing is saved unless the user saved before.
- **Resizing**: when the window is resized, the building is redrawn to fit.

## Requirements *(mandatory)*

### Functional Requirements

**Opening a run (item 8)**

- **FR-001**: A single command MUST open the window. It accepts, all optional: the path of `config.json`, the path of
  `requests.csv`, and the path of `runtime_config.json`.
- **FR-002**: Without a configuration path, the window MUST use a committed 3-elevator demonstration configuration
  that is valid against the class contract. Without a request file, the run MUST start with no file requests.
  Without a runtime file, the runtime defaults MUST be used.
- **FR-003**: Invalid inputs MUST be reported with every problem the existing loaders report, before any run is
  shown.
- **FR-004**: The window MUST drive the simulation only through the engine's public interface (advance, picture of
  the state, manual request, reset, save outputs). It MUST NOT compute any movement, assignment, boarding or metric
  itself.

**Building view (item 8)**

- **FR-005**: The window MUST draw every floor of the building in order, labelled with its number, and one shaft per
  elevator in configuration order, labelled with the elevator id.
- **FR-006**: Each car MUST be drawn at its exact fractional position as reported by the engine, refreshed often
  enough that motion looks continuous (see SC-002).
- **FR-007**: Each car MUST show its door state, its direction, its riders as a count against its person limit, and
  its load against its weight limit.
- **FR-008**: Floors that an elevator does not serve MUST be marked as not served in that elevator's shaft.
- **FR-009**: Each floor with waiting passengers MUST show their number and, for each, the assigned car (for example
  as a marker in that car's colour or with its id).
- **FR-010**: The view MUST fit the window height for buildings of up to 30 floors and redraw when the window is
  resized.

**Pace control (item 8)**

- **FR-011**: The window MUST offer Start, Pause/Resume, Faster and Slower. A new run starts paused at time 0.
- **FR-012**: The starting speed MUST be `gui.speed_factor` from the runtime configuration. Faster doubles and Slower
  halves the speed, kept within ×1/8 and ×64; the current speed MUST be shown.
- **FR-013**: While paused, simulated time MUST NOT advance. While running, the simulated time added per frame MUST
  equal the real time elapsed since the previous frame multiplied by the current speed.

**Live figures (item 8)**

- **FR-014**: The panel MUST show the simulated time, the numbers of passengers waiting, riding and delivered, the
  number of failed boarding attempts, the number of file requests still to come, and the average waiting time so far
  (shown as "no value yet" before the first pickup), all as reported by the engine.
- **FR-015**: The panel MUST list every passenger now waiting or riding with request id, source, destination,
  assigned car and state (waiting or riding), refreshed with the view.
- **FR-016**: The panel MUST name the allocation method in use and say when the run is finished. A finished run is
  not advanced further, so the timer stands still, until a manual passenger makes it unfinished again.

**Manual passengers (item 8)**

- **FR-017**: The user MUST be able to pick a source and a destination among the building's floors and submit a
  passenger, while running, paused or finished.
- **FR-018**: An accepted passenger MUST appear at once with the id the engine gave it (`M1`, `M2`, …), and the id
  MUST be shown to the user.
- **FR-019**: A refused passenger MUST be reported with the engine's reasons; nothing else may change.

**Elevators and reset (item 8)**

- **FR-020**: Add elevator MUST append a copy of the last car with a new unique id of the form `E<n>` (the smallest
  `n` not used by any car) and restart the run. Remove elevator MUST remove the last car and restart the run. A
  restarted run is paused at time 0, as in FR-024.
- **FR-021**: The number of cars MUST stay between 1 and 8; the control that would leave this range MUST be
  unavailable.
- **FR-022**: When the run has started, adding or removing a car MUST ask for confirmation first.
- **FR-023**: A change the engine refuses (for example a request no remaining car can serve) MUST be reported with
  the reason, and the previous run and list of cars MUST be kept.
- **FR-024**: Reset MUST restart the run at time 0 with the current list of cars, the same file requests and the same
  runtime settings, paused.
- **FR-025**: The elevator list changed in the window MUST NOT be written back to any `config.json`; the changed
  building lives only in the window's run.

**Saving and errors (items 8, 10)**

- **FR-026**: Save results MUST write `output.csv`, `failed_requests.csv` and `metrics.json` of the run so far to a
  folder the user picks, through the engine, and report the folder or the error.
- **FR-027**: If the engine reports a dispatcher error, the window MUST stop advancing, show the error, and allow only
  Reset and Save results until reset.
- **FR-028**: Every error shown to the user MUST be readable text (what went wrong and, where possible, what to do),
  never a raw program trace.

**Testability (item 9)**

- **FR-029**: The logic behind every control (pace, speed limits, manual passenger, add/remove/reset, saving, error
  handling) and the mapping from the engine's state to what is drawn MUST be testable automatically without opening a
  window, using a stand-in engine that follows the same public interface.

### Key Entities

- **Run**: the engine of the current building, request list and runtime settings, plus the window's own view state:
  running or paused, current speed, last error.
- **Picture of the state**: what the engine reports at one moment: time, each car (position, last floor passed,
  direction, door state, riders, load, planned stops), the passengers waiting at each floor, live figures, requests
  still to come, finished or not. The window draws only from it.
- **Car list**: the elevators of the current run in order; changed only by Add/Remove, which restart the run.
- **Manual passenger**: a passenger added from the panel, identified by `M<n>`, served like a file request.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For every frame drawn, the cars, door states, waiting counts per floor, riders per car and live figures
  shown equal the engine's report at that frame's simulated time (checked automatically on recorded runs).
- **SC-002**: On the example building and on the 3-car demonstration building, the view refreshes at least 25 times
  per second at every speed setting on the development machine.
- **SC-003**: A run played in the window with pauses and speed changes, and saved when finished, gives an
  `output.csv` byte-identical to the headless run of the same inputs, for every allocation method.
- **SC-004**: A manual passenger appears in the view within one frame of being submitted, and a refused one shows
  its reason within one frame.
- **SC-005**: A first-time user can, without instructions beyond the control labels, start a run, pause it, change
  the speed, add a passenger and add an elevator within 2 minutes.
- **SC-006**: Every control's logic is covered by automatic tests that run without a display, and the new code meets
  the project's 80% line coverage target.

## Assumptions

- The window uses the engine of feature 003 exactly as documented in
  [engine-api.md](../003-simulation-engine/contracts/engine-api.md). If a needed capability is missing there, work
  stops and the question goes to the partner, because that interface is shared (constitution, Governance).
- The class contract and `config.json` are not changed. The only GUI setting in `runtime_config.json` is the existing
  `gui.speed_factor`; the speed limits (×1/8 to ×64), the car limit of 8 and the demonstration building are fixed in
  this feature, so the runtime configuration structure (a shared interface) stays as it is.
- "Default 3 elevators" (spec-source §4) is met by a committed, contract-valid 3-elevator demonstration
  configuration, used when no configuration path is given.
- The allocation method is the one named in `runtime_config.json`; choosing it from the window is out of scope.
- The window runs on the development machine (Windows) with a single main thread, so the engine needs no locking.
- An added car copies the last car's parameters and served floors because that keeps the building valid (its
  starting floor is one of its own floors) without asking the user for a dozen parameters during a demo.
- Out of scope: editing car parameters, editing or generating request files (feature 002), charts and algorithm
  comparisons (item 12, headless), and the ESP32 firmware (feature for item 11).
- This branch is based on `004-dispatchers` (which contains feature 003's engine), so the window can be run against
  the real engine and dispatchers; it is reviewed against that base until 003 and 004 are merged.
