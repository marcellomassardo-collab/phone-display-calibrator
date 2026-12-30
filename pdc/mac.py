"""macOS: colour profile of the display with the correction inside (ColorSync loads it by itself), plus the table at once."""
import ctypes as C
import os

import numpy as np

from . import displays as D

CF = '/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation'
CG = '/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics'
CS = '/System/Library/Frameworks/ColorSync.framework/ColorSync'


class Rect(C.Structure):
    _fields_ = [(n, C.c_double) for n in 'xywh']


class Mac:
    def __init__(self):
        P, I = C.c_void_p, C.c_uint32
        self.cf, self.cg, self.cs = C.CDLL(CF), C.CDLL(CG), C.CDLL(CS)
        for lib, name, res, args in (
                (self.cf, 'CFStringCreateWithCString', P, [P, C.c_char_p, I]), (self.cf, 'CFStringGetCString', C.c_bool, [P, C.c_char_p, C.c_long, I]),
                (self.cf, 'CFUUIDCreateString', P, [P, P]), (self.cf, 'CFURLCreateFromFileSystemRepresentation', P, [P, C.c_char_p, C.c_long, C.c_bool]),
                (self.cf, 'CFDictionaryCreate', P, [P, P, P, C.c_long, P, P]), (self.cf, 'CFDataGetLength', C.c_long, [P]), (self.cf, 'CFDataGetBytePtr', P, [P]), (self.cf, 'CFRelease', None, [P]),
                (self.cg, 'CGGetActiveDisplayList', C.c_int, [I, P, P]), (self.cg, 'CGDisplayBounds', Rect, [I]), (self.cg, 'CGDisplayCopyDisplayMode', P, [I]),
                (self.cg, 'CGDisplayModeGetRefreshRate', C.c_double, [P]), (self.cg, 'CGDisplayModeRelease', None, [P]), (self.cg, 'CGDisplayIsBuiltin', I, [I]),
                (self.cg, 'CGDisplayCopyColorSpace', P, [I]), (self.cg, 'CGColorSpaceCopyICCData', P, [P]), (self.cg, 'CGSetDisplayTransferByTable', C.c_int, [I, I, P, P, P]),
                (self.cg, 'CGGetDisplayTransferByTable', C.c_int, [I, I, P, P, P, P]),
                (self.cs, 'CGDisplayCreateUUIDFromDisplayID', P, [I]), (self.cs, 'ColorSyncDeviceSetCustomProfiles', C.c_bool, [P, P, P])):
            f = getattr(lib, name)
            f.restype, f.argtypes = res, args

    def _const(self, name):
        return C.c_void_p.in_dll(self.cs, name).value

    def _text(self, s):
        b = C.create_string_buffer(256)
        self.cf.CFStringGetCString(s, b, 256, 0x08000100)
        return b.value.decode('utf-8', 'replace')

    def list(self):
        ids, n, out = (C.c_uint32 * 16)(), C.c_uint32(), []
        self.cg.CGGetActiveDisplayList(16, ids, C.byref(n))
        for k in range(n.value):
            i = ids[k]
            r, m = self.cg.CGDisplayBounds(i), self.cg.CGDisplayCopyDisplayMode(i)
            hz = self.cg.CGDisplayModeGetRefreshRate(m) if m else 0
            if m:
                self.cg.CGDisplayModeRelease(m)
            u = self.cs.CGDisplayCreateUUIDFromDisplayID(i)
            key = self._text(self.cf.CFUUIDCreateString(None, u)) if u else str(i)
            name = 'Built-in display' if self.cg.CGDisplayIsBuiltin(i) else f'Display {k + 1}'
            out.append(D.Display(key, name, int(r.x), int(r.y), int(r.w), int(r.h), hz or 60., handle=(i, u)))
        return out

    def _current_icc(self, d):
        s = self.cg.CGDisplayCopyColorSpace(d.handle[0])
        data = self.cg.CGColorSpaceCopyICCData(s) if s else None
        return C.string_at(self.cf.CFDataGetBytePtr(data), self.cf.CFDataGetLength(data)) if data else None

    def _set_profile(self, d, path):
        """path None = back to the factory profile"""
        if path:
            b = os.fsencode(path)
            value = self.cf.CFURLCreateFromFileSystemRepresentation(None, b, len(b), False)
        else:
            value = C.c_void_p.in_dll(self.cf, 'kCFNull').value
        key, scope = self._const('kColorSyncDeviceDefaultProfileID'), self._const('kColorSyncProfileUserScope')
        keys, values = (C.c_void_p * 2)(key, scope), (C.c_void_p * 2)(value, C.c_void_p.in_dll(self.cf, 'kCFPreferencesCurrentUser').value)
        kcb = C.addressof(C.c_char.in_dll(self.cf, 'kCFTypeDictionaryKeyCallBacks'))
        vcb = C.addressof(C.c_char.in_dll(self.cf, 'kCFTypeDictionaryValueCallBacks'))
        return self.cs.ColorSyncDeviceSetCustomProfiles(self._const('kColorSyncDisplayDeviceClass'), d.handle[1], self.cf.CFDictionaryCreate(None, keys, values, 2, kcb, vcb))

    def _table(self, d, t=None):
        size = 256
        f = lambda a: (C.c_float * size)(*a)
        if t is None:
            r, g, b, n = (C.c_float * size)(), (C.c_float * size)(), (C.c_float * size)(), C.c_uint32()
            if self.cg.CGGetDisplayTransferByTable(d.handle[0], size, r, g, b, C.byref(n)) or not n.value:
                return None
            return np.array([list(r)[:n.value], list(g)[:n.value], list(b)[:n.value]])
        return self.cg.CGSetDisplayTransferByTable(d.handle[0], size, *(f(c) for c in D.table(t, size))) == 0

    def apply(self, d, curve, gamma, folder):
        base = self._current_icc(d)
        tags = D.read_tags(base) if base else D.srgb_tags()
        tags = {k: v for k, v in tags.items() if k not in (b'vcgt', b'vcgp', b'ndin', b'mmod', b'dscm')}
        tags[b'vcgt'] = D.vcgt(curve)
        name = f'{D.TAG} {d.key[:8]} {gamma:.1f}'
        where = os.path.expanduser('~/Library/ColorSync/Profiles')
        os.makedirs(where, exist_ok=True)
        path = os.path.join(where, name + '.icc')
        with open(path, 'wb') as f:
            f.write(D.write_icc(tags, name))
        kept = self._set_profile(d, path)
        if not self._table(d, curve) and not kept:
            raise OSError('driver_refused')
        D.remember(d, curve, profile=path, kept=bool(kept))

    def remove(self, d):
        token = {'display': d, 'table': self._table(d), 'book': D.remembered(d)}
        if token['book']:
            self._set_profile(d, None)
        self._table(d, np.tile(np.linspace(0, 1, 256), (3, 1)))
        D.forget(d)
        return token

    def restore(self, token):
        d = token['display']
        if token['book']:
            b = dict(token['book'])
            self._set_profile(d, b.get('profile'))
            D.remember(d, b.pop('curve'), **b)
        if token['table'] is not None:
            self._table(d, token['table'])

    def at_login(self):
        for d in self.list():
            r = D.remembered(d)
            if r and not r.get('kept'):
                self._table(d, r['curve'])
