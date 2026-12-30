"""Yaklaşık konum (dördüncü hizalama kademesi) yardımcıları ve bulanık fotoğraf notu."""
import io
import tempfile
import unittest
import zipfile

import ortak  # noqa: F401  (yol ayarı)
import fluke_rapor as fr
import hiza_ek
import numpy as np
from PIL import Image


def _varint(n):
    b = bytearray()
    while True:
        b.append((n & 0x7F) | (0x80 if n > 0x7F else 0)); n >>= 7
        if not n:
            return bytes(b)


class VL(unittest.TestCase):
    def test_vl_bilgisi(self):
        ic = b''.join(_varint(f << 3) + _varint(v) for f, v in ((15, 246), (16, 140), (17, 800), (18, 600))) + _varint(3 << 3 | 2) + _varint(2) + b'ab'
        with tempfile.TemporaryDirectory() as t:
            p = f'{t}/a.IS2'
            with zipfile.ZipFile(p, 'w') as z:
                z.writestr('Images/Main/VLImageInfo.gpbenc', ic); z.writestr('x.txt', 'y')
            self.assertEqual(fr.vl_bilgisi(p), {15: 246, 16: 140, 17: 800, 18: 600})
            with zipfile.ZipFile(p, 'w') as z:
                z.writestr('x.txt', 'y')
            self.assertEqual(fr.vl_bilgisi(p), {})

    def test_vl_yoksa_denenmez(self):
        self.assertEqual(hiza_ek.yaklasik_konum(b'', b'', None, 'belirsiz', 0.2, 0.05, False, {}), (None, {'red': ['vl_yok']}))

    def test_ekran_maskesi(self):
        m = hiza_ek.ekran_maskesi(); self.assertEqual(m.shape, (480, 640)); self.assertTrue(0 < m.mean() < 1)


