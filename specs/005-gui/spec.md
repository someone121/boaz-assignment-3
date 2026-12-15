# Feature Specification: Live Simulation Window (GUI)

**Feature Branch**: `005-gui`

**Created**: 2026-12-13

**Status**: Draft (clarified 2026-12-13)

**Input**: User description: "005-gui"

**Assignment items**: **8** (a visual simulation that shares the engine with headless mode, with a control panel),
**10** (the window can save the run's output files in the class format) and **12** (the window switches the
allocation method on the same building and requests, a live comparison of the algorithms).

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

**Ownership**: spec-source.md §8 lists the GUI under Track A. By agreement with the partner it moved to Track B (see
feature 003's spec, "Feature 005 (GUI, built in parallel by the partner)", and its handoff note); this is a known,
approved deviation from spec-source.md.

## Clarifications

### Session 2026-12-13

- Q: Which building does the window open when no configuration is given? → A: A committed, contract-valid 3-car
  demonstration building. `contracts/example.config.json` (and any valid `config.json`) must also open normally when
  given with `--config`.
- Q: What does a newly added car look like, and can its floors be changed? → A: It copies the FIRST car's settings
  (in the example building the last car serves only 0 and 10–20), gets the smallest free `E<n>` id, and the building
  keeps 1 to 8 cars. An add/edit dialog lets the user change a car's served floors; the result is checked with
  feature 001's configuration rules before the run restarts.
- Q: What are the speed controls? → A: ×1/8 to ×64 by doubling and halving, starting from `gui.speed_factor`. No new
  `runtime_config.json` fields.
- Q: Can the user choose the allocation method in the window? → A: Yes (P2). A selector offers FCFS, SCAN,
  CostInsertion and Remote; changing it rebuilds the engine and restarts from time 0, asking first if the run has
  started. The window shows the running method. This is the live comparison for item 12.
- Q: Which other user-visible features are required? → A: A car inspector on click; clicking a floor starts a manual
  request from that floor; planned stops marked on each shaft; a capacity bar per car (persons and weight); loading a
  `requests.csv` from the window (restarts the run); a dark theme with clear contrast; every engine error is shown in
  the window and never closes it, and once the engine has failed only Reset is offered.
- Q: The GUI is listed under Track A in spec-source.md; who owns it? → A: Track B, by agreement with the partner
  (feature 003's spec and handoff); recorded under Context as an approved deviation.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Watch a run live (Priority: P1)

The user opens the window with a building and a list of requests. They see every floor of the building, one shaft
per elevator, and each car at its starting floor. When the run starts, the cars move between floors, speeding up and
slowing down, and stop with their doors opening and closing. Passengers appear at their floor when they call, wait
there, get into the car assigned to them, ride, and leave at their destination.

**Why this priority**: this is the heart of item 8. Without it there is no GUI; every other story adds controls to
this view.

**Independent Test**: open the window on the example building with a short request list and let it play. Check that
the cars, doors, planned stops, waiting passengers and riders shown always match what the engine reports at that
moment, and that the run ends with everyone delivered.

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
5. **Given** a car with riders, **When** the window draws that car, **Then** it shows its direction and a capacity bar
   with persons against `max_persons` and load against `max_weight_kg`.
6. **Given** a car with planned stops, **When** the window draws its shaft, **Then** each planned stop is marked on
   that shaft, and the marks change as the engine's plan changes.
7. **Given** an elevator that serves only some floors, **When** the window draws its shaft, **Then** the floors it
   does not stop at are visibly marked as not served.
8. **Given** a run in which every passenger has been delivered and every car is idle, **When** the window shows it,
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
4. **Given** the same building, requests and runtime settings with a local method (FCFS, SCAN or CostInsertion),
   **When** a run is played in the window with any mix of pauses and speed changes, **Then** the finished run's
   results are identical to the headless run of the same inputs. (With Remote, the answers depend on the ESP32 link
   and its timeouts, so two runs need not match.)

---

### User Story 3 - Follow the numbers live and inspect a car (Priority: P2)

While the run plays, the user sees a timer, the passengers waiting and riding, how many were delivered, and the
average waiting time so far, plus a list of the requests currently in progress. Clicking a car opens an inspector
with everything about that car.

**Why this priority**: item 8 lists the live request list, the passenger counts, the timer and the live average
waiting time. They also make the demo meaningful: they show the effect of the allocation method.

**Independent Test**: play a run and check every number in the panel and in the inspector against the engine's
figures at the same moment.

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
4. **Given** the panel, **When** the run is shown, **Then** it names the allocation method in use (for example
   "CostInsertion").
5. **Given** a running or paused run, **When** the user clicks a car, **Then** an inspector shows that car's id,
   current floor, direction, door state, load, planned stops in serving order, and each rider with request id,
   source, destination and weight; it keeps updating while the run plays, until closed or another car is clicked.

---

### User Story 4 - Add a passenger by hand (Priority: P2)

During a demo the user adds a passenger, either by picking a source and a destination in the panel or by clicking a
floor and choosing a destination. The new passenger appears at once at the source floor, is assigned to a car, and
is served like everyone else.

**Why this priority**: item 8 asks for adding a request by hand during a demonstration; it is the way to show the
allocation method reacting live.

**Independent Test**: during a run, click floor 3 and choose floor 9; check that the passenger appears at floor 3
with id `M1`, a car is assigned, and they are delivered to floor 9. Then try floor 3 to floor 3 and check it is
refused.

**Acceptance Scenarios**:

1. **Given** a running or paused run, **When** the user picks a source and a destination floor in the panel and
   submits, **Then** a passenger with the next manual id (`M1`, `M2`, …) appears at the source floor at the current
   simulated time, with their assigned car, and the user sees the new id.
2. **Given** a running or paused run, **When** the user clicks a floor, **Then** a manual request starts with that
   floor as the source; once the user chooses a destination and confirms, it behaves exactly as in scenario 1 (same
   ids, same refusal reasons).
3. **Given** the floor pickers, **When** the user opens them, **Then** they offer only the floors of the building.
4. **Given** a request with the same source and destination, or between two floors that no elevator serves together,
   or a passenger too heavy for every car that serves both floors, **When** the user submits it, **Then** it is
   refused with the engine's readable reason, and nothing else changes.
5. **Given** a finished run, **When** the user adds a passenger, **Then** the run is no longer finished, plays on
   (if not paused) until that passenger is delivered, and the timer runs again.

---

### User Story 5 - Compare the allocation methods live (Priority: P2)

The user picks another allocation method (FCFS, SCAN, CostInsertion or Remote) and replays the same building and
requests from time 0, to show how the waiting times change.

**Why this priority**: it turns the window into a live comparison of the algorithms for item 12 and makes the main
algorithm's advantage visible during the demo.

**Independent Test**: play part of a run with FCFS, switch to CostInsertion, confirm, and check that the run restarts
at time 0 with the same building and requests and that the panel names CostInsertion; let both finish and compare
the average waiting time.

**Acceptance Scenarios**:

1. **Given** the window, **When** the user opens the method selector, **Then** it offers FCFS, SCAN, CostInsertion
   and Remote, with the method in use selected.
2. **Given** a run that has not started (time 0), **When** the user picks another method, **Then** the run is rebuilt
   with that method, the same current car list, file requests and runtime settings, and stays paused at time 0.
3. **Given** a run that has started, **When** the user picks another method, **Then** the window first asks for
   confirmation that the run will restart; if the user cancels, the method and the run are kept unchanged.
4. **Given** Remote is picked and the ESP32 does not answer, **When** the run plays, **Then** it still runs correctly
   with the local fallback answers (feature 004), and the panel still names Remote as the method in use.
5. **Given** the same building, requests and a local method (FCFS, SCAN or CostInsertion), **When** a run is played
   in the window and finished, **Then** its results are identical to the headless run with that method (Remote is
   excluded: its answers depend on the ESP32 link).

---

### User Story 6 - Change the elevators (Priority: P3)

Before a run, or by restarting one, the user adds or removes elevators, or changes the floors a car serves, to show
how the building changes the waiting times. The run starts again from time 0 with the new list of elevators and the
same requests.

**Why this priority**: item 8 asks for adding and removing elevators, but only before a run or with a reset; it is
the least used control in a demo.

**Independent Test**: open the window on a 3-car building, remove one car, check that the run restarts at time 0
with 2 shafts; add a car, check that it copies the first car and has a new unique id; edit its floors to an invalid
set and check that the change is refused with the rule broken.

**Acceptance Scenarios**:

1. **Given** the window, **When** the user presses Add elevator, **Then** the add/edit dialog opens with a copy of
   the FIRST car's settings and served floors and a new id not used by any other car (the smallest free `E<n>`, for
   example `E4`); when the user confirms, the car is added at the end of the list and the run restarts from time 0.
2. **Given** a car shown in the inspector, **When** the user presses Edit elevator, **Then** the add/edit dialog opens
   with that car's served floors, and confirming a change restarts the run from time 0 with the changed car. Edit
   elevator is unavailable while no car is inspected.
3. **Given** the add/edit dialog, **When** the user confirms a served-floor set that breaks feature 001's
   configuration rules (for example floors outside the building, or a starting floor the car would no longer serve),
   **Then** the dialog shows each broken rule, nothing is changed, and the run is not restarted.
4. **Given** a building with more than one car, **When** the user presses Remove elevator, **Then** the last car in
   the list is removed and the run restarts from time 0.
5. **Given** a run that has started (time above 0), **When** the user adds, edits or removes a car, **Then** the
   window first asks for confirmation that the run will restart; if the user cancels, nothing changes.
6. **Given** a change that would leave some file request without any elevator that stops at both its floors,
   **When** the user confirms it, **Then** the change is refused with the reason, and the current run and list of
   cars are kept unchanged.
7. **Given** a building with one car (or with the maximum of 8), **When** the window shows the controls, **Then**
   Remove elevator (or Add elevator) is unavailable.
8. **Given** any moment, **When** the user presses Reset, **Then** the run restarts from time 0 with the current list
   of cars, method and requests, and manual ids start again at `M1`.

---

### User Story 7 - Load requests and save results (Priority: P3)

The user loads another `requests.csv` from the window to replay a different traffic profile, and saves the output
files of the run so far, to analyse them later or compare them with a headless run.

**Why this priority**: item 10 requires the simulator's output in the class format; the headless command already
writes it, so loading and saving from the window are conveniences for demos.

**Independent Test**: load a request file from the window and check that the run restarts at time 0 with it; play
the run to the end, save the results to a folder, and compare `output.csv` with the headless output of the same
inputs.

**Acceptance Scenarios**:

1. **Given** the window, **When** the user loads a valid `requests.csv`, **Then** the run restarts from time 0 with
   those requests and the current car list and method (asking first if the run has started).
2. **Given** an invalid request file, or one with a request no current car can serve, **When** the user loads it,
   **Then** every problem is shown, and the current run and requests are kept unchanged.
3. **Given** a run at any moment, **When** the user chooses Save results and picks a folder, **Then** `output.csv`,
   `failed_requests.csv` and `metrics.json` are written there, and the window says where.
4. **Given** a finished run without manual passengers, **When** it is saved, **Then** `output.csv` is byte-identical
   to the headless run of the same inputs.
5. **Given** the files cannot be written (for example a read-only folder), **When** the user saves, **Then** the
   window shows the reason, no partial files are left, and the run is not affected.

---

### Edge Cases

- **Invalid input files at start**: an invalid `config.json`, `requests.csv` or `runtime_config.json` given at launch
  is reported with every problem the loaders find, and no window is opened (the command ends with an error status).
  Once the window is open, no error closes it.
- **No request file**: the window opens with an empty building, ready for passengers added by hand or a request file
  loaded from the window.
- **No configuration given**: the window opens the committed 3-car demonstration building (item 8's default of
  3 elevators).
- **Engine failure**: if the dispatcher answers with an elevator that breaks the contract's rule 8, the engine fails;
  the window shows the error, stops advancing, and offers only Reset until the user resets.
- **Slow external dispatcher**: with Remote, one assignment may take up to its timeout; the picture may pause for that
  moment, but no simulated time is lost and the run stays correct.
- **Tall buildings**: a building of up to 30 floors fits the window height without scrolling; floor labels stay
  readable.
- **Crowded floors and cars**: when more passengers wait at a floor (or ride a car) than fit in the drawing, the
  window shows the exact number instead of drawing every one.
- **Very high speed**: at ×64 a frame covers many seconds of simulated time; the picture shows the state at the end
  of each frame, and nothing is skipped in the results.
- **Inspected car removed**: if the inspected car is removed or the run is rebuilt, the inspector closes.
- **Clicking a floor while the engine has failed**: no manual request starts; only Reset is offered.
- **Window closed during a run**: the window closes at once; nothing is saved unless the user saved before.
- **Resizing**: when the window is resized, the building is redrawn to fit.

## Requirements *(mandatory)*

### Functional Requirements

**Opening a run (item 8)**

- **FR-001**: A single command MUST open the window. It accepts, all optional: the path of `config.json`
  (`--config`), the path of `requests.csv`, and the path of `runtime_config.json`. Any configuration valid against
  the class contract, including `contracts/example.config.json`, MUST open normally.
- **FR-002**: Without a configuration path, the window MUST use a committed 3-car demonstration configuration that
  is valid against the class contract. Without a request file, the run MUST start with no file requests. Without a
  runtime file, the runtime defaults MUST be used.
- **FR-003**: Invalid inputs given at launch MUST be reported with every problem the existing loaders report, before
  any run is shown, and the command MUST end with an error status.
- **FR-004**: The window MUST drive the simulation only through the engine's public interface (load, advance, picture
  of the state, manual request, reset, save outputs). It MUST NOT compute any movement, assignment, boarding or
  metric itself.

