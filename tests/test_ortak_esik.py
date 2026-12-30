"""Eşiklerin bilgisayarlar arasında karşılaştırılması ve pano seçiminde saat farkı."""
import copy
import hashlib
import json
import pathlib
import sys
import tempfile
import threading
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
        self.assertEqual(oe.durum(self.sis), {'durum': 'yok', 'fark': []}); self.assertFalse((self.sis / 'esikler.json').exists())   # varsayılan değerler paylaşılmaz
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


class Islem(Esik):
    """Eşikler sayfasının işleri: eşitleme, kendi eşiğiyle devam, özel tablolar (rapor üretilmez, ayar dosyasına dokunulmaz)."""
    def setUp(self):
        super().setUp()
        import arayuz_esik as ae
        self.ae = ae; self.ayar = {}; k = self.sis.parents[1]
        for h, ad, v in ((ae, 'ayar_oku', lambda: dict(self.ayar)), (ae, 'ayar_yaz', lambda **a: self.ayar.update(a)), (ae, 'olcum_tazele', mock.Mock()),
                         (ae, 'yavas_kaydet', mock.Mock()), (ri, 'ESIK_TABLOLAR', k / 'esik_tablolari.json')):
            p = mock.patch.object(h, ad, v); p.start(); self.addCleanup(p.stop)
        self.st = ae.EsikIslemleri(); self.st._sis = lambda: self.sis; self.st.refresh = mock.Mock(); self.st.idx = mock.Mock(); self.st.idx.q.return_value = []

    def _tablo(self, **tur):
        E = copy.deepcopy(ri.esik_yukle())
        for k, v in tur.items():
            E['siniflar'][k]['mutlak'] = v
        return E

    def test_iki_pencere_birbirini_ezmez(self):
        ilk = oe.imza(oe.yerel()); a, b = {**self._tablo(fan=[41, 51, 61]), '_yerel': ilk}, {**self._tablo(plc=[42, 52, 62]), '_yerel': ilk}
        self.assertNotIn('hata', self.st.esik_kaydet(a)); self.assertIn('başka bir pencerede', self.st.esik_kaydet(b)['hata']); self.assertEqual(oe.yerel()['siniflar']['fan']['mutlak'], [41, 51, 61])

    def test_geri_alinan_esik_uyarisi_kapanir(self):
        k = self.sis.parents[1]; f = k / 'R' / 'rapor.json'; f.parent.mkdir(); p = mock.patch.object(self.ae, 'OUT', k); p.start(); self.addCleanup(p.stop); self.st.idx.q.return_value = [{'ad': 'R'}]; self.ayar['esik_degisti'] = {'zaman': time.time() + 60}
        B = lambda **m: (f.write_text(json.dumps({'meta': m}), encoding='utf-8'), self.st._rapor_esik.clear(), self.st.esik_bekleyen()['rapor'])[-1]  # noqa: E731
        self.assertEqual((B(esik=ri.esik_ozeti()), B(esik='baska'), B()), (0, 1, 1))   # eşiği yazmayan eski rapor: zamanına bakılır

    def test_yalniz_bu_bilgisayar_ortaga_yazmaz(self):
        r = self.st.esik_kaydet({**self._tablo(fan=[41, 51, 61]), '_kendi': True}); self.assertNotIn('hata', r)
        self.assertEqual(oe.yerel()['siniflar']['fan']['mutlak'], [41, 51, 61]); self.assertEqual(self.st.esik_durum()['durum'], 'yok')
        self.assertFalse((self.sis / 'esikler.json').exists()); self.assertTrue(self.ayar['esik_kendi'])

    def test_kendi_esigi_ortagi_ezmez_sonra_esitlenir(self):
        O = oe.yerel(); O['siniflar']['fan']['mutlak'] = [40, 50, 60]; oe.yaz(self.sis, O)
        self.assertTrue(self.st.esik_kaydet(self._tablo(plc=[42, 52, 62])).get('ortak_farkli'))
        self.st.esik_kaydet({**self._tablo(plc=[42, 52, 62]), '_kendi': True}); d = self.st.esik_durum()
        self.assertEqual((d['durum'], d['kendi'], len(d['fark'])), ('farkli', True, 2)); self.assertEqual(oe.oku(self.sis)['degerler'], O)
        self.assertIn('hata', self.st.esik_esitle('al', 'eski-imza')); self.assertIn('hata', self.st.esik_esitle('gonder', 'eski-imza'))
        self.st.esik_esitle('al', d['imza']); self.assertEqual(oe.yerel(), O); self.assertEqual(self.st.esik_durum()['durum'], 'esit'); self.assertFalse(self.ayar['esik_kendi'])
        self.st.esik_tablo('uygula', self.ae.ONCEKI); self.assertEqual(oe.yerel()['siniflar']['plc']['mutlak'], [42, 52, 62])   # önceki değerler geri gelir
        self.assertTrue(self.ayar['esik_kendi']); self.assertEqual(oe.oku(self.sis)['degerler'], O)
        self.st.esik_esitle('gonder', d['imza']); self.assertEqual(oe.oku(self.sis)['degerler'], oe.yerel()); self.assertEqual(self.st.esik_durum()['durum'], 'esit')

    def test_paylasim_raporlardan_once(self):   # raporlar yenilenirken başka bilgisayarın yazdığı değer ezilmesin (22.12.2026)
        B = copy.deepcopy(oe.yerel()); B['siniflar']['fan']['mutlak'] = [55, 60, 65]; A = self._tablo(fan=[43, 53, 63])
        self.st.refresh = lambda: oe.yaz(self.sis, B)   # yenileme sürerken öteki bilgisayar kaydediyor
        self.assertNotIn('hata', self.st.esik_kaydet({**A, '_ortak': ''})); self.assertEqual(oe.oku(self.sis)['degerler'], B)

    def test_ozel_tablolar(self):
        V = oe.yerel(); self.st.esik_kaydet({**self._tablo(fan=[41, 51, 61]), '_kendi': True})
        self.assertIn('mesaj', self.st.esik_tablo('kaydet', ' Yaz  dönemi ')); self.assertEqual(self.st.esik_tablo('kaydet', 'Yaz dönemi'), {'var': True})
        self.st.esik_tablo('uygula', self.ae.VARSAYILAN); self.assertEqual(oe.yerel(), V); self.assertFalse(ri.ESIK_KULLANICI.exists())
        self.assertEqual([(t['ad'], t['fark']) for t in self.st.esik_tablolar()['tablolar']], [(self.ae.VARSAYILAN, 0), ('Yaz dönemi', 1)])
        self.assertIn('hata', self.st.esik_tablo('sil', self.ae.VARSAYILAN)); self.st.esik_tablo('sil', 'Yaz dönemi'); self.assertIn('hata', self.st.esik_tablo('uygula', 'Yaz dönemi'))

    def test_adla_kaydet_ve_listeden_sec(self):
        """Yalnız bu bilgisayara kaydedilen eşik adıyla listede durur, ortaktaki de seçilebilir; adı olmayan değer kaybolmaz."""
        ad = lambda: self.st.esik_tablolar()['secili']; k = lambda n, v, **a: self.st.esik_kaydet({**self._tablo(fan=v), '_kendi': True, '_ad': n, **a})  # noqa: E731
        self.assertEqual(ad(), self.ae.VARSAYILAN); self.assertIn('mesaj', k('Yaz', [41, 51, 61])); self.assertEqual(ad(), 'Yaz')
        self.assertEqual(k('Yaz', [42, 52, 62]), {'var': True}); self.assertEqual(oe.yerel()['siniflar']['fan']['mutlak'], [41, 51, 61]); self.assertIn('hata', k(self.ae.VARSAYILAN, [42, 52, 62]))
        k('Yaz', [42, 52, 62], _uzerine=True); self.assertEqual(oe.yerel()['siniflar']['fan']['mutlak'], [42, 52, 62])
        O = oe.yerel(); O['siniflar']['fan']['mutlak'] = [30, 40, 50]; oe.yaz(self.sis, O); o = next(t for t in self.st.esik_tablolar()['tablolar'] if t.get('ortak'))
        self.st.esik_esitle('al', o['imza']); self.assertEqual(ad(), self.ae.ORTAK); self.assertNotIn(self.ae.ONCEKI, [t['ad'] for t in self.st.esik_tablolar()['tablolar']])   # adı vardı
        k('', [33, 43, 53]); self.assertEqual(ad(), ''); self.st.esik_tablo('uygula', 'Yaz'); self.assertIn(self.ae.ONCEKI, [t['ad'] for t in self.st.esik_tablolar()['tablolar']])

    def test_raporlara_ancak_istenince_dokunulur(self):
        import os
        out = self.sis.parents[1] / 'c'; (out / 'r1').mkdir(parents=True); f = out / 'r1' / 'rapor.json'; f.write_text('{}'); os.utime(f, (1e9, 1e9)); self.st.idx.q.return_value = [{'ad': 'r1'}]
        cagri = mock.Mock(side_effect=lambda *a, **k: (os.utime(f, (4e9, 4e9)), mock.Mock(returncode=0, stdout=b''))[1])
        with mock.patch.object(self.ae, 'OUT', out), mock.patch.object(self.ae.subprocess, 'run', cagri):
            self.assertEqual(self.st.esik_bekleyen(), {'rapor': 0, 'arsiv': False})
            self.st.esik_kaydet({**self._tablo(fan=[41, 51, 61]), '_kendi': True}); self.assertFalse(cagri.called); self.assertEqual(self.st.esik_bekleyen(), {'rapor': 1, 'arsiv': True})
            self.st.esik_yenile(); self.assertEqual(cagri.call_count, 1); self.st.esik_arsiv_tamam(); self.assertEqual(self.st.esik_bekleyen(), {'rapor': 0, 'arsiv': False})

    def test_bozuk_esik_dosyasi_kaydetle_onarilir(self):
        """Bozuk dosya varsayılan okunur; kullanıcı değer değiştirmeden Kaydet'e basınca da üretim yeniden açılır."""
        for coz in (lambda: self.st.esik_kaydet({**oe.yerel(), '_kendi': True}), lambda: self.st.esik_tablo('uygula', self.ae.VARSAYILAN)):
            ri.ESIK_KULLANICI.write_bytes(bytes(200)); self.assertRaises(SystemExit, ri.esik_denetle); self.assertNotIn('hata', coz()); ri.esik_denetle()

    def test_bozuk_tablo_dosyasi_ezilmez(self):
        ri.ESIK_TABLOLAR.write_text('{', encoding='utf-8'); self.assertIn('hata', self.st.esik_tablo('kaydet', 'x')); self.assertEqual(ri.ESIK_TABLOLAR.read_text(encoding='utf-8'), '{')

    def test_ortaga_ulasilamiyor(self):
        self.st._sis = lambda: self.sis / 'x' / 'y'; self.assertEqual(self.st.esik_durum()['durum'], 'ulasilamadi')
        self.assertIn('hata', self.st.esik_esitle('al', '')); r = self.st.esik_kaydet(self._tablo(fan=[41, 51, 61])); self.assertIn('Ortak klasöre yazılamadı', r['mesaj'])


