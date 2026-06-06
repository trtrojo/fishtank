# Contract: PLAN.md Gap Hardening

The implementation of this feature updates `PLAN.md`. A review passes only if
the updated plan satisfies this contract.

## Required Sections

`PLAN.md` must include or update sections covering:

- Lifecycle states and transitions.
- Artifact operation safety and failure recovery.
- Local security and import boundaries.
- VM process management.
- Console and VNC handling.
- Event and audit model.
- Storage and import policy.
- Destructive action confirmation rules.
- Performance targets and validation.
- Deferred potentials and explicit v1 scope boundaries.
- Expanded test plan coverage.

## Traceability Contract

Each requirement in `spec.md` must map to at least one concrete plan section:

| Requirement | Required Trace |
|-------------|----------------|
| FR-001 | Lifecycle state tables for all listed resources |
| FR-002 | Restart/process reconciliation rules |
| FR-003 | Preflight checklist for disk-affecting operations |
| FR-004 | Rollback and cleanup rules per artifact operation |
| FR-005 | Failure taxonomy and operator next actions |
| FR-006 | Local security boundaries |
| FR-007 | Import and storage policy |
| FR-008 | VM process management rules |
| FR-009 | Console and VNC behavior |
| FR-010 | Event record field definitions |
| FR-011 | Event filtering and retention expectations |
| FR-012 | Confirmation rules for destructive and boundary-crossing actions |
| FR-013 | Measurable performance targets |
| FR-014 | Test plan additions |
| FR-015 | v1 scope preservation and deferred potentials |

## Acceptance Contract

The updated plan must let a reviewer answer these questions without inventing
new requirements:

1. What states can each resource be in?
2. What operations are allowed, blocked, retryable, or terminal in each state?
3. What happens when QEMU exits, the app restarts, or runtime files are stale?
4. What happens when a disk operation fails halfway through?
5. Which artifacts are preserved during destructive operations?
6. Which host file paths and imported artifact types are allowed?
7. Which QEMU arguments or network choices require rejection or confirmation?
8. How are VNC ports allocated, bound, retried, and cleaned up?
9. What event fields are required for audit and recovery?
10. What dashboard, list, preview, event, and long-running-operation
    performance targets apply?
11. Which likely future capabilities are explicitly deferred?

## Out-of-Scope Contract

The implementation must not add new runtime product features while hardening the
plan. These remain deferred unless a future feature spec changes scope:

- Per-cattle network editing.
- Host bridge creation.
- Live memory/device-state snapshots.
- Snapshot chain merge/rebase.
- Multi-user authentication and authorization.
- Guest OS desktop resolution automation.
