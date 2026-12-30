"""Sunucu adreslerinin sözleşmesi: arayüzün okuduğu alan adları, hata yanıtları, ve arayuz.html'in çağırdığı her adresin
karşılığı. Sunucu bu süreçte, geçici arşiv ve çıktı klasörüyle açılır; süreç başlatan, pencere açan, ağa çıkan işler sahtedir."""
import contextlib
import http.client
import io
import json
import re
import threading
import time
import unittest
import unittest.mock
import urllib.parse
import zipfile

import ortak
import arayuz
import arayuz_isler
import arayuz_liste
import arayuz_ortak as ao
import arayuz_toplu
import edge_temizlik
import elle  # noqa: F401
import fluke_rapor as fr
import is_yonetimi as iy
import ornek_foto
import pano_secim  # noqa: F401
import rapor_index as ri
import toplu_rapor as tr

A, B = ortak.A_BOLGE, ortak.B_BOLGE
HTML = (ortak.KOK / 'arayuz.html').read_text(encoding='utf-8')
YOK = (404, {'hata': 'yok'})


def ac(isleyici):
    """8805–8815 arasında boş bir kapıda sunucu (öteki programların kapılarına dokunulmaz)."""
    for k in range(8805, 8816):
        with contextlib.suppress(OSError):
            return arayuz.Sunucu(('127.0.0.1', k), isleyici)
    raise unittest.SkipTest('8805–8815 kapılarının hepsi dolu')


class Taban(ortak.Gecici):
    """Bütün testler tek sunucuyu paylaşır; durum değiştiren test kendi değişikliğini geri alır."""
    @classmethod
    def setUpClass(cls):
        t = cls(); t._outcome = None; cls.addClassCleanup(t.doCleanups); ortak.Gecici.setUp(t); cls.kurucu = t; cls.t, cls.out = t.t, t.out; ortak.sicaklik_hatirla(t); cls.a = ortak.arsiv_yap(cls.t / 'arsiv'); cls.p = []
        for ad, v in (('make_pdf', lambda o, b: (o / f'{b}.pdf').write_bytes(b'%PDF')), ('EXCEL', True), ('PDF', True), ('DURAKLAT', None), ('ESIK', fr.ESIK)):
            t.yama(fr, ad, v)
        cls.r = cls.out / 'Deneme'; ortak.sahte_model(t, lambda im: list(ortak.TESPIT))
        with contextlib.redirect_stdout(io.StringIO()):
            fr.main([str(cls.a / x.split('/')[0]) for x in (A, B)] + ['--kok', str(cls.a), '--isci', '1', f'--cikti={cls.r}'])
        cls.s = ortak.durum_kur(t, cls.a, True); cls.s.sistem = {'cuda': False}; cls.cagri = []
        gercek = arayuz_isler.subprocess.Popen

        def baslat(cmd, *a, **k):   # rapor süreci ve Gezgin sahte; dosya kopyalama gerçek; başka süreç (pencere!) açılamaz
            if re.search(r'explorer|_rapor\.py', str(cmd)):
                cls.p.append(ortak.SahteSurec(cmd, **k)); return cls.p[-1]
            if not re.search('robocopy|^ver$', str(cmd)):   # ver: Python'un platform modülü
                raise AssertionError(f'test beklenmeyen süreç başlattı: {cmd}')
            return gercek(cmd, *a, **k)
        t.yama(arayuz_isler.subprocess, 'Popen', type('Popen', (), {'__new__': lambda c, *a, **k: baslat(*a, **k)}))
        t.yama(arayuz_isler.cpu_sinir, 'bagla', lambda *a: None); t.yama(arayuz.os, 'startfile', lambda f: cls.cagri.append(('ac', f)), create=True); t.yama(edge_temizlik, 'bul', lambda *a: []); t.yama(iy, 'surec_dogrula', lambda *a: None)
        for m, ad in ((arayuz, 'guncelle'), (arayuz, 'yeniden_baslat'), (arayuz, 'edge_temizle'), (arayuz, 'guncelleme_durum'), (arayuz.State, 'gunluk_gonder'), (arayuz.State, 'gpu_kur'), (arayuz.State, 'paket_kaldir'), (arayuz_toplu, 'klasor_penceresi'), (arayuz, 'klasor_penceresi'), (arayuz_liste, 'klasor_penceresi'), (arayuz_liste, 'is2_penceresi')):
            t.yama(m, ad, lambda *a, ad=ad, **k: cls.cagri.append((ad, a[-1:], k)) or ({'ok': True} if 'pencere' not in ad else ''))
        cls.sunucu = ac(arayuz.make_handler(cls.s)); cls.kapi = cls.sunucu.server_address[1]; threading.Thread(target=cls.sunucu.serve_forever, kwargs={'poll_interval': .02}, daemon=True).start()
        t.addCleanup(cls.sunucu.server_close); t.addCleanup(cls.sunucu.shutdown); cls.sha = {r['yol'].rsplit('/', 1)[1][:-4]: r['sha'] for r in cls.s.idx.q('SELECT yol, sha FROM dosya')}

    def setUp(self):
        self.cagri.clear(); self.p.clear()

    def ham(self, yol, govde=None, basliklar=None, yontem=None):
        c = http.client.HTTPConnection('127.0.0.1', self.kapi, timeout=60); b = None if govde is None else govde if isinstance(govde, bytes) else json.dumps(govde).encode()
        c.request(yontem or ('GET' if govde is None else 'POST'), urllib.parse.quote(yol, safe='/?&=%'), b, basliklar or {}); r = c.getresponse(); d = r.read(); c.close(); return r.status, r, d

    def iste(self, yol, govde=None, **k):
        s, r, d = self.ham(yol, govde, **k); return s, json.loads(d)

    def ok(self, yol, govde=None):
        s, d = self.iste(yol, govde); self.assertEqual(s, 200, (yol, d)); return d


