"""Arşiv raporu (toplu_rapor): hangi klasör üretilir, ortak dizin nasıl birleşir, kilitler, baştan sona üretim.
Baştan sona denemelerde rapor motoru aynı süreçte çalışır ve yalnız Excel üretilir (Edge gerekmez)."""
import atexit
import contextlib
import hashlib
import io
import json
import os
import pathlib
import platform
import shutil
import sys
import threading
import time
import unittest
from unittest import mock

from openpyxl import load_workbook

import ortak
import fluke_rapor as fr
import rapor_index as ri
import toplu_rapor as tr

A, B = ortak.A_BOLGE, ortak.B_BOLGE


def yaz(f, d):
    f.parent.mkdir(parents=True, exist_ok=True); f.write_text(d if isinstance(d, str) else json.dumps(d, ensure_ascii=False), encoding='utf-8'); return f


class Ortak(ortak.Gecici):
    def setUp(self):
        super().setUp(); self.h = self.t / 'RAPORLAR' / 'Hızlı tarama'; self.h.mkdir(parents=True); self.uyku = []
        gercek = time.sleep; self.yama(tr.time, 'sleep', lambda s: (self.uyku.append(s), gercek(1 if s == 1 else min(s, .002)))); self.yama(tr, '_SAAT', {})

    def dizin(self, *k):
        yaz(tr.sis(self.h) / '_dizin.json', list(k)); return list(k)

    def kayit(self, birim, ad='r', dosya=True, **k):
        x = {'yol': f'{birim}/{ad}.pdf', 'birim': birim, 'oi': 'i', 'zaman': 100, 'bolumler': 1, 'pano': 2, 'mb': 5, 'max_mb': 15, **k}
        if dosya:
            for b in ('.pdf', '.xlsx'):
                yaz(self.h / birim / (ad + b), 'x')
        return x


class Birimler(Ortak):
    def test_agac(self):
        a = self.t / 'a'
        for y in ('04/B1/P1/1.IS2', '04/B1/P2/1.is2', '04/B2/P3/alt/1.IS2', '02/ADP1/1.IS2', 'tek/1.IS2', '04/_gizli/P/1.IS2', '04/.x/P/1.IS2', 'RAPORLAR/B/P/1.IS2', '04/B1/bos/not.txt'):
            yaz(a / y, 'x')
        G = lambda *k: [(b.relative_to(a).as_posix(), [p.relative_to(a).as_posix() for p in u]) for b, u in tr.birimler(a, k or [''], [a / 'RAPORLAR'])]  # noqa: E731
        self.assertEqual(G(), [('02', ['02/ADP1']), ('04/B1', ['04/B1/P1', '04/B1/P2']), ('04/B2/P3', ['04/B2/P3/alt']), ('tek', ['tek'])])
        self.assertEqual(G('04/B1/P2'), [('04/B1', ['04/B1/P2'])]); self.assertEqual(G('04', '04/B1'), G('04')); self.assertEqual(G('02/ADP1', '04/B2'), [('02', ['02/ADP1']), ('04/B2/P3', ['04/B2/P3/alt'])])

    def test_parcala(self):
        L = []
        for i, n in enumerate((3, 5, 2, 4, 0, 6)):
            d = self.t / 'p' / str(i); d.mkdir(parents=True); L.append(d)
            for k in range(n):
                yaz(d / f'{k}.IS2', '')
        P = lambda s: [[int(d.name) for d, _ in p] for p in tr.parcala(L, s)]  # noqa: E731
        self.assertEqual((P(100), P(10), P(7), P(1)), ([[0, 1, 2, 3, 5]], [[0, 1, 2], [3, 5]], [[0], [1, 2], [3, 5]], [[0], [1], [2], [3], [5]]))   # pano bölünmez, sıra ve toplam korunur
        self.assertEqual(tr.parcala([L[4]], 10), []); self.assertEqual(sum(n for p in tr.parcala(L, 7) for _, n in p), 20)

    def test_kopya_kapsami(self):
        a = self.t / 'a'; b, p = a / '04' / 'B1', [a / '04' / 'B1' / 'P1']; self.assertEqual(tr.kopya_kapsami(a, ['04'], [(b, p)]), ['04/B1']); self.assertEqual(tr.kopya_kapsami(a, ['04/B1/P1'], [(b, p)]), ['04/B1/P1'])

    def test_yalniz_degisen_kopyalanir(self):
        a = self.t / 'a'; f, g = [ortak.is2_yap(x / 'P/IR_1.IS2') for x in (a, tr.ayna_yolu(a))]; n = f.stat().st_size; K = lambda: tr.kopya_ihtiyaci(a, ['P'])['kopyalanacak']; t = f.stat().st_mtime; os.utime(g, (t, t)); self.assertEqual(K(), 0); os.utime(g, (t - 9, t - 9)); self.assertEqual(K(), n); g.unlink(); self.assertEqual(K(), n)

    def test_kopya_bitince_ekran_ilerler(self):   # izleyicinin geç kalan son sayımı "kopyalanıyor" kaydını geri açmasın (29.12.2026)
        a = self.t / 'a'; f = ortak.is2_yap(a / 'P/IR_1.IS2'); (tr.ayna_yolu(a) / 'P').mkdir(parents=True); sayiyor, birak, gercek = threading.Event(), threading.Event(), tr.is2_bilgi; d, izler = {}, []

        def bilgi(y):
            if threading.current_thread() is not threading.main_thread():
                izler.append(threading.current_thread()); sayiyor.set(); birak.wait(20)
            return gercek(y)
        self.yama(tr, 'is2_bilgi', bilgi); self.yama(tr, '_liste_isleri', lambda *x: [])
        self.yama(tr, '_robocopy', lambda *x, **k: (sayiyor.wait(20), shutil.copy2(f, tr.ayna_yolu(a) / 'P'), 0)[-1])
        self.assertEqual(tr.yerel_kopyala(a, ['P'], [], self.h, lambda x: None, d, lambda: None, 'tam'), tr.ayna_yolu(a))
        self.assertTrue(izler); birak.set(); izler[0].join(20); self.assertNotIn('kopya', d)

    def test_rapor_tahmini(self):   # onay penceresi: dosya sayısı üretimin kendi bölme kuralıyla, boyut klasörün önceki PDF'lerinden
        a = self.t / 'a'
        for b, k, c in (('B1', 3, 40), ('B2', 1, 10), ('B3', 1, 20)):
            for p in range(k):
                for i in range(c):
                    yaz(a / b / f'P{p}' / f'{i}.IS2', '')
        g = tr.birimler(a, ['']); dz = [self.kayit('B1', 'r1', mb=4, n_is2=100), self.kayit('B1', 'r2', mb=6, n_is2=100), self.kayit('B2', mb=3, n_is2=10)]; T = lambda d, mb=15: tr.rapor_tahmini(g, a, d, 'tam', mb)
        self.assertEqual(T(dz), {'dosya': 4, 'mb': 19}); self.assertEqual(T([]), {'dosya': 4, 'mb': 16})   # 120 × 0,1 + 10 × 0,3 + ilk kez üretilen 20 × ortanca 0,2; kayıt yoksa 150 × 0,11 = 16,5 (yuvarlanır)
        self.assertEqual(T(dz, 99)['dosya'], 3); self.assertEqual(T(dz)['dosya'], sum(len(tr.parcala(u, tr.bolum_siniri('tam', 15))) for _, u in g))

    def test_sabit_adlar(self):   # değişirse kilitler, kayıtlar ve çalışma klasörleri bulunamaz
        self.assertEqual((tr.birim_ozeti('04/B1'), tr.birim_ozeti('04\\B1')), ('6d84d99dee5e',) * 2); self.assertEqual(tr.sis('x').name, '_sistem')
        self.assertEqual(tr.dokum_yolu(self.h, '04/B1'), self.h / '_sistem' / '_kaynak' / '6d84d99dee5e.json')


