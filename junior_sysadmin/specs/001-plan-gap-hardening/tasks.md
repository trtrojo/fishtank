# Tasks: Plan Gap Hardening

**Input**: Design documents from `/specs/001-plan-gap-hardening/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/plan-update-contract.md, quickstart.md

**Tests**: Required as documentation validation tasks. Each story starts with checklist or traceability tasks that define the expected review evidence before `PLAN.md` is updated.

**Organization**: Tasks are grouped by user story to keep each plan-hardening area independently reviewable.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to
- Include exact file paths in descriptions

## Phase 1: Setup (Shared Documentation Context)

**Purpose**: Establish the working notes and validation checklist used by all plan-hardening tasks.

- [X] T001 Review feature requirements in specs/001-plan-gap-hardening/spec.md and capture implementation notes in specs/001-plan-gap-hardening/implementation-notes.md
- [X] T002 Review required plan coverage in specs/001-plan-gap-hardening/contracts/plan-update-contract.md and record traceability headings in specs/001-plan-gap-hardening/implementation-notes.md
- [X] T003 [P] Review planning entities in specs/001-plan-gap-hardening/data-model.md and list required PLAN.md entities in specs/001-plan-gap-hardening/implementation-notes.md
- [X] T004 [P] Review validation flow in specs/001-plan-gap-hardening/quickstart.md and create specs/001-plan-gap-hardening/checklists/plan-hardening.md with unchecked validation items

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Add shared structure in `PLAN.md` that all user-story sections can reference.

**CRITICAL**: No user story work should begin until this phase is complete.

- [X] T005 Add a "Plan Hardening Scope" section to PLAN.md preserving v1 boundaries and naming the points/potentials being handled
- [X] T006 Add a shared "Failure Taxonomy" section to PLAN.md defining blocked, retryable, recoverable, terminal, unknown, and cleanup-needed outcomes
- [X] T007 Add a shared "Operator Recovery Actions" section to PLAN.md defining retry, inspect, clean up, restore, leave unchanged, and explicit delete actions
- [X] T008 Update specs/001-plan-gap-hardening/checklists/plan-hardening.md with traceability rows for FR-001 through FR-015 from specs/001-plan-gap-hardening/contracts/plan-update-contract.md

**Checkpoint**: PLAN.md has common language for failure states and recovery actions.

---

## Phase 3: User Story 1 - Define Safe Operational Lifecycles (Priority: P1) MVP

**Goal**: Every stateful resource in PLAN.md has explicit states, transitions, blocked operations, retry paths, and restart reconciliation behavior.

**Independent Test**: A reviewer can trace every start, stop, finalize, deploy, destroy, snapshot, restore, import, and first-boot operation to a named lifecycle transition in PLAN.md.

### Tests for User Story 1

- [X] T009 [US1] Add lifecycle validation checks for resources, states, transitions, blocked operations, and restart reconciliation to specs/001-plan-gap-hardening/checklists/plan-hardening.md
- [X] T010 [US1] Add US1 traceability notes mapping FR-001 and FR-002 to planned PLAN.md sections in specs/001-plan-gap-hardening/implementation-notes.md

### Implementation for User Story 1

- [X] T011 [US1] Add lifecycle state tables for projects, golden profiles, and profile builds to PLAN.md
- [X] T012 [US1] Add lifecycle state tables for cattle batches, cattle VMs, and first-boot identity media to PLAN.md
- [X] T013 [US1] Add lifecycle state tables for management VMs, management VM snapshots, runtime sessions, and console sessions to PLAN.md
- [X] T014 [US1] Add restart reconciliation rules for running, stopped, failed, unknown, stale PID, and stale QMP states to PLAN.md
- [X] T015 [US1] Mark lifecycle validation items complete or note gaps in specs/001-plan-gap-hardening/checklists/plan-hardening.md

**Checkpoint**: Lifecycle behavior is fully reviewable without code-level assumptions.

---

## Phase 4: User Story 2 - Specify Artifact Failure Recovery (Priority: P1)

**Goal**: Disk and artifact operations define preflight checks, atomicity boundaries, rollback behavior, cleanup behavior, and operator-visible recovery.

**Independent Test**: A reviewer can trace a partial failure in cattle deployment, golden finalization, or snapshot restore and identify records, files, events, cleanup, and next action.

### Tests for User Story 2

- [X] T016 [US2] Add artifact failure recovery validation checks for preflight, rollback, cleanup, and operator next actions to specs/001-plan-gap-hardening/checklists/plan-hardening.md
- [X] T017 [US2] Add US2 traceability notes mapping FR-003, FR-004, and FR-005 to planned PLAN.md sections in specs/001-plan-gap-hardening/implementation-notes.md

### Implementation for User Story 2

- [X] T018 [US2] Add preflight requirements for free space, path validation, lock state, runtime state, and dependency checks to PLAN.md
- [X] T019 [US2] Add failure recovery rules for golden finalization and identity media generation to PLAN.md
- [X] T020 [US2] Add partial deployment and cleanup rules for cattle preview, cattle deploy, cattle destroy, and generated overlays to PLAN.md
- [X] T021 [US2] Add failure recovery rules for management VM disk import, snapshot create, snapshot restore, snapshot delete, and disk delete to PLAN.md
- [X] T022 [US2] Mark artifact recovery validation items complete or note gaps in specs/001-plan-gap-hardening/checklists/plan-hardening.md

**Checkpoint**: Disk-affecting operations define what is preserved, rolled back, cleaned up, retried, or left for operator action.

---

## Phase 5: User Story 3 - Document Local Safety Boundaries (Priority: P2)

**Goal**: Local security, import, and lab-boundary rules are explicit enough to guide later implementation without expanding v1 into a multi-user service.

**Independent Test**: A reviewer can identify allowed and rejected host paths, import types, QEMU argument patterns, browser request assumptions, and external NIC confirmation requirements in PLAN.md.

### Tests for User Story 3

- [X] T023 [US3] Add local safety boundary validation checks for file paths, imports, QEMU args, browser requests, and external NICs to specs/001-plan-gap-hardening/checklists/plan-hardening.md
- [X] T024 [US3] Add US3 traceability notes mapping FR-006, FR-007, FR-012, and FR-015 to planned PLAN.md sections in specs/001-plan-gap-hardening/implementation-notes.md

### Implementation for User Story 3

- [X] T025 [US3] Add host path, workspace normalization, path traversal prevention, and copy-versus-reference import rules to PLAN.md
- [X] T026 [US3] Add allowed artifact types, size/free-space checks, duplicate handling, and invalid import rejection rules to PLAN.md
- [X] T027 [US3] Add QEMU extra argument policy and rejected or confirmation-required argument categories to PLAN.md
- [X] T028 [US3] Add loopback binding, same-origin browser request assumptions, and local trust boundary notes to PLAN.md
- [X] T029 [US3] Add destructive and lab-boundary confirmation rules for external NICs, bridge/tap, disk deletion, snapshot restore/delete, golden finalization, runtime destroy, and batch operations to PLAN.md
- [X] T030 [US3] Add deferred potentials for per-cattle network editing, host bridge creation, live snapshots, snapshot chain merge/rebase, multi-user auth, and guest display automation to PLAN.md
- [X] T031 [US3] Mark local safety validation items complete or note gaps in specs/001-plan-gap-hardening/checklists/plan-hardening.md

**Checkpoint**: Local power-user capabilities are bounded and future potential is captured without changing v1 scope.

---

## Phase 6: User Story 4 - Add Observable Process, Console, and Event Behavior (Priority: P2)

**Goal**: VM process operations, console sessions, and events have observable behavior for normal, stale, failed, and destructive cases.

**Independent Test**: A reviewer can trace graceful stop timeout, force-stop escalation, VNC port collision, stale console cleanup, and destructive audit events in PLAN.md.

### Tests for User Story 4

- [X] T032 [US4] Add process, console, and event validation checks to specs/001-plan-gap-hardening/checklists/plan-hardening.md
- [X] T033 [US4] Add US4 traceability notes mapping FR-008, FR-009, FR-010, and FR-011 to planned PLAN.md sections in specs/001-plan-gap-hardening/implementation-notes.md

### Implementation for User Story 4

- [X] T034 [US4] Add VM start, graceful stop, force stop, runtime destroy, concurrent-operation, stale PID, and stale QMP rules to PLAN.md
- [X] T035 [US4] Add console and VNC binding, port allocation, collision handling, session lifetime, stale session cleanup, and proxy/direct access rules to PLAN.md
- [X] T036 [US4] Expand the events data model in PLAN.md with severity, actor, target, status, timestamps, correlation ID, affected artifacts, preserved artifacts, and remediation fields
- [X] T037 [US4] Add event filtering, retention, dashboard usage, and audit coverage rules to PLAN.md
- [X] T038 [US4] Mark process, console, and event validation items complete or note gaps in specs/001-plan-gap-hardening/checklists/plan-hardening.md

**Checkpoint**: Runtime, console, and event behavior is observable and recoverable in the plan.

---

## Phase 7: User Story 5 - Set Measurable Performance Targets (Priority: P3)

**Goal**: PLAN.md has measurable performance targets and validation methods for common read workflows and long-running VM/disk work.

**Independent Test**: A reviewer can find performance expectations for dashboard load, VM list rendering, event retrieval, cattle preview, batch deploy progress, and disk-heavy operations.

### Tests for User Story 5

- [X] T039 [US5] Add performance target validation checks to specs/001-plan-gap-hardening/checklists/plan-hardening.md
- [X] T040 [US5] Add US5 traceability notes mapping FR-013 and PR-001 through PR-003 to planned PLAN.md sections in specs/001-plan-gap-hardening/implementation-notes.md

### Implementation for User Story 5

- [X] T041 [US5] Add performance targets for project dashboard visible state, VM list rendering, and event retrieval to PLAN.md
- [X] T042 [US5] Add performance targets for cattle preview, batch deploy progress visibility, golden finalization, snapshot restore, and import operations to PLAN.md
- [X] T043 [US5] Add measurement methods and fallback progress/status behavior for each performance target to PLAN.md
- [X] T044 [US5] Mark performance validation items complete or note gaps in specs/001-plan-gap-hardening/checklists/plan-hardening.md

**Checkpoint**: Performance expectations are measurable or have explicit rationale.

---

## Phase 8: Polish & Cross-Cutting Validation

**Purpose**: Ensure the hardened plan satisfies the contract and can feed implementation tasks without rediscovering requirements.

- [X] T045 Update the Test Plan section in PLAN.md with verification items for lifecycle states, failure recovery, safety boundaries, process handling, console behavior, events, storage/import policy, destructive confirmations, deferred potentials, and performance targets
- [X] T046 Run the validation flow in specs/001-plan-gap-hardening/quickstart.md and record results in specs/001-plan-gap-hardening/checklists/plan-hardening.md
- [X] T047 Verify every row in specs/001-plan-gap-hardening/contracts/plan-update-contract.md maps to a concrete section in PLAN.md and record the mapping in specs/001-plan-gap-hardening/checklists/plan-hardening.md
- [X] T048 Review PLAN.md for contradictions with v1 constraints in specs/001-plan-gap-hardening/plan.md and fix any contradictions in PLAN.md
- [X] T049 Verify all tasks in specs/001-plan-gap-hardening/tasks.md remain accurate after PLAN.md updates and adjust only if task scope changed

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies.
- **Foundational (Phase 2)**: Depends on Setup completion and blocks all user stories.
- **US1 and US2 (P1)**: Depend on Foundational. They should be completed before P2 stories because later safety, process, and event sections refer to lifecycle and artifact failure language.
- **US3 and US4 (P2)**: Depend on Foundational and should follow US1/US2 for consistency.
- **US5 (P3)**: Depends on Foundational and can start after the main workflows are described.
- **Polish (Phase 8)**: Depends on all desired user stories.

### User Story Dependencies

- **US1**: Independent after Foundational; MVP scope.
- **US2**: Independent after Foundational, but stronger when completed after US1 state names exist.
- **US3**: Depends on US1/US2 terms for blocked operations and destructive action preservation.
- **US4**: Depends on US1/US2 terms for runtime and cleanup states.
- **US5**: Can be drafted independently, but final validation depends on all workflow sections being present.

### Parallel Opportunities

- T003 and T004 can run in parallel after T001/T002 are started.
- T009 and T010 can run together before T011.
- T016 and T017 can run together before T018.
- T023 and T024 can run together before T025.
- T032 and T033 can run together before T034.
- T039 and T040 can run together before T041.
- US3 and US4 can be drafted in parallel after US1 and US2 are complete if editors coordinate changes to PLAN.md.

---

## Parallel Example: User Story 3

```bash
Task: "Add local safety boundary validation checks for file paths, imports, QEMU args, browser requests, and external NICs to specs/001-plan-gap-hardening/checklists/plan-hardening.md"
Task: "Add US3 traceability notes mapping FR-006, FR-007, FR-012, and FR-015 to planned PLAN.md sections in specs/001-plan-gap-hardening/implementation-notes.md"
```

---

## Implementation Strategy

### MVP First (US1 Only)

1. Complete Phase 1 and Phase 2.
2. Complete US1 lifecycle state tasks.
3. Stop and validate that lifecycle behavior can be reviewed independently.

### Incremental Delivery

1. US1: lifecycle states and reconciliation.
2. US2: artifact failure recovery.
3. US3: safety boundaries and deferred potentials.
4. US4: process, console, and event behavior.
5. US5: performance targets.
6. Polish: contract and quickstart validation.

### Validation Discipline

- Create validation checklist entries before editing PLAN.md for each story.
- Keep all `PLAN.md` additions testable and traceable to spec requirements.
- Do not add runtime implementation scope while completing this documentation feature.
- Preserve existing user wording where it already states v1 behavior clearly.