**Building view (item 8)**

- **FR-005**: The window MUST draw every floor of the building in order, labelled with its number, and one shaft per
  elevator in configuration order, labelled with the elevator id.
- **FR-006**: Each car MUST be drawn at its exact fractional position as reported by the engine, refreshed often
  enough that motion looks continuous (see SC-002).
- **FR-007**: Each car MUST show its door state, its direction, and a capacity bar with persons against
  `max_persons` and load against `max_weight_kg`.
- **FR-008**: Floors that an elevator does not serve MUST be marked as not served in that elevator's shaft.
- **FR-009**: Each car's planned stops MUST be marked on its shaft, following the engine's plan at every frame.
- **FR-010**: Each floor with waiting passengers MUST show their number and, for each, the assigned car (for example
  as a marker in that car's colour or with its id).
- **FR-011**: The view MUST fit the window height for buildings of up to 30 floors and redraw when the window is
  resized.
- **FR-012**: The window MUST use a dark theme in which all text and the markers needed to read the state have clear
  contrast against their background (see SC-007).

**Pace control (item 8)**

- **FR-013**: The window MUST offer Start, Pause/Resume, Faster and Slower. A new or restarted run starts paused at
  time 0.
- **FR-014**: The starting speed MUST be `gui.speed_factor` from the runtime configuration. Faster doubles and Slower
  halves the speed, kept within ×1/8 and ×64; the current speed MUST be shown. No new runtime settings are added.
- **FR-015**: While paused, simulated time MUST NOT advance. While running, the simulated time added per frame MUST
  equal the real time elapsed since the previous frame multiplied by the current speed.

**Live figures and inspector (item 8)**

- **FR-016**: The panel MUST show the simulated time, the numbers of passengers waiting, riding and delivered, the
  number of failed boarding attempts, the number of file requests still to come, and the average waiting time so far
  (shown as "no value yet" before the first pickup), all as reported by the engine.
- **FR-017**: The panel MUST list every passenger now waiting or riding with request id, source, destination,
  assigned car and state (waiting or riding), refreshed with the view.
- **FR-018**: The panel MUST name the allocation method in use and say when the run is finished. A finished run is
  not advanced further, so the timer stands still, until a manual passenger makes it unfinished again.
- **FR-019**: Clicking a car MUST open an inspector with the car's id, current floor, direction, door state, load,
  planned stops in serving order, and each rider's request id, source, destination and weight, refreshed with the
  view. The inspector MUST close when its car no longer exists.

**Manual passengers (item 8)**

- **FR-020**: The user MUST be able to submit a passenger, while running, paused or finished, either by picking a
  source and a destination among the building's floors in the panel, or by clicking a floor (the source) and choosing
  a destination.
- **FR-021**: An accepted passenger MUST appear at once with the id the engine gave it (`M1`, `M2`, …), and the id
  MUST be shown to the user.
- **FR-022**: A refused passenger MUST be reported with the engine's reasons; nothing else may change.

**Allocation method (items 8, 12)**

- **FR-023**: A selector MUST offer FCFS, SCAN, CostInsertion and Remote, with the method in use selected. The
  starting method is the one named in `runtime_config.json`.
- **FR-024**: Choosing another method MUST rebuild the engine with that method, the current car list, the current
  file requests and the runtime settings, and restart the run paused at time 0. Remote uses the ESP32 settings and
  fallback from the runtime configuration (feature 004).
- **FR-025**: If the run has started, changing the method MUST ask for confirmation first; on cancel, the method and
  the run MUST stay unchanged.

**Elevators and reset (item 8)**

- **FR-026**: Add elevator MUST open the add/edit dialog with a copy of the FIRST car (all its settings and served
  floors) and a new unique id of the form `E<n>` (the smallest `n` not used by any car); confirming appends it to the
  end of the list. Remove elevator MUST remove the last car. Both restart the run paused at time 0.
- **FR-027**: The add/edit dialog MUST let the user change a car's served floors (for a new car, or for an existing
  car chosen for editing). The changed building MUST be checked with feature 001's configuration rules (the class
  schema and the semantic rules) before the run restarts; every broken rule MUST be shown and nothing changed.
