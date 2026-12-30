"""pano_klasorle: karar, çakışma ve kopyalama testleri (yapay dosyalarla). Çalıştırma: python -X utf8 tests/test_pano_klasorle.py"""
import json
import sys
import tempfile
import unittest
from unittest import mock
import zipfile
import zlib
from pathlib import Path
from urllib.parse import quote_plus

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pano_klasorle as pk  # noqa: E402


def liste(d):
    L = pk.Listeler.__new__(pk.Listeler); L.kok = Path(d); L.sorun = []
    L.kod = {'U209002': ('04', ['FIRIN PANO']), 'U209003': ('04', ['A', 'B']), 'OCT15001': ('06', ['ARITMA']), 'U1TR11ADP1': ('02', ['ANA']),
             'U180159': ('03', ['BANT']), 'U1180001': ('03', ['8 NOLU TOZEMME']), 'U1110020': ('03', ['8 NOLU DEĞİRMEN'])}
    return L


def is2(p, qr=None, ek=b'x'):
    p.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(p, 'w') as z:
        z.writestr('metadata.json', json.dumps({'assetInfo': {'assetID': qr}} if qr is not None else {})); z.writestr('veri', ek)
    return p


class Test(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory(); self.d = Path(self._t.name); self.k = self.d / 'kart'; self.h = self.d / 'cikti'
        self.L = liste(self.d); self.k.mkdir(); self.h.mkdir()

    def tearDown(self):
        self._t.cleanup()

    def plan(self, *kay, **k):
        return pk.planla(kay or [self.k], self.h, self.L, **k)

    def test_kod(self):
        for m in ('Ü2-09002', 'u2-09002', 'U2 09 002', 'Ü2-09002 fırın çıkış', quote_plus('Ü2-09002'), 'u2-09002+firin+cikis'):
            self.assertEqual(self.L.coz(m), ('U209002', None), m)
        self.assertEqual(self.L.coz('Ü2-09999'), (None, 'Ü2-09999'))
        for m in ('', 'https://drive.google.com/x', '{"EQUNR": "109617"}', 'Ü2-09002 / OCT-15001'):
            self.assertEqual(self.L.coz(m), (None, None), m)
        self.assertEqual([self.L.bolge(t) for t in ('U209002', 'U180159', 'U1180001', 'U1110020', 'U1TR11ADP1')], [9, 8, 18, None, 0])

    def test_klasor_adindaki_yil_kod_sayilmaz(self):
        for m in ('Ü2 2026', 'Ü1 2026 OCAK', 'Ü3-2026', 'OCT 2026'):
            self.assertEqual(self.L.coz(m), (None, None), m)
        self.assertIsNotNone(pk.KOD.search('U2-20261')); self.assertIsNotNone(pk.KOD.search('U2 15 001'))

    def test_bozuk_dosya_otekileri_durdurmaz(self):
        is2(self.k / 'IR_1.IS2', 'Ü2-09002'); (self.k / 'IR_2.IS2').write_bytes((self.k / 'IR_1.IS2').read_bytes())
        for h in (zlib.error('x'), EOFError(), NotImplementedError()):
            with mock.patch.object(pk.zipfile.ZipFile, 'read', side_effect=h):
                self.assertEqual(pk.qr_oku(self.k / 'IR_2.IS2'), ('', 'Dosya bozuk ya da yarım kopyalanmış'))

    def test_adlari_ayni_iki_klasor_birlesmez(self):
        for b in 'AB':
            is2(self.k / f'BÖLGE {b}' / 'PANO 1' / 'IR' / 'IR_1.IS2', '', b.encode())
        P = self.plan(); self.assertEqual([o['yer'].split('/', 1)[1] for o in P['oge']], ['kart/PANO 1/IR', 'kart/PANO 1/IR (2)']); pk.uygula(P, self.h)
        n = (self.h / pk.KARAR / 'NEDEN.txt').read_text(encoding='utf-8-sig'); self.assertTrue('BÖLGE A' in n and 'BÖLGE B' in n)

    def test_yerlestirirken_ag_koparsa_tasinanlar_geri_alinabilir(self):
        for j in range(4):
            is2(self.k / 'a' / f'IR_{j}.IS2', '', bytes([j]))
        pk.uygula(self.plan(), self.h); asil = Path.iterdir; say = [0]

        def kopuk(s):
            say[0] += s.name == 'Ü2-09002'
            if say[0] > 2:
                raise OSError(64, 'ağ yok')
            return asil(s)
        with mock.patch.object(Path, 'iterdir', kopuk):
            r = pk.yerlestir(pk.bekleyen([self.h], self.L), 'Ü2-09002', self.L)
        self.assertEqual((len(r['tasinan']), len(r['hata'])), (2, 2)); self.assertEqual(pk.geri_al(r['tasinan']), 2)

    def test_karar(self):
        K = lambda qr, *kl: pk.karar(self.L, qr, kl)[:2]
        self.assertEqual(K('U2-09002', '100IRFIR'), ('U209002', 'qr'))
        self.assertEqual(K('', 'IR', 'Ü2-09002'), ('U209002', 'klasor'))
        self.assertEqual(K('Ü2-09002', 'OCT-15001')[0], None)   # çelişki
        self.assertEqual(K('Ü2-09999', 'Ü2-09002')[0], None)    # QR'daki kod listede yok: klasöre güvenilmez
        self.assertEqual(K('', '100IRFIR')[0], None)

    def test_yer_ve_mevcut_klasor(self):
        for i, q in enumerate(('Ü2-09002', 'OCT-15001', 'U1-TR11ADP1', 'Ü1-110020')):
            is2(self.k / f'{i}.IS2', q)
        (self.h / '04-ÜRETIM 2' / '09- FIRINLAR' / 'U2-09002').mkdir(parents=True)
        self.assertEqual([o['yer'] for o in self.plan()['oge']], ['04-ÜRETIM 2/09- FIRINLAR/U2-09002', '06-ÜRETİM 4/15- ARITMA BÖLGESİ/OCT-15001',
                                                                 '02-ADP-KOMPANZASYON/U1-TR11ADP1', pk.KARAR + '/kart'])

    def test_kopya_cakisma_tekrar(self):
        a = is2(self.k / 'a' / 'IR_1.IS2', 'Ü2-09002', b'1'); is2(self.k / 'b' / 'IR_1.is2', 'Ü2-09002', b'2')
        (self.k / 'c').mkdir(); (self.k / 'c' / 'IR_9.IS2').write_bytes(a.read_bytes()); (self.k / 'c' / 'bozuk.IS2').write_bytes(b'yarim')
        once = {p: p.read_bytes() for p in self.k.rglob('*') if p.is_file()}
        P = self.plan(); r = pk.uygula(P, self.h); y = self.h / '04-ÜRETİM 2' / '9- FIRINLAR BÖLGESİ' / 'Ü2-09002'
        self.assertEqual((r['kopya'], r['hata']), (3, []))
        self.assertEqual(sorted(p.name for p in y.iterdir()), ['IR_1 (2).is2', 'IR_1.IS2'])
        self.assertIn('bozuk', (self.h / pk.KARAR / 'NEDEN.txt').read_text(encoding='utf-8-sig'))
        self.assertEqual(once, {p: p.read_bytes() for p in self.k.rglob('*') if p.is_file()})   # kaynak aynen duruyor
        self.assertEqual(sum(o['durum'] == 'kopya' for o in self.plan()['oge']), 0)              # ikinci çalıştırma yeni kopya üretmez

    def test_yarida_kalan_kopyanin_artigi_cekim_sayilmaz(self):
        """Kopyalama sürerken kapanan program 'X.IS2.yaziliyor' bırakır: içeriği tam olsa da çekim hedefte yok sayılır."""
        a = is2(self.k / 'IR_1.IS2', 'Ü2-09002'); y = self.h / self.plan()['oge'][0]['yer']; y.mkdir(parents=True); (y / 'IR_1.IS2.yaziliyor').write_bytes(a.read_bytes())
        P = self.plan(); self.assertEqual(P['oge'][0]['durum'], 'kopya'); self.assertEqual(pk.uygula(P, self.h)['kopya'], 1); self.assertEqual([p.name for p in y.iterdir()], ['IR_1.IS2'])

    def test_uzerine_yazmaz(self):
        is2(self.k / 'IR_1.IS2', 'Ü2-09002'); P = self.plan()
        h = self.h / P['oge'][0]['yer'] / 'IR_1.IS2'; h.parent.mkdir(parents=True); h.write_bytes(b'baskasi')
        r = pk.uygula(P, self.h)
        self.assertEqual((r['kopya'], len(r['hata']), h.read_bytes()), (0, 1, b'baskasi')); self.assertEqual(len(list(h.parent.iterdir())), 1)

    def test_secim(self):
        a = is2(self.k / 'IR_1.IS2', 'Ü2-09002'); is2(self.k / 'alt' / 'IR_2.IS2', 'Ü2-09002', b'2'); is2(self.k / 'cikti' / 'IR_3.IS2', 'Ü2-09002', b'3')
        n = lambda *k, **o: len(pk.planla(k, self.k / 'cikti', self.L, **o)['oge'])
        self.assertEqual((n(self.k), n(self.k, alt=False), n(a), n(a, self.k), n(a, self.k / 'alt')), (2, 1, 1, 2, 2))   # çıktı klasörü okunmaz

    def test_elle_ve_durdur(self):
        a = is2(self.k / 'IR_1.IS2', '')
        self.assertEqual(self.plan(elle={str(a): 'u2 09002'})['oge'][0]['kod'], 'U209002')
        self.assertIsNone(self.plan(elle={str(a): 'Ü9-1'})['oge'][0]['kod'])
        with self.assertRaises(pk.Iptal):
            self.plan(dur=lambda: True)
        r = pk.uygula(self.plan(), self.h, dur=lambda: True); self.assertEqual((r['kopya'], r['iptal']), (0, True))


    def kararsiz(self):
        is2(self.k / 'x' / 'IR_1.IS2', 'CODE_TYPE', b'1'); is2(self.k / 'x' / 'IR_2.IS2', 'CODE_TYPE', b'2'); is2(self.k / 'OCT-15001' / 'IR_3.IS2', 'Ü2-09002', b'3')
        pk.uygula(self.plan(), self.h)
        return pk.bekleyen([self.h], self.L)

    def test_bekleyen_yerlestir_geri(self):
        B = self.kararsiz(); self.assertEqual(len(B), 3); once = {Path(o['yol']).read_bytes() for o in B}
        self.assertEqual([o['oneri'] for o in B if o['ad'] == 'IR_3.IS2'], [['Ü2-09002', 'OCT-15001']])
        with self.assertRaises(ValueError):
            pk.yerlestir(B, 'Ü2-09999', self.L)
        with self.assertRaises(ValueError):
            pk.yerlestir(B, 'Ü1-110020', self.L)   # bölgesi belirsiz
        iki = [o for o in B if o['ad'] != 'IR_3.IS2']; r = pk.yerlestir(iki, 'u2-09002', self.L)
        self.assertEqual((len(r['tasinan']), r['kod'], r['hata']), (2, 'Ü2-09002', []))
        self.assertEqual([o['ad'] for o in pk.bekleyen([self.h], self.L)], ['IR_3.IS2'])
        s = (self.h / pk.KARAR / 'NEDEN.txt').read_text(encoding='utf-8-sig'); self.assertIn('IR_3', s); self.assertNotIn('IR_1', s)
        self.assertEqual(pk.geri_al(r['tasinan']), 2); B = pk.bekleyen([self.h], self.L)
        self.assertEqual({Path(o['yol']).read_bytes() for o in B}, once)
        pk.yerlestir(B, 'OCT-15001', self.L); self.assertFalse((self.h / pk.KARAR).exists())

    def test_yerlestir_cakisma(self):
        B = self.kararsiz(); y = self.h / '06-ÜRETİM 4' / '15- ARITMA BÖLGESİ' / 'OCT-15001'
        is2(y / 'IR_1.IS2', 'x', b'baska'); ayni = next(o for o in B if o['ad'] == 'IR_2.IS2'); (y / 'eski.IS2').write_bytes(Path(ayni['yol']).read_bytes())
        ilk = (y / 'IR_1.IS2').read_bytes(); r = pk.yerlestir([o for o in B if o['ad'] != 'IR_3.IS2'], 'OCT-15001', self.L)
        self.assertEqual(r['ayni'], ['IR_2.IS2']); self.assertTrue(Path(ayni['yol']).exists())
        self.assertEqual((y / 'IR_1.IS2').read_bytes(), ilk); self.assertTrue((y / 'IR_1 (2).IS2').exists())

    def test_yeniden_kopyada_icerik_okunmaz(self):
        is2(self.k / 'IR_1.IS2', 'Ü2-09002', b'1'); pk.uygula(self.plan(), self.h); eski = pk._ozet
        try:
            pk._ozet = lambda p: self.fail('dosya baştan okundu')
            self.assertEqual([o['durum'] for o in self.plan()['oge']], ['var'])
        finally:
            pk._ozet = eski

    def test_ag_kopmasi(self):
        is2(self.k / 'IR_1.IS2', 'Ü2-09002', b'1'); P = self.plan(); eski = pk.AG_BEKLE; pk.AG_BEKLE = 0
        self.k.rename(self.d / 'kopuk')   # kaynak kökü değil: yalnız dosya yok → o dosyanın hatası
        try:
            r = pk.uygula(P, self.h); self.assertEqual((r['kopya'], len(r['hata'])), (0, 1))
        finally:
            pk.AG_BEKLE = eski

    def test_deneme_iz_birakmaz(self):
        a = is2(self.k / 'IR_1.IS2', 'Ü2-09002', b'1'); r = pk.deneme(self.h, [str(a)])
        self.assertFalse([x for x in r if 'HATA' in x], r); self.assertEqual(list(self.h.iterdir()), []); self.assertTrue(a.exists())



class Liste175(unittest.TestCase):
    def _excel(self, d):
        from openpyxl import Workbook
        d.mkdir(parents=True, exist_ok=True)
        for ad, sayfa in (('Ü2 Pano Kodları', 'ÜRETİM 2'), ('Ü3 Pano Kodları', 'Ü3. PANOLARI')):
            w = Workbook(); s = w.active; s.title = sayfa; s.append(['PANO ADI', 'PANO KISA KODU', 'QR KOD'])
            s.append([' PRES  ANA', 'Ü2-07001']); s.append([None, 'Ü2-08153']); s.append([None, None]); s.append(['SON', 'Ü2-07 002'])
            if sayfa.startswith('Ü3'):
                w.create_sheet('Ü2 ESKİ').append(['PANO ADI', 'PANO KISA KOD'])
            w.save(d / f'{ad}.xlsx')

    def test_sayfa_gorunumu(self):
        import pano_liste
        with tempfile.TemporaryDirectory() as t:
            d = Path(t) / '01-PANO LİSTELERİ'; self._excel(d)
            R, diger = pano_liste.oku(d / 'Ü3 Pano Kodları.xlsx')
            self.assertEqual([(r['no'], r['ad'], r['kod'], r['qr']) for r in R], [(2, 'PRES ANA', 'Ü2-07001', None), (3, '', 'Ü2-08153', None), (5, 'SON', 'Ü2-07 002', None)])
            self.assertEqual(diger, 1); self.assertEqual(pano_liste.oku(d / 'Ü2 Pano Kodları.xlsx')[1], 0)

    def test_yarim_liste_kopyasi_tamamlanir(self):
        with tempfile.TemporaryDirectory() as t:
            k = Path(t) / 'arsiv'; h = Path(t) / 'hedef'; self._excel(k / '01-PANO LİSTELERİ'); h.mkdir()
            self.assertEqual(pk.liste_kopyala(h, k), 2); e = h / '01-PANO LİSTELERİ' / 'Ü2 Pano Kodları.xlsx'; e.unlink()
            self.assertEqual(pk.liste_kopyala(h, k), 1); self.assertTrue(e.exists()); self.assertEqual(pk.liste_kopyala(h, k), 0)


if __name__ == '__main__':
    unittest.main()
