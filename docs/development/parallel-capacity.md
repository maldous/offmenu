# Parallel capacity and task admission

Foo-local native Symphony has a **maximum of 64 sessions**, not a utilization
target. Windmill retains **16 service workers / 32 resource-declared jobs /
64 computation subprocesses per job**, with up to eight overhead processes.
The separate durable-platform cap remains eight; this policy does not configure
or verify that platform. Provider-session ceilings select a local maximum and
never establish vendor entitlement or guarantee available quota.

`tools/delivery/capacity-policy.json` opts into `observed-host-v1`. Each job's
CPU/RAM/I/O/output declarations are maximum thresholds, not presumed current
consumption or occupancy reservations. The unchanged coding/review declaration
is 1,000 millicores, 1.5 GiB RAM, one logical I/O unit and 512 MiB output. Work is
not relabelled as light to fit more sessions. Qualification declarations and
explicit profiles keep their actual contracts.

Admission checks the candidate maximum against actual shared host headroom:
MemAvailable minus eight GiB, free disk minus 70 GiB, physical CPUs minus four,
and the lane's per-job policy maxima. It does not sum all active maxima or deduct
a future idle native reservation from Windmill. Both lanes share the remaining
CPU affinity (27 CPUs on the observed 31-CPU host); OS scheduling distributes
actual work. CPU counts do not measure idle CPU or guarantee throughput. The
40 logical I/O units are request bounds, not device bandwidth or IOPS.

Native and Windmill supervisors retain per-job RSS/process checks. In observed
mode both stop owned work on sampled host memory pressure; native also reports
incomplete observations and host disk pressure, while Windmill retains its disk
floor and cleans children on observation errors. Cleanup proof is required
before lease release. Sampling is not instantaneous kernel isolation: admissions
can race future allocations, and synchronized peaks can outrun the sample.
64 default memory maxima total 96 GiB; admitting leases never guarantees all
64 jobs can reach those maxima together. No coding/model saturation run is
implied or needed by offline SQLite and small local child tests.

Provider freshness, exact scopes/ownership, immutable job/command/policy hashes,
32/64 slot counts, process limits, cancellation and unknown-effect holds remain.
Absent `resource_accounting` retains historical `reserved-maxima-v1` aggregate
reservation behavior. Unknown modes refuse. Policy selection does not rewrite
historical lease bindings/fingerprints or release unknown attempts.
[ADR 0004](../adr/0004-resource-aware-parallel-capacity.md) retains the original
partition provenance and the current direct-human correction. ADR 0010 records
the earlier weighted-reservation proposal, not the current accounting contract.

Root alone adopts coherent native and Windmill source/policy pins and verifies
the SSH jail's `/offmenu` backing path and readback. Source acceptance, installed
control, live execution and application acceptance are distinct. Existing
`execution.automatic_start: false`, production/CIX and source-rights holds stay.
No new credentials, paid provider, model run or fabricated workload follows.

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
blocks concurrency. Quota, current RAM, available CPUs, disk and I/O declarations
can reduce actual admitted work below the configured ceiling.

Legacy calls without `resources` retain two-slot/one-long-job compatibility.
They do not exercise the new resource-declared pool. Do not represent that mode
as thirty-two-way execution. Memory/process observation is sampled, and declared
resources require trusted callers; this is not hard cgroup enforcement.

Run the meaningful offline admission/lifecycle suite:

```sh
.venv-delivery/bin/python -m unittest discover -s tests/delivery -v
```
