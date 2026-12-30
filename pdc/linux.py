"""Linux. X11: graphics card table through XRandR, re-applied at login. Wayland: colour profile given to KDE or to colord (GNOME)."""
import ctypes as C
import ctypes.util
import json
import os
import re
import shutil
import sys

import numpy as np

from . import displays as D


class Gamma(C.Structure):
    _fields_ = [('size', C.c_int), ('r', C.POINTER(C.c_ushort)), ('g', C.POINTER(C.c_ushort)), ('b', C.POINTER(C.c_ushort))]


def parse_xrandr(text):
    """[(output, w, h, x, y, refresh, crtc)] from `xrandr --verbose`"""
    out, cur = [], None
    for line in text.splitlines():
        m = re.match(r'(\S+) connected (?:primary )?(\d+)x(\d+)\+(-?\d+)\+(-?\d+)', line)
        if m:
            cur = [m[1], *(int(v) for v in m.groups()[1:]), 60., None]
            out.append(cur)
        elif re.match(r'\S', line):
            cur = None
        elif cur:
            m = re.match(r'\s+CRTC:\s+(\d+)', line)
            if m:
                cur[6] = int(m[1])
            if '*current' in line:
                cur.append(True)
            m = re.match(r'\s+v:.*?clock\s+([\d.]+)Hz', line)
            if m and len(cur) == 8:
                cur[5] = float(m[1])
                cur.pop()
    return [tuple(c[:7]) for c in out]


