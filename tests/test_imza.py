"""Rapor imzası ve ad kuralları birebir sabit. Buradaki bir değer değişirse arşivdeki BÜTÜN raporlar "eski" sayılır ya da başka
klasöre yazılmaya başlar: değişiklik bilerek yapıldıysa beklenen değeri güncelleyin, değilse kodu geri alın."""
import hashlib
import json
import os
import pathlib
import unittest
from unittest import mock

import ortak
import rapor_index as ri


class Imza(ortak.Gecici):
    def setUp(self):
        super().setUp(); self.a = self.t / 'arsiv'; self.yama(ri, 'SURUM_IMZASI', b'a1|r1')
        for ad, b, z in (('G/B/P1/IR_1.IS2', 3, 1000.4), ('G/B/P1/IR_2.is2', 5, 2000), ('G/B/P2/IR_3.IS2', 7, 3000), ('G/B/P2/not.txt', 9, 9)):
            f = self.a / ad; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b'x' * b); os.utime(f, (z, z))

    def imza(self, *yol, model='hizli', esik=b'e', kok=True):
        return ri.imza([str(self.a / y) for y in yol or ['G']], model, self.a if kok else None, esik)

    def test_sabit_degerler(self):
        self.assertEqual(self.imza(), IMZA['hepsi'])
        self.assertEqual(self.imza('G/B/P1'), IMZA['tek pano'])
        self.assertEqual(self.imza('G/B/P1/IR_1.IS2'), IMZA['tek dosya'])
        self.assertEqual(self.imza(model='A_v12_tum'), IMZA['tam'])
        self.assertEqual(self.imza('G/yok'), IMZA['bos'])

    def test_kaynak_ozeti_bicimi(self):
        h = mock.Mock(); self.assertEqual(ri.kaynak_ozetle(h, [str(self.a)], self.a), 3)   # yalnız IS2'ler
        self.assertEqual(b''.join(c.args[0] for c in h.update.call_args_list), b'G/B/P1/IR_1.IS2|3|1000;G/B/P1/IR_2.is2|5|2000;G/B/P2/IR_3.IS2|7|3000;')

    def test_neye_bagli(self):
        ilk = self.imza()
        self.assertEqual(self.imza('G/B/P2', 'G/B/P1'), ilk)      # sıra ve seçim biçimi önemsiz: aynı dosyalar
        self.assertNotEqual(self.imza(model='hizli|limit3'), ilk); self.assertNotEqual(self.imza(esik=b'f'), ilk)
        self.assertNotEqual(self.imza(kok=False), ilk)
        f = self.a / 'G/B/P1/IR_1.IS2'; os.utime(f, (1000.3, 1000.3)); self.assertEqual(self.imza(), ilk)   # saniye altı fark sayılmaz (ağ kopyası)
        os.utime(f, (1002, 1002)); self.assertNotEqual(self.imza(), ilk); os.utime(f, (1000, 1000)); self.assertEqual(self.imza(), ilk)
        f.write_bytes(b'xxxx'); os.utime(f, (1000, 1000)); self.assertNotEqual(self.imza(), ilk)            # boyut
        f.write_bytes(b'xxx'); os.utime(f, (1000, 1000)); (self.a / 'G/B/P2/yeni.IS2').write_bytes(b'1'); self.assertNotEqual(self.imza(), ilk)
        (self.a / 'G/B/P2/yeni.IS2').unlink(); self.yama(ri, 'SURUM_IMZASI', b'a1|r2'); self.assertNotEqual(self.imza(), ilk)

    def test_kopyadan_uretilen_ayni_imza(self):
        import shutil
        ilk = self.imza(); b = self.t / 'kopya'; shutil.copytree(self.a, b); self.assertEqual(ri.imza([str(b / 'G')], 'hizli', b, b'e'), ilk)

    def test_arsiv_raporu_imzalari(self):   # ortak klasördeki rapor.json/dizin kaydı ile paylaşılan analiz klasörünün adı
        import toplu_rapor as tr
        self.yama(tr, 'SURUM_IMZASI', b'a1|r1'); self.yama(tr, 'esik_baytlari', lambda: b'e'); u = [self.a / 'G']
        self.assertEqual((tr.ortak_imza(self.a, u, 'hizli'), tr.kaynak_imza(self.a, u), ri.OrtakAnaliz(self.t).klasor('a1|A').name), TOPLU)

    def test_esik_verilmezse_dosyadan(self):
        V = ri.ESIK_VARSAYILAN.read_bytes().replace(b'\r\n', b'\n'); self.assertEqual(ri.esik_baytlari(), V); self.assertEqual(self.imza(esik=None), self.imza(esik=V))
        ri.ESIK_KULLANICI.write_bytes(b'{"ortam": {"izle": 12}}'); self.assertEqual(ri.esik_baytlari(), V + ri.esik_ozeti().encode())
        self.assertNotEqual(self.imza(esik=None), self.imza(esik=V))

    def test_ayni_esik_ayni_imza(self):   # yazılışı farklı, değerleri aynı eşik iki bilgisayarı ayırmasın (30.12.2026)
        def baytlar(E, sonu='\n'):
            ri.ESIK_KULLANICI.write_bytes(json.dumps(E, indent=1).replace('\n', sonu).encode()); return ri.esik_baytlari()
        V = ri.esik_baytlari(); E = ri.esik_degerleri(ri.esik_yukle()); self.assertEqual((baytlar(E), baytlar({})), (V, V))
        E['siniflar']['capacitor']['mutlak'] = E['siniflar']['capacitor_ucu']['mutlak'] = [51, 61, 71]; a = baytlar(E); self.assertNotEqual(a, V); self.assertEqual(baytlar(E, '\r\n'), a)
        del E['siniflar']['capacitor_ucu']; self.assertEqual(baytlar(E), a); ri.ESIK_KULLANICI.write_bytes(b'{'); self.assertEqual(ri.esik_baytlari(), V + b'{')
        f = self.t / 'v.json'; f.write_bytes(V.replace(b'\n', b'\r\n')); ri.ESIK_KULLANICI.unlink(); self.yama(ri, 'ESIK_VARSAYILAN', f); self.assertEqual(ri.esik_baytlari(), V)

    def test_eski_rapor_imzasinin_bilesenleri(self):   # formül bağımsız olarak yeniden kurulur
        h = hashlib.sha256(b'M'); h.update(b'E'); h.update(b'a1|r1'); h.update(b'G/B/P1/IR_1.IS2|3|1000;')
        self.assertEqual(self.imza('G/B/P1/IR_1.IS2', model='M', esik=b'E'), h.hexdigest()[:20])