class Kopru(unittest.TestCase):
    A = np.array([[1.6, 0, -190.], [0, 1.6, -150.]]); VL = {16: 150}

    def dogru(self):   # kameranın yazdığı yerle tam uyuşan dönüşüm
        y = hiza_ek.EKRAN_Y[0] + hiza_ek.EKRAN_Y[1] * 150; return hiza_ek.ekran_affine(hiza_ek.EKRAN_X, y), hiza_ek.kopru_affine(self.A, hiza_ek.ekran_affine(hiza_ek.EKRAN_X, y))

    def test_sapma(self):
        B, d = self.dogru(); self.assertLess(hiza_ek.kopru_sapmasi(self.A, d, self.VL), .5)
        self.assertAlmostEqual(hiza_ek.kopru_sapmasi(self.A, (d[0], d[1], d[2], d[3] + 120), self.VL), 100, delta=.5)

    def test_donuk_fotograf_oturtulmaz(self):
        c, s = np.cos(.12), np.sin(.12); A = self.A.copy(); A[:, :2] = 1.6 * np.array([[c, -s], [s, c]])
        self.assertIsNone(hiza_ek.kopru_affine(A, self.dogru()[0]))

    def test_ekrana_tasinan(self):   # dik çevrilen fotoğraftaki kutu, fotoğraftaki yerin ekran karşılığına düşer
        c, s = np.cos(.1), np.sin(.1); A = self.A.copy(); A[:, :2] = 1.6 * np.array([[c, -s], [s, c]]); im = np.zeros((960, 1280, 3), np.uint8); im[590:610, 790:810] = 255
        b = io.BytesIO(); Image.fromarray(im).save(b, 'PNG'); B = self.dogru()[0]; o, tasi = hiza_ek.ekrana_tasinan(b.getvalue(), (A, 40), B, self.VL)
        y, x = np.nonzero(o[..., 0] > 200); k = tasi([x.min(), y.min(), x.max(), y.max()]); np.testing.assert_allclose([(k[0] + k[2]) / 2, (k[1] + k[3]) / 2], A @ [400, 300, 1], atol=1.5)
        for es, yer in ((None, B), ((A, 19), B), ((A, 40), hiza_ek.ekran_affine(0, 100))):
            self.assertIsNone(hiza_ek.ekrana_tasinan(b.getvalue(), es, yer, self.VL))

    def test_kaynak_birlestir(self):
        e, f = ('mcb', [10, 10, 50, 50], .9), ('relay', [12, 12, 48, 48], .8); g, h = ('mcb', [100, 100, 140, 140], .7), ('mcb', [630, 100, 700, 140], .7); r = ('mcb_row', [0, 0, 300, 60], .5)
        self.assertEqual(fr.kaynak_birlestir([e, r], [f, g, h, r]), [('relay', e[1], .8), g, r]); self.assertEqual(fr.kaynak_birlestir([e], [f]), [e]); self.assertEqual(fr.kaynak_birlestir([], []), [])
        self.assertEqual(fr.kaynak_birlestir([e], [('mcb', [15, 0, 55, 40], .8), g]), [('mcb', e[1], .8), ('mcb', [95, 110, 135, 150], .7)])   # ortak eleman ekrandaki yerini alır, yalnız fotoğrafta olan aynı kadar kayar

    def test_kenar_denetimi(self):
        from unittest import mock
        k = 768 / 850; B = self.dogru()[0]; b = io.BytesIO(); Image.new('RGB', (640, 480)).save(b, 'PNG'); yer = lambda x: (k, 384 - k * x, k, 288 - k * 430)  # noqa: E731
        d = lambda s, x: {'score': s, 'W': 850, 'x0': x - 425, 'y0': 430 - 850 * .375}  # noqa: E731
        with mock.patch.object(hiza_ek, 'ekran_konumu', return_value=B):
            for x, es, yeni, n in ((699, 40, .4, 760), (699, 40, .32, 699), (699, 19, .4, 699), (643, 40, .4, 643)):
                with mock.patch.object(hiza_ek.ta, 'direct_to_ir', side_effect=[d(yeni, 760), d(.3, 699)]):
                    a = hiza_ek.kenar_denetimi(dict(status='kabul', affine=yer(x), reason=''), (self.A, es), b'', b.getvalue(), None, self.VL)['affine']; self.assertAlmostEqual((384 - a[1]) / a[0], n, delta=.01)

    def test_denetim(self):
        from unittest import mock
        B, d = self.dogru(); b = io.BytesIO(); Image.new('RGB', (640, 480)).save(b, 'PNG'); den = lambda al, es, vl=self.VL: hiza_ek.kopru_denetimi(al, es, b.getvalue(), b.getvalue(), np.zeros((576, 768), np.float32), vl)
        iyi, kotu, yok = ({'status': s, 'affine': a, 'reason': 'x'} for s, a in (('kabul', d), ('kabul', (d[0], d[1], d[2], d[3] - 150)), ('belirsiz', None)))
        with mock.patch.object(hiza_ek, 'ekran_konumu', return_value=B):
            for al, es, vl in ((iyi, (self.A, 90), self.VL), (kotu, None, self.VL), (kotu, (self.A, 90), {}), (yok, (self.A, 17), self.VL)):
                self.assertIs(den(al, es, vl), al)   # sağlam yer, eşleşme yok, mercek bilgisi yok, az nokta: dokunulmaz
            for al in (kotu, yok):
                r = den(al, (self.A, 90)); self.assertEqual(r['status'], 'kabul'); np.testing.assert_allclose(r['affine'], d, atol=.01)
        with mock.patch.object(hiza_ek, 'ekran_konumu', return_value=None):
            self.assertEqual(den(kotu, (self.A, 90))['status'], 'belirsiz'); self.assertIs(den(yok, (self.A, 90)), yok)

    def test_kaymis_yer_iki_kanitla_duzelir(self):   # ekran 28 pikselden uzağı gösterecek VE kenarlar orada daha iyi uyacak (30.12.2026)
        from unittest import mock
        B, d = self.dogru(); b = io.BytesIO(); Image.new('RGB', (640, 480)).save(b, 'PNG'); T = np.zeros((576, 768), np.float32)
        for kay, u, duzelir in ((40, (.21, .2), True), (40, (.202, .2), False), (20, (.3, .2), False)):
            al = {'status': 'kabul', 'affine': (d[0], d[1] + kay, d[2], d[3]), 'yaklasik': True, 'reason': 'x'}
            with mock.patch.object(hiza_ek, 'ekran_konumu', return_value=B), mock.patch.object(hiza_ek, '_kenar_uyumu', side_effect=u):
                r = hiza_ek.kopru_denetimi(al, (self.A, 40), b.getvalue(), b.getvalue(), T, self.VL)
            self.assertEqual(r is not al, duzelir)
            if duzelir:
                np.testing.assert_allclose(r['affine'], d, atol=.01); self.assertEqual((r['kopru'], r['yaklasik']), (True, False))   # iki kanıtla bulunan yer artık yaklaşık değil

    def test_eslesme(self):   # aynı desenin büyütülmüş, kaydırılmış ve renklendirilmiş hâli bulunur; düz görüntüde None
        import cv2
        r = np.random.default_rng(3); g = cv2.GaussianBlur((r.random((960, 1280)) * 255).astype(np.uint8), (0, 0), 5); g = cv2.normalize(g, None, 0, 255, cv2.NORM_MINMAX)
        e = cv2.warpAffine(cv2.resize(g, (640, 480), interpolation=cv2.INTER_AREA), self.A, (640, 480)); T = np.tile(np.linspace(20, 60, 256, dtype=np.float32), (192, 1)); T = cv2.resize(T, (768, 576))
        def png(x):
            b = io.BytesIO(); Image.fromarray(x).save(b, 'PNG'); return b.getvalue()
        A, n = hiza_ek.ekran_eslesmesi(png(g), png(np.dstack([e] * 3)), T); self.assertGreaterEqual(n, 20); np.testing.assert_allclose(A[:, 2], self.A[:, 2], atol=4)
        self.assertIsNone(hiza_ek.ekran_eslesmesi(png(np.full((960, 1280), 90, np.uint8)), png(np.dstack([e] * 3)), T))


