"""pano_secim / ortak_kayit: seçimlerin ve analizlerin iki bilgisayar arasında paylaşımı. Çalıştırma: python -X utf8 tests/test_pano_secim.py"""
import json
import sys
import tempfile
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


if __name__ == '__main__':
    unittest.main()
