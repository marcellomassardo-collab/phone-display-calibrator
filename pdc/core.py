"""Measurement and correction engine. Knows nothing about windows, phones or operating systems.

One patch at a time is shown in the middle of the screen while the surround never changes. The reading of a black
patch is subtracted from every reading, which removes room light, lens flare and the display's own black level.
Everything is relative to the display's own white, so the phone does not need to be an absolute instrument.
"""
import cv2
import numpy as np

LEVELS = [5, 7, 10, 13, 16, 19, 22, 25, 28, 32, 36, 41, 46, 53, 60, 70, 80, 92, 104, 116, 128, 144, 160, 180, 200, 218, 235, 255]
CHECK = [16, 28, 46, 80, 128, 200, 255]
REFERENCE = (200, 218, 235, 255)          # neutral = the hue the display gives to its own light greys
MARKER_LEVEL = 110
M709_2020 = np.array([[.6274, .3293, .0433], [.0691, .9195, .0114], [.0164, .0880, .8956]])
LUMA_709 = np.array([.2126, .7152, .0722])
LUMA_2020 = np.array([.2627, .6780, .0593])

_m1, _m2, _c1, _c2, _c3 = 2610 / 16384, 2523 / 32, 3424 / 4096, 2413 / 128, 2392 / 128


def pq_to_nits(x):
    p = np.clip(x, 0, 1) ** (1 / _m2)
    return 1e4 * (np.maximum(p - _c1, 0) / (_c2 - _c3 * p)) ** (1 / _m1)


def nits_to_pq(nits):
    y = (np.maximum(nits, 0) / 1e4) ** _m1
    return ((_c1 + _c2 * y) / (1 + _c3 * y)) ** _m2


def srgb_to_linear(v):
    v = np.asarray(v, float)
    return np.where(v <= .04045, v / 12.92, ((np.maximum(v, 0) + .055) / 1.055) ** 2.4)


def linear_to_srgb(v):
    v = np.maximum(np.asarray(v, float), 0)
    return np.where(v <= .0031308, v * 12.92, 1.055 * v ** (1 / 2.4) - .055)


class SdrSignal:
    """The cable carries the desktop value itself."""
    hdr = False
    luma = LUMA_709
    white = 1.

    def of(self, rgb):
        return np.asarray(rgb, float) / 255

    def rgb_for(self, signal):
        return tuple(int(x) for x in np.round(np.clip(signal, 0, 1) * 255))

    def light(self, signal):
        return np.maximum(signal, 0) ** 2.2

    def unlight(self, light):
        return np.maximum(light, 0) ** (1 / 2.2)

    def desktop(self, signal):
        """desktop level (0-1) that produces this signal on a grey"""
        return np.asarray(signal, float)


class HdrSignal:
    """The cable carries PQ / BT.2020; the desktop is sRGB placed under the system's 'SDR white'."""
    hdr = True
    luma = LUMA_2020

    def __init__(self, sdr_white):
        self.white = float(sdr_white)

    def of(self, rgb):
        return nits_to_pq(self.white * (M709_2020 @ srgb_to_linear(np.asarray(rgb, float) / 255)))

    def rgb_for(self, signal):
        lin = np.linalg.solve(M709_2020, pq_to_nits(np.asarray(signal, float)) / self.white)
        return tuple(int(x) for x in np.round(np.clip(linear_to_srgb(lin), 0, 1) * 255))

    def light(self, signal):
        return pq_to_nits(signal)

    def unlight(self, light):
        return nits_to_pq(light)

    def desktop(self, signal):
        return linear_to_srgb(pq_to_nits(signal) / self.white)


# ---------------------------------------------------------------- the card on the screen
ARUCO = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)


