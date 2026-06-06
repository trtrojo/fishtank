# Feature Specification: Plan Gap Hardening

**Feature Branch**: `001-plan-gap-hardening`

**Created**: 2026-05-30

**Status**: Draft

**Input**: User description: "Harden the Junior Sysadmin plan by filling missing operational gaps: lifecycle state machines, artifact failure recovery and rollback, local security boundaries, VM process and console handling, event/audit detail, storage/import policy, and measurable performance targets."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Define Safe Operational Lifecycles (Priority: P1)

As a maintainer, I need every VM, build, profile, snapshot, identity-media, and
artifact operation to have explicit valid states and transitions so
implementation cannot invent conflicting behavior.

**Why this priority**: Lifecycle ambiguity creates the highest risk of data
loss, stuck runtime state, and inconsistent UI/API behavior.

**Independent Test**: Review the updated plan and confirm every lifecycle
entity has named states, allowed transitions, terminal states, retry behavior,
and reconciliation behavior after application restart.

**Acceptance Scenarios**:

1. **Given** a golden profile build is running, **When** the maintainer reads
   the plan, **Then** the plan states which operations are allowed, blocked, or
   retryable for that build state.
2. **Given** a cattle VM or management VM has stale runtime files after restart,
   **When** the maintainer reads the plan, **Then** the plan defines how the
   recorded runtime state is reconciled with actual process state.
3. **Given** identity media is attached for first boot, **When** the first boot
   succeeds, fails, or is interrupted, **Then** the plan defines how first-boot
   state changes and how the operator can recover.

---

### User Story 2 - Specify Artifact Failure Recovery (Priority: P1)

As an operator, I need disk and artifact operations to be recoverable when a
host error or interruption occurs so partial operations do not corrupt the lab
or hide orphaned artifacts.

**Why this priority**: Golden finalization, cattle deploy, runtime destroy, and
snapshot restore all manipulate files that are difficult to reconstruct after a
partial failure.

**Independent Test**: Review the updated plan and confirm each disk-affecting
operation names its preflight checks, atomicity boundary, rollback behavior,
cleanup behavior, and operator-visible failure result.

**Acceptance Scenarios**:

1. **Given** cattle deployment creates multiple overlays, **When** deployment
   fails halfway through, **Then** the plan states which records and files are
   kept, removed, or marked for cleanup.
2. **Given** golden finalization fails after conversion begins, **When** the
   operator returns to the profile, **Then** the plan defines whether the
   builder disk remains recoverable and how retry is exposed.
3. **Given** snapshot restore fails after a new active disk is created, **When**
   the operator views the management VM, **Then** the plan defines the active
   disk, event history, and cleanup state.

---

### User Story 3 - Document Local Safety Boundaries (Priority: P2)

As an operator, I need the plan to define local security and import boundaries
so powerful local actions cannot unexpectedly access host paths, expose the lab,
or run unsafe QEMU arguments.

**Why this priority**: The application is trusted and local, but it handles
QEMU arguments, host files, imported disks, browser-triggered actions, and
external NICs.

**Independent Test**: Review the updated plan and confirm it defines file path
scope, import validation, external NIC warnings, QEMU argument policy,
loopback-only access assumptions, and browser request protections.

**Acceptance Scenarios**:

1. **Given** an operator imports an ISO, answer file, or qcow2 disk, **When**
   the plan is reviewed, **Then** it states which paths, file types, and sizes
   are allowed and how invalid inputs are rejected.
2. **Given** an operator configures an external management VM NIC, **When** the
   plan is reviewed, **Then** it states the confirmation language and boundary
   warning that must be shown.
3. **Given** an operator provides extra QEMU arguments, **When** the plan is
   reviewed, **Then** it states which argument patterns are allowed, blocked, or
   require explicit confirmation.

---

### User Story 4 - Add Observable Process, Console, and Event Behavior (Priority: P2)

As an operator, I need VM process operations, console access, and events to be
observable and consistent so I can understand what happened and recover from
stale or failed operations.