AYAR = 'liste_yeri liste_n liste_ozel liste_kopuk arsiv arsiv_var arsiv_secili yeniden_baslat ensemble_var cikti cikti_ozel tek_cikti tek_ozel excel pdf max_mb palet kopya_sakla oto_onay cpu_sinir onbellek_gb oto_toparla calisma_sakla arsiv_agda kopya_gb'
PANO = 'grup alan kod ad yollar alan_yol grup_yol anahtar cekim raporlu analizli raporlar toplu tam hizli durum'
# GET adresi → arayüzün okuduğu alanlar ("ad: alt alanlar" ilk ögenin alanları). Yeni alan eklenebilir; eksilen alan testi kaldırır.
GET = {
    '/api/kurulumlar': {'': 'kurulumlar'}, '/api/guncelleme': {}, '/api/hakkinda': {'': 'numara surumler', 'surumler': 'surum tarih maddeler'}, '/api/guncelleme?getir=1': {},
    '/api/durum': {'': 't durum guncelleniyor tarama', 'durum': PANO, 'tarama': 'ag kopya son_sn'},
    '/api/ara': {'*': 'sha no tur eleman tmax dt sev aciklama yol grup alan pano ad tarih isaret'},
    '/api/esik': {'': 'siniflar benzer ortam fark_dusur _tr'}, '/api/esik/ortak': {'': 'durum fark sorun kendi _tr'}, '/api/esik/tablolar': {'': 'tablolar hata secili bekleyen', 'bekleyen': 'rapor arsiv', 'tablolar': 'ad zaman sabit fark'},
    '/api/liste?g=04': {'': 'dosya satir diger tarih', 'satir': 'no ad kod qr qr_kod t qr_farkli'}, '/api/panolar': {'': 'satir sorun excel liste_yeri liste_ozel liste_kopuk', 'satir': 'kod ad g grup bolge bolge_ad cekim pano', 'sorun': 'durum yol'},
    '/api/secim': {'': 'hazir okunuyor gruplar bekleyen'}, '/api/klasorle': {'': 'kaynak hedef alt asama yapilan toplam hata sonuc'}, '/api/klasorle/bekleyen': {'': 'oge geri'},
    '/api/envanter': {'': 'satir tur cekim hizasiz'}, '/api/secenek': {'': 'grup alan alanlar eleman etiketler'},
    '/api/ozet': {'': 'say fabrika en_sicak agac agac_pano cekim_analiz pano_analiz', 'say': 'Acil', 'fabrika': 'grup acil oncelikli izle', 'en_sicak': 'sha tmax eleman aciklama grup pano ad yol n', 'agac': 'grup alan alt acil oncelikli izle pano'},
    '/api/tam_yok': {'': 'n'}, '/api/toplu/elle': {'': 'cekim'},
    '/api/cekimler': {'*': 'sha anahtar olusma hiza supheli tmin tmax eleman notlar one yol grup alan pano ad tarih en notsay'},
    '/api/incele?sha={sha}': {'': 'an', 'an': 'W H amb tmax tmin align affine dets peaks notes'}, '/api/pano?grup=Üretim 2&kod=Ü2-90001': {'': 'pano cekimler aksiyon', 'pano': PANO, 'cekimler': 'yol dosya sha tarih analiz ad align amb tmax findings notes ekran dets', 'aksiyon': 'Acil Öncelikli İzle'},
    '/api/tgrid?sha={sha}': {'': 'w h lo hi d'}, '/api/ornek': {'': 'tur imza surer'}, '/api/notlar': {'*': ''}, '/api/raporlar': {'*': 'ad kapsam olusma cekim acil oncelikli izle pdf xlsx'},
    '/api/edge': {'': 'kalmis kalmis_surec kalmis_mb kullanimda sekme'}, '/api/onbellek': {'': 'gb gorsel_gb'}, '/api/torch': {'': 'gb kaldirilabilir'}, '/api/ayar_ozet': {'': AYAR},
    '/api/toplu': {'': AYAR + ' gruplar modlar kuyruk kuyruk_hata diger_sira birimler guncelleniyor hesaplaniyor', 'modlar': 'mod ad var son_kapsam'}, '/api/isyon': {'': 'isler surecler sira gunluk ben esik eski_sn', 'esik': 'canli yanitsiz terk'},
    '/api/toplu/eksik?mod=hizli': {'': 'birimler toplam tum hesaplaniyor', 'birimler': 'birim neden cekim yeni ne'}, '/api/toplu/gunluk?mod=hizli&birim=x': {'': 'hata'}, '/api/isler': {'*': ''}, '/api/sistem': {'': 'cuda'},
}
GORSEL = {'/api/rimg', '/api/cimg', '/api/dimg', '/api/ornek/foto', '/api/klasorle/foto'}
V = '__VAR__'   # değeri önemsiz, alan bulunsun
# POST: (adres, gövde) → yanıtta bulunması gerekenler. Hiçbiri süreç başlatmaz, dosya değiştirmez ya da değişikliği geri alınır.
POST = [
    ('/api/uret/tahmin', {'yollar': [A], 'hizli': True}, {'cekim': 3, 'hazir': 0, 'yeni': 3, 'gpu': False, 'yetmez': '', 'sn_alt': V, 'sn_ust': V, 'mb': V, 'kopya_mb': 0, 'bos_gb': V}), ('/api/uret', {'yollar': ['yok']}, {'hata': 'geçersiz yol: yok'}), ('/api/uret', {'yollar': [A], 'pdf': False, 'excel': False}, {'hata': V}), ('/api/uret', {}, {'hata': V}),
    ('/api/toplu/kopya-kontrol', {'mod': 'hizli'}, {'kopya': False}), ('/api/toplu/kopya-kontrol', {'mod': 'ikisi'}, {'kopya': False}), ('/api/toplu/toparla', {'mod': 'hizli', 'plan': True}, {'yeniden': [], 'artik': [], 'kayit': [], 'dizin': False, 'calisiyor': False}),
    ('/api/toplu/dizin-yenile', {'mod': 'hizli'}, {'ok': False}), ('/api/toplu/dizin-yenile', {'mod': 'x'}, {'hata': V}), ('/api/toplu/ac', {'ad': 'Hızlı tarama'}, {'hata': 'henüz üretilmedi'}), ('/api/toplu/ac', {'ad': 'x'}, {'hata': V}), ('/api/toplu/ac', {'ad': 'Tam tarama', 'yol': '../../x.pdf'}, {'hata': V}),
    ('/api/toplu/baslat', {'mod': 'x'}, {'hata': V}), ('/api/toplu/baslat', {'mod': 'hizli', 'kapsam': ['yok']}, {'hata': 'klasör bulunamadı: yok'}), ('/api/toplu/sira', {'mod': 'x'}, {'hata': V}), ('/api/toplu/sira', {'sil': 'x'}, {'hata': V}), ('/api/toplu/iptal', {'mod': 'x'}, {'hata': V}), ('/api/toplu/durdur', {'mod': 'x'}, {'hata': V}),
    ('/api/toplu/uyari-gizle', {'anahtar': 'k'}, {'ok': True}), ('/api/toplu/eski-ad', {'mod': 'yok', 'birim': 'b'}, {'hata': V}), ('/api/toplu/eski-durdur', {'mod': 'hizli'}, {'hata': V}), ('/api/isyon/eylem', {'tur': 'kapat', 'mod': 'hizli', 'pc': 'X', 'pid': 1}, {'hata': V}), ('/api/klasor-deneme', {}, {'satir': V}), ('/api/liste-ac', {'g': '04'}, {'ok': True}), ('/api/klasorle', {'islem': 'x'}, {'hata': V}),
    ('/api/liste-yeri', {'yol': 'C:/yok'}, {'hata': 'Klasör bulunamadı.'}), ('/api/liste-yeri', {'sec': True}, {'iptal': True}), ('/api/liste-yeri', {'don': True}, {'ok': True}),
    ('/api/arsiv', {'yol': 'C:/yok'}, {'hata': 'klasör bulunamadı'}), ('/api/arsiv', {'sec': True}, {'iptal': True}), ('/api/cikti', {'yol': 'C:/yok'}, {'hata': 'klasör bulunamadı'}), ('/api/cikti', {'sec': True}, {'iptal': True}), ('/api/cikti', {'tek': True, 'sec': True}, {'iptal': True}), ('/api/cikti', {'varsayilan': True}, {'ok': True}), ('/api/cikti', {'tek': True, 'varsayilan': True}, {'ok': True}),
    ('/api/klasor', {'rapor': 'Deneme'}, {'ok': True}), ('/api/klasor', {'rapor': '..'}, {'hata': V}), ('/api/is/duraklat', {'is': 'x'}, {'hata': 'iş bulunamadı'}), ('/api/is/devam', {'is': 'x'}, {'hata': 'iş bulunamadı'}), ('/api/is/kaldir', {'is': 'x'}, {'hata': 'iş bulunamadı'}), ('/api/is/iptal', {'is': 'x'}, {'hata': 'iş bulunamadı'}), ('/api/is/teslim', {'is': 'x'}, {'hata': 'iş bulunamadı'}), ('/api/is/geri', {'is': 'x'}, {'ok': True}), ('/api/bol/ac', {'is': 'x'}, {'hata': V}),
    ('/api/analiz', {'yol': 'yok'}, {'hata': 'bilinmeyen çekim'}), ('/api/sistem/kur', {}, {'ok': True}), ('/api/sistem/denetle', {}, {'cuda': False}), ('/api/yenile', {}, {'ok': True, 't': V}), ('/api/guncelle', {}, {'ok': True}), ('/api/yeniden-baslat', {}, {'ok': True}), ('/api/edge', {}, {'ok': True}), ('/api/gunluk_gonder', {}, {'ok': True}), ('/api/olay', {'olay': 'x'}, {'ok': True}), ('/api/yavas', {'sn': 1}, {'ok': True}),
    ('/api/esik', {}, {'hata': V}), ('/api/esik/esitle', {'yon': 'al'}, {'hata': V}), ('/api/esik/kendi', {}, {'mesaj': V}), ('/api/esik/yenile', {}, {'mesaj': V}), ('/api/esik/arsiv', {}, {'ok': True}), ('/api/esik/tablo', {'islem': 'kaydet', 'ad': 'T'}, {'mesaj': '“T” kaydedildi.'}), ('/api/esik/tablo', {'islem': 'sil', 'ad': 'T'}, {'mesaj': V}), ('/api/esik/tablo', {'islem': 'sil', 'ad': 'T'}, {'hata': V}),
    ('/api/onbellek-sil', {}, {'ok': True}), ('/api/sistem/kaldir', {'tur': 'intel'}, {'ok': True}),
]
# Kendi testi olanlar (sözleşme listesinde yok)
AYRI = {'/api/secim', '/api/not', '/api/yeniden-analiz'}
def sade(u): return u.split('?')[0]  # noqa: E302,E704


