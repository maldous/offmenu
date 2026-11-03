# Parallel capacity and task admission

The selected Foo-local native session count ceiling is **64**. Windmill retains
its separate **16 / 32 / 64** worker, job and subprocess settings:

| Layer | Configured ceiling | Enforcement/evidence |
| --- | --- | --- |
| Foo-local native Symphony | 64 sessions | capacity-policy.json, generated native workflow, reservation pool and exact manifest admission; unchanged resource budgets can bind earlier. |
| Windmill service | 16 workers | Existing Compose override replicas plus running-container/heartbeat readback. |
| Resource-declared Foo jobs | 32 | Reviewed windmill_runner.py slots and aggregate reservations. |
| Computation/job | 64 subprocesses | Declared ceiling, plus at most eight overhead processes; sampled descendant/RSS guards. |

The separately requested durable-platform cap remains eight. This source change
does not configure or verify that platform's control; it changes only Foo-local
native admission. Subscription usage
windows are also separate from session concurrency and from paid API entitlement.

`tools/delivery/capacity-policy.json` is the reviewed source of settings.
[ADR 0004](../adr/0004-resource-aware-parallel-capacity.md) records the historical
eight-session selection and budget partitions. The 2026-11-04 direction replaces
only the Foo-local session count and local provider-session budget with 64.
Native CPU remains 8,000 millicores, RAM 12 GiB and I/O eight units; each default
job still reserves 1,000 millicores, 1.5 GiB and one I/O unit. Thus eight default
jobs fill those budgets, and even lighter jobs retain the eight-unit I/O bound.
Host reserves remain four CPUs, eight GiB RAM and 70 GiB free disk. The local
provider-session ceiling is a selected budget, not measured vendor entitlement.
No 64-session saturation or provider run is implied. Existing automatic execution,
integration, schedules and telemetry permissions remain unchanged. Existing
Codex/Antigravity allowances and OpenRouter
free models are authorized; this implementation selects the existing Codex
ChatGPT session route and configures no alternative paid API provider.

## Native tasks

Create a reviewed private JSON manifest, then prepare a new finite runtime:

```sh
.venv-delivery/bin/python tools/delivery/symphony_launch.py prepare --runtime /home/user/src/offmenu-data/runtime/SELECTED-RUN --model gpt-6.1-sol --manifest /private/reviewed-tasks.json
```

Manifest version 1 contains `branch`, `base_revision`, the exact OffMenu
`project_id`, a selected Linear `label`, and `tasks` keyed by exact issue
identifier. Each task declares `issue_id`, `owner`, `purpose`, `allowed_paths`,
`acceptance`, `attempt_limit`, and resources (`cpu_millis`, `memory_bytes`,
`io_slots`, `output_bytes`). Up to 64 disjoint tasks may pass the session-count
check, subject to the independent provider and resource limits above; longer
reviewed queues may contain more tasks. The existing native
tracker uses Linear, while local LangGraph execution remains independent of it.

`run` additionally requires the existing credential-injected environment and
`--inference-authorized`. That flag records established authority; it cannot
bypass platform approval or create provider entitlement. Fresh session/model
metadata and a local provider-session budget govern admission. Account/quota
metadata may be unavailable; do not invent a balance or guarantee 64 provider
turns. Provider errors, uncertain effects and exhausted attempts require explicit
outcome review rather than automatic task-ID replacement.

```sh
.venv-delivery/bin/python tools/delivery/symphony_launch.py cancel --runtime /home/user/src/offmenu-data/runtime/SELECTED-RUN
```

Cancellation records intent and closes admission. The owned process tree must be
observed stopped before reservations are released. Source output is checked
against the exact allowed paths and remains unaccepted until integration review.

## Windmill jobs

The existing deployed path remains `u/admin/foo_jobs_20261027`. Supply explicit
`resources` for pool admission: `workers`, `overhead_processes`, `cpu_millis`,
`memory_bytes`, `output_bytes`, `read_roots`, `write_roots`, and optional
`io_slots` (defaults to one). Requests retain exact job/command/runner/policy hashes.
Read/write roots must be canonical within `/offmenu`; overlapping mutable scope
blocks concurrency. Quota, current RAM, reserved CPUs, disk and I/O declarations
can reduce actual admitted work below the configured ceiling.

Legacy calls without `resources` retain two-slot/one-long-job compatibility.
They do not exercise the new resource-declared pool. Do not represent that mode
as thirty-two-way execution. Memory/process observation is sampled, and declared
resources require trusted callers; this is not hard cgroup enforcement.

Run the meaningful offline admission/lifecycle suite:

```sh
.venv-delivery/bin/python -m unittest discover -s tests/delivery -v
```
