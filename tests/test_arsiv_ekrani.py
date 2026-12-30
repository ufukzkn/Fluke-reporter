"""Arşiv raporu ve Raporlar sekmelerinin arkası (arayuz_toplu, arayuz_isler, is_yonetimi): hangi rapor neden eski,
Toparla, sıra, duraklat / devam / iptal, seçilen klasöre teslim. Süreç başlatılmaz; komut satırı denetlenir."""
import hashlib
import json
import os
import pathlib
import platform
import time
import unittest
from unittest import mock

import ortak
import arayuz  # noqa: F401  (yolları setUp'tan önce yüklü olsun)
import arayuz_isler
import arayuz_ortak as ao
import arayuz_toplu
import elle  # noqa: F401
import is_yonetimi as iy
import pano_secim  # noqa: F401
import rapor_index as ri
import toplu_rapor as tr

A, B = ortak.A_BOLGE, ortak.B_BOLGE
BEN = platform.node()


def yaz(f, d='x'):
    f.parent.mkdir(parents=True, exist_ok=True); f.write_text(d if isinstance(d, str) else json.dumps(d, ensure_ascii=False), encoding='utf-8'); return f


def eskit(*F):
    for f in F:
        os.utime(f, (time.time() - 3600,) * 2)


class Ekran(ortak.Gecici):
    TARA = False

    def setUp(self):
        super().setUp(); self.a = ortak.arsiv_yap(self.t / 'arsiv'); self.s = ortak.durum_kur(self, self.a, self.TARA); self.h = self.a / 'RAPORLAR' / 'Hızlı tarama'; self.p = []
        self.yama(tr, '_SAAT', {}); self.yama(iy.tr, 'pid_canli', lambda p: False)
        gercek = arayuz_isler.subprocess.Popen

        def baslat(cmd, *a, **k):   # yalnız rapor süreçleri sahte (dosya kopyalama gerçekten çalışır)
            if not any(str(x).endswith('_rapor.py') for x in cmd):
                return gercek(cmd, *a, **k)
            self.p.append(ortak.SahteSurec(cmd, *a, **k)); return self.p[-1]
        self.yama(arayuz_isler.subprocess, 'Popen', type('Popen', (), {'__new__': lambda c, *a, **k: baslat(*a, **k)})); self.yama(arayuz_isler.cpu_sinir, 'bagla', lambda *a: None)

    def birim(self, b):
        return next((x, u) for x, u in tr.birimler(self.a, ['']) if x == self.a / b)[1]

    def oku(self):   # çekimler bir kez okunmuş olsun (içerik imzaları kayıtta)
        for f in self.a.rglob('*.IS2'):
            y = f.relative_to(self.a); z = f.stat(); self.s.idx.put_file(y.as_posix(), z.st_size, z.st_mtime, {'digest': hashlib.sha256(f.read_bytes()).hexdigest(), 'group': y.parts[0], 'section': y.parts[1], 'panel': y.parts[2], 'title': '', 'date': '', 'asset': '', 'match': '', 'note': ''})

    def kayit(self, b, mod='hizli', **k):
        u = self.birim(b); ki, n = tr.kaynak_imza(self.a, u); h = self.h.parent / self.s.TOPLU[mod]
        yaz(h / b / 'r.pdf'); tr.dokum_yaz(h, b, ki, tr.kaynak_dokum(self.a, u))
        return {'yol': f'{b}/r.pdf', 'birim': b, 'grup': 'g', 'alan': 'a', 'bolum': 1, 'bolumler': 1, 'pano': 2, 'cekim': n, 'n_is2': n, 'mb': 3, 'max_mb': 15, 'zaman': time.time(),
                'Acil': 1, 'Öncelikli': 0, 'İzle': 0, 'ki': ki, 'oi': tr.ortak_imza(self.a, u, mod), 'im': tr.parca_imza(self.a, u), 'elle': {}, **k}

    def dizin(self, *k, mod='hizli'):
        yaz(tr.sis(self.h.parent / self.s.TOPLU[mod]) / '_dizin.json', list(k)); self.s._eks = {}