class BulanikNot(unittest.TestCase):
    def an(self, align, notes, netlik=0.05):
        return fr.foto_notu({'align': align, 'netlik': netlik, 'notes': list(notes)})['notes']

    def test_kabulde_celiskili_metin_yok(self):
        self.assertEqual(self.an('kabul', ['a']), ['a', fr.BULANIK_NOT_KABUL])
        self.assertEqual(self.an('belirsiz', ['a']), ['a', fr.BULANIK_NOT])

    def test_eski_onbellekte_cift_not_olmaz(self):
        # eski kayıtta kabul çekimde "hizalama güvenilmez" yazıyordu: yerinde değişir, iki kez uygulansa da tek not
        n = self.an('kabul', ['a', fr.BULANIK_NOT, 'b']); self.assertEqual(n, ['a', fr.BULANIK_NOT_KABUL, 'b'])
        self.assertEqual(fr.foto_notu({'align': 'kabul', 'netlik': 0.05, 'notes': n})['notes'], n)
        self.assertEqual(self.an('belirsiz', [fr.BULANIK_NOT]), [fr.BULANIK_NOT])
        self.assertEqual(self.an('kabul', ['a'], netlik=0.2), ['a'])

    def test_notlar_suzgec_sozcukleriyle_karismaz(self):
        # "Görüntü sorunu" süzgeçleri metin arar: yeni notlarda başka süzgecin sözü geçmemeli
        for metin in (fr.YAKLASIK_NOT, fr.BULANIK_NOT_KABUL):
            for soz in ('karanlık', 'Termal görüntü bulanık', 'DOĞRULANMADI', 'Hizalama şüpheli', 'Sıcaklık çözümü şüpheli', 'ölçüm üst sınırında', 'bozuk sensör'):
                self.assertNotIn(soz.lower(), metin.lower())

    def test_bozuk_satir_notu_eski_kayitta_da_guncel_metin(self):
        import rapor_index
        eski = 'Kamera kaydında bozuk sensör verisi vardı (2 satır; imkânsız değerler, ör. -30 / 155 °C). O satır komşusuyla değiştirildi.'
        a, b, c = rapor_index.bozuk_yenile(['başka not', eski, 'Kamera kaydında bozuk sensör verisi'])
        self.assertEqual(a, 'başka not')
        self.assertIn('2 satırına', b); self.assertNotIn('imkânsız', b); self.assertIn('bozuk sensör verisi', b)   # süzgeç bu sözle arar
        self.assertIn('1 satırına', c)
        self.assertEqual(rapor_index.bozuk_yenile([b]), [b])


class KesinDegil(unittest.TestCase):
    def _an(self, **k):
        return {'align': 'kabul', 'hiza_fark': 9.0, 'hiza_skor': .15, 'hiza_ikinci': .13, 'onizleme_benzerlik': .1, 'netlik': .9, 'notes': [], **k}

    def test_supheli_hizalama_bir_kez_not_alir(self):
        an = self._an(); fr.foto_notu(an); fr.foto_notu(an)
        self.assertEqual(an['notes'], [fr.SUPHELI_NOT])
        for k in ({'onizleme_benzerlik': .4}, {'hiza_ikinci': .05}, {'hiza_fark': None}, {'hiza_yaklasik': True}, {'align': 'belirsiz'}):
            self.assertFalse(fr.hiza_supheli(self._an(**k)), k)


class EkranKonumu(unittest.TestCase):
    def test_emin_degilse_dosyadaki_yer(self):
        """Kamera ekranında yer kendiliğinden seçilemiyorsa (desensiz görüntü) kameranın dosyaya yazdığı yerin çevresi; o da yoksa None."""
        r = np.random.RandomState(0); T = 20 + r.rand(576, 768).astype(np.float32) * 5; e = r.randint(0, 255, (480, 640, 3), np.uint8); o = hiza_ek.EKRAN_OLCEK
        self.assertIsNone(hiza_ek.ekran_konumu(e, T)); self.assertIsNone(hiza_ek.ekran_konumu(e, T, {})); self.assertIsNone(hiza_ek.ekran_konumu(e, T, {16: 9999}))
        for f in (100, 180):
            A = hiza_ek.ekran_konumu(e, T, {16: f}); y = A[3] / 1.2 - (1 - o) * 240
            self.assertLessEqual(abs(y - (hiza_ek.EKRAN_Y[0] + hiza_ek.EKRAN_Y[1] * f)), 25); self.assertLessEqual(abs(A[1] / 1.2 - (1 - o) * 320 - hiza_ek.EKRAN_X), 13)


if __name__ == '__main__':
    unittest.main()