class Surum(unittest.TestCase):
    def test_surum_ve_varsayilan_esikler(self):
        """Biri değişince arşivdeki bütün raporlar yeniden üretilir. Bilerek değiştirildiyse buradaki değeri de güncelleyin."""
        self.assertEqual(ri.SURUM_IMZASI, SURUM)
        self.assertEqual(ri.SURUM_IMZASI, f'{ri.ANALIZ_SURUM}|{ri.RAPOR_SURUM}'.encode())
        self.assertEqual(hashlib.sha1(ri.ESIK_VARSAYILAN.read_bytes().replace(b'\r\n', b'\n')).hexdigest()[:12], ESIK_DOSYASI)


class Guncel(ortak.Gecici):
    """guncel_mi: raporun yeniden üretilip üretilmeyeceğine karar veren tek yer."""
    def setUp(self):
        super().setUp(); self.a = self.t / 'a'; self.y = [str(self.a / 'G')]; f = self.a / 'G/P/IR_1.IS2'; f.parent.mkdir(parents=True); f.write_bytes(b'1')
        self.r = self.t / 'r'; self.r.mkdir(); self.yaz()

    def yaz(self, **m):
        import pano_secim
        M = {'imza': ri.imza(self.y, 'hizli', self.a), 'dosya_adi': 'Rapor adı', 'adlar': pano_secim.kapsam(self.a, self.y), **m}
        (self.r / 'rapor.json').write_text(json.dumps({'meta': M}), encoding='utf-8')
        for x in ('.pdf', '.xlsx'):
            (self.r / ('Rapor adı' + x)).write_bytes(b'1')

    def g(self, model='hizli', **k):
        return ri.guncel_mi(self.r, self.y, model, kok=self.a, **k)

    def test_guncel(self):
        self.assertTrue(self.g()); self.assertFalse(self.g('A_v12_tum'))
        self.yaz(imza='0' * 20); self.assertFalse(self.g())

    def test_istenen_bicim_yoksa(self):
        (self.r / 'Rapor adı.xlsx').unlink(); self.assertFalse(self.g()); self.assertTrue(self.g(excel=False)); self.assertFalse(self.g(pdf=False))
        self.yaz(); (self.r / 'Rapor adı.pdf').unlink(); self.assertFalse(self.g()); self.assertTrue(self.g(pdf=False))

    def test_bozuk_ya_da_yok(self):
        (self.r / 'rapor.json').write_text('{"meta": ', encoding='utf-8'); self.assertFalse(self.g())
        (self.r / 'rapor.json').unlink(); self.assertFalse(self.g())

    def test_kaynak_esik_ve_adlar(self):
        ri.ESIK_KULLANICI.write_text('{"ortam": {"izle": 12}}', encoding='utf-8'); self.assertFalse(self.g()); ri.ESIK_KULLANICI.unlink(); self.assertTrue(self.g())
        self.yaz(adlar={'liste': 'x', 'secim': 'baska'}); self.assertFalse(self.g()); self.yaz()
        (self.a / 'G/P/IR_2.IS2').write_bytes(b'2'); self.assertFalse(self.g())

    def test_elle_isaret_raporu_eskitir(self):
        with mock.patch.object(ri, '_elle_kapsam', side_effect=lambda kok, y, hizli=False: {} if hizli else {'sha': 'anahtar'}):   # yalnız eleman ekleme notu: hızlı taramaya girmez
            self.assertTrue(self.g())
            self.yaz(imza=ri.imza(self.y, 'A_v12_tum', self.a)); self.assertFalse(self.g('A_v12_tum'))
            self.yaz(imza=ri.imza(self.y, 'A_v12_tum', self.a), elle={'sha': 'anahtar'}); self.assertTrue(self.g('A_v12_tum'))


