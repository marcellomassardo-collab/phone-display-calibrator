"""Windows 10/11. HDR: colour profile with an MHC2 table (Windows 11). SDR: profile + graphics card table, re-applied at login."""
import ctypes as C
import os
import re
import struct
import sys
import time
from ctypes import wintypes as W

import numpy as np

from . import displays as D
from .words import t


class DD(C.Structure):
    _fields_ = [('cb', W.DWORD), ('n', W.WCHAR * 32), ('s', W.WCHAR * 128), ('f', W.DWORD), ('id', W.WCHAR * 128), ('k', W.WCHAR * 128)]


class DM(C.Structure):
    _fields_ = [('n', W.WCHAR * 32), ('a', W.WORD), ('b', W.WORD), ('size', W.WORD), ('extra', W.WORD), ('fields', W.DWORD), ('x', W.LONG), ('y', W.LONG), ('o', W.DWORD), ('fo', W.DWORD),
                ('c', W.SHORT * 5), ('fn', W.WCHAR * 32), ('lp', W.WORD), ('bpp', W.DWORD), ('w', W.DWORD), ('h', W.DWORD), ('df', W.DWORD), ('hz', W.DWORD), ('rest', W.DWORD * 8)]


class LUID(C.Structure):
    _fields_ = [('lo', W.DWORD), ('hi', W.LONG)]


ICC, SCOPE_USER, STANDARD, EXTENDED = 0, 1, 7, 8
RUN = r'Software\Microsoft\Windows\CurrentVersion\Run'


def _hr(r):
    return r & 0xffffffff


