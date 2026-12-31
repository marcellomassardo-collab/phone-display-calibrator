"""A pretend display in front of a pretend phone, with known defects."""
import cv2
import numpy as np
from pdc import core

CAM = np.array([[.62, .25, .05], [.2, .85, .2], [.03, .22, .8]])


class FakeRig:
    refresh = 60
    limits = (50, 3200, 1e8)

    def __init__(self, signal, defect=True, bump=False, size=(1920, 1080), cover=False):
        self.signal, self.defect, self.bump, self.cover = signal, defect, bump, cover
        self.card, self.rgb, self.n, self.said = core.Card(*size), (0, 0, 0), 0, []
        self.rng = np.random.default_rng(5)
        w, h = size
        k = 2040 / 2040
        pts = np.float32([[210, 300], [1790, 230], [1830, 1230], [170, 1150]]) * k
        self.p = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), pts)
        self.base = cv2.warpPerspective(self.card.image()[..., 0], self.p, (2040, 1530), flags=cv2.INTER_AREA).astype(np.float32) / core.MARKER_LEVEL
        x, y, pw, ph = self.card.patch
        one = cv2.rectangle(np.zeros((h, w), np.float32), (x, y), (x + pw, y + ph), 1., -1)
        self.inside = cv2.warpPerspective(one, self.p, (2040, 1530))

    def emit(self, signal):
        """true light of the three channels for a cable signal"""
        lin = self.signal.light(np.asarray(signal, float)) / self.signal.light(self.signal.of((255,) * 3))
        if self.defect:
            lin = lin ** .75 * np.array([1 + .10 * np.exp(-lin[0] / .03), 1, 1 + .5 * np.exp(-lin[2] / .04)])
        return lin * np.array([.95, 1, 1.1])

    def show(self, rgb, wait=0):
        self.rgb = rgb

    def lock(self):
        pass

    def cancelled(self):
        return False

    def say(self, code, **kw):
        self.said.append(code)

    def shoot(self, iso, ns, n, area, step):
        self.n += 1
        x, y, w, h = [a // 2 for a in area] if area else (0, 0, 2040, 1530)
        b, k = self.base[y:y + h:step, x:x + w:step], self.inside[y:y + h:step, x:x + w:step, None]
        if self.cover:
            b = b * 0
        if self.bump and self.n > 60:
            b = np.roll(b, 6, 1)
        mark, patch = self.emit(self.signal.of((core.MARKER_LEVEL,) * 3)), self.emit(self.signal.of(self.rgb))
        p = b[..., None] * mark * (1 - k) + k * patch + .0021 + .004 * (.05 * mark + .2 * patch)
        light = iso * ns * 1e-9 / 100
        real = iso * (ns - 1.4e5) * 1e-9 / 100 * np.array([1, .985, 1] if iso > 75 else [1, 1, 1])     # as measured on a Galaxy S22: not what it says
        f = p @ CAM.T * real * 20
        f = np.clip(self.rng.normal(f, np.sqrt((f * 3e-6 * iso + (2e-5 * iso) ** 2) / n)), 0, 1)
        return f.astype(np.float32), light