class Adlar(unittest.TestCase):
    """Rapor klasörü ve dosya adları: değişirse aynı seçim yeni klasöre yazılır, eskisi arşivde sahipsiz kalır."""
    def test_konum_adi(self):
        a = ('Üretim 4', '7- DENEME VE ÖRNEKLER BÖLGESİ', 'OCT-09995'); b = ('Üretim 4', '7- DENEME VE ÖRNEKLER BÖLGESİ', 'OCT-09996')
        self.assertEqual(ri.konum_adi([a, a]), 'Üretim 4 - Deneme ve Örnekler Bölgesi - OCT-09995')
        self.assertEqual(ri.konum_adi([a, b]), 'Üretim 4 - Deneme ve Örnekler Bölgesi - 2 pano')
        self.assertEqual(ri.konum_adi([a, ('Üretim 4', '8- FIRIN', 'X')]), 'Üretim 4 - 2 alan - 2 pano')
        self.assertEqual(ri.konum_adi([a, ('Üretim 2', '', 'X')]), 'Üretim 2 + Üretim 4 - 2 pano')
        self.assertEqual(ri.konum_adi([(f'G{i}', '', 'X') for i in range(4)]), '4 grup - 4 pano')
        self.assertEqual(ri.konum_adi([('ADP–Kompanzasyon', '—', 'U1-TR98ADP1')]), 'ADP–Kompanzasyon - U1-TR98ADP1')
        self.assertEqual(ri.konum_adi([('G', 'G', 'a/b:c')]), 'G - a-b-c')

    def test_baslik_ve_alan(self):
        for x, y in (('ISITMA VE İKLİMLENDİRME', 'Isıtma ve İklimlendirme'), ('VE İLE', 'Ve ile'), ('ÇİMENTO DA', 'Çimento da')):
            self.assertEqual(ri.tr_baslik(x), y)
        for x, y in (('7- DENEME VE ÖRNEKLER BÖLGESİ', 'Deneme ve Örnekler Bölgesi'), ('OCT-TR99', 'OCT-TR99'), ('06. Fırın', 'Fırın'), ('12', '12'), ('', ''), (None, '')):
            self.assertEqual(ri.alan_adi(x), y)

    def test_dosya_adlari(self):
        self.assertEqual(ri.dosya_guvenli('a<b>c:d"e/f\\g|h?i*. '), 'a-b-c-d-e-f-g-h-i-'); self.assertEqual(len(ri.dosya_guvenli('x' * 300)), 150)
        for x, y in (('  Ocak   ayı / fırın. ', 'Ocak ayı - fırın'), ('con', 'con raporu'), ('LPT1.x', 'LPT1.x raporu'), ('', ''), (None, ''), ('a\tb\nc', 'a b c')):
            self.assertEqual(ri.dosya_adi_temizle(x), y)
        self.assertEqual(ri.dosya_adi_temizle('a' * 79 + ' b'), 'a' * 79)   # kesilince sonda boşluk kalmaz

    def test_okunur_kod(self):
        for x, y in (('Ü2-90001', 'Ü2-90001'), ('%7B%22EQUNR%22%3A%22123%22%7D', 'Ekipman 123'), ('https%3A%2F%2Fwww.ornek.com%2Fx', 'QR bağlantısı (ornek.com)'),
                     ('a%20b', 'a b'), (None, '')):
            self.assertEqual(ri.kod_okunur(x), y)


