"""Elle işaretler model değişince de geçerli kalır: yeni model elemanları başka sırayla numaralar, kutular başka görüntüde olabilir."""
import copy
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

from PIL import ImageColor

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import elle  # noqa: E402
import fluke_rapor as fr  # noqa: E402
import hiza_ek  # noqa: E402
import rapor_index as ri  # noqa: E402


def an(*D, **k):   # D: (tür, sıcaklık, soldan yeri)
    dets = [dict(cls=c, ad=fr.TR[c], score=.9, tmax=t, dt=t - 30, xyxy=[x, 100, x + 50, 200], ir=[x, 100, x + 50, 200]) for c, t, x in D]
    return dict(amb=30, align='kabul', suspect=False, dets=dets, peaks=[], W=1280, H=960, **k)


def not_(ad, t, ek='', etiket='Yanlış alarm'):
    return elle.cevir(etiket, f'{ad} ({t} °C, Acil){ek}: seviye İzle')


class NumaraDegisince(unittest.TestCase):
    YER = ' · yer [100, 100, 150, 200]'

    def sinifla(self, a, *K):
        a = copy.deepcopy(a); a['kararlar'] = list(K); fr.classify(a); return a

    def test_yeri_yazan_isaret_elemani_bulur(self):
        K = fr.TR['contactor']; yeni = an(('contactor', 95.0, 400), ('contactor', 95.0, 100))
        a = self.sinifla(yeni, not_(f'{K} #1', 95.0, self.YER)); e = a['elle_karar'][0]
        self.assertEqual([f['no'] for f in a['findings']], [1])                              # aynı ad, numara ve sıcaklıktaki öteki cihaz açık kalır
        self.assertEqual((e['no'], e['ad'], e['not_ad'], e['eski']), (2, f'{K} #2', f'{K} #1', 'Acil'))
        a = self.sinifla(yeni, not_(f'{K} #1', 95.0, self.YER, elle.SEVIYE)); self.assertEqual([(f['no'], f['sev']) for f in a['findings']], [(1, 'Acil'), (2, 'İzle')])
        a = self.sinifla(an(('mpcb', 95.0, 100)), not_(f'{K} #1', 95.0, self.YER)); self.assertEqual(a['findings'], [])   # türü başka okunmuş, yeri ve sıcaklığı aynı

    def test_cizilen_kutuya_seviye(self):
        """Kutuyu çizen seviyesini de verir; sonradan satırından konan işaret ağır basar; sıcaklığı okunamayan kutu listeyi bozmaz."""
        K = fr.TR['contactor']; m = f'kutu [100, 100, 150, 200] — not · tür: {K} (contactor)'
        self.assertNotIn('sev', elle.ayikla(m)); e = elle.ayikla(m + ' · seviye Acil'); self.assertEqual((e['cls'], e['kutu'], e['sev']), ('contactor', [100, 100, 150, 200], 'Acil'))
        for sev in ('Acil', 'İzle'):
            a = an(('mcb', 35.0, 300), ('contactor', 40.0, 100)); a['dets'][1].update(elle=True, elle_iste=sev)
            a = self.sinifla(a); self.assertEqual([(f['no'], f['sev']) for f in a['findings']], [(2, sev)])
        a = an(('contactor', 40.0, 100)); a['dets'][0].update(elle=True, elle_iste='Acil'); self.assertEqual(self.sinifla(a, not_(f'{K} #1', 40.0, self.YER))['findings'], [])
        a = an(('contactor', 40.0, 100)); d = a['dets'][0]; d.update(elle=True, elle_iste='Acil'); [d.pop(k) for k in ('tmax', 'dt', 'ir')]; self.assertEqual(self.sinifla(a)['findings'], [])

    def test_emin_degilse_bulgu_acik_kalir(self):
        K = fr.TR['contactor']
        for a, e in ((an(('contactor', 95.0, 400)), self.YER), (an(('contactor', 97.0, 100)), self.YER), (an(('mcb', 40.0, 300), ('contactor', 95.0, 100)), '')):
            self.assertEqual((len(self.sinifla(a, not_(f'{K} #1', 95.0, e))['elle_karar'])), 0)   # yeri başka · sıcaklığı başka · yeri bilinmiyor

    def test_eski_isaretin_yeri_saklanir(self):
        K = fr.TR['contactor']
        with tempfile.TemporaryDirectory() as t, mock.patch.object(ri, 'OUT', pathlib.Path(t)), \
                mock.patch.object(elle, '_sorgu', lambda *a: [('s', 'Yanlış alarm', f'{K} #1 (95.0 °C, Acil): x')]):
            once = elle.hepsi()['s']; elle.yer_sakla({'s': self.sinifla(an(('contactor', 95.0, 100)), *once)})   # güncellemeden sonraki ilk açılış: analiz hâlâ eski
            son = elle.hepsi()['s']; a = self.sinifla(an(('contactor', 80.0, 400), ('contactor', 95.0, 100)), *son)
            self.assertEqual(([f['no'] for f in a['findings']], elle.anahtar(once)), ([1], elle.anahtar(son)))   # rapor imzası bilgisayardan bilgisayara değişmez

    def test_yeniden_isaretlenen_eleman(self):
        K = fr.TR['contactor']; a = self.sinifla(an(('mcb', 40.0, 300), ('contactor', 95.0, 100)), not_(f'{K} #1', 95.0, self.YER, elle.SEVIYE), not_(f'{K} #2', 95.0, self.YER))
        self.assertEqual((a['findings'], [(e['karar'], e['eski']) for e in a['elle_karar']]), ([], [('kapat', 'Acil')]))


