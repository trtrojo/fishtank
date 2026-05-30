<!--
Sync Impact Report
Version change: N/A -> 1.0.0
Modified principles:
- Initial constitution placeholders -> I. Code Quality Is a Product Requirement
- Initial constitution placeholders -> II. Testable Change Is Mandatory
- Initial constitution placeholders -> III. Operator Experience Must Be Consistent
- Initial constitution placeholders -> IV. Performance Must Be Measured
Added sections:
- Product Constraints
- Development Workflow & Quality Gates
Removed sections:
- Placeholder Principle 5 section from the template
Templates requiring updates:
- updated .specify/templates/plan-template.md
- updated .specify/templates/spec-template.md
- updated .specify/templates/tasks-template.md
- not present .specify/templates/commands/*.md
Follow-up TODOs: None
-->

# Junior Sysadmin Constitution

## Core Principles

### I. Code Quality Is a Product Requirement

All production code MUST be clear, cohesive, and organized around explicit
domain concepts from Junior Sysadmin: projects, golden profiles, cattle VMs,
management VMs, identity media, networks, snapshots, and events. Changes MUST
keep behavior localized, avoid hidden global state, validate external inputs at
system boundaries, and use structured models for persisted or API-visible data.
Complexity MUST be justified in the implementation plan when simpler control
flow, data structures, or module boundaries would not satisfy the requirement.

Rationale: Junior Sysadmin controls VM disks, networks, and runtime state. Code
that is difficult to inspect or reason about increases the risk of destructive
artifact handling and incorrect lab behavior.

### II. Testable Change Is Mandatory

Every behavior-changing feature MUST include automated tests that prove the
expected behavior before the implementation is considered complete. Unit tests
MUST cover domain rules and pure logic; integration or contract tests MUST cover
API behavior, persistence, QEMU command generation, artifact lifecycle rules,
and cross-component workflows. Tests that depend on QEMU, the filesystem, or
networking SHOULD use mocks, fakes, or temporary workspaces unless the test is
explicitly marked as a manual acceptance check. Bug fixes MUST include a
regression test that fails before the fix or document why that is impossible.

Rationale: The project has workflows where small regressions can lose runtime
state, expose lab networking unintentionally, or mutate disk artifacts. Tests
are the primary guardrail against those failures.

### III. Operator Experience Must Be Consistent

User-facing workflows MUST use consistent names, states, controls, and
confirmation patterns across projects, profiles, cattle VMs, management VMs,
snapshots, identity media, and runtime operations. The UI MUST make lab-boundary
crossing actions visible, especially external management VM NICs, bridge/tap
configuration, runtime destroy, disk deletion, snapshot restore, and golden
finalization. Destructive or irreversible actions MUST require explicit intent
and MUST describe exactly which artifacts are preserved or changed. Operator
language MUST match the domain model and avoid leaking implementation details
unless they are necessary for safe operation.

Rationale: The target user is operating a local lab where confidence depends on
predictable workflows and clear visibility into which artifacts and networks are
affected.

### IV. Performance Must Be Measured

Each feature plan MUST state performance goals or explicitly mark them not
applicable. UI interactions MUST remain responsive while VM, disk, and snapshot
operations run; long-running work MUST be asynchronous or backgrounded and
visible through status or event history. Implementations MUST avoid unbounded
polling, full-disk reads in request handlers, blocking QEMU operations on the UI
path, and repeated filesystem scans without a measured bound. Performance
regressions affecting startup, project dashboards, VM lists, event retrieval, or
artifact operations MUST be covered by an automated or manual verification step.

Rationale: VM disk and process operations can be slow or large. The application
must stay usable and predictable while managing heavyweight local artifacts.

## Product Constraints

Junior Sysadmin is a trusted local web application bound to loopback by default.
Project inner networks MUST remain isolated unless a management VM is explicitly
configured with an external NIC. Bridge/tap mode MUST require an existing bridge
or tap name and MUST NOT create host bridges automatically. Cattle VMs MUST keep
their v1 cattle-first model: generated overlays, stable identity media, and no
per-cattle network editing.

Golden Profile artifacts MUST remain immutable after cattle are created.
Refinalizing MUST happen by copying a locked profile into a new editable profile
and finalizing a new artifact. Runtime destroy operations MUST preserve the
artifacts defined in the plan for that VM type; separate disk deletion must be a
distinct explicit action.

## Development Workflow & Quality Gates

Feature specifications MUST define independently testable user stories,
acceptance scenarios, edge cases, measurable success criteria, and any UX or
performance requirements that apply. Implementation plans MUST pass the
Constitution Check before Phase 0 research and again after Phase 1 design.

Task lists MUST include test tasks before implementation tasks for each
behavior-changing user story. Any exception to automated testing MUST be
documented in the plan with the risk, manual verification procedure, and reason
automation is not practical. Each completed feature MUST validate the relevant
quickstart or manual acceptance flow when one exists.

Code review MUST verify constitution compliance: code quality, tests, UX
consistency, performance constraints, artifact safety, and lab isolation. A
feature that violates a principle MUST record the violation and rejected simpler
alternative in the implementation plan before implementation proceeds.

## Governance

This constitution supersedes conflicting project practices, generated templates,
and informal guidance. Amendments require a documented change to this file, a
semantic version update, and synchronization of affected templates or runtime
guidance. The Sync Impact Report at the top of this file MUST summarize the
version change, principle changes, template updates, and any deferred follow-up.

Versioning follows semantic versioning. MAJOR increments are required for
backward-incompatible governance changes or removal/redefinition of principles.
MINOR increments are required when a principle or governed section is added or
materially expanded. PATCH increments are required for clarifications,
wording-only fixes, or non-semantic refinements.

Compliance MUST be checked during specification, planning, task generation, code
review, and final verification. If a plan cannot satisfy a principle, the plan
MUST document the violation, why it is necessary, and the simpler alternative
that was rejected.

**Version**: 1.0.0 | **Ratified**: 2026-05-30 | **Last Amended**: 2026-05-30
