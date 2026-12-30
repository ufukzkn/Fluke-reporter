"""Rapor üretimi baştan sona (fluke_rapor.main / rerender) uydurma arşivle. Gerçek IS2 okuma, analiz, HTML ve Excel çalışır;
yalnız Edge'in PDF yazması ve model yerine sahtesi konur (gerçek PDF: tests/agir.py)."""
import contextlib
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import sys
import unittest
from unittest import mock
import zipfile

from openpyxl import load_workbook

import ortak
import fluke_rapor as fr
import rapor_index as ri

P1, P2, P3 = list(ortak.PANOLAR)


class Uretim(ortak.Gecici):
    TUR = ['--hizli']
    GORSEL = ('test_icerik', 'test_excel_ve_html_raporla_ayni', 'test_eleman_bulgusu_ve_indeks', 'test_esik_degisimi', 'test_yaklasik_konum')   # gerçek çizim ve Excel'le

    def setUp(self):
        super().setUp(); ortak.sicaklik_hatirla(self); self._testMethodName in self.GORSEL or ortak.hafif_gorsel(self); self.a = ortak.arsiv_yap(self.t / 'arsiv'); self.r = self.out / 'Rapor'; self.pdfler = []; self.mb = 0
        self.yama(fr, 'make_pdf', self.pdf_yaz); self.yama(fr, 'EXCEL', True); self.yama(fr, 'PDF', True); self.yama(fr, 'DURAKLAT', None); self.yama(fr, 'ESIK', fr.ESIK)
        self.kaynak = [P1.split('/')[0]]

    def pdf_yaz(self, out, base):
        """Sahte PDF: boyutu çekim sayısıyla artar (self.mb: çekim başına MB)."""
        n = (out / f'{base}.html').read_text(encoding='utf-8').count('class="card shot') or len(list((out / 'img').glob('*_v.jpg')))
        self.pdfler.append(base); (out / f'{base}.pdf').write_bytes(b'%PDF' + b'0' * int(n * self.mb * 1e6)); return True

    def uret(self, *ek, kaynak=None, cikti=True):
        s = io.StringIO()
        with contextlib.redirect_stdout(s):
            fr.main([*[str(self.a / k) for k in kaynak or self.kaynak], '--kok', str(self.a), '--isci', '1', *self.TUR, *([f'--cikti={self.r}'] if cikti else []), *ek])
        return s.getvalue()

    def j(self, r=None):
        return json.loads(((r or self.r) / 'rapor.json').read_text(encoding='utf-8'))

    def adlar(self, r=None):
        return sorted(p.name for p in (r or self.r).iterdir() if p.is_file())

    def iz(self, d=None):
        return {p.relative_to(d or self.r).as_posix(): (p.stat().st_mtime_ns, p.read_bytes()) for p in (d or self.r).rglob('*') if p.is_file()}

    def bulgular(self, r=None):
        return [(s['panel'], [(f['sev'], f['tmax']) for f in s['findings']]) for s in self.j(r)['shots']]

    def esik(self, **siniflar):
        ri.ESIK_KULLANICI.write_text(json.dumps({'siniflar': {k: {'mutlak': v} for k, v in siniflar.items()}}), encoding='utf-8')


AD = 'Üretim 2 - Deneme Bölgesi - 2 pano - Termal hızlı tarama 2026-12-01'


