"""Pieces of the system parts that can be checked anywhere."""
import struct

import numpy as np

from pdc import displays as D
from pdc.linux import parse_xrandr

XRANDR = """Screen 0: minimum 320 x 200, current 4480 x 1440, maximum 16384 x 16384
eDP-1 connected primary 1920x1080+0+0 (0x48) normal (normal left inverted right x axis y axis) 344mm x 194mm
\tIdentifier: 0x42
\tCRTC:       0
  1920x1080 (0x48) 138.700MHz +HSync -VSync *current +preferred
        h: width  1920 start 1968 end 2000 total 2080 skew    0 clock  66.68KHz
        v: height 1080 start 1083 end 1088 total 1111           clock  60.02Hz
  1680x1050 (0x49) 146.250MHz -HSync +VSync
        h: width  1680 start 1784 end 1960 total 2240 skew    0 clock  65.29KHz
        v: height 1050 start 1053 end 1059 total 1089           clock  59.95Hz
HDMI-1 disconnected (normal left inverted right x axis y axis)
\tIdentifier: 0x43
DP-2 connected 2560x1440+1920+0 (0x5a) normal (normal left inverted right x axis y axis) 597mm x 336mm
\tCRTC:       1
  2560x1440 (0x5a) 586.590MHz +HSync -VSync *current +preferred
        h: width  2560 start 2568 end 2600 total 2666 skew    0 clock 220.02KHz
        v: height 1440 start 1443 end 1448 total 1525           clock 144.00Hz
"""


def test_xrandr():
    assert parse_xrandr(XRANDR) == [('eDP-1', 1920, 1080, 0, 0, 60.02, 0), ('DP-2', 2560, 1440, 1920, 0, 144.0, 1)]


def curve():
    x = np.linspace(0, 1, 1024)
    return np.stack([x ** 1.1, x, x ** .9])


def test_sdr_profile():
    icc = D.write_icc({**D.srgb_tags(), b'vcgt': D.vcgt(curve())}, 'test')
    assert struct.unpack_from('>I', icc)[0] == len(icc) and icc[36:40] == b'acsp'
    v = D.read_tags(icc)[b'vcgt']
    assert struct.unpack_from('>IHHH', v, 8) == (0, 3, 256, 2)
    got = np.frombuffer(v[18:18 + 1536], '>u2').reshape(3, 256) / 65535
    assert np.abs(got - D.table(curve(), 256)).max() < 1e-4


def test_hdr_profile():
    t = D.read_tags(D.hdr_profile(curve(), 'test', .01, 1499, 799))[b'MHC2']
    n = struct.unpack_from('>I', t, 8)[0]
    low, high = (v / 65536 for v in struct.unpack_from('>ii', t, 12))
    assert n == 1024 and abs(low - .01) < 1e-4 and high == 1499
    for c, at in zip(curve(), struct.unpack_from('>III', t, 24)):
        assert t[at:at + 4] == b'sf32'
        assert np.abs(np.frombuffer(t[at + 8:at + 8 + 4 * n], '>i4') / 65536 - c).max() < 1e-4


def test_profile_opens_with_an_independent_reader():
    import io

    import pytest
    cms = pytest.importorskip('PIL.ImageCms')
    for icc in (D.write_icc({**D.srgb_tags(), b'vcgt': D.vcgt(curve())}, 'test'), D.hdr_profile(curve(), 'test', .01, 1499, 799)):
        assert cms.getProfileDescription(cms.ImageCmsProfile(io.BytesIO(icc))).strip() == 'test'
