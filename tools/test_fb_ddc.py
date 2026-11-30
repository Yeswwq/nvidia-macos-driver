#!/usr/bin/env python3
"""DDC/CI through the framebuffer's I2C bus: request translation, address whitelist, reply framing, opt-in on both kexts.

The real doI2CRequest is compiled from nvrm-fb.cpp against a mocked transfer; the ABI header functions are compiled as
they are. Arms are named. The control is the old driver: it published no I2C bus and had no doI2CRequest, so an
IOFBCopyI2CInterfaceForBus client found nothing."""
import filecmp, pathlib, subprocess, tempfile
root = pathlib.Path(__file__).resolve().parents[1]
fb = (root / 'kexts/NVRMFB/fb/nvrm-fb.cpp').read_text()
rm = (root / 'kexts/NVRM/nvrm_ddc.cpp').read_text()
hook = (root / 'kexts/NVRM/NVRM.cpp').read_text()
assert filecmp.cmp(root / 'kexts/NVRMFB/nvrm_ddc_abi.h', root / 'kexts/NVRM/nvrm_ddc_abi.h', shallow=False), 'the two copies of the DDC ABI header differ'
assert 'IOReturn NVRMNVDAFramebuffer::doI2CRequest(' in fb and 'kIOFBI2CInterfaceInfoKey' in fb, 'the framebuffer no longer publishes an I2C bus'
assert 'PE_parse_boot_argn("nvrmfbddc"' in fb and 'PE_parse_boot_argn("nvrmfbddc"' in rm, 'DDC must be opt-in on both kexts'
assert fb.index('publishDdcBus();') < fb.index('if (!super::start(provider))'), 'the bus must be published before super::start'
assert 'kIOI2CInterfaceIDKey' in fb, 'IOGraphics needs a bus id to start the framebuffer I2C interface'
assert 'isEqualTo("NVRMDdcTransfer")' in hook and 'nvrm_ddc_transfer' in hook, 'NVRM does not answer NVRMDdcTransfer'
assert 'ddcSetPowered(ordinal != 0)' in fb, 'isPowered() is never made true'
s = fb.index('IOReturn NVRMNVDAFramebuffer::doI2CRequest(')
method = fb[s:fb.index('\n}\n', s) + 3]
fixture = r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
#include "nvrm_ddc_abi.h"
#include "nvrm_ddc_control.h"
#include "nvrm-external-display-control.h"
#include "nvrm_eld.h"
typedef int IOReturn; typedef uint32_t UInt32; typedef uint32_t IOOptionBits; typedef uint64_t UInt64;
enum { kIOReturnSuccess=0, kIOReturnUnsupported=-1, kIOReturnUnsupportedMode=-2, kIOReturnBadArgument=-3,
       kIOReturnNoDevice=-4, kIOReturnBadArgumentX=-9, kIOReturnBusy=-10, kMillisecondScale=1000 };
enum { kIOI2CNoTransactionType=0, kIOI2CSimpleTransactionType=1, kIOI2CDDCciReplyTransactionType=2, kIOI2CUseSubAddressCommFlag=2 };
struct IOI2CBusTiming; struct IOI2CRequest {
    IOOptionBits sendTransactionType, replyTransactionType; uint32_t sendAddress, replyAddress; uint8_t sendSubAddress, replySubAddress;
    uint64_t minReplyDelay; IOReturn result; IOOptionBits commFlags; uint32_t sendBytes; uint32_t replyBytes;
    uintptr_t sendBuffer, replyBuffer; void (*completion)(IOI2CRequest *);
};
static void absolutetime_to_nanoseconds(uint64_t a, uint64_t *n) { *n = a; }
static unsigned gSlept; static void IOSleep(unsigned ms) { gSlept += ms; }
static uint64_t gClock;
static void clock_interval_to_deadline(unsigned ms, int, uint64_t *deadline) { *deadline = gClock + ms; }
class NVRMDdcTransaction {
    bool *flag;
    bool acquired;
public:
    explicit NVRMDdcTransaction(bool *busy)
        : flag(busy), acquired(!__atomic_exchange_n(flag, true, __ATOMIC_ACQUIRE)) {}
    ~NVRMDdcTransaction() {
        if (acquired) __atomic_store_n(flag, false, __ATOMIC_RELEASE);
    }
    bool held() const { return acquired; }
};
struct Call { unsigned op, addr, len; std::vector<unsigned char> w; };
static std::vector<Call> gCalls; static IOReturn gFail = 0; static std::vector<unsigned char> gReply;
struct FB {
    bool fDdcOn = true, fDdcObstructed = false, fDpyLost = false, fDdcInFlight = false; void *fKms = this;
    UInt32 fDdcSinkGeneration = 1, fFastBrightnessReadGeneration = 0;
    uint64_t fDdcWriteAfter = 0;
    IOReturn ddcTransfer(unsigned op, unsigned addr, unsigned char *d, unsigned len) {
        Call c{op, addr, len, {}};
        if (op == kNvrmDdcWrite) c.w.assign(d, d + len); else memcpy(d, gReply.data(), len < gReply.size() ? len : gReply.size());
        gCalls.push_back(c); return gFail;
    }
    IOReturn doI2CRequest(UInt32 bus, IOI2CBusTiming *, IOI2CRequest *rq);
};
'''
checks = r'''
static IOI2CRequest req(unsigned char *w, unsigned wn, unsigned char *r, unsigned rn) {
    IOI2CRequest q{}; q.sendTransactionType = wn ? kIOI2CSimpleTransactionType : 0; q.sendAddress = 0x6E; q.sendBytes = wn; q.sendBuffer = (uintptr_t)w;
    q.replyTransactionType = rn ? kIOI2CDDCciReplyTransactionType : 0; q.replyAddress = 0x6F; q.replyBytes = rn; q.replyBuffer = (uintptr_t)r; return q;
}

