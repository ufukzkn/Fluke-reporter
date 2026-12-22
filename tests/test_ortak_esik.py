"""Eşiklerin bilgisayarlar arasında karşılaştırılması ve pano seçiminde saat farkı."""
import copy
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


if __name__ == '__main__':
    unittest.main()
