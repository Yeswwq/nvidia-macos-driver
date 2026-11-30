# Performance error notebook

Record validated failures here. Keep hypotheses separate from observed evidence.

## Case 1: native 620 `nv.h` used as a user-space header

- Symptom: an NVK/header probe fails with unknown `nv_file_private_t`, incomplete `nv_state_t`, and
  undeclared `NV_FLAG_CONTROL`/`nv_get_state_ptr_from_nvfp`.
- Root cause: the 620 kernel umbrella header declares kernel-only driver helpers. NVK needs the
  ioctl/NVOS ABI, not the kernel device helper layer.
- Disproved hypothesis: "all 620 headers are unusable in user space." The 620
  `nv-ioctl.h`, `nv-ioctl-numa.h`, and `nvos.h` compile independently.
- Safe adaptation: keep the user-space header baseline and apply only the RM interface change;
  verify the resulting layouts and constants against the 620 kernel headers.
- Evidence: E1 source probe, E2 component build.
- Residual risk: header/ABI validation does not measure GPU performance.
- Guard: do not include the kernel-only `nv.h` in NVK; keep the ABI comparison and build checks.

## Case 2: PerfPack binary overlay without an exact-version guard

- Symptom: source code is visible, but the release path installs prebuilt binaries after checking
  only that the base package's files exist.
- Root cause: no source revision or manifest binding ties the overlay to the installed driver.
- Disproved hypothesis: "MIT licence makes arbitrary binary overlay safe." The licence controls
  use, not ABI/version compatibility or install integrity.
- Safe adaptation: implement source changes inside the current build, with warning ceilings and
  focused tests. Package verification must cover exact hashes, dependencies, ownership and rollback.
- Evidence: E0 installer review.
- Residual risk: locally compiled candidates still require hardware validation.
- Guard: reject any release installation path that only checks filenames.

## Case 3: PerfPack's configuration path overwrites user settings

- Symptom: an installer replaces `nvrm610.conf` with a fixed global profile.
- Root cause: convenience tuning is implemented as file replacement rather than protected defaults
  or a dedicated personal override.
- Disproved hypothesis: "a full config replacement is harmless because it includes my settings."
  It deletes other settings and contradicts the project's preservation contract.
- Safe adaptation: keep performance toggles explicit; preserve user configuration through the
  project's installer and use one opt-in control at a time.
- Evidence: E0 script review.
- Residual risk: stale settings may still have to be migrated explicitly after a default changes.
- Guard: installer tests must verify preservation of user-owned configuration.

## Case 4: recycling a fence after a failed queue submission

- Symptom: a proposed fence pool returns a fence to reuse when `vkQueueSubmit` failed.
- Root cause: a failed submission does not prove the queue, driver, or GPU did not accept or observe
  the fence; its state is uncertain.
- Disproved hypothesis: "any allocated fence can be reset and pooled." Only a fence known to be
  complete on a healthy device can be reused.
- Safe adaptation: destroy a fence after an uncertain submit; recycle only normal completion on a
  still-live device; drain by destroy after device loss.
- Evidence: E1 policy/source test, E2 plugin build.
- Residual risk: fence recycling still needs an E3 long-running present and device-loss test.
- Guard: `tools/test_submit_fence_pool.py`.

## Case 5: thread-local cache without an invalidation epoch

- Symptom: a cache hit may return a bindless slot for a view whose global map entry was dropped or
  whose object address was reused.
- Root cause: thread-local state does not automatically follow global lifetime changes.
- Disproved hypothesis: "a view pointer is a stable infinite cache key." It is valid only while the
  global map still holds that exact key.
- Safe adaptation: publish an invalidation epoch before forget, acquire it on lookup, flush stale
  entries, and verify a hit is still present in the global map.
- Evidence: E1 standalone C model and E2 plugin build.
- Residual risk: a cross-thread GPU-lifetime test is still required.
- Guard: `tools/test_bindless_tls_cache.py`.
