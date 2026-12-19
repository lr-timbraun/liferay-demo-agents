# Technical Implementation Plan: [Scenario / Prospect Name]

This document serves as the active, dynamic status tracking ledger for the swarm's parallel construction. The Orchestrator updates task statuses with the demo-planning skill's `set_status.py` only, never by hand: it sets the *Status:* field, ticks the checkbox of completed tasks, recomputes the HUD and appends to the Execution Log. Statuses: `Planned`, `In Progress`, `Completed`, `Blocked`, `Failed`. It also keeps the Project State below with the same script (`--phase`, `--next`, `--note`, `--drop-note`); `/lda:resume` reads it to propose the next step.

---

## Project State

**Phase:** Phase 1 in progress: planning
**Next action:** Write the specs for every task

**Handoff Notes:**
- None

---

## Swarm Execution HUD
```
Progress Gauge: [----------------------------------------] 0%
Task Metrics:   0 / 0 Completed | 0 Active | 0 Pending
Active Nodes:   None
Last Event:     Initialization
```

---

## 1. Sub-Agent Task Dependencies DAG

The following task nodes must be executed concurrently where independent, or gated sequentially where dependencies exist.

Each task names the specification it implements, by the spec's `id`, and the storyboard steps of `DEMO_PLAN.md` it serves. This ledger is the only place where specs are linked to the storyboard: the specs themselves are self-contained and never refer back to it. When a storyboard step changes, find its tasks here to know which specs to revise.

- [ ] **Task 1:** [Task Title / Component Target]
  *   *Spec:* `SPEC-[TYPE]-[SLUG]` (`liferay/specs/[type-folder]/[file].md`)
  *   *Storyboard Steps:* [Scene / step numbers in DEMO_PLAN.md]
  *   *Assigned Sub-Agent:* `[sub-agent-name]`
  *   *Dependencies:* None
  *   *Status:* Planned
- [ ] **Task 2:** [Task Title / Component Target]
  *   *Spec:* `SPEC-[TYPE]-[SLUG]` (`liferay/specs/[type-folder]/[file].md`)
  *   *Storyboard Steps:* [Scene / step numbers in DEMO_PLAN.md]
  *   *Assigned Sub-Agent:* `[sub-agent-name]`
  *   *Dependencies:* Task 1
  *   *Status:* Planned

---

## 2. Execution Log

---
*Ledger Status: Active. Swarm, execute construction tasks based on this DAG and log progress status dynamically.*