- **FR-028**: The number of cars MUST stay between 1 and 8; the control that would leave this range MUST be
  unavailable.
- **FR-029**: When the run has started, adding, editing or removing a car MUST ask for confirmation first.
- **FR-030**: A change the engine refuses (for example a file request no remaining car can serve) MUST be reported
  with the reason, and the previous run and list of cars MUST be kept.
- **FR-031**: Reset MUST restart the run at time 0 with the current list of cars, method, file requests and runtime
  settings, paused.
- **FR-032**: A building changed in the window MUST NOT be written back to the user's `config.json` or to any other
  file the user keeps; it lives only in the window's run. A temporary copy used to rebuild the run is validated first
  and deleted after use.

**Requests, saving and errors (items 8, 10)**

- **FR-033**: The user MUST be able to load a `requests.csv` from the window. A valid file restarts the run at time 0
  with the current cars and method (asking first if the run has started); an invalid file, or one with a request no
  current car can serve, MUST be reported with every problem and leave the current run unchanged.
- **FR-034**: Save results MUST write `output.csv`, `failed_requests.csv` and `metrics.json` of the run so far to a
  folder the user picks, through the engine, and report the folder or the error.
- **FR-035**: Every error the engine or the loaders report while the window is open MUST be shown in the window as
  readable text (what went wrong and, where possible, what to do), never a raw program trace, and MUST NOT close the
  window.