static void checkDisplayName()
{
    uint8_t edid[128] = {};
    auto *descriptor = edid + 108;
    descriptor[3] = 0xfc;
    memcpy(descriptor + 5, "Redmi 215 NF\n", 13);
    char name[14];
    assert(nvrm_edid_product_name(edid, sizeof edid, &name) == 12);
    assert(strcmp(name, "Redmi 215 NF") == 0);
    memcpy(descriptor + 5, "T2751U\n      ", 13);
    assert(nvrm_edid_product_name(edid, sizeof edid, &name) == 6);
    assert(strcmp(name, "T2751U") == 0);
    descriptor[5] = 0x80;
    assert(nvrm_edid_product_name(edid, sizeof edid, &name) == 0 && name[0] == 0);
    assert(nvrm_edid_product_name(edid, sizeof edid - 1, &name) == 0 && name[0] == 0);
}

int main() {
    FB fb; unsigned char w[5], r[40] = {};
    nvrmVcpGet(kNvrmVcpBrightness, w);
    assert(nvrmVcpGetMessage(kNvrmVcpBrightness, w, sizeof w));
    // DDC/CI "get VCP 0x10": write 0x6E, wait, read 0x6F. A valid
    // eight-payload-byte reply has 11 framing bytes.
    gReply = {0x6E, 0x88, 0x02, 0x00, 0x10, 0x00, 0x00, 0x64, 0x00, 0x32, 0};
    gReply[10] = 0x50;
    for (unsigned i = 0; i < 10; ++i) gReply[10] ^= gReply[i];
    IOI2CRequest q = req(w, sizeof w, r, 40);
    assert(fb.doI2CRequest(0, nullptr, &q) == kIOReturnSuccess && q.result == kIOReturnSuccess);
    assert(gCalls.size() == 2 && gCalls[0].op == kNvrmDdcWrite && gCalls[0].addr == 0x37 && gCalls[0].w[1] == 0x82);   // 0x6E -> 0x37
    assert(gCalls[1].op == kNvrmDdcRead && gCalls[1].addr == 0x37);
    assert(gSlept >= 40);                              // the monitor gets its 40 ms before the reply is read
    assert(q.replyBytes == 11);                        // 0x88 & 0x7f = 8 payload + 3 framing bytes
    uint32_t value = 0, maximum = 0;
    assert(nvrmVcpParse(kNvrmVcpBrightness, r, q.replyBytes, value, maximum) == NVRMVcpReply::valid);
    assert(value == 50 && maximum == 100);
    assert(fb.fDdcWriteAfter == 140);                  // unknown sink keeps the conservative pacing
    fb.fDdcWriteAfter = 0;
    fb.fFastBrightnessReadGeneration = fb.fDdcSinkGeneration;
    assert(fb.doI2CRequest(0, nullptr, &q) == kIOReturnSuccess && fb.fDdcWriteAfter == 40);
    fb.fDdcWriteAfter = 140;
    assert(fb.doI2CRequest(0, nullptr, &q) == kIOReturnSuccess && fb.fDdcWriteAfter == 140);  // never shorten another wait
    ++fb.fDdcSinkGeneration;
    fb.fDdcWriteAfter = 0;
    assert(fb.doI2CRequest(0, nullptr, &q) == kIOReturnSuccess && fb.fDdcWriteAfter == 140);  // stale quirk generation
    // A concurrent native write is a bounded busy answer, not a second
    // transaction queued behind or interleaved with the first.
    fb.fDdcInFlight = true;
    assert(fb.doI2CRequest(0, nullptr, &q) == -10 && q.result == -10);  // kIOReturnBusy
    fb.fDdcInFlight = false;
    // set VCP: write only, no reply, no wait
    unsigned char set[7];
    nvrmVcpSet(kNvrmVcpBrightness, 38, set);
    gCalls.clear(); gSlept = 0; IOI2CRequest s = req(set, sizeof set, nullptr, 0);
    assert(fb.doI2CRequest(0, nullptr, &s) == kIOReturnSuccess && gCalls.size() == 1 && gSlept == 0);
    // an address that is not the DDC/CI channel or the EDID EEPROM is refused before it reaches the display
    gCalls.clear(); IOI2CRequest bad = req(set, sizeof set, nullptr, 0);
    bad.sendAddress = 0x74;                            // 0x3A
    assert(fb.doI2CRequest(0, nullptr, &bad) != kIOReturnSuccess && gCalls.empty() && bad.result == kIOReturnBadArgument);
    IOI2CRequest dir = req(set, sizeof set, nullptr, 0); dir.sendAddress = 0x6F;      // read bit on a write
    assert(fb.doI2CRequest(0, nullptr, &dir) != kIOReturnSuccess && gCalls.empty());
    IOI2CRequest sub = req(set, sizeof set, nullptr, 0); sub.commFlags = kIOI2CUseSubAddressCommFlag;
    assert(fb.doI2CRequest(0, nullptr, &sub) == kIOReturnUnsupportedMode && gCalls.empty());
    IOI2CRequest big = req(w, 200, nullptr, 0);
    assert(fb.doI2CRequest(0, nullptr, &big) != kIOReturnSuccess && gCalls.empty());
    assert(fb.doI2CRequest(1, nullptr, &q) == kIOReturnUnsupported);           // only bus 0
    fb.fDpyLost = true; assert(fb.doI2CRequest(0, nullptr, &q) == kIOReturnUnsupported); fb.fDpyLost = false;
    FB off; off.fDdcOn = false; assert(off.doI2CRequest(0, nullptr, &q) == kIOReturnUnsupported && gCalls.empty());   // opt-in
    gFail = -5; IOI2CRequest dead = req(set, sizeof set, nullptr, 0);          // the display does not answer
    assert(fb.doI2CRequest(0, nullptr, &dead) == kIOReturnNoDevice); gFail = 0;
    // the EDID EEPROM takes only the one-byte read offset; a longer write would program it
    gCalls.clear(); unsigned char off1[1] = {0}, eep[8] = {0, 1, 2, 3, 4, 5, 6, 7};
    IOI2CRequest rd = req(off1, 1, nullptr, 0); rd.sendAddress = 0xA0;
    assert(fb.doI2CRequest(0, nullptr, &rd) == kIOReturnSuccess && gCalls.size() == 1 && gCalls[0].addr == 0x50);
    gCalls.clear(); IOI2CRequest prog = req(eep, 8, nullptr, 0); prog.sendAddress = 0xA0;
    assert(fb.doI2CRequest(0, nullptr, &prog) != kIOReturnSuccess && gCalls.empty() && prog.result == kIOReturnBadArgument);
    assert(nvrmDdcWriteLenAllowed(0x37, 6) && nvrmDdcWriteLenAllowed(0x50, 1) && !nvrmDdcWriteLenAllowed(0x50, 2));
    // ABI helpers
    assert(nvrmDdcAddr7(0x6E, false) == 0x37 && nvrmDdcAddr7(0x6F, true) == 0x37 && nvrmDdcAddr7(0xA0, false) == 0x50);
    assert(nvrmDdcAddr7(0x6F, false) == 0 && nvrmDdcAddr7(0xA8, false) == 0);
    unsigned char unframed[4] = {1, 2, 3, 4}; assert(nvrmDdcReplyLength(unframed, 4) == 4);
    assert(nvrmDdcReplyDelayMs(0) == 40 && nvrmDdcReplyDelayMs(100000000ull) == 100 && nvrmDdcReplyDelayMs(9000000000ull) == 500);
    checkDisplayName();
    puts("PASS: DDC/CI request translation, address whitelist, 40 ms reply wait, reply framing, dead display, opt-in");
}
'''
with tempfile.TemporaryDirectory() as d:
    d = pathlib.Path(d)
    (d / 't.cpp').write_text(fixture + method.replace('NVRMNVDAFramebuffer::', 'FB::').replace('struct IOI2CBusTiming *', 'IOI2CBusTiming *').replace('struct IOI2CRequest *rq', 'IOI2CRequest *rq') + checks)
    subprocess.run(['clang++', '-std=c++17', '-Wall', f'-I{root}/kexts/NVRMFB',
                    f'-I{root}/kexts/NVRMFB/fb', str(d / 't.cpp'), '-o', str(d / 't')], check=True)
    subprocess.run([str(d / 't')], check=True)
