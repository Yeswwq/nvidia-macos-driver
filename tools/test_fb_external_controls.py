#!/usr/bin/env python3
"""External-display MCCS brightness: byte layout, validation, ownership and the
current sink generation.

The production header is compiled directly. The policy checks read the
framebuffer to prove that the control is opt-in with the existing DDC switch,
is published before the framebuffer opens, and that writes use a dedicated
thread call instead of the frame path. Handler callbacks are counted so stop
can wait for an in-flight IODisplay operation before detaching.
"""
from pathlib import Path
import subprocess
import tempfile
import re


ROOT = Path(__file__).resolve().parents[1]
FRAMEBUFFER = ROOT / "kexts/NVRMFB/fb/nvrm-fb.cpp"


def require(source, text, why):
    assert text in source, why


def extract(source, signature):
    start = source.index(signature)
    end = source.index("\n}\n", start) + 3
    return source[start:end]


def framebuffer_checks(source):
    require(source, 'PE_parse_boot_argn("nvrmfbddc"', "DDC controls must stay behind the existing opt-in")
    require(source, "publishDdcBus();", "the DDC bus must be published")
    require(source, "publishExternalDisplayControls();", "the external control handler must be published")
    require(source,
            "publishExternalDisplayControls();",
            "IOFramebuffer::open must be able to discover the external handler")
    assert source.index("publishExternalDisplayControls();") < \
        source.index("if (!super::start(provider))"), \
        "the handler must exist before IOFramebuffer::open discovers handlers"
    require(source, "nvrmfbCall(externalControlWriteFire", "native writes need a dedicated thread call")
    require(source, "NVRMDdcTransaction transaction(&fDdcInFlight);", "native and client DDC must not interleave")
    require(source, "bumpDdcSinkGeneration();", "hotplug must invalidate controls from the old sink")
    require(source, "invalidateExternalControls(fb,", "hotplug must drop old parameter state")
    require(source, "controls->cancelProbe();", "teardown must cancel a pending probe")
    require(source, "IOLock *fStateLock", "handler state must be shared between IODisplay and probe threads")
    require(source, "controls->drain()", "teardown must wait for an admitted action before releasing the handler")
    require(source, "fDdcObstructed = true;", "teardown must stop admitting new DDC work")
    require(source, "if (fExternalControlCall)\n        scheduleCall(fExternalControlCall, 0);",
            "a control request must not schedule a missing callback")
    require(source, "enterOperation();", "IODisplay callbacks must be counted while they use the handler")
    require(source, "leaveOperation();", "an admitted IODisplay callback must release its drain slot")
    require(source, "waitingForProbe()", "the late gate retry must not replace an unrelated probe")
    require(source, "scheduleExternalProbeIfWaiting();", "gate creation must retry only a waiting display")
    require(source, "IOLock *fExternalControlLock", "handler publication must be atomic with callbacks")
    require(source, "params->setObject(nvrm_external_display_control::kBrightnessSourceKey",
            "the hardware value must be the initial source after reconnect")
    require(source, "brightnessRead && ownsBrightness && display->setProperty",
            "only a fresh hardware read may replace an existing display parameter dictionary")
    require(source, 'setProperty("NVRMExternalBrightnessInitial"',
            "initial hardware brightness must remain observable for hardware validation")
    publish = extract(source, "void NVRMNVDAFramebuffer::publishExternalDisplayControls(")
    stop = extract(source, "void NVRMNVDAFramebuffer::stop(")
    assert publish.index("IOLockLock(fExternalControlLock);") < \
        publish.index("OSTypeAlloc(NVRMExternalDisplayControls)"), \
        "teardown must not pass a handler that is still being allocated"
    assert publish.count("IOLockUnlock(fExternalControlLock);") >= 5, \
        "every publication failure must release the control lock"
    assert "controls->drain()" in stop, \
        "stop must wait for an admitted IODisplay callback before detaching"
    require(source, "thread_call_t writeCall = nvrmfbCall(externalControlWriteFire, this);",
            "the write callback must be allocated before it is published")
    require(source, "IOLockSleepDeadline", "the drain wait must have a deadline")
    require(source, "removeEventSource(fExternalControlGate);", "teardown must remove the control gate")
    require(source, "fDdcSinkLock", "sink state needs to outlive the transfer lock")
    assert "class NVRMExternalBrightness" not in source, \
        "the old candidate handler must not be restored alongside the integrated control"
    assert "NVRMExternalSpeakerVolume" not in source, "hardware MCCS volume is not part of the Apple audio path"
    assert "NMXAudio" not in source, "NVRMFB must not depend on the separate NMXAudio product"


