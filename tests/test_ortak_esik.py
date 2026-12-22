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


if __name__ == '__main__':
    unittest.main()