class Hizli(Uretim):
    def test_icerik(self):
        once = self.iz(self.a); y = self.uret('--kapsam', 'Deneme'); self.assertEqual(self.iz(self.a), once)   # arşive hiç yazılmaz
        self.assertIn('3 çekim (3 yeni analiz', y); self.assertEqual(self.adlar(), sorted([AD + x for x in ('.pdf', '.xlsx', '.html')] + ['rapor.json']))
        d = self.j(); m = d['meta']; self.assertEqual(self.bulgular(), [('Ü2-90001', [('Acil', 95.0)]), ('Ü2-90001', []), ('Ü2-90002', [('Öncelikli', 80.0)])])
        self.assertEqual({k: m[k] for k in ('kapsam', 'model', 'model_anahtari', 'parca', 'ad', 'ad_ek', 'konum', 'dosya_adi', 'kok', 'kaynak_yollar', 'elle', 'tarih_araligi')},
                         {'kapsam': 'Deneme', 'model': 'yok (hızlı tarama)', 'model_anahtari': 'hizli', 'parca': '', 'ad': '', 'ad_ek': '', 'konum': 'Üretim 2 - Deneme Bölgesi - 2 pano',
                          'dosya_adi': AD, 'kok': str(self.a), 'kaynak_yollar': [str(self.a / self.kaynak[0])], 'elle': {}, 'tarih_araligi': 'Çekimler 2026-12-01 – 2026-12-01'})
        self.assertEqual(m['imza'], ri.imza(m['kaynak_yollar'], 'hizli', self.a)); self.assertRegex(m['uretim'], r'^\d\d\.\d\d\.\d{4} \d\d:\d\d$'); self.assertEqual(set(m['adlar']), {'liste', 'secim'})
        self.assertEqual(d['kaynaklar'], [f'{P1}/IR_90001.IS2', f'{P1}/IR_90002.IS2', f'{P2}/IR_90003.IS2'])
        s = d['shots'][0]; self.assertEqual({k: s[k] for k in ('group', 'section', 'panel', 'title', 'date', 'source', 'file', 'tmax', 'tmin', 'amb', 'align', 'verified', 'suspect', 'emis')},
            {'group': 'Üretim 2', 'section': '90- DENEME BÖLGESİ', 'panel': 'Ü2-90001', 'title': 'Deneme panosu 001', 'date': '2026-12-01 10:00:00', 'source': f'{P1}/IR_90001.IS2',
             'file': 'IR_90001.IS2', 'tmax': 95.0, 'tmin': 30.0, 'amb': 30.0, 'align': 'atlandi', 'verified': True, 'suspect': False, 'emis': .95})
        self.assertEqual(s['sha'], hashlib.sha256((self.a / s['source']).read_bytes()).hexdigest())

    def test_excel_ve_html_raporla_ayni(self):
        self.uret(); w = load_workbook(self.r / (AD + '.xlsx')); self.addCleanup(w.close); self.assertEqual(w.sheetnames, ['Özet', 'Bulgular', 'Görseller', 'Çekimler', 'Eşik tablosu'])
        B = list(w['Bulgular'].values); self.assertEqual(B[0], ('Kritiklik', 'Pano', 'Pano adı', 'Grup', 'Alan', 'Dosya', 'Tarih', 'Eleman / yer', 'Tmax °C', 'ΔT ortam °C', 'Gerekçe', 'Görsel'))
        self.assertEqual([(r[0], r[1], r[2], r[5], r[8], r[9]) for r in B[1:]], [('Acil', 'Ü2-90001', 'Deneme panosu 001', 'IR_90001.IS2', 95, 65), ('Öncelikli', 'Ü2-90002', 'Deneme panosu 002', 'IR_90003.IS2', 80, 50)])
        self.assertEqual([(r[4], r[7], r[12], r[13]) for r in list(w['Çekimler'].values)[1:]], [('IR_90001.IS2', 95, 1, 'Acil'), ('IR_90002.IS2', 30, 0, 'Normal'), ('IR_90003.IS2', 80, 1, 'Öncelikli')])
        O = list(w['Özet'].values); self.assertEqual(O[1][0], '3 çekim · Acil: 1 · Öncelikli: 1'); self.assertEqual([(r[0], r[4], r[5], r[6], r[7], r[8]) for r in O[4:6]], [('Ü2-90001', 2, 1, None, None, 'Acil'), ('Ü2-90002', 1, None, 1, None, 'Öncelikli')])
        self.assertEqual(len(w['Görseller']._images), 6); self.assertEqual([x.splitlines()[5].split(' — ')[0] for x in (str(r[0]) for r in w['Görseller'].values) if 'IR_9000' in x], ['Acil: S1 · sıcak nokta 95.0 °C', 'Bulgu yok', 'Öncelikli: S1 · sıcak nokta 80.0 °C'])
        self.assertEqual(next(r for r in w['Eşik tablosu'].values if str(r[0]).startswith('Genel'))[1:4], tuple(fr.ESIK['siniflar']['_genel']['mutlak']))
        h = (self.r / (AD + '.html')).read_text(encoding='utf-8')
        for x in ('Ü2-90001', 'Ü2-90002', 'IR_90002.IS2', 'Acil bulgular (1 çekim)', '95.0 °C', f'<title>{AD}</title>'):
            self.assertIn(x, h)
        self.assertNotIn('Ü3-91001', h); self.assertNotIn('src="img/', h)   # görseller gömülü: tek dosya paylaşılabilir

    def test_guncel_rapor_yeniden_uretilmez(self):
        self.uret(); once = self.iz(); y = self.uret(); self.assertIn('Rapor güncel', y); self.assertEqual(self.iz(), once); self.assertEqual(len(self.pdfler), 1)
        self.uret('--zorla'); self.assertEqual(len(self.pdfler), 2)

    def test_yeni_degisen_silinen_cekim(self):
        self.uret(); say = []; asil = fr.analyze; self.yama(fr, 'analyze', lambda *a, **k: say.append(1) or asil(*a, **k))
        f = ortak.is2_yap(self.a / P2 / 'IR_90009.IS2', 30, ((100, 100, 91),), ek='yeni'); self.uret(); self.assertEqual(len(say), 1)   # öbürleri önbellekten
        self.assertEqual(self.bulgular()[-1], ('Ü2-90002', [('Acil', 91.0)]))
        ortak.is2_yap(f, 30, ((100, 100, 61),), ek='degisti', zaman=ortak.ZAMAN + 60); self.uret(); self.assertEqual(self.bulgular()[-1], ('Ü2-90002', [('İzle', 61.0)]))
        f.unlink(); self.uret(); self.assertEqual(len(self.j()['shots']), 3); self.assertEqual(len(say), 2)

    def test_bicimler(self):
        self.uret('--excelsiz'); self.assertEqual(self.adlar(), sorted([AD + '.pdf', AD + '.html', 'rapor.json'])); self.assertIn('Rapor güncel', self.uret('--excelsiz'))
        self.uret(); self.assertIn(AD + '.xlsx', self.adlar()); self.assertIn('Rapor güncel', self.uret('--pdfsiz'))
        self.uret('--pdfsiz', '--zorla'); self.assertEqual(self.adlar(), sorted([AD + '.xlsx', AD + '.html', 'rapor.json']))   # istenmeyenin bayat kopyası kalmaz
        once = self.iz(); self.assertRaises(SystemExit, self.uret, '--pdfsiz', '--excelsiz'); self.assertEqual(self.iz(), once)

    def test_pdf_cikmazsa_guncel_sayilmaz(self):
        self.yama(fr, 'make_pdf', lambda *a: False); self.uret(); self.assertEqual(self.j()['meta']['imza'], ''); self.yama(fr, 'make_pdf', self.pdf_yaz); self.assertNotIn('Rapor güncel', self.uret()); self.assertIn(AD + '.pdf', self.adlar())

    def test_esik_degisimi(self):
        self.uret(); self.esik(_genel=[60, 96, 99]); y = self.uret(); self.assertNotIn('Rapor güncel', y); self.assertIn('0 yeni analiz, 3 önbellekten', y)
        self.assertEqual([b for _, b in self.bulgular()], [[('İzle', 95.0)], [], [('İzle', 80.0)]])
        w = load_workbook(self.r / (AD + '.xlsx'), read_only=True); self.addCleanup(w.close); self.assertEqual([r[0] for r in w['Bulgular'].values], ['Kritiklik', 'İzle', 'İzle'])

    def test_uretim_surerken_esik_degisirse_rapor_eski_sayilir(self):
        def pdf(o, b):
            self.esik(_genel=[60, 96, 99]); return self.pdf_yaz(o, b)
        self.yama(fr, 'make_pdf', pdf); self.uret(); self.assertFalse(ri.guncel_mi(self.r, self.j()['meta']['kaynak_yollar'], 'hizli', kok=self.a))

    def test_arsiv_yoksa_rapora_dokunulmaz(self):
        self.uret(); once = self.iz(); os.rename(self.a, self.t / 'gitti'); (self.a / '01-PANO LİSTELERİ').mkdir(parents=True)
        for ek in ((), ('--zorla',)):
            with self.assertRaises(SystemExit) as c:
                self.uret(*ek)
            self.assertIn('rapor üretilmedi', str(c.exception)); self.assertEqual(self.iz(), once)

    def test_grup_kaydi_eskiyse_yeniden_okunur(self):   # önce başka üst klasör seçilmişti: kayıttaki fabrika adı yanlış
        self.uret(); i = ri.Index(); self.addCleanup(i.db.close); i.db.execute("UPDATE dosya SET grup='Yanlış'"); i.db.commit(); self.uret('--zorla'); self.assertEqual({x['group'] for x in self.j()['shots']}, {'Üretim 2'})

    def test_bozuk_is2_atlanir(self):
        (self.a / P1 / 'IR_90001.IS2').write_bytes(b'yarim'); self.uret(); self.assertEqual(len(self.j()['shots']), 2)
        self.assertEqual([(x['durum'], x['yol']) for x in json.loads((self.r / 'tani.json').read_text(encoding='utf-8')) if x['durum'] == 'Okunamadı'], [('Okunamadı', f'{P1}/IR_90001.IS2')])
        for f in (self.a / P2).glob('*'):
            f.write_bytes(b'yarim')
        with self.assertRaises(SystemExit) as c:
            self.uret(kaynak=[P2], cikti=False)
        self.assertIn('1 dosya okunamadı', str(c.exception))

    def acilamaz(self, modul, ad, dosya='IR_90001.IS2', hata=PermissionError(13, 'dosya başka programda açık')):
        """Adı verilen çekim için modul.ad hata verir; dönen liste boşaltılınca düzelir."""
        asil = getattr(modul, ad); L = [hata]

        def f(x, *a, **k):
            if L and pathlib.Path(getattr(x, 'path', x)).name == dosya:
                raise L[0]
            return asil(x, *a, **k)
        self.yama(modul, ad, f); return L

    def test_o_an_acilamayan_cekim_raporu_eksik_birakir(self, modul=fr.tp, ad='read_capture'):
        L = self.acilamaz(modul, ad); y = self.uret(); m = self.j()['meta']
        self.assertEqual((len(self.j()['shots']), m['imza'], m.get('eksik')), (2, '', 1)); self.assertIn('UYARI 1 çekim rapora girmedi', y); self.assertIn('IR_90001.IS2', y)
        L.clear(); self.assertNotIn('Rapor güncel', self.uret()); self.assertEqual(len(self.j()['shots']), 3); self.assertIn('Rapor güncel', self.uret()); self.assertNotIn('eksik', self.j()['meta'])

    def test_analizde_acilamayan_cekim_raporu_eksik_birakir(self):
        self.test_o_an_acilamayan_cekim_raporu_eksik_birakir(fr, 'analyze')

    def test_hata_turleri(self):
        import zipfile
        from PIL import UnidentifiedImageError
        for e, g in ((PermissionError(13, 'açık'), True), (OSError(53, 'ağ yolu yok'), True), (MemoryError(), True), (RuntimeError('CUDA error: unknown error'), True), (RuntimeError('cuDNN error: x'), True),
                     (RuntimeError("can't start new thread"), True), (zipfile.BadZipFile('x'), False), (UnidentifiedImageError('x'), False), (OSError('image file is truncated'), False), (ValueError('x'), False), (KeyError('x'), False)):
            self.assertEqual(fr.gecici_hata(e), g, repr(e))

    def test_bozuk_cekim_raporu_surekli_eski_birakmaz(self):
        (self.a / P1 / 'IR_90001.IS2').write_bytes(b'yarim'); self.assertIn('dosya bozuk', self.uret()); self.assertIn('Rapor güncel', self.uret())

    def test_uretim_surerken_gelen_cekim_raporu_eski_saydirir(self):
        asil = fr.analyze; self.yama(fr, 'analyze', lambda *a: (ortak.is2_yap(self.a / P1 / 'IR_90050.IS2', ek='sonradan'), asil(*a))[1])
        self.uret(); self.assertEqual(len(self.j()['shots']), 3); self.assertNotIn('Rapor güncel', self.uret()); self.assertEqual(len(self.j()['shots']), 4)

    def test_yardimci_surec_kapanirsa_cekim_kaybolmaz(self):
        import concurrent.futures as cf
        kapat = []

        class Havuz:
            def __init__(self, n):
                pass

            def submit(self, f, *a):
                x = cf.Future(); x.set_exception(cf.process.BrokenProcessPool('kapandı')); kapat.append(1); return x

            def shutdown(self, **k):
                pass
        import concurrent.futures.process  # noqa: F401
        self.yama(cf, 'ProcessPoolExecutor', Havuz); self.assertIn('tek tek', self.uret('--isci', '2')); self.assertTrue(kapat); self.assertEqual(len(self.j()['shots']), 3); self.assertIn('Rapor güncel', self.uret())

    def test_bozuk_esik_dosyasiyla_uretilmez(self):
        """Kaydedilen eşikler okunamazsa varsayılanlarla sessizce rapor çıkmaz."""
        self.esik(_genel=[60, 96, 99]); self.uret(); once = self.iz(); n = ri.ESIK_KULLANICI.stat().st_size; ri.ESIK_KULLANICI.write_bytes(bytes(n))
        for f in (self.uret, lambda: fr.rerender(self.r)):
            with self.assertRaises(SystemExit) as c, contextlib.redirect_stdout(io.StringIO()):
                f()
            self.assertIn('Kaydettiğiniz eşikler okunamadı', str(c.exception)); self.assertEqual(self.iz(), once)

    def test_bozuk_indeks_kenara_alinir(self):
        self.uret(); once = [tuple(r.values())[:2] + tuple(r.values())[3:] for r in ri.Index().q('SELECT * FROM rapor')]; self.assertEqual(len(once), 1); bozuk = b'bozuk' * 4000; [x.close() for x in self._acik]
        for x in ('-wal', '-shm'):
            pathlib.Path(f'{ri.DB}{x}').unlink(missing_ok=True)
        ri.DB.write_bytes(bozuk); i = ri.Index(); self.assertEqual([tuple(r.values())[:2] + tuple(r.values())[3:] for r in i.q('SELECT * FROM rapor')], once); self.assertEqual(len(i.q('SELECT * FROM rapor_oge')), 3); i.db.close(); self.assertIn('Rapor güncel', self.uret()); self.assertEqual(self.uret('--zorla').count('kaynak='), 3); self.assertEqual([f.read_bytes() for f in ri.DB.parent.glob('index.sqlite.bozuk-*')], [bozuk])

    def test_ayni_dosyanin_kopyasi_bir_kez(self):
        shutil.copy2(self.a / P1 / 'IR_90001.IS2', self.a / P1 / 'IR_90001 (2).IS2')
        with mock.patch.object(fr, 'analyze', side_effect=fr.analyze) as an:
            self.uret()
        self.assertEqual(an.call_count, 3)   # kopya yeniden analiz edilmez
        self.assertEqual(len(self.j()['shots']), 3); self.assertEqual(len(self.j()['kaynaklar']), 4)

    def test_duraklat_ve_devam(self):
        self.r.mkdir(); (self.r / '_duraklat').write_text(''); s = io.StringIO()
        with contextlib.redirect_stdout(s), self.assertRaises(SystemExit) as c:
            self.uret()
        self.assertEqual(c.exception.code, 3); self.assertEqual(self.adlar(), []); self.uret(); self.assertTrue((self.r / 'rapor.json').exists())

    def test_raporun_ortasinda_durursa_eski_pdf_kalir_ama_guncel_sayilmaz(self):
        self.uret(); eski = (self.r / (AD + '.pdf')).read_bytes(); self.esik(_genel=[60, 96, 99])

        def pdf(o, b):
            raise fr.Duraklatildi('PDF')
        self.yama(fr, 'make_pdf', pdf); self.assertRaises(fr.Duraklatildi, self.uret); self.assertEqual((self.r / (AD + '.pdf')).read_bytes(), eski)
        self.assertFalse((self.r / 'rapor.json').exists()); self.yama(fr, 'make_pdf', self.pdf_yaz); self.uret(); self.assertEqual(self.bulgular()[0][1], [('İzle', 95.0)])

    def test_ad_secenekleri(self):
        self.uret(cikti=False); self.assertTrue((self.out / 'Üretim 2 - Deneme Bölgesi - 2 pano - hızlı tarama' / (AD + '.pdf')).exists())   # klasör adı konumdan
        self.uret('--ad', 'Kazan bakımı', '--ad-ek= (ab12cd)', '--parca', '2/3'); self.assertEqual(self.j()['meta']['dosya_adi'], 'Kazan bakımı (ab12cd) - Termal hızlı tarama 2026-12-01 - Part 2')
        self.assertIn('part 2/3', (self.r / 'Kazan bakımı (ab12cd) - Termal hızlı tarama 2026-12-01 - Part 2.html').read_text(encoding='utf-8'))
        self.uret('--ad', 'Yeni', '--zorla'); self.assertEqual({f.split(' - ')[0] for f in self.adlar() if f != 'rapor.json'}, {'Yeni'})   # eski adlı çıktı kalmaz

    def test_liste_dosyasi_ve_limit(self):
        l = self.t / 'l.txt'; l.write_text(f'{P2}\n\n{P3}\n', encoding='utf-8'); s = io.StringIO()
        with contextlib.redirect_stdout(s):
            fr.main(['--liste', str(l), '--kok', str(self.a), '--isci', '1', '--hizli', f'--cikti={self.r}'])
        self.assertEqual([s['panel'] for s in self.j()['shots']], ['Ü2-90002', 'Ü3-91001']); self.assertEqual(self.j()['meta']['konum'], 'Üretim 2 + Üretim 3 - 2 pano')
        self.uret('--limit', '1', '--zorla'); self.assertEqual((len(self.j()['shots']), self.j()['meta']['model_anahtari']), (1, 'hizli|limit1'))
        with self.assertRaises(SystemExit):
            fr.main(['--hizli'])

    def test_yalniz_analiz(self):
        y = self.uret('--yalniz-analiz', kaynak=[f'{P1}/IR_90001.IS2'], cikti=False); sha = re.search(r'^ANALIZ (\w{64})$', y, re.M)[1]
        self.assertTrue((ri.cache_dir(sha) / 'analiz_hizli.json').exists()); self.assertEqual([p.name for p in self.out.glob('*/rapor.json')], [])

    def test_indekse_yazilanlar(self):
        self.uret(); i = ri.Index(); self.addCleanup(i.db.close); r = i.q('SELECT * FROM rapor')[0]
        self.assertEqual((r['ad'], r['cekim'], r['acil'], r['oncelikli'], r['izle']), ('Rapor', 3, 1, 1, 0)); self.assertEqual(len(i.q('SELECT * FROM rapor_oge')), 3)
        self.assertEqual(i.q('SELECT * FROM olcum'), [])   # hızlı tarama, Bulgular sayfasındaki tam ölçümlerin yerini almaz

    def test_supheli_sicaklik(self):
        ortak.is2_yap(self.a / P2 / 'IR_90003.IS2', 70, ((300, 300, 120),)); ortak.is2_yap(self.a / P1 / 'IR_90002.IS2', 30, ((300, 300, 95),), s=5.6); self.uret(); S = {s['file']: s for s in self.j()['shots']}
        x = S['IR_90003.IS2']; self.assertEqual((x['findings'], x['suspect'], x['verified']), ([], True, False)); self.assertIn('Sıcaklık çözümü şüpheli', x['notes'][0])   # karenin en soğuğu 70 °C olamaz
        y = S['IR_90002.IS2']; self.assertEqual((y['findings'][0]['sev'], y['verified']), ('Öncelikli', False)); self.assertTrue(any('DOĞRULANMADI' in n for n in y['notes']))   # doğrulanmamış sıcaklıkta Acil yok