class Guncellik(Ekran):
    """Arşiv raporu listesindeki "neden": üretimle aynı ölçüt."""
    def neden(self, mod='hizli'):
        self.s._eks = {}; return {x['birim']: x for x in self.s._toplu_eksik_hesap(mod)['birimler']}

    def tek(self, **k):
        self.dizin(self.kayit(A, **k), self.kayit(B)); r = self.neden(); self.assertLessEqual(set(r), {A}); return r.get(A) and (r[A]['neden'], r[A]['ne'])

    def test_yeni_ve_guncel(self):
        r = self.neden(); self.assertEqual({k: (x['neden'], x['cekim'], x['yeni']) for k, x in r.items()}, {A: ('yeni', 3, 3), B: ('yeni', 1, 1)}); self.assertEqual(r[A]['ne'], ['hiç üretilmemiş'])
        self.assertIsNone(self.tek()); self.s._eks = {}; self.assertEqual({k: v for k, v in self.s._toplu_eksik_hesap('hizli').items() if k != 'birimler'}, {'toplam': 2, 'eski_ad': [], 'tum': {A: 3, B: 1}})

    def test_degisti(self):
        self.dizin(self.kayit(A), self.kayit(B)); ortak.is2_yap(self.a / B / 'Ü3-91001/IR_99.IS2', ek='y'); r = self.neden(); self.assertEqual(list(r), [B])
        self.assertEqual((r[B]['neden'], r[B]['yeni'], r[B]['ne'], r[B]['fark']), ('degisti', 1, ['1 yeni çekim'], {'yeni': ['Ü3-91001/IR_99.IS2']}))
        (self.a / B / 'Ü3-91001/IR_99.IS2').unlink(); (self.a / A / 'Ü2-90001/IR_90002.IS2').unlink(); r = self.neden(); self.assertEqual((list(r), r[A]['ne'], r[A]['yeni']), ([A], ['1 çekim kaldırıldı'], 0))

    def test_surum_ad_bicim_buyuk(self):
        im = tr.parca_imza(self.a, self.birim(A)); self.assertEqual(self.tek(oi='x', im={**im, 'surum': 'x'}), ('surum', ['program sürümü değişti'])); self.assertEqual(self.tek(oi='x', im={**im, 'esik': 'x'}), ('surum', ['eşikler değişti']))
        self.assertEqual(self.tek(im={**im, 'liste': 'x'}), ('ad', ['pano listesi (Excel) değişti'])); self.assertEqual(self.tek(im={**im, 'secim': 'x'}), ('ad', ['çekimlerin panosu seçildi']))
        self.assertEqual(self.tek(mb=30, max_mb=40), ('buyuk', ['bölümü MB sınırını aşıyor'])); ao.ayar_yaz(gizli_uyari=[f'hizli|{A}|buyuk|15']); self.assertIsNone(self.tek(mb=30, max_mb=40)); self.assertEqual(self.tek(bolumler=2)[0], 'bicim')
        ao.ayar_yaz(excel=True); self.dizin(self.kayit(A), self.kayit(B)); yaz(self.h / B / 'r.xlsx'); r = self.neden(); self.assertEqual({k: (x['neden'], x['ne']) for k, x in r.items()}, {A: ('bicim', ['PDF/Excel eksik'])})

    def test_elle_isaret(self):
        self.dizin(self.kayit(A), self.kayit(B)); self.dizin(self.kayit(A, 'tam'), self.kayit(B, 'tam'), mod='tam'); cagri = []; self.yama(tr, 'elle_eskiyen', lambda dz, hizli=False: cagri.append(hizli) or {A})
        for m in ('hizli', 'tam'):
            self.assertEqual({k: (x['neden'], x['ne']) for k, x in self.neden(m).items()}, {A: ('elle', ['elle işaretler değişti'])})
            self.assertIn({'birim': A, 'neden': 'elle'}, self.s.toparla_plan(m)['yeniden'])
        self.assertEqual(cagri, [True, True, False, False])

    def test_elle_bekleyen(self):   # "Değişiklikleri incele": yeni işaret, geri alınan işaret, işlenmiş işaret
        import elle
        a, a2, b = 'a1', 'a2', 'b1'; yol = {A + '/Ü2-90001/IR_1.IS2': a, A + '/Ü2-90001/IR_2.IS2': a2, B + '/Ü3-91001/IR_3.IS2': b}
        for y, s in yol.items():
            self.s.idx.db.execute('REPLACE INTO dosya VALUES(?,1,1,?,?,?,?,?,?,?,?,?)', (y, s, 'G', 'S', y.split('/')[-2], 'ad', '', '', '', ''))
        k = {'karar': 'kapat', 'neden': 'pano dışı', 'ad': 'S1', 'tmax': 60.0}; E = {a: [k, {**k, 'ad': 'S2'}], b: [k]}
        self.yama(elle, 'hepsi', lambda hizli=False: E); self.yama(elle, 'yollar', lambda hizli=False: {s: [y for y, t in yol.items() if t == s] for s in E})
        self.dizin(self.kayit(A, elle={a2: 'eski'}), self.kayit(B, elle={b: elle.anahtar([k])})); r = {x['sha']: x for x in self.s.elle_bekleyen()['cekim']}
        self.assertEqual({s: (x['ne'], x['birim'], x['mod']) for s, x in r.items()}, {a: (['2 pano dışı'], A, ['hizli']), a2: (['işaret geri alındı'], A, ['hizli'])})
        self.assertEqual(tr.elle_eskiyen(tr.dizin_oku(self.h), True), {A})

    def test_uretimle_ayni_karar(self):   # ekranda eski görünen = Güncelle'nin üreteceği
        im = tr.parca_imza(self.a, self.birim(A))
        for k in ({}, {'oi': 'x'}, {'im': {**im, 'liste': 'x'}}, {'mb': 30, 'max_mb': 40}, {'bolumler': 2}, {'im': {**im, 'secim': 'x'}}):
            with self.subTest(k):
                self.dizin(self.kayit(A, **k), self.kayit(B)); self.assertEqual(set(self.neden()), {b.relative_to(self.a).as_posix() for b, _ in tr.uretilecekler(self.a, tr.birimler(self.a, ['']), self.h, 'hizli', ['.pdf'], 15)})

    def test_okunamayan_dizin_kullaniciya_soylenir(self):
        """Sürekli "hesaplanıyor" ya da "Henüz üretilmedi" değil; neden ve varsa hata kodu. Düzelince uyarı kalkar."""
        self.yama(tr.time, 'sleep', lambda s: None); f = tr.sis(self.h) / '_dizin.json'; yaz(f, '[{'); r = self.s.toplu_eksik('hizli')
        self.assertFalse(r['hesaplaniyor']); self.assertIn('Rapor listesi okunamadı (dosya bozuk)', r['hata'])
        m = self.s.toplu_durum()['modlar'][0]; self.assertNotIn('rapor', m); self.assertIn('dosya bozuk', m['dizin_hata'])
        self.dizin(self.kayit(A), self.kayit(B)); self.assertEqual(self.s.toplu_eksik('hizli'), {'birimler': [], 'toplam': 2, 'eski_ad': [], 'tum': {A: 3, B: 1}, 'hesaplaniyor': False})
        e = OSError(22, 'ağ'); e.winerror = 59; self.assertEqual([tr.hata_kodu(x) for x in (e, OSError(5, 'x'), ValueError('x'))], ['Windows hata kodu 59', 'hata kodu 5', 'dosya bozuk'])

    def test_okunamayan_dizin(self):   # bütün klasörler "hiç üretilmemiş" görünmesin
        yaz(tr.sis(self.h) / '_dizin.json', '[{'); self.yama(tr.time, 'sleep', lambda s: None); self.assertRaises(OSError, self.neden); self.assertEqual(self.s._toplu_eksik_hesap('yok'), {'birimler': []})


