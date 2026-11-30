#!/usr/bin/env python3
"""An opt-in compute ring cannot be enabled until graph separation, completion and recovery are covered."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
policy = (ROOT / "docs/PERFORMANCE-BRANCH.md").read_text()
review = (ROOT / ".codex/skills/nullmoth-perf-troubleshooting/references/perfpack-review.md").read_text()
nvk = (ROOT / "nvk/nvk-macos.patch").read_text()
fails = 0


def arm(name, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + name)
    fails += not ok


arm("the current NVK code exposes selectable queues but the policy does not mistake that for a separate ring",
    "queue_count = gq_count" in nvk and
    "Existing Vulkan queue creation alone is not enough" in policy)
arm("the design names graphics-vs-compute ordering", "graphics present work does not wait behind compute" in policy)
arm("the design requires both completion mechanisms", "semaphore/fence" in policy)
arm("the design requires a ring-specific failure and teardown test", "teardown/recovery under one ring failing" in policy)
arm("the design requires shared-resource correctness tests", "shared\n  resources between the two rings" in policy)
arm("the technical review lists this as an experiment, not a shipped optimization",
    "Design experiment only; needs cross-ring ordering, fence and teardown tests" in review)
arm("no compute-ring opt-in is advertised as already implemented",
    "NVK_COMPUTE_RING" not in policy and "NVK_COMPUTE_RING" not in nvk)
print("PASS" if not fails else f"{fails} FAILED")
raise SystemExit(1 if fails else 0)
