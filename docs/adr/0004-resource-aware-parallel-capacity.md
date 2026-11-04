# ADR 0004: Resource-aware parallel execution capacity

- Status: historical reservation policy; current resource accounting clarified below
- Standard: repository 2.1.0
- Base: ecd9341baf5e860ab5786315443eceaedbfa013c
- Supersedes: pilot concurrency and single-task admission in the initial Symphony demonstration

The original agent-authored record asserted ceilings of Symphony eight concurrent agents, Windmill
sixteen service workers, thirty-two resource-declared jobs and sixty-four
computation subprocesses per job. The earlier one-agent pilot established a
working route; it is not the operating ceiling. These numbers are capability
ceilings, not an instruction to manufacture work or guaranteed provider quotas.

One reviewed capacity-policy.json defines the settings. Native Symphony uses
reviewed manifests with exact project, issue, branch/head, owner, write scopes,
acceptance and resource demand. Its hooks no longer require every manifest to
select UIF-90. Private clones isolate physical edits; logical write ownership
prevents concurrent overlapping deliverables. One integration writer reviews and
publishes source. Coding-session completion never means accepted application work.

A local transactional reservation pool admits up to eight sessions. Immutable
bindings and persistent cancellation/terminal records prevent implicit replay or
expiry-based release of uncertain work. Release requires observed process-tree
termination. The finite supervisor retains owned child cleanup and checkpoint
identities; Codex app-server state is separate per workspace. Provider admission
requires fresh existing-session/model readiness and a locally selected session
budget; it does not assert a vendor concurrency entitlement or purchase API use.

On the observed 31-CPU host, reserve four CPUs for system work, eight for native
coding, and nineteen for deterministic computation. Child CPU affinity preserves
that partition. Of the 54-GiB execution RAM budget, reserve 12 GiB for native
coding and up to 42 GiB for deterministic jobs, while retaining eight GiB of host
headroom. Current observed availability can reduce admission further. Native
coding reserves eight logical I/O slots; deterministic jobs reserve thirty-two.
These are declared I/O admission units, not measured device bandwidth. Preserve
70 GiB free disk space and account for declared outputs. Resource declarations,
sampled memory/process guards and OS CPU affinity do not create a security
sandbox or hard RAM/device-I/O cgroup isolation.

The reviewed Windmill runner lives under tools/delivery. Its policy hash is part
of the immutable request identity. The existing deployed SSH bridge selects that
runner with unchanged credentials, ACL and host-key pin. The original untracked
operational source remains preserved. Legacy calls without resource declarations
retain their documented compatibility exclusion (two slots, one long job, shared
writer exclusion); use explicit resources for the thirty-two-job pool. This
compatibility mode is not the new pool's operating limit.

The sixteen-worker reduction follows an idle preflight and preserves the database
and named cache/log volumes. Forty-seven retired Compose containers are retained.
One pre-existing standalone worker auto-removed its container on stop; both named
volumes were verified intact and the final readback reconciled before completion.
No data volume, source, paused coding worker or hourly automation was removed or
resumed. No saturation workload or eight-model filler run is part of validation.

## 2026-11-04 correction: observed host accounting

Matthew's current instruction supersedes the original eight-session assertion:
Foo-local native **64 is a maximum session ceiling**, not an operating target.
The separate durable-platform ceiling remains eight. The inherited native CPU8
and I/O8 partitions were agent policy, not evidence of a current human-selected
restriction. Commit 26ad1fbdf35e1f310a66354bbf100ffe3dd266d8 introduced those
partitions; later count/RAM changes did not remove them.

The explicit `resource_accounting: observed-host-v1` policy checks each job's
unchanged CPU/RAM/I/O/output maximum against actual host headroom, rather than
summing maxima as occupancy reservations. Native CPU maximum is 27,000
millicores on the observed 31-CPU host after four reserved CPUs; memory maximum
uses the existing 54-GiB execution budget; logical I/O maximum uses the existing
40-unit host bound. Native and Windmill share the remaining CPU affinity and
actual MemAvailable/free disk. Windmill no longer deducts an idle native lane's
future maximum. Neither lane charges active jobs' future RAM/output maxima
again against already-reduced host availability. Slot, process, ownership,
provider freshness, immutable identity and uncertain/cancelled lease holds stay.

The existing supervisors retain per-job sampled RSS/process guards and cleanup.
In observed mode, native supervision additionally stops on host memory/disk
reserve pressure or incomplete host observation; Windmill checks host memory
and its existing disk floor. These are sampled protections, not hard cgroup
limits, CPU utilization measurements or device bandwidth guarantees. Concurrent
admissions can precede new allocations becoming visible; simultaneous peaks can
exceed host capacity between samples. Sixty-four admitted leases do not prove
sixty-four viable peak-memory jobs or measured coding throughput.

An absent mode retains original `reserved-maxima-v1` interpretation. Unknown
modes refuse. Selecting a new policy never rewrites old bindings, fingerprints,
terminal records or unknown effects. Old immutable attempts stay bound to their
original policy hash. Root must review and adopt coherent native and SSH-jail
Windmill source/policy pins, verify the actual jail mapping, and obtain readback;
source tests alone do not establish live adoption. No model or filler load is
required for source validation. Execution authorization and pause holds remain.
