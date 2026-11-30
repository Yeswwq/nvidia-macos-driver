#!/usr/bin/env python3
"""The project performance skill is present, actionable and keeps measured evidence separate from hypotheses."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".codex/skills/nullmoth-perf-troubleshooting"
text = (SKILL / "SKILL.md").read_text()
review = (SKILL / "references/perfpack-review.md").read_text()
notebook = (SKILL / "references/error-notebook.md").read_text()
policy = (ROOT / "docs/PERFORMANCE-BRANCH.md").read_text()
fails = 0


def arm(name, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + name)
    fails += not ok


arm("the skill has valid front matter and a direct objective", text.startswith("---\n") and
    "name: nullmoth-perf-troubleshooting" in text and "description:" in text and
    "Never turn a version change" in text)
arm("the documentation uses essential evidence levels and causal boundaries",
    all(s in text for s in ("E0", "E1", "E2", "E3", "E4", "NVRM / RM", "NVRMFB",
                             "NVAccel", "NVK", "Plugin", "Translator", "Package")))
arm("the skill requires correctness, fallback and hardware validation",
    all(s in text for s in ("use-after-free", "GPU fence", "opt-out", "full host test suite",
                             "p95/p99")))
arm("the reviewed performance repository is pinned",
    "c3f28b8ef1f92f1d7e4ffca1fb318682af6446cd" in review and
    "Xelon233/NullMoth-PerfPack" in review)
arm("binary overlays and config replacement are explicitly rejected",
    "binary overlay" in review.lower() and "configuration rewrite" in review and
    "overwrites user settings" in notebook.lower())
arm("the error notebook stores causes, tests and residual risk",
    all(s in notebook for s in ("Symptom:", "Root cause:", "Evidence:", "Guard:")) and
    "Case 4" in notebook and "Case 5" in notebook)
arm("optimization batches are sequential and baseline gated",
    all(s in policy for s in ("Batch 1", "Batch 2", "Batch 3", "Batch 4", "Batch 5",
                               "nvSVPend", "E4", "tools/test_nvaccel_svpend.py")))
arm("optional NVK experiments record source applicability without claiming runtime success",
    all(s in policy for s in ("90a959ebba9dbb36f2ea5176091c15d6ebdd0af0",
                               "source-applicability evidence only",
                               "NVK_EXTRA_PATCHES=\"nvk-shadow-recycle nvk-power-sparse-submit nvk-ws-tsg-priority\"")))
arm("the local nvSVPend change remains represented in the performance record",
    "atomic CAS publication" in policy and "512-owner" in policy)
arm("the next performance batch has explicit tests and remains unclaimed until hardware proof",
    all(s in policy for s in ("test_submit_fence_pool.py", "test_bindless_tls_cache.py",
                               "test_air_dis.py", "No E3/E4")))
print("PASS" if not fails else f"{fails} FAILED")
raise SystemExit(1 if fails else 0)
