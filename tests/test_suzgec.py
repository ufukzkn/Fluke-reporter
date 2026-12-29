"""Süzgeçler ve sayılar: ana sayfadaki her sayı, tıklanınca açılan listedeki satır sayısıyla aynı olmalı.
Veritabanı uydurma satırlarla doldurulur; sorgular programın kendisinindir."""
import unittest

import ortak
import arayuz_ortak as ao
import arayuz_veri
import rapor_index as ri

A, Ö, İ, N = 'Acil', 'Öncelikli', 'İzle', 'Normal'
B = '|'.join((A, Ö, İ))   # yalnız bulgular (arayuz.html SEVB)
U2, ADP = 'Üretim 2', 'ADP–Kompanzasyon'
# (yol, sha, grup, alan, pano, ad, tarih, hiza, elemanlar/noktalar: (no, tür, eleman, tmax, dt, seviye, açıklama))
VERI = [
    ('04/06- ÖRNEK ARKASI BÖLGESİ/P1/1.IS2', 's1', U2, '06- ÖRNEK ARKASI BÖLGESİ', 'Ü2-1', 'FIRIN BANDI', '2026-07-01 10:00:00', 'kabul',
     [(1, 'contactor', 'Kontaktör', 95, 60, A, '95 °C ≥ 90 °C sınırı'), (2, 'mcb', 'Otomat (MCB)', 35, 5, N, ''), (None, '_nokta', 'S2 · Kontaktör #1 yanı', 80, 50, Ö, 'x')]),
    ('04/6- ÖRNEK ARKASI/P2/2.IS2', 's2', U2, '6- ÖRNEK ARKASI', 'Ü2-2', 'ŞALT', '2026-07-15 23:59:59', 'kabul',
     [(1, 'mcb', 'Otomat (MCB)', 60, 30, İ, ''), (None, '_nokta', 'S1 · eleman alanı dışında', 97, 60, A, 'pano dışı olabilir'), (None, '_nokta', 'S3 · eleman tanınamadı', 76, 40, Ö, '')]),
    ('04/7- FIRIN/P3/3.IS2', 's3', U2, '7- FIRIN', 'Ü2-3', '', '2026-08-01 00:00:00', 'belirsiz', [(None, '_nokta', 'S1 · hizalama yok', 65, 30, İ, '')]),
    ('02/OCT-TR99ADP1/4.IS2', 's4', ADP, '—', 'OCT-TR99ADP1', 'ANA', '2026-07-31 08:00:00', 'kabul', [(1, 'capacitor', 'Kondansatör', 70, 40, A, ''), (2, 'capacitor', 'Kondansatör', 30, 1, N, '')]),
    ('02/U1-TR98ADP3/5.IS2', 's5', ADP, '—', 'U1-TR98ADP3', 'ANA', '', 'kabul', [(1, 'fan', 'Fan', 30, 1, N, '')]),
    ('04/7- FIRIN/P3/3 (2).IS2', 's3', U2, '7- FIRIN', 'Ü2-3', '', '2026-08-01 00:00:00', 'belirsiz', None),   # aynı çekimin kopyası: bir kez sayılır
    ('04/7- FIRIN/P4/6.IS2', 's6', U2, '7- FIRIN', 'Ü2-4', '', '2026-08-02 00:00:00', '', None),               # analiz edilmemiş
]