class Hazir(Ortak):
    """paylasilan_hazir: ortak klasördeki rapor yeniden üretilmeli mi?"""
    def h_(self, *k, oi='i', bicim=('.pdf', '.xlsx'), **kw):
        return bool(tr.paylasilan_hazir(self.h, 'G/B', oi, bicim, dz=list(k), **kw))

    def test_kosullar(self):
        x = self.kayit('G/B'); self.assertTrue(self.h_(x, self.kayit('G/C', oi='eski'))); self.assertFalse(self.h_(x, oi='baska')); self.assertFalse(self.h_()); self.assertFalse(self.h_(self.kayit('G/C')))
        self.assertTrue(self.h_(x, en_erken=100)); self.assertFalse(self.h_(x, en_erken=101))
        (self.h / 'G/B/r.xlsx').unlink(); self.assertFalse(self.h_(x)); self.assertTrue(self.h_(x, bicim=('.pdf',)))

    def test_panonun_bolumu(self):
        # Bölünmüş raporda pano sayfası yalnız panonun bulunduğu dosyayı göstermeli (on dosyanın onu birden değil)
        a, b, c = self.kayit('G/B', 'r1', bolum=1, bolumler=2), self.kayit('G/B', 'r2', bolum=2, bolumler=2), self.kayit('G/C', 'r3'); y = {'G/B/P2'}
        R = lambda *L: [x['yol'] for x, _ in tr.panonun_raporlari(L, y)]
        self.assertEqual(R((a, ['G/B/P1']), (b, ['G/B/P2']), (c, None)), ['G/B/r2.pdf'])
        self.assertEqual(R((a, None), (b, ['G/B/P2'])), ['G/B/r1.pdf', 'G/B/r2.pdf'])   # içeriği bilinmeyen bölüm: hepsi
        self.assertEqual(R((a, ['G/B/P1']), (b, ['G/B/P3'])), ['G/B/r1.pdf', 'G/B/r2.pdf'])   # klasör adı değişmiş: gizlenmez
        self.assertEqual(R((self.kayit('G', 'kok'), None), (a, ['G/B/P2'])), ['G/B/r1.pdf'])   # fabrikanın kök raporu alandaki panoya bağlanmaz
        self.assertEqual(tr.bolum_klasorleri({**a, 'klasorler': ['G/B/P1']}, 'tam'), ['G/B/P1']); self.assertIsNone(tr.bolum_klasorleri({**a, 'pc': 'baska-pc'}, 'tam'))

    def test_bolumler(self):
        a, b = self.kayit('G/B', 'r1', bolumler=2), self.kayit('G/B', 'r2', bolumler=2); self.assertTrue(self.h_(a, b)); self.assertFalse(self.h_(a)); self.assertFalse(self.h_(a, {**b, 'oi': 'eski'}))

    def test_pdf_siniri(self):
        x = lambda **k: self.h_(self.kayit('G/B', **k), max_mb=10)  # noqa: E731
        self.assertEqual((x(mb=11.5), x(mb=11.6), x(mb=20, pano=1), x(mb=20, max_mb=10), x(mb=20, max_mb=None and 0 or 11)), (True, False, True, True, False))
        self.assertTrue(self.h_(self.kayit('G/B', mb=99), max_mb=10, bicim=('.xlsx',)))   # yalnız Excel istendiyse PDF boyutu önemsiz

    def test_ad_degisimi(self):
        im = {'liste': 'L1', 'secim': ''}; self.assertTrue(self.h_(self.kayit('G/B', im=im), im=im)); self.assertFalse(self.h_(self.kayit('G/B', im=im), im={**im, 'liste': 'L2'})); self.assertFalse(self.h_(self.kayit('G/B', im=im), im={**im, 'secim': 's'}))
        self.assertTrue(self.h_(self.kayit('G/B', im=im), im={**im, 'liste': ''})); self.assertTrue(self.h_(self.kayit('G/B'), im=im))   # liste şimdi okunamıyor / eski kayıt: değişmiş sayılmaz
        self.assertEqual(tr.ad_degisen({'im': im}, {'liste': 'x', 'secim': 'y'}), ['liste', 'secim'])

    def test_uretilecekler(self):
        a = ortak.arsiv_yap(self.t / 'a'); bl = tr.birimler(a, ['']); U = lambda **k: [b.name for b, _ in tr.uretilecekler(a, bl, self.h, 'hizli', ['.pdf'], 15, **k)]  # noqa: E731
        self.assertEqual(U(), ['90- DENEME BÖLGESİ', '91- ÖRNEK BÖLGESİ'])
        self.dizin(*[self.kayit(b.relative_to(a).as_posix(), oi=tr.ortak_imza(a, u, 'hizli'), im=tr.parca_imza(a, u)) for b, u in bl]); self.assertEqual(U(), []); self.assertEqual(len(U(zorla=True)), 2)
        ortak.is2_yap(a / B / 'Ü3-91001' / 'IR_99.IS2', ek='y'); self.assertEqual(U(), ['91- ÖRNEK BÖLGESİ']); yaz(tr.sis(self.h) / '_dizin.json', '[{'); self.assertEqual(len(U()), 2)   # dizin okunamazsa güvenli taraf


    def test_yazilmamis_bicim_guncel_sayilmaz(self):   # PDF/Excel'den biri kapalıyken yenilenen klasörde ötekinin eski dosyası "güncel" görünüyordu (30.12.2026)
        x = self.kayit('G/B'); p, e = [(self.h / x['yol']).with_suffix(s) for s in ('.pdf', '.xlsx')]; self.assertTrue(self.h_(x)); self.assertFalse(self.h_({**x, 'bicim': ['.pdf']})); self.assertTrue(self.h_({**x, 'bicim': ['.pdf']}, bicim=('.pdf',)))
        self.assertTrue(self.h_({**x, 'bicim': ['.pdf', '.xlsx']})); os.utime(e, (1e9, 1e9)); os.utime(p, (1e9 + 9000, 1e9 + 9000)); self.assertFalse(self.h_(x)); self.assertTrue(self.h_(x, bicim=('.pdf',)))   # kaydı eski: dosya zamanları