class Seviye(NumaraDegisince):
    def test_seviye_verince_derece_degismez(self):   # satırı cihazın ucundaki daha sıcak nokta yazmışsa gövdenin derecesine düşmesin
        K = fr.TR['contactor']; a = an(('contactor', 80.0, 100)); a['peaks'] = [dict(x=125, y=210, tmax=119.1, dt=89.1, owner=0, near=None, alt=None)]; a['affine'] = (1, 0, 1, 0)
        once = self.sinifla(a)['findings'][0]; self.assertEqual(once['tmax'], 119.1); son = self.sinifla(a, not_(f'{K} #1', 119.1, self.YER, elle.SEVIYE))['findings']; self.assertEqual([(f['tmax'], f['sev']) for f in son], [(119.1, 'İzle')])


class HizliBirlesme(unittest.TestCase):
    N = lambda s, x, t, sev, **k: dict(x=x, y=100, tmax=t, sev=sev, **k)  # noqa: E731

    def test_kapatilan_nokta_komsusunu_yutmaz(self):
        a, b, c = self.N(100, 95, None), self.N(110, 90, 'Acil'), self.N(115, 85, 'İzle'); L = fr.birlestir([a, b, c], {id(a): 'Acil', id(b): 'Acil', id(c): 'İzle'})
        self.assertEqual([(x['tmax'], x.get('yakin')) for x in L], [(95, None), (90, 1)])

    def test_elle_seviye_yutulmaz(self):
        a, b = self.N(100, 95, 'Acil'), self.N(110, 90, 'Öncelikli', elle_sev=True); self.assertEqual(len(fr.birlestir([a, b], {id(a): 'Acil', id(b): 'İzle'})), 2)


class Kenar(unittest.TestCase):
    def test_gorunen_pay(self):
        a = dict(W=1280, H=960, affine=(1, 0, 1, 0)); d = lambda x: dict(ir=[0, 0, 1, 1], xyxy=[x, 100, x + 100, 200])  # noqa: E731
        self.assertEqual([round(fr.gorunen_pay(a, d(x)), 2) for x in (100, 718, 760)], [1, .5, .08]); self.assertEqual(fr.gorunen_pay(a, dict(d(760), elle=True)), 1)

    def test_cogu_disarida_notu(self):
        a = an(('contactor', 95.0, 100)); a['affine'] = (1, 0, 1, 0); a['dets'][0]['xyxy'] = [750, 100, 850, 200]; fr.classify(a); self.assertIn(fr.KENAR_NOT, a['findings'][0]['aciklama']); self.assertEqual(a['findings'][0]['sev'], 'Acil')

    def test_supheli_cekim_normal_denmez(self):
        s = lambda **k: dict(findings=[], tmax=40, med=30, dets=[], peaks=[], **k)  # noqa: E731
        self.assertIn('doğrulanamadı', fr.pano_yorum([s(suspect=False), s(suspect=True)])[1]); self.assertIn('Normal', fr.pano_yorum([s(suspect=False)])[1])

    def test_ikinci_yer_bilinmiyorsa_hiza_supheli(self):
        a = dict(align='kabul', onizleme_benzerlik=.1, hiza_skor=.4, hiza_fark=1); self.assertTrue(fr.hiza_supheli(a)); self.assertFalse(fr.hiza_supheli(dict(a, hiza_ikinci=.1)))


