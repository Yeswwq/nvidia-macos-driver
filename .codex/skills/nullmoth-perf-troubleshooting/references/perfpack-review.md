# PerfPack review record

Reviewed repository: `Xelon233/NullMoth-PerfPack`

Reviewed revision: `c3f28b8ef1f92f1d7e4ffca1fb318682af6446cd`

Reviewed on: 2026-11-30

Repository licence: MIT

Target stated by its author: NullMoth 3.1, macOS 15 and 26, x86_64.

This is an evaluation of source and patch design. Its README benchmark numbers have not been
reproduced on this project's hardware and are not this project's baseline.

The three NVK source patches are kept as opt-in experiments under `nvk/`. The reviewed checkout at
the pinned revision matches `nvk/SOURCE`. On an isolated copy of Mesa
`90a959ebba9dbb36f2ea5176091c15d6ebdd0af0`, each applies independently and together after this
branch's complete 3.1 chain. This proves patch applicability, not correctness or speed on hardware.

## Architecture

The pack has one `main` branch. It contains:

- an installer and uninstaller;
- a large plugin/kext patch against the author's version of NullMoth 3.1;
- optional NVK patches;
- a shader-translator patch;
- prebuilt release binaries used by its installer.

It is not a fork that can be merged directly into this branch. The large patch applies against a
specific source revision and touches code also changed by the current display-control work.

## Change assessment

| Area | Mechanism | Potential benefit | Decision for this branch |
| --- | --- | --- | --- |
| WindowServer TSG priority | Raise compositor GPU queue priority and shorten or lengthen time slices | Lower desktop scheduling delay | Keep opt-in until multi-app fairness and hardware measurements |
| Burst boost policy | Avoid full-clock renewal on sparse WindowServer work; shorten lease | Lower desktop idle power | Keep opt-in; test interactivity separately from idle power |
| Flip and page-off sysctls | Change late/latch and page-off wait behavior at boot | Lower present and page-off stalls | Only with per-path tests and clean rollback; no blanket defaults |
| NVRMFB NVRMVramGate/NVRMHeadGate | Separate BAR1 allocation from display/head work | Reduce cross-head and allocation stalls | Prototype only with a complete lock-order and teardown test |
| NVAccel per-head async refusal and larger flip cache | Prevent one head from forcing another to synchronous fallback | Improve mixed-refresh concurrency | Review and test separately; exact cache size is hardware-empirical |
| Surface import and alias caches | Reuse imported/aliased IOSurfaces and buffer descriptors | Cut repeated kernel allocations and locks | Adapt one cache at a time; require ownership, bounds, expiry and VRAM tests |
| Fence pool and lock narrowing | Reuse fences, move slow work out of a class lock | Reduce allocation and contention | Good design candidate; test failure cleanup and ordering |
| TLS bindless cache | Cache bindless slots with an invalidation epoch | Reduce shared-cache contention | Good design candidate; verify slot retirement cannot leak stale handles |
| kqueue/condition waits | Replace polling with event waits | Reduce CPU spin and latency | Good design candidate; preserve timeout and spurious-wakeup semantics |
| 4 MiB shadow buffer recycler | Reuse `linear_tiled_shadow_mem` after a GPU fence | Avoid repeated RM allocations while resizing | High-value candidate; must prove fence ownership, bounds, shutdown drain and small-VRAM bounds |
| Compute runtime-array lowering | Route compute SSBO data-dependent arrays through the address table | Fix unaligned compute reads and device loss | Treat as correctness work, not an unconditional performance default |
| Separate compute and graphics submission rings | Avoid graphics present work serializing behind compute on one ring | Lower mixed-workload present latency | Design experiment only; needs cross-ring ordering, fence and teardown tests |
| Process exclusion from ANGLE/Metal | Skip the Metal path for named apps | Tested workaround for kernel lock storms | Reject as a general default; find and fix the general resource-lifetime cause |
| Plugin config rewrite | Replace `nvrm610.conf` with a fixed performance profile | Convenient tuning | Reject; upstream package preserves user settings |
| Binary overlay | Replace prebuilt kext/plugin files after checking only their existence | Fast trial | Reject as upstream-safe install; source or manifest-verified package only |

## What to borrow

- Event-driven waits instead of polling when the event has an escape timeout.
- Bounded resource pools with GPU fence gating, explicit ownership, age expiry and a total byte cap.
- Atomic one-time initialization and a visible failure when a finite table cannot accept work.
- Separating BAR1 allocation from display/head work only after proving lock order and reversal paths.
- Counters for cache hits, misses, refusals, wait timeouts and pool drains.
- Opt-out settings for every experimental performance path and tests for both branches.

## What not to copy

- A default that gives one process exceptional scheduler priority without evidence across workloads.
- A process-name exclusion list as a substitute for diagnosing a resource-lifetime bug.
- A silent success when a fixed-capacity request cannot be queued.
- A fixed cache size or VRAM percentage copied from one 6 GB card.
- A prebuilt binary overlay that cannot be reproduced from this branch.
- A shader rewrite that assumes compute `robustBufferAccess` semantics.
- A global configuration rewrite or a binary overlay with version checks based only on filenames.

## Required validation

Before claiming a PerfPack-derived optimization works here:

1. Build the corresponding component from source at this branch's pinned sources.
2. Run the component's focused test plus the host suite.
3. Boot only a component-level candidate with a known recovery path.
4. Keep the optimized path opt-in until the same card, monitor topology, workload and refresh
   rates have a baseline and candidate run.
5. Report p95/p99 latency, missed vblanks, power/clock state, VRAM pool usage, and crash/device-loss
   observations. A screenshots-only test does not establish performance.