FIXTURE = r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include "nvrm_ddc_control.h"
#include "nvrm-external-display-control.h"

static void checksum(uint8_t reply[11])
{
    reply[10] = 0x50;
    for (unsigned i = 0; i < 10; ++i)
        reply[10] ^= reply[i];
}

int main()
{
    uint8_t query[5], set[7];
    nvrmVcpGet(kNvrmVcpBrightness, query);
    const uint8_t expectedQuery[] = { 0x51, 0x82, 0x01, 0x10, 0xac };
    assert(!memcmp(query, expectedQuery, sizeof query));
    assert(nvrmVcpGetMessage(kNvrmVcpBrightness, query, sizeof query));
    assert(!nvrmVcpGetMessage(kNvrmVcpBrightness, query, sizeof query - 1));
    assert(!nvrmVcpGetMessage(kNvrmVcpBrightness, nullptr, sizeof query));
    nvrmVcpSet(kNvrmVcpBrightness, 42, set);
    const uint8_t expectedSet[] = { 0x51, 0x84, 0x03, 0x10, 0x00, 0x2a, 0x82 };
    assert(!memcmp(set, expectedSet, sizeof set));

    uint8_t reply[11] = { 0x6e, 0x88, 0x02, 0x00, 0x10, 0x00, 0x00, 0x64, 0x00, 0x2a, 0 };
    checksum(reply);
    uint32_t value = 0, maximum = 0;
    assert(nvrmVcpParse(kNvrmVcpBrightness, reply, sizeof reply, value, maximum) == NVRMVcpReply::valid);
    assert(value == 42 && maximum == 100);
    assert(nvrmVcpParse(kNvrmVcpBrightness, reply, sizeof reply - 1, value, maximum) == NVRMVcpReply::retry);
    reply[4] = 0x11; checksum(reply);
    assert(nvrmVcpParse(kNvrmVcpBrightness, reply, sizeof reply, value, maximum) == NVRMVcpReply::retry);
    reply[4] = 0x10; reply[3] = 1; checksum(reply);
    assert(nvrmVcpParse(kNvrmVcpBrightness, reply, sizeof reply, value, maximum) ==
           NVRMVcpReply::unsupported);
    reply[3] = 0; reply[5] = 0x04; checksum(reply);
    assert(nvrmVcpParse(kNvrmVcpBrightness, reply, sizeof reply, value, maximum) == NVRMVcpReply::valid);
    reply[3] = 0; reply[9] = 101; checksum(reply);
    assert(nvrmVcpParse(kNvrmVcpBrightness, reply, sizeof reply, value, maximum) == NVRMVcpReply::retry);
    reply[9] = 0; checksum(reply);
    assert(nvrmVcpParse(kNvrmVcpBrightness, reply, sizeof reply, value, maximum) == NVRMVcpReply::valid);
    assert(value == 0);
    reply[10] ^= 1;
    assert(nvrmVcpParse(kNvrmVcpBrightness, reply, sizeof reply, value, maximum) == NVRMVcpReply::retry);

    NVRMExternalControlState state{};
    assert(!nvrmExternalControlAccepts(state, kNvrmVcpBrightness, 42, 3));
    state.brightness = true;
    state.brightnessMaximum = 100;
    state.brightnessGeneration = 3;
    assert(nvrmExternalControlAccepts(state, kNvrmVcpBrightness, 0, 3));
    assert(nvrmExternalControlAccepts(state, kNvrmVcpBrightness, 1, 3));
    assert(nvrmExternalControlAccepts(state, kNvrmVcpBrightness, 100, 3));
    assert(!nvrmExternalControlAccepts(state, kNvrmVcpBrightness, 101, 3));
    assert(!nvrmExternalControlAccepts(state, kNvrmVcpBrightness, 42, 4));

    const uint64_t request = nvrm_external_display_control::controlRequest(7, 42);
    assert(nvrm_external_display_control::currentRequest(request, 7));
    assert(!nvrm_external_display_control::currentRequest(request, 8));
    assert(!nvrm_external_display_control::currentRequest(0, 7));
    assert(nvrm_external_display_control::requestedValue(request) == 42);
    assert(nvrm_external_display_control::valueFits(0xffff));
    assert(!nvrm_external_display_control::valueFits(0x10000));

    assert(nvrm_external_display_control::replyWindowMs(false, 2000) == 40);
    assert(nvrm_external_display_control::replyWindowMs(true, 0) == 80);
    assert(nvrm_external_display_control::replyWindowMs(true, 400) == 400);
    assert(nvrm_external_display_control::replyWindowMs(true, 2000) == 500);
    assert(nvrm_external_display_control::nextProbeDelayMs(350) == 700);
    assert(nvrm_external_display_control::nextProbeDelayMs(1200) == 2000);
    assert(nvrm_external_display_control::nextProbeDelayMs(2000) == 2000);
    assert(nvrm_external_display_control::writeBusyRetryAllowed(
        nvrm_external_display_control::kWriteBusyMaxRetries - 1));
    assert(!nvrm_external_display_control::writeBusyRetryAllowed(
        nvrm_external_display_control::kWriteBusyMaxRetries));
    assert(nvrm_external_display_control::drainActive(1));
    assert(!nvrm_external_display_control::drainActive(0));

    uint8_t edid[128] = {};
    edid[8] = 0x21; edid[9] = 0x63; edid[10] = 0x51; edid[11] = 0x27;
    assert(nvrm_external_display_control::fastBrightnessRead(edid, sizeof edid, 0x400));
    assert(!nvrm_external_display_control::fastBrightnessRead(edid, sizeof edid, 0x800));
    assert(!nvrm_external_display_control::fastBrightnessRead(edid, 127, 0x400));
    edid[10] = 0x52;
    assert(!nvrm_external_display_control::fastBrightnessRead(edid, sizeof edid, 0x400));
    puts("PASS: MCCS framing, checksum, VCP type handling, zero brightness, ownership, sink generations and bounded retries");
}
'''

ROUTE_FIXTURE = r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>

using SInt32 = int32_t;
using UInt32 = uint32_t;
using IOReturn = int;

static const bool THREAD_UNINT = false;
static const int THREAD_TIMED_OUT = 2;
static unsigned gClock;
static void clock_interval_to_deadline(unsigned ms, int, uint64_t *deadline)
{
    *deadline = gClock + ms;
}
class IOLock {};
static IOLock *IOLockAlloc() { return new IOLock; }
static void IOLockFree(void *lock) { delete static_cast<IOLock *>(lock); }
static void IOLockLock(void *) {}
static void IOLockUnlock(void *) {}
static void IOLockSleep(void *, void *, int) {}
static int IOLockSleepDeadline(void *, void *, uint64_t, int) { return THREAD_TIMED_OUT; }
static void IOLockWakeup(void *, void *, bool) {}
static int OSAddAtomic(int, volatile int *value) { return *value; }

class OSObject {
public:
    virtual ~OSObject() {}
    void retain() { ++refs; }
    void release() { --refs; }
    int refs = 1;
};

class OSSymbol {
public:
    static const OSSymbol *withName(const char *) { return nullptr; }
};
static OSSymbol gBrightnessKey, gParametersKey;
static const OSSymbol *gIODisplayBrightnessKey = &gBrightnessKey;
static const OSSymbol *gIODisplayParametersKey = &gParametersKey;
static const char *kIODisplayCapabilityStringKey = "IODisplayCapabilityString";

class OSDictionary;
class OSData;
class IOLock;

class OSDictionary : public OSObject {
public:
    static OSDictionary *withCapacity(unsigned) { return new OSDictionary; }
    static OSDictionary *withDictionary(OSDictionary *) { return new OSDictionary; }
    OSObject *getObject(const OSSymbol *key) {
        return static_cast<const void *>(key) == static_cast<const void *>(gIODisplayBrightnessKey) ?
            static_cast<OSObject *>(gBrightness) : nullptr;
    }
    bool setObject(const char *, OSObject *) { return true; }
    OSObject *getObject(const char *) { return nullptr; }
    void removeObject(const OSSymbol *) { gBrightness = nullptr; }
    static OSObject *gBrightness;
};
OSObject *OSDictionary::gBrightness;

class OSData : public OSObject {
public:
    static OSData *withBytes(const void *, unsigned) { return new OSData; }
};

class OSNumber : public OSObject {
public:
    static OSNumber *withNumber(UInt32, int) { return new OSNumber; }
};

struct IODisplay : public OSObject {
    static bool addParameter(OSDictionary *, const OSSymbol *key, SInt32 minimum, SInt32 maximum)
    {
        assert(key == gIODisplayBrightnessKey && minimum == 0 && maximum == 100);
        return true;
    }
    static bool setParameter(OSDictionary *, const OSSymbol *key, SInt32 value)
    {
        assert(key == gIODisplayBrightnessKey && value == 35);
        return true;
    }
    OSObject *copyProperty(const OSSymbol *) {
        if (OSDictionary::gBrightness)
            static_cast<OSObject *>(OSDictionary::gBrightness)->retain();
        return static_cast<OSObject *>(OSDictionary::gBrightness);
    }
    void *getProperty(const char *) { return nullptr; }
    bool setProperty(const OSSymbol *, OSDictionary *) { return true; }
    bool setProperty(const char *, OSData *) { return true; }
    void removeProperty(const char *) {}
    bool isInactive() { return false; }
    bool getConnection() { return true; }
    void messageClients(unsigned) {}
    const char *getName() { return "test display"; }
};
class IOBacklightDisplay : public IODisplay {};
static const int kMillisecondScale = 1;
static const int kIOMessageServicePropertyChange = 1;

class IODisplayParameterHandler : public OSObject {
public:
    virtual bool init() { return true; }
    virtual void free() {}
    virtual bool setDisplay(IODisplay *) { return false; }
    virtual bool doIntegerSet(OSDictionary *, const OSSymbol *, UInt32) { return false; }
    virtual bool doDataSet(const OSSymbol *, OSData *) { return false; }
    virtual bool doUpdate() { return true; }
};

#define OSDeclareDefaultStructors(name)
#define OSDefineMetaClassAndStructors(name, base)
#define OSSafeReleaseNULL(value) do { if (value) value->release(); value = nullptr; } while (0)
#define OSDynamicCast(T, value) dynamic_cast<T *>(value)
#define BLLOG(...) do {} while (0)

class NVRMNVDAFramebuffer : public OSObject {
public:
    volatile int fStopping = 0;
    UInt32 fDdcSinkGeneration = 7;
    bool readOk = true;
    UInt32 lastCode = 0, lastValue = 0, lastGeneration = 0;
    NVRMVcpReply readExternalControl(uint8_t code, UInt32 &value, UInt32 &maximum,
                                     UInt32 &generation, unsigned)
    {
        lastCode = code; value = 35; maximum = 100; generation = fDdcSinkGeneration;
        return readOk ? NVRMVcpReply::valid : NVRMVcpReply::retry;
    }
    bool queueExternalControl(uint8_t code, UInt32 value, UInt32 generation)
    {
        lastCode = code; lastValue = value; lastGeneration = generation;
        return true;
    }
    void setProperty(const char *, UInt32, int) {}
    void scheduleExternalControlProbe(unsigned) {}
    void retain() { ++refs; }
    void release() { --refs; }
};

class NVRMExternalDisplayControls : public IODisplayParameterHandler {
public:
    NVRMNVDAFramebuffer *fFramebuffer = nullptr;
    IOLock *fStateLock = nullptr;
    OSDictionary *fParameters = nullptr;
    OSData *fCapability = nullptr;
    IODisplay *fShownDisplay = nullptr;
    NVRMExternalControlState fState;
    unsigned fOperations = 0;
    bool fDraining = false;
    bool fClosed = false;
    IODisplay *fRetryDisplay = nullptr;
    UInt32 fRetryGeneration = 0;
    unsigned fRetriesLeft = 0;
    unsigned fRetryDelayMs = 0;
    bool publishParametersLocked(IODisplay *, unsigned, bool &);
    bool enterOperation();
    void leaveOperation();
    bool init() override;
    void retryProbe();
    void cancelProbe();
    void close();
    bool waitingForProbe();
    bool drain();
    void setFramebuffer(NVRMNVDAFramebuffer *);
    void invalidate(bool);
    void free() override;
    bool setDisplay(IODisplay *) override;
    bool doIntegerSet(OSDictionary *, const OSSymbol *, UInt32) override;
    bool doDataSet(const OSSymbol *, OSData *) override { return false; }
    bool doUpdate() override { return true; }
};

'''