class Toplu(Ekran):
    TARA = True

    def gunluk(self, *sat):
        yaz(tr.sis(self.h) / '_uretim_gunlugu.txt', '\n'.join(time.strftime('%d.%m.%Y %H:%M:%S ', time.localtime(time.time() - 100 + i * 10)) + x for i, x in enumerate(sat)) + '\n')

    def durum(self):
        return self.s.toplu_durum()['modlar'][0]

    def test_ilk_uretim_iki_kez_baslamaz(self):
        self.s.toplu_baslat('hizli', [], False, 'oto'); self.assertIn('hata', self.s.toplu_baslat('hizli', [], False, 'oto'))

    def test_durum(self):
        self.gunluk('BITTI 1 rapor'); self.dizin(self.kayit(A), self.kayit(B, Acil=0, **{'İzle': 4})); m = self.durum(); self.assertEqual([m[k] for k in ('mod', 'ad', 'rapor', 'pano', 'cekim', 'acil', 'oncelikli', 'izle', 'calisiyor')], ['hizli', 'Hızlı tarama', 2, 4, 4, 1, 0, 4, False])
        self.gunluk('BASLA mod=hizli birim=2 çekim=4', f'HATA {A}: çıkış 1 · disk dolu', 'YENIDEN 1', f'TAMAM [1/2] {A} · 3 çekim', f'DUZELDI {A}', f'HATA {B} bölüm 1: çıkış 1 · bozuk', 'BITTI 1 rapor · 3 dk')
        m = self.durum(); self.assertEqual((m['birim'], m['biten'], m['hata'], m['hatalar'], m['durduruldu'], m['sure_dk']), (2, 1, 1, [{'birim': B, 'mesaj': 'çıkış 1 · bozuk'}], False, 3)); T = self.s.toplu_durum(); self.assertEqual((T['birimler'], T['gruplar']), ([A, B], [A.split('/')[0], B.split('/')[0]]))
        self.dizin(self.kayit(A)); f = tr.sis(self.h) / '_dizin.json'; self.assertEqual(self.durum()['rapor'], 1); f.write_text('[{', encoding='utf-8'); self.yama(tr.time, 'sleep', lambda s: None); m = self.durum(); self.assertEqual((m['rapor'], m['dizin_eski']), (1, True))   # ağ koptu: son bilinen

    def test_baslat_komutu(self):
        self.gunluk('BITTI 1 rapor'); self.assertEqual(self.s.toplu_baslat('hizli', [A], False, 'cpu'), {'ok': True}); c = self.p[0].cmd; self.assertEqual(c[3:], [str(ortak.KOK / 'toplu_rapor.py'), A, '--arsiv', str(self.a), '--cihaz', 'cpu', '--hedef', str(self.h.parent), '--excelsiz', '--max-mb', '15'])
        self.assertEqual(self.p[0].ek['env']['FLUKE_ORTAK_ANALIZ'], str(self.h.parent / '_sistem' / 'analiz_ortak')); self.assertEqual(self.s.toplu_baslat('hizli', [], False, 'oto')['hata'], 'bu tür zaten çalışıyor')
        self.s.toplu_baslat('tam', [], True, 'oto', True); c = self.p[1].cmd; self.assertLessEqual({'--tam', '--ensemble', '--zorla'}, set(c)); self.p[1].kod = 0; self.assertIn('ikisi birden', self.s.toplu_baslat('tam', [], False, 'oto', bicim={'pdf': False, 'excel': False, 'max_mb': 15})['hata'])
        self.assertIn('bulunamadı', self.s.toplu_baslat('tam', ['yok'], False, 'oto')['hata']); self.assertIn('bulunamadı', self.s.toplu_baslat('tam', ['..'], False, 'oto')['hata']); self.assertIn('hata', self.s.toplu_baslat('x', [], False, 'oto')); self.assertEqual(len(self.p), 2)

    def test_eski_surum_calisirken_baslamaz(self):
        self.yama(arayuz_toplu, 'kilit_bilgi', lambda d: {'pc': 'BASKA', 'kullanici': 'u', 'basla': '1', 'bende': False}); self.assertIn('BASKA', self.s.toplu_baslat('hizli', [], False, 'oto')['hata']); self.assertEqual(self.p, [])

    def test_sira(self):
        s = self.s; [self.assertEqual(s.toplu_sira(m, k, False, 'oto'), {'ok': True, 'sira': n}) for n, (m, k) in enumerate((('hizli', [A]), ('tam', []), ('hizli', [B])), 1)]; self.assertIn('zaten sırada', s.toplu_sira('hizli', [A], False, 'oto')['hata'])
        for i, k in enumerate(s.kuyruk):
            k['id'] = str(i)
        s.sira_duzenle(tasi='2', yon=-1); s.sira_duzenle(tasi='0', yon=-1); self.assertEqual([k['id'] for k in s.kuyruk], ['0', '2', '1']); s.sira_duzenle(sil='2'); self.assertIn('hata', s.sira_duzenle(sil='2'))
        self.assertEqual([k['id'] for k in json.loads(ao.SIRA_F.read_text(encoding='utf-8'))] if ao.SIRA_F.exists() else [k['id'] for k in json.loads(arayuz_toplu.SIRA_F.read_text(encoding='utf-8'))], ['0', '1'])   # program kapanıp açılınca sürer
        f = self.h.parent / '_sistem/_sira' / f'{BEN}.json'; self.assertEqual(len(json.loads(f.read_text(encoding='utf-8'))['sira']), 2); yaz(f.with_name('BASKA.json'), {'pc': 'BASKA', 'sira': [{'ad': 'x'}]}); self.assertEqual([x['pc'] for x in s.diger_siralar()], ['BASKA'])
        s.sira_duzenle(sil='0'); s.sira_duzenle(sil='1'); self.assertFalse(f.exists()); self.assertTrue(f.with_name('BASKA.json').exists())

    def test_duraklat_iptal(self):
        s = self.s; self.h.mkdir(parents=True); self.gunluk('BASLA mod=hizli birim=2', f'TAMAM [1/2] {A} · 3 çekim', 'DURDURULDU 1 rapor · 1 dk'); self.assertTrue(self.durum()['durduruldu']); s.toplu_durdur('hizli'); self.assertTrue(tr.durdur_yolu(self.h, BEN).exists())
        self.assertEqual(s.toplu_iptal('hizli'), {'ok': True}); self.assertFalse(self.durum()['durduruldu']); self.assertFalse((self.out / '_toplu/hizli/_iptal').exists())   # duraklatılmış iş: Sürdür kalkar, süreç yok
        s.toplu_baslat('hizli', [], False, 'oto'); self.assertEqual(s.toplu_iptal('hizli'), {'ok': True, 'calisiyor': True}); self.assertTrue((self.out / '_toplu/hizli/_iptal').exists()); self.assertIn('hata', s.toplu_iptal('x')); self.assertIn('hata', s.toplu_durdur('x'))

    def test_toparla(self):
        self.dizin(self.kayit(A), self.kayit(B, mb=30, max_mb=40)); yaz(self.h / A / 'r.xlsx'); art = yaz(self.h / A / 'eski - Part 2.pdf', 'e'); not_ = yaz(self.h / A / 'Bakım notlarım.xlsx'); yeni = yaz(self.h / A / 'yeni - Part 3.pdf'); eskit(art, not_); yaz(self.h / A / 'not.txt'); ortak.is2_yap(self.a / A / 'Ü2-90001/IR_99.IS2', ek='y')
        k = yaz(tr.sis(self.h) / '_calisanlar' / f'{BEN}_999999.json', {'pc': BEN, 'pid': 999999}); bas = yaz(tr.sis(self.h) / '_calisanlar' / 'BASKA_5.json', {'pc': 'BASKA', 'pid': 5}); self.yama(iy, 'surec_dogrula', lambda *a: None)
        p = self.s.toparla_plan('hizli'); self.assertEqual({k: p[k] for k in ('yeniden', 'artik', 'kayit')}, {'yeniden': [{'birim': B, 'neden': 'buyuk'}], 'artik': [f'{A}/eski - Part 2.pdf'], 'kayit': [{'pid': 999999, 'pc': BEN}]})   # yeni çekim Toparla'ya girmez
        self.assertTrue(art.exists()); self.assertTrue(self.s.toparla('hizli')['ok']); self.assertFalse(art.exists()); self.assertTrue(not_.exists() and yeni.exists());   # kullanıcının dosyası ve az önce yazılan yerinde
        self.assertEqual([f.read_text() for f in (self.h / '_eski').rglob('*.pdf')], ['e'])   # silinmez, taşınır
        self.assertEqual((k.exists(), bas.exists(), len(list((tr.sis(self.h) / '_kapanan').iterdir()))), (False, True, 1)); self.assertTrue((self.h / A / 'r.pdf').exists() and (self.h / A / 'r.xlsx').exists()); self.assertEqual(self.p[0].cmd[4], B); self.assertNotIn('--zorla', self.p[0].cmd)

    def test_toparla_ayni_isi_ikinci_kez_baslatmaz(self):   # ikinci tık: süren ya da sırada bekleyen klasör yeniden istenmez
        s = self.s; self.dizin(self.kayit(A), self.kayit(B, mb=30, max_mb=40)); s.toparla('hizli'); self.assertEqual(len(self.p), 1); p = s.toparla_plan('hizli')
        self.assertEqual((p['yeniden'], p['suren']), ([], [{'birim': B, 'durum': 'calisiyor'}])); r = s.toparla('hizli'); self.assertEqual((len(self.p), s.kuyruk), (1, [])); self.assertIn('zaten yenileniyor', r['yapilan'][-1])
        s._eks = {}; (self.h / A / 'r.pdf').unlink(); s.toparla('hizli'); self.assertEqual([k['kapsam'] for k in s.kuyruk], [[A]]); s.toparla('hizli'); self.assertEqual(len(s.kuyruk), 1)   # başka klasör sıraya girer, bir kez
        self.assertEqual({x['birim']: x['durum'] for x in s.toparla_plan('hizli')['suren']}, {A: 'sirada', B: 'calisiyor'})

    def test_toparla_bitmis_klasoru_siraya_ekler(self):   # iş sürerken klasör bitti, sonra işaret kondu: "zaten yenileniyor" denip atlanıyordu (1.17.0)
        s = self.s; self.dizin(self.kayit(A), self.kayit(B)); s.toplu_baslat('hizli', [], False, 'oto'); (self.h / A / 'r.pdf').unlink(); s._eks = {}
        self.assertEqual({x['birim']: x['durum'] for x in s.toparla_plan('hizli')['suren']}, {A: 'calisiyor'})   # sırası gelmedi
        self.dizin(self.kayit(A), self.kayit(B)); (self.h / A / 'r.pdf').unlink(); p = s.toparla_plan('hizli'); self.assertEqual((p['suren'], [x['birim'] for x in p['yeniden']], p['calisiyor']), ([], [A], True))
        s.toparla('hizli'); self.assertEqual([k['kapsam'] for k in s.kuyruk], [[A]]); self.assertEqual(len(self.p), 1)

    def test_acik_dosya_kapaninca_toparlanir(self):   # açıkken yeniden üretmek yine yazamaz; kapanınca Toparla'ya girer
        from unittest import mock as m
        self.dizin(self.kayit(A, oi=''), self.kayit(B))
        with m.patch.object(tr, 'yazilamayan_dosyalar', lambda h, es: ['r.pdf']):
            p = self.s.toparla_plan('hizli'); self.assertEqual((p['yeniden'], p['acik']), ([], [{'birim': A, 'dosya': ['r.pdf']}]))
        p = self.s.toparla_plan('hizli'); self.assertEqual((p['yeniden'], p['acik']), ([{'birim': A, 'neden': 'yazilamadi'}], []))
        f = self.h / A / 'r.pdf'; z = f.stat().st_mtime_ns; self.assertEqual(tr.yazilamayan_dosyalar(self.h, tr.dizin_oku(self.h)), []); self.assertEqual(f.stat().st_mtime_ns, z)
        with f.open('rb'):   # gerçekten açık dosya
            self.assertIn('r.pdf', tr.yazilamayan_dosyalar(self.h, [{'yol': f'{A}/r.pdf'}]))

    def test_adi_degisen_klasor(self):   # eski adla duran rapor söylenir, onaylanınca silinmeden kenara alınır
        self.dizin(self.kayit(A), self.kayit(B)); y = A.rsplit('/', 1)[0] + '/YENI AD'; (self.a / A).rename(self.a / y); ri.klasor_listesi.__globals__.get('_KLASOR', {}).clear() if '_KLASOR' in ri.klasor_listesi.__globals__ else None
        self.s._eks = {}; r = self.s._toplu_eksik_hesap('hizli'); self.assertEqual(r['eski_ad'], [{'birim': A, 'yeni': y, 'rapor': 1}])
        self.assertIn('hata', self.s.eski_adliyi_kaldir('hizli', B)); r = self.s.eski_adliyi_kaldir('hizli', A); self.assertEqual(r, {'ok': True, 'dosya': 1}); self.assertEqual([tr.birim_of(x) for x in tr.dizin_oku(self.h)], [B])
        self.assertFalse((self.h / A / 'r.pdf').exists()); self.assertEqual(len(list((self.h / '_eski').rglob('r.pdf'))), 1); self.s._eks = {}; self.assertEqual(self.s._toplu_eksik_hesap('hizli')['eski_ad'], [])

    def test_baska_arsivin_raporu_eski_ad_sayilmaz(self):
        k = self.kayit(B); self.dizin(self.kayit(A), {**k, 'yol': 'X/Y/r.pdf', 'birim': 'X/Y'}); tr.dokum_yaz(self.h, 'X/Y', 'ki', {'X/Y/P/IR_1.IS2': [5, 5]}); self.assertEqual(self.s._toplu_eksik_hesap('hizli')['eski_ad'], [{'birim': 'X/Y', 'yeni': '', 'rapor': 1}])   # arşivin kendi RAPORLAR'ı: klasör silinmiş
        h = self.t / 'ayri' / 'Hızlı tarama'; tr.dokum_yaz(h, 'X/Y', 'ki', {'X/Y/P/IR_1.IS2': [5, 5]}); self.assertEqual(tr.eski_adli(self.a, h, {'X/Y': [1]}, tr.birimler(self.a, [''])), [])   # ayrı klasör: başka arşivin raporu olabilir

    def test_toparla_oteki_arsivin_raporunu_tasimaz(self):   # ortak rapor klasörü iki arşivle
        self.dizin(self.kayit(A), self.kayit(B)); eskit(yaz(self.h / A / 'oteki - Part 1.pdf'), yaz(self.h / A / 'artik - Part 1.pdf')); u = self.birim(A); tr.dokum_yaz(self.h, A, 'ki', tr.kaynak_dokum(self.a, u), {'oteki - Part 1'})
        self.assertEqual(self.s.toparla_plan('hizli')['artik'], [f'{A}/artik - Part 1.pdf'])
        k = yaz(tr.sis(self.h) / '_kilit' / (tr.birim_ozeti(A) + '.json'), {'pc': 'BASKA', 'pid': 5}); self.assertEqual(self.s.toparla_plan('hizli')['artik'], []); k.unlink()   # başka bilgisayar o an yayımlıyor

    def test_arsiv_yokken_sira_bekler(self):
        """Ağ ya da disk yokken sıradaki iş düşmez; arşiv gelince başlar."""
        s = self.s; s.toplu_sira('hizli', [A], False, 'oto'); s.toplu_sira('tam', [B], False, 'oto'); yok = self.a.with_name('kopuk'); s.root = yok; s._temiz = True

        def tur(n):
            with mock.patch.object(arayuz_toplu.time, 'sleep', side_effect=[None] * n + [SystemExit]), self.assertRaises(SystemExit):
                arayuz_toplu.TopluUretim._kuyruk_isle(s)
        tur(3); self.assertEqual((len(s.kuyruk), self.p), (2, [])); self.assertIn('ulaşılamıyor', s.kuyruk_hata); self.assertFalse(yok.exists())
        s.root = self.a; ao.ayar_yaz(cikti=str(self.t / 'kopuk_ag' / 'raporlar')); tur(2); self.assertEqual((len(s.kuyruk), self.p), (2, [])); self.assertIn('rapor klasörüne', s.kuyruk_hata); ao.ayar_yaz(cikti=None)
        tur(3); self.assertEqual((len(s.kuyruk), len(self.p), s.kuyruk_hata), (1, 1, ''))   # ilki başladı, ikincisi onun bitmesini bekler

    def test_uretim_surerken_cikti_klasoru_degismez(self):
        s = self.s; d = self.t / 'dis'; d.mkdir(); s.toplu_baslat('hizli', [A], False, 'oto'); self.assertIn('hata', s.cikti_degis(str(d), 0, 0, '')); self.assertIn('hata', s.cikti_degis('', 0, 1, '')); self.assertEqual(s.cikti_kok(), self.a / 'RAPORLAR')
        self.p[0].kod = 0; self.assertTrue(s.cikti_degis(str(d), 0, 0, '')['ok']); self.assertEqual(s.cikti_kok(), d)

    def test_kapsami_bilinmeyen_is_butun_arsivde_surmez(self):   # öteki bilgisayarın duraklattığı ya da eski sürümden kalan
        self.gunluk('BASLA mod=hizli birim=2', 'DURDURULDU 1 rapor · 1 dk'); m = self.durum(); self.assertEqual((m['durduruldu'], m['baska_arsiv']), (True, self.s.KAPSAM_YOK))
        yaz(self.out / '_toplu_hizli_kapsam.json', []); self.assertNotIn('baska_arsiv', self.durum())   # eski biçim: bütün arşiv

    def test_toparla_eksik_bicim(self):
        self.dizin(self.kayit(A), self.kayit(B)); (self.h / A / 'r.pdf').unlink(); self.assertEqual(self.s.toparla_plan('hizli')['yeniden'], [{'birim': A, 'neden': 'bicim'}])

    def test_cikti_klasoru(self):
        s = self.s; d = self.t / 'dis'; d.mkdir(); self.assertTrue(s.cikti_degis(str(d), 0, 0, '')['ok']); self.assertEqual(s.cikti_kok(), d); self.assertIn('hata', s.cikti_degis(str(self.a / A), 0, 0, '')); self.assertIn('hata', s.cikti_degis(str(self.a), 0, 0, '')); self.assertIn('hata', s.cikti_degis(str(d / 'yok'), 0, 0, ''))
        self.assertEqual(s.cikti_kok(), d); s.cikti_degis('', 0, 1, ''); self.assertEqual(s.cikti_kok(), self.a / 'RAPORLAR'); self.assertIn('hata', s.tek_degis(str(self.a / A), 0, 0)); s.tek_degis(str(d), 0, 0); self.assertEqual(s.tek_kok(), d); s.tek_degis('', 0, 1); self.assertEqual(s.tek_kok(), self.out)

    def test_yeniden_analiz(self):
        self.gunluk('BITTI 1 rapor'); self.oku(); s = self.s; S = {r['yol']: r['sha'] for r in s.idx.q('SELECT yol, sha FROM dosya')}; self.assertEqual(len(S), 4); H = [yaz(ri.cache_dir(x) / 'analiz_hizli.json', '{}') for x in S.values()]; T = [yaz(ri.cache_dir(x) / 'analiz.json', '{}') for x in S.values()]
        O = self.h.parent / '_sistem/analiz_ortak'; yaz(O / 'h/_anahtar.txt', 's|hizli'); yaz(O / 't/_anahtar.txt', 's|A_v12_tum'); b = next(v for k, v in S.items() if k.startswith(B)); oh, ot = yaz(O / 'h' / f'{b}.json', '{}'), yaz(O / 't' / f'{b}.json', '{}')
        self.assertTrue(s.yeniden_analiz('hizli', [B])['ok']); self.assertEqual((sum(f.exists() for f in H), all(f.exists() for f in T), oh.exists(), ot.exists()), (3, True, False, True)); self.assertLessEqual({B, '--zorla'}, set(self.p[0].cmd)); self.assertIn('hata', s.yeniden_analiz('hizli', []))   # çalışırken olmaz

    def test_birden_cok_klasor_ve_klasor_gunlugu(self):
        self.gunluk('BITTI 1 rapor'); self.s.toplu_baslat('hizli', [A, B], False, 'cpu'); c = self.p[0].cmd; self.assertEqual(c[4:6], [A, B])
        yaz(self.out / '_toplu/hizli' / tr.birim_ozeti(A) / 'b2/uretim.log', 'son satır'); g = self.s.toplu_gunluk('hizli', A)['gunlukler']; self.assertEqual([(x['bolum'], x['metin']) for x in g], [('2', 'son satır')]); self.assertIn('hata', self.s.toplu_gunluk('hizli', B))

    def test_gunluk_gizleme(self):   # paket herkese açık depoya gider
        m = self.s.maskele(f'{self.a}\\x {BEN} \\\\sunucu1\\pay 10.1.2.3 C:\\Users\\birisi\\x {A}'); [self.assertNotIn(x, m) for x in (str(self.a), BEN, 'sunucu1', '10.1.2.3', 'birisi')]; self.assertIn(A, m)


