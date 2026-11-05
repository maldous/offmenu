# Canonical V1 adoption operator

`native_adoption_operator.py` is the single fixed Git-backed Root program.
Root executes its unchanged approved bytes with `-I -S -B`; operation and phase
Refs are separate data. There is no generated Root program, callback, source
version adapter, old-body conversion or alternate payload reader. Maintained
application semantics run only in the separate fixed UID1000/984 actors.
The Root module's top-level imports are standard library only; `ast` parses
reviewed source as data and never imports or executes that application source.

The guarded public `execute(operation_ref, phase_ref)` first requires actual
UID/EUID0, qualifies the original operation/phase, accepted source package,
mechanism pins, fixed current-owner binding, Python and explicit selected
alignment through `_root_context`, and admits only prepare/apply purposes.
It then runs the same fixed transaction tested internally. The public parser
passes exact JSON Ref objects using `--operation-ref`, `--phase-ref`, `--execute`.
`--render` returns the unchanged source Ref, data Refs and isolation flags;
`--inspect` is UID1000-only; `--reconcile` is a separate read-only Root purpose.
Source implementation and passing tests do not authorize an actual invocation:
complete independent source review, exact accepted SDK joins, current operation
input/permissions and actor/kernel/host qualification remain separate.

## Source and mutable-data custody

Source observations and trusted Git evidence have separate purposes in the
existing V1 fields. `gitEvidence.source_root` is the bounded user candidate tree
below `/home/user/src`; its bytes are untrusted observations compared with exact
accepted Git objects. `gitEvidence.repository` is explicit and independent, and
must equal `gitIndex.repository`. It never defaults to the observation tree.
Before every sealer Git command, qualify the repository and all ancestors as
canonical, Root-owned, nonwritable by group/other and ACL-free. Qualify the physical
Git metadata, config and object store too; refuse redirected, shared, shallow or
promisor evidence stores. Network and lazy fetch remain disabled. The operator's
separate staged-source alternate purpose does not make a user-controlled evidence
repository acceptable.

The SDK must apply that evidence policy before its first Git subprocess, not
only in a later `package_sources` call. Establish sealed source, approval and
actual mechanism-byte pins before executing approved validation code; an early
import of unapproved code is not a custody fix. A later refusal cannot qualify
an earlier Git read.

The actual protected binding still fixes the installed source and runtime paths.
Mutable application data is not immutable Root code or approval metadata. Any
data access must have an explicit binding/configuration-derived purpose, exact
approved destination and applicable source/hash/permission evidence. State,
selected records, bound catalog, template and the actual lock locations must be
accounted for individually; `protected=False` and a home-directory prefix are
not trust grants. Keep immutable code, Git, configuration, publisher and approval
custody strict. Do not relocate the runtime or change home ownership to pass a
check.

Data effects require no-follow directory-FD anchoring, actual namespace/file
identity checks, fixed approved relative destinations, whole-state and metadata
comparison, and the existing three locks and quiescence conditions. The two
application coordinator locks are exactly UID/GID1000, mode0600 or0664; the
publisher repository lock remains Root-owned. Kernel proof rows keep the ordered
closed five fields and UIDs1000/1000/0. The observer and SDK independently join
these roles to the fixed binding and paths; the observing actor remains UID0.

The data writer holds a no-follow original FD and a Linux read lease, then uses
`renameat2(RENAME_NOREPLACE)` to capture the actual named prestate in a
deterministic create-only Root0700 child of the existing operation directory.
It compares the captured inode, complete original bytes and metadata under the
lease before publishing the staged candidate at the anchored original basename,
again with NOREPLACE. Original and candidate retain their data ownership. A read
lease excludes conflicting writable handles; it does not exclude renames.

This is a two-step capture/install with an explicit absence window, not an atomic
content CAS. A substituted prestate is captured and held; a concurrent creation
in the window wins and is not overwritten. Failed or uncertain prefixes retain
the capture, candidate and original attempt for read-only reconciliation, with
no automatic repair, replay, rollback, start or zero-effect claim. Post-install
bytes and metadata must also match. Qualify actual CAP_LEASE, the single-threaded
signal context, private directory custody and cross-directory rename support;
equal filesystem device numbers alone do not prove rename compatibility. An
unsupported lease or EXDEV holds without a weaker fallback.

Source fixtures do not qualify an actual Root evidence repository or runtime.
Root must separately qualify actual paths, required baseline/target objects,
permissions and namespace facts before an operation. After accepted source
changes, measure the composed commit/tree and all eight mechanism pins before
authoring fresh package, acceptance, readset or operation references. Preserve
original source, Source7/150 evidence, before-state and unknown outcomes.

## Original graph and preparation