class Parcali(Uretim):
    def setUp(self):
        super().setUp(); self.mb = 1; self.kaynak = [P1.split('/')[0], P3.split('/')[0]]   # 4 çekim, 3 pano → ≈4 MB

    def parcalar(self):
        return sorted(p.name.rsplit(' - ', 1)[1] for p in self.r.glob('* - Part *.pdf'))

    def test_bol(self):
        y = self.uret('--max-mb', '2.5'); self.assertIn('PARCA 2 parça', y); self.assertEqual(self.parcalar(), ['Part 1.pdf', 'Part 2.pdf'])
        ad = self.j()['meta']['dosya_adi']; self.assertTrue((self.r / f'{ad}.pdf').exists()); self.assertEqual(self.pdfler, [ad, f'{ad} - Part 1', f'{ad} - Part 2'])   # tam PDF de kalır
        self.assertEqual(ri.json_oku(self.r / ri.PARCA_ISARET), {'max_mb': 2.5, 'dosyalar': [f'{ad} - Part 1.pdf', f'{ad} - Part 2.pdf']}); self.assertFalse((self.r / '_parcalar').exists())
        self.assertEqual([round((self.r / f'{ad} - Part {i}.pdf').stat().st_size / 1e6) for i in (1, 2)], [2, 2])   # aynı panonun iki çekimi ayrılmaz
        self.assertEqual((self.j()['meta']['parca'], len(self.j()['shots']), len(list(self.r.glob('*.xlsx')))), ('', 4, 1))
        i = ri.Index(); self.addCleanup(i.db.close); self.assertEqual([x['ad'] for x in i.q('SELECT ad FROM rapor')], ['Rapor'])

    def test_guncel_ve_eksik_parca(self):
        self.uret('--max-mb', '2.5'); self.assertIn('Rapor güncel', self.uret('--max-mb', '2.5')); self.assertIn('Rapor güncel', self.uret())
        next(self.r.glob('* - Part 2.pdf')).unlink(); self.assertNotIn('Rapor güncel', self.uret('--max-mb', '2.5')); self.assertEqual(len(self.parcalar()), 2)
        self.uret('--max-mb', '1.5'); self.assertEqual(self.parcalar(), ['Part 1.pdf', 'Part 2.pdf', 'Part 3.pdf'])
        self.uret('--zorla'); self.assertEqual((self.parcalar(), (self.r / ri.PARCA_ISARET).exists()), ([], False))   # parçasız istenince eski parçalar kalmaz

    def test_sinir_altinda_ve_tek_pano(self):
        self.uret('--max-mb', '50'); self.assertEqual((self.parcalar(), (self.r / ri.PARCA_ISARET).exists()), ([], False))
        r = self.r; self.r = self.out / 'Tek'; y = self.uret('--max-mb', '1', kaynak=[P1]); self.assertIn('tek pano bölünemez', y); self.assertEqual(self.parcalar(), [])
        self.assertIn('Rapor güncel', self.uret('--max-mb', '1', kaynak=[P1])); self.r = r


