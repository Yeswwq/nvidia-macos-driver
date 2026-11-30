/*
 * NullMoth NVIDIA driver for macOS
 * Copyright (c) 2026 NullMoth Systems.
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 */

#ifndef NVRM_EXTERNAL_DISPLAY_CONTROL_H
#define NVRM_EXTERNAL_DISPLAY_CONTROL_H

#include <stdint.h>

// A sink that answers DDC/CI after its framebuffer has published the bus gets
// about 26 seconds of backoff. Keeping these values here lets the lifecycle
// test cover the exact schedule without compiling the framebuffer.
namespace nvrm_external_display_control {

static constexpr const char *kBrightnessSourceKey = "brightness-source";
constexpr unsigned kProbeFirstDelayMs = 350;
constexpr unsigned kProbeMaxDelayMs = 2000;
constexpr unsigned kProbeMaxRetries = 12;
constexpr unsigned kProbeFirstReplyMs = 40;
constexpr unsigned kProbeReplyMs = 80;
constexpr unsigned kProbeMaxReplyMs = 500;
constexpr unsigned kWriteSettleMs = 40;
constexpr unsigned kWriteBusyRetryMs = 20;
// A user-space DDC client can hold the bus for a while; retry for about half a
// second and then drop the pending value instead of retrying forever.
constexpr unsigned kWriteBusyMaxRetries = 25;
constexpr unsigned kDrainTimeoutMs = 2000;

static inline bool writeBusyRetryAllowed(unsigned retries)
{
    return retries < kWriteBusyMaxRetries;
}

// A read that precedes a write must leave the sink enough time. DP sinks that
// rejected back-to-back requests need the full 40 ms only for brightness;
// unrelated DDC clients keep the stricter 140 ms pacing.
constexpr unsigned kBrightnessReadSettleMs = 40;
constexpr unsigned kOtherReadSettleMs = 140;

static inline unsigned replyWindowMs(bool retrying, unsigned delayMs)
{
    if (!retrying)
        return kProbeFirstReplyMs;
    const unsigned window = delayMs > kProbeReplyMs ? delayMs : kProbeReplyMs;
    return window < kProbeMaxReplyMs ? window : kProbeMaxReplyMs;
}

static inline unsigned nextProbeDelayMs(unsigned delayMs)
{
    const unsigned doubled = delayMs * 2;
    return doubled < kProbeMaxDelayMs ? doubled : kProbeMaxDelayMs;
}

static inline bool drainActive(unsigned operations)
{
    return operations != 0;
}

static inline uint64_t controlRequest(uint32_t generation, uint32_t value)
{
    return ((uint64_t)generation << 32) | ((uint64_t)value + 1);
}

static inline bool currentRequest(uint64_t request, uint32_t generation)
{
    return request && (uint32_t)(request >> 32) == generation;
}

static inline uint32_t requestedValue(uint64_t request)
{
    return request ? (uint32_t)request - 1 : 0;
}

// The value field is 16 bits. Values above it cannot be encoded by MCCS.
static inline bool valueFits(uint32_t value)
{
    return value <= 0xffff;
}

// Brightness writes also retain the one known HKC T2751U read timing.
// The hardware quirk is identified by EDID and the DP connector, never by a
// driver slot or monitor name, so a different monitor on the same port is
// not affected.
static inline bool fastBrightnessRead(const uint8_t *edid, unsigned size, unsigned connectorType)
{
    return connectorType == 0x400 && size >= 128 &&
           edid[8] == 0x21 && edid[9] == 0x63 &&
           edid[10] == 0x51 && edid[11] == 0x27;
}

} // namespace nvrm_external_display_control

#endif
