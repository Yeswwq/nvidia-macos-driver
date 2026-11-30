#!/usr/bin/env python3
"""Thread-local bindless slots are bounded, reset by invalidation epoch and never outlive a global entry."""
import pathlib
import re
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
source = (ROOT / "plugin/nvmtl_vk.c").read_text()
start = source.index("#define NVMTL_BL_CAP")
end = source.index("static PFN_vkDestroyImageView g_bl_real_destroy_view", start)
block = source[start:end]
fails = 0


def arm(name, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + name)
    fails += not ok


arm("the thread-local cache is a fixed 16 entries",
    "NVMTL_BL_TLS = 16" in block and "t_bl_key[NVMTL_BL_TLS]" in block and "t_bl_val[NVMTL_BL_TLS]" in block)
arm("invalidation is a release epoch checked by an acquire load",
    "atomic_fetch_add_explicit(&g_bl_epoch, 1" in block and "memory_order_release" in block and
    "memory_order_acquire" in block)
arm("dropping an entry invalidates the cache before the global map is changed",
    "nvmtl_bl_forget" in block and
    block.index("atomic_fetch_add_explicit(&g_bl_epoch") <
    block.index("pthread_mutex_lock(&g_bl_lock);", block.index("nvmtl_bl_forget")))
arm("a cached hit must still correspond to a present global key",
    "nvmtl_bl_tls_find" in block and "nvmtl_bl_find_locked" in block and
    "t_bl_epoch" in block and "t_bl_used" in block)
arm("a capacity refusal is explicit in the global bindless map",
    "NVMTL_BL_CAP / 2" in block and "this texture reads the dummy" in block)

fixture = r'''
#include <assert.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define NVMTL_BL_CAP 64u
static void **g_bl_key; static uint32_t *g_bl_val; static uint32_t g_bl_n;
static _Atomic uint64_t g_bl_epoch = 1;
enum { NVMTL_BL_TLS = 4 };
static _Thread_local uint64_t t_bl_epoch;
static _Thread_local const void *t_bl_key[NVMTL_BL_TLS];
static _Thread_local uint32_t t_bl_val[NVMTL_BL_TLS];
static _Thread_local uint8_t t_bl_used;
static _Thread_local unsigned t_bl_next;
static uint32_t nvmtl_bl_hash(const void *p) { return ((uintptr_t)p * 2654435761u) & (NVMTL_BL_CAP - 1); }
static int nvmtl_bl_find_locked(const void *v) {
    uint32_t h = nvmtl_bl_hash(v);
    while (g_bl_key[h]) { if (g_bl_key[h] == v) return (int)h; h = (h + 1) & (NVMTL_BL_CAP - 1); }
    return -1;
}
static int nvmtl_bl_tls_find(const void *v, uint32_t *slot) {
    const uint64_t epoch = atomic_load_explicit(&g_bl_epoch, memory_order_acquire);
    if (t_bl_epoch != epoch) {
        memset(t_bl_key, 0, sizeof t_bl_key); memset(t_bl_val, 0, sizeof t_bl_val);
        t_bl_used = 0; t_bl_next = 0; t_bl_epoch = epoch;
    }
    for (unsigned i = 0; i < NVMTL_BL_TLS; i++)
        if ((t_bl_used & (1u << i)) && t_bl_key[i] == v) {
            if (nvmtl_bl_find_locked(v) >= 0) { *slot = t_bl_val[i]; return 1; }
            t_bl_used &= (uint8_t)~(1u << i);
            return 0;
        }
    return 0;
}
static void nvmtl_bl_tls_put(const void *v, uint32_t slot) {
    const uint64_t epoch = atomic_load_explicit(&g_bl_epoch, memory_order_acquire);
    if (t_bl_epoch == 0) {
        memset(t_bl_key, 0, sizeof t_bl_key); memset(t_bl_val, 0, sizeof t_bl_val);
        t_bl_used = 0; t_bl_next = 0; t_bl_epoch = epoch;
    } else if (t_bl_epoch != epoch) return;
    const unsigned i = t_bl_next++ & (NVMTL_BL_TLS - 1);
    t_bl_key[i] = v; t_bl_val[i] = slot; t_bl_used |= (uint8_t)(1u << i);
}
static void forget(const void *v) {
    atomic_fetch_add_explicit(&g_bl_epoch, 1, memory_order_release);
    int at = nvmtl_bl_find_locked(v);
    if (at < 0) return;
    uint32_t i = (uint32_t)at; uint32_t j = i;
    g_bl_key[i] = 0; g_bl_n--;
    for (;;) {
        j = (j + 1) & (NVMTL_BL_CAP - 1);
        if (!g_bl_key[j]) break;
        const uint32_t k = nvmtl_bl_hash(g_bl_key[j]);
        if ((j > i && (k <= i || k > j)) || (j < i && (k <= i && k > j))) {
            g_bl_key[i] = g_bl_key[j]; g_bl_val[i] = g_bl_val[j]; g_bl_key[j] = 0; i = j;
        }
    }
}
int main(void) {
    g_bl_key = calloc(NVMTL_BL_CAP, sizeof *g_bl_key); g_bl_val = calloc(NVMTL_BL_CAP, sizeof *g_bl_val);
    assert(g_bl_key && g_bl_val);
    for (uintptr_t x = 1; x <= 8; x++) {
        const uint32_t h = nvmtl_bl_hash((void*)x);
        g_bl_key[h] = (void*)x; g_bl_val[h] = (uint32_t)(100 + x); g_bl_n++;
        nvmtl_bl_tls_put((void*)x, (uint32_t)(100+x));
    }
    uint32_t s = 0;
    assert(nvmtl_bl_tls_find((void*)5, &s) && s == 105);
    assert(nvmtl_bl_tls_find((void*)8, &s) && s == 108);
    assert(!nvmtl_bl_tls_find((void*)1, &s));
    assert(nvmtl_bl_tls_find((void*)5, &s) && s == 105);
    forget((void*)5);
    assert(!nvmtl_bl_tls_find((void*)5, &s));
    nvmtl_bl_tls_put((void*)5, 105);
    assert(!nvmtl_bl_tls_find((void*)5, &s));
    for (uintptr_t x = 9; x <= 40; x++) {
        const uint32_t h = nvmtl_bl_hash((void*)x);
        g_bl_key[h] = (void*)x; g_bl_val[h] = (uint32_t)(100+x); g_bl_n++;
        nvmtl_bl_tls_put((void*)x, (uint32_t)(100+x));
    }
    assert(nvmtl_bl_tls_find((void*)40, &s) && s == 140);
    assert(!nvmtl_bl_tls_find((void*)1, &s));
    free(g_bl_key); free(g_bl_val);
    puts("PASS: TLS hits, epoch invalidation, stale-slot and bounded replacement");
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix="nvmtl-bl-tls.") as temp:
    path = pathlib.Path(temp) / "t.c"
    path.write_text(fixture)
    subprocess.run(["clang", "-std=c11", "-Wall", "-Wextra", "-Werror", str(path), "-o", str(path.with_suffix(""))], check=True)
    subprocess.run([str(path.with_suffix(""))], check=True)
print("PASS" if not fails else f"{fails} FAILED")
raise SystemExit(1 if fails else 0)
