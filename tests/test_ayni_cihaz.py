"""Aynı cihaz iki çekimde de uyarı veriyorsa bir kez sayılır; emin olunamayan her durumda ayrı sayılır."""
import pathlib
import unittest
from collections import Counter
from unittest import mock

import cv2
import numpy as np

import ortak
import ayni_cihaz as ac
import fluke_rapor as fr
import rapor_index as ri


def sahne():   # rastgele ama sabit desenli "pano"
    r = np.random.RandomState(3); im = np.full((1100, 1500, 3), 90, np.uint8)
    for _ in range(420):
        x, y, a, b = r.randint(0, 1440), r.randint(0, 1040), r.randint(8, 60), r.randint(8, 60)
        cv2.rectangle(im, (x, y), (x + a, y + b), r.randint(0, 255, 3).tolist(), -1)
    return im


class AyniCihaz(ortak.Gecici):
    def setUp(self):
        super().setUp(); self.s = sahne(); self.n = 0

    def cekim(self, dx, dy, bulgu, dets=((300, 300, 400, 420), (500, 300, 600, 420)), dk=0, im=None, W=1280, H=960):
        """Sahnenin (dx, dy) kaydırılmış fotoğrafı; dets sahne koordinatında."""
        import zipfile
        self.n += 1; f = self.t / f'IR_{self.n}.IS2'; g = (self.s if im is None else im)[dy:dy + H, dx:dx + W]
        with zipfile.ZipFile(f, 'w') as z:
            z.writestr('Images/Main/a.jpg', cv2.imencode('.jpg', g)[1].tobytes())
        return {'sha': f'{self.n:02d}' * 32, 'yol': f, 'tarih': f'2026-06-10 10:{dk:02d}:00', 'W': W, 'H': H,
                'dets': [('contactor', [a - dx, b - dy, c - dx, d - dy]) for a, b, c, d in dets], 'bulgu': bulgu}

    def test_en_agir_sayilir_ve_onbellek(self):
        a = self.cekim(0, 0, {1: ('İzle', 70), 2: ('Öncelikli', 80)}); b = self.cekim(90, 60, {1: ('Acil', 95), 2: ('Öncelikli', 78)}, dk=1)
        A, B = a['sha'], b['sha']; bek = {(A, 1): (B, 1), (B, 2): (A, 2)}; self.assertEqual(ac.pano_tekrar([a, b]), bek)
        for x in (a, b):
            x['yol'].unlink()
        self.assertEqual(ac.pano_tekrar([b, a]), bek)   # ikinci kez: fotoğraf okunmaz, sıra sonucu değiştirmez

    def test_emin_degilse_ayri(self):
        a = self.cekim(0, 0, {1: ('İzle', 70)}); K = lambda **k: self.cekim(90, 60, k.pop('b', {1: ('İzle', 70)}), **k)  # noqa: E731
        self.assertEqual(ac.pano_tekrar([a, K(dk=11)]), {})   # arası uzun
        self.assertEqual(ac.pano_tekrar([a, K(b={2: ('İzle', 70)})]), {})   # yanındaki cihaz
        self.assertEqual(ac.pano_tekrar([a, K(im=np.full((1100, 1500, 3), 90, np.uint8))]), {})   # fotoğraflar oturmuyor
        self.assertEqual(ac.pano_tekrar([a, K(dets=((90, 300, 400, 420), (500, 300, 600, 420)))]), {})   # kareden taşan
        x = K(); x['dets'][0] = ('fuse', x['dets'][0][1]); self.assertEqual(ac.pano_tekrar([a, x]), {})   # başka tür
        x = K(); x['yol'].unlink(); self.assertEqual(ac.pano_tekrar([a, x]), {}); self.assertEqual(len(ac.pano_tekrar([a, K()])), 1)

    def test_uc_cekim_tek_sayilir(self):
        L = [self.cekim(40 * i, 30 * i, {1: ('İzle', 70 + i)}, dk=i) for i in range(3)]; t = ac.pano_tekrar(L)
        self.assertEqual(t, {(L[0]['sha'], 1): (L[2]['sha'], 1), (L[1]['sha'], 1): (L[2]['sha'], 1)})

    def test_rapor_ve_indeks_ayni_sayar(self):
        a = self.cekim(0, 0, {1: ('Acil', 95)}); b = self.cekim(90, 60, {1: ('Acil', 97)}, dk=1); shots, AN = [], []; idx = ri.Index(); self.addCleanup(idx.db.close)
        for c in (a, b):
            dets = [{'cls': t, 'ad': 'Kontaktör', 'xyxy': k, 'ir': [0, 0, 9, 9]} for t, k in c['dets']]; an = {'align': 'kabul', 'W': 1280, 'H': 960, 'dets': dets}
            f = {'no': 1, 'sev': 'Acil', 'tmax': c['bulgu'][1][1], 'dt': 40, 'eleman': 'Kontaktör #1', 'aciklama': 'x'}; AN.append(an)
            shots.append({'sha': c['sha'], 'group': 'G', 'section': 'A', 'panel': 'P', 'title': '', 'source': c['yol'].name, 'file': c['yol'].name, 'date': c['tarih'], 'findings': [f], 'satirlar': [f]})
            ri.yaz_atomik((ri.cache_dir(c['sha']).mkdir(parents=True), ri.cache_dir(c['sha']) / 'analiz.json')[1], ri.json.dumps(an))
            with idx.db.islem():
                idx.db.execute("INSERT INTO dosya(yol, sha, grup, alan, pano, tarih) VALUES(?,?,'G','A','P',?)", (c['yol'].name, c['sha'], c['tarih']))
            idx.put_measurements(c['sha'], [(1, 'contactor', 'Kontaktör', f['tmax'], 40, 'Acil', 'x')])
        fr.tekrar_isle(shots, AN, self.t); self.assertEqual(Counter(f['sev'] for _, f in fr.sayilan(shots)), {'Acil': 1})
        self.assertIn('IR_2 çekiminde sayıldı', shots[0]['satirlar'][0]['aciklama']); self.assertIn('IR_1 çekiminde de var', shots[1]['satirlar'][0]['aciklama'])
        self.assertEqual(ac.tazele(idx, self.t), 1); self.assertEqual(ac.tazele(idx, self.t, [b['sha']]), 1)
        r, = idx.q('SELECT * FROM tekrar'); self.assertEqual((r['sha'], r['ana_sha']), (a['sha'], b['sha']))
        idx.put_measurements(b['sha'], []); self.assertEqual(ac.tazele(idx, self.t, [a['sha']]), 0); self.assertEqual(idx.q('SELECT * FROM tekrar'), [])

    def test_elle_eklenen_cihaz_da_bir_kez(self):   # eklenen cihaz analiz dosyasında yoktu: o çekim programın sayımında hiç eşlenmiyordu
        a = self.cekim(0, 0, {1: ('Acil', 95)}); b = self.cekim(90, 60, {1: ('Acil', 97), 3: ('İzle', 60)}, dk=1); idx = ri.Index(); self.addCleanup(idx.db.close)
        for c in (a, b):
            an = {'align': 'belirsiz', 'W': 1280, 'H': 960, 'amb': 25, 'peaks': [], 'dets': [{'cls': t, 'ad': 'Kontaktör', 'xyxy': k} for t, k in c['dets']]}
            ri.cache_dir(c['sha']).mkdir(parents=True); ri.yaz_atomik(ri.cache_dir(c['sha']) / 'analiz.json', ri.json.dumps(an))
            with idx.db.islem():
                idx.db.execute("INSERT INTO dosya(yol, sha, grup, alan, pano, tarih) VALUES(?,?,'G','A','P',?)", (c['yol'].name, c['sha'], c['tarih']))
            idx.put_measurements(c['sha'], [(n, 'contactor', 'Kontaktör', d, 40, s, 'x') for n, (s, d) in c['bulgu'].items()])
        self.assertEqual(ac.tazele(idx, self.t), 0)   # 3 numara hiçbir yerde yok: emin olunamaz, ayrı sayılır
        with idx.db.islem():
            idx.db.execute("INSERT INTO notlar(sha, etiket, metin, olusma) VALUES(?, 'Eksik eleman', 'kutu [700, 500, 800, 600] · tür: Kontaktör (contactor)', 'x')", (b['sha'],))
        with mock.patch.object(fr.is2_temp, 'temperature', return_value=(np.full((576, 768), 30.), None)):
            self.assertEqual(ac.tazele(idx, self.t), 1)
        r, = idx.q('SELECT * FROM tekrar'); self.assertEqual((r['sha'], r['no'], r['ana_sha'], r['ana_no']), (a['sha'], 1, b['sha'], 1))


if __name__ == '__main__':
    unittest.main()