class Dizin(Ortak):
    def test_birlestir(self):
        a, b, c = self.kayit('G/A'), self.kayit('G/B'), self.kayit('G/C', dosya=False); self.dizin(a, b, c); y = self.kayit('G/B', 'yeni', zaman=200)
        self.assertEqual(tr.dizin_birlestir(self.h, [y]), [a, y]); self.assertEqual(tr.dizin_oku(self.h), [a, y])   # öteki klasör korunur, dosyası silinmiş kayıt atılır
        self.assertEqual(sorted(p.name for p in tr.sis(self.h).iterdir()), ['_dizin.json', '_dizin.yedek.json']); self.assertEqual(tr.KISA_KILITLER, set())

    def test_okunamazsa_dokunmaz(self):   # ağda 45 rapor → 1 rapor olmuştu
        f = yaz(tr.sis(self.h) / '_dizin.json', '[{"yol": '); self.assertRaises(OSError, tr.dizin_oku, self.h); self.assertIsNone(tr.dizin_birlestir(self.h, [self.kayit('G/B')]))
        self.assertEqual(f.read_text(encoding='utf-8'), '[{"yol": '); self.assertFalse((tr.sis(self.h) / '_dizin.kilit').exists()); f.unlink(); self.assertEqual(tr.dizin_oku(self.h), [])

    def test_ag_hatasinda_kayit_silinmez(self):
        a = self.kayit('G/A', dosya=False); self.dizin(a); self.yama(tr.os, 'stat', self.hata_ver(tr.os.stat, 'r.pdf')); self.assertEqual(tr.dizin_birlestir(self.h, [self.kayit('G/B')])[0], a)

    @staticmethod
    def hata_ver(asil, son):
        def f(p, *a, **k):
            if str(p).endswith(son):
                raise OSError(59, 'ağ')
            return asil(p, *a, **k)
        return f

    def test_baskasinin_kilidi(self):
        dk = yaz(tr.sis(self.h) / '_dizin.kilit', {'pc': 'BASKA', 'pid': 1}); tr.dizin_birlestir(self.h, [self.kayit('G/B')]); self.assertTrue(dk.exists()); self.assertGreaterEqual(sum(self.uyku), 59)

    def test_eski_kayitta_birim_yok(self):
        self.assertEqual((tr.birim_of({'yol': 'G/B/r.pdf'}), tr.birim_of({'yol': 'G/B/r.pdf', 'birim': 'X'})), ('G/B', 'X'))

    def test_liste_sayfasi(self):
        x = lambda b, **k: self.kayit(b, **{'grup': 'G', 'alan': b[2:], 'bolum': 1, 'cekim': 3, 'Acil': 1, 'Öncelikli': 0, 'İzle': 2, 'zaman': time.time(), **k})  # noqa: E731
        self.dizin(x('G/A&b', pc='ORNEK-PC', kullanici='a&b', degisim={'tur': 'guncel', 'neden': '1 yeni çekim', 'once': {'Acil': 0, 'cekim': 2}, 'once_zaman': 1}), x('G/B', bolumler=2)); self.assertTrue(tr.dizin_tazele(self.h, 'hizli')); self.assertFalse(tr.dizin_tazele(self.h, 'hizli'))
        s = (self.h / 'Dizin.html').read_text(encoding='utf-8')
        for p in ('ORNEK-PC (a&amp;b)</div>', '<th>Üretildi</th>', 'G/A&amp;b/r.pdf', 'B · part 1/2', '1 yeni çekim', 'Acil 0→1', '>2</td><td style="color:#1b1e24">4</td><td style="color:#1b1e24">6</td><td style="color:#c62828">2</td>', f'content="{tr.DIZIN_SURUM}"'):
            self.assertIn(p, s)
        yaz(self.h / 'Dizin.html', 'eski biçim'); self.assertTrue(tr.dizin_tazele(self.h, 'hizli'))
        yaz(tr.sis(self.h) / '_liste_adi.txt', 'Benim'); tr.dizin_tazele(self.h, 'hizli', True); self.assertEqual([p.name for p in self.h.glob('*.html')], ['Rapor listesi - Benim.html'])


class Kilit(Ortak):
    def test_tek_sahip(self):
        k = tr.sis(self.h) / '_kilit' / 'x.json'; k.parent.mkdir(parents=True); self.assertIsNone(tr.kilit_al(k, {'birim': 'G'})); x = tr.kilit_oku(k)
        self.assertEqual((x['pc'], x['pid'], x['birim']), (platform.node(), os.getpid(), 'G')); self.assertEqual(tr.kilit_al(k)['pid'], os.getpid())
        t = time.time() - tr.KILIT_OMUR - 30; os.utime(k, (t, t)); self.assertIsNone(tr.kilit_oku(k)); self.assertIsNone(tr.kilit_al(k)); self.assertEqual(len(list((tr.sis(self.h) / '_kapanan').iterdir())), 1)   # sahipsiz kalan silinmez, kenara alınır
        t = time.time() - tr.KILIT_OMUR + 60; os.utime(k, (t, t)); self.assertIsNotNone(tr.kilit_oku(k))

    def test_terk_edilen(self):
        k = yaz(tr.sis(self.h) / '_kilit' / 'x.json', {'pc': 'BASKA', 'pid': 7}); self.assertEqual(tr.kilit_al(k)['pc'], 'BASKA'); yaz(tr.terk_yolu(self.h, 'BASKA', 7), '{}'); self.assertIsNone(tr.kilit_al(k)); self.assertEqual(tr.kilit_oku(k)['pc'], platform.node())

    def test_devralinan_kilit_silinmez(self):   # uzun uykudan dönen bilgisayar
        f = self.t / '_kilit' / 'k.json'; f.parent.mkdir(exist_ok=True); f.write_text(json.dumps({'pc': 'BASKA', 'pid': 5}), encoding='utf-8'); tr.kilit_birak(f); self.assertTrue(f.exists())
        f.write_text(json.dumps({'pc': tr.platform.node(), 'pid': os.getpid()}), encoding='utf-8'); tr.kilit_birak(f); self.assertFalse(f.exists())

    def test_eski_surum_kilidi(self):
        k = yaz(tr.sis(self.h) / '_kilit.json', {'pc': 'BASKA', 'pid': 7}); self.assertFalse(tr.eski_kilit(k)['bende']); self.assertIn('hata', tr.eski_durdur(k)); self.assertTrue(k.exists())
        yaz(k, {'pc': platform.node(), 'pid': 999999999}); self.assertIsNone(tr.eski_kilit(k)); self.assertFalse(k.exists())
        import psutil
        for cmd, var in ((['python', 'baska.py'], False), (['python', r'C:\p\toplu_rapor.py', '--tam'], True)):   # numara toplu üretim değilse durdurulmaz
            self.yama(psutil, 'Process', lambda n: mock.Mock(cmdline=lambda: cmd, is_running=lambda: True, create_time=lambda: 5)); self.assertEqual(bool(tr.eski_surec(7)), var); self.assertIsNone(tr.eski_surec(7, 5000))

    def test_saat_farki(self):   # bilgisayarın saati 1 saat ileri: başkasının taze kilidi bayat sayılmaz
        k = yaz(tr.sis(self.h) / 'k.json', {'pc': 'BASKA'}); g = time.time; self.yama(tr.time, 'time', lambda: g() + 3600); self.assertIsNotNone(tr.kilit_oku(k))


