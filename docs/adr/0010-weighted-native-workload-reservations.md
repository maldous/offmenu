# ADR 0010: Weighted native workload reservations

- Status: proposed source change; independent review and Root adoption pending
- Scope: Foo-local native admission; durable-platform eight remains separate
- Extends: ADR 0004; retains its historical selection and verification evidence

The configured 64-session limit alone cannot admit more than eight native jobs
when every declaration must consume an integer I/O unit from an eight-unit
budget. Changing the count is insufficient. Increasing every host budget or
giving light jobs zero resource cost would hide that constraint.

Permit explicit positive I/O concurrency weights in exact eighths while keeping
the budget at eight. Retained integer reservations still consume their original
full weight, including cancellation-requested and uncertain leases. No binding,
fingerprint, terminal outcome or historical receipt is rewritten. The existing
resource field name `io_slots` remains compatible for integer callers. New
fractional declarations require the newly qualified source/runtime; old strict
readers refuse them rather than silently assigning a smaller cost.

Keep the native CPU partition at eight CPUs and host reserves at four CPUs,
eight GiB RAM and 70 GiB free disk. Propose moving 20 GiB of the existing 54 GiB
execution RAM budget from deterministic work to native work: native 32 GiB,
Windmill 22 GiB. This is a real partition tradeoff, not additional RAM or a
guarantee of current availability. Windmill's policy-derived memory admission
automatically uses the smaller remainder. CPU, I/O and service/job/process
ceilings on its path remain unchanged.

Keep heavy defaults at one CPU, 1.5 GiB, full I/O weight and 512 MiB output.
Define an explicit light reservation of 125 millicores, 512 MiB, one eighth I/O
weight and 16 MiB output. It must be selected by a qualified manifest or sealed
owner contract for bounded work that fits. Broad historical native RSS samples
do not qualify every workload for 512 MiB. No automatic profile selection or
relabeling of existing jobs is introduced.

With sufficiently fresh available resources, 64 light declarations use eight
CPUs, 32 GiB RAM and eight I/O weight; four heavy plus 32 light use eight CPUs,
22 GiB RAM and eight weight; eight heavy use eight CPUs, 12 GiB RAM and eight
weight. The global session/provider minimum, host memory/disk checks, immutable
ownership and lease lifecycle remain independent admission gates. The current
memory calculation deliberately remains conservative as resident usage grows;
these examples do not guarantee 64 resident processes on this host.

CPU declarations share the existing eight-CPU affinity partition; they are not
hard per-child quotas. RSS is sampled and an overshoot stops the owned tree.
I/O weight is cooperative scheduling demand, not measured device bandwidth or
hard isolation. Source tests exercise real isolated SQLite admission and mixed
resource refusal, manifest/owner validation, provisional refill and declaration
projection. They launch no provider or saturation workload.

Rollback selects the previous policy/source for new runtimes and keeps retained
leases under their original immutable bindings. Never rewrite a fractional
binding into an integer or replay a completed operation to migrate it. Root is
the sole integration/adoption writer; source review does not install this
proposal or change durable-platform controls, rights, CIX or production holds.
