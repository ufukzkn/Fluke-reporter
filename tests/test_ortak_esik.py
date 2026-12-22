"""Eşiklerin bilgisayarlar arasında karşılaştırılması ve pano seçiminde saat farkı."""
import copy
import hashlib
import json
import pathlib
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import ortak_esik as oe  # noqa: E402
import pano_secim as ps  # noqa: E402
import rapor_index as ri  # noqa: E402
import toplu_rapor as tr  # noqa: E402


class Esik(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); k = pathlib.Path(t.name)
        self.sis = k / 'RAPORLAR' / '_sistem'; self.sis.parent.mkdir()
        p = mock.patch.object(ri, 'ESIK_KULLANICI', k / 'esik_kullanici.json'); p.start(); self.addCleanup(p.stop)

    def test_ortak_yoksa(self):
        self.assertEqual(oe.durum(self.sis), {'fark': []}); self.assertFalse((self.sis / 'esikler.json').exists())   # varsayılan değerler paylaşılmaz
        Y = oe.yerel(); Y['siniflar']['capacitor']['mutlak'] = [50, 60, 70]; ri.ESIK_KULLANICI.write_text(json.dumps(Y), encoding='utf-8')
        oe.durum(self.sis); self.assertEqual(oe.oku(self.sis)['degerler'], Y); self.assertEqual(oe.durum(self.sis)['fark'], [])

    def test_yalniz_farkli_satirlar(self):
        O = copy.deepcopy(oe.yerel()); O['siniflar']['fan']['mutlak'] = [1, 2, 3]; O['ortam']['acil'] = 99; O['siniflar'].pop('plc')
        oe.yaz(self.sis, O); d = oe.durum(self.sis)
        self.assertEqual([(f['bolum'], f['tur']) for f in d['fark']], [('siniflar', 'fan'), ('ortam', '')])
        self.assertFalse(ri.ESIK_KULLANICI.exists())   # sormadan değiştirmez

    def test_bozuk_ve_ulasilamayan(self):
        self.sis.mkdir(); (self.sis / 'esikler.json').write_text('{', encoding='utf-8')
        self.assertRaises(ValueError, oe.oku, self.sis); self.assertRaises(OSError, oe.oku, self.sis / 'x' / 'y')


class Saat(unittest.TestCase):
    def test_saati_ileri_bilgisayar_yeniyi_ezmez(self):
        with tempfile.TemporaryDirectory() as t:
            k = pathlib.Path(t); sis = k / 'R' / '_sistem'; sis.parent.mkdir(); ger = time.time
            def pc(ad, kayma, kod):
                (k / ad).mkdir(exist_ok=True); saat = lambda: ger() + kayma
                with mock.patch.object(ps, 'YEREL', k / ad / 's.json'), mock.patch.object(ps, '_BELLEK', [None, {}]), mock.patch.object(ps, '_SAAT', [0.0]), \
                        mock.patch.object(ps, '_pc', lambda: ad), mock.patch.object(tr, '_SAAT', {}), mock.patch.object(ps.time, 'time', saat):
                    if kod:
                        ps.ekle([('s1', 'a/b.IS2')], kod, kod)
                    ps.esitle(sis); return ps.etkin()['s1']['kod']
            pc('ileri', 600, 'ESKI'); time.sleep(.05)
            self.assertEqual(pc('dogru', 0, 'YENI'), 'YENI'); self.assertEqual(pc('ileri', 600, None), 'YENI')