class Adresler(Taban):
    def test_get_alanlari(self):
        for u, sart in GET.items():
            with self.subTest(u):
                d = self.ok(u.replace('{sha}', self.sha['IR_90001']))
                for k, alan in sart.items():
                    x = d if k in ('', '*') else d[k]; self.assertNotEqual((k, x), ('*', None))
                    if k == '*':
                        self.assertIsInstance(x, list)
                        if not alan:
                            continue
                    if k and isinstance(x, list):
                        self.assertTrue(x, f'{k} boş geldi'); x = x[0]
                    self.assertEqual(sorted(set(alan.split()) - set(x)), [], k)

    def test_post_yanitlari(self):
        for u, g, bek in POST:
            with self.subTest(u, govde=g):
                d = self.ok(u, g); self.assertEqual({k: V if v == V and k in d else d.get(k) for k, v in bek.items()}, bek)
        self.assertEqual([x.cmd for x in self.p if 'explorer' not in x.cmd[0]], [])

    def test_gorseller(self):
        for u in ('rimg', 'cimg', 'dimg'):
            for t in 'vt':
                s, r, d = self.ham(f'/api/{u}?sha={self.sha["IR_90001"]}&t={t}'); self.assertEqual((s, r.getheader('Content-Type'), d[:2]), (200, 'image/jpeg', b'\xff\xd8'), (u, t))
            self.assertEqual(self.iste(f'/api/{u}?sha=yok'), YOK)
        ornek_foto.D.mkdir(parents=True, exist_ok=True); (ornek_foto.D / 'contactor_0.jpg').write_bytes(b'\xff\xd8'); self.assertEqual(self.ham('/api/ornek/foto?tur=contactor&i=0')[0], 200); self.assertEqual(self.iste('/api/ornek/foto?tur=../x&i=0'), YOK); self.assertEqual(self.iste('/api/klasorle/foto?i=0'), YOK)

    def test_bulunamayan(self):
        for u in ('/yok', '/api/yok', '/api/incele?sha=yok', '/api/tgrid?sha=yok', '/api/pano?grup=x&kod=y'):
            self.assertEqual(self.iste(u), YOK, u)
        self.assertEqual(self.iste('/api/yok', {}), YOK)
        for u in ('/zip/yok', '/rapor/yok/rapor.pdf', '/rapor/../_ayarlar.json', '/rapor/..%2f..%2farsiv', '/rapor/Deneme/rapor.json'):
            s, r, d = self.ham(u); self.assertEqual((s, r.getheader('Content-Type')), (404, 'text/html; charset=utf-8'), u); self.assertIn('Raporlara dön', d.decode())

    def test_yabanci_ad_okuyamaz(self):   # başka bir site kendi adını bu bilgisayara yönlendirip bulguları okuyamasın
        for y, g in (('/api/ara', None), ('/', None), ('/api/yenile', {})):
            self.assertEqual(self.ham(y, g, {'Host': 'kotu.example'})[0], 403, y)
        self.assertEqual(self.ham('/api/durum', None, {'Host': f'localhost:{self.kapi}'})[0], 200)

    def test_gorsel_esik_degisince_yenilenir(self):
        y = f"/api/rimg?sha={self.sha['IR_90001']}&t=t"; s, r, d = self.ham(y); e = r.getheader('ETag'); self.assertEqual((s, r.getheader('Cache-Control')), (200, 'no-cache')); s, _, d = self.ham(y, None, {'If-None-Match': e}); self.assertEqual((s, d), (304, b''))
        with unittest.mock.patch.object(ri, 'esik_baytlari', lambda: b'x'):
            s, r, d = self.ham(y, None, {'If-None-Match': e}); self.assertEqual(s, 200); self.assertNotEqual(r.getheader('ETag'), e)

    def test_yabanci_site_istek_atamaz(self):   # gövdesiz: sunucu reddederken gövdeyi okumuyor, Windows o zaman bazen yanıt yerine bağlantıyı keser
        for h in ({'Host': 'kotu.example'}, {'Origin': 'https://kotu.example'}, {'Origin': 'http://127.0.0.1.kotu.example'}):
            s, d = self.iste('/api/yeniden-baslat', b'', basliklar=h); self.assertEqual((s, list(d)), (403, ['hata']), h)
        self.assertEqual(self.cagri, []); self.assertEqual(self.iste('/api/olay', {}, basliklar={'Origin': f'http://localhost:{self.kapi}'})[0], 200); self.assertEqual(self.iste('/api/yeniden-analiz', {'mod': 'hizli'}), (403, {'hata': 'onaylanmadı'}))

    def test_beklenmeyen_hata(self):   # yanıtsız kalmaz, sunucu ayakta kalır
        s, d = self.iste('/api/not', {}); self.assertEqual(s, 500); self.assertIn('Beklenmeyen hata', d['hata']); s, d = self.iste('/api/olay', b'{bozuk'); self.assertEqual((s, list(d)), (500, ['hata'])); self.assertTrue(self.ok('/api/durum'))

    def test_arayuzun_cagirdigi_her_adres(self):
        """arayuz.html'deki her api adresi sunucuda var ve burada sınanıyor; sunucudaki her adres de sınanıyor."""
        h = {'/' + m.rstrip('/') for m in re.findall(r"(?:/|(?<=['\"`(]))(api/[A-Za-z0-9_/\-]*)", HTML)} - {'/api/is', '/api'}; self.assertGreater(len(h), 60)
        kod = (ortak.KOK / 'arayuz.py').read_text(encoding='utf-8'); s = set(re.findall(r"'(/api/[a-z_/\-]+[a-z])'", kod)); sinanan = {sade(u) for u in GET} | {u for u, _, _ in POST} | GORSEL | AYRI
        self.assertEqual(sorted(h - s), [], 'arayüz çağırıyor, sunucuda yok'); self.assertEqual(sorted(s - sinanan), [], 'sunucuda var, sözleşme testi yok'); self.assertEqual(sorted(sinanan - s), [], 'sınanıyor ama sunucuda kalmamış')

    def test_yontemler(self):   # J(adres, gövde) → POST, J(adres) → GET
        for u, son in re.findall(r"J\('(api/[a-z_/\-]+[a-z])[^',)]*'(\s*[,)+])", HTML):
            u = '/' + u; L = {x for x, _, _ in POST} | AYRI if son.strip() == ',' else {sade(x) for x in GET}
            if u != '/api/is':
                self.assertIn(u, L, son)


