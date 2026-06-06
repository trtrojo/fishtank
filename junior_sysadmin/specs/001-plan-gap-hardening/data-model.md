# Data Model: Plan Gap Hardening

This feature models planning concepts that must be added to `PLAN.md`. These
entities describe required documentation sections and validation rules, not new
runtime database tables by themselves.

## Entity: Lifecycle State

Fields:

- `resource`: project, golden profile, profile build, cattle batch, cattle VM,
  management VM, snapshot, identity media, console session, or runtime session.
- `state`: stable name shown in plan and used by later tests.
- `allowed_operations`: operations available in this state.
- `blocked_operations`: operations denied in this state.
- `next_states`: valid transitions from this state.
- `terminal`: whether no automatic transition is expected.
- `retryable`: whether the operator or system can retry from this state.
- `reconciliation_rule`: how state is validated after app restart or process
  drift.

Validation rules:

- Every resource with `status`, `runtime state`, `lock state`, or `first-boot
  state` in `PLAN.md` must have a lifecycle state table.
- Every lifecycle table must define at least one normal path and one failure or
  unknown path when the resource touches files or processes.
- Any blocked operation must name the operator-visible reason.

State transitions:

- `unknown` states must transition only through reconciliation, inspect, or
  operator cleanup.
- Failure states must identify whether retry, cleanup, or preserve-and-stop is
  the correct next action.

## Entity: Artifact Operation

Fields:

- `operation`: finalize golden, deploy cattle, destroy runtime, generate
  identity media, import artifact, create snapshot, restore snapshot, delete
  snapshot, or delete disk.
- `inputs`: records and files required before the operation can start.
- `preflight_checks`: free space, path, dependency, runtime state, and lock
  checks.
- `atomicity_boundary`: the step after which rollback changes from automatic
  cleanup to operator-visible recovery.
- `partial_failure_state`: state recorded when only some files or records were
  changed.
- `rollback_behavior`: changes removed automatically on failure.
- `cleanup_behavior`: orphan detection and cleanup expectations.
- `operator_next_action`: retry, inspect, clean up, restore, or leave
  unchanged.
- `events_required`: event records emitted during start, progress, success,
  failure, and cleanup.

Validation rules:

- Disk-affecting operations must preserve the last known-good artifact unless
  the plan says the operator explicitly deleted it.
- Batch operations must define per-item and aggregate failure behavior.
- Cleanup behavior must not silently remove preserved artifacts.

## Entity: Security Boundary

Fields:

- `boundary`: host path, import file, browser request, QEMU extra args, external
  NIC, bridge/tap name, or console access.
- `allowed`: values or behaviors accepted by default.
- `rejected`: values or behaviors denied.
- `requires_confirmation`: whether explicit operator confirmation is needed.
- `operator_message`: required warning or explanatory copy.
- `audit_event`: event type emitted when crossing or rejecting the boundary.

Validation rules:

- External NIC and bridge/tap actions must be visibly labeled as crossing the
  isolated lab boundary.
- Host paths must be normalized before validation.
- Rejected input must leave existing artifacts unchanged.

## Entity: Console Session

Fields:

- `vm_type`: profile build, cattle VM, or management VM.
- `vm_id`: target VM record.
- `bind_address`: required console binding.
- `vnc_port`: assigned port.
- `allocation_status`: allocated, collision, unavailable, released, or stale.
- `session_status`: opening, active, disconnected, expired, or stale.
- `cleanup_rule`: when runtime files and sessions are removed.

Validation rules:

- Port collisions must not start a VM with an ambiguous console endpoint.
- Console sessions must bind to loopback by default.
- Stale sessions must be recoverable without deleting persistent disks.

## Entity: Event Record

Fields:

- `id`: event identifier.
- `correlation_id`: groups events for one operation.
- `severity`: info, warning, error, or critical.
- `actor`: local operator or system.
- `target_type`: project, profile, build, batch, VM, snapshot, identity media,
  console, or artifact.
- `target_id`: target record identifier when available.
- `operation`: action being performed.
- `status`: started, progress, succeeded, failed, blocked, cleanup-needed, or
  reconciled.
- `message`: operator-readable summary.
- `affected_artifacts`: files or records changed.
- `preserved_artifacts`: files or records explicitly left unchanged.
- `remediation`: next action when applicable.
- `created_at`: event time.

Validation rules:

- Destructive and lab-boundary actions must emit events.
- Partial failures must include remediation and affected/preserved artifacts.
- Dashboard queries must be able to filter by project, severity, target, and
  time range.

## Entity: Performance Target

Fields:

- `workflow`: dashboard, VM list, events, cattle preview, batch deploy,
  snapshot operation, golden finalization, or import.
- `target`: measurable user-visible expectation.
- `measurement_method`: automated test, manual acceptance, or bounded
  inspection.
- `scale_assumption`: project size used for the target.
- `fallback`: status/progress behavior when the operation exceeds the target.

Validation rules:

- Every common read workflow must have a visible response target.
- Every long-running disk or VM operation must have status/progress visibility.
- Targets may be refined later, but cannot be omitted without rationale.

## Relationships

- A `Lifecycle State` belongs to one resource and references zero or more
  `Artifact Operation` entries.
- An `Artifact Operation` emits one or more `Event Record` entries.
- A `Security Boundary` may apply to an `Artifact Operation`, `Console Session`,
  or lifecycle transition.
- A `Performance Target` applies to one or more workflows and must be covered
  by the quickstart or test plan.
