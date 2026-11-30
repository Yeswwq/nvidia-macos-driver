/*
 * NullMoth NVIDIA driver for macOS
 * Copyright (c) 2026 NullMoth Systems.
 * SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
 */

// MCCS DDC/CI control messages used by the external-display parameter handler.
//
// Kept apart from the framebuffer so request framing, reply validation and
// parameter ownership are tested without building a kext. A sink may answer
// late after hot-plug, so "unsupported" and "retry" are distinct: only a valid
// reply publishes a control, while an unsupported brightness code stops retrying.
#ifndef NVRM_DDC_CONTROL_H
#define NVRM_DDC_CONTROL_H

#include <stddef.h>
#include <stdint.h>

enum : uint8_t {
    kNvrmVcpBrightness = 0x10,
};

enum class NVRMVcpReply {
    retry,
    unsupported,
    valid,
};

inline void nvrmVcpGet(uint8_t code, uint8_t (&message)[5])
{
    message[0] = 0x51;
    message[1] = 0x82;
    message[2] = 0x01;
    message[3] = code;
    message[4] = 0x6e;
    for (unsigned i = 0; i < 4; ++i)
        message[4] ^= message[i];
}

inline void nvrmVcpSet(uint8_t code, uint16_t value, uint8_t (&message)[7])
{
    message[0] = 0x51;
    message[1] = 0x84;
    message[2] = 0x03;
    message[3] = code;
    message[4] = (uint8_t)(value >> 8);
    message[5] = (uint8_t)value;
    message[6] = 0x6e;
    for (unsigned i = 0; i < 6; ++i)
        message[6] ^= message[i];
}

inline bool nvrmVcpGetMessage(uint8_t code, const uint8_t *message, size_t size)
{
    uint8_t expected[5];
    nvrmVcpGet(code, expected);
    return message && size == sizeof expected && !__builtin_memcmp(message, expected, size);
}

// The value is valid only inside the monitor's own reported range.
inline NVRMVcpReply nvrmVcpParse(uint8_t code, const uint8_t *reply, size_t size,
                                 uint32_t &value, uint32_t &maximum)
{
    if (!reply || size != 11 || reply[0] != 0x6e || reply[1] != 0x88 ||
        reply[2] != 2 || reply[4] != code || code != kNvrmVcpBrightness)
        return NVRMVcpReply::retry;
    uint8_t checksum = 0x50;
    for (size_t i = 0; i < size; ++i)
        checksum ^= reply[i];
    if (checksum)
        return NVRMVcpReply::retry;
    if (reply[3] == 1)
        return NVRMVcpReply::unsupported;
    // reply[3] is the result code; reply[5] is the VCP type bitfield, not an error.
    if (reply[3])
        return NVRMVcpReply::retry;
    const uint32_t reportedMaximum = ((uint32_t)reply[6] << 8) | reply[7];
    const uint32_t reportedValue = ((uint32_t)reply[8] << 8) | reply[9];
    if (!reportedMaximum || reportedValue > reportedMaximum)
        return NVRMVcpReply::retry;
    value = reportedValue;
    maximum = reportedMaximum;
    return NVRMVcpReply::valid;
}

// The high word is the display generation and the low word is the requested
// value plus one. A zero request means "nothing pending".
inline uint64_t nvrmVcpRequest(uint32_t generation, uint32_t value)
{
    return ((uint64_t)generation << 32) | ((uint64_t)value + 1);
}

inline bool nvrmVcpRequestCurrent(uint64_t request, uint32_t generation)
{
    return request && (uint32_t)(request >> 32) == generation;
}

inline uint32_t nvrmVcpRequestValue(uint64_t request)
{
    return request ? (uint32_t)request - 1 : 0;
}

struct NVRMExternalControlState {
    bool brightness = false;
    uint32_t brightnessMaximum = 0;
    uint32_t brightnessGeneration = 0;
};

// The handler only accepts changes to the range it installed itself.
inline bool nvrmExternalControlAccepts(const NVRMExternalControlState &state, uint8_t code,
                                       uint32_t value, uint32_t generation)
{
    return code == kNvrmVcpBrightness && state.brightness &&
           state.brightnessGeneration == generation && state.brightnessMaximum &&
           value <= state.brightnessMaximum;
}

#endif