- **FR-036**: Once the engine has failed (a dispatcher answer broke rule 8), the window MUST stop advancing and offer
  only Reset until the user resets; every other control is unavailable.

**Testability (item 9)**

- **FR-037**: The logic behind every control (pace, speed limits, manual passengers, method choice, add/edit/remove,
  reset, loading, saving, error handling, inspector) and the mapping from the engine's state to what is drawn MUST be
  testable automatically without opening a window, using a stand-in engine that follows the same public interface.

### Key Entities

- **Run**: the engine of the current building, request list, method and runtime settings, plus the window's own view
  state: running or paused, current speed, inspected car, last error, failed or not.
- **Picture of the state**: what the engine reports at one moment: time, each car (position, last floor passed,
  direction, door state, riders, load, planned stops), the passengers waiting at each floor, live figures, requests
  still to come, finished or not. The window draws only from it.
- **Car list**: the elevators of the current run in order; changed only by Add, Edit and Remove, which restart the
  run after the building passes feature 001's rules.
- **Method**: the allocation method of the run (FCFS, SCAN, CostInsertion or Remote); changing it rebuilds the run.
- **Manual passenger**: a passenger added from the panel or by clicking a floor, identified by `M<n>`, served like a
  file request.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For every frame drawn, the cars, door states, planned stops, waiting counts per floor, riders per car,
  capacity bars, inspector contents and live figures shown equal the engine's report at that frame's simulated time
  (checked automatically on recorded runs).
