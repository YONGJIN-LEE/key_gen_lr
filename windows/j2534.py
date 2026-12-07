"""
J2534 VIN reader (EXPERIMENTAL, Windows only).

Reads the vehicle VIN through a connected J2534 pass-through cable (e.g. a
Mongoose-Plus JLR) using standard OBD-II Mode 09 PID 02 over ISO 15765 (CAN).

IMPORTANT / HONEST LIMITATIONS
------------------------------
* This code is written best-effort and has NOT been tested against real hardware
  or a vehicle. Treat it as a starting point to adjust on your own setup.
* It will only work on Windows, with a correctly installed J2534 driver.
* Many newer JLR vehicles (security gateway) will not answer a generic OBD VIN
  request, or the cable may be busy because SDD already holds it. In those cases
  this simply fails and you type the VIN (or just the seed) manually.

Public API:
    list_devices() -> list[(name, dll_path)]
    read_vin(dll_path=None) -> (vin_or_None, message)
"""

import sys
import ctypes
from ctypes import c_void_p, c_ulong, c_long, c_char_p, byref, Structure, POINTER, c_ubyte

# ---- J2534 constants ----
ISO15765 = 6
CAN_ID_BOTH = 0x00000800          # not used directly; kept for reference
ISO15765_FRAME_PAD = 0x00000040
FLOW_CONTROL_FILTER = 3
PROTOCOL_CAN_500K = 500000
STATUS_NOERROR = 0


class PASSTHRU_MSG(Structure):
    _fields_ = [
        ("ProtocolID", c_ulong),
        ("RxStatus", c_ulong),
        ("TxFlags", c_ulong),
        ("Timestamp", c_ulong),
        ("DataSize", c_ulong),
        ("ExtraDataIndex", c_ulong),
        ("Data", c_ubyte * 4128),
    ]


def _is_windows():
    return sys.platform.startswith("win")


def list_devices():
    """Return [(vendor_name, dll_path)] from the Windows J2534 registry entries."""
    if not _is_windows():
        return []
    try:
        import winreg
    except ImportError:
        return []
    results = []
    for root_path in (r"SOFTWARE\WOW6432Node\PassThruSupport.04.04",
                      r"SOFTWARE\PassThruSupport.04.04"):
        try:
            root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, root_path)
        except OSError:
            continue
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            try:
                k = winreg.OpenKey(root, sub)
                name, _ = winreg.QueryValueEx(k, "Name")
                dll, _ = winreg.QueryValueEx(k, "FunctionLibrary")
                results.append((str(name), str(dll)))
            except OSError:
                continue
    return results


def _pick_dll(preferred=None):
    devs = list_devices()
    if preferred:
        return preferred
    if not devs:
        return None
    # prefer something that looks like a Mongoose / JLR device
    for name, dll in devs:
        if "mongoose" in name.lower() or "jlr" in name.lower() or "jaguar" in name.lower() or "land" in name.lower():
            return dll
    return devs[0][1]


