"""Lists the displays and applies / removes corrections. One class per system, same methods:

list()            -> [Display]
apply(d, curve, gamma, folder)   make the correction active and permanent
remove(d)         take our correction away; returns what is needed by restore()
restore(token)    put back what remove() took away
at_login()        re-apply, for systems that forget
"""
import dataclasses
import json
import os
import struct
import subprocess
import sys

import numpy as np

from . import core

TAG = 'PDC'


@dataclasses.dataclass
class Display:
    key: str            # stable identifier of the monitor
    name: str
    x: int
    y: int
    w: int
    h: int
    refresh: float
    hdr: bool = False
    sdr_white: float = 80.
    handle: object = None

    def signal(self):
        return core.HdrSignal(self.sdr_white) if self.hdr else core.SdrSignal()


def data_dir():
    if sys.platform == 'win32':
        base = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~')
    elif sys.platform == 'darwin':
        base = os.path.expanduser('~/Library/Application Support')
    else:
        base = os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share')
    d = os.path.join(base, 'PhoneDisplayCalibrator')
    os.makedirs(d, exist_ok=True)
    return d


# ---------------------------------------------------------------- ICC profiles
def _s15(a):
    return np.round(np.asarray(a, float) * 65536).astype('>i4').tobytes()


def _text(s):
    d = s.encode('utf-16be')
    return b'mluc' + struct.pack('>IIIHHII', 0, 1, 12, 0x656e, 0x5553, len(d), 28) + d


def _xyz(*v):
    return b'XYZ \0\0\0\0' + _s15(v)


def read_tags(icc):
    n = struct.unpack_from('>I', icc, 128)[0]
    out = {}
    for k in range(n):
        s, o, l = struct.unpack_from('>4sII', icc, 132 + 12 * k)
        out[s] = icc[o:o + l]
    return out


def srgb_tags():
    x = np.linspace(0, 1, 1024)
    trc = b'curv\0\0\0\0' + struct.pack('>I', 1024) + np.round(core.srgb_to_linear(x) * 65535).astype('>u2').tobytes()
    return {b'rXYZ': _xyz(.4360, .2225, .0139), b'gXYZ': _xyz(.3851, .7169, .0971), b'bXYZ': _xyz(.1431, .0606, .7141),
            b'wtpt': _xyz(.9642, 1, .8249), b'rTRC': trc, b'gTRC': trc, b'bTRC': trc}


def write_icc(tags, name):
    tags = dict(tags)
    tags[b'desc'], tags[b'cprt'] = _text(name), _text('CC0')
    head = bytearray(128)
    struct.pack_into('>4sI4s4s4s', head, 4, b'\0\0\0\0', 0x04300000, b'mntr', b'RGB ', b'XYZ ')
    struct.pack_into('>6H', head, 24, 2026, 1, 1, 0, 0, 0)
    head[36:40] = b'acsp'
    head[68:80] = _s15([.9642, 1, .8249])
    pos, table, body = 132 + 12 * len(tags), b'', b''
    for s, d in tags.items():
        d += b'\0' * (-len(d) % 4)
        table += struct.pack('>4sII', s, pos + len(body), len(d))
        body += d
    struct.pack_into('>I', head, 0, pos + len(body))
    return bytes(head) + struct.pack('>I', len(tags)) + table + body


def vcgt(curve, size=256):
    x, i = np.linspace(0, 1, size), np.linspace(0, 1, curve.shape[1])
    v = np.stack([np.interp(x, i, c) for c in curve])
    return b'vcgt\0\0\0\0' + struct.pack('>IHHH', 0, 3, size, 2) + np.round(v * 65535).astype('>u2').tobytes()


def mhc2(curve, lowest, highest):
    """Windows 11 hardware colour pipeline: one table per channel, on the PQ signal"""
    n = curve.shape[1]
    size = 8 + 4 * n
    return (b'MHC2' + struct.pack('>IIiiIIII', 0, n, round(lowest * 65536), round(highest * 65536), 36, 84, 84 + size, 84 + 2 * size)
            + _s15([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0]) + b''.join(b'sf32\0\0\0\0' + _s15(c) for c in curve))


def hdr_profile(curve, name, lowest, highest, full):
    t = srgb_tags()
    t.update({b'rXYZ': _xyz(.6370, .2627, 0), b'gXYZ': _xyz(.1446, .6780, .0281), b'bXYZ': _xyz(.1689, .0593, 1.0610), b'wtpt': _xyz(.9505, 1, 1.0891)})
    for k in (b'rTRC', b'gTRC', b'bTRC'):
        t[k] = b'curv\0\0\0\0' + struct.pack('>IH', 1, 0x0233) + b'\0\0'
    t[b'chad'] = b'sf32\0\0\0\0' + _s15([1, 0, 0, 0, 1, 0, 0, 0, 1])
    t[b'lumi'], t[b'MHC2'] = _xyz(full, full, full), mhc2(curve, lowest, highest)
    return write_icc(t, name)


# ---------------------------------------------------------------- what we applied, remembered in one file
def _book(change=None):
    p = os.path.join(data_dir(), 'applied.json')
    try:
        with open(p, encoding='utf-8') as f:
            b = json.load(f)
    except (OSError, ValueError):
        b = {}
    if change:
        change(b)
        with open(p + '.new', 'w', encoding='utf-8') as f:
            json.dump(b, f)
        os.replace(p + '.new', p)
    return b


def remember(d, curve, **more):
    _book(lambda b: b.__setitem__(d.key, dict(more, curve=np.round(curve[:, ::max(1, curve.shape[1] // 1024)], 6).tolist())))


def forget(d):
    _book(lambda b: b.pop(d.key, None))


def remembered(d):
    r = _book().get(d.key)
    return r and dict(r, curve=np.array(r['curve']))


def table(curve, size):
    return np.stack([np.interp(np.linspace(0, 1, size), np.linspace(0, 1, curve.shape[1]), c) for c in curve])


def clean_env():
    """a packaged program must not lend its own libraries to the system's programs"""
    e = dict(os.environ)
    if getattr(sys, 'frozen', False) and sys.platform.startswith('linux'):
        old = e.pop('LD_LIBRARY_PATH_ORIG', None)
        e.pop('LD_LIBRARY_PATH', None)
        if old:
            e['LD_LIBRARY_PATH'] = old
    return e


def run(*a):
    try:
        r = subprocess.run(a, capture_output=True, text=True, timeout=20, env=clean_env())
        return r.stdout if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def backend():
    if sys.platform == 'win32':
        from .windows import Windows
        return Windows()
    if sys.platform == 'darwin':
        from .mac import Mac
        return Mac()
    from .linux import Linux
    return Linux()
