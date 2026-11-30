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


arm("target NVK does not require external zlib", "-Dzlib=disabled" in source)
arm("target NVK disables optional zstd", "-Dzstd=disabled" in source)
arm("the SDK is explicit on every target language and bindgen",
    source.count("-isysroot', '$APP_SDK") == 4)
arm("the native Mesa toolchain does not inherit unrelated compression fallbacks",
    'PKG_CONFIG_PATH="$NVK_PKG_CONFIG_PATH"' in source)
print("PASS" if not fails else f"{fails} FAILED")
raise SystemExit(1 if fails else 0)
