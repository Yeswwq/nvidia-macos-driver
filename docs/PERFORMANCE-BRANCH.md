# Performance branch policy

The personal performance branch starts from `feature/native-display-controls` and may add reviewed,
toggleable optimizations. It does not replace the feature branch or the upstream release defaults.
Upstream updates remain the base; local performance work must stay in separate patches or files.

## Evidence levels

- E0: source review and a stated mechanism.
- E1: host/unit test or offline shader/header check.
- E2: component build with warning ceiling, dependency checks and ABI checks.
- E3: hardware run against a known installed build.
- E4: controlled A/B performance measurement on the same hardware and workload.

E0-E2 cannot be reported as an observed speed-up. Every result below starts at E0 until a test or
runtime log raises it.

## Intake from NullMoth-PerfPack

Reviewed revision:
`Xelon233/NullMoth-PerfPack@c3f28b8ef1f92f1d7e4ffca1fb318682af6446cd`.

It is MIT-licensed source with a release package that overlays prebuilt binaries. This branch does
not import those binaries and does not run its installer against a user's installation.

| Candidate | Mechanism | Risk | Batch |
| --- | --- | --- | --- |
| Event-driven waits | Replace polling spin with bounded kqueue/condition waits | Lost wakeup, shutdown hang | 2 |
| Atomic one-time init | Publish locks with CAS; never allocate races | Missing lock, silent failure | 1 (nvSVPend), then audit |
| Explicit capacity refusal | Return refusal when bounded tables fill | Silent drop or false success | 1 |
| Fence reuse | Pool completed VkFence objects, clean failed submissions | Use-after-free, stale state | 2 |
| Lock narrowing | Move buffer sync/submit preparation outside class lock | Ordering regression | 2 |
| TLS bindless slots | Cache a few slots with a generation epoch | Stale object/descriptor | 2 |
| Shadow-memory pool | Fence-gated, byte/slot-bounded, age-expiring recycle | GPU still using memory | 3 |
| Per-head async refusal | Isolate sync fallback to the affected head | Cross-head callback races | 3 |
| VRAM/presentation locks | Split display and BAR1 lock domains | Deadlock if lock order is not total | 4 |
| WindowServer TSG priority | Raise compositor queue priority | Fairness and starvation | 4 |
| Desktop boost tuning | Reduce full-clock requests from sparse work | Perceived latency regression | 4 |
| Compute runtime-array lowering | Use the address table for compute data-dependent arrays | Memory safety or device loss | 5 |

Batches are deliberately sequential. A batch must have its tests and rollback before the next one.

The imported NVK candidates remain opt-in:
`NVK_EXTRA_PATCHES="nvk-shadow-recycle nvk-power-sparse-submit nvk-ws-tsg-priority"`.
On 2026-11-30, each applied independently and in that order to an isolated copy of Mesa
`90a959ebba9dbb36f2ea5176091c15d6ebdd0af0` after the complete current 3.1 patch chain. That is
source-applicability evidence only (E0/E1); none is in the default chain and none is enabled in a
user package.

## Batch 1: fail-safe bookkeeping

Implemented `nvSVPend`:

- atomic CAS publication of the shared lock;
- refusal when the 512-owner table is full;
- bounded refusal counter for diagnosis.

The focused test is `tools/test_nvaccel_svpend.py`. This is a correctness and operability improvement,
not evidence that frame rate or power improves.

## Batch 2: host-side cache and wait work

Candidates: fence reuse, lock narrowing, thread-local bindless slots, kqueue waits and condition
variables. Each needs an ownership/failure test before the source patch is kept.

Implemented in source and component builds:

- AIR decoder wait: replace `waitpid(WNOHANG)` plus `usleep(10000)` with `kqueue`/`EVFILT_PROC`,
  keep the 20-second deadline and kill/reap on timeout or watch failure.
- submission fence reuse: a 64-fence process-local pool only for ordinary command-buffer submits;
  reset before reuse, destroy a fence whose queue-submit state is uncertain, and drain only by
  destroying when the device is lost.
- bindless lookup: a 16-entry thread-local cache guarded by a process-wide invalidation epoch;
  every cache hit is checked against the global key map so an address reuse cannot return a stale
  heap slot.
- NVK compute isolation: the source-level concept is to expose an opt-in compute queue and bind it
  to a separate NVK submission ring, so graphics present work does not wait behind compute on the
  same ring. It is not implemented here: it requires cross-queue ordering, semaphore/fence
  completion on both rings, teardown/recovery under one ring failing, and tests for shared
  resources between the two rings. Existing Vulkan queue creation alone is not enough.

Passing evidence: `test_air_dis.py`, `test_submit_fence_pool.py`,
`test_bindless_tls_cache.py`, the full host suite and a zero-warning plugin build. No E3/E4
present-latency or power result has been recorded.

## Batch 3: Vulkan resource reuse

Candidates: the bounded shadow-memory recycler and per-head async fallback. Both need real GPU
completion evidence and a drain test before they can be default.

## Batch 4: kernel lock and scheduling experiments

Candidates: separate VRAM/head gates, WindowServer queue priority and desktop boost tuning. These
remain opt-in until lock-order, fairness, mixed-refresh and power data exist.

## Batch 5: shader semantics

The compute runtime-array change is a correctness candidate. It needs SPIR-V semantic tests and
the affected application workload, not only a frame-rate benchmark.

## Acceptance rules

An optimization is enabled by default only when:

1. E0 identifies one causal resource or wait that is removed.
2. E1/E2 pass on the feature branch plus upstream base.
3. A focused test covers the fallback and a failure path.
4. E3 shows no regression, panic, timeout, GPU fault, or stale output.
5. E4 shows a repeatable benefit without degrading an unrelated workload.
6. Its switch and configuration do not overwrite user settings.

Otherwise, it stays behind an opt-in or remains a documented experiment.

## Measurement record fields

Create a record before testing:

```text
branch and HEAD:
candidate build hash:
installed build / package:
GPU, VRAM, BAR1:
macOS build:
display topology and refresh rates:
workload and duration:
baseline and enabled controls:
p50 / p95 / p99 frame or present time:
missed vblanks / fallback / timeout:
power, temperature, clocks:
VRAM and pool peak:
crash / panic / device loss:
result (E3/E4) and remaining risk:
```

## Rejected shortcuts

- A fixed process allowlist that disables Metal acceleration for named apps.
- A fixture configuration that replaces `nvrm610.conf` and erases the user's settings.
- A release overlay that verifies only that files with old names exist.
- A silent success when a hot-path cache has no capacity.
- A single-card or single-application optimization presented as a general fix.

The reusable failure notebook lives in
`.codex/skills/nullmoth-perf-troubleshooting/references/error-notebook.md`.

## Rollback

These changes are source changes in the branch, not installed system overrides. Until they have E3/E4
evidence, install only through the normal package build and restore the last working package if a
component causes a boot or desktop regression. The local user configuration must not be replaced by
an optimization installer.