class Dosya(Ortak):
    def test_kopyala_atomik(self):
        a, h = yaz(self.t / 'a.pdf', 'yeni'), self.h / 'b.pdf'; self.assertTrue(tr.kopyala_atomik(a, h)); yaz(h, 'eski'); self.assertFalse(tr.kopyala_atomik(a, h, ustune=False)); self.assertEqual(h.read_text(), 'eski')
        os.utime(a, (ortak.ZAMAN,) * 2); self.assertTrue(tr.kopyala_atomik(a, h)); self.assertEqual(h.read_text(), 'yeni'); self.assertEqual(h.stat().st_mtime, ortak.ZAMAN); self.assertFalse(tr.kopyala_atomik(self.t / 'yok', h, deneme=2)); self.assertEqual((h.read_text(), [p.name for p in self.h.iterdir()]), ('yeni', ['b.pdf']))
        self.assertIn('yazılamadı', tr.KOPYA_NEDEN.metin)

    def test_acik_dosyanin_uzerine_yazilamaz(self):
        a, h = yaz(self.t / 'a.pdf', 'yeni'), yaz(self.h / 'b.pdf', 'eski'); self.yama(tr.os, 'replace', side_effect=PermissionError(13, 'açık')); self.assertFalse(tr.kopyala_atomik(a, h))
        self.assertEqual((h.read_text(), [p.name for p in self.h.iterdir()]), ('eski', ['b.pdf'])); self.assertIn('açık olduğu için', tr.KOPYA_NEDEN.metin)

    def test_uzun_yol(self):
        self.assertEqual(tr.uzun('C:/a/b'), 'C:\\a\\b'); y = 'C:\\' + 'a' * 250; self.assertEqual(tr.uzun(y), '\\\\?\\' + y); self.assertEqual(tr.uzun('\\\\s\\p\\' + 'a' * 250), '\\\\?\\UNC\\s\\p\\' + 'a' * 250)

    def test_kaynak_farki(self):
        a = ortak.arsiv_yap(self.t / 'a'); u = [a / A]; e = tr.kaynak_dokum(a, u); self.assertEqual(sorted(e), [f'{A}/Ü2-90001/IR_90001.IS2', f'{A}/Ü2-90001/IR_90002.IS2', f'{A}/Ü2-90002/IR_90003.IS2'])
        tr.dokum_yaz(self.h, A, 'k1', e); os.utime(a / A / 'Ü2-90001/IR_90001.IS2', (5, 5)); (a / A / 'Ü2-90002/IR_90003.IS2').unlink(); yaz(a / A / 'Ü2-90002/y.IS2', '1'); f = tr.dokum_fark(self.h, A, 'k1', tr.kaynak_dokum(a, u))
        self.assertEqual({k: [x.rsplit('/', 1)[1] for x in v] for k, v in f.items()}, {'yeni': ['y.IS2'], 'degisen': ['IR_90001.IS2'], 'silinen': ['IR_90003.IS2']}); self.assertEqual(tr.fark_yazi(f), ['1 yeni çekim', '1 çekim dosyası değişti', '1 çekim kaldırıldı'])
        self.assertIsNone(tr.dokum_fark(self.h, A, 'k2', {})); self.assertIsNone(tr.dokum_fark(self.h, 'yok', 'k1', {}))

    def test_eski_duzen_tasinir(self):
        yaz(self.h / '_dizin.json', '[1]'); yaz(self.h / '_uretim_gunlugu.txt', 'eski\n'); yaz(tr.sis(self.h) / '_uretim_gunlugu.txt', 'yeni\n'); yaz(self.h / 'G/r.pdf', 'x'); self.assertEqual(sorted(tr.sistem_tasi(self.h)), ['_dizin.json', '_uretim_gunlugu.txt'])
        self.assertEqual(((tr.sis(self.h) / '_dizin.json').read_text(), (tr.sis(self.h) / '_uretim_gunlugu.txt').read_text(), (self.h / 'G/r.pdf').read_text()), ('[1]', 'eski\nyeni\n', 'x')); self.assertEqual(tr.sistem_tasi(self.h), [])
        yaz(self.h / '_kilit.json', '{}'); yaz(tr.sis(self.h) / '_calisanlar' / 'x.json', '{}'); self.assertEqual(tr.sistem_tasi(self.h), [])   # üretim sürerken dokunulmaz



class Degisim(unittest.TestCase):
    def x(self, **k):
        return {'zaman': 200, 'oi': 'i2', 'ki': 'k1', 'n_is2': 4, 'cekim': 4, 'pano': 2, 'Acil': 1, 'im': {'esik': 'e', 'surum': 's', 'liste': 'l', 'secim': ''}, **k}

    def d(self, yeni, eski, **k):
        L = [self.x(**yeni)]; tr.degisim_isle(L, [self.x(**{'zaman': 100, 'oi': 'i1', **e}) for e in eski], **k); return L[0].get('degisim', {}).get('neden'), L[0]['zaman']

    def test_ureten_bilgisayar(self):
        self.assertEqual([tr.ureten(x) for x in ({}, {'pc': 'A'}, {'pc': 'A', 'kullanici': 'b'})], ['', 'A', 'A (b)'])
        L = [self.x(pc='YENI', kullanici='y')]; tr.degisim_isle(L, [self.x(zaman=100, pc='ESKI', kullanici='e')]); self.assertEqual((L[0]['zaman'], tr.ureten(L[0])), (100, 'ESKI (e)'))   # içerik aynı: eski üretim geçerli
        L = [self.x(pc='YENI')]; tr.degisim_isle(L, [self.x(zaman=100, ki='k0', pc='ESKI')]); self.assertEqual(tr.ureten(L[0]), 'YENI')

    def test_nedenler(self):
        d, im = self.d, self.x()['im']; self.assertEqual(d({}, []), ('İlk kez üretildi', 200))
        self.assertEqual(d({'ki': 'k2', 'n_is2': 6}, [{}])[0], '2 yeni çekim eklendi'); self.assertEqual(d({'ki': 'k2', 'n_is2': 3}, [{}])[0], '1 çekim kaldırıldı'); self.assertEqual(d({'ki': 'k2'}, [{}])[0], 'bazı çekim dosyaları değişti')
        self.assertEqual(d({'ki': 'k2', 'n_is2': 5}, [{}], cekim_fark={'yeni': [1, 2], 'degisen': [], 'silinen': [3]})[0], '2 yeni çekim; 1 çekim kaldırıldı')
        self.assertEqual(d({'im': {**im, 'esik': 'x', 'surum': 'y'}}, [{}])[0], 'eşikler değişti; program sürümü değişti'); self.assertEqual(d({'im': {**im, 'liste': 'x'}}, [{}])[0], 'pano listesi (Excel) değişti')
        self.assertEqual(d({}, [{'oi': 'i2'}], zorla=True)[0], 'yeniden üretimi zorlandı'); self.assertEqual(d({'im': None}, [{'im': None}])[0], 'eşikler, ayarlar ya da program sürümü değişti')

    def test_ayni_icerik_yeni_gorunmez(self):
        self.assertEqual(self.d({}, [{'oi': 'i2'}]), (None, 100)); self.assertEqual(self.d({'Acil': 2}, [{'oi': 'i2'}])[1], 200)

    def test_analiz_ozeti(self):
        Z = tr.analiz_ozeti
        self.assertEqual([Z(x) for x in ('3 çekim (3 yeni analiz, 0 önbellekten, 0 ortak arşivden; analiz 12 s), 14 s', '3 çekim (0 yeni analiz, 2 önbellekten, 1 ortak arşivden; analiz 0 s)', '(1 yeni analiz, 2 önbellekten, 0 ortak arşivden; analiz 4 s)', 'x')],
                         [' · 3 yeni analiz (12 s)', ' · analiz zaten vardı, atlandı (2 önbellekten, 1 ortak arşivden)', ' · 1 yeni analiz (4 s), kalanı 2 önbellekten', ''])


