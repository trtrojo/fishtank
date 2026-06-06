# Implementation Notes: Plan Gap Hardening

## Source Review

Reviewed:

- `specs/001-plan-gap-hardening/spec.md`
- `specs/001-plan-gap-hardening/plan.md`
- `specs/001-plan-gap-hardening/research.md`
- `specs/001-plan-gap-hardening/data-model.md`
- `specs/001-plan-gap-hardening/contracts/plan-update-contract.md`
- `specs/001-plan-gap-hardening/quickstart.md`
- `PLAN.md`

## Required PLAN.md Entities

- Lifecycle State
- Artifact Operation
- Security Boundary
- Console Session
- Event Record
- Performance Target

## Added PLAN.md Sections

- Plan Hardening Scope
- Failure Taxonomy
- Operator Recovery Actions
- Lifecycle States
- Restart and Drift Reconciliation
- Artifact Operation Safety
- Local Security and Import Boundaries
- Destructive and Boundary-Crossing Confirmations
- VM Process Management
- Console and VNC Handling
- Event and Audit Model
- Performance Targets and Validation
- Deferred Potentials

## Traceability

| Requirement | PLAN.md Coverage |
|-------------|------------------|
| FR-001 | Lifecycle States |
| FR-002 | Restart and Drift Reconciliation |
| FR-003 | Artifact Operation Safety preflight checks |
| FR-004 | Artifact Operation Safety operation table |
| FR-005 | Failure Taxonomy and Operator Recovery Actions |
| FR-006 | Local Security and Import Boundaries |
| FR-007 | Local Security and Import Boundaries |
| FR-008 | VM Process Management |
| FR-009 | Console and VNC Handling |
| FR-010 | Event and Audit Model |
| FR-011 | Event and Audit Model |
| FR-012 | Destructive and Boundary-Crossing Confirmations |
| FR-013 | Performance Targets and Validation |
| FR-014 | Test Plan additions |
| FR-015 | Plan Hardening Scope and Deferred Potentials |
| PR-001 | Performance Targets and Validation |
| PR-002 | Performance Targets and Validation |
| PR-003 | Performance Targets and Validation plus Test Plan additions |

## User Story Traceability

### US1

FR-001 and FR-002 map to:

- Lifecycle States
- Restart and Drift Reconciliation

### US2

FR-003, FR-004, and FR-005 map to:

- Failure Taxonomy
- Operator Recovery Actions
- Artifact Operation Safety

### US3

FR-006, FR-007, FR-012, and FR-015 map to:

- Local Security and Import Boundaries
- Destructive and Boundary-Crossing Confirmations
- Plan Hardening Scope
- Deferred Potentials

### US4

FR-008, FR-009, FR-010, and FR-011 map to:

- VM Process Management
- Console and VNC Handling
- Event and Audit Model

### US5

FR-013 and PR-001 through PR-003 map to:

- Performance Targets and Validation
- Test Plan additions

## Validation Result

The updated `PLAN.md` handles the documented points and potentials without
expanding v1 scope into runtime implementation work.
