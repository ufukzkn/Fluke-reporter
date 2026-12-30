"""Hangi sıcaklık hangi seviyeyi alır: sınır değerlerinde, tür tür. Eşik tablosu elle verilir ki tablo değişince değil,
kural bozulunca kalsın."""
import copy
import cv2
import json
import numpy as np
import tempfile
import unittest
from unittest import mock

import ortak
import arayuz_esik as ae
import fluke_rapor as fr
import elle
import ortak_esik as oe
import rapor_index as ri

TABLO = {'siniflar': {'_genel': {'mutlak': [60, 75, 90], 'ortam': False}, 'contactor': {'mutlak': [60, 75, 90], 'ortam': True},
                      'mcb': {'mutlak': [55, 70, 85], 'ortam': True}, 'capacitor': {'mutlak': [50, 55, 65], 'ortam': True, 'faz': False}, 'capacitor_ucu': {'mutlak': [50, 55, 65], 'ortam': True, 'faz': False}, 'fan': {'mutlak': [50, 60, 70], 'ortam': True, 'benzer': False, 'faz': False}},
         'ortam': {'izle': 11, 'oncelikli': 21, 'acil': 41}, 'benzer': {'izle': 4, 'oncelikli': 8, 'acil': 15}, 'fark_dusur': True}


