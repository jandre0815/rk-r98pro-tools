# SPDX-License-Identifier: GPL-2.0-or-later
"""Print HID report sizes for each R98 Pro vendor interface. Uses Windows' cached
descriptor data only (HidP_GetCaps); sends nothing to the keyboard."""
import ctypes
from ctypes import wintypes

import hid

hid_dll = ctypes.WinDLL("hid.dll")
k32 = ctypes.WinDLL("kernel32", use_last_error=True)


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [("Usage", ctypes.c_ushort), ("UsagePage", ctypes.c_ushort),
                ("InputReportByteLength", ctypes.c_ushort),
                ("OutputReportByteLength", ctypes.c_ushort),
                ("FeatureReportByteLength", ctypes.c_ushort),
                ("Reserved", ctypes.c_ushort * 17)] + [
                (n, ctypes.c_ushort) for n in (
                    "NumberLinkCollectionNodes", "NumberInputButtonCaps", "NumberInputValueCaps",
                    "NumberInputDataIndices", "NumberOutputButtonCaps", "NumberOutputValueCaps",
                    "NumberOutputDataIndices", "NumberFeatureButtonCaps", "NumberFeatureValueCaps",
                    "NumberFeatureDataIndices")]


k32.CreateFileW.restype = wintypes.HANDLE
for d in hid.enumerate(0x258A, 0x0215):
    if d["usage_page"] < 0xFF00:
        continue
    path = d["path"].decode()
    # access 0: query-only handle, no read/write access needed
    h = k32.CreateFileW(path, 0, 3, None, 3, 0, None)
    pp = ctypes.c_void_p()
    caps = HIDP_CAPS()
    if hid_dll.HidD_GetPreparsedData(h, ctypes.byref(pp)):
        hid_dll.HidP_GetCaps(pp, ctypes.byref(caps))
        hid_dll.HidD_FreePreparsedData(pp)
    k32.CloseHandle(h)
    print(f"{hex(d['usage_page'])} col={path.split('&')[4][:5]} in={caps.InputReportByteLength} "
          f"out={caps.OutputReportByteLength} feature={caps.FeatureReportByteLength}")


# --- report IDs per feature report (HidP_GetValueCaps / HidP_GetButtonCaps, HidP_Feature = 2)
class VALUE_CAPS(ctypes.Structure):
    _fields_ = [("UsagePage", ctypes.c_ushort), ("ReportID", ctypes.c_ubyte),
                ("IsAlias", ctypes.c_ubyte), ("BitField", ctypes.c_ushort),
                ("LinkCollection", ctypes.c_ushort), ("LinkUsage", ctypes.c_ushort),
                ("LinkUsagePage", ctypes.c_ushort), ("IsRange", ctypes.c_ubyte),
                ("IsStringRange", ctypes.c_ubyte), ("IsDesignatorRange", ctypes.c_ubyte),
                ("IsAbsolute", ctypes.c_ubyte), ("HasNull", ctypes.c_ubyte),
                ("Reserved", ctypes.c_ubyte), ("BitSize", ctypes.c_ushort),
                ("ReportCount", ctypes.c_ushort), ("Reserved2", ctypes.c_ushort * 5),
                ("UnitsExp", ctypes.c_ulong), ("Units", ctypes.c_ulong),
                ("LogicalMin", ctypes.c_long), ("LogicalMax", ctypes.c_long),
                ("PhysicalMin", ctypes.c_long), ("PhysicalMax", ctypes.c_long),
                ("Rest", ctypes.c_ubyte * 16)]


print("--- feature report IDs")
for d in hid.enumerate(0x258A, 0x0215):
    if d["usage_page"] < 0xFF00:
        continue
    path = d["path"].decode()
    h = k32.CreateFileW(path, 0, 3, None, 3, 0, None)
    pp = ctypes.c_void_p()
    hid_dll.HidD_GetPreparsedData(h, ctypes.byref(pp))
    arr = (VALUE_CAPS * 32)()
    n = ctypes.c_ushort(32)
    hid_dll.HidP_GetValueCaps(2, arr, ctypes.byref(n), pp)
    ids = sorted({(arr[i].ReportID, arr[i].BitSize * arr[i].ReportCount // 8) for i in range(n.value)})
    hid_dll.HidD_FreePreparsedData(pp)
    k32.CloseHandle(h)
    col = path.upper().split("&COL")[1][:2]
    print(f"{hex(d['usage_page'])} Col{col}: (reportID, bytes) = {ids}")
