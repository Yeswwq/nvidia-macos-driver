#!/usr/bin/env python3
"""Ordinary command submissions reuse a bounded, reset fence pool; failure paths do not retain unowned fences."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / "plugin/nvmtl_vk.c").read_text()
start = source.index("#define NVMTL_SUBMIT_FENCE_POOL")
end = source.index("int nvmtl_vk_submit_wait_at(", start)
pool = source[start:end]
begin = source[source.index("int nvmtl_vk_submit_begin_at("):source.index("int nvmtl_vk_submit_finish(", source.index("int nvmtl_vk_submit_begin_at("))]
finish = source[source.index("int nvmtl_vk_submit_finish("):source.index("\nstatic void nvmtl_vk_buffer_destroy_body", source.index("int nvmtl_vk_submit_finish("))]
fails = 0


def arm(name, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + name)
    fails += not ok


arm("the pool is bounded by a fixed slot count", "NVMTL_SUBMIT_FENCE_POOL 64" in pool and
    "g_submit_fence_pool_n < NVMTL_SUBMIT_FENCE_POOL" in pool)
arm("pool acquisition resets every reused fence before handing it out",
    pool.index("pvkResetFences(g_dev, 1, &fence)") < pool.index("*out = fence;"))
arm("a reset failure destroys the unusable fence and creates a fresh one",
    "pvkDestroyFence(g_dev, fence, NULL)" in pool and "return pvkCreateFence(g_dev, &info, NULL, out);" in pool)
arm("fence publication happens under a dedicated lock", "g_submit_fence_pool_lock" in pool and
    pool.count("pthread_mutex_lock(&g_submit_fence_pool_lock)") == 2)
arm("normal submission obtains a pooled fence and returns it after completion",
    "result = nvmtl_submit_fence_get(&fence);" in begin and
    "nvmtl_submit_fence_put(fence);" in finish and
    "pvkDestroyFence(g_dev, fence, NULL);" not in finish)
arm("a failed queue submit destroys a fence whose submission state is uncertain",
    begin.index("if (result != VK_SUCCESS)") < begin.index("pvkDestroyFence(g_dev, fence, NULL);") and
    "nvmtl_submit_fence_put(fence)" not in begin[begin.index("if (result != VK_SUCCESS)"):])
arm("a lost device destroys instead of parking", "if (g_state != 1)" in pool and
    pool.index("if (g_state != 1)") < pool.index("g_submit_fence_pool_n < NVMTL_SUBMIT_FENCE_POOL"))
print("PASS" if not fails else f"{fails} FAILED")
raise SystemExit(1 if fails else 0)
