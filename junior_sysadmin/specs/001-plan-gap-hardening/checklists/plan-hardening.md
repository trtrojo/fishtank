# Plan Hardening Checklist

**Purpose**: Validate that `PLAN.md` now handles the identified points and potentials.
**Created**: 2026-05-30
**Feature**: [spec.md](../spec.md)

## Traceability

- [x] FR-001 maps to Lifecycle States in PLAN.md.
- [x] FR-002 maps to Restart and Drift Reconciliation in PLAN.md.
- [x] FR-003 maps to Artifact Operation Safety preflight checks in PLAN.md.
- [x] FR-004 maps to Artifact Operation Safety rollback and cleanup rules in PLAN.md.
- [x] FR-005 maps to Failure Taxonomy and Operator Recovery Actions in PLAN.md.
- [x] FR-006 maps to Local Security and Import Boundaries in PLAN.md.
- [x] FR-007 maps to Storage/import rules in Local Security and Import Boundaries in PLAN.md.
- [x] FR-008 maps to VM Process Management in PLAN.md.
- [x] FR-009 maps to Console and VNC Handling in PLAN.md.
- [x] FR-010 maps to Event and Audit Model fields in PLAN.md.
- [x] FR-011 maps to Event and Audit Model filtering and retention in PLAN.md.
- [x] FR-012 maps to Destructive and Boundary-Crossing Confirmations in PLAN.md.
- [x] FR-013 maps to Performance Targets and Validation in PLAN.md.
- [x] FR-014 maps to expanded Test Plan bullets in PLAN.md.
- [x] FR-015 maps to Plan Hardening Scope and Deferred Potentials in PLAN.md.

## Lifecycle Validation

- [x] Projects, golden profiles, and profile builds have state tables.
- [x] Cattle batches, cattle VMs, and first-boot identity media have state tables.
- [x] Management VMs, management VM snapshots, runtime sessions, and console sessions have state tables.
- [x] State tables define allowed operations, blocked operations, next states, and recovery.
- [x] Restart reconciliation covers running, stopped, failed, unknown, stale PID, and stale QMP cases.

## Artifact Recovery Validation

- [x] Preflight checks cover free space, path validation, lock state, runtime state, and dependency checks.
- [x] Golden finalization and identity media generation define failure recovery.
- [x] Cattle preview, deploy, destroy, and overlay cleanup define partial-failure behavior.
- [x] Management disk import, snapshot create, snapshot restore, snapshot delete, and disk delete define recovery behavior.
- [x] Failure states name operator next actions.

## Local Safety Validation

- [x] Host path normalization and path traversal prevention are documented.
- [x] Copy-versus-reference import behavior is documented.
- [x] Allowed artifact types and invalid import rejection are documented.
- [x] QEMU extra argument policy is documented.
- [x] Loopback binding, same-origin browser assumptions, and local trust boundaries are documented.
- [x] Destructive and lab-boundary confirmation requirements are documented.
- [x] Deferred potentials preserve v1 scope.

## Process, Console, and Event Validation

- [x] VM start, stop, force stop, runtime destroy, stale PID, and stale QMP rules are documented.
- [x] Concurrent-operation blocking is documented.
- [x] Console/VNC binding, port allocation, collision handling, lifetime, cleanup, and access mode are documented.
- [x] Event fields include severity, actor, target, status, timestamps, correlation ID, affected artifacts, preserved artifacts, and remediation.
- [x] Event filtering, retention, dashboard usage, and audit coverage are documented.

## Performance Validation

- [x] Dashboard, VM list, and event retrieval targets are documented.
- [x] Cattle preview, batch deploy, golden finalization, snapshot restore, and import targets are documented.
- [x] Measurement methods and fallback progress/status behavior are documented.

## Quickstart Validation

- [x] Review points have concrete named PLAN.md sections.
- [x] Deferred potentials are named without expanding v1 scope.
- [x] Cattle deploy partial failure can be traced.
- [x] Runtime drift after restart can be traced.
- [x] Bridge/tap boundary crossing can be traced.
- [x] VNC port collision can be traced.
- [x] Performance targets have measurement methods or rationale.
- [x] Test plan includes verification for all operational safety categories.

## Notes

- All checks passed against the updated `PLAN.md`.