**Why this priority**: Start, stop, console, and runtime destroy are common
workflows that must remain understandable under normal and failure conditions.

**Independent Test**: Review the updated plan and confirm it defines stop
semantics, timeouts, force-stop escalation, stale PID/QMP handling, console
session lifetime, VNC port collision behavior, event severity, filtering, and
correlation between events and operations.

**Acceptance Scenarios**:

1. **Given** a VM stop request does not complete gracefully, **When** the plan
   is reviewed, **Then** it defines timeout behavior and any force-stop path.
2. **Given** a VNC port is unavailable, **When** a VM start or console request
   occurs, **Then** the plan defines how the operator is informed and how port
   allocation retries.
3. **Given** a destructive action is performed, **When** the event history is
   viewed, **Then** the plan defines the event details needed to audit what was
   changed and preserved.

---

### User Story 5 - Set Measurable Performance Targets (Priority: P3)

As a maintainer, I need measurable performance targets in the plan so the UI
and long-running VM operations can be validated before release.

**Why this priority**: Performance is required by the constitution, but it can
be refined after the safety-critical behavior is defined.

**Independent Test**: Review the updated plan and confirm dashboard loading,
VM lists, event retrieval, preview generation, disk-heavy operations, and
background progress all have measurable expectations or explicit rationale.

**Acceptance Scenarios**:

1. **Given** an operator opens the project dashboard, **When** the plan is
   reviewed, **Then** it states the expected visible response time for typical
   project sizes.
2. **Given** cattle preview or deploy processes many VMs, **When** the plan is
   reviewed, **Then** it states preview responsiveness and deploy progress
   expectations.
3. **Given** disk-heavy work is running, **When** the plan is reviewed, **Then**
   it states that the operator can continue using the UI and see status.

### Edge Cases

- The application restarts while a VM operation is in progress.
- Host storage runs out during golden finalization, cattle deploy, or snapshot
  restore.
- QEMU exits unexpectedly while runtime state still says a VM is running.
- A PID file points to a process that is no longer the expected VM.
- A VNC port is already in use or becomes unavailable after allocation.
- A user imports a file outside the project workspace or with an unsupported
  extension.
- A destructive action succeeds for some artifacts and fails for others.
- Multiple requests target the same VM, profile, build, or snapshot at the same
  time.
- Event history grows large enough to affect dashboard responsiveness.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The plan MUST define lifecycle states and allowed transitions for
  projects, golden profiles, profile builds, cattle batches, cattle VMs,
  management VMs, management VM snapshots, identity media, and runtime sessions.
- **FR-002**: The plan MUST define reconciliation behavior after application
  restart for running, stopped, failed, and unknown VM/process states.
- **FR-003**: The plan MUST define preflight checks for disk-affecting
  operations, including free-space checks, path validation, conflicting runtime
  state, and dependency checks.
- **FR-004**: The plan MUST define rollback or cleanup behavior for partial
  failures in golden finalization, cattle deploy, runtime destroy, snapshot
  create, snapshot restore, identity media generation, and imported artifact
  registration.
- **FR-005**: The plan MUST distinguish recoverable failures, retryable
  failures, terminal failures, and operator-required cleanup states.
- **FR-006**: The plan MUST define local security boundaries for host path
  access, imported files, QEMU extra arguments, browser-origin requests, and
  external management VM NICs.
- **FR-007**: The plan MUST define file import rules, including copy versus
  reference behavior, allowed artifact types, size or capacity checks, duplicate
  handling, and path traversal prevention.
- **FR-008**: The plan MUST define VM start, graceful stop, forced stop,
  runtime destroy, stale PID, stale QMP, and concurrent-operation behavior.
- **FR-009**: The plan MUST define console and VNC behavior, including port
  allocation, collision handling, binding, session lifetime, stale session
  cleanup, and whether browser console access is proxied or direct.
- **FR-010**: The plan MUST define event history fields for operation type,
  severity, actor, target, status, timestamps, correlation ID, message, affected
  artifacts, and preserved artifacts.
- **FR-011**: The plan MUST define event filtering and retention expectations
  for project dashboards and audit review.