class Dosyalar(Taban):
    def test_sayfa(self):
        for u in ('/', '/incele?sha=x'):
            s, r, d = self.ham(u); self.assertEqual((s, r.getheader('Cache-Control'), d.decode()), (200, 'no-cache', HTML))

    def test_rapor_dosyalari(self):
        for b, ct, nasil in (('pdf', 'application/pdf', 'inline'), ('xlsx', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'attachment'), ('html', 'text/html; charset=utf-8', 'inline')):
            s, r, d = self.ham(f'/rapor/Deneme/rapor.{b}'); f = ri.rapor_dosya(self.r, '.' + b); self.assertEqual((s, r.getheader('Content-Type'), d), (200, ct, f.read_bytes())); self.assertEqual(r.getheader('Content-Disposition'), f"{nasil}; filename*=UTF-8''{urllib.parse.quote(f.name)}")

    def test_zip(self):
        for tur, bek in (('pdf', {'.pdf'}), ('xlsx', {'.xlsx'}), ('pdf,xlsx', {'.pdf', '.xlsx'})):
            s, r, d = self.ham(f'/zip/Deneme?tur={tur}'); z = zipfile.ZipFile(io.BytesIO(d)); self.assertEqual({n[n.rindex('.'):] for n in z.namelist()}, bek, tur); self.assertIsNone(z.testzip()); self.assertIn('Deneme.zip', r.getheader('Content-Disposition'))