class Card:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.s = s = max(int(min(w, h) * .12), 48)
        self.edge = e = int(min(w, h) * .055)
        self.corners = [(e, e), (w - e - s, e), (w - e - s, h - e - s), (e, h - e - s)]
        pw, ph = int(w * .42), int(h * .46)
        self.patch = ((w - pw) // 2, (h - ph) // 2, pw, ph)

    def image(self):
        im = np.zeros((self.h, self.w, 3), np.uint8)
        b = self.s // 8
        for k, (x, y) in enumerate(self.corners):
            im[y - b:y + self.s + b, x - b:x + self.s + b] = MARKER_LEVEL
            m = cv2.aruco.generateImageMarker(ARUCO, k, self.s)
            im[y:y + self.s, x:x + self.s] = (m[..., None] > 0) * np.uint8(MARKER_LEVEL)
        return im

    @staticmethod
    def find(im):
        g = im.mean(2)
        f = np.clip(g / max(np.percentile(g, 99), 1e-6), 0, 1) ** .45
        c, ids, _ = cv2.aruco.ArucoDetector(ARUCO, cv2.aruco.DetectorParameters()).detectMarkers((f * 255).astype(np.uint8))
        return {} if ids is None else {int(i): q[0] for q, i in zip(c, ids.ravel()) if i < 4}

    def homography(self, found):
        a, b = [], []
        for i, q in found.items():
            x, y = self.corners[i]
            a += [(x, y), (x + self.s, y), (x + self.s, y + self.s), (x, y + self.s)]
            b += list(q)
        return cv2.findHomography(np.float32(a), np.float32(b))[0]

    def mask(self, hm, shape):
        x, y, w, h = self.patch
        m = .12
        q = np.float32([[x + w * m, y + h * m], [x + w * (1 - m), y + h * m], [x + w * (1 - m), y + h * (1 - m)], [x + w * m, y + h * (1 - m)]])
        q = cv2.perspectiveTransform(q[:, None], hm)[:, 0]
        k = np.zeros(shape, np.uint8)
        cv2.fillConvexPoly(k, np.round(q).astype(int), 1)
        return k > 0


# ---------------------------------------------------------------- measuring
class MeasureError(Exception):
    """code = key of a translated message"""

    def __init__(self, code, **kw):
        super().__init__(code)
        self.code, self.kw = code, kw


def moved(a, b, limit):
    common = set(a) & set(b)
    return len(common) < 3 or max(np.abs(a[i] - b[i]).max() for i in common) > limit


class Meter:
    """rig: show(rgb, wait), shoot(iso, ns, n, area, step) -> (image, light), limits, refresh, card, say(code, **kw), lock(), cancelled()"""

    def __init__(self, rig):
        self.rig, self.card = rig, rig.card
        self.exposure = {}
        hz = max(rig.refresh, 24)
        self.unit = 1e9 / hz                                    # whole refresh periods, or the picture flickers
        iso0, iso1, longest = rig.limits
        self.iso0, self.iso1 = iso0, min(iso1, iso0 * 64)
        self.kmax = 2 ** int(np.log2(max(1, longest * 1.001 // self.unit)))
        self.top = int(np.log2(self.iso1 / self.iso0 * self.kmax) + 1e-6)
        self.factor = [np.ones(3)]                             # what the phone really gathers at each rung, against what it says

    def _rung(self, total):
        """few fixed exposures, each twice the one before: they can be compared with each other"""
        return int(np.clip(np.floor(np.log2(max(total, 1) / self.iso0) + 1e-6), 0, self.top))

    def _split(self, total):
        r = 2 ** self._rung(total)
        k = min(r, self.kmax)
        return int(round(self.iso0 * r / k)), k

    def aim(self, seconds=600, now=None):
        import time
        now = now or time.time
        r, t0, before, total = self.rig, now(), None, self.iso0 * 2
        r.show((60,) * 3, .3)
        while now() - t0 < seconds:
            if r.cancelled():
                raise MeasureError('cancelled')
            iso, k = self._split(total)
            im, _ = r.shoot(iso, k * self.unit, 1, None, 2)
            p, found = float(np.percentile(im, 99)), Card.find(im)
            if p < .15:
                total = min(total * 2, self.iso1 * self.kmax)
            elif p > .9:
                total = max(total / 2, self.iso0)
            if len(found) >= 3:
                if before and not moved(found, before, .7):
                    full = {i: q * 2 for i, q in found.items()}          # aiming pictures are at half size
                    shape = (im.shape[0] * 2, im.shape[1] * 2)
                    m = self.card.mask(self.card.homography(full), shape)
                    ys, xs = np.nonzero(m)
                    if len(ys) < 400:
                        raise MeasureError('too_small')
                    x0, y0 = int(xs.min()), int(ys.min())
                    self.area = (x0 * 2, y0 * 2, int(xs.max() - x0 + 1) * 2, int(ys.max() - y0 + 1) * 2)
                    self.mask = m[y0:ys.max() + 1, x0:xs.max() + 1]
                    self.found, self.aimed = found, (iso, k)
                    r.lock()
                    r.say('hold')
                    return
                before = found
                r.say('seen')
            else:
                before = None
                r.say('missing', corners=[i for i in range(4) if i not in found])
        raise MeasureError('not_found')

    def still(self):
        self.rig.show((60,) * 3)
        iso, k = self.aimed
        return not moved(Card.find(self.rig.shoot(iso, k * self.unit, 1, None, 2)[0]), self.found, 2)

    def _read(self, iso, k, n):
        if self.rig.cancelled():
            raise MeasureError('cancelled')
        im, light = self.rig.shoot(iso, k * self.unit, n, self.area, 1)
        h, w = min(im.shape[0], self.mask.shape[0]), min(im.shape[1], self.mask.shape[1])
        p = im[:h, :w][self.mask[:h, :w]]
        return p.mean(0), float((p > .95).mean()), light

    def _lit(self, rgb, rungs, n):
        """the patch at some exposures, black patch subtracted; burnt = the brightest of them has no detail left"""
        self.rig.show(rgb)
        lit = [self._read(*self._split(self.iso0 * 2 ** r), n) for r in rungs]
        if max(x[1] for x in lit) > .002:
            return None
        self.rig.show((0, 0, 0))
        dark = [self._read(*self._split(self.iso0 * 2 ** r), n) for r in rungs]
        return [a[0] / a[2] - b[0] / b[2] for a, b in zip(lit, dark)]

    def _aim_exposure(self, rgb):
        self.rig.show(rgb)
        r = min(self.exposure.values(), default=0)
        for _ in range(12):
            m, burnt, _ = self._read(*self._split(self.iso0 * 2 ** r), 1)
            new = self._rung(self.iso0 * 2 ** r * (np.clip(.55 / max(m.max(), .002), .125, 8) if burnt < .001 else .25))
            if new == r:
                break
            r = new
        return r

    def patch(self, rgb, n=2):
        """light of a patch in camera RGB, black patch subtracted"""
        rgb = tuple(int(v) for v in rgb)
        key = max(rgb)
        if key not in self.exposure:
            self.exposure[key] = self._aim_exposure(rgb)
        while True:
            r = self.exposure[key]
            q = self._lit(rgb, [r], n)
            if q:
                return q[0] / self.factor[min(r, len(self.factor) - 1)]
            if r == 0:
                raise MeasureError('too_bright')
            self.exposure[key] = r - 1

    def ladder(self, darkest):
        """phones are a few percent off between one exposure and another: the same patch, seen at both, tells how much"""
        need = self._aim_exposure((darkest,) * 3)
        worst, levels = 0., [v for v in LEVELS[::-1]]
        self.factor = [np.ones(3)] * (self.exposure.get(255, 0) + 1)       # shorter ones than white needs are not used: they may catch only some colours of a fast DLP
        while len(self.factor) <= need:
            r, q = len(self.factor), None
            while levels and not q:                            # the brightest grey that is not burnt at the longer of the two
                q = self._lit((levels[0],) * 3, [r - 1, r], 2)
                if not q:
                    levels.pop(0)
            if not q:
                break
            step = q[1] / q[0]
            worst = max(worst, float(np.abs(step - 1).max()))
            self.factor.append(self.factor[-1] * step)
        return worst

    def channels(self, signal):
        """how each display channel looks to the camera: one channel at a time is dimmed a little on a mid grey"""
        base = signal.of((160,) * 3)
        full, cols = self.patch((160,) * 3, 4), []
        for k in range(3):
            s = base.copy()
            s[k] = signal.unlight(signal.light(s[k]) * .7)
            cols.append((full - self.patch(signal.rgb_for(s), 4)) / .3)
        m = np.stack(cols, 1)
        if np.linalg.cond(m) > 60:
            raise MeasureError('unclear')
        return m


def relative(readings, matrix):
    """{key: camera rgb} -> {key: light of each channel, 1 = the display's own white}; keys that are ints are greys"""
    p = {k: np.linalg.solve(matrix, v) for k, v in readings.items()}
    ref = np.mean([p[v] / p[v].mean() for v in REFERENCE if v in p], 0)
    top = np.mean(p[255] / ref)
    return {k: v / ref / top for k, v in p.items()}, ref * top


# ---------------------------------------------------------------- correcting
def robust_fit(x, y, degree=6):
    m, s, w = x.mean(), x.std(), np.ones(len(x))
    for _ in range(30):
        p = np.polyfit((x - m) / s, y, degree, w=np.sqrt(w))
        r = y - np.polyval(p, (x - m) / s)
        spread = 1.48 * np.median(abs(r)) + 1e-4
        w = 1 / (1 + (r / (2 * spread)) ** 2)
    return (lambda z: np.polyval(p, (z - m) / s)), float(spread)


def shared(left):
    """what the smooth curve missed, where neighbouring readings agree on it; one reading alone is not believed, white is"""
    p = np.pad(left, 1, 'edge')
    m = np.median(np.stack([p[:-2], p[1:-1], p[2:]]), 0)
    q = np.pad(m, 1, 'edge')
    m = (q[:-2] + 2 * q[1:-1] + q[2:]) / 4
    m[-1] = left[-1]
    return m


class Response:
    """smooth light response of each channel, from all the grey readings"""

    def __init__(self, signal, lights):
        self.signal, self.fit, self.noise = signal, [], []
        s = np.array([signal.of((v,) * 3) for v in lights])
        q = np.array([lights[v] for v in lights])
        self.lo, self.hi = [], []
        for k in range(3):
            good = q[:, k] > 1e-6
            x, y = np.log(signal.light(s[good, k])), np.log(q[good, k])
            f, e = robust_fit(x, y)
            z = np.linspace(x.min(), x.max(), 600)
            self.fit.append((z, np.maximum.accumulate(f(z) + np.interp(z, x, shared(y - f(x)))) + np.arange(600) * 1e-9))
            self.noise.append(e)

    def curve(self, gamma, size=1024):
        """3 x size table: signal in -> signal out, so that greys follow the gamma and stay neutral"""
        sg = self.signal
        x = np.linspace(0, 1, size)
        lx = np.log(np.maximum(sg.light(x), 1e-9))
        top, floor = np.log(sg.light(sg.of((255,) * 3)[1])), np.log(sg.light(sg.of((20,) * 3)[1]))
        inside = lx <= top + 1e-9
        level = np.maximum(sg.desktop(x), 1e-4)
        white = min(a[-1] for _, a in self.fit)                 # what the weakest channel can do: the others come down to it
        target = white + gamma * np.log(np.minimum(level, 1))
        slope = max(np.mean([(a[150] - a[0]) / (z[150] - z[0]) for z, a in self.fit]), .3)     # below the last reading the channels go together
        out = []
        for z, a in self.fit:
            n = np.interp(target, a, z)
            n = np.where(target < a[0], z[0] + (target - a[0]) / slope, n)
            gain = np.where(inside, np.clip(n - lx, np.log(.01), np.log(4)), 0)
            last = np.interp(top, lx[inside], gain[inside])
            if sg.hdr:                                     # above desktop white the correction fades out
                gain = np.where(inside, gain, last * np.clip(1 - (lx - top) / .7, 0, 1))
            else:                                          # nothing can be brighter than full signal
                gain = gain - max(last, 0) * np.clip(1 + (lx - top) / 3, 0, 1)
            gain = np.where(lx < floor, np.interp(floor, lx, gain), gain)      # near black displays stop answering: do not force
            o = np.maximum.accumulate(np.clip(sg.unlight(np.exp(lx + gain)), 0, 1))
            o[0] = 0. if not sg.hdr else o[0]
            out.append(o)
        return np.stack(out)


def through(curve, signal, rgb):
    """the 8-bit patch that looks like `rgb` would look once the curve is applied"""
    s = signal.of(rgb)
    x = np.linspace(0, 1, curve.shape[1])
    return signal.rgb_for([np.interp(s[k], x, curve[k]) for k in range(3)])


def summary(lights, luma):
    """{level: (light in % of white, hue error in %)}"""
    out = {}
    for v, p in lights.items():
        y = float(p @ luma)
        out[v] = (100 * y, 100 * float(np.abs(p / y - 1).max()) if y > 0 else 0.)
    return out


def calibrate(rig, signal, gamma=2.2, progress=lambda f: None):
    m = Meter(rig)
    m.aim()
    m.patch((255,) * 3)                                        # too bright? better known now than after two minutes
    lin = m.ladder(LEVELS[0])
    if lin > .06:
        if not m.still():
            raise MeasureError('moved')
        raise MeasureError('camera_unsteady', percent=100 * lin)
    matrix = m.channels(signal)
    raw = {}
    total = len(LEVELS) + len(CHECK)
    for i, v in enumerate(LEVELS):
        raw[v] = m.patch((v,) * 3)
        progress((i + 1) / total)
    before, scale = relative(raw, matrix)
    if not all(before[a] @ signal.luma < before[b] @ signal.luma for a, b in zip(LEVELS[5::4], LEVELS[9::4])):
        raise MeasureError('unclear')
    resp = Response(signal, before)
    curve, after = resp.curve(gamma), {}
    for i, v in enumerate(CHECK):
        after[v] = np.linalg.solve(matrix, m.patch(through(curve, signal, (v,) * 3))) / scale
        progress((len(LEVELS) + i + 1) / total)
    if not m.still():
        raise MeasureError('moved')
    return {'before': before, 'after': after, 'gamma': gamma, 'linearity': lin, 'noise': resp.noise}