- **FR-012**: The plan MUST define destructive-action confirmation rules for
  runtime destroy, disk deletion, snapshot restore, snapshot deletion, golden
  finalization, bridge/tap external NICs, and batch operations.
- **FR-013**: The plan MUST define measurable performance targets or explicit
  rationale for dashboard load, VM list rendering, event retrieval, cattle
  preview, batch deploy progress, and disk-heavy operations.
- **FR-014**: The plan MUST update the test plan to cover lifecycle state
  transitions, failure recovery, security boundaries, process handling, console
  behavior, event auditing, storage/import policy, and performance expectations.
- **FR-015**: The plan MUST keep v1 scope boundaries intact: cattle remain
  disposable overlays, golden profiles remain immutable after cattle creation,
  bridge/tap mode uses existing host networking only, and management VM
  snapshots remain stopped-only external qcow2 chains.

### User Experience Requirements *(include for user-facing changes)*

- **UX-001**: Operator-facing labels, states, and controls MUST match existing
  Junior Sysadmin domain language and workflow patterns.
- **UX-002**: Destructive, irreversible, or lab-boundary-crossing actions MUST
  describe the affected artifacts, networks, and preserved state.
- **UX-003**: Failure states MUST give the operator a clear next action:
  retry, inspect, clean up, restore, or leave unchanged.
- **UX-004**: Long-running operations MUST expose progress or current status in
  a way that can be reviewed later through event history.

### Performance Requirements *(mandatory)*

- **PR-001**: The updated plan MUST include measurable targets for common UI
  reads and long-running operation visibility, or explicitly document why a
  target is not applicable.
- **PR-002**: Long-running VM, disk, snapshot, or filesystem operations MUST
  expose progress, status, or event history without blocking the UI path.
- **PR-003**: The plan MUST define how performance targets are verified through
  automated tests, manual acceptance, or bounded inspection.

### Key Entities *(include if feature involves data)*

- **Lifecycle State**: A named state for a project resource or runtime process,
  with allowed transitions and blocked actions.
- **Artifact Operation**: A disk, identity media, import, runtime, or snapshot
  action with preflight checks, atomicity boundaries, and cleanup behavior.
- **Security Boundary**: A rule that limits host file access, browser requests,
  QEMU arguments, or network exposure.
- **Console Session**: The operator's browser-accessible connection to a VM
  display, including lifetime, binding, and cleanup rules.
- **Event Record**: A durable record of an operation, its target, outcome,
  severity, correlation ID, and affected artifacts.
- **Performance Target**: A measurable expectation for UI responsiveness or
  long-running operation visibility.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A reviewer can trace every start, stop, finalize, deploy,
  destroy, snapshot, restore, import, and first-boot operation to an explicit
  lifecycle transition in the plan.
- **SC-002**: For each disk-affecting operation, a reviewer can identify the
  preflight checks, partial-failure result, rollback or cleanup behavior, and
  operator-visible recovery action in under 5 minutes.
- **SC-003**: The updated plan covers 100% of the high and medium review gaps
  identified for lifecycle, failure recovery, security, process/console,
  event, storage/import, and performance behavior.
- **SC-004**: The plan contains no unresolved clarification markers and no
  v1 scope expansion that contradicts existing cattle, golden profile,
  management VM, networking, or snapshot constraints.
- **SC-005**: The updated test plan includes at least one verification item for
  every new operational safety category introduced by this feature.
- **SC-006**: A maintainer can use the updated plan to generate implementation
  tasks without adding new safety, lifecycle, or performance requirements first.

## Assumptions

- This feature updates planning and specification artifacts before application
  implementation begins.
- The existing v1 product scope in `PLAN.md` remains authoritative unless this
  feature explicitly adds detail to make that scope safer.
- Junior Sysadmin remains a trusted local tool bound to loopback by default.
- External management VM networking remains optional, explicit, and visibly
  labeled as crossing the isolated lab boundary.
- QEMU and host filesystem operations are expected to fail sometimes and must
  be represented as normal recoverable product states, not only developer logs.
