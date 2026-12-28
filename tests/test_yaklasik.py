"""Yaklaşık konum (dördüncü hizalama kademesi) yardımcıları ve bulanık fotoğraf notu."""
import io
import tempfile
import unittest
import zipfile

import ortak  # noqa: F401  (yol ayarı)
import fluke_rapor as fr
import hiza_ek
import numpy as np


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