class Isler(Ekran):
    TARA = True

    def setUp(self):
        super().setUp(); self.canli = (True, None); self.yama(arayuz.State, '_canli', lambda s, j: self.canli)

    def bas(self, **k):
        j = self.s.start([f'{A}/Ü2-90001'], 'Deneme', False, **{'hizli': True, 'excel': False, **k}); return self.s.jobs[j]

    def log(self, j, *sat):
        yaz(pathlib.Path(j['log']), '\n'.join(sat)); return self.s.job(j['id'])

    def test_baslat(self):
        j = self.bas(parca=True, zorla=True, cihaz='cpu'); o = self.out / j['rapor']; c = self.p[0].cmd; self.assertEqual(j['rapor'], 'Üretim 2 - Deneme Bölgesi - Ü2-90001 - hızlı tarama'); self.assertEqual(c[3:], [str(ortak.KOK / 'fluke_rapor.py'), '--liste', str(o / 'kaynaklar.txt'), '--cikti', str(o), '--kok', str(self.a), '--kapsam', 'Deneme', '--cihaz', 'cpu', '--hizli', '--zorla', '--excelsiz', '--max-mb', '15'])
        self.assertEqual((o / 'kaynaklar.txt').read_text(encoding='utf-8'), f'{A}/Ü2-90001'); self.assertEqual(self.p[0].ek['cwd'], self.a); self.assertEqual(self.s.cakisan([A]), ['Deneme']); self.assertEqual(self.s.cakisan([B]), [])
        for y, k in ((['..'], {}), (['yok'], {}), ([A], {'pdf': False, 'excel': False})):
            self.assertRaises(ValueError, self.s.start, y, '', False, **k)
        self.assertEqual(len(self.p), 1); self.s.start([A], '', True); self.assertIn('--ensemble', self.p[1].cmd); self.assertNotIn('--hizli', self.p[1].cmd); a = self.s.start([A], '', False, analiz=True); self.assertEqual(self.s.jobs[a]['rapor'], '_analiz/' + a); self.assertIn('--yalniz-analiz', self.p[2].cmd)

    def test_bicim_secimi(self):
        self.bas(pdf=False, excel=True)['durum'] = 'bitti'; self.bas(excel=True); self.assertEqual([[x in p.cmd for x in ('--pdfsiz', '--excelsiz')] for p in self.p], [[True, False], [False, False]])

    def test_ag_arsivi_taninir(self):   # ağdaki arşivde önce yerel kopya; yerelde kopya yok
        self.assertFalse(self.s.yerel_kopya_acik()); self.yama(self.s, 'root', pathlib.Path(r'\\sunucu\pay\arsiv')); self.assertTrue(self.s.yerel_kopya_acik()); self.assertTrue(ri._ag_yolu(r'\\sunucu\pay')); self.assertFalse(ri._ag_yolu(self.t))

    def test_onayda_rapor_tahmini(self):
        self.yama(arayuz.State, 'yerel_kopya_acik', lambda s: True); k, i = self.s.kopya_kontrol('hizli', [], True), self.s.kopya_kontrol_ikisi(True)
        self.assertEqual(([x['dosya'] for x in k['uretim']], len(i['uretim'])), ([k['birim']], 2)); self.assertTrue(k['uretim'][0]['pdf'])
        yaz(tr.sis(self.h) / '_dizin.json', '{bozuk'); self.assertEqual(self.s.kopya_kontrol('hizli', [], True)['uretim'][0]['dosya'], k['birim'])   # dizin okunamıyor: tahmin yine çıkar
        self.yama(tr, 'rapor_tahmini', mock.Mock(side_effect=OSError('ağ'))); k = self.s.kopya_kontrol('hizli', [], True); self.assertEqual((k['kopya'], k['uretim']), (True, [None]))   # tahmin çıkmazsa başlatma engellenmez

    def test_kalan_sure(self):
        j = self.bas(); self.log(j, 'TOPLAM 10', '1/10 IR_1 Acil hiza=kabul kaynak=yeni'); h = self.s.hiz[j['id']]; h[0] = (h[0][0] - 60, 1)
        self.assertAlmostEqual(self.log(j, 'TOPLAM 10', '4/10 IR_4 Acil hiza=kabul kaynak=yeni')['kalan'], 120, delta=30)   # 3 çekim 60 sn: kalan 6 çekim ≈120 sn

    def test_ilerleme_ve_bitis(self):
        j = self.bas(); r = self.log(j, 'TOPLAM 4', 'CIHAZ GPU', '1/4 IR_1 Acil hiza=kabul kaynak=yeni', '2/4 IR_2 Temiz hiza=uyumsuz kaynak=onbellek'); self.assertEqual([r[k] for k in ('durum', 'toplam', 'yapilan', 'yeni', 'onbellek', 'cihaz_ad', 'devam_edebilir')], ['calisiyor', 4, 2, 1, 1, 'GPU', False]); self.assertEqual(r['hiza'], {'kabul': 1, 'belirsiz': 0, 'uyumsuz': 1})
        yaz(ri.rapor_dosya(self.out / j['rapor'], '.pdf')); self.canli = (False, 0); r = self.log(j, 'TOPLAM 4', '4 çekim (4 yeni analiz), 5 s'); self.assertEqual((r['durum'], r['dosya'], r['zip'], r['hazir']), ('bitti', {'pdf': True, 'xlsx': False}, 'pdf', True))

    def test_bitis_nedenleri(self):
        for sat, kod, ne, dv in ((['DURAKLATILDI 2/4'], 3, 'duraklatildi', True), (['Traceback', 'OSError: disk'], 1, 'hata', True), (['Okunabilir IS2 çekimi yok; rapor üretilmedi.'], None, 'hata', True), (['TOPLAM 4'], None, 'yarim', True), (['Rapor güncel; x'], 0, 'bitti', False)):
            with self.subTest(ne=ne, sat=sat):
                self.canli = (True, None); j = self.bas(zorla=True); self.canli = (False, kod); r = self.log(j, *sat); self.assertEqual((r['durum'], r['devam_edebilir'], self.s.jobs[j['id']]['durum']), (ne, dv, ne)); self.assertEqual(bool(r['hata']), ne == 'hata'); time.sleep(.002)

    def test_duraklat_devam(self):
        j = self.bas(ad='Adım', excel=True); b = pathlib.Path(j['log']).parent / '_duraklat'; self.s.duraklat(j['id']); self.assertTrue(b.exists()); self.assertEqual(self.s.job(j['id'])['durum'], 'duraklatiliyor'); self.s.devam(j['id']); self.assertEqual(len(self.p), 1)   # hâlâ çalışıyor
        self.canli = (False, 3); self.log(j, 'DURAKLATILDI'); self.s.devam(j['id']); self.assertFalse(b.exists()); self.assertEqual(self.p[0].cmd, self.p[1].cmd); self.assertEqual((len(self.s.jobs), self.s.jobs[j['id']]['durum']), (1, 'calisiyor'))

    def test_ayni_rapora_iki_surec_yazmaz(self):
        """Duraklatılan iş, aynı seçim başka işte üretilirken sürdürülemez; o bitince sürer."""
        j = self.bas(); time.sleep(.002); self.s.jobs[j['id']]['durum'] = 'duraklatildi'; k = self.bas(); self.assertEqual(k['rapor'], j['rapor']); n = len(self.p)
        with self.assertRaises(ValueError):
            self.s.devam(j['id'])
        self.assertEqual((len(self.p), self.s.jobs[j['id']]['durum']), (n, 'duraklatildi')); self.s.jobs[k['id']]['durum'] = 'bitti'; self.s.devam(j['id']); self.assertEqual(len(self.p), n + 1)

    def test_kopyadan_sonra_baslatilamayan_is_takilmaz(self):
        j = self.bas(); j['durum'] = 'kopyalaniyor'; self.assertTrue(self.s._bende_is_var()); self.yama(arayuz_isler.tr, 'kopya_ihtiyaci', lambda *a: {'cekim': 1, 'toplam': 1, 'bos': 9, 'gerekli': 1}); self.yama(arayuz_isler.tr, 'ayna_kapsam', lambda *a: self.t)
        self.yama(self.s, '_surec_baslat', mock.Mock(side_effect=OSError('yok'))); self.s._kopyala_baslat(j['id'], j['yollar'], ['x', '--kok', 'y'], pathlib.Path(j['log']).parent); self.assertEqual(self.s.jobs[j['id']]['durum'], 'hata')

    def test_iptal(self):
        c = []; self.yama(arayuz_isler.subprocess, 'run', lambda a, **k: c.append(a)); j = self.bas(); self.p[0].pid = 4242; self.s.iptal(j['id']); self.assertEqual(c, [['taskkill', '/T', '/F', '/PID', '4242']]); self.canli = (False, 1); r = self.s.job(j['id']); self.assertEqual((r['durum'], r['devam_edebilir']), ('iptal', False))
        self.s.iptal(j['id']); self.assertEqual(len(c), 1); j = self.bas(zorla=True, ad='b'); self.canli = (False, None); self.s.iptal(j['id']); self.assertEqual(len(c), 1)   # numara başka programa geçmiş: kapatılmaz
        j = self.bas(zorla=True, ad='c'); j['durum'] = 'duraklatildi'; self.s.iptal(j['id']); self.assertEqual((j['durum'], len(c)), ('iptal', 1)); self.s.iptal('yok')

    def test_kaldir_geri_kalici(self):
        j = self.bas(); i = j['id']; self.s.kaldir(i); self.assertIn(i, self.s.jobs); j['durum'] = 'bitti'; self.s.kaldir(i); self.assertNotIn(i, self.s.jobs); self.s.geri(i); self.assertIn(i, self.s.jobs)
        j['durum'] = 'kopyalaniyor'; self.s._isler_yaz(); self.s._isler_yukle(); self.assertEqual(self.s.jobs[i]['durum'], 'yarim')   # program kopyalama sırasında kapandı
        self.s.jobs = {str(n): {'id': str(n), 'durum': 'duraklatildi' if n == 100 else 'bitti'} for n in range(100, 200)}; self.s._isler_yaz(); self.s._isler_yukle(); self.assertEqual(len(self.s.jobs), 61); self.assertIn('100', self.s.jobs)

    def test_guncel_rapor_yeniden_uretilmez(self):
        self.yama(arayuz_isler, 'guncel_mi', lambda *a: True); self.yama(ri, 'parca_eksik', lambda *a: False); j = self.bas(); self.assertEqual((j['durum'], self.p), ('guncel', [])); self.bas(zorla=True)['durum'] = 'bitti'; self.assertEqual(len(self.p), 1)
        time.sleep(.002); self.yama(ri, 'parca_eksik', lambda *a: True); self.bas(); self.assertEqual(len(self.p), 2)

    def test_klasorlere_bol(self):
        j = self.s.jobs[self.s.start_bol([A, B], 'Deneme', False, True, 'oto', True, True, False)]; c = self.p[0].cmd; self.assertEqual(j['hedef'], str(self.out / 'Klasör raporları' / 'Deneme' / 'Hızlı tarama')); self.assertEqual(c[4:6], [A, B]); self.assertEqual([c[c.index(x) + 1] for x in ('--hedef', '--is-adi', '--liste-adi')], [str(self.out / 'Klasör raporları' / 'Deneme'), 'bol_' + j['id'], 'Deneme'])
        self.assertIn('--zorla', c); self.assertNotIn('--en-erken', c); g = '01.12.2026 10:00:00 '; r = self.log(j, g + 'BASLA mod=hizli birim=2', g + f'TAMAM [1/2] {A}'); self.assertEqual((r['durum'], r['toplam'], r['yapilan']), ('calisiyor', 2, 1)); self.s.duraklat(j['id']); self.assertTrue(tr.durdur_yolu(j['hedef'], BEN).exists())
        self.canli = (False, 0); self.assertEqual(self.log(j, g + 'BASLA birim=2', g + 'DURDURULDU 1 rapor')['durum'], 'duraklatildi'); self.s.devam(j['id']); c2 = self.p[1].cmd; self.assertEqual(c2[c2.index('--en-erken') + 1], str(j['basla_ilk']))   # biten klasörler baştan üretilmez
        self.assertRaises(ValueError, self.s.start_bol, ['..'], '', False, False, 'oto', True, True, False)

    def test_teslim(self):
        d = self.t / 'dis'; d.mkdir(); j = self.bas(); o = self.out / j['rapor']; yaz(o / 'r.pdf', 'yeni'); yaz(o / 'rapor.json', '{}'); self.assertIsNone(self.s.teslim(j)); ao.ayar_yaz(tek_cikti=str(d)); h = d / j['rapor']; yaz(h / 'r.pdf', 'eski'); yaz(h / 'r - Part 2.pdf'); yaz(h / 'benim.pdf')
        self.assertEqual(self.s.teslim(j), h); self.assertEqual(({f.name for f in h.iterdir()}, (h / 'r.pdf').read_text()), ({'r.pdf', 'benim.pdf'}, 'yeni')); self.assertEqual(j['teslim'], str(h))
        yaz(h / 'r - Part 2.pdf'); self.yama(tr, 'kopyala_atomik', lambda *a: False); self.assertIsNone(self.s.teslim(j)); self.assertIn('r.pdf', j['teslim_hata']); self.assertTrue((h / 'r - Part 2.pdf').exists()); self.assertNotIn('teslim_suruyor', j)

    def test_ag_arsivinde_once_kopya(self):
        self.yama(arayuz.State, 'yerel_kopya_acik', lambda s: True); j = self.bas(); son = time.time() + 120   # robocopy: yoğun bilgisayarda uzun sürebilir
        while self.s.jobs[j['id']]['durum'] == 'kopyalaniyor' and time.time() < son:
            time.sleep(.02)
        c = self.p[0].cmd; self.assertEqual(c[c.index('--kok') + 1], str(tr.ayna_yolu(self.a))); self.assertTrue((tr.ayna_yolu(self.a) / A / 'Ü2-90001/IR_90001.IS2').exists()); self.assertEqual(self.s.jobs[j['id']]['durum'], 'calisiyor')

    def test_tahmin(self):
        self.oku(); T = self.s.uret_tahmin; r = T([A], True); self.assertEqual([r[k] for k in ('cekim', 'hazir', 'yeni', 'yetmez')], [3, 0, 3, '']); S = [x['sha'] for x in self.s.idx.q('SELECT yol, sha FROM dosya') if x['yol'].startswith(A)]; yaz(ri.cache_dir(S[0]) / 'analiz_hizli.json', '{}'); self.assertEqual(T([A], True)['hazir'], 1)
        yaz(ri.cache_dir(S[0]) / 'analiz.json', '{}'); self.assertEqual(T([A])['hazir'], 0)   # dosya var ama hangi modelle belli değil
        o = self.h.parent / '_sistem/analiz_ortak/x'; yaz(o / '_anahtar.txt', ri.ANALIZ_SURUM + '|T_final+sira'); yaz(o / f'{S[1]}.json', '{}'); self.assertEqual((T([A])['hazir'], T([A], ensemble=True)['hazir']), (1, 0)); self.yama(arayuz_isler.shutil, 'disk_usage', lambda p: type('D', (), {'free': 1})); self.assertIn('GB gerekli', T([A])['yetmez'])

    def test_ana_liste(self):
        yaz(ri.rapor_dosya(self.out / 'Rapor 1', '.pdf')); self.s.ana_liste_yaz(); f = self.out / self.s.ANA_LISTE; m = f.read_text(encoding='utf-8'); self.assertIn('Rapor%201/', m); t = f.stat().st_mtime_ns; self.s.ana_liste_yaz(); self.assertEqual(f.stat().st_mtime_ns, t)