class Sorgu(ortak.Gecici):
    def setUp(self):
        super().setUp(); self.yama(ao.ALAN_KANON, 'imza', None); self.yama(arayuz_veri, 'OUT', self.out)
        self.v = arayuz_veri.VeriSorgu(); i = self.v.idx = ri.Index(); self.addCleanup(i.db.close); self.ekle(VERI); ao.ALAN_KANON.tazele(i.db)   # program da açılışta bir kez kurar

    def ekle(self, veri):
        for yol, sha, g, al, p, ad, t, h, B in veri:
            self.v.idx.put_file(yol, 1, 1, dict(digest=sha, group=g, section=al, panel=p, title=ad, date=t, asset='', match='Excel eşleşti', note=''))
            if B is not None:
                self.v.idx.put_analysis(sha, 'a|M', {'align': h, 'suspect': False, 'tmin': 1, 'tmax': 99, 'dets': [b for b in B if b[0]], 'notes': ['Görünür fotoğraf karanlık'] if sha == 's3' else []})
                self.v.idx.put_measurements(sha, B)

    def n(self, **a):
        return len(self.v.ara(a))


class Ara(Sorgu):
    def test_seviye(self):
        self.assertEqual({s: self.n(sev=s) for s in ('', B, A, Ö, İ, N, f'{A}|{Ö}', f'{A}|{İ}', f'!{N}')}, {'': 10, B: 7, A: 3, Ö: 2, İ: 2, N: 3, f'{A}|{Ö}': 5, f'{A}|{İ}': 5, f'!{N}': 7})

    def test_tam_taramasi_olmayan(self):
        n = lambda **a: self.v.tam_yok(a)['n']  # noqa: E731
        self.assertEqual((n(), n(yerler=U2), n(yerler=ADP)), (1, 1, 0))   # s6; kopyalı s3 sayılmaz
        self.ekle([('04/7- FIRIN/P4/6 (2).IS2', 's6', U2, '7- FIRIN', 'Ü2-4', '', '2026-08-02 00:00:00', '', None)]); self.assertEqual(n(), 1)   # kopya bir kez
        self.ekle([('04/7- FIRIN/P4/6.IS2', 's6', U2, '7- FIRIN', 'Ü2-4', '', '2026-08-02 00:00:00', 'kabul', [])]); self.assertEqual(n(), 0)   # tarandı: satır kalkar

    def test_en_kotu_ve_en_sicak_once(self):
        self.assertEqual([(r['sev'], r['tmax']) for r in self.v.ara({})][:6], [(A, 97), (A, 95), (A, 70), (Ö, 80), (Ö, 76), (İ, 65)])

    def test_yer(self):
        self.assertEqual({y: self.n(yer=y) for y in ('eleman', 'bagli', 'taninmadi', 'hizasiz', 'pano_disi')},
                         {'eleman': 6, 'bagli': 1, 'taninmadi': 1, 'hizasiz': 1, 'pano_disi': 1})
        self.assertEqual(self.n(nokta='1'), 4)

    def test_sayi_tarih_metin_birlikte(self):
        self.assertEqual((self.n(tmin='76'), self.n(dtmin='50'), self.n(bas='2026-07-15', bit='2026-07-31'), self.n(bas='2026-08-01')), (4, 3, 5, 1))
        self.assertEqual((self.n(q='fırın'), self.n(q='FIRIN', sev=B), self.n(q='oct tr99'), self.n(q='OCT-TR99'), self.n(q='%')), (4, 3, 0, 2, 0))
        self.assertEqual((self.n(eleman='Kondansatör|Fan'), self.n(eleman='!Kondansatör|Fan'), self.n(eleman='Kondansatör', sev=A)), (3, 7, 1))

    def test_neden(self):
        for i, (ac, sev) in enumerate((('90 °C ≥ 90 °C sınırı; ortamın +50 °C üstü', A), ('ortamın +35 °C üstü', Ö), ('benzerlerine göre +9 °C', Ö), ('faz komşularına göre +5 °C', İ), ('ortamın +32 °C üstü; faz komşularına göre +9 °C', Ö), ('', N))):
            self.ekle([(f'05/x/{i}.IS2', f'n{i}', 'Üretim 3', 'x', f'U3-{i}', '', '2026-07-01', 'kabul', [(1, 'fan', 'Fan', 50, 1, sev, ac)])])
        self.assertEqual([self.n(yerler='Üretim 3', neden=x) for x in ('', 'sinir', 'ortam', 'komsu', 'ikisi', 'ortam|komsu', '!sinir', 'sinir|ortam|komsu|ikisi')], [6, 1, 1, 2, 1, 3, 4, 5])

    def test_yer_suzgecleri(self):
        self.assertEqual((self.n(grup=U2), self.n(grup=ADP), self.n(grup=ADP, alan='ÖÇT'), self.n(grup=ADP, alan='ÖÇT', alt='TR99'), self.n(grup=ADP, alan='Ü1', alt='TR99')), (7, 3, 2, 2, 0))
        self.assertEqual([self.n(yerler=y) for y in ('', U2, f'{ADP}>ÖÇT', f'{ADP}>Ü1>TR98', f'{ADP}>Ü1>TR99', f'{ADP}>Ü1>', f'{ADP}>ÖÇT|{ADP}>Ü1>TR98', f'{U2}|{ADP}>Ü1', f'!{U2}', f'!{U2}|{ADP}>ÖÇT')], [10, 7, 2, 1, 0, 0, 3, 8, 3, 1])
        alan = {r['alan'] for r in self.v.ara({'grup': U2})}; self.assertEqual(len(alan), 2)   # "06- ÖRNEK ARKASI BÖLGESİ" ile "6- ÖRNEK ARKASI" tek alan
        self.assertEqual(self.n(alan=next(a for a in alan if 'ÖRNEK' in a)), 6)

    def test_elle_isaretler(self):
        db = self.v.idx.db
        for sha, e, m, d in (('s1', 'Yanlış eleman', 'S2 · Kontaktör #1 yanı (80 °C) diye', 'açık'), ('s1', 'Eksik eleman', 'Kontaktör #1 (95 °C)', 'çözüldü')):
            db.execute('INSERT INTO notlar(sha, etiket, metin, olusma, durum) VALUES(?,?,?,?,?)', (sha, e, m, '', d))
        db.commit(); self.assertEqual([(r['eleman'], r['isaret']) for r in self.v.ara({'isaret': 'var'})], [('S2 · Kontaktör #1 yanı', 'Yanlış eleman')])
        self.assertEqual((self.n(isaret='Yanlış eleman'), self.n(isaret='Eksik eleman')), (1, 0))