class YavasAg(unittest.TestCase):
    """VPN kopunca istekler dakikalarca takılıyordu (22.12.2026 günlüğü: 127 sn)."""
    def test_son_bilinen_doner(self):
        import arayuz_ortak as ao
        b = ao.SonBilinen(); self.assertEqual(b.al('k', lambda: 1, 5)[::2], (1, True)); dur = threading.Event(); n = []
        def yavas():
            n.append(1); dur.wait(5); return 2
        t = time.time(); r, yas, yeni = b.al('k', yavas, .1); self.assertEqual((r, yeni), (1, False)); self.assertLess(time.time() - t, 1)
        b.al('k', yavas, .05); self.assertEqual(len(n), 1)   # takılı hesap varken ikincisi başlamaz
        dur.set(); time.sleep(.1); self.assertEqual(b.al('k', lambda: 3, 5)[0], 3)
        self.assertEqual(b.al('yeni', lambda: time.sleep(.3), .01)[0], None)
        def hata():
            raise OSError('ağ yok')
        self.assertRaises(OSError, b.al, 'k', hata, 5); self.assertEqual(b.al('k', lambda: 4, 5)[0], 4)


class Denetim177(unittest.TestCase):
    def test_arama_turkce_harf(self):
        import sqlite3
        import arayuz_ortak as ao
        db = sqlite3.connect(':memory:'); db.execute('create table t(a, b)')
        db.executemany('insert into t values(?,?)', [('Ü2-09002', 'FIRIN DEĞİRMENİ'), ('U2-1', None), ('ÖÇT%x', 'şalt')])
        def say(q):
            k, v = ao.metin_kosulu(q, ('a', 'b')); return db.execute('select count(*) from t where ' + k, v).fetchone()[0]
        self.assertEqual([say(q) for q in ('u2', 'Ü2', 'degirmen', 'DEĞİRMEN', 'firin', 'fırın', 'oct', 'Şalt', '%', '09002 FIRIN')], [2, 2, 1, 1, 1, 1, 1, 1, 1, 0])
        self.assertEqual(ao.metin_kosulu('  ', ('a',)), (None, []))

    def test_tarih_araligi(self):
        import arayuz_ortak as ao
        self.assertEqual(ao.tarih_kosulu({}), ([], [])); self.assertEqual(ao.tarih_kosulu({'bas': '2026-07-01', 'bit': '2026-07-31'})[1], ['2026-07-01', '2026-07-31'])

    def test_coklu_secim(self):
        import sqlite3
        import arayuz_ortak as ao
        db = sqlite3.connect(':memory:'); db.execute('create table t(a)'); db.executemany('insert into t values(?)', [('x',), ('y',), ('z',), (None,)])
        def say(d):
            k, v = ao.coklu_kosul(d, lambda x: ('a=?', [x])); return db.execute('select count(*) from t where ' + k, v).fetchone()[0]
        self.assertEqual([say(d) for d in ('x', 'x|y', '!x', '!x|y', '!', "x' or 1=1")], [1, 2, 3, 2, 4, 0])   # boş (NULL) değer "hariç"te kaybolmaz

    def test_rapor_adi_ve_model_anahtari(self):
        import arayuz_isler as ai
        self.assertEqual([ri.dosya_adi_temizle(x) for x in ('Kazan: 1. bakım', 'Ne oldu?', 'a/b\\c', 'nul', 'x. ', None)], ['Kazan- 1. bakım', 'Ne oldu-', 'a-b-c', 'nul raporu', 'x', ''])
        with mock.patch.object(ai, 'ayar_oku', lambda: {'hizalama': 'hassas'}):   # kaldırılan ayarın eski kaydı etkisiz
            self.assertEqual((ai.model_anahtari(True, False), ai.model_anahtari(False, False), ai.model_anahtari(False, True)), ('hizli', 'T_final+sira', 'A_v12_tum+A_v13L+A_v15'))
        with mock.patch('arayuz_ortak.ayar_oku', lambda: {'sira_modeli': False}):
            self.assertEqual((ai.model_anahtari(False, False), ai.sira_secenegi()), ('T_final', ['--sirasiz']))
        with mock.patch('arayuz_ortak.ayar_oku', lambda: {'eski_model': True}):
            self.assertEqual((ai.model_anahtari(False, False), ai.model_anahtari(True, False), ai.sira_secenegi()), ('T_tam+sira', 'hizli', ['--eski-model']))

    def test_ekran_karti_istege_bagli(self):
        for a, b in (({}, ['cpu', 'cpu', 'gpu']), ({'ekran_karti': True}, ['gpu', 'cpu', 'gpu']), ({'ekran_karti': 'intel'}, ['intel', 'cpu', 'gpu']), ({'ekran_karti': 'baska'}, ['cpu', 'cpu', 'gpu'])):
            with mock.patch('arayuz_ortak.ayar_oku', lambda a=a: a):
                import arayuz_ortak as ao; self.assertEqual([ao.cihaz_sec(x) for x in ('oto', 'cpu', 'gpu')], b)

    def test_imza_baslangictaki_esikle(self):
        self.assertEqual(ri.imza([], 'm'), ri.imza([], 'm', esik=ri.esik_baytlari())); self.assertNotEqual(ri.imza([], 'm'), ri.imza([], 'm', esik=b'eski'))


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
            idx = mock.Mock(ortaktan=0); idx.q.return_value = []; idx.analysis.return_value = {'align': 'kabul', 'dets': []}
            satir = (mock.Mock(path=out / 'a' / 'b.IS2'), {'sha': 'ff' * 32, 'yol': 'a/b.IS2', 'pano': 'b'})
            with mock.patch.object(fr, 'Index', return_value=idx), mock.patch.object(fr, 'build', return_value=[]) as b, mock.patch.object(fr, 'son_rapor'), \
                    mock.patch.object(fr, 'collect', return_value=([], [])) as c, mock.patch.object(fr, 'gorsel_tamamla', side_effect=OSError('yok')) as g:
                self.assertRaises(SystemExit, fr.rerender, t); b.assert_not_called()   # arşive ulaşılamadı
                c.return_value = ([satir], [])
                self.assertRaises(SystemExit, fr.rerender, t); b.assert_not_called()   # görüntü hazırlanamadı
                g.side_effect = None; idx.analysis.return_value = None
                self.assertRaises(SystemExit, fr.rerender, t); b.assert_not_called()   # yeni çekim: analiz ister
                idx.analysis.return_value = {'align': 'kabul', 'dets': []}
                fr.rerender(t); b.assert_called_once()
            self.assertEqual((out / 'rapor.json').read_text(encoding='utf-8'), ham)

    def test_yenileme_hep_hata_veren_cekime_takilmaz(self):
        import fluke_rapor as fr
        with tempfile.TemporaryDirectory() as t:
            out = pathlib.Path(t); (out / 'rapor.json').write_text(json.dumps({'kaynaklar': ['a/iyi.IS2'], 'meta': {'kok': t}}), encoding='utf-8')
            idx = mock.Mock(ortaktan=0); idx.q.return_value = []; idx.analysis.side_effect = lambda sha, k: {'align': 'kabul', 'dets': []} if sha == 'iyi' else None
            satir = [(mock.Mock(path=out / f'{a}.IS2'), {'sha': a, 'yol': f'a/{a}.IS2', 'pano': 'p'}) for a in ('bozuk', 'iyi')]
            tani = lambda yol, sha='bozuk': (out / 'tani.json').write_text(json.dumps([{'durum': 'Analiz hatası', 'yol': yol, 'sha': sha}]), encoding='utf-8')
            with mock.patch.object(fr, 'Index', return_value=idx), mock.patch.object(fr, 'build', return_value=[]) as b, mock.patch.object(fr, 'son_rapor') as s, \
                    mock.patch.object(fr, 'collect', return_value=(satir, [])), mock.patch.object(fr, 'gorsel_tamamla'), mock.patch.object(fr, 'analyze') as an:
                self.assertRaises(SystemExit, fr.rerender, t)          # kayıtta yok: yeni çekimdir, rapora dokunulmaz
                tani('a/iyi.IS2'); self.assertRaises(SystemExit, fr.rerender, t); b.assert_not_called()
                tani('a/bozuk.IS2', 'eskisi'); self.assertRaises(SystemExit, fr.rerender, t); b.assert_not_called()   # dosya sağlamıyla değiştirilmiş
                tani('a/bozuk.IS2'); fr.rerender(t)
                self.assertEqual([r['sha'] for r, _ in b.call_args[0][1]], ['iyi'])
                an.assert_not_called(); s.assert_not_called()          # model çalışmaz; "son rapor" değişmez
            self.assertIn('a/bozuk.IS2', [x['yol'] for x in json.loads((out / 'tani.json').read_text(encoding='utf-8')) if x['durum'] == 'Analiz hatası'])

    def test_yenileme_arsiv_bagli_degilse_dokunmaz(self):
        import fluke_rapor as fr
        with tempfile.TemporaryDirectory() as t:
            (pathlib.Path(t) / 'rapor.json').write_text(json.dumps({'kaynaklar': ['a.IS2'], 'meta': {'kok': t + '/yok'}}), encoding='utf-8')
            with mock.patch.object(fr, 'main') as g, self.assertRaisesRegex(SystemExit, 'Arşive ulaşılamadı'):
                fr.rerender(t)
            g.assert_not_called()

    def _yenile(self, t, kaynaklar, satirlar, analiz, meta=None, ayar=None, build=None):
        """rerender'i gerçek main ile, yazma ve arşiv okuma taklidiyle çalıştırır. Döner: (build çağrısı, main argümanları)."""
        import fluke_rapor as fr
        out = pathlib.Path(t) / 'r'; out.mkdir(exist_ok=True); (pathlib.Path(t) / 'ayar.json').write_text(json.dumps(ayar or {}), encoding='utf-8')
        (out / 'rapor.json').write_text(json.dumps({'kaynaklar': [f'a/{x}.IS2' for x in kaynaklar], 'shots': [{'sha': x, 'source': f'a/{x}.IS2'} for x in kaynaklar],
                                                    'meta': {'kok': t, 'imza': 'eski', **(meta or {})}}), encoding='utf-8')
        idx = mock.Mock(ortaktan=0); idx.analysis.side_effect = lambda sha, k: {'align': 'kabul', 'dets': [], 'k': k} if sha in analiz else None
        idx.q.side_effect = lambda s, p: [{'sha': p[0][2:-4], 'yol': p[0], 'pano': 'p'}] if 'yol=?' in s else []
        satir = [(mock.Mock(path=out / f'{a}.IS2'), {'sha': a, 'yol': f'a/{a}.IS2', 'pano': 'p'}) for a in satirlar]
        with mock.patch.object(fr, 'Index', return_value=idx), mock.patch.object(fr, 'build', return_value=[], side_effect=build) as b, mock.patch.object(ri, 'AYAR', pathlib.Path(t) / 'ayar.json'), \
                mock.patch.object(fr, 'collect', return_value=(satir, [])), mock.patch.object(fr, 'gorsel_tamamla'), mock.patch.object(fr, 'main', wraps=fr.main) as g:
            fr.rerender(out)
        return b, g.call_args and g.call_args[0][0]

    def test_yenileme_cekim_kaybetmez(self):
        with tempfile.TemporaryDirectory() as t:
            tam = lambda b: ([r['sha'] for r, _ in b.call_args[0][1]], bool(b.call_args[0][2]['imza']), b.call_count)
            self.assertEqual(tam(self._yenile(t, 'xy', 'xy', 'xy')[0]), (['x', 'y'], True, 1))          # her şey yerinde
            self.assertEqual(tam(self._yenile(t, 'xy', 'x', 'xy')[0]), (['x', 'y'], False, 1))           # y'nin panosu taşınmış: çekim düşmez, güncel sayılmaz
            self.assertEqual(tam(self._yenile(t, 'xy', 'xyz', 'xy')[0]), (['x', 'y'], False, 1))         # yeni çekim z: model çalışmaz, güncel sayılmaz
            self.assertEqual(tam(self._yenile(t, 'xy', '', 'xy', {'kok': t + '/yok'})[0]), (['x', 'y'], False, 1))   # arşiv bağlı değil
            self.assertRaises(SystemExit, self._yenile, t, 'xy', 'x', 'x')                                # y'nin analizi de yok
            self.assertEqual(json.loads((pathlib.Path(t) / 'r' / 'rapor.json').read_text(encoding='utf-8'))['meta']['imza'], 'eski')

    def test_yenileme_silinen_yerel_kopya_yerine_arsive_bakar(self):
        with tempfile.TemporaryDirectory() as t:
            arsiv = pathlib.Path(t) / 'arsiv'; (arsiv / 'A').mkdir(parents=True); ayna = tr.ayna_yolu(arsiv)
            b, arg = self._yenile(t, 'x', 'x', 'x', {'kok': str(ayna), 'kaynak_yollar': [str(ayna / 'A')]}, {'arsiv': str(arsiv)})
            self.assertEqual((arg[0], f'--kok={arsiv}' in arg, bool(b.call_args[0][2]['imza'])), (str(arsiv / 'A'), True, True))

    def test_yenileme_yazarken_durursa_rapor_kaydi_kalir(self):
        def acik(out, *a):
            (out / 'rapor.json').unlink(); raise PermissionError('Excel açık')
        with tempfile.TemporaryDirectory() as t:
            self.assertRaises(PermissionError, self._yenile, t, 'x', 'x', 'x', None, None, acik)
            d = json.loads((pathlib.Path(t) / 'r' / 'rapor.json').read_text(encoding='utf-8'))
            self.assertEqual((d['meta']['imza'], d['kaynaklar']), ('', ['a/x.IS2']))   # HTML yazılmış olabilir: güncel sayılmaz

    @unittest.skipUnless(sys.platform == 'win32', 'Windows dosya kilidi')
    def test_acik_pdf_varken_yenileme_rapora_dokunmaz(self):
        import ctypes
        k = ctypes.WinDLL('kernel32'); k.CreateFileW.restype = ctypes.c_void_p
        with tempfile.TemporaryDirectory() as t:
            p = pathlib.Path(t) / 'r' / 'a.pdf'; p.parent.mkdir(); p.write_bytes(b'x')
            h = k.CreateFileW(str(p), 0x80000000, 1, None, 3, 0, None)   # yalnız okuma paylaşımı: PDF okuyucu gibi
            try:
                self.assertRaisesRegex(SystemExit, 'açık', self._yenile, t, 'x', 'x', 'x')
            finally:
                k.CloseHandle(ctypes.c_void_p(h))
            self.assertEqual(self._yenile(t, 'x', 'x', 'x')[0].call_count, 1)

    def test_zip_yalniz_biten_parcalamayi_alir(self):
        import arayuz, io, zipfile
        with tempfile.TemporaryDirectory() as t, mock.patch.object(arayuz, 'OUT', pathlib.Path(t)):
            d = pathlib.Path(t) / 'r'; d.mkdir(); (d / 'rapor.json').write_text(json.dumps({'meta': {'dosya_adi': 'x'}}), encoding='utf-8')
            for a in ('x.pdf', 'x - Part 1.pdf', 'x - Part 2.pdf'):
                (d / a).write_bytes(b'p')
            ic = lambda: sorted(n.split('/')[-1] for n in zipfile.ZipFile(io.BytesIO(arayuz.State.zip(None, 'r', 'pdf'))).namelist())
            self.assertEqual(ic(), ['x.pdf'])
            (d / ri.PARCA_ISARET).write_text(json.dumps({'max_mb': 1, 'dosyalar': ['x - Part 1.pdf', 'x - Part 2.pdf']}), encoding='utf-8')
            self.assertEqual(ic(), ['x - Part 1.pdf', 'x - Part 2.pdf', 'x.pdf'])
            (d / ri.PARCA_ISARET).unlink(); import arayuz_toplu; h = pathlib.Path(t) / 'hedef'; st = mock.Mock(); st.tek_kok.return_value = h   # seçilen klasöre kopya da aynı kuralla
            with mock.patch.object(arayuz_toplu, 'OUT', pathlib.Path(t)), mock.patch.object(arayuz_toplu, 'ayar_oku', return_value={'tek_cikti': str(h)}):
                arayuz_toplu.TopluUretim.teslim(st, {'rapor': 'r'})
            self.assertEqual([f.name for f in (h / 'r').iterdir()], ['x.pdf'])

    def test_eski_modelli_rapor_eldeki_analizle_yenilenir(self):
        import fluke_rapor as fr
        tek, uclu = 'T_final+sira', '+'.join(pathlib.Path(w).parent.parent.name for w in fr.MODELS)
        def cagri(anahtar, analizler, meta=None):
            with tempfile.TemporaryDirectory() as t:
                m = {'kok': t, 'kaynak_yollar': [t], 'model_anahtari': anahtar, **(meta or {})}
                (pathlib.Path(t) / 'rapor.json').write_text(json.dumps({'meta': m, 'shots': [{'sha': str(i)} for i in range(len(analizler))]}), encoding='utf-8')
                idx = mock.Mock(); idx.q.side_effect = lambda s, p: [{'anahtar': fr.ANALIZ_SURUM + '|' + analizler[int(p[0])]}]
                with mock.patch.object(fr, 'Index', return_value=idx), mock.patch.object(fr, 'main') as g:
                    fr.rerender(t); return g.call_args[0][0]
        self.assertIn(f'--model={fr.MODEL}', cagri('A_v12+A_v13L+A_v15', [tek, tek]))      # artık olmayan üçlü: eldeki tek modelli analiz
        self.assertIn(f'--model={fr.MODEL}', cagri(uclu, [tek]))                           # 3 modelliydi, sonra tek modelle yeniden analiz edilmiş
        self.assertIn('--ensemble', cagri(uclu, [uclu])); self.assertIn('--sirasiz', cagri('T_final', ['T_final'])); self.assertIn('--sirasiz', cagri(tek, ['T_final'])); self.assertEqual({'--eski-model', '--sirasiz'} - set(cagri('T_tam', ['T_tam'])), set())
        self.assertIn(fr.MODELS[0], cagri('A_v12_tum', ['A_v12_tum'])); self.assertIn(f'--model={fr.MODEL}', cagri('A_v12_tum', [tek]))   # 1.8.15'in raporu
        self.assertIn('--hizli', cagri('hizli', [tek]))
        with self.assertRaises(SystemExit):
            cagri('A_v12+A_v13L+A_v15', ['baska'])

    def test_tek_ve_uc_modelli_rapor_da_gunceldir(self):
        import toplu_rapor as tr
        with tempfile.TemporaryDirectory() as t:
            k = pathlib.Path(t); b = k / '04' / 'a'; (b / 'P').mkdir(parents=True); (b / 'P' / 'x.IS2').write_bytes(b'x'); h = k / 'RAPORLAR'; h.mkdir(); (h / 'r.pdf').write_bytes(b'p')
            def gerek(yapilan, istenen, zorla=False):
                kayit = {'birim': '04/a', 'yol': 'r.html', 'oi': tr.ortak_imza(k, [b], yapilan), 'zaman': 1, 'bolumler': 1}
                with mock.patch.object(tr, 'dizin_oku', return_value=[kayit]), mock.patch.object(tr, 'elle_eskiyen', return_value=set()):
                    return bool(tr.uretilecekler(k, [(b, [b])], h, istenen, ['.pdf'], 0, zorla))
            for y, i, beklenen in (('tam', 'tam', False), ('tam+ens', 'tam', False), ('tam', 'tam+ens', False), ('hizli', 'hizli', False), ('hizli', 'tam', True), ('tam', 'hizli', True)):
                self.assertEqual(gerek(y, i), beklenen, (y, i))
            self.assertTrue(gerek('tam', 'tam+ens', zorla=True))
            self.assertEqual(tr.ortak_imzalar(k, [b], ('hizli', 'tam')), [tr.ortak_imza(k, [b], 'hizli'), tr.ortak_imza(k, [b], 'tam')])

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

    def test_liste_yeri(self):
        """Klasör ve Excel adında boşluk / harf farkı hoş görülür; elle seçilen klasör önce gelir, kopunca arşivdekine dönülür."""
        import termal_pilot as tp
        for a, b in (('01-PANO LİSTELERİ', True), ('01 - Pano listeleri ', True), ('Pano Listesi', True), ('01pano', True), ('02-ADP', False), ('U3-07001 PANO', False)):
            self.assertEqual(tp.liste_klasoru_mu(a), b, a)
        for a, b in (('Ü1 Pano Kodları', 'U1PANOKODLARI'), ('ü1  pano kodları (2)', 'U1PANOKODLARI'), ('ADP-KOMPANZASYON', 'ADPKOMPANSAZYON'), ('Bütçe', None)):
            self.assertEqual(tp.liste_adi(a), b, a)
        with tempfile.TemporaryDirectory() as t:
            k = pathlib.Path(t); self._arsiv(k / 'asil'); d = self._arsiv(k / 'baska'); (d / 'Ü4 PANO KODLARI.xlsx').rename(d / 'ü4 pano kodları 2026.xlsx'); y = k / 'baska' / 'x y'; d.rename(y); A = k / 'ayar.json'
            with mock.patch.object(ri, 'AYAR', A):
                self.assertEqual({f.parent.name for f in tp.liste_dosyalari(k / 'asil')}, {'01-PANO LİSTELERİ'})
                A.write_text(json.dumps({'liste_klasor': str(y)}), encoding='utf-8'); self.assertEqual({f.parent for f in tp.liste_dosyalari(k / 'asil')}, {y}); self.assertEqual(len(tp.load_catalogues(k / 'asil', [])), 2)
                A.write_text(json.dumps({'liste_klasor': str(k / 'yok')}), encoding='utf-8'); self.assertEqual({f.parent.name for f in tp.liste_dosyalari(k / 'asil')}, {'01-PANO LİSTELERİ'})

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