class Isleyis(Taban):
    def test_uret_cakisma_iptal(self):
        g = {'yollar': [f'{A}/Ü2-90001'], 'hizli': True, 'kapsam': 'K', 'cihaz': 'bozuk'}; r = self.ok('/api/uret', g); self.assertEqual((r['is'], r['durum'], r['kapsam']), (r['id'], 'calisiyor', 'K')); self.assertEqual(self.p[0].cmd[self.p[0].cmd.index('--cihaz') + 1], 'cpu')
        self.assertEqual(self.ok('/api/uret', {**g, 'yollar': [A]}), {'cakisma': ['K']}); self.assertEqual([j['id'] for j in self.ok('/api/isler')], [r['id']]); self.p[0].kod = 1; self.assertEqual(self.ok('/api/isler')[0]['durum'], 'hata'); self.assertEqual(self.ok('/api/is/kaldir', {'is': r['id']}), {'ok': True}); self.assertEqual(self.ok('/api/isler'), [])
        self.assertEqual(self.ok('/api/is/geri', {'is': r['id']}), {'ok': True}); self.assertEqual(len(self.ok('/api/isler')), 1); self.ok('/api/is/iptal', {'is': r['id']}); j = self.ok('/api/isler')[0]; self.assertEqual((j['durum'], j['devam_edebilir']), ('iptal', False)); self.ok('/api/is/kaldir', {'is': r['id']})

    def test_disk_dolu(self):
        self.yama(arayuz_isler.shutil, 'disk_usage', lambda p: type('D', (), {'free': 1})); self.assertIn('Diskte yer yetmiyor', self.ok('/api/uret', {'yollar': [A]})['hata']); self.assertEqual(self.p, [])

    def test_guncelle_uretim_surerken_olmaz(self):
        g = tr.sis(self.a / 'RAPORLAR/Hızlı tarama') / '_uretim_gunlugu.txt'; g.parent.mkdir(parents=True, exist_ok=True); g.write_text('01.12.2026 10:00:00 BITTI 1 rapor\n', encoding='utf-8')
        self.assertEqual(self.ok('/api/toplu/baslat', {'mod': 'hizli', 'kapsam': [B]}), {'ok': True}); self.assertIn('sürüyor', self.ok('/api/guncelle', {})['hata']); self.assertIn('hata', self.ok('/api/onbellek-sil', {})); self.assertEqual(self.cagri, []); self.p[0].kod = 0; self.assertEqual(self.ok('/api/guncelle', {}), {'ok': True}); self.assertEqual(len(self.cagri), 1)

    def test_not(self):
        s = self.sha['IR_90002']; self.assertEqual(self.ok('/api/not', {'sha': s, 'etiket': 'Diğer', 'metin': '<b>'}), {'ok': True, 'sonuc': ''}); n = self.ok('/api/notlar')[0]; self.assertEqual((n['sha'], n['etiket'], n['metin'], n['pano']), (s, 'Diğer', '<b>', 'Ü2-90001')); self.ok('/api/not', {'id': n['id'], 'durum': 'çözüldü'}); self.assertEqual(self.ok('/api/notlar')[0]['durum'], 'çözüldü')

    def test_hesap_surerken_konan_isaret_ezilmez(self):
        """Eşik değişince sayılar baştan hesaplanırken konan işaret, hesap bitince eski hâline dönmesin."""
        s = self.sha['IR_90001']; acil = lambda: self.ok('/api/ozet')['say'].get('Acil', {}).get('bulgu', 0); n = acil(); asil = fr.classify; bir = []  # noqa: E731

        def yavas(an, *a, **k):
            r = asil(an, *a, **k)
            if not bir:
                bir.append(1); self.ok('/api/not', {'sha': s, 'etiket': 'Yanlış alarm', 'metin': next(f"{x['eleman']} ({x['tmax']} °C, {x['sev']}): x" for x in self.ok(f'/api/ara?sev=Acil') if x['sha'] == s)}); self.assertEqual(acil(), n - 1)
            return r
        with unittest.mock.patch.object(fr, 'classify', yavas):
            self.assertTrue(ao.olcum_tazele(True))
        self.assertEqual(acil(), n - 1); self.ok('/api/not', {'id': self.ok('/api/notlar')[0]['id'], 'durum': 'çözüldü'}); self.assertEqual(acil(), n)

    def test_ayni_anda_iki_uretim(self):
        with unittest.mock.patch.object(self.s, 'arsiv_izi', lambda y, a=self.s.arsiv_izi: (time.sleep(.3), a(y))[1]):
            R = []; T = [threading.Thread(target=lambda: R.append(self.ok('/api/uret', {'yollar': [B], 'hizli': True, 'zorla': True}))) for _ in 'ab']; [t.start() for t in T]; [t.join() for t in T]
        self.assertEqual((len(self.p), sum('cakisma' in r for r in R)), (1, 1)); self.p[0].kod = 0; self.ok('/api/isler'); self.ok('/api/is/kaldir', {'is': next(r['is'] for r in R if 'is' in r)}); self.assertEqual(self.ok('/api/isler'), [])

    def test_secim(self):
        s = self.sha['IR_90002']; r = self.ok('/api/secim', {'sha': [s], 'kod': 'Ü2-90002', 'ad': ''}); self.assertEqual((r.get('ok'), r['kod']), (True, 'Ü2-90002')); self.assertEqual(json.loads(pano_secim.YEREL.read_text(encoding='utf-8')).keys() >= {s} or s in pano_secim.YEREL.read_text(encoding='utf-8'), True); self.ok('/api/secim', {'sha': [s], 'kod': '', 'ad': ''})

    def test_ayarlar_kalici(self):
        for g, alan in (({'excel': True}, {'excel': True}), ({'max_mb': 500}, {'max_mb': 100}), ({'max_mb': 1}, {'max_mb': 5}), ({'palet': 'kum'}, {'palet': 'kum'}), ({'palet': 'x'}, {'palet': 'mevcut'}), ({'oto_onay': False}, {'oto_onay': False}), ({'oto_toparla': False}, {'oto_toparla': False}), ({'kopya_sakla': True}, {'kopya_sakla': True}), ({'calisma_sakla': True}, {'calisma_sakla': True}), ({'cpu_sinir': 50}, {'cpu_sinir': 50}), ({'pdf': False}, {'pdf': False})):
            with self.subTest(g):
                self.assertTrue(self.ok('/api/cikti', g)['ok']); o = self.ok('/api/ayar_ozet'); self.assertEqual({k: o[k] for k in alan}, alan)
        self.assertIn('En az bir', self.ok('/api/cikti', {'excel': False})['hata']); d = json.loads(ao.AYAR_F.read_text(encoding='utf-8')) if hasattr(ao, 'AYAR_F') else ao.ayar_oku(); self.assertEqual((d['excel'], d['pdf'], d['max_mb']), (True, False, 5)); self.ok('/api/cikti', {'excel': False, 'pdf': True, 'max_mb': 15}); self.ok('/api/cikti', {'cpu_sinir': 0})

    def test_ana_sayfa_ile_bulgu_listesi(self):
        o, L = self.ok('/api/ozet')['say'], self.ok('/api/ara'); self.assertEqual({k: v['bulgu'] for k, v in o.items()}, {k: sum(r['sev'] == k for r in L) for k in o}); self.assertEqual(self.ok('/api/ara?sev=Acil&q=90001')[0]['pano'], 'Ü2-90001'); self.assertEqual(self.ok('/api/ara?q=ş%27";--'), [])

    def test_kapi_tek_sahipli(self):   # program iki kez açılırsa ikincisi sunucu kurmaz
        self.assertIsNone(arayuz.sunucu_ac(self.kapi, 1)); self.assertRaises(OSError, arayuz.Sunucu, ('127.0.0.1', self.kapi), None)