class AnaSayfa(Sorgu):
    """Ana sayfadaki sayıya tıklanınca Bulgu listesi aynı sayıda satır göstermeli."""
    KOD = {A: ('acil', A), Ö: ('oncelikli', Ö), İ: ('izle', İ)}

    def test_toplamlar(self):
        o = self.v.ozet()
        self.assertEqual({k: (x['bulgu'], x['cekim'], x['pano'], x['disi']) for k, x in o['say'].items()}, {A: (3, 3, 3, 1), Ö: (2, 2, 2, 0), İ: (2, 2, 2, 0)})
        for s, (k, q) in self.KOD.items():
            self.assertEqual(o['say'][s]['bulgu'], self.n(sev=q)); self.assertEqual(sum(f[k] for f in o['fabrika']), self.n(sev=q))
            for f in o['fabrika']:
                self.assertEqual(f[k], self.n(sev=q, grup=f['grup']))
        self.assertEqual((o['cekim_analiz'], o['pano_analiz']), (5, 5))

    def test_agac(self):
        o = self.v.ozet(); self.assertEqual(len(o['agac']), 3)
        for r in o['agac']:
            for k, q in self.KOD.values():
                self.assertEqual(r[k], self.n(sev=q, grup=r['grup'], alan=r['alan'], alt=r['alt']), r)
            self.assertEqual(r['pano'], len({x['pano'] for x in self.v.ara({'sev': B, 'grup': r['grup'], 'alan': r['alan'], 'alt': r['alt']})}))
        self.assertEqual(sum(r['pano'] for r in o['agac_pano']), o['pano_analiz'])

    def test_en_sicak(self):
        self.assertEqual([(r['sha'], r['tmax'], r['n']) for r in self.v.ozet()['en_sicak']], [('s1', 95, 1), ('s4', 70, 1)])   # pano dışı olabilecek s2 kartta yok

    def test_ayni_cekim_iki_panoda(self):
        """Aynı fotoğraf iki panonun klasöründe: üst satırdaki pano sayısı, altındaki ağacın toplamıyla aynı olmalı."""
        self.ekle([('04/7- FIRIN/P9/kopya.IS2', 's1', U2, '7- FIRIN', 'Ü2-9', '', '2026-07-01 10:00:00', 'kabul', None)])
        o = self.v.ozet(); self.assertEqual(o['say'][A]['bulgu'], 3); self.assertEqual(sum(r['pano'] for r in o['agac_pano']), o['pano_analiz'])