Only direct canonical V1 operation/current-facts/target-proposal/source-package
records are inputs. The operation has its original fifteen fields and eight
mechanism pins. Before configuration, policy and template bytes remain opaque
observations; separately authorized V1 declarations provide their meaning.
Preserve the complete original state, ordered grants, unknown fields, roles,
profiles, original source/identity/generation and unrelated work. Reviewed
selected state changes are confined to the finite owned header pointers and
exact corresponding selection bodies. Missing authority or unknown selected
meaning refuses, without a global historical-work gate.

Original task Source7 is exactly repository/head/tree/branch/checkout/accepted/ref.
It remains distinct from native handoff source
repository/branch/base/head/tree/target/policy_sha256. No record is converted
between these domains. The fixed semantic actor checks actual original readers,
source and generation. Native generation remains null, not an invented retained
intake generation. Original raw intake capture has exactly six existing parts:
spec/authority/intent/result/output/pool. Its original F-bound typed proof is
sealed later in forward reference order and is never relabelled through a cut.

Early assets preparation precedes late binding data. Retain the exact original
closed sixteen-field install manifest:
version/kind/operation/phase/source_package/target_proposal/current_facts/source/
authority/copy_readset/seal_receipt/current_binding/runtime/before/files/
publisher_configuration. Each file row has exactly
purpose/identifier/source/destination/uid/gid/mode. Sources are actual qualified
raw staged bytes, including original selection encoding, not Root JSON encoders.
The canonical runtime-fact discriminator is `review-template`, despite the
internal current-facts key `review_template`.

Root independently checks copy authority, limits, static/Git/import bindings,
original seal/readset and actual metadata. Fixed destination paths derive from
the actual protected binding/configuration, never byte-source snapshot paths.
Runtime-state lives at that binding's runtime/current-owner.json, not the global
runtime parent. No missing metadata defaults or generic publisher row is allowed.
A separate explicit six-field prepared binding is qualified independently.
Late Root evidence stays outside the frozen staged child; the only staged late
binding output has its fixed data purpose. Do not rerun the initial inventory
against later outputs or widen the sealer to ignore extra files.

## Actual actors and selected reader evidence

UID1000 measures Python, runtime, original intake and seven consumers; UID984
with GID976 measures the publisher. Root retains the actual PID/exit/wire/stdout
hash domains, seals raw bytes, then composes separate typed proofs. A JSON
actor_uid declaration does not substitute for actual transport or kernel facts.
Freshness and actual policy expiry are checked, including before effects.

The selected901 measurement witness always has exactly
record_fingerprint/observed/reader/observation. Prepared reader is
`prepared-target-selection-bytes`; observed is the original target selection-map
Ref and all three selected readers are not-executed. Actual baseline/installed
reader is `CurrentWork.readonly-selected-context-unit`; observed is the actual
individual selected-record Ref. Root reopens its raw bytes and checks the full
body against the selected map and reviewed fingerprint.

Observation has its exact selected purpose, authority, original identity/source,
observer epoch, context source and closed selection/context/unit outcomes.
Root checks the declared stage table and all original provenance joins exactly.
Metadata recovery can retain an explicitly declared held outcome; it never
becomes current-effect admission. A changed reason, malformed outcome,
undeclared error, wrong source/project or substituted provenance refuses. The
SDK independently checks actual reader behavior and read-only full state.

## Source-qualified stopped cut

Keep original observed F, original prepared T0, selected header, early manifest,
and prior F intake proof immutable. Normal shutdown may persist Q different
from F. Root stops the service under the admitted original operation, holds the
three existing lock FDs and observes inactive/dead MainPID0, empty cgroup/owned
children, read-only Pool inflight0, lease digest and actual lock identities.
Q is captured in full, with metadata and lock/lease stability checked around the
capture. Root derives complete TQ before reading installed state.

The existing kernel_before proof's evidence points to kindless CLOSED raw data
with exactly nine Ref fields: operation, attempt, selected_header, early_manifest,
initial_state, initial_target_state, quiescent_state, installed_state,
kernel_observation. The last retains the unchanged actual kernel observation;
lease evidence stays separately joined in the existing proof. Kernel-after keeps
its original raw-observation purpose. No new kind, schema slot, phase or mode
exists, and malformed cut data never falls back to the after purpose.

Root reopens/hashes the exact operation-derived original attempt as Root0400 and
checks its full body, phase/source/preparation/manifest/binding/publisher joins.
UID1000 treats that Ref as opaque provenance with lexical/public joins only.
No recursive opener, permission increase, public copy or second attempt is
allowed. Public cut/kernel/lease/F/T0/Q/TQ metadata stays Root0444. Actual
privileged execution evidence remains separate from public JSON custody.

`qualify_stop_sources(source_pins, source_bytes)` qualifies one reviewed
stop-persistence closure. Both complete actual baseline blobs must match the
true original config's full-file pins and immutable Git objects. Adapter imports,
complete _run, CurrentWork.save/observe/private, file_sha and read_record retain
one reviewed AST meaning. Explicit duplicate/binding/method/global replacement
refuses. The complete symphony_workspace.py dependency stays pinned at SHA256
8793d71670c08782ef43639859920fa4fb9bef9a1f66deb59cec9ec63c0bd850.
This is neither a head dispatch table nor a Python sandbox/source approval.

