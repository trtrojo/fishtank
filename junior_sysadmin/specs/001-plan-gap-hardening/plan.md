# Implementation Plan: Plan Gap Hardening

**Branch**: `main` | **Date**: 2026-05-30 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-plan-gap-hardening/spec.md`

## Summary

Update the root `PLAN.md` so the previously identified review points and
potential failure cases are explicitly handled before product implementation
begins. The implementation will add planning detail for lifecycle states,
artifact failure recovery, local security boundaries, VM process and console
behavior, event/audit coverage, storage/import policy, and measurable
performance targets while preserving the existing v1 scope.

The work is documentation-first: it changes planning artifacts and acceptance
criteria, not runtime code. The output must be specific enough that
`/speckit-tasks` can generate implementation tasks without rediscovering
operational safety requirements.

## Technical Context

**Language/Version**: Markdown planning artifacts; future product implementation
is expected to remain a local web-based VM manager using QEMU/qcow2 concepts
from `PLAN.md`

**Primary Dependencies**: Spec Kit artifact flow; existing `PLAN.md`;
constitution v1.0.0; QEMU/qcow2 domain concepts already documented

**Storage**: Documentation only for this feature; target plan covers SQLite
records and workspace artifact files already named in `PLAN.md`

**Testing**: Review checklist, traceability validation, and future automated
tests defined in the updated `PLAN.md`

**Target Platform**: Local Linux workstation running Junior Sysadmin on
loopback

**Project Type**: Documentation/specification feature for a local web
application

**Performance Goals**: Add measurable plan targets for dashboard load, VM list
rendering, event retrieval, cattle preview, batch deploy progress visibility,
and long-running disk operations

**Constraints**: No v1 scope expansion; cattle remain disposable overlays;
goldens remain immutable after cattle creation; management VM snapshots remain
stopped-only external qcow2 chains; bridge/tap uses existing host networking
only

**Scale/Scope**: Planning coverage for all current v1 workflows in `PLAN.md`:
projects, golden profiles, profile builds, cattle batches, cattle VMs,
management VMs, snapshots, identity media, runtime sessions, events, and
imports

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **Code Quality**: PASS. This plan adds explicit domain boundaries and
  lifecycle entities so later code can use structured models rather than
  implicit states.
- **Testing Standards**: PASS. The plan requires test-plan updates for every
  safety category and adds a traceability quickstart for manual validation.
- **UX Consistency**: PASS. Failure states, destructive confirmations, external
  NIC warnings, and operator recovery actions are first-class planning outputs.
- **Performance Requirements**: PASS. Measurable performance targets are a
  required deliverable and are covered by quickstart validation.
- **Artifact Safety & Lab Isolation**: PASS. The scope explicitly preserves
  golden immutability, runtime destroy preservation rules, cattle network
  restrictions, and external NIC visibility.

## Points and Potentials Coverage

The implementation must update `PLAN.md` so each point below is either handled
directly or has a clear out-of-scope rationale.

| Point / Potential | Required Plan Coverage |
|-------------------|------------------------|
| Lifecycle ambiguity | Named states, transitions, blocked operations, terminal states, retry paths |
| Partial artifact failures | Preflight checks, atomicity boundaries, rollback, cleanup, operator recovery |
| Local safety boundaries | Host path scope, import validation, QEMU arg policy, browser-origin posture |
| VM process drift | Graceful stop, force stop, stale PID/QMP detection, restart reconciliation |
| Console uncertainty | VNC binding, port allocation, collision handling, session lifetime, cleanup |
| Weak event audit | Severity, target, actor, correlation ID, affected/preserved artifacts, filtering |
| Storage/import risk | Copy/reference rules, allowed types, size checks, path traversal prevention |
| Destructive UX risk | Confirmation copy requirements and exact affected/preserved artifact display |
| Performance uncertainty | Measurable targets and verification method for common reads and long work |
| Future expansion pressure | Explicit deferred items that preserve v1 scope |

## Project Structure

### Documentation (this feature)

```text
specs/001-plan-gap-hardening/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── plan-update-contract.md
├── checklists/
│   └── requirements.md
└── tasks.md
```

### Source Code (repository root)

```text
PLAN.md
AGENTS.md
.specify/
└── feature.json
specs/
└── 001-plan-gap-hardening/
    ├── spec.md
    ├── plan.md
    ├── research.md
    ├── data-model.md
    ├── quickstart.md
    ├── contracts/
    └── checklists/
```

**Structure Decision**: This feature is documentation-only. Implementation
edits should primarily update `PLAN.md` and this feature's Spec Kit artifacts.
Runtime source-code changes are out of scope until the hardened plan has been
accepted.

## Phase 0: Research

Research is complete in [research.md](./research.md). Decisions resolve the
planning unknowns for lifecycle naming, failure recovery, local trust boundary,
console handling, event audit structure, storage/import policy, performance
targets, and deferred potential handling.

## Phase 1: Design and Contracts

Design artifacts:

- [data-model.md](./data-model.md): planning entities, fields, validations,
  and state transitions to add to `PLAN.md`.
- [contracts/plan-update-contract.md](./contracts/plan-update-contract.md):
  contract for required `PLAN.md` updates and review traceability.
- [quickstart.md](./quickstart.md): manual validation flow proving the review
  points and potential failure cases are handled.

Post-design Constitution Check:

- **Code Quality**: PASS. `data-model.md` defines explicit entities and states.
- **Testing Standards**: PASS. `quickstart.md` and the contract require test
  plan coverage for each operational safety category.
- **UX Consistency**: PASS. The design requires operator-visible status,
  recovery actions, and confirmation copy for destructive/lab-boundary actions.
- **Performance Requirements**: PASS. Performance targets and verification
  methods are included as required plan content.
- **Artifact Safety & Lab Isolation**: PASS. v1 artifact and networking
  constraints remain unchanged and are part of the contract.

## Complexity Tracking

No constitution violations.