class TorchKaldirma(unittest.TestCase):
    """Ayarlar › Ekran kartını kullan: denetim ya da kurulum sürüyorsa, yeni paket eksikse ya da üretim sürüyorsa PyTorch'a dokunulmaz."""
    def test_ne_zaman_kaldirilir(self):
        from importlib import metadata
        import types
        kurulu = {'torch', 'onnxruntime'}; cagri = []

        def dag(ad):
            if ad not in kurulu:
                raise metadata.PackageNotFoundError(ad)
            return types.SimpleNamespace(files=[types.SimpleNamespace(size=5 * 10 ** 8)])

        def pip(cmd, **k):
            cagri.append(cmd); kurulu.discard('torch'); return types.SimpleNamespace(returncode=0, stderr='')
        s = types.SimpleNamespace(TORCH_PAKET=arayuz.State.TORCH_PAKET, sistem={'cuda': False}, _is_suruyor=lambda: suruyor, sistem_denetle=lambda: None)
        s.torch_durum = lambda: arayuz.State.torch_durum(s); s._torch_kaldir = lambda: arayuz.State._torch_kaldir(s); s._intel_kaldir = lambda: arayuz.State._intel_kaldir(s)
        kaldir = lambda t='nvidia': arayuz.State.paket_kaldir(s, t); suruyor = False; ayar = []
        with unittest.mock.patch.object(metadata, 'distribution', dag), unittest.mock.patch.object(metadata, 'version', lambda a: dag(a) and '1'), \
                unittest.mock.patch.object(arayuz.subprocess, 'run', pip), unittest.mock.patch.object(arayuz, 'yavas_kaydet', lambda *a: None), unittest.mock.patch.object(arayuz, 'ekran_karti', lambda: 'intel'), \
                unittest.mock.patch.object(arayuz, 'ayar_yaz', lambda **k: ayar.append(k)), unittest.mock.patch.object(arayuz.shutil, 'rmtree', lambda *a, **k: None):
            for S in ({'denetleniyor': True}, {'cuda': False, 'hata': 'denetlenemedi'}, {'cuda': False, 'kurulum': 'calisiyor'}):
                s.sistem = S; self.assertIn('hata', kaldir(), S)
            s.sistem = {'cuda': False}; kurulu.discard('onnxruntime'); self.assertIn('hata', kaldir()); kurulu.add('onnxruntime')
            suruyor = True; self.assertIn('sürüyor', kaldir()['hata']); suruyor = False; self.assertEqual(cagri, [])
            self.assertEqual(kaldir(), {'ok': True, 'gb': .5}); self.assertIn('torch', cagri[0]); self.assertNotIn('opencv-python', cagri[0]); self.assertFalse(s.torch_durum()['kaldirilabilir'])
            self.assertEqual(ayar, [])   # Intel kullanılırken PyTorch'u kaldırmak ayarı değiştirmez
            kurulu.add('torch'); s.sistem = {'cuda': True}; self.assertTrue(kaldir()['ok'])   # kart kullanıyorsa da kullanıcı isterse kaldırılır
            s.sistem = {'intel_paket': False}; self.assertEqual(kaldir('intel'), {'ok': True}); self.assertIn('openvino', cagri[-1]); self.assertEqual(ayar, [{'ekran_karti': False}])
            s.sistem = {'intel_paket': True}; self.assertIn('hata', kaldir('intel'))


class BeklemeSirasi(unittest.TestCase):
    def test_mesgulken_istek_reddedilmez(self):   # sunucu henüz yanıt vermiyorken 40 bağlantı birden
        import socket
        s = arayuz.Sunucu(('127.0.0.1', 0), None); self.addCleanup(s.server_close); L = [socket.create_connection(s.server_address, timeout=3) for _ in range(40)]; self.assertEqual(len(L), 40); [c.close() for c in L]


if __name__ == '__main__':
    unittest.main()
