#!/usr/bin/env python3
"""nvSVPend creates its lock once, fails when the finite owner table is full and reports the refusal."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / "kexts/NVRM/accel/nvrm-accel.cpp").read_text()
start = source.index("static IOSimpleLock *nvSVPendLock()")
end = source.index("static void    *gNVSVRoot;", start)
svpend = source[start:end]


def arm(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    assert ok, name


arm("lock allocation uses atomic publication",
    "IOSimpleLockAlloc()" in svpend and
    "OSCompareAndSwapPtr(nullptr, lock, (void *volatile *)&gNVSVPendLock)" in svpend and
    svpend.index("IOSimpleLockAlloc()") < svpend.index("OSCompareAndSwapPtr"))
arm("all table users obtain the published lock through the one helper",
    svpend.count("nvSVPendLock();") == 2 and
    "IOSimpleLockLock(lock);" in svpend and
    "IOSimpleLockUnlock(lock);" in svpend and
    "IOSimpleLockLock(gNVSVPendLock)" not in svpend)
arm("a full table refuses the pending mark instead of reporting success",
    "else if (op == 1) r = true;" not in svpend and
    "OSAddAtomic(1, &gNVSVLockMiss);" in svpend and
    "return r;" in svpend)
arm("the dirty path does not allocate the lock itself",
    "if (!gNVSVPendLock) gNVSVPendLock = IOSimpleLockAlloc();" not in source)
print("PASS: nvSVPend atomic init and capacity refusal")