class IsYonetimi(Ekran):
    def is_(self, pc, pid, yas=0, ek=None):
        f = yaz(tr.sis(self.h) / '_calisanlar' / f'{pc}_{pid}.json', {'pc': pc, 'pid': pid, 'basla_ts': 1, **(ek or {})}); t = time.time() - yas; os.utime(f, (t, t)); return f

    def L(self):
        return {(j['pc'], j['pid']): (j['durum'], j['eylemler']) for j in iy.listele(self.h.parent, self.s.TOPLU)['isler']}

    def E(self, *a):
        return iy.eylem(self.h.parent, self.s.TOPLU, a[0], 'hizli', *a[1:])

    def test_durumlar(self):
        self.yama(iy, 'surec_dogrula', lambda *a: None); [self.is_('BASKA', i, y) for i, y in enumerate((10, 170, 200, 890, 910, 1790, 1810), 1)]; self.is_(BEN, 9)
        self.assertEqual(self.L(), {('BASKA', 1): ('calisiyor', []), ('BASKA', 2): ('calisiyor', []), ('BASKA', 3): ('gecikiyor', []), ('BASKA', 4): ('gecikiyor', []), ('BASKA', 5): ('yanit_yok', []), ('BASKA', 6): ('yanit_yok', []), ('BASKA', 7): ('yanit_yok', ['terk']), (BEN, 9): ('sahipsiz', ['kapat'])})

    def test_eylemler(self):
        self.yama(iy, 'surec_dogrula', lambda *a: None); f1, f2, b = self.is_('BASKA', 1, 10), self.is_('BASKA', 2, 2000), self.is_(BEN, 9)
        for a in (('terk', 'BASKA', 1), ('kapat', 'BASKA', 1), ('durdur', 'BASKA', 1), ('zorla', 'BASKA', 2), ('zorla', BEN, 9), ('terk', BEN, 9), ('x', BEN, 9), ('kapat', BEN, 77)):
            self.assertIn('hata', self.E(*a), a)
        self.assertTrue(f1.exists() and f2.exists() and b.exists()); self.assertTrue(self.E('kapat', BEN, 9)['ok']); self.assertFalse(b.exists()); self.assertEqual(len(list((tr.sis(self.h) / '_kapanan').iterdir())), 1); self.assertTrue(self.E('terk', 'BASKA', 2)['ok']); self.assertTrue(tr.terk_yolu(self.h, 'BASKA', 2).exists()); self.assertEqual(self.L()['BASKA', 2][0], 'terk')
        t = time.time() + 60; os.utime(f2, (t, t)); self.assertEqual(self.L()['BASKA', 2][0], 'calisiyor'); self.assertFalse(tr.terk_yolu(self.h, 'BASKA', 2).exists())   # o bilgisayar geri döndü

    def test_baska_bilgisayarin_isi_durdurulamaz(self):   # aynı süreç numarası burada da varsa bile
        P = mock.Mock(pid=1, cmdline=lambda: ['python', 'toplu_rapor.py'], children=lambda recursive=True: []); self.yama(iy, 'surec_dogrula', lambda *a: P); K = self.yama(tr, 'agaci_kapat', mock.Mock(return_value=0)); self.is_('BASKA', 1); self.is_(BEN, 1)
        for t in ('durdur', 'zorla'):
            self.assertIn('hata', self.E(t, 'BASKA', 1))
        K.assert_not_called(); self.assertTrue(self.E('durdur', BEN, 1)['ok']); self.assertTrue(tr.durdur_yolu(self.h, BEN).exists()); self.assertTrue(self.E('zorla', BEN, 1)['ok']); K.assert_called_once_with(P)

    def test_baska_surec_dogrulanmaz(self):
        self.assertIsNone(iy.surec_dogrula(os.getpid(), None)); self.assertIsNone(iy.surec_dogrula(999999999, None))



