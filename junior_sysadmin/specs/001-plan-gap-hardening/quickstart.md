# Quickstart: Validate Plan Gap Hardening

Use this checklist after updating `PLAN.md`.

## 1. Validate Review Points

Open `PLAN.md` and confirm it includes concrete coverage for each point:

- Lifecycle states and transitions.
- Artifact failure recovery and rollback.
- Local security boundaries.
- VM process and console handling.
- Event and audit detail.
- Storage/import policy.
- Destructive action confirmations.
- Performance targets.

Expected result: each item has a named section with testable rules, not only a
general statement.

## 2. Validate Potentials

Find the deferred potentials section and confirm it names future pressure points
without expanding v1 scope:

- Per-cattle network editing.
- Host bridge creation.
- Live snapshots.
- Snapshot chain merge/rebase.
- Multi-user access control.
- Guest OS desktop resolution automation.

Expected result: each potential is either explicitly deferred or tied to a safe
v1 boundary.

## 3. Trace a Disk Failure

Trace cattle deployment from preflight to failure recovery.

Expected result: the plan says what happens if overlay creation succeeds for
some VMs and fails for others, including records, files, events, cleanup, and
operator next action.

## 4. Trace a Runtime Drift Case

Trace a management VM that was recorded as running before app restart, but no
matching QEMU process exists afterward.

Expected result: the plan defines reconciliation behavior, final state,
operator-visible message, and event history.

## 5. Trace a Boundary-Crossing Action

Trace creation of a management VM with an external bridge/tap NIC.

Expected result: the plan requires an existing host bridge/tap name, visible
lab-boundary warning, explicit confirmation, and an audit event.

## 6. Trace Console Allocation

Trace a VM start when the preferred VNC port is already in use.

Expected result: the plan defines port retry or failure behavior, loopback
binding, event recording, and cleanup for stale console state.

## 7. Validate Performance Targets

Confirm the plan defines measurable targets for:

- Project dashboard visible state.
- VM list rendering.
- Event retrieval.
- Cattle preview generation.
- Batch deploy progress visibility.
- Disk-heavy operations such as finalization and snapshot restore.

Expected result: each target has a measurement method or explicit rationale.

## 8. Validate Test Plan Expansion

Review the `PLAN.md` test plan.

Expected result: the test plan contains at least one verification item for each
new operational safety category in the feature spec.
