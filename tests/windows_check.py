"""Manual check on a real Windows computer: applies a small correction to each display, removes it, puts everything back."""
import sys
import tempfile
import time

import numpy as np

from pdc import displays as D

out = open(sys.argv[1], 'w', encoding='utf-8')


def say(*a):
    print(*a, file=out, flush=True)


b = D.backend()
x = np.linspace(0, 1, 1024)
soft = np.stack([x ** 1.03, x ** 1.03, x ** 1.03])
for d in b.list():
    before, ramp = b._default(d), b._ramp(d)
    say(d.name, 'HDR' if d.hdr else 'SDR', 'before:', before)
    token = b.remove(d)
    say('  removed:', token['profiles'], '-> now', b._default(d))
    try:
        b.apply(d, soft, 2.2, tempfile.mkdtemp())
        got = b._ramp(d)
        say('  applied:', b._default(d), 'table error', None if d.hdr else round(float(np.abs(got - D.table(soft, 256)).max()), 5))
        time.sleep(1.1)
        first = b._default(d)
        b.apply(d, soft ** 1.02, 2.2, tempfile.mkdtemp())
        say('  applied again, new profile:', first != b._default(d))
        mine = b._default(d)
        b.remove(d)
        if mine:
            b.m.UninstallColorProfileW(None, mine, True)
        say('  neutral again:', b._default(d), float(np.abs(b._ramp(d) - np.linspace(0, 1, 256)).max()) < .01, D.remembered(d))
    except Exception as e:
        say('  ERROR', repr(e))
    b.restore(token)
    say('  put back:', b._default(d) == before, float(np.abs(b._ramp(d) - ramp).max()) < .01)
say('END')