class IkiArsiv(Ekran):
    """Aynı yolları taşıyan iki arşiv: A (self.a, üretilmiş) ve B (self.b)."""
    TARA = True

    def setUp(self):
        super().setUp(); self.b = ortak.arsiv_yap(self.t / 'arsiv_b', {f'{A}/Ü2-90001': [(31, ()), (32, ()), (33, ())], f'{B}/Ü3-91009': [(34, ())]})
        for f in self.b.rglob('*.IS2'):
            os.utime(f, (ortak.ZAMAN + 365 * 86400,) * 2)
        self.yama(arayuz, 'ayar_yaz', lambda **k: None); self.yama(arayuz, 'olcum_tazele', lambda *a: None); self.yama(arayuz, 'onbellek_bakim', lambda *a: None); self.uret(self.a, 'Acil')

    def uret(self, k, sev):
        """Üretimin veritabanına yazdığı: her çekimin kaydı, analizi ve birer bulgusu."""
        i = self.s.idx
        for f in sorted(k.rglob('*.IS2')):
            y = f.relative_to(k); z = f.stat(); h = hashlib.sha256(f.read_bytes()).hexdigest()
            i.put_file(y.as_posix(), z.st_size, z.st_mtime, {'digest': h, 'group': y.parts[0], 'section': y.parts[1], 'panel': y.parts[2], 'title': '', 'date': k.name, 'asset': '', 'match': '', 'note': ''})
            i.put_measurements(h, [(1, 'mcb', 'Otomat', 90, 5, sev, '')]); i.put_analysis(h, 'M|tam', {'surum': 'M', 'align': 'kabul', 'suspect': False, 'dets': [], 'notes': [], 'tmin': 1, 'tmax': 2}, ortaga=False)

    def sec(self, k):
        r = self.s.arsiv_degis(str(k), False); self.assertNotIn('hata', r)

    def gor(self):
        o = self.s.ozet(); return {k: v['bulgu'] for k, v in o['say'].items()}, o['cekim_analiz'], sorted(r['yol'] for r in self.s.idx.q('SELECT yol FROM dosya')), sorted(x['sha'] for x in self.s.ara({}))