class Listeler(Sorgu):
    def test_envanter(self):
        e = self.v.envanter(); self.assertEqual((sum(r[5] for r in e['satir']), sum(r[6] for r in e['satir']), e['cekim'], e['hizasiz']), (6, 3, 5, 1))
        for g, al, alt, pano, el, n, b in e['satir']:
            q = dict(yer='eleman', eleman=el, grup=g, alan=al, alt=alt, q=pano); self.assertEqual((self.n(**q), self.n(sev=B, **q)), (n, b))
        self.assertEqual({r[3] for r in self.v.envanter('ana')['satir']}, {'OCT-TR99ADP1', 'U1-TR98ADP3'}); self.assertEqual(e['tur']['Fan'], 'fan')

    def c(self, **a):
        return sorted(r['sha'] for r in self.v.cekimler(a))

    def test_cekimler_yer_ve_hiza(self):
        c = self.c; self.assertEqual((c(grup=ADP), c(grup=ADP, alan='ÖÇT'), c(grup=ADP, alan='ÖÇT', alt='TR99'), c(grup=U2, alan='ÖÇT')), (['s4', 's5'], ['s4'], ['s4'], []))
        self.assertEqual({r['sha'] for r in self.v.ara({'grup': U2})}, set(c(grup=U2))); self.assertEqual((c(hiza='belirsiz'), c(hiza='uyumsuz|belirsiz'), c(hiza='!belirsiz')), (['s3'], ['s3'], ['s1', 's2', 's4', 's5']))

    def test_cekimler(self):
        c = self.c; self.assertEqual(c(), ['s1', 's2', 's3', 's4', 's5'])   # kopya ve analiz edilmemiş çekim yok
        self.assertEqual({s: c(sev=s) for s in (A, Ö, f'{A}|{Ö}', B, İ, 'yok', f'{İ}|yok')}, {A: ['s1', 's2', 's4'], Ö: [], f'{A}|{Ö}': ['s1', 's2', 's4'], B: ['s1', 's2', 's3', 's4'], İ: ['s3'], 'yok': ['s5'], f'{İ}|yok': ['s3', 's5']})
        self.assertEqual({t: c(tani=t) for t in ('yok', 'hepsi', 'karisik', 'hicbiri')}, {'yok': ['s3'], 'hepsi': ['s1', 's4'], 'karisik': ['s2'], 'hicbiri': ['s3']})
        self.assertEqual((c(hiza='belirsiz'), c(uyari='karanlık'), c(uyari='!karanlık|pano_disi'), c(uyari='pano_disi'), c(uyari='Kimlik')), (['s3'], ['s3'], ['s1', 's4', 's5'], ['s2'], []))
        self.assertEqual((c(bas='2026-07-15', bit='2026-08-01'), c(q='ana'), c(q='şalt')), (['s2', 's3', 's4'], ['s4', 's5'], ['s2']))

    def test_karanlik_suzgeci_supheli_notuyla_karismaz(self):
        self.v.idx.put_analysis('s5', 'a|M', {'align': 'kabul', 'suspect': False, 'tmin': 1, 'tmax': 9, 'dets': [], 'notes': [
            'Hizalama şüpheli: fotoğraf termal kareye ancak ek denemeyle (karanlık/düz/zayıf görüntü) oturtuldu']})
        self.assertEqual((self.c(uyari='karanlık'), self.c(hiza='supheli'), self.c(hiza='kabul')), (['s3'], ['s5'], ['s1', 's2', 's4']))

    def test_yaklasik_konum_suzgecleri(self):
        # yaklaşık konum: hiza 'kabul', notu "Yaklaşık konum:" ile başlar (önünde başka not olabilir); başka notun içinde geçen söz karışmaz
        import fluke_rapor as fr
        put = lambda sha, notes: self.v.idx.put_analysis(sha, 'a|M', {'align': 'kabul', 'suspect': False, 'tmin': 1, 'tmax': 9, 'dets': [], 'notes': notes})
        put('s5', ['Sıcaklık çözümü şüpheli: x', fr.YAKLASIK_NOT, fr.BULANIK_NOT_KABUL])
        put('s4', ['Kimlik/okuma: Yaklaşık konum: elle yazılmış'])
        self.assertEqual((self.c(hiza='yaklasik'), self.c(hiza='kabul'), self.c(hiza='yaklasik|belirsiz'), self.c(hiza='!kabul'), self.c(hiza='!yaklasik|kabul')), (['s5'], ['s1', 's2', 's4'], ['s3', 's5'], ['s3', 's5'], ['s3']))
        self.assertEqual((self.c(hiza='yaklasik', uyari='Fotoğraf bulanık'), self.c(hiza='kabul', uyari='Fotoğraf bulanık')), (['s5'], []))   # iki kutu birlikte daraltır
        self.assertEqual((self.c(uyari='Fotoğraf bulanık'), self.c(hiza='supheli'), self.c(uyari='karanlık')), (['s5'], [], ['s3']))
        self.assertEqual((self.n(hiza='yaklasik'), self.n(yer='eleman'), self.n(yer='hizasiz'), self.n(hiza='yaklasik', yer='eleman'), self.n(hiza='belirsiz')), (1, 6, 1, 1, 1))   # Bulgu listesi: hiza ile yer birlikte daraltır

    def test_one_cikan_ve_notlu_once(self):
        db = self.v.idx.db; db.execute("INSERT INTO notlar(sha, etiket, metin) VALUES('s5','e','m')"); db.commit(); (self.out / '_one_cikan.txt').write_text('s3\n', encoding='utf-8')
        self.assertEqual([r['sha'] for r in self.v.cekimler({})], ['s3', 's5', 's4', 's1', 's2']); self.assertEqual(self.c(**{'not': '1'}), ['s5'])


class Alanlar(unittest.TestCase):
    def test_alan_eslesmesi(self):
        e = ao.alan_eslesmesi([('06- ÖRNEK ARKASI BÖLGESİ', 5), ('6- ÖRNEK ARKASI', 9), ('6- ÖRNEK HATTI', 3), ('10- DENEMELER', 2), ('10- DENEME BÖLGESİ', 1), ('—', 4), ('ÖRNEK', 1)])
        self.assertEqual(e, {'06- ÖRNEK ARKASI BÖLGESİ': '6- ÖRNEK ARKASI', '6- ÖRNEK ARKASI': '6- ÖRNEK ARKASI', '6- ÖRNEK HATTI': '6- ÖRNEK HATTI', '10- DENEMELER': '10- DENEMELER',
                             '10- DENEME BÖLGESİ': '10- DENEMELER', '—': '—', 'ÖRNEK': 'ÖRNEK'})

    def test_satir_siniri_arayuzle_ayni(self):
        self.assertIn(f'const SINIR={ao.SATIR_SINIR},', (ortak.KOK / 'arayuz.html').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