- **SC-002**: On the example building and on the 3-car demonstration building, the view refreshes at least 25 times
  per second at every speed setting on the development machine.
- **SC-003**: A run played in the window with pauses and speed changes, and saved when finished, gives an
  `output.csv` byte-identical to the headless run of the same inputs, for each of FCFS, SCAN and CostInsertion.
- **SC-004**: A manual passenger appears in the view within one frame of being submitted, and a refused one shows its
  reason within one frame.
- **SC-005**: A first-time user can, without instructions beyond the control labels, start a run, pause it, change
  the speed, add a passenger by clicking a floor, switch the method and add an elevator within 3 minutes.
- **SC-006**: Every control's logic is covered by automatic tests that run without a display, and the new code meets
  the project's 80% line coverage target.
- **SC-007**: Every text and state marker in the window has a contrast ratio of at least 4.5:1 against its
  background.
- **SC-008**: No error raised while the window is open closes it: every engine and loader error path is covered by a
  test that checks the message is shown and the window's run continues (or, after an engine failure, only Reset is
  offered).

## Assumptions

- The window uses the engine of feature 003 exactly as documented in
  [engine-api.md](../003-simulation-engine/contracts/engine-api.md), and the dispatcher registry of features 003 and
  004. If a needed capability is missing there, work stops and the question goes to the partner, because that
  interface is shared (constitution, Governance).