ROUTE_CHECKS = r'''
int main()
{
    NVRMNVDAFramebuffer framebuffer;
    NVRMExternalDisplayControls handler;
    assert(handler.init());
    handler.setFramebuffer(&framebuffer);
    IODisplay display;
    assert(handler.setDisplay(&display));

    // An Apple or another handler already owns brightness: leave it alone and do
    // not issue a new DDC write.
    OSDictionary::gBrightness = new OSDictionary;
    framebuffer.lastCode = 0;
    assert(!handler.setDisplay(&display));
    assert(framebuffer.lastCode == 0);
    OSSafeReleaseNULL(OSDictionary::gBrightness);
    OSDictionary::gBrightness = nullptr;

    framebuffer.readOk = false;
    assert(!handler.setDisplay(&display));
    assert(handler.fRetryDisplay == &display && handler.fRetriesLeft ==
        nvrm_external_display_control::kProbeMaxRetries);
    assert(handler.waitingForProbe());
    handler.cancelProbe();
    assert(!handler.waitingForProbe());
    framebuffer.readOk = false;
    assert(!handler.setDisplay(&display));
    assert(handler.waitingForProbe());

    framebuffer.readOk = true;
    OSDictionary::gBrightness = nullptr;
    assert(handler.publishParametersLocked(&display, 40, *(new bool)));
    OSDictionary *params = handler.fParameters;
    assert(params && handler.fState.brightness &&
           framebuffer.lastCode == kNvrmVcpBrightness);
    assert(handler.doIntegerSet(params, gIODisplayBrightnessKey, 64));
    assert(framebuffer.lastValue == 64);
    assert(framebuffer.lastGeneration == framebuffer.fDdcSinkGeneration);
    assert(!handler.doIntegerSet(params, gIODisplayBrightnessKey, 101));
    assert(!handler.doIntegerSet(params, gIODisplayBrightnessKey, 0x10000));
    handler.invalidate(false);
    assert(!handler.doIntegerSet(params, gIODisplayBrightnessKey, 64));

    handler.close();
    assert(!handler.enterOperation());
    assert(handler.drain());
    assert(!handler.enterOperation());
    handler.setDisplay(&display);
    handler.cancelProbe();
    assert(!handler.waitingForProbe());
    handler.free();
    puts("PASS: native brightness ownership, bounded retry and drain admission");
}
'''


