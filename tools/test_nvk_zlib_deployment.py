#!/usr/bin/env python3
"""NVK's default release build does not import a compression library above its macOS floor."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / "build/build_nvk.sh").read_text()
fails = 0


def arm(name, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + name)
    fails += not ok


arm("target NVK does not link an incompatible external zlib", "-Dzlib=disabled" in source)
arm("target NVK disables optional zstd", "-Dzstd=disabled" in source)
arm("target NVK disables the compression-dependent on-disk cache", "-Dshader-cache=disabled" in source)
arm("the SDK is explicit on every target language and bindgen",
    source.count("-isysroot', '$APP_SDK") == 4)
arm("the native Mesa helper does not need an on-disk cache",
    source.count("-Dshader-cache=disabled") == 2)
print("PASS" if not fails else f"{fails} FAILED")
raise SystemExit(1 if fails else 0)