def read_vin(dll_path=None):
    """
    Try to read the VIN. Returns (vin_or_None, message).
    Never raises; all failures come back as a message.
    """
    if not _is_windows():
        return None, "VIN auto-read only works on Windows with a J2534 driver."

    dll_path = _pick_dll(dll_path)
    if not dll_path:
        return None, ("No J2534 driver found. Install the cable's driver "
                      "(e.g. Mongoose-Plus JLR) and reconnect.")

    try:
        lib = ctypes.WinDLL(dll_path)
    except OSError as e:
        return None, "Could not load J2534 driver:\n%s" % e

    # bind the functions we need
    try:
        lib.PassThruOpen.argtypes = [c_void_p, POINTER(c_ulong)]
        lib.PassThruOpen.restype = c_long
        lib.PassThruClose.argtypes = [c_ulong]
        lib.PassThruConnect.argtypes = [c_ulong, c_ulong, c_ulong, c_ulong, POINTER(c_ulong)]
        lib.PassThruDisconnect.argtypes = [c_ulong]
        lib.PassThruReadMsgs.argtypes = [c_ulong, POINTER(PASSTHRU_MSG), POINTER(c_ulong), c_ulong]
        lib.PassThruWriteMsgs.argtypes = [c_ulong, POINTER(PASSTHRU_MSG), POINTER(c_ulong), c_ulong]
        lib.PassThruStartMsgFilter.argtypes = [c_ulong, c_ulong, POINTER(PASSTHRU_MSG),
                                               POINTER(PASSTHRU_MSG), POINTER(PASSTHRU_MSG),
                                               POINTER(c_ulong)]
    except AttributeError as e:
        return None, "J2534 driver is missing an expected function:\n%s" % e

    dev = c_ulong(0)
    if lib.PassThruOpen(None, byref(dev)) != STATUS_NOERROR:
        return None, "PassThruOpen failed. Is the cable connected?"

    chan = c_ulong(0)
    try:
        if lib.PassThruConnect(dev, ISO15765, ISO15765_FRAME_PAD,
                               PROTOCOL_CAN_500K, byref(chan)) != STATUS_NOERROR:
            return None, "Could not connect to the vehicle CAN bus (ISO15765 500k)."

        # 11-bit OBD addressing: request 0x7DF, responses 0x7E8..0x7EF, flow 0x7E0
        ok = _setup_flow_filter(lib, chan)
        if not ok:
            return None, "Could not set up the OBD message filter."

        vin = _request_vin(lib, chan)
        if vin:
            return vin, "VIN read from vehicle."
        return None, ("No VIN response from the vehicle. The car may not support "
                      "generic OBD VIN, or the cable is in use by SDD.")
    finally:
        try:
            lib.PassThruDisconnect(chan)
        except Exception:
            pass
        try:
            lib.PassThruClose(dev)
        except Exception:
            pass


def _mk_msg(data_bytes):
    m = PASSTHRU_MSG()
    m.ProtocolID = ISO15765
    m.TxFlags = ISO15765_FRAME_PAD
    m.DataSize = len(data_bytes)
    for i, b in enumerate(data_bytes):
        m.Data[i] = b
    return m


def _setup_flow_filter(lib, chan):
    # mask/pattern match the physical response id 0x7E8; flow control sends 0x7E0
    mask = _mk_msg([0xFF, 0xFF, 0xFF, 0xFF])
    patt = _mk_msg([0x00, 0x00, 0x07, 0xE8])
    flow = _mk_msg([0x00, 0x00, 0x07, 0xE0])
    fid = c_ulong(0)
    rc = lib.PassThruStartMsgFilter(chan, FLOW_CONTROL_FILTER,
                                    byref(mask), byref(patt), byref(flow), byref(fid))
    return rc == STATUS_NOERROR


def _request_vin(lib, chan):
    # Mode 09 PID 02 to functional address 0x7DF
    req = _mk_msg([0x00, 0x00, 0x07, 0xDF, 0x09, 0x02])
    cnt = c_ulong(1)
    if lib.PassThruWriteMsgs(chan, byref(req), byref(cnt), 1000) != STATUS_NOERROR:
        return None

    # read responses; ISO15765 layer reassembles multi-frame for us
    import time
    deadline = time.time() + 2.0
    while time.time() < deadline:
        resp = PASSTHRU_MSG()
        n = c_ulong(1)
        rc = lib.PassThruReadMsgs(chan, byref(resp), byref(n), 500)
        if rc != STATUS_NOERROR or n.value == 0:
            continue
        data = bytes(resp.Data[:resp.DataSize])
        vin = _parse_vin(data)
        if vin:
            return vin
    return None


def _parse_vin(data):
    # data starts with 4-byte CAN id, then the OBD payload
    if len(data) < 7:
        return None
    payload = data[4:]
    # expect 0x49 (0x09+0x40) then PID 0x02 then (count) then 17 ascii
    if 0x49 in payload:
        idx = payload.index(0x49)
        rest = payload[idx:]
        if len(rest) >= 3 and rest[1] == 0x02:
            ascii_bytes = rest[3:]
            text = "".join(chr(b) for b in ascii_bytes if 32 <= b < 127)
            text = text.strip()
            if len(text) >= 17:
                return text[:17]
            if 11 <= len(text) < 17:
                return text  # partial; caller can still use last 6
    return None


if __name__ == "__main__":
    print("Platform windows:", _is_windows())
    print("Devices:", list_devices())
    print(read_vin())