class Windows:
    def __init__(self):
        self.u, self.g = C.WinDLL('user32'), C.WinDLL('gdi32')
        self.m = C.WinDLL('mscms', use_last_error=True)
        self.g.CreateDCW.restype = C.c_void_p
        self.g.CreateDCW.argtypes = [W.LPCWSTR, W.LPCWSTR, W.LPCWSTR, C.c_void_p]
        for f in (self.g.GetDeviceGammaRamp, self.g.SetDeviceGammaRamp):
            f.argtypes = [C.c_void_p, C.c_void_p]
        self.g.DeleteDC.argtypes = [C.c_void_p]
        self.modern = hasattr(self.m, 'ColorProfileAddDisplayAssociation')
        if self.modern:
            self.m.ColorProfileAddDisplayAssociation.argtypes = [C.c_int, W.LPCWSTR, LUID, W.UINT, W.BOOL, W.BOOL]
            self.m.ColorProfileRemoveDisplayAssociation.argtypes = [C.c_int, W.LPCWSTR, LUID, W.UINT, W.BOOL]
            self.m.ColorProfileGetDisplayDefault.argtypes = [C.c_int, LUID, W.UINT, C.c_int, C.c_int, C.POINTER(C.c_wchar_p)]
            for f in ('AddDisplayAssociation', 'RemoveDisplayAssociation', 'GetDisplayDefault'):
                getattr(self.m, 'ColorProfile' + f).restype = C.c_long

    def _paths(self):
        """{gdi name: (source luid, source id, friendly name, hdr on, sdr white)}"""
        u, a, b = self.u, W.UINT(), W.UINT()
        if u.GetDisplayConfigBufferSizes(2, C.byref(a), C.byref(b)):
            return {}
        p, m = (C.c_ubyte * (72 * a.value))(), (C.c_ubyte * (64 * b.value))()
        if u.QueryDisplayConfig(2, C.byref(a), p, C.byref(b), m, None):
            return {}
        p, out = bytes(p), {}

        def ask(kind, size, lo, hi, i):
            q = C.create_string_buffer(struct.pack('<iIIiI', kind, size, lo, hi, i) + b'\0' * (size - 20), size)
            return q.raw if u.DisplayConfigGetDeviceInfo(q) == 0 else None
        for k in range(a.value):
            slo, shi, sid = struct.unpack_from('<IiI', p, 72 * k)
            tlo, thi, tid = struct.unpack_from('<IiI', p, 72 * k + 20)
            src, tgt = ask(1, 84, slo, shi, sid), ask(2, 420, tlo, thi, tid)
            col, white = ask(9, 32, tlo, thi, tid), ask(11, 24, tlo, thi, tid)
            if src:
                name = tgt[36:164].decode('utf-16le', 'ignore').split('\0')[0] if tgt else ''
                if tgt and struct.unpack_from('<I', tgt, 24)[0] in (6, 11, 13, 0x80000000):      # LVDS, embedded DisplayPort/UDI, internal
                    name = name or t('builtin')
                hdr = bool(col and struct.unpack_from('<I', col, 20)[0] & 2)
                out[src[20:84].decode('utf-16le').split('\0')[0]] = (LUID(slo, shi), sid, name, hdr, struct.unpack_from('<I', white, 20)[0] * 80 / 1000 if white else 80.)
        return out

    def list(self):
        paths, out, i = self._paths(), [], 0
        while True:
            d = DD(cb=C.sizeof(DD))
            if not self.u.EnumDisplayDevicesW(None, i, C.byref(d), 0):
                return out
            i += 1
            if not d.f & 1:
                continue
            m, mode = DD(cb=C.sizeof(DD)), DM(size=C.sizeof(DM))
            if not self.u.EnumDisplaySettingsW(d.n, -1, C.byref(mode)):
                continue
            self.u.EnumDisplayDevicesW(d.n, 0, C.byref(m), 1)
            part = m.id.split('#')
            luid, sid, name, hdr, white = paths.get(d.n, (LUID(), 0, '', False, 80.))
            key = re.sub(r'[^\w&]', '_', '_'.join(part[1:3]) if len(part) > 2 else d.n)
            out.append(D.Display(key, name or m.s or d.n, mode.x, mode.y, mode.w, mode.h, float(mode.hz or 60), hdr, white, (d.n, luid, sid)))

    # -- graphics card table (always for SDR; in HDR only to be sure it is neutral)
    def _ramp(self, d, values=None):
        dc = self.g.CreateDCW(d.handle[0], None, None, None)
        try:
            r = (C.c_ushort * 768)()
            if values is None:
                return np.array(r).reshape(3, 256) / 65535 if self.g.GetDeviceGammaRamp(dc, r) else None
            r[:] = [int(v) for v in np.round(np.clip(values, 0, 1) * 65535).ravel()]
            back = (C.c_ushort * 768)()
            return bool(self.g.SetDeviceGammaRamp(dc, r) and self.g.GetDeviceGammaRamp(dc, back) and np.abs(np.array(back, int) - np.array(r, int)).max() < 600)
        finally:
            self.g.DeleteDC(dc)

    def _name(self, d, gamma):
        mode = 'HDR' if d.hdr else 'SDR'
        who = re.sub(r'[^\w ()+-]', '', d.name).strip()[:40] or 'display'
        return f'{D.TAG} {who} - {mode}, {t("contrast")} {gamma:.1f} - {time.strftime("%Y-%m-%d %H.%M.%S")}.icc'   # never reuse a name: Windows may keep the old file

    def _default(self, d):
        if not self.modern:
            return None
        s = C.c_wchar_p()
        r = self.m.ColorProfileGetDisplayDefault(SCOPE_USER, d.handle[1], d.handle[2], ICC, EXTENDED if d.hdr else STANDARD, C.byref(s))
        return s.value if r == 0 else None

    def _luminance(self, d):
        """lowest, highest, full screen: what Windows already tells programs, so that games do not notice"""
        try:
            from .dxgi import luminance
            return luminance(d.handle[0]) or (.01, 1000., 400.)
        except OSError:
            return .01, 1000., 400.

    def apply(self, d, curve, gamma, folder):
        name = self._name(d, gamma)
        path = os.path.join(folder, name)
        if d.hdr:
            if not self.modern or sys.getwindowsversion().build < 22000:
                raise OSError('hdr_needs_windows_11')
            icc = D.hdr_profile(curve, name[:-4], *self._luminance(d))
        else:
            icc = D.write_icc({**D.srgb_tags(), b'vcgt': D.vcgt(curve)}, name[:-4])
        with open(path, 'wb') as f:
            f.write(icc)
        old = self.remove(d)
        try:
            self._activate(d, curve, name, path)
        except OSError:
            self.restore(old)
            raise
        for n in old['profiles']:
            if n.startswith(D.TAG + ' '):
                self.m.UninstallColorProfileW(None, n, True)
        D.remember(d, curve, profile=name, hdr=d.hdr)
        self._login(any(not v.get('hdr') for v in D._book().values()))

    def _activate(self, d, curve, name, path):
        if not self.m.InstallColorProfileW(None, path):
            raise OSError(f'InstallColorProfile {C.get_last_error()}')
        if self.modern:
            r = self.m.ColorProfileAddDisplayAssociation(SCOPE_USER, name, d.handle[1], d.handle[2], True, d.hdr)
            if r and d.hdr:
                raise OSError(f'ColorProfileAddDisplayAssociation {_hr(r):#x}')
        if d.hdr:
            if self._default(d) != name:
                raise OSError('profile_not_active')
        elif not self._ramp(d, D.table(curve, 256)):
            raise OSError('driver_refused')

    def remove(self, d):
        token = {'profiles': [], 'ramp': self._ramp(d), 'book': D.remembered(d), 'display': d}
        while True:                                              # behind the active profile there may be others
            name = self._default(d)
            if not name or name in token['profiles']:
                break
            token['profiles'].append(name)
            self.m.ColorProfileRemoveDisplayAssociation(SCOPE_USER, name, d.handle[1], d.handle[2], d.hdr)
        self._ramp(d, np.tile(np.linspace(0, 1, 256), (3, 1)))
        D.forget(d)
        self._login(any(not v.get('hdr') for v in D._book().values()))
        return token

    def restore(self, token):
        d = token['display']
        for name in reversed(token['profiles']):
            self.m.ColorProfileAddDisplayAssociation(SCOPE_USER, name, d.handle[1], d.handle[2], True, d.hdr)
        if token['ramp'] is not None:
            self._ramp(d, token['ramp'])
        if token['book']:
            b = dict(token['book'])
            D.remember(d, b.pop('curve'), **b)
            self._login(any(not v.get('hdr') for v in D._book().values()))

    def at_login(self):
        for d in self.list():
            r = D.remembered(d)
            if r and not r.get('hdr') and not d.hdr:
                self._ramp(d, D.table(r['curve'], 256))

    def _login(self, on):
        import winreg
        if not getattr(sys, 'frozen', False):
            return
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as k:
            if on:
                winreg.SetValueEx(k, 'PhoneDisplayCalibrator', 0, winreg.REG_SZ, f'"{sys.executable}" --apply')
            else:
                try:
                    winreg.DeleteValue(k, 'PhoneDisplayCalibrator')
                except FileNotFoundError:
                    pass
