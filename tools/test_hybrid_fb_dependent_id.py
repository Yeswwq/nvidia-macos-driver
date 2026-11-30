#!/usr/bin/env python3
"""Hybrid panel framebuffers (NMIntelFB, NMGopFB) set IOFBDependentID before IOFramebuffer::start (issue 555).

IOFramebuffer::start attaches a framebuffer to its shared controller only when the dependent ID already exists. Set
afterwards, the controller stays unset until open(), and the power change that registerPowerDriver() queues at the end
of start() takes the controller's lock through a null pointer. NVRMFB already sets it first.

   python3 tools/test_hybrid_fb_dependent_id.py [tree-root]
The negative control runs the same check on the pre-fix sources (git HEAD~ or a supplied old tree) and must fail."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
FILES = {"NMIntelFB": "kexts/NMIntelFB/intelfb.cpp", "NMGopFB": "kexts/NMGopFB/gopfb.cpp"}
fails = []


def arm(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        fails.append(name)


def start_bodies(src, cls):
    """Each `bool <cls>::start(` body, split at #ifdef branches so both start paths are checked on their own."""
    head = f"bool {cls}::start(IOService *provider)"
    i = src.index(head)
    end = src.index("\n}\n", i)
    body = src[i:end]
    if "#ifdef" in body and "#endif" in body:
        # NMIntelFB: the virtual panel path returns inside #ifdef ... #endif; the real panel path follows it
        a = body.index("#ifdef")
        c = body.index("#endif", a)
        return [body[a:c], body[c:]]
    return [body]


def ordered(body):
    """True when every IOFramebuffer::start call comes after both dependent properties are set."""
    if "IOFramebuffer::start(provider)" not in body:
        return None
    s = body.index("IOFramebuffer::start(provider)")
    def live_property(name):
        for line in body.splitlines():
            if line.lstrip().startswith("//"):
                continue
            if f'setProperty("{name}"' in line:
                return True
        return False
    d = body.find('setProperty("IOFBDependentID"') if live_property("IOFBDependentID") else -1
    x = body.find('setProperty("IOFBDependentIndex"') if live_property("IOFBDependentIndex") else -1
    return 0 <= d < s and 0 <= x < s


def check(read):
    results = {}
    for cls, rel in FILES.items():
        src = read(rel)
        for n, body in enumerate(start_bodies(src, cls)):
            r = ordered(body)
            if r is not None:
                results[f"{cls} start path {n}"] = r
    return results


def read_pre_fix(rel):
    """Read the order from before the dependent-ID fix.

    A linear or squashed checkout can lack the original first-fix commit. The
    test then builds a negative fixture from the current start body by
    commenting out the live dependent properties; this still verifies that the
    order check rejects the broken sequence.
    """
    cls = next(k for k, v in FILES.items() if v == rel)
    intro = subprocess.run(["git", "-C", str(ROOT), "log", "--format=%H", "-S", "IOFBDependentID", "--", rel],
                           capture_output=True, text=True, check=True).stdout.split()
    if intro:
        result = subprocess.run(["git", "-C", str(ROOT), "show", f"{intro[-1]}~1:{rel}"],
                                capture_output=True, text=True)
        if result.returncode == 0:
            return result.stdout
    src = (ROOT / rel).read_text(encoding="utf-8")
    i = src.index(f"bool {cls}::start(IOService *provider)")
    end = src.index("\n}\n", i)
    stripped = src[i:end].replace('setProperty("IOFBDependentID"', '// setProperty("IOFBDependentID"', 1).replace(
        'setProperty("IOFBDependentIndex"', '// setProperty("IOFBDependentIndex"', 1)
    return src[:i] + stripped + src[end:]


now = check(lambda rel: (ROOT / rel).read_text(encoding="utf-8"))
arm("three start paths were found (NMIntelFB virtual, NMIntelFB panel, NMGopFB)", len(now) == 3)
for name, ok in now.items():
    arm(f"{name}: the dependent ID and index are set before IOFramebuffer::start", ok)