class ArsivGecisi(IkiArsiv):
    """Arşiv değişince Özet, bulgular ve çekim listesi yalnız seçili arşivi sayar; geri dönünce sayılar aynen gelir."""

    def test_iki_arsiv_karismaz(self):
        ilk = self.gor(); self.assertEqual(ilk[:2], ({'Acil': 4}, 4)); self.sec(self.b); self.assertEqual(self.gor(), ({}, 0, [], [])); self.uret(self.b, 'İzle'); iki = self.gor()
        self.assertEqual(iki[:2], ({'İzle': 4}, 4)); self.assertEqual(len(iki[2]), 4)
        for k, g in ((self.a, ilk), (self.b, iki), (self.a, ilk)):
            self.sec(k); self.assertEqual(self.gor(), g)

    def test_ayni_arsiv_baska_yoldan(self):
        """Sürücü harfi, ağ yolu ya da taşınmış klasör: boyut ve zaman aynıysa kayıt yeniden okunmadan gelir."""
        import shutil
        ilk = self.gor(); c = self.t / 'sunucu' / 'pay'; shutil.copytree(self.a, c); self.sec(c); self.assertEqual(self.gor(), ilk)

    def test_degismeyen_arsivde_kayda_dokunulmaz(self):
        ilk = self.gor(); self.s.idx.db.execute('UPDATE dosya SET mtime=1'); self.s.idx.db.commit(); self.sec(self.a); self.s.refresh(); self.assertEqual(self.gor(), ilk); self.assertEqual(self.s.idx.q('SELECT COUNT(*) n FROM dosya_diger')[0]['n'], 0)

    def test_uretim_surerken_arsiv_degismez(self):
        self.yama(self.s, '_bende_is_var', lambda: True); r = self.s.arsiv_degis(str(self.b), False); self.assertIn('üretim', r['hata'].lower()); self.assertEqual((self.s.root, len(self.gor()[2])), (self.a, 4)); self.assertTrue(self.s.arsiv_degis(str(self.a), False)['ok'])

    def test_eski_arsivin_suren_taramasi(self):
        """Ağda dakikalar süren tarama bitmeden arşiv değişirse eski taramanın sonucu yenisinin üstüne yazılmaz."""
        gercek = arayuz.tp.inventory

        def yavas(kok, *a, **k):
            r = gercek(kok, *a, **k)
            if kok == self.a:
                self.yama(arayuz.tp, 'inventory', gercek); self.sec(self.b)
            return r
        self.yama(arayuz.tp, 'inventory', yavas); self.s.refresh(); self.assertEqual(self.gor()[2], []); self.assertEqual({x['kod'] for x in self.s.status if x['cekim']}, {'Ü2-90001', 'Ü3-91009'})



