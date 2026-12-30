"""Applies a correction to the displays of this (disposable) computer, removes it, puts it back. Used by the build machines."""
import sys
import tempfile

import numpy as np

from pdc import displays as D

b = D.backend()
x = np.linspace(0, 1, 1024)
soft = np.stack([x ** 1.3, x ** 1.2, x ** 1.1])
read = b._table if sys.platform == 'darwin' else b._x11
bad = 0
for d in b.list():
    def off(curve):
        t = read(d)
        return None if t is None else round(float(np.abs(t - D.table(curve, t.shape[1])).max()), 4)
    flat = np.stack([x, x, x])
    print(d.name, d.w, d.h, d.handle if isinstance(d.handle, str) else '')
    try:
        b.apply(d, soft, 2.2, tempfile.mkdtemp())
    except OSError as e:
        print('  refused:', e, '| table', None if read(d) is None else read(d).shape)
        bad += sys.platform == 'darwin'
        continue
    steps = {'applied': off(soft)}
    kept = D.remembered(d)
    if sys.platform == 'darwin':
        icc = b._current_icc(d)
        print('  profile kept by ColorSync:', kept['kept'], '| active profile is ours:', b'PDC' in (icc or b'').replace(b'\0', b''))
    token = b.remove(d)
    steps['removed'] = off(flat)
    b.restore(token)
    steps['put back'] = off(soft)
    b.remove(d)
    steps['removed again'] = off(flat)
    print('  distance from the wanted table:', steps, '| forgotten:', D.remembered(d) is None)
    bad += any(v is None or v > .02 for v in steps.values())
sys.exit(bool(bad))