ifb = (ROOT / FILES["NMIntelFB"]).read_text(encoding="utf-8")
panel = start_bodies(ifb, "NMIntelFB")[-1]
arm("NMIntelFB: a surface that will not map stops start before IOFramebuffer::start (no controller-less framebuffer)",
    panel.find("if (!fSurfMap) {") != -1 and panel.find("if (!fSurfMap) {") < panel.index("IOFramebuffer::start(provider)"))
PUBLISHERS = ("resumeCapture();", "tcStart();", "gDmcTarget = this;", "publishBacklight();")


def map_before_publish(body):
    """The surface map check returns before anything that publishes state other threads can reach."""
    m = body.find("if (!fSurfMap) {")
    return m >= 0 and all(body.find(x) > m for x in PUBLISHERS)


arm("NMIntelFB: the surface-map failure return comes before resumeCapture, tcStart, the DMC target and the backlight",
    map_before_publish(panel))
fail_ret = panel[panel.index("if (!IOFramebuffer::start(provider)) {"):]
fail_ret = fail_ret[:fail_ret.index("return false;")]
arm("NMIntelFB: a failed IOFramebuffer::start (after state is published) runs the shared unwind", "startUnwind();" in fail_ret)
unwind = ifb[ifb.index("void NMIntelFB::startUnwind()"):]
unwind = unwind[:unwind.index("\n}\n")]
arm("NMIntelFB: the unwind clears the DMC target under its lock, frees the blob, the Type-C timer, external heads, "
    "resume capture, the backlight and both mappings",
    all(x in unwind for x in ("IOLockLock(gDmcLock)", "if (gDmcTarget == this) gDmcTarget = nullptr;", "IOFree(fDmcBlob",
                              "thread_call_free(fTcTimer)", "nmhd_stop(&fHeads, &fHeadOps)", "fResumeOn = false;",
                              "thread_call_free(fResumeCall)", "fBacklight->detach(this)", "OSSafeReleaseNULL(fSurfMap)",
                              "OSSafeReleaseNULL(fMMIO)")))
stop = ifb[ifb.index("void NMIntelFB::stop(IOService *provider)"):]
stop = stop[:stop.index("\n}\n")]
arm("NMIntelFB: stop() uses the same unwind, so the two cannot drift apart", "startUnwind();" in stop)
def old_source(rel):
    """Read the revision before the first fix, found from history rather than a fixed commit.

    A shallow or squashed checkout may not contain the test's original commit,
    but it still contains the tagged release that predates the fix.
    """
    log = subprocess.run(["git", "-C", str(ROOT), "log", "--format=%H", "-S", "startUnwind()",
                          "--", rel], capture_output=True, text=True, check=True).stdout.split()
    rev = log[-1] + "~1" if log else "v2.8.1"
    return subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:{rel}"],
                          capture_output=True, text=True, check=True).stdout


# Negative control: the order from before the fix (map check after the DMC target and tcStart) must be caught.
first_fix = old_source(FILES["NMIntelFB"])
arm("negative control: the map-after-publish order before the fix is caught",
    not map_before_publish(start_bodies(first_fix, "NMIntelFB")[-1]))
nvfb = (ROOT / "kexts/NVRMFB/fb/nvrm-fb.cpp").read_text(encoding="utf-8")
arm("NVRMFB still sets its dependent ID before super::start (the reference order)",
    nvfb.index('setProperty("IOFBDependentID"') < nvfb.index("if (!super::start(provider)) {"))

# Negative control: the 2.9 order (properties after start) must be caught by the same check.
old_tree = Path(sys.argv[2]) if len(sys.argv) > 2 else None


if old_tree:
    old = check(lambda rel: (old_tree / rel).read_text(encoding="utf-8"))
else:
    old = check(read_pre_fix)
arm('negative control: the check fails on the old order (pre-fix sources)', bool(old) and not any(old.values()))
print(f"{len(fails)} failed")
sys.exit(1 if fails else 0)
