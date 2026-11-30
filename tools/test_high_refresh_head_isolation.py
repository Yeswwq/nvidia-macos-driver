#!/usr/bin/env python3
"""A failed async flip on one display head must not force every other high-refresh head to copy."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / "kexts/NVRM/accel/nvrm-accel.cpp").read_text()
start = source.index("static NVIopAsync gIopAs[kNvMaxFB];")
end = source.index("static bool nvAccelIopAsyncStart(", start)
block = source[start:end]
fails = 0


def arm(name, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + name)
    fails += not ok


arm("async refusal state is indexed by display head",
    "gIopAsyncRefuseRun[kNvMaxFB]" in block and "gIopAsyncHeadOff[kNvMaxFB]" in block)
arm("a successful flip clears only its own refusal run",
    "gIopAsyncRefuseRun[head] = 0;" in block and "gIopAsyncRefuseRun = 0;" not in block)
arm("three refusals disable async only on the failed head",
    "++gIopAsyncRefuseRun[head] >= 3" in block and "gIopAsyncHeadOff[head] = true;" in block and
    "gIopAsync = 0;" not in block)
arm("new async work is skipped only for a stopped head",
    "gIopAsync && !gIopAsyncHeadOff[head] && pipe" in source)
arm("head indices are checked before indexing the arrays",
    "if (!gIopFlip || !fb || !s || head >= kNvMaxFB) return false;" in source and
    source.index("if (!gIopFlip || !fb || !s || head >= kNvMaxFB) return false;") <
    source.index("gIopAsync && !gIopAsyncHeadOff[head] && pipe"))

fixture = r'''
#include <cassert>
#include <cstdio>
enum { kNvMaxFB = 8 };
static int refusals[kNvMaxFB], off[kNvMaxFB], async = 1;
static void run(unsigned head, int shown) {
    if (shown) { refusals[head] = 0; return; }
    if (++refusals[head] >= 3 && async && !off[head]) off[head] = 1;
}
static bool can_async(unsigned head) { return async && !off[head]; }
int main(void) {
    run(0, 1); run(1, 0); run(1, 0); run(1, 0);
    assert(off[1] && !off[0] && can_async(0) && !can_async(1));
    run(0, 0); run(0, 0);
    assert(!off[0] && can_async(0));
    run(0, 0);
    assert(off[0] && !can_async(0));
    async = 0;
    assert(!can_async(2));
    puts("PASS: per-head refusal isolation and global async switch");
    return 0;
}
'''
with __import__("tempfile").TemporaryDirectory(prefix="nm-head-isolation-") as temp:
    path = Path(temp) / "t.cpp"
    path.write_text(fixture)
    exe = Path(temp) / "t"
    __import__("subprocess").run(["clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror", str(path), "-o", str(exe)], check=True)
    __import__("subprocess").run([str(exe)], check=True)
print("PASS" if not fails else f"{fails} FAILED")
raise SystemExit(1 if fails else 0)
