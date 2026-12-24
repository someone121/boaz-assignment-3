# Feature Specification: ESP32 Status in the Simulation Window

**Feature Branch**: `009-esp32-status`

**Created**: 2026-12-23

**Status**: Approved by the user on 2026-12-23

**Assignment items**: 11 (the ESP32 answers the simulator's requests); 8 (the window); 9 for its tests

**Input**: With the Remote method, the window looks the same whether the board answers or the computer answers in
its place. Show in the window whether the board is connected and how many calls it answered.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See that the board decides (Priority: P1)

Someone presenting the project chooses Remote and shows the audience, in the window itself, that the board is
connected and that the answers come from it.

**Why this priority**: item 11 cannot be shown convincingly without it; today the proof is only in the board's log.

**Independent Test**: choose Remote with a board (or a stand-in for one), add passengers, and read the status.

**Acceptance Scenarios**:

1. **Given** Remote and a reachable board, **When** no call was made yet, **Then** the status says connected, no calls yet.
2. **Given** a connected board, **When** it answers every call, **Then** the status shows connected and the number of answers.
3. **Given** Remote and no reachable board, **When** the run opens or plays, **Then** the status says the board is not
   connected and that the computer decides, in the warning colour.
4. **Given** a board that stops answering or disconnects during a run, **When** the computer answers a call in its
   place, **Then** the status says so in the warning colour and shows how many of the calls the board answered.
5. **Given** any other method, **When** the window is drawn, **Then** there is no board status.

### Edge Cases

- **Board answers again** after missing a call: the status returns to connected and still shows the missed calls.
- **Reset, elevator change, new request file or method change**: the counts start again from zero.
- **Board switched on after Remote was chosen**: the status stays "not connected" until Reset, which tries again
  (existing behaviour of the link).
- **Board switched off between calls**: this is only noticed at the next call.

## Requirements *(mandatory)*

- **FR-001**: With Remote, the window MUST show whether the board is connected, without any user action (item 11).
- **FR-002**: The status MUST show how many calls of the current run the board answered, and out of how many when it
  did not answer all of them (item 11).
- **FR-003**: When the most recent calls were answered by the computer, the status MUST say so in words and in the
  warning colour, never by colour alone (items 8, 11).
- **FR-004**: The counts MUST start from zero whenever the run restarts (item 8).
- **FR-005**: With any other method the status MUST NOT be shown and the panel MUST look as before (item 8).
- **FR-006**: The simulation, its answers, the output files and the messages to the board MUST NOT change (items 10, 11).

## Success Criteria *(mandatory)*

- **SC-001**: A viewer can tell from the window alone whether the board or the computer answered the latest call.
- **SC-002**: The shown counts equal the calls the board answered and the calls made in the run.
- **SC-003**: All controls and at least five request rows stay visible at the window's starting size.

## Assumptions

- The status is shown only in the window; the command line and the output files are unchanged.
- Reconnecting during a run stays out of scope; Reset does it.