class Yenile(Uretim):
    """Eşik değişince raporun önbellekten yenilenmesi: kayıtlı bütün seçimler korunur; klasör değişmişse kayıtlı çekimlerle yenilenir, güncel sayılmaz."""
    def yenile(self):
        s = io.StringIO(); fr.ESIK = ri.esik_yukle()   # programda ayrı süreçte çalışır: eşik açılışta okunur
        with contextlib.redirect_stdout(s):
            fr.rerender(self.r)
        return s.getvalue()

    def test_secimler_korunur(self):
        self.mb = 1; self.uret('--kapsam', 'K', '--ad', 'Benim', '--ad-ek= (1)', '--excelsiz', '--max-mb', '1.5'); once = self.j()['meta']; self.esik(_genel=[60, 96, 99]); self.yenile(); m = self.j()['meta']
        D = ('imza', 'uretim', 'esik'); self.assertEqual({k: m[k] for k in once if k not in D}, {k: once[k] for k in once if k not in D}); self.assertNotEqual(m['esik'], once['esik']); self.assertNotEqual(m['imza'], once['imza'])
        self.assertEqual(self.bulgular()[0][1], [('İzle', 95.0)]); self.assertEqual((len(list(self.r.glob('*.xlsx'))), len(list(self.r.glob('* - Part *.pdf')))), (0, 2))
        self.assertTrue(ri.guncel_mi(self.r, m['kaynak_yollar'], 'hizli', excel=False, kok=self.a))

    def test_uretim_surerken_degisen_esik(self):   # Özet/Bulgular eski eşiğin satırlarında kalmasın: yeniden sayılması istenir
        f = self.out / '_olcum_imza.txt'; f.write_text('x'); self.uret(); self.assertTrue(f.exists()); asil = fr.draw

        def ciz(*a):
            E = fr.ESIK; self.esik(_genel=[60, 96, 99]); fr.ESIK = E; return asil(*a)
        self.yama(fr, 'draw', ciz); self.uret('--zorla'); self.assertFalse(f.exists()); self.assertNotEqual(self.j()['meta']['esik'], ri.esik_ozeti())

    def test_yalniz_excel_kalir(self):
        self.uret('--pdfsiz', '--limit', '1'); self.esik(_genel=[60, 96, 99]); self.yenile(); self.assertEqual((len(self.j()['shots']), len(list(self.r.glob('*.pdf'))), len(list(self.r.glob('*.xlsx')))), (1, 0, 1))

    def test_yeni_cekim_ya_da_arsiv_yoksa_kayitli_cekimlerle(self):
        self.uret(); kaynak = self.j()['kaynaklar']

        def denetle(sinir, beklenen):
            self.esik(_genel=[60, sinir, 99]); self.assertIn(ri.KAYITTAN, self.yenile()); d = self.j(); self.assertEqual((d['kaynaklar'], d['meta']['imza']), (kaynak, '')); self.assertEqual(self.bulgular()[0][1], [(beklenen, 95.0)])
            self.assertFalse(ri.guncel_mi(self.r, d['meta']['kaynak_yollar'], 'hizli', kok=self.a)); self.assertIn(AD + '.pdf', self.adlar())
        f = ortak.is2_yap(self.a / P2 / 'IR_90010.IS2', 30, ((50, 50, 99),), ek='y'); denetle(96, 'İzle'); f.unlink()
        os.rename(self.a / P1, self.t / 'pano'); denetle(94, 'Öncelikli'); os.rename(self.a, self.t / 'gitti'); denetle(97, 'İzle')
        (ri.cache_dir(self.j()['shots'][0]['sha']) / 'analiz_hizli.json').unlink(); once = self.iz()
        self.esik(_genel=[60, 94, 99]); self.assertRaises(SystemExit, self.yenile); self.assertEqual(self.iz(), once)   # analiz de yoksa rapora dokunulmaz

    def test_bilinmeyen_model_ve_eski_bicim(self):
        self.uret(); d = self.j(); d['meta']['model_anahtari'] = 'B_yok'; (self.r / 'rapor.json').write_text(json.dumps(d), encoding='utf-8'); self.assertRaises(SystemExit, self.yenile)
        (self.r / 'rapor.json').write_text(json.dumps({'meta': {}}), encoding='utf-8'); self.assertRaises(SystemExit, self.yenile)