Root uses the already bound independent package.git_evidence.repository to
reopen baseline HEAD's tree/blobs and also checks actual installed HEAD/tree/
filesystem before capture. Later installed checks reopen those same immutable
baseline blobs after the installed directory changes. The next operation uses
its own actual baseline and true raw pins. Old5b8 adapter0691 and target5bf
adapter8cf qualify through the same persistence closure, without reusing old
maps. Changed or unavailable persistence code holds, including inactive cases.

For active shutdown F must identify the actual before-stop PID and stopped=false.
Only the final observe pass's exact three attempt-record names may be added from
independently reopened original runtime paths/raw hashes/bodies. Retained
observations cannot be rewritten. Then stopped=true and the source's exact
computed child_cleanup_proven are checked. All other complete state remains
exact, including history, unknowns, UUIDs, ownership, source and permissions.
Unexplained concurrent progress/history extension is unsupported and holds.
An initially inactive owner requires Q==F. TQ deep-copies Q and changes only the
original reviewed finite pointers to their actual T0 after-values. Encoding is
json.dumps(value, indent=2, ensure_ascii=True, allow_nan=False) plus LF, retaining
sealed input object order. No installed bytes choose expected values.

Actual post-stop old-source Q runtime/settings/seven qualification completes
BEFORE source/runtime/publisher writes, using the same validated kernel_before.
This is a new Q observation, never a relabelled early F proof. Prepared stays T0;
there is no post-cut prepared or Q-bound prior-original alternative.

## Installation, activation and reconciliation

Only the effective state tuple changes: source=TQ, same fixed destination with
TQ raw SHA, before=whole Q plus captured inode/uid/gid/mode/attributes. Keep the
original manifest exact, including in-memory row aliases, and every nonstate
row unchanged. The writer independently validates the cut/effective tuple,
compares whole Q and full metadata, and captures the actual named prestate under
the read lease before the create-only TQ install described above. It reopens TQ
for exact readback. Drift holds with the observed prefix; there is no recapture,
rebase or rollback.

Preserve both original source closures and before bytes. The only private
publisher writer is its fixed source-pinned child with the closed five-key
original operation/phase/before-evidence/hash/three-FD ABI. Old private config
is retained opaquely Root0400 at its fixed path, never parsed by the generic
runtime writer. Credential/key/install-receipt/claim effects are outside this
route. Every installed Python/runtime/publisher/settings/seven/intake phase
carries the SAME sealed kernel_before; Root independently derives expected TQ
for its raw sample checks. The SDK independently materializes the same purpose;
only state-header recovery.whole_state_sha256 expectations depend on the cut.
All other axes, selection/source/permission joins and selected901 remain strict.

One durable original intent precedes stop/effects. Unknown stop, code/runtime/
publisher prefix, intake, start or readback outcomes retain that attempt and
completed prefix. Exceptions never restart, replay, roll back or change UUID.
Only successful installed qualification permits lock release, guarded start,
actual active PID/source/config readback and activation receipt.

Completed public execute is read-only reconciliation of the original receipt,
current source/config/selected identity and genuine active PID. Later unrelated
progress/PID changes do not rerun historical TQ snapshot qualification or create
new admission. A later source upgrade or selected drift holds original noop.
The existing native_harness_upgrade.py remains EXACT Root5bf code/API, including
contract_alignment guards/current observation. It emits no new native-guard
intent purpose. Canonical V1 actor/Root transport lives in the standalone
operator; there is no ABI adapter or new historical-payload mode.

## Scoped verification

Tests retain all84 Root5bf upgrade methods, unchanged owner126 detection class
assertions, and separate original-receipt checks. Canonical tests exercise the
actual standalone guard/transport directly. Actual temporary cut bytes, CAS,
source swaps, immutable receipts and Git objects have explicit Root/actor/service
custody seams. Public function/parser routes are tested without launching an
actual Root command. They cover actor/context/ref/phase refusal, preparation,
complete transaction order, unknown-prefix no-replay and completed read-only noop.

The repeated source regression uses actual local5b8/5bf Git objects, real temporary
independent/installed repositories and actual two-file source closure. It qualifies
two consecutive active transitions, with the second baseline equal to the first
installed head/SHA8cf; Git/blob/filesystem/AST checks are not mocked. Negative
cases include stale old pins, changed dependencies/bindings/imports, wrong tree
and filesystem drift. Lifecycle state is synthetic, not a full live upgrade.
The retained extracted old shutdown regression is similarly source/synthetic
metadata evidence, not full coordinator/actor/kernel/host acceptance.

Use the pinned delivery Python and explicit test-only schema/contract-impact
source selections. Those selections never become production loaders. Final
source/SDK composition review and actual operation qualification remain required
before Root constructs final-H/current data or performs any admitted effect.