class Klasor(ortak.Gecici):
    def rapor(self, ad, m=None, kaynaklar=None):
        d = self.out / ad; d.mkdir(parents=True, exist_ok=True)
        if m is not None:
            (d / 'rapor.json').write_text(json.dumps({'meta': m}), encoding='utf-8')
        if kaynaklar is not None:
            (d / 'kaynaklar.txt').write_text('\n'.join(kaynaklar), encoding='utf-8')
        return d

    def test_klasor_sec(self):
        A, B = [r'C:\a\G\1', r'C:\a\G\2'], [r'C:\a\G\3']; ek = self.out / f"R ({hashlib.sha1('|'.join(sorted(B)).encode()).hexdigest()[:6]})"
        self.assertEqual(ri.klasor_sec('R', A), self.out / 'R'); self.assertEqual(ri.klasor_sec('R', B, mesgul={'R'}), ek)
        self.rapor('R', {'kaynak_yollar': A, 'kok': r'C:\a'})
        self.assertEqual(ri.klasor_sec('R', A[::-1]), self.out / 'R'); self.assertEqual(ri.klasor_sec('R', B), ek)
        self.assertEqual(ri.klasor_sec('R', [r'D:\yerel\G\1', r'D:\yerel\G\2'], r'D:\yerel'), self.out / 'R')   # ağ yolu ile yerel kopyası aynı seçim
        self.assertEqual(ri.klasor_sec('R', [r'D:\yerel\G\1'], r'D:\yerel').name[:3], 'R (')
        self.rapor('E', {}); self.assertEqual(ri.klasor_sec('E', B), self.out / 'E')   # kaynak kaydı olmayan eski rapor

    def arsiv(self, ad, **dosya):
        k = self.t / ad
        for y, v in dosya.items():
            f = k / 'G' / '1' / f'{y}.IS2'; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(v)
        return k

    def uret(self, ad, k, shots=True):
        """Seçilen klasöre bu arşivin raporunu yazar; klasörün adını döndürür."""
        d = ri.klasor_sec(ad, [str(k / 'G/1')], k); self.rapor(d.name, {'kaynak_yollar': [str(k / 'G/1')], 'kok': str(k)}); f = d / 'rapor.json'; r = json.loads(f.read_text(encoding='utf-8'))
        r['shots'] = [{'source': x.relative_to(k).as_posix(), 'sha': hashlib.sha256(x.read_bytes()).hexdigest()} for x in sorted(k.rglob('*.IS2'))]
        f.write_text(json.dumps(r if shots else {'meta': r['meta']}), encoding='utf-8'); return d.name

    def test_baska_arsivin_raporu_ezilmez(self):
        """23.12.2026: B arşivinde aynı panonun tekli raporu A'nınkini siliyordu; yol ve dosya adları iki arşivde aynı."""
        a, b = self.arsiv('arsiv_a', a=b'1', b=b'2'), self.arsiv('arsiv_b', a=b'3', b=b'4'); self.assertEqual(self.uret('R', a), 'R'); y = self.uret('R', b); self.assertRegex(y, r'^R \([0-9a-f]{6}\)$')
        self.assertEqual((self.uret('R', a), self.uret('R', b), self.uret('R', a)), ('R', y, 'R')); self.assertEqual({d.name for d in self.out.glob('R*')}, {'R', y})
        c = self.arsiv('2028', z=b'5'); self.assertNotIn(self.uret('R', c), ('R', y))   # dosya adları da başka

    def test_ayni_arsiv_baska_yoldan(self):
        """Arşivi tanıtan yolu ya da adı değil içeriği: C:\\, eşlenmiş sürücü ve \\\\sunucu aynı rapora gider, ikinci yılın raporunda da."""
        a, b = self.arsiv('arsiv_a', a=b'1', b=b'2'), self.arsiv('arsiv_b', a=b'3', b=b'4'); self.uret('R', a); y = self.uret('R', b)
        a2, b2 = self.arsiv('sunucu/pay', a=b'1', b=b'2'), self.arsiv('sunucu/arsiv_b', a=b'3', b=b'4'); self.assertEqual((self.uret('R', a2), self.uret('R', b2)), ('R', y)); self.assertEqual(len(list(self.out.glob('R*'))), 2)
        c = self.arsiv('baska/arsiv_a', a=b'degisti', b=b'2', c=b'yeni'); self.assertEqual(ri.klasor_sec('R', [str(c / 'G/1')], c), self.out / 'R')   # arşive çekim eklendi, biri değişti: yine aynı arşiv

    def test_cekim_kaydi_olmayan_eski_rapor(self):
        a, b = self.arsiv('arsiv_a', a=b'1'), self.arsiv('arsiv_b', a=b'3'); self.uret('R', a, shots=False); self.assertEqual(ri.klasor_sec('R', [str(b / 'G/1')], b), self.out / 'R')

    def test_tek_arsivde_dosya_okunmaz(self):
        a = self.arsiv('arsiv_a', a=b'1'); self.uret('R', a); self.yama(ri.pathlib.Path, 'read_bytes', mock.Mock(side_effect=AssertionError)); self.assertEqual(ri.klasor_sec('R', [str(a / 'G/1')], a), self.out / 'R')

    def test_yarim_kalan_klasor(self):
        a = self.t / 'a'; self.rapor('Y', kaynaklar=['G/1']); self.assertEqual(ri.klasor_sec('Y', [str(a / 'G/1')], a), self.out / 'Y')
        self.assertNotEqual(ri.klasor_sec('Y', [str(a / 'G/2')], a), self.out / 'Y')

    def test_rapor_dosya(self):
        d = self.rapor('D', {'dosya_adi': 'Uzun ad'}); self.assertEqual(ri.rapor_dosya(d, '.pdf'), d / 'rapor.pdf')
        (d / 'Uzun ad.pdf').write_bytes(b''); self.assertEqual(ri.rapor_dosya(d, '.pdf'), d / 'Uzun ad.pdf')
        self.assertEqual(ri.rapor_dosya(self.t / 'yok', '.xlsx'), self.t / 'yok' / 'rapor.xlsx')

    def test_parca_eksik(self):
        d = self.rapor('P', {'dosya_adi': 'x'}); p = d / 'x.pdf'; p.write_bytes(b'0' * 2_000_000); f = d / ri.PARCA_ISARET; E = lambda mb=1: ri.parca_eksik(d, mb)
        self.assertEqual((E(), E(0), E(2), E(3)), (True, False, False, False))
        f.write_text(json.dumps({'max_mb': 1, 'dosyalar': ['a.pdf']})); self.assertTrue(E()); (d / 'a.pdf').write_bytes(b''); self.assertFalse(E())
        self.assertTrue(E(1.5))   # sınır değişti
        f.write_text(json.dumps({'max_mb': 1, 'bolunemez': True})); self.assertFalse(E()); self.assertTrue(E(1.5)); f.write_text('{'); self.assertTrue(E())
        self.assertFalse(ri.parca_eksik(self.t / 'yok', 1)); self.assertFalse(ri.parca_eksik(None, 1))