class Tam(Uretim):
    """Model yerine sahte tespit: 1. panoda sıcak kontaktör + soğuk otomat, hizalama birebir (fotoğraf 1280 → termal 768)."""
    TUR = []

    def setUp(self):
        super().setUp(); self.tespit = ortak.TESPIT; self.det = 0

        def det(im):
            self.det += 1; return list(self.tespit)
        ortak.sahte_model(self, det)

    def test_eleman_bulgusu_ve_indeks(self):
        self.uret(); s = self.j()['shots'][0]; self.assertEqual([(f['sev'], f['eleman'], f['no'], f['tmax']) for f in s['findings']], [('Acil', 'Kontaktör #1', 1, 95.0)])
        self.assertEqual([(d['cls'], d.get('tmax')) for d in s['dets']], [('contactor', 95.0), ('mcb', 30.0), ('mcb_row', None)]); m = self.j()['meta']
        self.assertEqual((m['model'], m['model_anahtari'], m['dosya_adi']), ('T_final + sira', 'T_final+sira', 'Üretim 2 - Deneme Bölgesi - 2 pano - Termal rapor 2026-12-01'))
        i = ri.Index(); self.addCleanup(i.db.close); self.assertEqual([(r['tur'], r['tmax'], r['sev']) for r in i.q('SELECT * FROM olcum WHERE sha=? ORDER BY no', (s['sha'],))], [('contactor', 95, 'Acil'), ('mcb', 30, 'Normal')])
        self.assertEqual({(r['hiza'], r['anahtar']) for r in i.q('SELECT * FROM analiz')}, {('kabul', ri.ANALIZ_SURUM + '|T_final+sira')})

    def test_hizli_ve_tam_karismaz(self):
        self.uret(); n = self.det; self.assertEqual(n, 3); self.assertIn('0 yeni analiz', self.uret('--zorla')); self.assertEqual(self.det, n)
        r, self.r = self.r, self.out / 'H'; self.TUR = ['--hizli']; self.uret(); self.assertEqual(self.bulgular()[0], ('Ü2-90001', [('Acil', 95.0)])); self.assertEqual(self.j()['shots'][0]['dets'], [])
        i = ri.Index(); self.addCleanup(i.db.close); self.assertEqual(len(i.q("SELECT * FROM olcum WHERE tur='contactor'")), 3); self.r = r; self.assertEqual(self.det, n)

    def test_kamera_ekranindan_bulunan(self):
        """Fotoğraf oturmazsa elemanlar kamera ekranında aranır; ekran modeli yalnız o zaman çalışır."""
        import hiza_ek; kez = []

        class Det:
            def __call__(s, im):
                return []

            def ekran(s, im):
                kez.append(im.shape); return [('contactor', [150, 150, 200, 200], .9)]
        ortak.sahte_model(self, Det()); self.yama(fr, 'ekran_doymus', lambda im: False); self.yama(hiza_ek, 'ekran_konumu', lambda e, T, vl=None: (.6, 0, .6, 0))
        self.yama(fr.ta, 'align', lambda v, k, T: dict(status='uyumsuz', reason='x', affine=None, direct=None)); self.yama(hiza_ek, 'ucuncu_deneme', lambda *a: None)
        self.uret(); s = self.j()['shots'][0]; self.assertEqual(kez[0], (480, 640, 3))
        self.assertEqual([(f['sev'], f['eleman'], f['tmax']) for f in s['findings']], [('Acil', 'Kontaktör #1', 95.0)]); self.assertTrue(s['hiza_yaklasik'] and s['ekran'])
        self.assertTrue(s['notes'][0].startswith('Fotoğraf ') and s['notes'][0].endswith('kameranın kendi ekran görüntüsü kullanıldı.')); self.assertNotIn(fr.EKRAN_NOT, s['notes'])

    def test_hizalanamayan(self):
        self.yama(fr.ta, 'align', lambda v, k, T: dict(status='uyumsuz', reason='', affine=None, direct=None)); import hiza_ek
        self.yama(hiza_ek, 'ucuncu_deneme', lambda *a: None); self.uret(); s = self.j()['shots'][0]; self.assertEqual([(f['sev'], f['eleman']) for f in s['findings']], [('Acil', 'S1 · hizalama yok')])
        self.assertEqual(s['dets'], []); self.assertTrue(s['notes'][0].endswith('sıcak yeri göstermeyebilir, ısı görüntüsüne bakın.')); self.assertFalse(any('kendi ekran görüntüsü kullanıldı' in n for n in s['notes']))   # hiç eşleşmeyen: gerçek fotoğraf

    def test_yaklasik_konum(self):
        # üç kademe de kabul edemezse dördüncü kademe (yaklaşık konum) kabul eder: sıcaklıklar atanır, not rapor, Excel ve indekste
        import hiza_ek; cagri = []
        self.yama(fr.ta, 'align', lambda v, k, T: dict(status='belirsiz', reason='', affine=None, direct=None)); self.yama(fr.ta, 'witness_retry', lambda *a: a[3])
        self.yama(hiza_ek, 'ucuncu_deneme', lambda *a: None)
        self.yama(hiza_ek, 'yaklasik_konum', lambda *a: cagri.append(a[3]) or (dict(status='kabul', reason='y', affine=(0.6, 0.0, 0.6, 0.0), yaklasik=True, fit=None, ref=None), {'red': []}))
        self.uret(); s = self.j()['shots'][0]; self.assertEqual([(f['sev'], f['eleman'], f['tmax']) for f in s['findings']], [('Acil', 'Kontaktör #1', 95.0)])
        self.assertEqual((cagri[0], s['align'], s['hiza_yaklasik']), ('belirsiz', 'kabul', True)); self.assertIn(fr.YAKLASIK_NOT, s['notes'])
        self.assertIn('yaklaşık konum: eleman sıcaklıkları yaklaşık', next(self.r.glob('*.html')).read_text(encoding='utf-8'))
        from openpyxl import load_workbook
        wc = load_workbook(next(self.r.glob('*.xlsx')))['Çekimler']; self.assertIn('yaklaşık konum', [c.value for c in wc[2]])
        i = ri.Index(); self.addCleanup(i.db.close); self.assertEqual({(r['hiza'], fr.YAKLASIK_NOT in r['notlar']) for r in i.q('SELECT * FROM analiz')}, {('kabul', True)})

    def test_kabul_cekimde_yaklasik_konum_calismaz(self):
        import hiza_ek; self.yama(hiza_ek, 'yaklasik_konum', lambda *a: self.fail('kabul çekimde çağrıldı'))
        self.uret(); self.assertNotIn('hiza_yaklasik', {k for s in self.j()['shots'] for k in s if s.get(k)})

    def test_elle_eklenen_eleman(self):
        self.tespit = []; self.uret(); sha = self.j()['shots'][0]['sha']; self.assertEqual(self.j()['shots'][0]['findings'][0]['eleman'], 'S1 · eleman tanınamadı')
        i = ri.Index(); self.addCleanup(i.db.close); i.db.execute("INSERT INTO notlar(sha, etiket, metin, olusma) VALUES(?, 'Eksik eleman', 'kutu [150, 150, 200, 200] · tür: Kontaktör (contactor)', 'x')", (sha,)); i.db.commit()
        self.assertNotIn('Rapor güncel', self.uret()); s = self.j()['shots'][0]; self.assertEqual([(f['sev'], f['eleman']) for f in s['findings']], [('Acil', 'Kontaktör #1')]); self.assertIn('elle eklendi', s['findings'][0]['aciklama'])
        self.assertEqual(list(self.j()['meta']['elle']), [sha]); self.assertIn('Rapor güncel', self.uret())
        i.db.execute("UPDATE notlar SET durum='çözüldü'"); i.db.commit(); self.uret(); self.assertEqual(self.j()['shots'][0]['dets'], [])

    def not_ekle(self, i, sha, etiket, metin):
        i.db.execute("UPDATE notlar SET durum='çözüldü'"); i.db.execute("INSERT INTO notlar(sha, etiket, metin, olusma) VALUES(?,?,?,'x')", (sha, etiket, metin)); i.db.commit()

    def test_elle_isaret_bulguyu_saydirmaz_ve_seviye_verir(self):
        """Yanlış alarm / pano dışı / yansıma bulguyu düşürür, seviye verme geçerli olur; rapor yenilenir, iz kalır, geri alınınca döner."""
        import elle
        self.uret(); s = self.j()['shots'][0]; sha = s['sha']; f = s['findings'][0]; ad, t = f['eleman'], f['tmax']; self.assertEqual(f['sev'], 'Acil'); n = len(s['findings'])
        i = ri.Index(); self.addCleanup(i.db.close); say = lambda: {r['sev'] for r in i.q('SELECT sev FROM olcum WHERE sha=? AND eleman=? AND no IS ?', (sha, ad.split(' #')[0] if f['no'] else ad, f['no']))}  # noqa: E731
        for et in elle.KAPATAN:
            self.not_ekle(i, sha, et, f'{ad} ({t} °C, Acil): x'); self.assertNotIn('Rapor güncel', self.uret()); s = self.j()['shots'][0]
            self.assertEqual((len(s['findings']), say()), (n - 1, {'Normal'})); iz = '1 sıcak yer pano dışı, bulgu sayılmadı (elle işaretlendi).' if elle.KAPATAN[et] == 'pano dışı' else 'bulgu sayılmıyor (hesaplanan: Acil)'; self.assertTrue(any(iz in x for x in s['notes']), et)
        self.assertIn('Rapor güncel', self.uret())
        self.not_ekle(i, sha, elle.SEVIYE, f'{ad} ({t} °C, Acil): seviye İzle'); self.uret(); f2 = next(x for x in self.j()['shots'][0]['findings'] if x['tmax'] == t)
        self.assertEqual((f2['sev'], say()), ('İzle', {'İzle'})); self.assertIn('hesaplanan: Acil', f2['aciklama'])
        for et, m in (('Sıcaklık şüpheli', f'{ad} ({t} °C, Acil): x'), ('Yanlış alarm', f'{ad} ({t - 5} °C, Acil): x'), ('Yanlış alarm', 'genel bir not')):   # yalnız bilgi · sıcaklığı tutmayan · satırsız
            self.not_ekle(i, sha, et, m); self.uret(); self.assertEqual((self.j()['shots'][0]['findings'][0]['sev'], say()), ('Acil', {'Acil'}), et)

    def test_ayni_adli_iki_nokta_ayri_ayri_kapanir(self):
        """S9 kapanınca sıradaki nokta S9 adını alır; adı ve sıcaklığı aynı olsa da işaretler birbirinin yerine geçmez."""
        import elle
        k = lambda x, et='Yanlış alarm', s='': elle.karar(et, f'S9 · yer (90.0 °C, Acil) · nokta [{x}, 5]{s}')  # noqa: E731
        self.assertFalse(elle.ayni_satir(k(5), k(300))); self.assertTrue(elle.ayni_satir(k(5), k(5, elle.SEVIYE, ': seviye İzle'))); self.assertTrue(elle.ayni_satir(k(5), elle.karar('Yanlış alarm', 'S9 · yer (90.0 °C, Acil)'))); self.assertFalse(elle.ayni_satir(k(5), None))
        i = ri.Index(); self.addCleanup(i.db.close); [i.db.execute("INSERT INTO notlar(sha, etiket, metin, olusma) VALUES('s','Yanlış alarm',?,'x')", (f'S9 · yer (90.0 °C, Acil) · nokta [{x}, 5]',)) for x in (5, 300)]; i.db.commit(); self.assertEqual(sorted(e['nokta'] for e in elle.hepsi()['s']), [[5, 5], [300, 5]])

    def test_elle_isaret_noktada_yerinden_bulunur(self):
        """Sahipsiz nokta: adı (S sırası) değişse de yeri ve sıcaklığı tutuyorsa işaret geçerli; sınır altındaki tepeye seviye verilebilir."""
        self.tespit = []; self.uret(); s = self.j()['shots'][0]; sha = s['sha']; p = s['spots'][0]; i = ri.Index(); self.addCleanup(i.db.close)
        self.not_ekle(i, sha, 'Yanlış alarm', f"S7 · eski ad ({p['tmax']} °C, Acil) · nokta [{p['x']}, {p['y']}]: x"); self.uret(); self.assertNotIn(p['tmax'], [f['tmax'] for f in self.j()['shots'][0]['findings']])
        self.assertEqual([(r['eleman'], r['sev']) for r in i.q("SELECT * FROM olcum WHERE aciklama LIKE 'elle işaret%'")], [('S7 · eski ad', 'Normal')])
        self.not_ekle(i, sha, 'Yanlış alarm', f"S1 · x ({p['tmax']} °C, Acil) · nokta [{p['x'] + 40}, {p['y']}]: x"); self.uret(); self.assertEqual(self.j()['shots'][0]['findings'][0]['tmax'], p['tmax'])
        an = dict(suspect=False, dets=[], spots=[], peaks=[dict(x=5, y=5, tmax=30.0, dt=2, owner=None)], kararlar=[dict(karar='seviye', sev='Öncelikli', ad='P1', tmax=30.0, nokta=[5, 5])])
        import elle
        elle.karar_isle(an, fr.SEV_ORDER); self.assertEqual((an['spots'][0]['sev'], an['elle_karar'][0]['eski'], 'sev' in an['peaks'][0]), ('Öncelikli', None, False))

    def test_elle_eklenen_is2_okunamazsa_girmis_sayilmaz(self):
        self.tespit = []; self.uret(); sha = self.j()['shots'][0]['sha']; i = ri.Index(); self.addCleanup(i.db.close)
        i.db.execute("INSERT INTO notlar(sha, etiket, metin, olusma) VALUES(?, 'Eksik eleman', 'kutu [150, 150, 200, 200] · tür: Kontaktör (contactor)', 'x')", (sha,)); i.db.commit()
        asil = fr.is2_temp.temperature; kapali = [1]

        def oku(p, *a, **k):
            if kapali:
                raise PermissionError(13, 'dosya açık')
            return asil(p, *a, **k)
        self.yama(fr.is2_temp, 'temperature', oku); self.uret(); self.assertEqual((self.j()['shots'][0]['dets'], self.j()['meta']['elle']), ([], {}))
        kapali.clear(); self.assertNotIn('Rapor güncel', self.uret()); self.assertEqual(len(self.j()['shots'][0]['dets']), 1); self.assertIn('Rapor güncel', self.uret())


