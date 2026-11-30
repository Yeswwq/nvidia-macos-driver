#!/usr/bin/env python3
"""Optional PerfPack-derived NVK patches stay pinned, opt-in and provenance-checked."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NVK = ROOT / "nvk"
build = (ROOT / "build/build_nvk.sh").read_text()
source = (NVK / "SOURCE").read_text().splitlines()
revision = "c3f28b8ef1f92f1d7e4ffca1fb318682af6446cd"
names = ("nvk-power-sparse-submit", "nvk-ws-tsg-priority", "nvk-shadow-recycle")
upstream = dict(line.split() for line in (NVK / "PERFPACK-PATCHES").read_text().splitlines())
fails = 0


def arm(name, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + name)
    fails += not ok


arm("the source revision and MIT licence are pinned",
    source[0] == "https://github.com/Xelon233/NullMoth-PerfPack" and
    source[1] == revision and source[2] == "MIT")
arm("each optional patch records its exact upstream source file",
    set(upstream) == {f"{name}.patch" for name in names} and
    set(upstream.values()) == {"nvk-idle-power.patch", "nvk-tsg-ws-prio.patch", "nvk-shadow-recycle.patch"})
arm("optional patches are not in any default release chain",
    all(name not in line for line in build.splitlines() if line.strip().startswith("CHAIN=")
        for name in names))
arm("the build resolves optional patches without changing default inputs",
    '[[ "$p" != *.source ]]' in build and
    'url=${NM_SOURCE_BASE:-$src/raw}/${rev}/patches/$p.patch' in build and
    "raw=$(shasum -a 256 \"$x\"" in build and
    "expected=$(sed -n '1p' \"$NVK/${p%.source}.sha256\")" in build and
    "[ -n \"$expected\" ] && [ \"$raw\" = \"$expected\" ]" in build and
    "if [[ \"$p\" != *.source ]] && [ -f \"$origin\" ] && [ -f \"$hashfile\" ]; then" in build)
for name in names:
    patch = NVK / f"{name}.patch"
    digest = (NVK / f"{name}.sha256").read_text().strip()
    arm(f"{name} is a source patch with a provenance header",
        patch.exists() and "Adapted from NullMoth-PerfPack, MIT License" in patch.read_text()[:400] and
        revision in patch.read_text()[:400])
    arm(f"{name} has a 64-character SHA-256 pin",
        len(digest) == 64 and all(c in "0123456789abcdef" for c in digest))
print("PASS" if not fails else f"{fails} FAILED")
raise SystemExit(1 if fails else 0)
