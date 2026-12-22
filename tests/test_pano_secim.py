"""pano_secim / ortak_kayit: seçimlerin ve analizlerin iki bilgisayar arasında paylaşımı. Çalıştırma: python -X utf8 tests/test_pano_secim.py"""
import os
import json
import subprocess
import sys
import tempfile
import time
import unittest
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ortak_kayit as ok  # noqa: E402
import pano_secim as ps  # noqa: E402
import rapor_index as ri  # noqa: E402
import termal_pilot as tp  # noqa: E402

B = {tp.CATALOGUES['04']: defaultdict(set, {'U212001': {'ROBOT', 'TOZ'}, 'U212010': {'BANT'}})}


class Test(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.d = Path(self._t.name); self.sis = self.d / 'R' / '_sistem'; (self.d / 'R').mkdir()
        self._eski = (ps.YEREL, ps._pc, ri.OUT, ri.CACHE); self.idx = {}

    def tearDown(self):
        ps.YEREL, ps._pc, ri.OUT, ri.CACHE = self._eski
        for i in self.idx.values():
            i.db.close()
        self._t.cleanup()

    def pc(self, ad):   # bundan sonraki çağrılar bu bilgisayarda
        o = self.d / ad; o.mkdir(exist_ok=True); ps.YEREL = o / 's.json'; ps._pc = lambda: ad; ps._BELLEK[0] = None; ri.OUT = o; ri.CACHE = o / 'onbellek'
        if ad not in self.idx:
            self.idx[ad] = ri.Index(o / 'i.sqlite')
        return self.idx[ad]

    def test_secim_iki_bilgisayar(self):
        self.pc('A'); ps.ekle([('s1', 'a/x.IS2')], 'Ü2-12001', 'TOZ'); ps.esitle(self.sis)
        self.pc('B'); self.assertTrue(ps.esitle(self.sis)); self.assertEqual(ps.etkin()['s1']['ad'], 'TOZ'); self.assertFalse(ps.esitle(self.sis))
        ps.ekle([('s1', 'a/x.IS2')], 'Ü2-12001', 'ROBOT'); ps.esitle(self.sis)
        self.pc('A'); self.assertTrue(ps.esitle(self.sis)); self.assertEqual(ps.etkin()['s1']['ad'], 'ROBOT')
        ps.ekle([('s1', 'a/x.IS2')], '', ''); ps.esitle(self.sis); self.pc('B'); ps.esitle(self.sis); self.assertEqual(ps.etkin(), {})

    def test_ag_yokken_bekler(self):
        self.pc('A'); ps.ekle([('s1', 'a/x.IS2')], 'Ü2-12001', 'TOZ')
        with self.assertRaises(OSError):
            ps.esitle(self.d / 'yok' / '_sistem')
        ps.esitle(self.sis); self.pc('B'); ps.esitle(self.sis); self.assertIn('s1', ps.etkin())

    def test_yarim_satir(self):
        self.pc('A'); d = self.sis / 'pano_secimleri'; d.mkdir(parents=True); (d / 'A.jsonl').write_text('{"sha": "s0", "ko', encoding='utf-8')
        ps.ekle([('s1', 'y')], 'Ü2-12001', 'TOZ'); ps.esitle(self.sis); self.pc('B'); ps.esitle(self.sis); self.assertEqual(set(ps.etkin()), {'s1'})

    def test_adlandir(self):
        a = ps.adlandir('04', 'Ü2-12001', 'Ü2-12001', B, notu='EXIF çekim zamanı yok; Excel adayları / ROBOT | TOZ')
        self.assertEqual((a['pano'], a['ad'], a['eslesme']), ('Ü2-12001', 'ROBOT ya da TOZ', 'Birden fazla pano adı')); self.assertTrue(a['okuma_notu'].startswith('EXIF'))
        n = a['okuma_notu']
        for _ in range(3):   # not her taramada çoğalmamalı
            n = ps.adlandir('04', 'Ü2-12001', 'Ü2-12001', B, notu=n)['okuma_notu']
        self.assertEqual(n, a['okuma_notu'])
        s = ps.adlandir('04', 'Ü2-12001', 'Ü2-12001', B, {'kod': 'Ü2-12001', 'ad': 'TOZ'}, n); self.assertEqual((s['ad'], s['okuma_notu']), ('TOZ', 'EXIF çekim zamanı yok'))
        q = ps.adlandir('04', 'https%3A%2F%2Fdrive.google.com%2Fx', 'https://drive.google.com/x', B); self.assertNotIn('%', q['pano']); self.assertIn('pano kodu değil', q['okuma_notu'])
        self.assertEqual(ps.adlandir('04', 'https%3A%2F%2Fx', '', B, {'kod': 'Ü2-12010', 'ad': 'BANT'})['pano'], 'Ü2-12010')
        f = ps.adlandir('04', 'Ü2-12010', 'Ü2-12001', B); self.assertEqual(f['ad'], ''); self.assertIn('aynı değil', f['okuma_notu'])

    def test_tahmin(self):
        L = {'OCT15007': '', 'OCT15008': '', 'OCT15009': '', 'U309002': '', 'U309009': '', 'U310001': ''}
        self.assertEqual(ps.tahmin('OCT-15007', 'OCT-15009', L, {'OCT15007', 'OCT15009'}), [('OCT15008', True)])
        self.assertEqual([t for t, g in ps.tahmin('U3-09014', 'U3-10001', L, {'U310001'})], ['U309009', 'U309002'])
        self.assertEqual(ps.tahmin(None, None, L, set()), [])

    def test_ortak_kayit(self):
        sha = 'a' * 64; key = 'z9|M'; an = {'surum': 'z9', 'align': 'kabul', 'dets': [], 'suspect': False, 'tmin': 1, 'tmax': 2, 'notes': []}
        A = self.pc('A'); A.put_file('g/p/1.IS2', 10, 1000.0, {'digest': sha, 'group': 'G', 'section': '—', 'panel': 'P', 'title': '', 'date': '', 'asset': '', 'match': '', 'note': ''})
        self.assertTrue(ok.paylas(A, self.sis, 'A', ['g/p/1.IS2'])); self.assertFalse(ok.paylas(A, self.sis, 'A', ['g/p/1.IS2']))
        d = self.sis / 'analiz_ortak' / 'k1'; d.mkdir(parents=True); (d / '_anahtar.txt').write_text(key); (d / f'{sha}.json').write_text(json.dumps(an))
        C = self.pc('B'); self.assertEqual(ok.dosyalari_al(C, self.sis, 'B', {'g/p/1.IS2': (11, 1000.0)}), 0)   # boyut farklı: alınmaz
        self.assertEqual(ok.dosyalari_al(C, self.sis, 'B', {'g/p/1.IS2': (10, 1001.0), 'g/p/2.IS2': (5, 1.0)}), 1)
        self.assertEqual(ok.analizleri_al(C, self.sis, 'baska', [sha], lambda s, a: []), 0)
        self.assertEqual(ok.analizleri_al(C, self.sis, 'z9', [sha], lambda s, a: [(1, 'mcb', 'MCB', 50, 10, 'İzle', 'x')]), 1)
        self.assertEqual(len(C.q('SELECT * FROM olcum')), 1); self.assertEqual(C.load_analysis(sha)['align'], 'kabul')
        self.assertEqual(ok.analizleri_al(C, self.sis, 'z9', [sha], lambda s, a: []), 0)

    def test_eszamanli_surec(self):   # rapor süreci eşitlerken arayüzde yapılan seçim kaybolmamalı
        self.pc('B'); ps.ekle([('uzak', 'b/x.IS2')], 'Ü2-12010', 'BANT'); ps.esitle(self.sis)
        self.pc('A'); eski = Path.read_text

        def yavas(p, *a, **k):
            if p.suffix == '.jsonl' and not getattr(self, 'oldu', 0):
                self.oldu = 1; ps.ekle([('yeni', 'a/y.IS2')], 'Ü2-12001', 'TOZ')   # tam ağ okunurken
            return eski(p, *a, **k)
        Path.read_text = yavas
        try:
            ps.esitle(self.sis)
        finally:
            Path.read_text = eski
        self.assertEqual(set(ps.etkin()), {'uzak', 'yeni'}); self.assertTrue(ps._hepsi()['yeni'].get('bekler'))
        kod = f"import sys; sys.path.insert(0, {str(Path(ps.__file__).parent)!r}); import pathlib, pano_secim as p; p.YEREL = pathlib.Path({str(ps.YEREL)!r})\nfor i in range(40): p.ekle([(sys.argv[1] + str(i), 'y')], 'K', 'A')"
        P = [subprocess.Popen([sys.executable, '-X', 'utf8', '-c', kod, x]) for x in 'pq']; self.assertEqual([p.wait(60) for p in P], [0, 0])
        ps._BELLEK[0] = None; self.assertEqual(len(ps.etkin()), 82)

    def test_saati_yanlis_bilgisayar(self):   # ilk seçim, ortak klasörün saati ölçülmeden yapılıyor
        import toplu_rapor
        z = [1_000_000.0]; fark = [0]; eski = time.time, toplu_rapor.simdi, ps._SAAT[0]
        time.time = lambda: z[0] + fark[0]; toplu_rapor.simdi = lambda *a: z[0]

        def sec(pc, f, ad, gonder=True):
            fark[0] = f; ps._SAAT[0] = 0.0; self.pc(pc); z[0] += 60; ps.ekle([('s', 'y')], 'K', ad)
            if gonder:
                ps.esitle(self.sis)
            return ps.etkin()['s']['ad']
        try:
            for f in (10800, -10800):
                self.assertEqual(sec('A', f, 'bir'), 'bir'); self.assertEqual(sec('A', f, 'iki'), 'iki')   # kendi seçimi geri dönmez
                self.assertEqual(sec('B', 0, 'üç'), 'üç')   # sonradan seçen kazanır
                fark[0] = f; self.pc('A'); ps.esitle(self.sis); self.assertEqual(ps.etkin()['s']['ad'], 'üç')
                self.assertEqual(sec('A', f, 'dört', False), 'dört'); self.assertEqual(sec('A', f, 'beş'), 'beş'); self.assertEqual(sec('B', 0, 'altı'), 'altı')
            x = json.loads((self.sis / 'pano_secimleri' / 'A.jsonl').read_text(encoding='utf-8').splitlines()[-1])
            self.assertAlmostEqual(x['zaman'], z[0] - 60, delta=1); self.assertFalse(set(ps._YEREL_ALAN) & set(x))
        finally:
            time.time, toplu_rapor.simdi, ps._SAAT[0] = eski

    def test_okunamayan_bilgisayar(self):   # birinin dosyası açılamıyorsa ötekininki gelir, bekleyen bir kez gönderilir
        self.pc('B'); ps.ekle([('b', 'y')], 'Ü2-12010', 'BANT'); ps.esitle(self.sis); (self.sis / 'pano_secimleri' / 'C.jsonl').mkdir()
        self.pc('A'); ps.ekle([('a', 'y')], 'Ü2-12001', 'TOZ')
        for _ in range(3):
            ps.esitle(self.sis)
        self.assertEqual(set(ps.etkin()), {'a', 'b'}); self.assertEqual(len((self.sis / 'pano_secimleri' / 'A.jsonl').read_text(encoding='utf-8').splitlines()), 1)

    def test_bozuk_yerel(self):
        self.pc('A'); ps.YEREL.write_text('{yarim', encoding='utf-8'); ps._BELLEK[1] = {}
        self.assertEqual(ps.etkin(), {}); self.assertTrue(ps.YEREL.with_suffix('.bozuk').exists())

    def test_kilitli_excel(self):   # Excel o an okunamıyorsa son bilinen liste kullanılır, önbellek bozulmaz
        import openpyxl
        k = self.d / 'arsiv'; (k / '01-LISTE').mkdir(parents=True); f = k / '01-LISTE' / 'Ü2 Pano Kodları.xlsx'; on = self.d / 'on.json'
        self.assertEqual(tp.token(f.stem), tp.CATALOGUES['04'])

        def yaz(ad):
            w = openpyxl.Workbook(); w.active.append(['PANO ADI', 'PANO KISA KODU']); w.active.append([ad, 'Ü2-12010']); w.save(f)
        yaz('BANT'); oku = lambda **a: tp.load_catalogues(k, [], **(a or {'onbellek': on}))[tp.CATALOGUES['04']]['U212010']
        self.assertEqual(oku(), {'BANT'}); once = on.read_bytes()
        yaz('YENİ AD'); iyi = f.read_bytes(); f.write_bytes(b'yarim kayit')
        self.assertEqual(oku(), {'BANT'}); self.assertEqual(oku(yedek=on), {'BANT'}); self.assertEqual(on.read_bytes(), once)
        f.write_bytes(iyi); self.assertEqual(oku(), {'YENİ AD'})

    def test_kayit_yeniden_denenir(self):
        A = self.pc('A'); A.put_file('g/p/1.IS2', 10, 1000.0, {'digest': 'a' * 64, 'group': 'G', 'section': '—', 'panel': 'P', 'title': '', 'date': '', 'asset': '', 'match': '', 'note': ''}); ok.paylas(A, self.sis, 'A', ['g/p/1.IS2'])
        C = self.pc('B'); gercek = C.db

        class Kilitli:
            def __getattr__(s, k):
                if k == 'islem':
                    raise RuntimeError('database is locked')
                return getattr(gercek, k)
        C.db = Kilitli()
        try:
            with self.assertRaises(RuntimeError):
                ok.dosyalari_al(C, self.sis, 'B', {'g/p/1.IS2': (10, 1000.0)})
        finally:
            C.db = gercek
        self.assertEqual(ok.dosyalari_al(C, self.sis, 'B', {'g/p/1.IS2': (10, 1000.0)}), 1)

    def test_yarim_foto(self):
        import io
        import numpy as np
        from PIL import Image
        b = io.BytesIO(); Image.fromarray(np.random.default_rng(1).integers(0, 255, (480, 640, 3), dtype='uint8')).save(b, 'JPEG'); b = b.getvalue()
        self.assertEqual(tp.eksik_foto(b), 0); self.assertLess(tp.eksik_foto(b[:-20]), 2); self.assertAlmostEqual(tp.eksik_foto(b[:len(b) // 2]), 50, delta=6)



class Dosya(unittest.TestCase):
    def test_yaz_atomik(self):
        import rapor_index as ri, tempfile, pathlib
        with tempfile.TemporaryDirectory() as t:
            f = pathlib.Path(t) / 'a.json'
            ri.yaz_atomik(f, 'ğ1'); ri.yaz_atomik(f, b'2'); self.assertEqual(f.read_bytes(), b'2')
            with open(f, 'rb'):   # başkasında açık: eskisi kalır, geçici dosya kalmaz
                if os.name == 'nt':
                    with self.assertRaises(PermissionError):
                        ri.yaz_atomik(f, 'yeni', 2)
            self.assertEqual([x.name for x in pathlib.Path(t).iterdir()], ['a.json'])

    def test_onbellek_sil_analize_dokunmaz(self):
        import arayuz, rapor_index as ri, tempfile, pathlib
        from unittest import mock
        with tempfile.TemporaryDirectory() as t:
            d = pathlib.Path(t) / 'ab' / 'abc'; d.mkdir(parents=True)
            for n in ('v.jpg', 't.jpg', 'analiz.json', 'analiz_hizli.json'):
                (d / n).write_bytes(b'x' * 10)
            st = mock.Mock(); st._is_suruyor.return_value = False; st.secili = True; st.root = pathlib.Path(t)
            with mock.patch.object(ri, 'CACHE', pathlib.Path(t)), mock.patch.object(arayuz, 'yavas_kaydet'):
                r = arayuz.State.onbellek_sil(st); self.assertEqual(r['n'], 2)
                self.assertEqual(sorted(x.name for x in d.iterdir()), ['analiz.json', 'analiz_hizli.json'])
                st.root = pathlib.Path(t) / 'yok'; self.assertIn('hata', arayuz.State.onbellek_sil(st)); st._is_suruyor.return_value = True; self.assertIn('hata', arayuz.State.onbellek_sil(st))


if __name__ == '__main__':
    unittest.main()
