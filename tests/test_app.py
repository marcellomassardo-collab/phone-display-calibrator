"""The whole window, from the first page to the result, with a pretend phone and a pretend system."""
import os
import time
import tkinter as tk

import numpy as np
import pytest

from pdc import app as A
from pdc import core, displays
from tests.fake import FakeRig


class FakeBackend:
    def __init__(self):
        self.log = []

    def list(self):
        return [displays.Display('FAKE_1', 'Test display', 40, 40, 960, 540, 60.)]

    def remove(self, d):
        self.log.append('remove')
        return 'token'

    def restore(self, token):
        self.log.append('restore ' + token)

    def apply(self, d, curve, gamma, folder):
        assert curve.shape == (3, 1024) and np.all(np.diff(curve, axis=1) >= 0)
        self.log.append(f'apply {gamma}')


class FakePhone:
    limits = FakeRig.limits

    def __init__(self, seen, **kw):
        self.r, self.seen, self.words = FakeRig(core.SdrSignal(), **kw), seen, []

    def shoot(self, *a):
        self.r.show(self.seen['rgb'])
        return self.r.shoot(*a)

    def say(self, s):
        self.words.append(s)

    def lock(self):
        pass

    def close(self):
        self.words.append('closed')


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setattr(displays, 'data_dir', lambda: str(tmp_path))
    seen, made = {'rgb': (0, 0, 0)}, []
    show = A.Rig.show
    monkeypatch.setattr(A.Rig, 'show', lambda s, rgb, wait=0: (seen.update(rgb=tuple(rgb)), show(s, rgb, 0))[1])
    monkeypatch.setattr(A.time, 'sleep', lambda s: time.sleep(.01) if False else None)

    def go(**kw):
        back = FakeBackend()
        try:
            x = A.App(back, lambda d: made.append(FakePhone(seen, **kw)) or made[-1])
        except tk.TclError as e:
            pytest.skip(str(e))
        return x, back, made

    def until(x, f, seconds=60):
        end = time.time() + seconds
        while time.time() < end:
            x.root.update()
            if f():
                return
        raise AssertionError('too slow')
    return go, until


def picture(x, name):
    if os.environ.get('PDC_SHOTS'):
        from PIL import ImageGrab
        x.root.lift()
        x.root.attributes('-topmost', True)
        for _ in range(30):
            x.root.update()
        r = x.root
        ImageGrab.grab((r.winfo_rootx(), r.winfo_rooty(), r.winfo_rootx() + r.winfo_width(), r.winfo_rooty() + r.winfo_height()), all_screens=True).save(os.path.join(os.environ['PDC_SHOTS'], name))


def test_from_start_to_result(run):
    go, until = run
    x, back, made = go()
    until(x, lambda: str(x.go['state']) == 'normal')
    picture(x, 'home.png')
    x.go.invoke()
    until(x, lambda: hasattr(x, 'gamma') and not x.busy)
    assert back.log == ['remove'] and made[0].words[-1] == 'closed'
    for g in A.GAMMAS:
        x.gamma.set(g)
        x.apply(x.found[0])
    assert back.log[1:] == ['apply 1.8', 'apply 2.0', 'apply 2.2', 'apply 2.4']
    picture(x, 'result.png')
    x.home()
    until(x, lambda: x.old.winfo_ismapped())                     # the measurement was kept
    x.use_saved()
    assert x.response
    x.quit()


def test_a_moved_phone_changes_nothing(run):
    go, until = run
    x, back, made = go(bump=True)
    until(x, lambda: str(x.go['state']) == 'normal')
    x.go.invoke()
    until(x, lambda: back.log == ['remove', 'restore token'] and not x.busy and x.message['text'] not in ('', A.t('opening')))
    assert x.message['text'] == A.t('moved')
    x.quit()