class DevamKendiArsivinde(IkiArsiv):
    """Duraklatılan ya da yarım kalan iş yalnız başladığı arşivde sürer; başka arşive geçip dönmek onu bozmaz."""

    def setUp(self):
        super().setUp(); self.canli = (False, 3); self.yama(arayuz.State, '_canli', lambda s, j: self.canli); self.yama(self.s, 'paket_eksik', lambda: None)

    def bas(self, bol=False):
        y = [f'{A}/Ü2-90001']; i = self.s.start_bol(y, 'İş', False, False, 'oto', True, True, False) if bol else self.s.start(y, 'İş', False, hizli=True, excel=False)
        j = self.s.jobs[i]; yaz(pathlib.Path(j['log']), '01.12.2026 10:00:00 BASLA birim=1\n01.12.2026 10:00:00 DURDURULDU 1 rapor' if bol else 'DURAKLATILDI 1/3'); self.assertEqual(self.s.job(i)['durum'], 'duraklatildi'); time.sleep(.002); return i

    def test_baska_arsivde_surmez_donunce_surer(self):
        for bol in (False, True):
            with self.subTest(bol=bol):
                i = self.bas(bol); n = len(self.p); self.sec(self.b)   # duraklatılmış iş geçişi engellemez
                with self.assertRaises(ValueError) as h:
                    self.s.devam(i)
                self.assertEqual(str(h.exception), 'Bu iş arsiv arşivinde başladı; önce o arşivi seçin.'); self.assertEqual((len(self.p), self.s.jobs[i]['durum']), (n, 'duraklatildi'))
                self.sec(self.a); self.s.devam(i); self.assertEqual(len(self.p), n + 1); self.assertEqual(self.p[n].cmd, self.p[n - 1].cmd if not bol else self.p[n].cmd); self.assertIn(str(self.a), self.p[n].cmd); self.s.jobs[i]['durum'] = 'bitti'

    def test_ayni_arsiv_baska_yoldan_surer(self):
        import shutil
        c = self.t / 'sunucu' / 'pay'; shutil.copytree(self.a, c); i = self.bas(); r = self.s.jobs[i]['rapor']; self.sec(c); self.s.devam(i); self.assertEqual((len(self.p), self.s.jobs[i]['rapor']), (2, r)); self.assertIn(str(c), self.p[1].cmd)

    def test_eski_kayitta_arsiv_yok(self):
        i = self.bas(); self.sec(self.b); [self.s.jobs[i].pop(k, None) for k in ('arsiv', 'ornek')]; self.s.devam(i); self.assertEqual(len(self.p), 2)

    def test_yarim_isin_klasoru_ellenmez(self):
        """B'de aynı pano üretilirse A'nın duraklatılmış işinin klasörüne ve günlüğüne yazılmaz."""
        i = self.bas(); r = self.s.jobs[i]['rapor']; self.sec(self.b); k = self.bas(); self.assertNotEqual(self.s.jobs[k]['rapor'], r); self.sec(self.a); self.s.devam(i); self.assertEqual(self.s.jobs[i]['rapor'], r)

    def test_kopyalama_surerken_arsiv_degismez(self):
        i = self.bas(); self.s.jobs[i]['durum'] = 'kopyalaniyor'; self.assertIn('hata', self.s.arsiv_degis(str(self.b), False)); self.assertEqual(self.s.root, self.a)

    def mod(self):
        return next(m for m in self.s.toplu_durum()['modlar'] if m['mod'] == 'hizli')

    def toplu(self, kapsam):
        r = self.s.toplu_baslat('hizli', kapsam, False, 'oto'); self.assertTrue(r.get('ok'), r); self.p[-1].poll = lambda: 0
        yaz(tr.sis(self.s.cikti_kok() / 'Hızlı tarama') / '_uretim_gunlugu.txt', '01.12.2026 10:00:00 BASLA mod=hizli birim=1\n01.12.2026 10:01:00 DURDURULDU 0 rapor · 1 dk')

    def test_arsiv_raporu_kapsami(self):
        """Arşiv raporunda Sürdür, o arşivde duraklatılan kapsamı kullanır (öteki arşivinkini değil)."""
        import shutil
        self.toplu([A]); self.assertEqual((self.mod()['durduruldu'], self.mod()['son_kapsam']), (True, [A])); self.sec(self.b); self.toplu([B]); self.assertEqual(self.mod()['son_kapsam'], [B]); self.sec(self.a); self.assertEqual((self.mod()['son_kapsam'], self.mod().get('baska_arsiv')), ([A], None))
        c = self.t / 'sunucu' / 'pay'; shutil.copytree(self.a, c); self.sec(c); self.assertEqual((self.mod()['son_kapsam'], self.mod().get('baska_arsiv')), ([A], None))
        yaz(self.out / '_toplu_hizli_kapsam.json', [B]); self.assertEqual(self.mod()['son_kapsam'], [B])   # eski biçim

    def test_ortak_cikti_klasorunde_arsiv_raporu(self):
        d = self.t / 'cikti'; d.mkdir(); ao.ayar_yaz(cikti=str(d)); self.toplu([A]); self.sec(self.b); self.assertEqual(self.mod()['baska_arsiv'], 'Bu iş arsiv arşivinde başladı; önce o arşivi seçin.'); self.sec(self.a); self.assertNotIn('baska_arsiv', self.mod())


if __name__ == '__main__':
    unittest.main()