class Isci(Uretim):
    def test_kalici_isci(self):
        """Toplu üretimin kullandığı sözleşme: satır satır iş, günlük dosyası, 'SONUC <kod>'."""
        L = [self.t / f'{i}.log' for i in range(3)]; tam = [str(self.a / P1), '--kok', str(self.a), '--isci', '1', '--hizli', f'--cikti={self.r}']; o = io.StringIO()
        isler = [{'argv': tam, 'log': str(L[0])}, {'argv': [str(self.a / 'yok'), '--kok', str(self.a), '--hizli'], 'log': str(L[1])}, {'argv': tam + ['--zorla'], 'log': str(L[2])}]
        self.yama(sys, 'stdin', io.StringIO('\n'.join(map(json.dumps, isler[:2])) + '\n\n'))
        with contextlib.redirect_stdout(o):
            fr.isci_modu()
        self.assertEqual(o.getvalue(), 'SONUC 0\nSONUC 1\n'); self.assertIn('2 çekim (2 yeni', L[0].read_text(encoding='utf-8')); self.assertIn('rapor üretilmedi', L[1].read_text(encoding='utf-8'))
        (self.r / '_duraklat').write_text(''); self.yama(sys, 'stdin', io.StringIO(json.dumps(isler[2]) + '\n')); o = io.StringIO()
        with contextlib.redirect_stdout(o):
            fr.isci_modu()
        self.assertEqual(o.getvalue(), 'SONUC 3\n'); self.assertIn('DURAKLATILDI', L[2].read_text(encoding='utf-8'))


