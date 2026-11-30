#!/usr/bin/env python3
"""Mesa's native shader tools bind Objective-C to Xcode clang while the LLVM 22 library remains on NVK_PATH."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / "build/build_nvk.sh").read_text()
start = source.index("H=$OUT/host")
end = source.index("export PATH=\"$H/bin:$PATH\"", start)
block = source[start:end]
fails = 0


def arm(name, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + name)
    fails += not ok


arm("every native Mesa language compiler is explicitly Xcode's",
    all(f"{k}=/usr/bin/{v}" in block for k, v in
        (("CC", "clang"), ("CXX", "clang++"), ("OBJC", "clang"), ("OBJCXX", "clang++"))))
arm("the Xcode compiler override applies to mesa_clc setup", "meson setup \"$OUT/clc-native\"" in block)
arm("LLVM remains enabled through the explicit NVK toolchain path", "NVK_PATH" in source and
    "-Dllvm=enabled" in block)
arm("the target toolchain carries the current macOS SDK explicitly",
    "APP_SDK=${NVK_MACOS_SDK:-$(xcrun --show-sdk-path)}" in source and
    source.count("-isysroot', '$APP_SDK") == 4 and
    "bindgen_clang_arguments" in source)
arm("optional zlib and zstd stay out of the target dylib", "-Dzlib=disabled" in source and "-Dzstd=disabled" in source)
arm("the native tools are built only once and then supplied through PATH",
    "if [ ! -x \"$H/bin/mesa_clc\" ]" in block and
    "export PATH=\"$H/bin:$PATH\"" in source)
print("PASS" if not fails else f"{fails} FAILED")
raise SystemExit(1 if fails else 0)