class Kimlik(ortak.Gecici):
    def test_model_anahtari(self):
        import arayuz_isler
        self.assertEqual([arayuz_isler.model_anahtari(*x) for x in ((True, False), (True, True), (False, False), (False, True))], MODEL)



class OrtakAnalizTest(ortak.Gecici):
    """Bilgisayarlar arası paylaşılan analizler: ilk yazan kalır, bozuk ya da başka sürüm kullanılmaz, ağ koparsa yerel çalışır."""
    AN = {'surum': 'a1', 'align': 'kabul', 'dets': [], 'peaks': []}

    def test_ilk_yazan_kalir(self):
        A, B = ri.OrtakAnaliz(self.t / 'o'), ri.OrtakAnaliz(self.t / 'o'); B.hazirla('a1|M', None); A.yaz('s1', 'a1|M', {**self.AN, 'k': 1}); A.bekle(); A.yaz('s1', 'a1|M', {**self.AN, 'k': 3}); self.assertEqual(len(A._isler), 0); A.bekle(); B.yaz('s1', 'a1|M', {**self.AN, 'k': 2}); B.bekle()
        C = ri.OrtakAnaliz(self.t / 'o'); self.assertEqual(C.oku('s1', 'a1|M')['k'], 1); self.assertIsNone(C.oku('s2', 'a1|M')); self.assertIsNone(C.oku('s1', 'a1|M|hizli'))
        self.assertEqual([p.name for p in C.klasor('a1|M').glob('*.tmp')], [])

    def test_gecersiz(self):
        o = ri.OrtakAnaliz(self.t / 'o'); d = o.klasor('a1|M'); d.mkdir(parents=True)
        (d / 'yarim.json').write_text('{"surum"'); (d / 'eski.json').write_text(json.dumps({**self.AN, 'surum': 'a0'}))
        self.assertIsNone(o.oku('yarim', 'a1|M')); self.assertIsNone(o.oku('eski', 'a1|M')); o.yaz('x', 'a1|M', {'surum': 'a1'}); o.bekle(); self.assertFalse((d / 'x.json').exists())

    def test_bozuk_dosya_yenilenir(self):   # ortakta yarım kalmış dosya: yeniden hesaplanan sonuç üzerine yazılır, bir dahaki bilgisayar bunu kullanır
        o = ri.OrtakAnaliz(self.t / 'o'); d = o.klasor('a1|M'); d.mkdir(parents=True); (d / 's.json').write_text('{"surum"')
        self.assertIsNone(o.oku('s', 'a1|M')); o.yaz('s', 'a1|M', {**self.AN, 'k': 7}); o.bekle(); self.assertEqual(ri.OrtakAnaliz(self.t / 'o').oku('s', 'a1|M')['k'], 7)

    def test_gecici_ag_hatasi_ortagi_ezdirmez(self):   # okunamayan dosya bozuk değildir; bozuksa da onu önce onaran bilgisayarınki kalır
        A, B = (ri.OrtakAnaliz(self.t / 'o') for _ in 'ab'); k = 'a1|M'; A.yaz('s', k, {**self.AN, 'k': 1}); A.bekle(); B._listele(k, None); asil = pathlib.Path.read_text
        with mock.patch.object(pathlib.Path, 'read_text', lambda p, *a, **kw: (_ for _ in ()).throw(PermissionError()) if p.name == 's.json' else asil(p, *a, **kw)):
            self.assertIsNone(B.oku('s', k)); B.onden_oku(['s'], k)
        self.assertIsNone(B.oku('s', k)); B.yaz('s', k, {**self.AN, 'k': 2}); B.bekle(); self.assertEqual(ri.OrtakAnaliz(self.t / 'o').oku('s', k)['k'], 1)
        (A.klasor(k) / 'b.json').write_text('{'); L = [ri.OrtakAnaliz(self.t / 'o') for _ in 'ab']; [o.oku('b', k) for o in L]
        for n, o in enumerate(L):
            o.yaz('b', k, {**self.AN, 'k': n}); o.bekle()
        self.assertEqual(ri.OrtakAnaliz(self.t / 'o').oku('b', k)['k'], 0)

    def test_yereldeki_saglam_sonuc_bozugu_onarir(self):
        i = ri.Index(); self.addCleanup(i.db.close); o = ri.OrtakAnaliz(self.t / 'o'); k = 'a1|M'; d = o.klasor(k); d.mkdir(parents=True); (d / 's.json').write_text('{')
        i.put_analysis('s', k, {**self.AN, 'suspect': False, 'tmin': 1, 'tmax': 2, 'notes': []}, ortaga=False)
        with mock.patch.object(ri, 'ortak_analiz', lambda: o):
            self.assertTrue(i.analysis('s', k)); o.bekle()
        self.assertTrue(o._dosya_oku(k, 's')[0])

    def test_ayni_boyda_fark(self):
        """Bir rakamı farklı sonuç dosyanın boyunu değiştirmez; yine de hepsi yakalanır. Kıyaslanan çift bir daha okunmaz."""
        an = {**self.AN, 'suspect': False, 'tmin': 1, 'tmax': 2, 'notes': []}; i = ri.Index(); self.addCleanup(i.db.close); o = ri.OrtakAnaliz(self.t / 'o'); k = 'a1|M'; S = [f'{n:02d}cd' for n in range(60)]
        for s in S:
            i.put_analysis(s, k, {**an, 'k': 62.5}, ortaga=False); o.yaz(s, k, {**an, 'k': 63.1})
        o.bekle(); ri.OrtakAnaliz(self.t / 'o').hazirla(k, i); self.assertEqual({i.load_analysis(s)['k'] for s in S}, {63.1})
        y = ri.OrtakAnaliz(self.t / 'o')
        with mock.patch.object(y, '_dosya_oku', wraps=y._dosya_oku) as m:
            y.hazirla(k, i); self.assertEqual(m.call_count, 0); i.put_analysis(S[3], k, {**an, 'k': 60.0}, ortaga=False); y.liste.clear(); y.hazirla(k, i); self.assertEqual((m.call_count, i.load_analysis(S[3])['k']), (1, 63.1))

    def test_surum_degisince_oteki_bilgisayarin_analizi(self):   # Bulgular, yeni sürümle öteki bilgisayarda yapılmış analizi eski yerel sonucun yerine alır
        import ortak_kayit
        an = {**self.AN, 'suspect': False, 'tmin': 1, 'tmax': 2, 'notes': []}; i = ri.Index(); self.addCleanup(i.db.close); o = ri.OrtakAnaliz(self.t / '_sistem' / 'analiz_ortak'); s = 'a' * 64
        i.put_analysis(s, 'a0|M', {**an, 'surum': 'a0'}, ortaga=False); o.yaz(s, 'a1|M', an); o.bekle(); al = lambda: ortak_kayit.analizleri_al(i, self.t / '_sistem', 'a1', {s}, lambda s, a: [])  # noqa: E731
        self.assertEqual((al(), al(), i.load_analysis(s)['surum']), (1, 0, 'a1'))

    def test_yerel_ortaktan_farkliysa(self):
        """Aynı model ve sürümle iki bilgisayar farklı sonuç bulmuşsa (ekran kartı / işlemci) ortaktaki geçerli; hepsi yakalanır, sayılar
        yenilenir. Başka modelle yapılmış yerel sonuç eskidir: ortaktan okunur."""
        an = {**self.AN, 'suspect': False, 'tmin': 1, 'tmax': 2, 'notes': []}; i = ri.Index(); self.addCleanup(i.db.close); o = ri.OrtakAnaliz(self.t / 'o'); k = 'a1|M'
        S = [f'{n:02d}ab' for n in range(60)]
        for s in S:
            i.put_analysis(s, k, {**an, 'k': 10}, ortaga=False); o.yaz(s, k, {**an, 'k': 10 if s != S[7] else 12345})
        i.put_analysis('eski', 'a0|M', an, ortaga=False); o.yaz('eski', k, {**an, 'k': 5}); o.bekle()
        f = ri.OUT / '_olcum_imza.txt'; f.write_text('x'); y = ri.OrtakAnaliz(self.t / 'o'); y.hazirla(k, i)
        self.assertEqual((i.load_analysis(S[7])['k'], i.load_analysis(S[8])['k'], f.exists()), (12345, 10, False))
        y.onden_oku([*S, 'eski'], k, i); self.assertEqual([s for s, _ in y._onden], ['eski'])

    def test_yazilamazsa_kapanir(self):
        (self.t / 'dosya').write_text('x'); o = ri.OrtakAnaliz(self.t / 'dosya')   # klasör olamaz: her yazma hata
        for i in range(6):
            o.yaz(f's{i}', 'a1|M', self.AN); o.bekle()
        self.assertTrue(o.kapali); self.assertIsNone(o.oku('s0', 'a1|M'))