class KutununGoruntusu(unittest.TestCase):
    def ekle(self, metin, ekran):
        A = hiza_ek.ekran_affine() if ekran else (.9, -100, .9, -100)
        a = dict(an(), affine=A, **({'ekran_konum': True} if ekran else {})); a.update(W=640, H=480) if ekran else None
        T = np.full((576, 768), 30.0); T[200:260, 300:360] = 90
        with tempfile.TemporaryDirectory() as t, mock.patch.object(ri, 'CACHE', pathlib.Path(t)), mock.patch.object(fr.is2_temp, 'temperature', lambda *x: (T, {})):
            return elle.uygula(a, 'ab' * 32, [elle.ayikla(metin + ' — tür: Kontaktör (contactor)')], 'x.IS2')['dets'][0]

    def test_fotograf_kutusu_ekran_sanilmaz(self):
        d = self.ekle('kutu [600, 400, 700, 500]', True); self.assertNotIn('tmax', d); self.assertTrue(d['yaklasik'])
        self.assertTrue(0 <= d['xyxy'][0] < d['xyxy'][2] <= 640 and 0 <= d['xyxy'][1] < d['xyxy'][3] <= 480, d['xyxy'])

    def test_ekran_kutusu(self):
        m = 'ekran kutusu [250, 165, 305, 225]'; d = self.ekle(m, True); self.assertEqual((d['tmax'], d['xyxy']), (90.0, [250, 165, 305, 225]))
        e = self.ekle(m, False); self.assertEqual((e['tmax'], e['ir']), (90.0, d['ir'])); self.assertGreater(e['xyxy'][0], 305)   # analiz fotoğrafa döndü: aynı yer, fotoğraf pikseliyle
        with mock.patch.object(fr, 'vl_bilgisi', lambda p: {16: 200}):   # fotoğraf katmanının ekrandaki dikey kayması çekimin kaydından
            k = self.ekle(m, False); self.assertAlmostEqual(k['ir'][1] - e['ir'][1], 1.2 * (hiza_ek.EKRAN_Y[0] + 200 * hiza_ek.EKRAN_Y[1]), delta=1)
        self.assertEqual(self.ekle('kutu [450, 350, 520, 420]', False)['tmax'], 90.0)


class KutuRengi(unittest.TestCase):
    def test_kutu_satirin_rengiyle_cizilir(self):   # satırı elemanın üstündeki sıcak nokta yazdıysa kutu da onun renginde
        a = an(('contactor', 40.0, 600)); a.update(ekran_konum=False, lo=20, hi=90, findings=[dict(no=1, sev='Acil')], spots=[])
        a['dets'][0].update(sev='İzle', xyxy=[600, 400, 700, 500])
        with tempfile.TemporaryDirectory() as t, mock.patch.object(fr, 'cache_dir', lambda s: pathlib.Path(t)), mock.patch.object(fr, 'ekran_mi', lambda *x: False):
            for f, b in (('v.jpg', (1280, 960)), ('t.jpg', (768, 576))):
                fr.Image.new('RGB', b).save(pathlib.Path(t) / f)
            self.assertEqual(fr.draw_images(a, 'x')[0].getpixel((650, 401)), ImageColor.getrgb(fr.sev_color('Acil')))
            nokta = dict(x=300, y=200, tmax=70.0, sev='Öncelikli', owner=None); a.update(align='kabul', affine=[.75, -100, .75, -50], suspect=False, spots=[nokta])   # fotoğrafta (533, 333)
            renk = ImageColor.getrgb(fr.sev_color('Öncelikli')); al = lambda: fr.draw_images(a, 'x')[0].getpixel((533, 333 - 12))
            self.assertEqual(al(), renk); a['align'] = 'uyumsuz'; self.assertNotEqual(al(), renk); a['align'] = 'kabul'; nokta['owner'] = 0; self.assertNotEqual(al(), renk)   # elemana bağlı nokta halkalanmaz


if __name__ == '__main__':
    unittest.main()