class Okuma(ortak.Gecici):
    """IS2'den sıcaklık okuma: raporun dayandığı sayı."""
    def test_sicaklik(self):
        T, b = fr.is2_temp.temperature(str(ortak.is2_yap(self.t / 'a.IS2', 25, ((200, 100, 88),)))); self.assertEqual(T.shape, (576, 768)); self.assertAlmostEqual(T[100, 200], 88, 1); self.assertAlmostEqual(T[400, 600], 25, 1)
        self.assertEqual((b['extrapolated'], b['bozuk_satir'], b['emissivity']), (False, 0, .95)); self.assertTrue(fr.is2_temp.temperature(str(ortak.is2_yap(self.t / 'b.IS2', s=5.6)))[1]['extrapolated'])

    def test_bozuk_satir(self):
        import numpy as np
        with zipfile.ZipFile(ortak.is2_yap(self.t / 'a.IS2', 25)) as z: ic = dict(fr.is2_temp._fields(z.read('CalTempDataRex.gpbenc')))[4]   # toplu okuma, tek tek okumayla aynı; sayı dışında alan varsa eski yola döner
        no, d = fr.is2_temp._toplu_oku(ic); self.assertEqual(list(zip(no.tolist(), d.tolist())), list(fr.is2_temp._fields(ic)))
        self.assertEqual([x.tolist() for x in fr.is2_temp._toplu_oku(b'\x58' + b'\xff' * 9 + b'\x01')], [[11], [-1]]); self.assertIsNone(fr.is2_temp._toplu_oku(b'\x62\x01\x05')); self.assertIsNone(fr.is2_temp._toplu_oku(ic + b'\x80'))
        p = np.arange(12).reshape(4, 3); p[3, 1] = 32000; o, n = fr.is2_temp.bozuk_onar(p); self.assertEqual((n, o[3].tolist(), o[:3].tolist()), (1, [6, 7, 8], p[:3].tolist())); self.assertEqual(p[3, 1], 32000)


if __name__ == '__main__':
    unittest.main()