class Indeks(ortak.Gecici):
    AN = {'surum': 'a1', 'align': 'kabul', 'suspect': False, 'tmin': 1, 'tmax': 2, 'dets': [], 'notes': ['n']}

    def setUp(self):
        super().setUp(); self.i = ri.Index(); self.addCleanup(self.i.db.close)

    def test_hizli_tamin_yerini_almaz(self):
        i = self.i; i.put_analysis('ab1', 'a1|M', {**self.AN, 'k': 'tam'}); i.put_analysis('ab1', 'a1|hizli', {**self.AN, 'k': 'hizli'})
        self.assertEqual((i.analysis('ab1', 'a1|M')['k'], i.analysis('ab1', 'a1|hizli')['k'], i.load_analysis('ab1')['k']), ('tam', 'hizli', 'tam'))
        self.assertIsNone(i.analysis('ab1', 'a2|M')); self.assertIsNone(i.analysis('ab1', 'a2|hizli')); self.assertIsNone(i.analysis('yok', 'a1|M'))

    def test_onceki_surumun_analizi_tasinir(self):
        """Yeni sürümde aynı çıkacak analiz yeniden hesaplanmaz; nokta listesi 30'da kesilmiş olan yeniden analiz edilir."""
        self.yama(ri, 'TAM_TASINIR', True); e, y = ri.ONCEKI_ANALIZLER[-1], ri.ANALIZ_SURUM; an = dict(surum=e, dets=[], suspect=False, tmin=1, tmax=2, notes=[]); i = ri.Index(); self.addCleanup(i.db.close)
        T = {'aa': ('kabul', 0), 'bb': ('kabul', 30), 'cc': ('belirsiz', 29), 'dd': ('uyumsuz', 0)}
        for s, (h, n) in T.items():
            i.put_analysis(s * 32, e + '|M', {**an, 'align': h, 'align_reason': 'fotoğraf kamera ekranı üzerinden oturtuldu', 'peaks': [{}] * n}, ortaga=False)
        i.put_analysis('ee' * 32, e + '|M', {**an, 'align': 'kabul', 'align_reason': 'doğrudan', 'peaks': []}, ortaga=False)   # ısıya oturmuş: yeri kaymış olabilir (a17)
        self.assertIsNone(i.analysis('aa' * 32, y + '|BaskaModel')); self.assertEqual(i.analysis('aa' * 32, y + '|M')['surum'], y)
        self.assertIsNone(i.analysis('bb' * 32, y + '|M')); self.assertEqual((i.tasi(), i.tasi()), (2, 0))
        self.assertEqual(i.anahtarli(y + '|M'), {'aa' * 32, 'cc' * 32, 'dd' * 32}); self.assertEqual(i.load_analysis('bb' * 32)['surum'], e)
        i.put_analysis('aa' * 32, e + '|hizli', {**an, 'align': 'atlandi'}, ortaga=False); self.assertEqual(i.analysis('aa' * 32, y + '|hizli')['surum'], y)
        i.put_analysis('bb' * 32, e + '|hizli', {**an, 'align': 'atlandi', 'peaks': [{}] * 30}, ortaga=False); self.assertIsNone(i.analysis('bb' * 32, y + '|hizli'))

    def test_ekranda_supheli_surucu_yeniden_analiz(self):
        self.yama(ri, 'TAM_TASINIR', True); e, y = ri.ONCEKI_ANALIZLER[0], ri.ANALIZ_SURUM; i = ri.Index(); self.addCleanup(i.db.close)
        for s, sc, ek in (('aa', .44, True), ('bb', .5, True), ('cc', .44, None)):
            i.put_analysis(s * 32, e + '|M', dict(surum=e, dets=[{'cls': 'vfd', 'score': sc}], suspect=False, tmin=1, tmax=2, notes=[], align='kabul' if ek else 'belirsiz', ekran_konum=ek, peaks=[{}] * 40), ortaga=False)
        self.assertEqual(i.tasi(), 2); self.assertEqual(i.anahtarli(y + '|M'), {'bb' * 32, 'cc' * 32})

    def test_tam_analiz_tasinmaz_hizli_tasinir(self):
        """Tam analizi değiştiren sürüm (TAM_TASINIR kapalı): fotoğrafı oturan da yeniden hesaplanır, hızlı taramanın sonucu kalır."""
        self.yama(ri, 'TAM_TASINIR', False); e, y = ri.ONCEKI_ANALIZLER[-1], ri.ANALIZ_SURUM; i = ri.Index(); self.addCleanup(i.db.close); an = dict(surum=e, dets=[], suspect=False, tmin=1, tmax=2, notes=[]); A = 'aa' * 32
        i.put_analysis(A, e + '|M', {**an, 'align': 'kabul'}, ortaga=False); i.put_analysis(A, e + '|hizli', {**an, 'align': 'atlandi'}, ortaga=False)
        self.assertEqual(i.tasi(), 0); self.assertIsNone(i.analysis(A, y + '|M')); self.assertEqual(i.analysis(A, y + '|hizli')['surum'], y)

    def test_o_an_acik_dosya_taramayi_durdurmaz(self):
        """Analiz dosyası o an yazılıyor ya da açık: kısa sürerse beklenir, sürerse yalnız o çekim atlanır, sonra tamamlanır."""
        self.yama(ri, 'TAM_TASINIR', True); e, y = ri.ONCEKI_ANALIZLER[-1], ri.ANALIZ_SURUM; i = ri.Index(); self.addCleanup(i.db.close); an = dict(surum=e, dets=[], suspect=False, tmin=1, tmax=2, notes=[], align='belirsiz'); A, B = 'aa' * 32, 'bb' * 32
        for s in (A, B):
            i.put_analysis(s, e + '|M', an, ortaga=False)
        oku = pathlib.Path.read_text; sayac = []

        def kilitli(f, *a, **k):
            if f.name == 'analiz.json' and f.parent.name == A and len(sayac) < kac:
                sayac.append(1); raise PermissionError(13, 'kullanımda')
            return oku(f, *a, **k)
        self.yama(ri.time, 'sleep', lambda s: None); self.yama(pathlib.Path, 'read_text', kilitli)
        kac = 99; self.assertEqual(i.tasi(), 1); kac = len(sayac) + 2; self.assertEqual(i.analysis(A, y + '|M')['surum'], y)   # ikincisinde iki kez reddedilip açıldı
        i.put_analysis(A, e + '|hizli', {**an, 'align': 'atlandi'}, ortaga=False)
        self.yama(ri, 'yaz_atomik', mock.Mock(side_effect=PermissionError(5, 'açık'))); self.assertEqual(i.analysis(A, y + '|hizli')['surum'], y)

    def test_islem_ya_hep_ya_hic(self):
        i = self.i; i.put_measurements('s', [(1, 'mcb', 'Otomat', 50, 5, 'İzle', '')])
        with self.assertRaises(Exception):
            i.put_measurements('s', [(1, 'mcb', 'Otomat', 50, 5, 'Acil', ''), (2,)])
        self.assertEqual([r['sev'] for r in i.q('SELECT * FROM olcum')], ['İzle'])   # yarım yazma eskiyi silmez
        i.put_measurements('s', []); self.assertEqual(i.q('SELECT * FROM olcum'), [])

    def test_dosya_degisince_yeniden_okunur(self):
        self.i.put_file('G/P/a.IS2', 5, 1.5, {'digest': 's', 'group': 'G', 'section': 'B', 'panel': 'P', 'title': 'T', 'date': None, 'asset': '', 'match': '', 'note': ''})
        self.assertEqual(self.i.file('G/P/a.IS2', 5, 1.5)['sha'], 's'); self.assertIsNone(self.i.file('G/P/a.IS2', 6, 1.5)); self.assertIsNone(self.i.file('G/P/a.IS2', 5, 1.6))

    def test_rapor_kaydi(self):
        self.i.put_report('R', 'K', ['a', 'b'], {'Acil': 2}); self.i.put_report('R', 'K', ['c'], {'İzle': 1})
        r = self.i.q('SELECT * FROM rapor')[0]; self.assertEqual((r['cekim'], r['acil'], r['oncelikli'], r['izle']), (1, 0, 0, 1))
        self.assertEqual([x['sha'] for x in self.i.q('SELECT * FROM rapor_oge')], ['c'])


SURUM = b'a17-2026-12-30|r28-2026-12-30'
ESIK_DOSYASI = '551975bae505'
IMZA = {'hepsi': '258cd0fc4405b04926e1', 'tek pano': 'f5da1011b57c05a3aa07', 'tek dosya': '1982befc6cebeadd8b93', 'tam': 'ebe15ba3bdf002478ad2', 'bos': '8507167faded3f93c16e'}
MODEL = ['hizli', 'hizli', 'T_final+sira', 'A_v12_tum+A_v13L+A_v15']
TOPLU = ('258cd0fc4405b04926e1', ('523c29819af07e65454e', 3), '084a39caa1e127f7')

if __name__ == '__main__':
    unittest.main()