class Linux:
    def __init__(self):
        self.wayland = bool(os.environ.get('WAYLAND_DISPLAY'))
        self.kde = 'KDE' in os.environ.get('XDG_CURRENT_DESKTOP', '').upper()

    def list(self):
        if self.wayland and self.kde and shutil.which('kscreen-doctor'):
            try:
                o = json.loads(D.run('kscreen-doctor', '-j') or '{}').get('outputs', [])
            except ValueError:
                o = []
            r = []
            for d in o:
                if d.get('enabled') and d.get('connected', True):
                    mode = next((m for m in d.get('modes', []) if m.get('id') == d.get('currentModeId')), {})
                    s, z, p = d.get('scale') or 1, d.get('size') or mode.get('size') or {'width': 1920, 'height': 1080}, d.get('pos', {'x': 0, 'y': 0})
                    r.append(D.Display(d['name'], d['name'], p['x'], p['y'], round(z['width'] / s), round(z['height'] / s), mode.get('refreshRate') or 60., bool(d.get('hdr')), handle='kde'))
            if r:
                return r
        t = D.run('xrandr', '--verbose') or ''
        return [D.Display(n, n, x, y, w, h, hz, handle='colord' if self.wayland else 'x11') for n, w, h, x, y, hz, _ in parse_xrandr(t)]

    def _x11(self, d, values=None):
        """reads (values None) or writes the table of the output's crtc"""
        x, r = C.CDLL(ctypes.util.find_library('X11') or 'libX11.so.6'), C.CDLL(ctypes.util.find_library('Xrandr') or 'libXrandr.so.2')
        x.XOpenDisplay.restype, x.XOpenDisplay.argtypes = C.c_void_p, [C.c_char_p]
        x.XDefaultRootWindow.restype, x.XDefaultRootWindow.argtypes = C.c_ulong, [C.c_void_p]
        x.XCloseDisplay.argtypes = x.XFlush.argtypes = [C.c_void_p]
        r.XRRGetScreenResourcesCurrent.restype, r.XRRGetScreenResourcesCurrent.argtypes = C.c_void_p, [C.c_void_p, C.c_ulong]
        r.XRRGetCrtcGammaSize.argtypes = [C.c_void_p, C.c_ulong]
        r.XRRGetCrtcGamma.restype, r.XRRGetCrtcGamma.argtypes = C.POINTER(Gamma), [C.c_void_p, C.c_ulong]
        r.XRRSetCrtcGamma.argtypes = [C.c_void_p, C.c_ulong, C.POINTER(Gamma)]

        class Resources(C.Structure):
            _fields_ = [('t', C.c_ulong), ('ct', C.c_ulong), ('ncrtc', C.c_int), ('crtcs', C.POINTER(C.c_ulong))]
        index = next((c for n, *_, c in parse_xrandr(D.run('xrandr', '--verbose') or '') if n == d.key), None)
        dpy = x.XOpenDisplay(None)
        if not dpy or index is None:
            return None
        try:
            res = C.cast(r.XRRGetScreenResourcesCurrent(dpy, x.XDefaultRootWindow(dpy)), C.POINTER(Resources)).contents
            crtc = res.crtcs[index]
            n = r.XRRGetCrtcGammaSize(dpy, crtc)
            if n < 2:
                return None
            g = r.XRRGetCrtcGamma(dpy, crtc)
            chan = (g.contents.r, g.contents.g, g.contents.b)
            if values is None:
                return np.array([[c[i] for i in range(n)] for c in chan]) / 65535
            for c, v in zip(chan, D.table(values, n)):
                for i in range(n):
                    c[i] = int(round(float(np.clip(v[i], 0, 1)) * 65535))
            r.XRRSetCrtcGamma(dpy, crtc, g)
            x.XFlush(dpy)
            back = r.XRRGetCrtcGamma(dpy, crtc).contents         # some drivers accept the table and ignore it
            return all(abs(a[i] - c[i]) < 600 for a, c in zip((back.r, back.g, back.b), chan) for i in range(n))
        finally:
            x.XCloseDisplay(dpy)

    def _colord_device(self, d):
        t, path = D.run('colormgr', 'get-devices-by-kind', 'display') or '', None
        for line in t.splitlines():
            k, _, v = line.partition(':')
            if k.strip() == 'Object Path':
                path = v.strip()
            if 'XRANDR_name' in line and v.strip().split('=')[-1] == d.key:
                return path
        return None

    def apply(self, d, curve, gamma, folder):
        name = f'{D.TAG} {d.key} {gamma:.1f}'
        path = os.path.join(folder, name.replace(' ', '_') + '.icc')
        if d.hdr:
            raise OSError('hdr_not_here')
        with open(path, 'wb') as f:
            f.write(D.write_icc({**D.srgb_tags(), b'vcgt': D.vcgt(curve)}, name))
        if d.handle == 'x11':
            if not self._x11(d, curve):
                raise OSError('driver_refused')
        elif d.handle == 'kde':
            if D.run('kscreen-doctor', f'output.{d.key}.iccprofile.{path}', f'output.{d.key}.colorProfileSource.ICC') is None and D.run('kscreen-doctor', f'output.{d.key}.iccprofile.{path}') is None:
                raise OSError('driver_refused')
        else:
            dev, t = self._colord_device(d), D.run('colormgr', 'import-profile', path) or ''
            m = re.search(r'Object Path:\s*(\S+)', t)
            if not dev or not m or D.run('colormgr', 'device-add-profile', dev, m[1]) is None or D.run('colormgr', 'device-make-profile-default', dev, m[1]) is None:
                raise OSError('driver_refused')
        D.remember(d, curve, profile=path, how=d.handle)
        self._login(True)

    def remove(self, d):
        token = {'display': d, 'book': D.remembered(d), 'table': self._x11(d) if d.handle == 'x11' else None}
        if d.handle == 'x11':
            self._x11(d, np.tile(np.linspace(0, 1, 256), (3, 1)))
        elif token['book'] and d.handle == 'kde':
            D.run('kscreen-doctor', f'output.{d.key}.colorProfileSource.sRGB')
        elif token['book']:
            dev = self._colord_device(d)
            m = re.search(r'Object Path:\s*(\S+)', D.run('colormgr', 'find-profile-by-filename', token['book']['profile']) or '')
            if dev and m:
                D.run('colormgr', 'device-remove-profile', dev, m[1])
        D.forget(d)
        if not D._book():
            self._login(False)
        return token

    def restore(self, token):
        d, b = token['display'], token['book']
        if b:
            b = dict(b)
            curve, path = b.pop('curve'), b.get('profile', '')
            m = re.search(r'(\d\.\d)\.icc$', path)
            self.apply(d, curve, float(m[1]) if m else 2.2, os.path.dirname(path))
        elif token['table'] is not None:
            self._x11(d, token['table'])

    def at_login(self):
        for d in self.list():
            r = D.remembered(d)
            if r and d.handle == 'x11':
                self._x11(d, r['curve'])

    def _login(self, on):
        p = os.path.expanduser('~/.config/autostart/phone-display-calibrator.desktop')
        if on and getattr(sys, 'frozen', False):
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'w', encoding='utf-8') as f:
                f.write(f'[Desktop Entry]\nType=Application\nName=Phone Display Calibrator\nExec="{os.environ.get("APPIMAGE") or sys.executable}" --apply\nX-GNOME-Autostart-enabled=true\nNoDisplay=true\n')
        elif not on and os.path.exists(p):
            os.remove(p)