class Motor:
    """toplu_rapor'un başlattığı kalıcı işçi yerine geçer: aynı satır sözleşmesi, aynı süreçte."""
    def __init__(self, once=None, sonra=None):
        self.isler = []; self.once = once; self.sonra = sonra; self.pid = 0; self.stdin = self.stdout = self

    def poll(self):
        return None

    def write(self, s):
        self.s = s

    def flush(self):
        pass

    close = kill = flush

    def wait(self, *a):
        return 0

    def __iter__(self):
        x = json.loads(self.s); self.isler.append(x['argv'][x['argv'].index('--kapsam') + 1])
        if self.once:
            self.once(self.isler[-1], pathlib.Path(x['argv'][x['argv'].index('--cikti') + 1]))
        x['argv'] += ['--isci', '1']; o, g = io.StringIO(), sys.stdin; sys.stdin = io.StringIO(json.dumps(x) + '\n')
        try:
            with contextlib.redirect_stdout(o):
                fr.isci_modu()
        finally:
            sys.stdin = g
        if self.sonra:
            self.sonra()
        return iter(o.getvalue().splitlines(True))


class BastanSona(Ortak):
    def setUp(self):
        super().setUp(); ortak.sicaklik_hatirla(self); ortak.hafif_gorsel(self, excel=self._testMethodName == 'test_yalniz_degisen_uretilir'); self.a = ortak.arsiv_yap(self.t / 'arsiv'); self.r = self.a / 'RAPORLAR'; self.h = self.r / 'Hızlı tarama'
        self.yama(fr, 'EXCEL', True); self.yama(fr, 'PDF', True); self.yama(fr, 'DURAKLAT', None); self.yama(fr, 'ESIK', fr.ESIK); self.yama(atexit, 'register', lambda f, *a: f)
        p = mock.patch.dict(os.environ); p.start(); self.addCleanup(p.stop); os.environ.pop('FLUKE_ORTAK_ANALIZ', None)

    def calistir(self, *ek, once=None, sonra=None):
        m = Motor(once, sonra); self.yama(tr.subprocess, 'Popen', lambda *a, **k: m); self.yama(sys, 'argv', ['x', '--arsiv', str(self.a), '--pdfsiz', '--paralel', '1', *ek]); s = io.StringIO()
        with contextlib.redirect_stdout(s):
            tr.main()
        self.y = s.getvalue(); return m.isler

    def raporlar(self):
        return sorted(p.relative_to(self.h).as_posix() for p in self.h.rglob('*.xlsx'))

    def temiz(self):
        S = tr.sis(self.h); self.assertEqual([p for p in [*(S / '_kilit').glob('*'), *S.glob('_dizin.kilit'), *S.glob('_durdur_*'), *self.r.rglob('*.yaziliyor')]], [])

    def test_ilk_uretim_sonra_guncel(self):
        kaynak = {p: p.read_bytes() for p in self.a.rglob('*') if p.is_file()}; self.assertEqual(self.calistir(), [A, B]); self.assertIn('BITTI 2 rapor', self.y); self.temiz()
        self.assertEqual({p: p.read_bytes() for p in kaynak}, kaynak); self.assertEqual(self.raporlar(), [f'{A}/Üretim 2 - Deneme Bölgesi - 2 pano - Termal hızlı tarama 2026-12-01.xlsx', f'{B}/Üretim 3 - Örnek Bölgesi - Ü3-91001 - Termal hızlı tarama 2026-12-01.xlsx'])
        d = tr.dizin_oku(self.h); self.assertEqual([{k: x[k] for k in ('birim', 'grup', 'alan', 'bolum', 'bolumler', 'pano', 'cekim', 'Acil', 'Öncelikli', 'İzle', 'n_is2', 'elle')} for x in d],
            [dict(birim=A, grup=A.split('/')[0], alan=A.split('/')[1], bolum=1, bolumler=1, pano=2, cekim=3, Acil=1, Öncelikli=1, İzle=0, n_is2=3, elle={}),
             dict(birim=B, grup=B.split('/')[0], alan=B.split('/')[1], bolum=1, bolumler=1, pano=1, cekim=1, Acil=0, Öncelikli=0, İzle=1, n_is2=1, elle={})])
        self.assertEqual({x['degisim']['neden'] for x in d}, {'İlk kez üretildi'}); self.assertEqual(d[0]['oi'], tr.ortak_imza(self.a, [self.a / A], 'hizli')); self.assertTrue((self.h / 'Dizin.html').exists())
        once = (d, {p: p.stat().st_mtime_ns for p in self.h.rglob('*.xlsx')}); self.assertEqual(self.calistir(), []); self.assertIn('yeniden üretilmedi', self.y); self.assertEqual((tr.dizin_oku(self.h), {p: p.stat().st_mtime_ns for p in self.h.rglob('*.xlsx')}), once)
        self.assertEqual(self.calistir('--zorla'), [A, B]); self.assertEqual(self.calistir(B, '--zorla'), [B]); self.assertEqual(len(tr.dizin_oku(self.h)), 2)   # tek klasör üretimi ötekini listeden düşürmez

    def test_yalniz_degisen_uretilir(self):
        self.calistir(); ortak.is2_yap(self.a / B / 'Ü3-91001/IR_90011.IS2', 30, ((99, 99, 92),), ek='y'); self.assertEqual(self.calistir(), [B]); x = next(x for x in tr.dizin_oku(self.h) if x['birim'] == B)
        self.assertEqual((x['cekim'], x['Acil'], x['degisim']['neden'], x['degisim']['once']['cekim']), (2, 1, '1 yeni çekim', 1)); w = load_workbook(self.h / x['yol']); self.assertEqual(len(list(w['Çekimler'].values)), 3)
        ri.ESIK_KULLANICI.write_text(json.dumps({'siniflar': {'_genel': {'mutlak': [60, 96, 99]}}}), encoding='utf-8'); self.assertEqual(self.calistir(), [A, B]); self.assertEqual([(x['Acil'], x['degisim']['neden']) for x in tr.dizin_oku(self.h)], [(0, 'eşikler değişti')] * 2)

    def bolumlu(self):
        self.yama(tr, 'bolum_siniri', lambda m, mb: 2); self.calistir(A); self.assertEqual([(x['bolum'], x['Acil']) for x in tr.dizin_oku(self.h)], [(1, 1), (2, 0)]); ortak.is2_yap(self.a / A / 'Ü2-90002/IR_90012.IS2', ek='z')

    def test_acik_bolum_listeden_dusmez(self):   # bir bölümü açıkken yenilenen raporda o bölümün Acil'i sayılardan düşüyordu (30.12.2026)
        self.bolumlu(); asil = os.replace

        def degistir(a, b):
            if 'Part 1' in str(b) and str(self.h) in str(b):
                raise PermissionError(13, 'açık')
            return asil(a, b)
        with mock.patch.object(os, 'replace', degistir):
            self.calistir(A)
        self.assertEqual([(x['bolum'], x['Acil'], bool(x['oi'])) for x in sorted(tr.dizin_oku(self.h), key=lambda x: x['bolum'])], [(1, 1, False), (2, 0, True)]); self.assertIn('açık olduğu için', self.y)
        s = ortak.durum_kur(self, self.a, True); import arayuz_ortak as ao; ao.ayar_yaz(pdf=False, excel=True); s._eks = {}; self.assertIn('bir dosyası son üretimde yazılamadı (açık olabilir)', next(x['ne'] for x in s._toplu_eksik_hesap('hizli')['birimler'] if x['birim'] == A))
        self.assertEqual(set(self.calistir(A)), {A}); self.assertEqual([(x['bolum'], x['Acil'], bool(x['oi'])) for x in tr.dizin_oku(self.h)], [(1, 1, True), (2, 0, True)])

    def test_silinemeyen_eski_dosya_listeyi_engellemez(self):
        self.calistir(A); f, = (self.h / A).glob('*.xlsx'); asil = pathlib.Path.unlink; self.yama(tr, 'bolum_siniri', lambda m, mb: 2); ortak.is2_yap(self.a / A / 'Ü2-90002/IR_90012.IS2', ek='z')

        def sil(p, *a, **k):
            if p == f:
                raise PermissionError(13, 'açık')
            return asil(p, *a, **k)
        with mock.patch.object(pathlib.Path, 'unlink', sil):
            self.calistir(A)
        self.assertEqual(len(tr.dizin_oku(self.h)), 2); self.assertIn('silinemedi', self.y); self.assertNotIn('HATA', self.y)

    def test_duraklatilan_yeniden_uretim_surdurulunce_kalanlar_da_yenilenir(self):
        self.calistir(); d = tr.durdur_yolu(self.h, tr.platform.node()); time.sleep(.05); t = time.time(); time.sleep(.05); L = self.calistir('--zorla', sonra=d.touch); self.assertEqual(len(L), 1)
        self.assertEqual(self.calistir('--zorla', '--en-erken', str(t)), [b for b in (A, B) if b not in L]); self.assertEqual(self.calistir('--zorla', '--en-erken', str(t)), [])

    def test_acilirken_basilan_duraklat_kaybolmaz(self):
        import pano_secim; d = tr.durdur_yolu(self.h, tr.platform.node()); self.yama(pano_secim, 'esitle', lambda k: (d.parent.mkdir(parents=True, exist_ok=True), d.touch())); self.assertEqual(self.calistir(), []); self.assertIn('DURDURULDU', self.y)
        self.yama(pano_secim, 'esitle', lambda k: None); d.touch(); os.utime(d, (1e9, 1e9)); self.assertEqual(self.calistir(), [A, B])   # önceki çalıştırmadan kalan istek yok sayılır

    def test_kokteki_cekimde_elle_isaret(self):
        a = self.a = self.t / 'duz'; self.h = a / 'RAPORLAR' / 'Hızlı tarama'; f = ortak.is2_yap(a / 'IR_1.IS2', 30, ((200, 200, 95),), ek='1'); e = os.getcwd(); os.chdir(a); self.addCleanup(os.chdir, e); self.assertEqual(self.calistir(), ['.'])
        i = ri.Index(); self.addCleanup(i.db.close); i.db.execute("INSERT INTO notlar(sha, etiket, metin, olusma) VALUES(?,'Yanlış alarm','S1 · sıcak bölge (95.0 °C, Acil): x','x')", (hashlib.sha256(f.read_bytes()).hexdigest(),)); i.db.commit()
        self.assertEqual((self.calistir(), tr.dizin_oku(self.h)[0]['Acil']), (['.'], 0))

    def test_elle_isaret_hizli_raporu_da_yeniler(self):
        """Yanlış alarm işareti hızlı arşiv raporunda da Acil'i düşürür, geri alınınca Acil döner; eleman ekleme notu hızlı raporu eskitmez."""
        self.calistir(); f = self.a / A / 'Ü2-90001/IR_90001.IS2'; sha = hashlib.sha256(f.read_bytes()).hexdigest(); i = ri.Index(); self.addCleanup(i.db.close); acil = lambda: next(x['Acil'] for x in tr.dizin_oku(self.h) if x['birim'] == A)  # noqa: E731

        def not_(etiket, metin):
            i.db.execute("UPDATE notlar SET durum='çözüldü'"); metin and i.db.execute("INSERT INTO notlar(sha, etiket, metin, olusma) VALUES(?,?,?,'x')", (sha, etiket, metin)); i.db.commit()
        self.assertEqual(acil(), 1); not_('Eksik eleman', 'kutu [150, 150, 200, 200] · tür: Kontaktör (contactor)'); self.assertEqual(self.calistir(), [])
        not_('Yanlış alarm', 'S1 · sıcak bölge (95.0 °C, Acil): x'); self.assertEqual((self.calistir(), acil()), ([A], 0)); self.assertEqual(self.calistir(), [])
        not_('', ''); self.assertEqual((self.calistir(), acil()), ([A], 1)); self.assertEqual(self.calistir(), [])

    def test_ortak_cikti_klasorunde_oteki_arsivin_raporu_silinmez(self):
        """Ayrı bir rapor klasörü iki arşivle kullanılınca B'nin üretimi A'nın dosyalarını silmez; arşivin kendi eski dosyası yine temizlenir."""
        a, b = self.a, ortak.arsiv_yap(self.t / 'arsiv_b', {f'{A}/Ü2-90001': [(31, ()), (32, ())]}); self.r = self.t / 'cikti'; self.h = self.r / 'Hızlı tarama'; h = f'--hedef={self.r}'
        for f in b.rglob('*.IS2'):
            ortak.is2_yap(f, 33, ek=f.name, tarih='2026:11:05 10:00:00', zaman=ortak.ZAMAN - 9)
        self.calistir(h); ilk = {p: p.read_bytes() for p in self.h.rglob('*.xlsx')}; self.assertEqual(len(ilk), 2)
        self.a = b; self.assertEqual(self.calistir(h), [A]); iki = {p: p.read_bytes() for p in self.h.rglob('*.xlsx')}; self.assertEqual(len(iki), 3); self.assertEqual({p: iki.get(p) for p in ilk}, ilk)
        self.a = a; self.calistir(h); self.assertEqual(set(self.h.rglob('*.xlsx')), set(iki))
        ortak.is2_yap(a / A / 'Ü2-90002/IR_90020.IS2', ek='s', tarih='2026:12:09 10:00:00'); self.calistir(h); son = set(self.h.rglob('*.xlsx')); self.assertEqual(len(son), 3); self.assertEqual(len(set(iki) - son), 1)   # A'nın kendi eski dosyası gitti, B'ninki duruyor
        self.assertTrue(set(iki) - set(ilk) <= son); oteki = {p.stem for p in set(iki) - set(ilk)}; self.assertEqual(tr.oteki_raporlar(self.h, A), oteki)   # Toparla da dokunmasın diye yazılı
        self.a = b; self.calistir(h, '--zorla'); self.assertEqual(tr.oteki_raporlar(self.h, A) & oteki, set())   # B üretince onunkiler artık "öteki" değil

    def test_hatali_klasor_otekileri_durdurmaz(self):
        self.calistir(); once = self.raporlar(); (self.a / B / 'Ü3-91001/IR_90004.IS2').write_bytes(b'yarim'); ortak.is2_yap(self.a / A / 'Ü2-90002/IR_90012.IS2', ek='z')
        self.assertEqual(self.calistir(), [A, B, B]); self.assertIn('HATA', self.y); self.assertIn('YENIDEN 1 hatalı', self.y); self.assertEqual(self.raporlar(), once); self.assertEqual({x['birim']: x['cekim'] for x in tr.dizin_oku(self.h)}, {A: 4, B: 1}); self.temiz()   # eski rapor yerinde kalır

    def test_okunamayan_klasor_sessizce_dusmez(self):
        """Klasör açılamayınca "boş" sayılıp eksiksiz eski rapor silinmesin; açılınca kendiliğinden yenilensin."""
        self.calistir(); once = self.raporlar(); d0 = tr.dizin_oku(self.h); asil = os.scandir; kapali = []
        self.yama(os, 'scandir', lambda p='.': (_ for _ in ()).throw(PermissionError(13, 'Erişim engellendi')) if any(str(p) == str(self.a / k) for k in kapali) else asil(p)); self.addCleanup(ri.OKUNAMAYAN.clear)
        for k in (f'{A}/Ü2-90002', A):   # bir pano · bütün alan
            kapali[:] = [k]; self.assertEqual(self.calistir('--zorla'), [B]); self.assertIn('okunamadı (Erişim engellendi)', self.y); self.assertEqual(self.raporlar(), once); self.assertEqual([x['cekim'] for x in tr.dizin_oku(self.h) if x['birim'] == A], [3])
        kapali.clear(); self.assertEqual(self.calistir('--zorla'), [A, B]); self.assertNotIn('okunamadı', self.y); self.assertEqual(len(tr.dizin_oku(self.h)), len(d0))

    def test_girmeyen_cekim_raporda_yazar(self):
        self.yama(fr, 'render_xlsx', L := mock.Mock(side_effect=lambda o, s, b, g=(): (o / f'{b}.xlsx').write_bytes(b'x'))); (self.a / A / 'Ü2-90002/IR_90099.IS2').write_bytes(b'yarim'); self.calistir(A)
        self.assertEqual(L.call_args[0][3], ['Ü2-90002 / IR_90099.IS2 (yarım kopyalanmış ya da IS2 değil)']); self.assertIn('Rapora girmeyen 1 çekim', fr.girmeyen_yaz(L.call_args[0][3]))

    def test_gecici_hata_kendiliginden_duzelir(self):
        say = []

        def once(b, wd):
            say.append(b)
            if len(say) == 1:
                raise OSError('bağlantı koptu')
        self.calistir(once=once); self.assertIn('DUZELDI', self.y); self.assertEqual(len(self.raporlar()), 2)

    def test_pdf_yazilamazsa_eskisi_guncel_sayilmaz(self):
        """Çalışma klasöründe önceki üretimin PDF'i dururken yenisi yazılamazsa o PDF ortak klasöre yeni diye gitmez."""
        oldu = [True]

        def pdf(out, base):
            if oldu[0]:
                (out / f'{base}.pdf').write_bytes(b'%PDF' + str(len(ri.esik_baytlari())).encode())
            return oldu[0]
        self.yama(fr, 'make_pdf', pdf)

        def calistir(*ek):   # calistir PDF'siz çalışır; burada PDF açık, yerel kopya kalır
            m = Motor(); self.yama(tr.subprocess, 'Popen', lambda *a, **k: m); self.yama(sys, 'argv', ['x', '--arsiv', str(self.a), '--excelsiz', '--paralel', '1', A, *ek]); s = io.StringIO()
            with contextlib.redirect_stdout(s):
                tr.main()
            self.y = s.getvalue(); return m.isler
        self.assertEqual(calistir(), [A]); f, = self.h.rglob('*.pdf'); once = (f.read_bytes(), tr.dizin_oku(self.h))
        ri.ESIK_KULLANICI.write_text(json.dumps({'siniflar': {'_genel': {'mutlak': [60, 96, 99]}}}), encoding='utf-8'); oldu[0] = False
        self.assertEqual(calistir(), [A, A]); self.assertIn('PDF yazılamadı', self.y); self.assertEqual((f.read_bytes(), tr.dizin_oku(self.h)), once); self.temiz()
        oldu[0] = True; self.assertEqual(calistir(), [A]); self.assertNotEqual(f.read_bytes(), once[0]); self.assertNotEqual(tr.dizin_oku(self.h)[0]['oi'], once[1][0]['oi'])

    def test_bozulan_liste_yedekten_onarilir(self):
        """Yarım kalan liste kayıt kaybettirmez: klasörler yeniden üretilmez, ilk üretim listeyi onarır. Ağ hatasında yedeğe dönülmez."""
        self.calistir(); once = tr.dizin_oku(self.h); f = tr.sis(self.h) / '_dizin.json'; self.yama(tr.time, 'sleep', lambda s, asil=time.sleep: asil(min(s, .01)))
        for bozuk in (b'', b'[{"yol": ', bytes(500)):
            f.write_bytes(bozuk); self.assertEqual(tr.dizin_oku(self.h), once); self.assertEqual(self.calistir(), [])
        f.write_bytes(b'[{'); ortak.is2_yap(self.a / B / 'Ü3-91001/IR_90019.IS2', ek='q'); self.assertEqual(self.calistir(), [B])
        d = json.loads(f.read_text(encoding='utf-8')); self.assertEqual({x['birim']: x['cekim'] for x in d}, {A: 3, B: 2}); self.assertEqual([x for x in d if x['birim'] == A], [x for x in once if x['birim'] == A])
        asil = pathlib.Path.read_text
        def ag(p, *a, **k):
            if p.name == '_dizin.json':
                raise OSError(5, 'ağ')
            return asil(p, *a, **k)
        self.yama(pathlib.Path, 'read_text', ag); self.assertRaises(tr.DizinHatasi, tr.dizin_oku, self.h)

    def test_acilamayan_cekimle_eksik_rapor_yayimlanmaz(self):
        self.calistir(); once = self.raporlar(), tr.dizin_oku(self.h); ortak.is2_yap(self.a / A / 'Ü2-90002/IR_90012.IS2', ek='z'); asil = fr.tp.read_capture; kapali = [1]

        def oku(c, *a, **k):
            if kapali and c.path.name == 'IR_90012.IS2':
                raise PermissionError(13, 'dosya açık')
            return asil(c, *a, **k)
        self.yama(fr.tp, 'read_capture', oku); self.assertEqual(self.calistir(), [A, A]); self.assertIn('1 çekim açılamadı', self.y); self.assertEqual((self.raporlar(), tr.dizin_oku(self.h)), once)
        kapali.clear(); self.assertEqual(self.calistir(), [A]); self.assertEqual({x['birim']: x['cekim'] for x in tr.dizin_oku(self.h)}, {A: 4, B: 1})

    def test_yarisi_yenilenen_klasor_esik_geri_alininca_guncel_gorunmez(self):
        """Bölümlerden/biçimlerden biri açık olduğu için yazılamazsa klasördeki dosyalar karışıktır; eski kayıt onları anlatmaz."""
        self.yama(fr, 'make_pdf', lambda o, b: bool((o / f'{b}.pdf').write_bytes(b'%PDF' + ri.esik_baytlari())))

        def calistir():
            m = Motor(); self.yama(tr.subprocess, 'Popen', lambda *a, **k: m); self.yama(sys, 'argv', ['x', '--arsiv', str(self.a), '--paralel', '1', A]); s = io.StringIO()
            with contextlib.redirect_stdout(s):
                tr.main()
            self.y = s.getvalue(); return m.isler
        calistir(); asil = tr.kopyala_atomik; acik = [1]
        self.yama(tr, 'kopyala_atomik', lambda k, h, *a, **kw: False if acik and pathlib.Path(h).suffix == '.xlsx' else asil(k, h, *a, **kw))
        ri.ESIK_KULLANICI.write_text(json.dumps({'siniflar': {'_genel': {'mutlak': [60, 96, 99]}}}), encoding='utf-8'); calistir(); self.assertIn('HATA', self.y)
        ri.ESIK_KULLANICI.unlink(); acik.clear(); self.assertEqual(calistir(), [A]); f, = self.h.rglob('*.pdf'); self.assertEqual(f.read_bytes(), b'%PDF' + ri.esik_baytlari())

    def test_durdur_ve_devam(self):
        self.calistir(sonra=tr.durdur_yolu(self.h, platform.node()).touch); self.assertIn('DURDURULDU 1 rapor', self.y); self.assertEqual(len(self.raporlar()), 1); self.temiz()
        self.assertEqual(self.calistir(), [B]); self.assertEqual(len(tr.dizin_oku(self.h)), 2)

    def test_ag_yokken_basilan_duraklat_gorulur(self):   # 29.12.2026: bayrak yalnız ortak klasördeyken bağlantı kopunca istek kayboluyordu
        d = tr.durdur_yolu(self.h, platform.node()); dokun = pathlib.Path.touch

        def kopuk(p, *a, **k):
            if p == d:
                raise OSError(59, 'ağ yok')
            return dokun(p, *a, **k)
        with mock.patch.object(pathlib.Path, 'touch', kopuk):
            self.calistir(sonra=lambda: tr.durdur_koy(d))
        self.assertIn('DURDURULDU 1 rapor', self.y); self.assertFalse(tr.durdur_var(d))
        tr.durdur_koy(d); y = tr.durdur_yerel(d); os.utime(y, (1e9, 1e9)); os.utime(d, (1e9, 1e9)); self.assertEqual(self.calistir(), [B])   # eski istek yok sayılır

    def test_yarida_duraklatilan_klasor_yazilmaz(self):
        self.calistir(once=lambda b, wd: (wd / '_duraklat').touch() if b == A else None); self.assertIn(f'DURDU {pathlib.Path(A)}', self.y); self.assertNotIn('HATA', self.y); self.assertEqual([x['birim'] for x in tr.dizin_oku(self.h)], [B])

    def test_baska_bilgisayar_uretiyor(self):
        self.calistir(B); k = yaz(tr.sis(self.h) / '_kilit' / (tr.birim_ozeti(A) + '.json'), {'pc': 'BASKA', 'pid': 1, 'kullanici': 'u'}); uyku = tr.time.sleep
        self.yama(tr.time, 'sleep', lambda s: (k.unlink(missing_ok=True) if s == 15 else None, uyku(s))); self.assertEqual(self.calistir(), [A]); self.assertIn('BEKLE', self.y); self.assertIn('BASKA', self.y); self.assertEqual(len(self.raporlar()), 2)

    def test_devralinan_is_ortaga_yazmaz(self):
        self.calistir(once=lambda b, wd: yaz(tr.terk_yolu(self.h, platform.node(), os.getpid()), '{}')); self.assertIn('DEVRALINDI', self.y); self.assertEqual((self.raporlar(), tr.dizin_oku(self.h)), ([], []))

    def test_bolumler(self):
        asil = tr.parcala; self.yama(tr, 'parcala', lambda u, s: [[(d, tr.is2_say(d))] for d in u]); self.calistir(A); self.assertEqual([p.rsplit(' - ', 1)[1] for p in self.raporlar()], ['Part 1.xlsx', 'Part 2.xlsx'])
        self.assertEqual([(x['bolum'], x['bolumler'], x['cekim']) for x in tr.dizin_oku(self.h)], [(1, 2, 2), (2, 2, 1)]); self.assertEqual(self.calistir(A), []); self.yama(tr, 'parcala', asil); self.calistir(A, '--zorla'); self.assertEqual(len(self.raporlar()), 1); self.assertNotIn('Part', self.raporlar()[0])   # eski bölümler kalmaz

    def test_ortak_analiz_paylasilir(self):
        self.calistir(); self.assertEqual(len(list((tr.sis(self.r) / 'analiz_ortak').rglob('*.json'))), 4); import shutil; shutil.rmtree(ri.CACHE); i = ri.Index(); i.db.execute('DELETE FROM analiz'); i.db.commit(); i.db.close(); self.yama(ri, '_ORTAK', None)
        self.calistir('--zorla'); self.assertIn('ortak arşivden', self.y); self.assertNotIn('yeni analiz', self.y); self.assertEqual(sum(x['Acil'] for x in tr.dizin_oku(self.h)), 1)   # öteki bilgisayarın analizi yeniden hesaplanmaz

    def test_yereldeki_analiz_ortaga_yuklenir(self):   # ortak depo silinmişse ya da analiz ondan önce yapılmışsa
        self.calistir(B); o = tr.sis(self.r) / 'analiz_ortak'; import shutil; shutil.rmtree(o); self.yama(ri, '_ORTAK', None); self.calistir(B, '--zorla'); self.assertNotIn(' 1 yeni analiz', self.y); self.assertEqual(len(list(o.rglob('*.json'))), 1)

    def test_dizin_sayfasi_istenince_yenilenir(self):
        self.calistir(B); f = self.h / 'Dizin.html'; self.assertFalse(tr.dizin_tazele(self.h, 'hizli')); self.assertTrue(tr.dizin_tazele(self.h, 'hizli', zorla=True)); os.utime(f, (1, 1)); self.assertTrue(tr.dizin_tazele(self.h, 'hizli')); self.assertFalse(tr.dizin_tazele(self.t / 'yok', 'hizli'))

    def test_gecersiz_cagri(self):
        self.assertRaises(SystemExit, self.calistir, '--excelsiz'); self.yama(sys, 'argv', ['x', '--arsiv', '']); self.assertRaises(SystemExit, tr.main)


if __name__ == '__main__':
    unittest.main()
