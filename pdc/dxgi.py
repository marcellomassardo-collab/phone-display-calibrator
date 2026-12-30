"""Asks DXGI which luminance range Windows declares for a display."""
import ctypes as C
import struct
import uuid


def _guid(s):
    return (C.c_ubyte * 16)(*uuid.UUID(s).bytes_le)


def _method(p, index, *types):
    return C.WINFUNCTYPE(C.c_long, C.c_void_p, *types)(C.cast(C.cast(p, C.POINTER(C.c_void_p))[0], C.POINTER(C.c_void_p))[index])


def _release(p):
    if p:
        C.WINFUNCTYPE(C.c_ulong, C.c_void_p)(C.cast(C.cast(p, C.POINTER(C.c_void_p))[0], C.POINTER(C.c_void_p))[2])(p)


def luminance(gdi_name):
    factory, i = C.c_void_p(), 0
    if C.WinDLL('dxgi').CreateDXGIFactory1(_guid('770aae78-f26f-4dba-a829-253c83d1b387'), C.byref(factory)):
        return None
    try:
        while True:
            adapter, j = C.c_void_p(), 0
            if _method(factory, 12, C.c_uint, C.c_void_p)(factory, i, C.byref(adapter)):
                return None
            i += 1
            while True:
                output, six = C.c_void_p(), C.c_void_p()
                if _method(adapter, 7, C.c_uint, C.c_void_p)(adapter, j, C.byref(output)):
                    break
                j += 1
                bad = _method(output, 0, C.c_void_p, C.c_void_p)(output, _guid('068346e8-aaec-4b84-add7-137f513f77a1'), C.byref(six))
                _release(output)
                if bad:
                    continue
                b = C.create_string_buffer(256)
                bad = _method(six, 27, C.c_void_p)(six, b)
                _release(six)
                if not bad and b.raw[:64].decode('utf-16le', 'ignore').split('\0')[0] == gdi_name:
                    low, high, full = struct.unpack_from('<3f', b.raw, 96 + 8 + 32)
                    return (low, high, full) if high > 0 else None
            _release(adapter)
    finally:
        _release(factory)