class Tarama173(unittest.TestCase):
    """1.7.3 hata taramasında bulunanlar."""

    def test_yeniden_goruntu_yoksa_rapora_dokunmaz(self):
        import fluke_rapor as fr
        with tempfile.TemporaryDirectory() as t:
            out = pathlib.Path(t); ham = json.dumps({'kaynaklar': ['a/b.IS2'], 'meta': {'kok': t}}); (out / 'rapor.json').write_text(ham, encoding='utf-8')
            idx = mock.Mock(); idx.q.return_value = [{'sha': 'ff' * 32, 'yol': 'a/b.IS2'}]
            with mock.patch.object(fr, 'Index', return_value=idx), mock.patch.object(fr, 'build') as b, mock.patch.object(fr, 'cache_dir', return_value=out / 'yok'):
                self.assertRaises(SystemExit, fr.rerender, t); b.assert_not_called()
                with mock.patch.object(fr, 'gorsel_tamamla') as g:
                    fr.rerender(t); g.assert_called_once(); b.assert_called_once()
            self.assertEqual((out / 'rapor.json').read_text(encoding='utf-8'), ham)

    def _arsiv(self, k):
        from openpyxl import Workbook
        d = k / '01-PANO LİSTELERİ'; d.mkdir(parents=True)
        for ad, kod in (('Ü2 PANO KODLARI', 'Ü2-07001'), ('Ü4 PANO KODLARI', 'OCT-07001')):
            w = Workbook(); w.active.append(['PANO ADI', 'PANO KISA KOD']); w.active.append(['PRES', kod]); w.save(d / f'{ad}.xlsx')
        return d

    def test_liste_onbellegi(self):
        import shutil
        import termal_pilot as tp
        with tempfile.TemporaryDirectory() as t:
            k = pathlib.Path(t); d = self._arsiv(k / 'asil'); o = k / 'o.json'; shutil.copytree(k / 'asil', k / 'kopya', copy_function=shutil.copy2)
            tam = tp.load_catalogues(k / 'asil', [], onbellek=o); self.assertEqual(len(tam), 2)
            x = json.loads(o.read_text(encoding='utf-8')); x.pop('surum'); x['books'].popitem(); o.write_text(json.dumps(x), encoding='utf-8')
            self.assertEqual(len(tp.load_catalogues(k / 'asil', [], onbellek=o)), 2)   # eski sürümün eksik kaydı bir kez yeniden okunur
            tp.load_catalogues(k / 'kopya', [], onbellek=o); (d / 'Ü4 PANO KODLARI.xlsx').write_bytes(b'bozuk')
            self.assertEqual(len(tp.load_catalogues(k / 'asil', [], onbellek=o)), 2)   # son yazan yerel kopyaydı; yedek yine kullanılır

    def test_liste_okunamadan_uretilen_rapor_eski(self):
        with mock.patch.object(ps, 'kapsam', return_value={'liste': 'x', 'secim': ''}):
            self.assertFalse(ri._adlar_ayni({'liste': '', 'secim': ''}, 'k', [])); self.assertTrue(ri._adlar_ayni({}, 'k', [])); self.assertTrue(ri._adlar_ayni({'liste': 'x'}, 'k', []))
        self.assertEqual(tr.ad_degisen({'im': {'liste': ''}}, {'liste': 'x', 'secim': ''}), ['liste']); self.assertEqual(tr.ad_degisen({'im': {}}, {'liste': 'x', 'secim': ''}), [])


    def test_yeni_tur_silinmez(self):
        with tempfile.TemporaryDirectory() as t:
            sis = pathlib.Path(t) / 'R' / '_sistem'; sis.mkdir(parents=True); V = oe.yerel(); Y = json.loads(json.dumps(V)); Y['siniflar']['yeni_tur'] = {'mutlak': [1, 2, 3], 'ortam': False}
            oe.yaz(sis, Y); oe.yaz(sis, V); self.assertEqual(oe.oku(sis)['degerler']['siniflar']['yeni_tur']['mutlak'], [1, 2, 3])

    def test_acik_excel_gecici_dosyasi(self):
        import termal_pilot as tp
        with tempfile.TemporaryDirectory() as t:
            d = self._arsiv(pathlib.Path(t)); (d / '~$Ü2 PANO KODLARI.xlsx').write_bytes(b'x'); s = []
            self.assertEqual(len(tp.load_catalogues(pathlib.Path(t), s, onbellek=pathlib.Path(t) / 'o.json')), 2)
            self.assertFalse([x for x in s if x['durum'] == tp.LISTE_OKUNAMADI]); self.assertTrue((pathlib.Path(t) / 'o.json').exists())

    def test_ortak_islevler(self):
        self.assertEqual(tr.birim_ozeti('05-ÜRETİM 3\\a'), hashlib.sha1('05-ÜRETİM 3/a'.encode('utf-8')).hexdigest()[:12])   # eski kayıtlarla aynı ad
        with tempfile.TemporaryDirectory() as t:
            f = pathlib.Path(t) / 'a.json'; self.assertIsNone(ri.json_oku(f)); f.write_text('{"yar', encoding='utf-8'); self.assertIsNone(ri.json_oku(f))
            with mock.patch.object(ri, 'rapor_dosya', return_value=pathlib.Path(t) / 'r.pdf'):
                o = pathlib.Path(t); self.assertFalse(ri.parca_eksik(o, 1)); (o / 'r.pdf').write_bytes(b'0' * 1_100_000); self.assertTrue(ri.parca_eksik(o, 1))
                (o / 'p1.pdf').write_bytes(b'0'); (o / ri.PARCA_ISARET).write_text('{"max_mb": 1, "dosyalar": ["p1.pdf"]}', encoding='utf-8')
                self.assertFalse(ri.parca_eksik(o, 1)); self.assertTrue(ri.parca_eksik(o, .5)); self.assertFalse(ri.parca_eksik(o, 0)); (o / ri.PARCA_ISARET).write_text('{"max_mb": 1, "bolunemez": true}', encoding='utf-8'); self.assertFalse(ri.parca_eksik(o, 1)); self.assertTrue(ri.parca_eksik(o, .5))


if __name__ == '__main__':
    unittest.main()
