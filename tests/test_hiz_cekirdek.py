"""Hızlandırılmış hesaplar eski yöntemle aynı sonucu verir."""
import io
import pathlib
import sys
import threading
import unittest

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent), str(pathlib.Path(__file__).resolve().parents[1])]
import ortak  # noqa: E402,F401
import cv2 as cv  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import hiz_cekirdek as hc  # noqa: E402
import thermal_alignment as ta  # noqa: E402

R = np.random.default_rng(3)


def pano(n=0):
    """Dikdörtgenli yapay pano fotoğrafı (1280×960 gri)."""
    r = np.random.default_rng(n); g = np.full((960, 1280), 90, np.float32)
    for _ in range(60):
        x, y, w, h = r.integers(0, 1150), r.integers(0, 850), r.integers(20, 130), r.integers(20, 110); g[y:y + h, x:x + w] = r.integers(20, 235)
    return cv.GaussianBlur(g, (0, 0), 1.5) + r.normal(0, 2, g.shape).astype(np.float32)


def jpeg(g):
    b = io.BytesIO(); Image.fromarray(np.clip(g, 0, 255).astype(np.uint8)).convert('RGB').save(b, 'JPEG', quality=92); return b.getvalue()


class AyniSonuc(unittest.TestCase):
    def test_sablon_eslesmesi(self):
        img, tpl = (R.normal(size=s).astype(np.float32) for s in ((150, 190, 2), (120, 160, 2)))
        for _ in range(2):   # ikincisi saklanan dönüşümle
            np.testing.assert_allclose(hc.eslestir(img, tpl), cv.matchTemplate(img, tpl, cv.TM_CCORR), atol=2e-2, rtol=1e-4)
        maske = np.ones((120, 160), np.float32); maske[10:30, 20:90] = 0; maske[80:, 100:] = 0; s2 = (img ** 2).sum(2)
        for m in (maske, np.ones_like(maske)):
            np.testing.assert_allclose(hc.eslestir(s2, m), cv.matchTemplate(s2, m, cv.TM_CCORR), rtol=1e-5)

    def test_degisen_maske_eskisini_kullanmaz(self):
        s2 = R.random((150, 190)).astype(np.float32); m = np.ones((120, 160), np.float32); hc.eslestir(s2, m); m[:60] = 0
        np.testing.assert_allclose(hc.eslestir(s2, m), cv.matchTemplate(s2, m, cv.TM_CCORR), rtol=1e-5)

    def test_yuzdelikler(self):
        for a in (R.random((480, 640)).astype(np.float32), R.gamma(.4, size=(300, 400)).astype(np.float32), np.zeros((200, 200), np.float32), np.round(R.random(30000), 1).astype(np.float32)):
            for q in (.75, .88, .9, .91):
                self.assertEqual(float(hc.yuzdelik(a, q)), float(np.quantile(a, q)))
        for v in (R.normal(size=90000), np.zeros(50000), np.round(R.random(70000), 1)):
            np.testing.assert_array_equal(hc.uclar(v), np.percentile(v, [1, 99]))

    def test_dogrudan_arama(self):
        g = pano(); T = cv.resize(g[90:750, 200:1080], (768, 576)) / 10 + 15; b = jpeg(g); eski, yeni = {}, {}
        y = ta.direct_to_ir(b, T, cands=yeni, opt=ta.VARSAYILAN)
        with ortak.mock.patch.object(hc, 'piramit', return_value=None):
            e = ta.direct_to_ir(b, T, cands=eski, opt=ta.VARSAYILAN)
        self.assertEqual(sorted(eski), sorted(yeni))
        for p, q in ((e, y), *((eski[k], yeni[k]) for k in eski)):
            self.assertEqual({k: p[k] for k in ('W', 'x0', 'y0')}, {k: q[k] for k in ('W', 'x0', 'y0')}); self.assertAlmostEqual(p['score'], q['score'], 5)

    def test_saklanan_piramit_baska_cekime_verilmez(self):
        t = ta._t_norm(cv.resize(pano(1), (384, 288)), 'p2p98'); a, b = pano(2), pano(3)
        ilk = ta._score_pyramid(a, t); ta._score_pyramid(b, t); son = ta._score_pyramid(a, t)
        for p, q in zip(ilk, son):
            np.testing.assert_array_equal(p[2], q[2])

    def test_es_zamanli_islerde_karismaz(self):
        F = [jpeg(pano(n)) for n in range(3)]; T = [cv.resize(pano(n)[90:750, 200:1080], (768, 576)) / 10 + 15 for n in range(3)]
        tek = [ta.direct_to_ir(f, t, cands={}, opt=ta.VARSAYILAN) for f, t in zip(F, T)]; cok = {}

        def is_(n):
            cok[n] = [ta.direct_to_ir(F[(n + i) % 3], T[(n + i) % 3], cands={}, opt=ta.VARSAYILAN) for i in range(3)]
        L = [threading.Thread(target=is_, args=(n,)) for n in range(3)]
        [x.start() for x in L]; [x.join() for x in L]
        for n in range(3):
            self.assertEqual(cok[n], [tek[(n + i) % 3] for i in range(3)])

    def test_bir_kez_kopya_verir(self):
        n = []; f = hc.bir_kez(lambda a: n.append(1) or {'a': [float(a.sum())]}); x = np.ones(5)
        f(x)['a'].append(9); self.assertEqual(f(np.ones(5)), {'a': [5.0]}); self.assertEqual(len(n), 1); f(np.zeros(5)); self.assertEqual(len(n), 2)


if __name__ == '__main__':
    unittest.main()
