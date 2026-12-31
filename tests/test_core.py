import numpy as np
import pytest
from pdc import core
from tests.fake import FakeRig

MODES = {'sdr': core.SdrSignal, 'hdr': lambda: core.HdrSignal(276)}


def true_errors(rig, curve, gamma):
    """ask the fake display itself, not the phone"""
    sg, x = rig.signal, np.linspace(0, 1, curve.shape[1])
    out = {v: rig.emit([np.interp(s, x, curve[k]) for k, s in enumerate(sg.of((v,) * 3))]) for v in core.LEVELS if v >= 22}
    ref = np.mean([rig.emit(sg.of((v,) * 3)) / rig.emit(sg.of((v,) * 3)).mean() for v in core.REFERENCE], 0)
    hue, tone, top = 0, 0, (out[255] / ref) @ sg.luma
    for v, p in out.items():
        q = p / ref
        y = q @ sg.luma
        hue, tone = max(hue, np.abs(q / y - 1).max()), max(tone, abs(y / top / (v / 255) ** gamma - 1))
    return hue, tone


@pytest.mark.parametrize('mode', MODES)
@pytest.mark.parametrize('gamma', [1.8, 2.2, 2.4])
def test_repairs_a_known_defect(mode, gamma):
    rig = FakeRig(MODES[mode]())
    r = core.calibrate(rig, rig.signal, gamma)
    curve = core.Response(rig.signal, r['before']).curve(gamma)
    hue, tone = true_errors(rig, curve, gamma)
    identity = np.tile(np.linspace(0, 1, 1024), (3, 1))
    hue0, tone0 = true_errors(rig, identity, gamma)
    print(mode, gamma, 'hue %.3f -> %.3f  tone %.3f -> %.3f' % (hue0, hue, tone0, tone))
    assert hue0 > .2 and tone0 > .2                      # the defect was there
    assert hue < .02 and tone < .06
    assert np.all(np.diff(curve, axis=1) >= 0) and curve.max() <= 1


def test_leaves_a_good_display_alone():
    rig = FakeRig(core.SdrSignal(), defect=False)
    r = core.calibrate(rig, rig.signal, 2.2)
    c = core.Response(rig.signal, r['before']).curve(2.2)
    assert np.abs(c - np.linspace(0, 1, 1024)).max() < .01


def test_notices_a_moved_phone():
    rig = FakeRig(core.SdrSignal(), bump=True)
    with pytest.raises(core.MeasureError) as e:
        core.calibrate(rig, rig.signal)
    assert e.value.code == 'moved'


def test_says_when_it_cannot_see():
    rig = FakeRig(core.SdrSignal(), cover=True)
    t = iter(range(0, 100000, 100))
    with pytest.raises(core.MeasureError) as e:
        core.Meter(rig).aim(600, now=lambda: next(t))
    assert e.value.code == 'not_found' and 'missing' in rig.said


@pytest.mark.parametrize('mode', MODES)
def test_signal_round_trip(mode):
    sg = MODES[mode]()
    for rgb in ((160,) * 3, (12,) * 3, (150, 160, 140), (255,) * 3):
        assert sg.rgb_for(sg.of(rgb)) == rgb


def test_exposures_are_compared_with_each_other():
    """light greys against white, on a phone whose exposures are not what it says"""
    rig = FakeRig(core.SdrSignal(), defect=False)
    m = core.Meter(rig)
    m.aim()
    m.ladder(core.LEVELS[0])
    p = {v: m.patch((v,) * 3) for v in (28, 80, 128, 200, 255)}
    assert len({m.exposure[v] for v in p}) > 2
    for v in p:
        assert np.abs(p[v] / p[255] / (rig.emit(rig.signal.of((v,) * 3)) / rig.emit(rig.signal.of((255,) * 3))) - 1).max() < (.004 if v > 100 else .01)


def test_fast_dlp_shows_one_colour_after_the_other():
    """240 Hz: one refresh catches only part of the colours, four catch them all"""
    rig = FakeRig(core.SdrSignal(), defect=False)
    rig.refresh, shoot, turn = 240, rig.shoot, [0]

    def dlp(iso, ns, n, area, step):
        im, light = shoot(iso, ns, n, area, step)
        turn[0] += 1
        if ns * rig.refresh < 3.5e9:
            im = im * np.roll([1.5, .75, .75], turn[0])
        return np.clip(im, 0, 1).astype(np.float32), light
    rig.shoot = dlp
    m = core.Meter(rig)
    m.aim()
    m.patch((255,) * 3)
    assert m.exposure[255] >= 2 and m.ladder(core.LEVELS[0]) < .06
