# Research: Plan Gap Hardening

## Lifecycle State Coverage

Decision: Add explicit state tables for every resource that can be created,
started, stopped, finalized, restored, destroyed, imported, or reconciled.

Rationale: State tables make the potential failure points visible before code
exists. They also create a direct source for API validation, UI affordances, and
tests.

Alternatives considered: Keep state definitions in prose only. Rejected because
prose makes it too easy for implementation to drift across API, UI, and tests.

## Failure Recovery Model

Decision: Define every artifact operation with preflight checks, an atomicity
boundary, partial-failure state, cleanup behavior, retry behavior, and
operator-visible next action.

Rationale: Golden finalization, cattle deployment, identity media generation,
snapshot operations, and runtime destroy all combine records and files. The
plan needs to say what happens when only some of those steps succeed.

Alternatives considered: Treat failures as generic errors. Rejected because
generic errors do not preserve enough information for recovery or cleanup.

## Local Security Boundary

Decision: Preserve the trusted-local assumption while adding explicit
boundaries: loopback binding, same-origin browser requests, workspace-scoped
file operations, import validation, and QEMU extra argument restrictions.

Rationale: The application is local, but it controls powerful host operations.
Explicit boundaries keep the v1 threat model practical without pretending the
tool is a multi-user hardened service.

Alternatives considered: Add full multi-user authentication and authorization.
Rejected as a v1 scope expansion; the plan should leave room for it later but
not require it now.

## Process and Console Handling

Decision: Specify graceful stop first, force-stop escalation after timeout,
stale PID/QMP detection, VNC port allocation retries, loopback console binding,
and console session cleanup.

Rationale: VM runtime state can drift from process reality. Console access is a
common operator workflow and must not depend on undefined port/session behavior.

Alternatives considered: Rely on manual operator cleanup. Rejected because the
UI and event log should make recovery routine and auditable.

## Event and Audit Shape

Decision: Expand events to include severity, actor, target type/id, operation,
status, timestamps, correlation ID, message, affected artifacts, preserved
artifacts, and optional remediation.

Rationale: The same event stream needs to support dashboard status,
post-failure recovery, and auditing of destructive or lab-boundary actions.

Alternatives considered: Keep events as operation/status/message only. Rejected
because that does not answer what changed, what was preserved, or which
operation a partial failure belongs to.

## Storage and Import Policy

Decision: Define import policy around allowed artifact types, copy/reference
behavior, workspace normalization, size/free-space checks, duplicate naming,
and path traversal prevention.

Rationale: The plan currently names imported ISOs, answer files, and qcow2
disks without defining safe boundaries. This must be settled before artifact
code is generated.

Alternatives considered: Allow arbitrary host paths for power users. Rejected
for v1 because it makes destructive actions and cleanup harder to reason about.

## Performance Targets

Decision: Add concrete targets for common read paths and progress visibility:
dashboard visible state, VM list/event retrieval, cattle preview, and
long-running disk operations.

Rationale: The constitution requires measured performance or an explicit
rationale. Long-running QEMU/qcow2 work must not make the UI feel hung.

Alternatives considered: Defer performance targets until runtime code exists.
Rejected because the plan must shape async/background behavior and event
progress before implementation.

## Deferred Potentials

Decision: Record future-facing potentials as deferred items when they would
expand v1: live snapshots, chain merge/rebase, per-cattle network editing,
multi-user access control, host bridge creation, and guest OS display
configuration.

Rationale: Naming deferred potential prevents accidental scope creep while
keeping the plan honest about likely future pressure.

Alternatives considered: Omit future potentials entirely. Rejected because the
user explicitly wants points and potentials handled in the plan.
