---
name: nullmoth-perf-troubleshooting
description: Diagnose and validate performance changes for this NullMoth NVIDIA macOS driver project. Use when investigating present latency, frame pacing, GPU idle power, VRAM pressure, shader compilation, NVK scheduling, NVRMFB/NVAccel locks, or when reviewing a performance patch before enabling it on a personal branch.
---

# NullMoth performance troubleshooting

Use measurement and component isolation. Never turn a version change, a clean build, or a single
benchmark into a performance conclusion.

## Start with the tree

1. Read `AGENTS.md`, `DEVELOPING.md`, and the component's own README or design note.
2. Record the current branch, `HEAD`, worktree changes, installed package version, macOS build,
   GPU model, VRAM size, BAR1 size, display topology, and refresh rates.
3. Separate source evidence from runtime evidence. The repository's build products do not prove
   the currently loaded kext, plugin, or Vulkan ICD.
4. Preserve user changes. Do not reset, checkout, delete, or rewrite unrelated files.

## Build the causal model

Map every experiment across these boundaries:

| Boundary | Questions |
| --- | --- |
| NVRM / RM | Is the bottleneck an RM ioctl, allocation, synchronization, or GPU clock policy? |
| NVRMFB | Is the display gate, per-head work, BAR1 budget, flip, cursor, or hotplug involved? |
| NVAccel | Is the IOSurface, page-off, flip completion, or accelerator lock involved? |
| NVK | Is the cost submission, allocation, scheduling, fence, cache, or shader compilation? |
| Plugin | Is it import caching, Metal command translation, synchronization, or process policy? |
| Translator | Is the generated SPIR-V wrong, or is the new path slower? |
| Package | Did the new enabled default, install path, signing, or config overwrite explain the result? |

State the expected mechanism before changing code: what work should disappear, what latency should
fall, what resource should stop growing, and which observable should change. If the mechanism is
not observable with existing counters or logs, add a bounded diagnostic before optimizing.

## Apply evidence levels

Keep these levels distinct in notes and reports:

| Level | Evidence |
| --- | --- |
| E0 | source inspection and causal hypothesis |
| E1 | host/unit test or offline protocol test |
| E2 | actual component build with warnings and ABI checks |
| E3 | hardware run with the build identity and clean logs |
| E4 | controlled before/after benchmark under the same workload and hardware |

Only E3 and E4 prove a runtime performance result. A source patch, unchanged exports, or unit test
must remain E0-E2 even when it looks compelling.

## Run a controlled experiment

1. Establish a baseline using the same branch's default build.
2. Change one component and one optimization at a time.
3. Keep GPU model, clocks or power policy, resolution, refresh rates, connected monitors, app
   version, cache state, student condition, and measurement duration the same.
4. Test an opt-out control when the feature has one. This proves both the optimized and fallback
   paths.
5. Measure:
   - mean and p95/p99 frame time or present latency;
   - missed vblanks and sync fallbacks;
   - GPU temperature, power, and clocks;
   - VRAM and BAR1 reserved, mapped, or pooled bytes;
   - allocation and RM ioctl counts where available;
   - shader compile and first-use time;
   - crashes, panics, device-loss, timeout, and stale visuals.
6. Repeat the test on each claimed display topology. A single 60 Hz desktop does not validate
   mixed-refresh dual-monitor behavior.

Do not compare an old prebuilt package with a newly compiled binary unless the candidate version,
build flags, configuration, and enabled defaults are also isolated.

## Preserve correctness before speed

A faster patch is invalid if it causes any of these:

- use-after-free, double-free, or lost wait;
- allocation reuse without a GPU fence guarantee;
- relaxed lock ordering without a global ordering proof;
- silent retry/queue drops on capacity exhaustion;
- different shader semantics from the requested Vulkan/Metal behavior;
- changes that apply only to the selected process, card, monitor, or app;
- an enabled-by-default policy that steals priority or clocks from other workloads.

Apply these checks:

1. Trace every resource lifetime from allocation to GPU completion to reuse or destruction.
2. List every lock and define a total order. Search both directions for cycles.
3. Prove each cache has ownership, invalidation, generation, and shutdown semantics.
4. Bound every pool by bytes and entries, expire idle entries, and drain it at teardown.
5. Keep optimized and fallback paths testable. Make the fallback available through a documented
   setting, not by editing a generated or overwritten config.
6. If a patch uses an exact-size `patch -p` chain, fail on rejects and pin its upstream base.
   Prefer source in this tree over fragile version-specific binary overwrites.

## Review defaults and installation

The upstream development rules require general behavior and explicit failure. Before adopting a
performance pack default:

- Check whether it changes scheduler priority, clock policy, shader behavior, or VRAM limits for
  all processes.
- Check whether it overwrites an existing user config or saves binaries without a verified package
  manifest.
- Verify that the installer validates the exact version, file ownership, signatures, kernel
  collection, and rollback.
- Keep feature toggles explicit and upstream-safe. Do not adopt process-name allowlists or
  monitor-model exceptions without a general condition and tests.

## Use the PerfPack review record

Read `references/perfpack-review.md` when evaluating or extending work derived from
`Xelon233/NullMoth-PerfPack`. It records the analyzed revision, the per-change assessment, and the
evidence still required. Do not copy its claims as measured results for this tree.

## Record a troubleshooting case

After a real failure, append a compact entry to `references/error-notebook.md` with:

- symptom and scope;
- root cause;
- the disproved hypothesis;
- reproducer or test;
- minimum safe fix;
- evidence level;
- regression guard;
- unsupported conclusion or residual risk.

Use sanitized data only. Never copy credentials, personal data, serial numbers, or raw user logs.

## Exit criteria

Return a conclusion only when:

- the causal hypothesis matches the measured observable;
- the candidate build and the loaded build identities are known;
- correctness tests and the project's full host test suite pass;
- the performance comparison is level E3/E4, or the report explicitly says it is not yet measured;
- upstream compatibility and rollback remain intact;
- remaining hardware validation is named rather than implied.