def main():
    framebuffer_checks(FRAMEBUFFER.read_text())
    with tempfile.TemporaryDirectory(prefix="nvrm-external-control-") as temp:
        source = Path(temp) / "test.cpp"
        binary = Path(temp) / "test"
        source.write_text(FIXTURE)
        subprocess.run([
            "clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
            f"-I{ROOT / 'kexts/NVRMFB'}", f"-I{ROOT / 'kexts/NVRMFB/fb'}",
            str(source), "-o", str(binary),
        ], check=True)
        subprocess.run([str(binary)], check=True)

    with tempfile.TemporaryDirectory(prefix="nvrm-external-route-") as temp:
        source = Path(temp) / "route.cpp"
        binary = Path(temp) / "route"
        text = (ROOT / "kexts/NVRMFB/fb/nvrm-fb.cpp").read_text()
        init_start = text.index("bool NVRMExternalDisplayControls::init(")
        init_end = text.index("\n}\n", init_start) + 3
        start = text.index("void NVRMExternalDisplayControls::setFramebuffer(")
        end = text.index("void NVRMNVDAFramebuffer::bumpDdcSinkGeneration(", start)
        source.write_text(
            ROUTE_FIXTURE + text[init_start:init_end] + text[start:end] + ROUTE_CHECKS)
        subprocess.run([
            "clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
            f"-include{ROOT / 'kexts/NVRMFB/nvrm_ddc_control.h'}",
            f"-include{ROOT / 'kexts/NVRMFB/fb/nvrm-external-display-control.h'}",
            str(source), "-o", str(binary),
        ], check=True)
        subprocess.run([str(binary)], check=True)


if __name__ == "__main__":
    main()