class Tablolu(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(fr, 'ESIK', copy.deepcopy(TABLO)); p.start(); self.addCleanup(p.stop)


class Karar(Tablolu):
    def j(self, *a, **k):
        return fr.judge(*a, **k)[0]

    def test_mutlak_sinirlar(self):
        for t, s in ((59.9, None), (60, 'İzle'), (74.9, 'İzle'), (75, 'Öncelikli'), (89.9, 'Öncelikli'), (90, 'Acil'), (150, 'Acil')):
            self.assertEqual(self.j('contactor', t, t), s, t); self.assertEqual(self.j('bilinmeyen_tur', t, t), s, t)

    def test_ortam_farki(self):
        J = self.j
        self.assertEqual([J('contactor', 60, 60 - d) for d in (10.9, 11, 20.9, 21, 41, 60)], ['İzle', 'İzle', 'İzle', 'Öncelikli', 'Öncelikli', 'Öncelikli'])   # Acil yalnız mutlaktan
        self.assertEqual([J('contactor', 59, 59 - d) for d in (11, 20.9, 21, 40.9, 41, 58)], [None, None, 'İzle', 'İzle', 'Öncelikli', 'Öncelikli'])   # sınırın altında bir seviye iner
        self.assertEqual((J('contactor', 50, 5), J('contactor', 49.9, 5)), ('Öncelikli', 'İzle'))   # sınırın 10 °C altında en çok İzle
        self.assertEqual(J('_genel', 59, 0), None)   # eleman bilinmiyorsa ortam farkı uyarı vermez

    def test_oncelikli_yukselince_bulgu_kaybolmaz(self):
        D = [(t, a) for t in (45, 55, 59, 60, 70, 80) for a in range(0, 45)]; on = [self.j('contactor', *x) for x in D]
        fr.ESIK['ortam'].update(oncelikli=30, alt_izle=21); son = [self.j('contactor', *x) for x in D]
        self.assertEqual([a is None for a in on], [b is None for b in son]); self.assertEqual({(a, b) for a, b in zip(on, son) if a != b}, {('Öncelikli', 'İzle')})
        self.assertEqual([self.j('contactor', 60, 60 - d) for d in (29.9, 30)], ['İzle', 'Öncelikli']); fr.ESIK['ortam']['oncelikli'] = 15; self.assertEqual(self.j('contactor', 55, 40), 'İzle')

    def test_benzer_farki(self):
        J = lambda t, d, c='contactor': self.j(c, t, t, d)  # noqa: E731
        self.assertEqual([J(60, d) for d in (3.9, 7.9, 8, 15)], ['İzle', 'İzle', 'Öncelikli', 'Öncelikli'])
        self.assertEqual([J(55, d) for d in (4, 7.9, 8, 14.9, 15)], [None, None, 'İzle', 'İzle', 'Öncelikli'])
        self.assertEqual((J(49, 30), J(40, -30), J(49, 30, 'fan')), ('İzle', None, None))
        self.assertEqual(J(55, 15, '_genel'), 'Öncelikli')

    def test_dusurme_kapaliyken(self):
        fr.ESIK['fark_dusur'] = False; self.assertEqual(self.j('contactor', 55, 44), 'İzle'); self.assertEqual(self.j('contactor', 55, 14), 'Öncelikli')

    def test_yan_derece(self):   # cihazdan sıcak kablo / uç Tmax'ın altında; serinse yazılmaz
        for m, y in (('x · altındaki kablo/bağlantı da 87 °C', 'kablo 87°'), ('#3: yanındaki kablo/bağlantı da 4 noktada sıcak, en çok 90 °C · üstündeki kablo/bağlantı da 70 °C', 'kablo 90°'),
                     ('x · üstteki bağlantı ucu da 72 °C, İzle (S2)', 'uç 72°'), ('x · altındaki kablo/bağlantı da 59 °C', ''), ('x', '')):
            f = {'aciklama': m, 'tmax': 58.7, 'eleman': 'Kontaktör #3'}; self.assertEqual(fr.yan_derece(f), y); self.assertEqual('class="gv"' in fr.derece_html(f), bool(y))
        self.assertGreater(fr.satir_yuk({**f, 'aciklama': 'altındaki kablo/bağlantı da 87 °C'}), fr.satir_yuk(f))
        self.assertEqual(fr.yan_derece({'aciklama': 'altındaki kablo/bağlantı da 63 °C', 'tmax': 62.5}), '')   # yarım derece yukarı yuvarlanır: arayüz ile aynı

    def test_gerekce(self):
        self.assertEqual(fr.judge('contactor', 92, 20, 16)[1], ['92 °C ≥ 90 °C sınırı'])
        self.assertEqual(fr.judge('contactor', 62, 30, 9, 'faz komşularına göre'), ('Öncelikli', ['ortamın +32 °C üstü', 'faz komşularına göre +9 °C']))
        self.assertEqual(fr.judge('contactor', 40, 35), (None, []))


class SatirToplama(unittest.TestCase):
    """Yan yana ısınan aynı tür cihazlar tek satırda gösterilir; hiçbir numara, derece ya da not kaybolmaz."""
    def topla(self, *L, ek=()):   # L: (x, tür, seviye, derece, gerekçe)
        D = [{'cls': c, 'ad': c, 'ir': [x, 100, x + 40, 200]} for x, c, *_ in L] + list(ek)
        F = [dict(sev=s, eleman=f'{c} #{k}', no=k, tmax=t, dt=1, aciklama=a) for k, (x, c, s, t, a) in enumerate(L, 1)]
        return [(f['eleman'], fr.derece_yazi(f), f['aciklama']) for f in fr.satir_topla({'dets': D}, F)]

    def test_birlesir(self):
        self.assertEqual(self.topla((0, 'relay', 'Öncelikli', 60.0, 'x · kablo da 70 °C'), (45, 'relay', 'Öncelikli', 63.0, 'y'), (90, 'relay', 'Öncelikli', 61.0, 'z')),
                         [('relay #1, #2, #3', '60.0–63.0 °C', 'yan yana 3 cihaz, en sıcağı #2: y · #1: kablo da 70 °C')])

    def test_birlesmez(self):
        A = (0, 'relay', 'Öncelikli', 60.0, 'x')
        for B in ((45, 'fuse', 'Öncelikli', 60.0, 'y'), (45, 'relay', 'Acil', 60.0, 'y'), (45, 'relay', 'Öncelikli', 65.1, 'y'), (90, 'relay', 'Öncelikli', 60.0, 'y'),
                  (45, 'relay', 'Öncelikli', 60.0, 'y · seviye elle verildi')):
            self.assertEqual(len(self.topla(A, B)), 2, B)
        self.assertEqual(len(self.topla((0, 'relay', 'İzle', 60.0, 'x'), (45, 'relay', 'İzle', 60.0, 'y'))), 2)
        self.assertEqual(len(self.topla(A, (70, 'relay', 'Öncelikli', 60.0, 'y'))), 1)   # aradaki boşluk dar
        self.assertEqual(len(self.topla(A, (70, 'relay', 'Öncelikli', 60.0, 'y'), ek=[{'cls': 'fuse', 'ad': 'fuse', 'ir': [42, 100, 68, 200]}])), 2)   # arada başka cihaz

    def test_zincirleme_yok(self):
        self.assertEqual([x[0] for x in self.topla((0, 'relay', 'Acil', 60.0, 'x'), (45, 'relay', 'Acil', 64.0, 'y'), (90, 'relay', 'Acil', 68.0, 'z'))], ['relay #1, #2', 'relay #3'])


class GercekTablo(unittest.TestCase):
    def test_her_turun_kendi_siniri(self):
        """Programla gelen tabloda her tür, kendi üç sınırında tam o seviyeyi alır; sınırlar artan sıradadır."""
        E = json.loads(ri.ESIK_VARSAYILAN.read_text(encoding='utf-8'))
        with mock.patch.object(fr, 'ESIK', E):
            for c, v in E['siniflar'].items():
                m = v['mutlak']; self.assertTrue(m[0] < m[1] < m[2], c)
                self.assertEqual([fr.judge(c, t, t)[0] for t in (m[0] - .1, m[0], m[1] - .1, m[1], m[2] - .1, m[2])], [None, 'İzle', 'İzle', 'Öncelikli', 'Öncelikli', 'Acil'], c)
        self.assertEqual({k for k in fr.TR if not k.endswith('_row') and k not in ('unknown', 'current_transformer')} - set(E['siniflar']), set())
        self.assertLessEqual(set(fr.ROW_BASE.values()), set(E['siniflar']))


def nokta(x, y, t, **k):
    return {'x': x, 'y': y, 'tmax': t, 'dt': t - 30, 'dt_faz': None, 'owner': None, 'alt': None, 'near': None, 'bolge': False, 'sira': None, **k}


def eleman(cls, ir=None, t=None, **k):
    d = {'cls': cls, 'ad': fr.TR[cls], 'xyxy': [0, 0, 1, 1], 'score': .9}
    if ir:
        d.update({'ir': ir, 'tmax': t, 'dt': t - 30} if t is not None else {'ir_sira': ir})
    return {**d, **k}


def analiz(dets=(), peaks=(), **k):
    return {'amb': 30, 'align': 'kabul', 'suspect': False, 'extrap': False, 'dets': list(dets), 'peaks': list(peaks), 'notes': [], **k}


class Bulgular(Tablolu):
    def b(self, *a, **k):
        an = fr.classify(analiz(*a, **k)); return an, [(f['sev'], f['eleman'], f['no'], f['tmax']) for f in an['findings']]

    def test_eleman_ve_noktasi_tek_bulgu(self):
        an, B = self.b([eleman('contactor', [100, 100, 200, 200], 80)], [nokta(150, 150, 80, owner=0), nokta(160, 190, 65, owner=0)])
        self.assertEqual(B, [('Öncelikli', 'Kontaktör #1', 1, 80)])
        self.assertEqual([r[:6] for r in fr.measurement_rows(an)], [(1, 'contactor', 'Kontaktör', 80, 50, 'Öncelikli')])

    def test_nokta_icinde_durdugu_cihaza_yazilir(self):   # yandaki kutunun güveni yüksek diye ona yazılıyordu (30.12.2026)
        K = [eleman('mcb', [100, 100, 200, 300], 88, score=.6), eleman('mcb', [202, 100, 300, 300], 49, score=.9)]
        self.assertEqual([fr.kutu_sahibi(K, x, 200) for x in (150, 198, 201, 207, 306, 320)], [0, 0, 1, 1, 1, None])
        an, B = self.b(K, [nokta(198, 200, 88, owner=1, alt=0)]); self.assertEqual(B, [('Acil', 'Otomat (MCB) #1', 1, 88)]); self.assertEqual(an['peaks'][0]['alt'], 1)   # eski analiz de düzelir

    def test_sirada_elle_seviye_oteki_noktayi_gizlemez(self):
        K = [eleman('mcb_row', [100, 300, 500, 400])]; N = [nokta(150, 350, 95, sira=0), nokta(300, 350, 92, sira=0), nokta(400, 350, 50, sira=0)]
        S = lambda *k: [x[:2] + x[3:] for x in self.b(K, copy.deepcopy(N), kararlar=[elle.karar(elle.SEVIYE, m) for m in k])[1]]; ad = 'Otomat sırası #1 içinde'  # noqa: E731
        self.assertEqual(S(), [('Acil', f'S1 · {ad}', 95)])
        self.assertEqual(S(f'S1 · {ad} (95 °C) · nokta [150, 350] · seviye İzle'), [('Acil', f'S2 · {ad}', 92), ('İzle', f'S1 · {ad}', 95)])
        self.assertEqual(S(f'S3 · {ad} (50 °C) · nokta [400, 350] · seviye Acil'), [('Acil', f'S1 · {ad}', 95), ('Acil', f'S3 · {ad}', 50)])

    def test_karenin_disindaki_sira_kenardaki_noktayi_almaz(self):
        for q, ad in (([0, 204, 1, 500], 'eleman tanınamadı'), ([0, 204, 40, 500], 'Otomat sırası #1 içinde')):
            K = [eleman('mcb_row', q)]; T = np.full((576, 768), 30, np.float32); cv2.circle(T, (3, 300), 9, 95, -1)
            self.assertEqual({p['sira'] for p in fr.tepeler(T, 30, K, True)}, {None if q[2] == 1 else 0}); self.assertEqual(self.b(K, [nokta(3, 300, 95, sira=0)])[1][0][1], f'S1 · {ad}')

    def test_dogrulanmayan_sicaklikta_renkler_de_kuralda(self):
        for k, s in (({'suspect': True}, None), ({'extrap': True}, 'Öncelikli')):
            an = self.b([eleman('contactor', [100, 100, 200, 200], 95)], [nokta(150, 150, 95, owner=0), nokta(500, 500, 95)], **k)[0]
            self.assertEqual({x.get('sev') for x in (*an['dets'], *an['spots'])}, {s})

    def test_notlar_pdfte_kesilmez(self):
        n = ['Bir', 'İki', 'Üç', 'Kamera iç sıcaklığı aralık dışında: sıcaklıklar DOĞRULANMADI.', 'En sıcak nokta kameranın ölçüm üst sınırında (155 °C); gerçek sıcaklık daha yüksek olabilir.', 'Kimlik/okuma: P9']
        Y = lambda L: fr.shot_yuk({'notes': L, 'align': 'kabul', 'satirlar': [], 'findings': []})  # noqa: E731
        self.assertEqual(fr.gorunur_notlar({'notes': n, 'align': 'kabul'}), n); self.assertEqual(Y(n[:1]) - Y([]), 6); self.assertGreater(Y(['x' * 200]), Y(['x'])); self.assertGreater(Y(n), Y(n[:2]))   # uzayan notun yeri sayfada ayrılır
        self.assertNotIn('overflow:hidden;margin:0;break-after', fr.CSS)   # tahminden uzun sayfa kesilmez, sonraki kâğıda akar

    def test_normal_eleman_da_olculur(self):
        an, B = self.b([eleman('mcb', [0, 0, 50, 50], 35)]); self.assertEqual(B, []); self.assertEqual([r[5] for r in fr.measurement_rows(an)], ['Normal'])

    def test_noktanin_yeri(self):
        K = [eleman('contactor', [100, 300, 200, 400], 35)]
        for p, dets, ad in ((nokta(400, 100, 95), K, 'S1 · eleman tanınamadı'), (nokta(240, 350, 95, near=0), K, 'S1 · Kontaktör #1 yanı'),
                            (nokta(150, 250, 95), K, 'S1 · Kontaktör #1 üstünde'), (nokta(150, 450, 95), K, 'S1 · Kontaktör #1 altında'),
                            (nokta(150, 350, 95, sira=0), [eleman('mcb_row', [100, 300, 200, 400])], 'S1 · Otomat sırası #1 içinde')):
            an, B = self.b(dets, [p]); self.assertEqual([x[:3] for x in B], [('Acil', ad, None)]); self.assertEqual(fr.measurement_rows(an)[-1][1:3], ('_nokta', ad))
        self.assertEqual(self.b([], [nokta(9, 9, 95)], align='belirsiz')[1][0][1], 'S1 · hizalama yok')

    def test_sira_yazisi(self):   # "sırada" yinelenmez; sayı bilinmiyorsa yalnız nokta sayısı, tek noktada hiçbiri
        for adet, n, son in ((3, 2, ' · yaklaşık 3 cihaz, 2 sıcak nokta'), (3, 1, ' · yaklaşık 3 cihaz'), (None, 2, ' · 2 sıcak nokta'), (None, 1, '')):
            e = eleman('mcb_row', [0, 0, 700, 300]); e.update({'adet': adet} if adet else {})
            t = self.b([e], [nokta(150 + 300 * i, 150, 80, sira=0) for i in range(n)])[0]['findings'][0]['aciklama']; self.assertNotIn('sırada', t); self.assertTrue(t.endswith(son) and t.count(' · ') == bool(son), t)

    def test_sira_temel_turun_esigiyle(self):   # MCB sınırı 55 (ortam farkıyla Öncelikli), genel sınır 60
        self.assertEqual(self.b([eleman('mcb_row', [0, 0, 300, 300])], [nokta(150, 150, 56, sira=0)])[1][0][0], 'Öncelikli')
        self.assertEqual(self.b([], [nokta(150, 150, 56)])[1], [])

    def test_pano_disi_yalniz_not_duser(self):   # seviye hiç inmez (kullanıcı kararı 22.12.2026)
        D = [eleman('mcb', [x, y, x + 40, y + 40], 35) for x in (300, 400) for y in (300, 400)]
        an, B = self.b(D, [nokta(700, 100, 95)]); self.assertEqual(B, [('Acil', 'S1 · eleman alanı dışında', None, 95)]); self.assertIn(fr.DISARI_NOT, an['findings'][0]['aciklama'])

    def test_kablo_bulgusu_elemana_eklenir(self):
        D = [eleman('contactor', [100, 300, 200, 400], 80)]
        an, B = self.b(D, [nokta(150, 350, 80, owner=0), nokta(150, 450, 70)]); self.assertEqual(len(B), 1); self.assertIn('altındaki kablo/bağlantı da 70 °C', an['findings'][0]['aciklama'])
        self.assertEqual([x[0] for x in self.b(D, [nokta(150, 350, 80, owner=0), nokta(150, 450, 95)])[1]], ['Acil', 'Öncelikli'])   # daha kritik kablo ayrı kalır

    def test_ayni_yondeki_kablolar_tek_not(self):
        D = [eleman('contactor', [100, 300, 200, 400], 80)]
        an, B = self.b(D, [nokta(150, 350, 80, owner=0), nokta(150, 450, 66), nokta(120, 455, 70), nokta(150, 250, 68)]); self.assertEqual(len(B), 1)
        x = an['findings'][0]['aciklama']; self.assertEqual(x.count('kablo/bağlantı'), 2); self.assertIn('altındaki kablo/bağlantı da 2 noktada sıcak, en çok 70 °C', x); self.assertIn('üstündeki kablo/bağlantı da 68 °C', x)

    def test_kondansator_ucu(self):
        """Kutunun hemen üstündeki nokta kondansatörün ucudur: kendi sınırıyla (65 Acil) kendi satırına yazılır; işareti termalde kalır."""
        K = [eleman('capacitor', [100, 300, 200, 400], 58.7)]; uc = nokta(150, 293, 86.6, near=0)
        an, B = self.b(K, [uc]); self.assertEqual(B, [('Acil', 'Kondansatör #1', 1, 86.6)]); self.assertEqual(an['findings'][0]['aciklama'], 'Bağlantı ucu (S1): 87 °C ≥ 65 °C sınırı (gövde 58.7 °C, Öncelikli)')
        self.assertIn('<span class="gv">(gövde 58.7 °C, Öncelikli)</span>', fr.gerekce_html(an['findings'][0]['aciklama']))
        r = fr.measurement_rows(an)[0]; self.assertEqual((r[3], round(r[4], 1), r[5]), (86.6, 56.6, 'Acil')); self.assertEqual(an['dets'][0]['sev'], 'Acil'); self.assertIsNone(an['peaks'][0]['owner'])   # kutu rengi de Acil; önbellekteki analiz değişmez
        for D, p in ((K, nokta(150, 270, 86.6, near=0)), (K, nokta(210, 293, 86.6, near=0)), ([eleman('contactor', [100, 300, 200, 400], 58.7)], uc), ([eleman('capacitor', [100, 300, 200, 400], 90)], uc)):
            self.assertFalse(any(s.get('uc') for s in self.b(D, [p])[0]['spots']))   # uzak, yanda, başka tür ya da gövde daha sıcak: eski kural
        self.assertEqual(self.b(K, [uc], kararlar=[dict(karar='kapat', neden='yanlış alarm', ad='Kondansatör #1', tmax=58.7)])[1][0][::3], ('Acil', 86.6))   # gövdeye konmuş eski işaret ucu kapatmaz
        self.assertEqual(self.b(K, [uc], kararlar=[dict(karar='kapat', neden='yanlış alarm', ad='Kondansatör #1', tmax=86.6)])[1], [])

    def test_kondansator_ucunun_kendi_siniri(self):
        fr.ESIK['siniflar']['capacitor_ucu'] = {'mutlak': [60, 80, 90], 'ortam': True, 'faz': False}
        K = lambda t: [eleman('capacitor', [100, 300, 200, 400], t)]; uc = lambda t: nokta(150, 293, t, near=0)  # noqa: E731
        an, B = self.b(K(48), [uc(86.6)]); self.assertEqual(B, [('Öncelikli', 'Kondansatör #1', 1, 86.6)]); self.assertIn('80 °C sınırı', an['findings'][0]['aciklama'])
        self.assertEqual(self.b(K(48), [uc(92)])[1][0][0], 'Acil')
        an, B = self.b(K(66), [uc(86.6)]); self.assertEqual(B, [('Acil', 'Kondansatör #1', 1, 66)]); self.assertIn('ucu da 87 °C, Öncelikli (S1)', an['findings'][0]['aciklama'])   # gövdenin Acil'i kaybolmaz
        self.assertEqual(fr.measurement_rows(an)[0][3], 66)

    def test_agir_govde_serin_noktayla_dusmez(self):
        """Kutunun kendi sonucu Öncelikli, içindeki nokta daha serin ve İzle: satır Öncelikli kalır, listedeki derece bulgununkidir."""
        for t, p, sev, tmax in ((80, 55, 'Öncelikli', 80), (55, 80, 'Öncelikli', 80), (55, 95, 'Acil', 95)):
            an, B = self.b([eleman('contactor', [100, 300, 200, 400], t)], [nokta(150, 350, p, owner=0)])
            self.assertEqual(B, [(sev, 'Kontaktör #1', 1, tmax)]); r = fr.measurement_rows(an)[0]; self.assertEqual((r[3], r[5]), (tmax, sev))
        D = [eleman('contactor', [100, 300, 200, 400], 80), eleman('contactor', [205, 300, 305, 400], 82)]   # ısı yandaki elemandan taşıyor, onun satırı var: iki kez yazılmaz
        self.assertEqual([x[:3] for x in self.b(D, [nokta(150, 350, 55, owner=0), nokta(210, 350, 82, owner=1)])[1]], [('Öncelikli', 'Kontaktör #2', 2), ('İzle', 'Kontaktör #1', 1)])

    def test_eski_kayitta_uc_govdenin_siniriyla(self):
        yol = ri.ESIK_KULLANICI; V = ri.esik_yukle()['siniflar']; self.assertEqual(V['capacitor_ucu']['mutlak'], V['capacitor']['mutlak'])
        with tempfile.TemporaryDirectory() as t, mock.patch.object(ri, 'ESIK_KULLANICI', type(yol)(t) / 'e.json'):
            for S, beklenen in (({'capacitor': {'mutlak': [1, 2, 3]}}, [1, 2, 3]), ({'capacitor': {'mutlak': [1, 2, 3]}, 'capacitor_ucu': {'mutlak': [4, 5, 6]}}, [4, 5, 6]), ({}, V['capacitor']['mutlak'])):
                ri.ESIK_KULLANICI.write_text(json.dumps({'siniflar': S}), encoding='utf-8'); self.assertEqual(ri.esik_yukle()['siniflar']['capacitor_ucu']['mutlak'], beklenen)

    def test_dogrulanmamis_sicaklik(self):
        a = ([eleman('contactor', [0, 0, 50, 50], 95)], [nokta(20, 20, 95, owner=0)])
        an, B = self.b(*a, suspect=True); self.assertEqual(B, []); self.assertEqual([r[5] for r in fr.measurement_rows(an)], ['Normal'])
        an, B = self.b(*a, extrap=True); self.assertEqual(B[0][0], 'Öncelikli'); self.assertIn('doğrulanmadı', an['findings'][0]['aciklama']); self.assertEqual(fr.measurement_rows(an)[0][5], 'Öncelikli')

    def test_hizli_tarama(self):
        an, B = self.b([], [nokta(300, 300, 95), nokta(380, 300, 92), nokta(381 + 80, 300, 80), nokta(10, 300, 76), nokta(500, 500, 59, dt_faz=30)], align='atlandi')
        self.assertEqual(B, [('Acil', 'S1 · sıcak bölge', None, 95), ('Öncelikli', 'S2 · sıcak nokta', None, 80), ('Öncelikli', 'S3 · sıcak nokta', None, 76)])   # 80 px içindekiler birleşir, faz farkı sayılmaz
        self.assertIn('yakınında 1 sıcak nokta daha', an['findings'][0]['aciklama']); self.assertIn('karenin kenarında', an['findings'][2]['aciklama']); self.assertNotIn('kenarında', an['findings'][1]['aciklama'])

    def test_siralama_ve_sinir(self):
        an, B = self.b([], [nokta(50 + 90 * i, 300 + 100 * (i % 2), 61 + i) for i in range(8)] + [nokta(400, 100, 99), nokta(500, 100, 76)])
        self.assertEqual((len(an['spots']), [x[0] for x in B[:3]], B[0][3]), (10, ['Acil', 'Öncelikli', 'İzle'], 99))
        B = self.b([eleman('mcb', [300, 0, 350, 50], 61), eleman('contactor', [0, 0, 50, 50], 99), eleman('contactor', [100, 0, 150, 50], 120)])[1]; self.assertEqual([x[3] for x in B], [120, 99, 61])   # elemanların sırası ne olursa olsun en kötü üstte

    def test_faz_karsilastirmasi(self):
        pk = [(100, 100, 70), (150, 105, 50), (200, 95, 52), (600, 100, 90)]; self.assertEqual(fr.phase_ref(100, 100, pk), 51); self.assertIsNone(fr.phase_ref(600, 100, pk)); self.assertIsNone(fr.phase_ref(100, 100, pk[:2]))   # tek komşu yetmez
        self.assertEqual(self.b([eleman('fan', [0, 0, 50, 50], 45)], [nokta(20, 20, 45, owner=0, dt_faz=30)])[1], [])   # tek gövdeli türde faz karşılaştırması yok


class ExcelOzeti(unittest.TestCase):
    def test_baslik_satiri_kaymaz(self):
        """Okunamayan çekim yazısı araya satır ekler; kalın yazı ve sabitleme başlıkla birlikte kaysın."""
        import openpyxl, pathlib
        with tempfile.TemporaryDirectory() as k:
            for g in ((), ('Ü2-90002 / IR_90099.IS2',)):
                fr.render_xlsx(pathlib.Path(k), [], 'deneme', g); wb = openpyxl.load_workbook(pathlib.Path(k) / 'deneme.xlsx'); o = wb['Özet']
                n = next(r for r in range(1, 9) if o.cell(r, 1).value == 'Pano'); self.assertEqual((o.freeze_panes, o.cell(n, 1).font.bold), (f'A{n + 1}', True)); wb.close()


class NoktaSiniri(Tablolu):
    """Acil ve Öncelikli noktaların hepsi, İzle ise toplam sınıra kadar gösterilir; elle kapatılan nokta yer tutmaz
    (24.12.2026: 8 Acil kapatılınca 9. Acil görünmüyordu)."""
    def setUp(self):
        super().setUp(); self.sinir = fr.NOKTA_SINIR; p = mock.patch.object(fr, 'NOKTA_SINIR', 8); p.start(); self.addCleanup(p.stop)

    def an(self, kapat=(), n=10, bas=74, **k):   # 74 → 65 °C: hepsi İzle
        t = [bas - i for i in range(n)]; P = [dict(x=60 * i + 60, y=200, tmax=float(v), dt=v - 30, owner=None, near=None, alt=None, sira=None, bolge=False) for i, v in enumerate(t)]
        K = [dict(karar='kapat', neden='yanlış alarm', ad=f'S{i + 1} · x', tmax=float(t[i]), nokta=[60 * i + 60, 200]) for i in kapat]
        return fr.classify(dict(amb=30, align='belirsiz', suspect=False, dets=[], peaks=P, W=1280, H=960, **({'kararlar': K} if K else {}), **k))

    def say(self, **k):
        return {s: n for s in ('Acil', 'Öncelikli', 'İzle') if (n := sum(f['sev'] == s for f in self.an(**k)['findings']))}

    def test_acil_ve_oncelikli_hep_gorunur(self):
        self.assertEqual(self.say(n=30, bas=100), {'Acil': 11, 'Öncelikli': 15})   # 100 → 71 °C; sınır doldu, 4 İzle yazılmaz
        self.assertEqual(self.say(n=20, bas=77), {'Öncelikli': 3, 'İzle': 5}); self.assertGreaterEqual(self.sinir, 20)

    def test_isaretsiz_ayni(self):
        a = self.an(); self.assertEqual(([s['tmax'] for s in a['spots']], len(a['findings'])), ([74 - i for i in range(8)], 8))

    def test_kapatilan_yer_tutmaz(self):
        a = self.an(range(8)); self.assertEqual([f['tmax'] for f in a['findings']], [66, 65]); self.assertTrue(a['findings'][0]['eleman'].startswith('S9 ·'))   # öncekilerin S numarası değişmez
        a = self.an([1]); self.assertEqual([(f['eleman'].split(' ')[0], f['tmax']) for f in a['findings']], [('S1', 74), *((f'S{i}', 75 - i) for i in range(3, 10))])
        self.assertEqual([f['tmax'] for f in self.an(range(9))['findings']], [65])   # sonradan görünen nokta da kapatılabilir


class PanoOzeti(Tablolu):
    def cekim(self, no, pano, *sev, **k):
        s = {'group': 'G', 'section': 'B', 'panel': pano, 'title': '', 'stem': f'{no:04d}', 'med': 30, 'amb': 30, 'tmax': 50, 'suspect': False, 'notes': [],
                'findings': [dict(sev=v, eleman='S1 · eleman tanınamadı', no=None, tmax=t, dt=1, aciklama='gerekçe; ikinci') for v, t in sev], **k}
        return {**s, 'satirlar': s['findings']}

    def test_en_kotu_once(self):
        r = fr.panel_summary([self.cekim(0, 'P1', ('İzle', 61)), self.cekim(1, 'P2', ('Acil', 95), ('İzle', 60)), self.cekim(2, 'P1'), self.cekim(3, 'P0')])
        self.assertEqual([(x[2], x[4], dict(x[5]), x[6], x[7]) for x in r], [('P2', 1, {'Acil': 1, 'İzle': 1}, 95, 'p0001'), ('P1', 2, {'İzle': 1}, 61, 'p0000'), ('P0', 1, {}, None, 'p0003')])

    def test_yorum(self):
        Y = fr.pano_yorum
        self.assertEqual(Y([self.cekim(0, 'P', ('İzle', 61)), self.cekim(1, 'P', ('Acil', 95))]), ('Acil', 'Acil müdahale gerekli: bir sıcak nokta, gerekçe. Toplam 2 bulgu.'))
        self.assertEqual(Y([self.cekim(0, 'P')]), (None, 'Normal: eşik üstü ısınma yok (en sıcak nokta 50 °C, pano içi ≈30 °C).'))
        self.assertIn('havalandırma/fan', Y([self.cekim(0, 'P', amb=40)])[1]); self.assertNotIn('havalandırma', Y([self.cekim(0, 'P', amb=39.9)])[1])
        self.assertEqual(Y([self.cekim(0, 'P', ('Acil', 95), suspect=True)])[0], None)

    def test_sayfalama_cekim_kaybetmez(self):
        S = [self.cekim(i, 'P', *[('İzle', 60)] * (i * 3 % 14)) for i in range(11)]; sf = fr.sayfala(S)
        self.assertEqual([s['stem'] for x in sf for s in x], [s['stem'] for s in S]); self.assertLessEqual(max(map(len, sf)), 2); self.assertEqual(fr.sayfala([]), [])

    def test_izle_sayfayi_uzatmaz(self):
        C = self.cekim; iz = ('İzle', 60); on = ('Öncelikli', 80); yaz = lambda g, alan: [len(s['findings']) - len(x) for s, x in zip(g, fr.sigmayan_izle(g, alan))]  # noqa: E731
        self.assertEqual([len(x) for x in fr.sayfala([C(i, 'P', *[iz] * 24) for i in range(4)])], [2, 2])   # yalnız İzle: iki çekim yine aynı sayfada
        self.assertEqual([len(x) for x in fr.sayfala([C(i, 'P', *[on] * 12) for i in range(3)])], [1, 1, 1])   # Öncelikli yer açar
        tek = [C(0, 'P', *[iz] * 24)]; n = yaz(tek, fr.SAYFA_ILK)[0]; self.assertGreater(n, 15); self.assertLess(n, 24); self.assertEqual(yaz(tek, 400), [24])
        iki = [C(0, 'P', *[iz] * 9), C(1, 'P', on, *[iz] * 9)]; a, b = yaz(iki, fr.SAYFA); self.assertTrue(a and b > 1 and a + b < 19)   # kalan yer paylaşılır
        for g in (tek, iki):   # Acil/Öncelikli hiç gizlenmez, gizlenenler en ılık İzle'ler
            for s, x in zip(g, fr.sigmayan_izle(g, fr.SAYFA)):
                self.assertTrue(all(f['sev'] == 'İzle' for f in s['findings'] if id(f) in x)); self.assertEqual([id(f) in x for f in s['findings']], sorted(id(f) in x for f in s['findings']))
        tam = next(k for k in range(10, 40) if fr.shot_yuk(C(0, 'P', *[on] * k, iz)) > fr.SAYFA); self.assertEqual(yaz([C(0, 'P', *[on] * tam, *[iz] * 3)], fr.SAYFA), [tam])   # taşma kesin değilse İzle sayfa açmaz
        self.assertEqual(yaz([C(0, 'P', *[on] * (tam + 5), *[iz] * 3)], fr.SAYFA), [tam + 8])   # sayfa zaten taştıysa İzle de yazılır
        s = {**C(0, 'P', on), 'align': 'belirsiz'}; self.assertEqual(fr.shot_yuk({**s, 'notes': ['Fotoğraf termal görüntüyle hizalanamadı']}), fr.shot_yuk({**s, 'notes': []}))   # yazılmayan nota yer ayrılmaz
        self.assertGreater(fr.shot_yuk({**s, 'notes': ['Görünür fotoğraf karanlık']}), fr.shot_yuk({**s, 'notes': []}))


class TabloIslemleri(ortak.Gecici):
    def test_kullanici_degerleri_eklenir(self):
        V = ri.esik_yukle(); ri.ESIK_KULLANICI.write_text(json.dumps({'siniflar': {'mcb': {'mutlak': [1, 2, 3], 'kaynak': 'x'}, 'eski_tur': {'mutlak': [1, 2, 3]}}, 'ortam': {'acil': 50}, 'fark_dusur': False}), encoding='utf-8')
        E = ri.esik_yukle(); self.assertEqual((E['siniflar']['mcb']['mutlak'], E['ortam']['acil'], E['ortam']['izle'], E['fark_dusur']), ([1, 2, 3], 50, V['ortam']['izle'], False))
        self.assertNotIn('eski_tur', E['siniflar']); self.assertEqual((E['siniflar']['mcb']['kaynak'], E['siniflar']['fan']), (V['siniflar']['mcb']['kaynak'], V['siniflar']['fan']))
        ri.ESIK_KULLANICI.write_text('{bozuk', encoding='utf-8'); self.assertEqual(ri.esik_yukle(), V)

    def test_gecersiz_tablo_kaydedilmez(self):
        T = ri.esik_degerleri(ri.esik_yukle()); self.assertEqual(ae.esik_dogrula(T), (T, None))
        for deg in ([60, 60, 90], [90, 75, 60], [0, 5, 9], [5, 9, 1000], [5, 9], [5, 9, None], [5, 9, '20'], [True, 9, 20], [5, 9, float('nan')]):
            for yer in ('sinif', 'ortam', 'benzer'):
                X = copy.deepcopy(T)
                if yer == 'sinif':
                    X['siniflar']['mcb']['mutlak'] = deg
                elif len(deg) == 3:
                    X[yer] = dict(zip(ri.ESIK_SEVIYE, deg))
                else:
                    continue
                self.assertIsNone(ae.esik_dogrula(X)[0], (yer, deg)); self.assertTrue(ae.esik_dogrula(X)[1])
        for bozuk in ({}, None, {'siniflar': {}}, {**T, 'siniflar': {k: v for k, v in T['siniflar'].items() if k != 'mcb'}}):
            self.assertIsNone(ae.esik_dogrula(bozuk)[0], str(bozuk)[:40])

    def test_ortak_imza_ve_birlesim(self):
        Y = {'siniflar': {'a': {'mutlak': [1, 2, 3], 'ortam': True}, 'b': {'mutlak': [4, 5, 6], 'ortam': False}}, 'ortam': {'izle': 1, 'oncelikli': 2, 'acil': 3}, 'benzer': {'izle': 1, 'oncelikli': 2, 'acil': 3}, 'fark_dusur': True}
        O = copy.deepcopy(Y); O['siniflar']['a']['mutlak'] = [7, 8, 9]; del O['siniflar']['b']; O['siniflar']['yeni'] = Y['siniflar']['a']; O['fark_dusur'] = False
        B = oe.birlestir(Y, O); self.assertEqual((B['siniflar'], B['fark_dusur']), ({'a': O['siniflar']['a'], 'b': Y['siniflar']['b']}, False))
        Y2 = ri.esik_degerleri(ri.esik_yukle()); E2 = copy.deepcopy(Y2); E2['siniflar']['capacitor']['mutlak'] = [40, 45, 50]; del E2['siniflar']['capacitor_ucu']   # eski kayıt: uç satırı yok
        self.assertEqual(oe.birlestir(Y2, E2)['siniflar']['capacitor_ucu']['mutlak'], [40, 45, 50]); self.assertEqual(oe.birlestir(Y2, Y2), Y2)
        self.assertEqual([x[:2] for x in oe.farklar(Y, O)], [('siniflar', 'a'), ('fark_dusur', '')]); self.assertEqual(oe.imza(Y), '03e1e40a8209'); self.assertEqual(oe.imza(dict(reversed(Y.items()))), oe.imza(Y))


if __name__ == '__main__':
    unittest.main()