- The class contract and `config.json` are not changed. The only GUI setting in `runtime_config.json` is the existing
  `gui.speed_factor`; the speed limits (×1/8 to ×64), the car limit of 8 and the demonstration building are fixed in
  this feature, so the runtime configuration structure (a shared interface) stays as it is.
- "Default 3 elevators" (spec-source §4) is met by a committed, contract-valid 3-car demonstration configuration,
  used when no configuration path is given.
- A new car copies the first car because the first car is the most general one in typical buildings (in the example
  building it serves every floor, while the last serves only 0 and 10–20).
- The add/edit dialog changes served floors only; other car parameters (speed, capacity, door and boarding times)
  stay those of the copied or edited car.
- The window runs on the development machine (Windows) with a single main thread, so the engine needs no locking.
- Engineering rules for the plan (not requirements of this spec): a display-free view model that turns each picture
  of the state into what is drawn; a frame loop that advances by measured real time times the speed; parts of the
  drawing that never change during a run (floors, shafts, labels) drawn once per run.
- Out of scope: editing car parameters other than served floors, generating request files (feature 002), charts and
  offline algorithm comparisons (item 12, headless), and the ESP32 firmware (item 11).
- This branch is based on `004-dispatchers` (which contains feature 003's engine), so the window can be run against
  the real engine and dispatchers; it is reviewed against that base until 003 and 004 are merged.
