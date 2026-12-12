# Specification Quality Checklist: Dispatchers (FCFS, SCAN, CostInsertion, RemoteDispatcher)

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-12-06
**Feature**: [spec.md](../spec.md)

## Content Quality

- [x] No implementation details (languages, frameworks, APIs)
- [x] Focused on user value and business needs
- [x] Written for non-technical stakeholders
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [x] Success criteria are technology-agnostic (no implementation details)
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified
- [x] Scope is clearly bounded
- [x] Dependencies and assumptions identified

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria
- [x] User scenarios cover primary flows
- [x] Feature meets measurable outcomes defined in Success Criteria
- [x] No implementation details leak into specification

## Notes

- **Resolved (2026-12-06)**: FR-019 now has an optional keyword `create_dispatcher(..., *, esp32=None)`. If the name is `Remote`
  and `esp32` is missing, it raises an error. This is a **shared-interface change that needs partner approval**. It has two
  003 touch points: dispatch-api.md (the signature) and the engine/CLI call (which must pass `runtime.esp32`). This
  feature does not edit them.
- **Accepted exception, implementation details**: this is a library feature whose "users" are the engine and the firmware
  feature. The spec therefore names the shared interface it must keep (`configure`/`assign`, the registry, `travel_time`)
  and the contract messages, which is the same convention as specs 001 and 003. Arithmetic and ordering rules (FR-020)
  are behaviour required for ESP32 parity, not design choices.
- **Exception, SC-004**: SC-004 and SC-005 refer to the engine (feature 003) as the reference to compare with. That
  is intended: parity with the engine's sweep is the measurable outcome.
- **Settled in `/speckit-clarify`**: the drop rule (FR-016) keeps the destination-leaves-queue rule and adds a persons
  cap (riding passengers beyond the state's `persons` are dropped, earliest assigned first), plus the hard cap of 64
  remembered passengers per elevator. The remaining "ghost" imprecision affects only the cost estimate, never
  eligibility (spec Clarifications and Assumptions).
