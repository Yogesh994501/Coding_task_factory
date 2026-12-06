# Coding Task Factory — Validation & Mutation Evidence Report

- **Generated At:** `2026-12-06T18:43:47.428783+00:00`
- **Target Repository:** `pallets/click` (`https://github.com/pallets/click`)
- **Baseline Tag / Commit:** `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)
- **Harbor CLI Version:** `0.25.0`
- **Docker Daemon Available:** `False`
- **LLM Provider / Model:** `nvidia` / `nvidia/nemotron-3-ultra-550b-a55b`
- **Validated Tasks:** `5 / 5`
- **Rejected / Repaired Attempts Logged:** `1`

## Task Validation Matrix

| Task Slug | Variation Axis | Harbor Lint | Backend | NOP Reward | Oracle Reward | Regression | Feature | Mutation Kill Rate | Attempts | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| `mutually-exclusive-option-groups` | CLI Parsing & Option Interaction | PASS | `local_worktree_fallback` | `0.0` | `1.0` | `12/12` | `13/13` | `3/3 (100%)` | 1 | **VALIDATED** |
| `structured-paramtype-union` | Custom ParamType & Coercion | PASS | `local_worktree_fallback` | `0.0` | `1.0` | `12/12` | `13/13` | `2/2 (100%)` | 1 | **VALIDATED** |
| `group-command-lifecycle-hooks` | Group Routing & Lifecycle Hooks | PASS | `local_worktree_fallback` | `0.0` | `1.0` | `12/12` | `6/6` | `3/3 (100%)` | 1 | **VALIDATED** |
| `layered-default-map-resolution` | Context / Env / Default-Map Resolution | PASS | `local_worktree_fallback` | `0.0` | `1.0` | `18/18` | `17/17` | `3/3 (100%)` | 1 | **VALIDATED** |
| `structured-help-section-groups` | Formatting / Help / Shell Completion | PASS | `local_worktree_fallback` | `0.0` | `1.0` | `12/12` | `9/9` | `3/3 (100%)` | 2 | **VALIDATED** |

## Rejected & Auto-Repaired Attempts

- **structured-help-section-groups** (attempt 1, `validator_and_mutation_gate`): Baseline (nop) reward must be 0.0, got 0.1 — *Action:* Repaired isolated test suite so all feature tests fail on baseline (removed/rewrote 1 baseline-passing tests)

> **Note on Docker Execution:** Docker daemon was not available on the host during this run, so `harbor lint` ran via Harbor v0.25.0 directly and behavioral `nop`/`oracle`/mutation verification executed inside isolated local git clones (`local_worktree_fallback`). To execute the full containerized Harbor matrix, start Docker and run:
> ```bash
> harbor run -p output/tasks/<task_slug> -a nop -k 1 -o output/harbor_runs --no-delete -y
> harbor run -p output/tasks/<task_slug> -a oracle -k 1 -o output/harbor_runs --no-delete -y
> ```
