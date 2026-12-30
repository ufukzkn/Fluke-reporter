"""Bozuk ya da tuhaf girdiler: sessizce yanlış ya da eksik sonuç yerine sade bir uyarı çıkmalı; sağlam girdide uyarı çıkmamalı."""
import datetime
import io
import json
import pathlib
import sys
import unittest
import zipfile
from unittest import mock

import numpy as np

import ortak

import arayuz_liste  # noqa: E402
import arayuz_ortak as ao  # noqa: E402
import fluke_rapor as fr  # noqa: E402
import pano_secim as ps  # noqa: E402
import termal_pilot as tp  # noqa: E402
import toplu_rapor as tr  # noqa: E402
import is2_temp as t2  # noqa: E402


def is2(t, degis=None, sicak=(60, 300), kamera=b'TiS75+', **ayar):
    """ortak.is2_yap'ın çekimi (en sıcak yeri 60. satır, 300. sütun) + kameranın kendi yazdığı bilgiler. degis: ham piksel dizisini değiştiren işlev."""
    f = ortak.is2_yap(t / 'k.IS2', 30, [(sicak[1] * 2, sicak[0] * 2, 80)]); A = lambda no, d: ortak._alan(no, d)  # noqa: E731
    with zipfile.ZipFile(f) as z:
        D = {n: z.read(n) for n in z.namelist()}
    if degis:
        ust = list(t2._fields(D['CalTempDataRex.gpbenc'])); ic = list(t2._fields(dict(ust)[4])); px = degis(np.array([v for no, v in ic if no == 11]).reshape(288, 384)).ravel().tolist()
        yeni = b''.join(A(no, v) for no, v in ic if no != 11) + b''.join(A(11, int(v)) for v in px); D['CalTempDataRex.gpbenc'] = b''.join(A(no, yeni if no == 4 else v) for no, v in ust)
    if ayar:
        ust = list(t2._fields(D['CalTempDataRex.gpbenc'])); a = {1: 95, 4: 22, 5: 100, **{{'yayici': 1, 'bg': 4, 'gecirgen': 5}[k]: v for k, v in ayar.items()}}
        D['CalTempDataRex.gpbenc'] = b''.join(A(no, b''.join(A(k, v) for k, v in a.items()) if no == 1 else v) for no, v in ust)
    D['CameraInfo.gpbenc'] = A(26, kamera); D['Markers/Standard/Hotpoint.gpbenc'] = A(1, A(1, sicak[1] * 2) + A(2, sicak[0] * 2))
    return zipli(D)


def zipli(D):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        for a, v in D.items():
            z.writestr(a, v)
    return b.getvalue()


class SicaklikDenetimi(ortak.Gecici):
    def bak(self, *a, **k):
        return t2.denetim(io.BytesIO(is2(self.t, *a, **k)))

    def test_saglam_cekimde_uyari_yok(self):
        self.assertEqual(self.bak(), []); self.assertEqual(self.bak(yayici=95, bg=19, gecirgen=100), [])

    def test_kaymis_ya_da_karismis_isi(self):
        for f in (lambda p: np.roll(p, 40, 0), lambda p: p[::-1], lambda p: np.where(np.mgrid[:288, :384][0] > 144, 9000, p)):
            self.assertIn('Derecelere güvenmeyin', ' '.join(self.bak(f)))
        self.assertIn('aynı derecede', self.bak(lambda p: np.full_like(p, p[0, 0]))[0])

    def test_kamera_ve_ayari(self):
        for k, y in (({'kamera': b'Ti480 PRO'}, 'Ti480 PRO'), ({'yayici': 60}, 'yayıcılık 0,6'), ({'gecirgen': 80}, 'geçirgenlik 0,8'), ({'bg': 60}, 'arka plan 60')):
            u = self.bak(**k); self.assertEqual(len(u), 1, u); self.assertIn(y, u[0])

    def test_cozulemeyen_dosyada_susar(self):   # onu analiz bildirir
        for b in (b'', b'x' * 100, zipli({})):
            self.assertEqual(t2.denetim(io.BytesIO(b)), [])

    def test_tarih(self):
        g = datetime.datetime(2026, 7, 31, 10); z = g.timestamp()
        self.assertEqual([tp.tarih_supheli(d, z) for d in (None, g, g + datetime.timedelta(hours=20), g + datetime.timedelta(days=3), datetime.datetime(1970, 1, 2))], [False, False, False, True, True])


def ad_kayit(a):   # shot_record(row, an, stem)
    return len(a) == 3 and isinstance(a[2], str) and isinstance(a[0], dict) and 'yol' in a[0]


class KlasorDurumlari(ortak.Gecici):
    def koy(self, *yollar):
        a = self.t / 'ars'
        for y in yollar:
            (a / y).parent.mkdir(parents=True, exist_ok=True); (a / y).write_bytes(y.encode())
        return a

    def test_ic_ice_klasor_iki_kez_sayilmaz(self):
        """Pano klasörünün içinde başka pano klasörü ya da alan klasörüne konmuş tek çekim: her çekim tam bir raporda."""
        a = self.koy('04-Ü2/09-F/Ü2-09001/a.IS2', '04-Ü2/09-F/Ü2-09001/Ü2-09002/b.IS2', '04-Ü2/09-F/c.IS2', '04-Ü2/d.IS2', '04-Ü2/09-F/Ü2-09003/e.IS2')
        F = [f.name for _, U in tr.birimler(a, ['']) for u in U for f in fr._ri.is2_bilgi([u])]; self.assertEqual(sorted(F), ['a.IS2', 'b.IS2', 'c.IS2', 'd.IS2', 'e.IS2'])
        self.assertIn(a / '04-Ü2/09-F/Ü2-09003', dict(tr.birimler(a, ['']))[a / '04-Ü2/09-F'])   # altında pano olmayan klasör eskisi gibi klasör olarak verilir

    def test_adi_boslukla_biten_pano_dusmez(self):
        a = self.koy('04-Ü2/09-F/Ü2-09001\u00a0/a.IS2', '04-Ü2/09-F/Ü2-09002/b.IS2'); L = self.t / 'k.txt'; L.write_text('04-Ü2/09-F/Ü2-09001\u00a0\n04-Ü2/09-F/Ü2-09002', encoding='utf-8')
        with mock.patch.object(fr, 'collect', side_effect=KeyboardInterrupt) as c, self.assertRaises(KeyboardInterrupt):
            fr.main(['--liste', str(L), '--kok', str(a), '--cikti', str(self.t / 'c'), '--hizli'])
        self.assertEqual([pathlib.Path(s).name for s in c.call_args[0][0]], ['Ü2-09001\u00a0', 'Ü2-09002'])

    def test_cekimi_olmayan_kaynak_yazilir(self):
        a = self.koy('04-Ü2/09-F/Ü2-09002/b.IS2'); (a / '04-Ü2/09-F/Ü2-09009').mkdir(); idx = fr.Index(); self.addCleanup(idx.db.close); S, _ = tp.inventory(a, [], self.t)
        _, d = fr.collect([a / '04-Ü2/09-F/Ü2-09002', a / '04-Ü2/09-F/Ü2-09009'], a, {}, S, idx); self.assertEqual({x['yol'].split('/')[-1]: x['neden'] for x in d}, {'Ü2-09009': 'çekim bulunamadı', 'b.IS2': 'yarım kopyalanmış ya da IS2 değil'})
        (a / '04-Ü2/09-F/Ü2-09002/b.IS2').unlink(); _, d = fr.collect([a / '04-Ü2/09-F/Ü2-09002'], a, {}, S, idx); self.assertTrue(d[0]['gecici'])   # listelendikten sonra silindi

    def test_yanlis_yere_konmus_pano(self):
        y = lambda yol, g: ps.yer_notu(yol, g, yol.split('/')[-2])  # noqa: E731
        for yol, g in (('04-Ü2/09- FIRIN/Ü2-09001/a', '04'), ('06-Ü4/4- SPREY/OCT-04019/a', '06'), ('02-ADP/U2-TR21ADP24/a', '02'), ('04-Ü2/Ü2-09001/a', '04'), ('04-Ü2/09-F/https%3A/a', '04'), ('03-Ü1/8- SIR/Ü1-80159/a', '03'),
                       ('04-Ü2/FIRIN/Ü2-09001/a', '04'), ('04-Ü2/2026 yazı/Ü2-09001/a', '04')):
            self.assertEqual(y(yol, g), '', yol)
        self.assertIn('9. bölgenin', y('04-Ü2/07- PRES/Ü2-09001/a', '04')); self.assertIn('fabrikasının değil', y('04-Ü2/09- FIRIN/U3-09001/a', '04'))

    def test_ayni_cekim_iki_panoda(self):   # ikinci pano rapordan sessizce kaybolmasın; aynı panodaki "(2)" kopyası bildirilmez
        an = {'align': 'atlandi'}; R = [{'sha': 'x', 'pano': p, 'yol': f'04/{p}/{f}', 'okuma_notu': ''} for p, f in (('P1', 'a.IS2'), ('P1', 'a (2).IS2'), ('P2', 'a.IS2'))]; meta = {}
        for ad, y in (('classify', None), ('draw', False), ('shot_record', None), ('ekran_notu', [])):
            self.yama(fr, ad, mock.Mock(side_effect=lambda *a, y=y: {'date': '', 'notes': [], 'group': 'g', 'section': 's', 'panel': 'P1', 'align': 'atlandi', 'findings': []} if ad_kayit(a) else y))
        self.yama(fr, 'render_html', mock.Mock(side_effect=KeyboardInterrupt)); self.yama(fr._ri, 'esik_denetle', lambda: None)
        with self.assertRaises(KeyboardInterrupt):
            fr.build(self.t / 'r', [(r, dict(an)) for r in R], meta, None)
        self.assertEqual(meta['girmeyen'], ['P2 / a.IS2 (P1 klasöründeki çekimin aynısı)'])

    def test_bozuk_dosyanin_nedeni(self):
        f = self.t / 'x.IS2'; tam = {'Images/Main/a.jpg': b'', 'Thumbnails/a.jpg': b'', 'CalTempDataRex.gpbenc': b''}
        for b, y in ((b'', '0 bayt'), (b'PK\3\4yarim', 'yarım'), (zipli({}), 'fotoğraf yok'), (zipli({k: b'' for k in list(tam)[:1]}), 'kamera ekranı yok'), (zipli({k: b'' for k in list(tam)[:2]}), 'sıcaklık verisi yok'), (zipli(tam), 'bir bölümü bozuk')):
            f.write_bytes(b); self.assertIn(y, fr.bozuk_neden(f))


class ListeVeAyar(ortak.Gecici):
    def test_liste_sorunlari(self):
        K = [f'U209{n:03d}' for n in range(20)]; P = {('04', k): {'kod': 'Ü2-' + k[2:]} for k in K}; D = arayuz_liste.PanoListeleri.liste_denetle; A = 'U2PANOKODLARI'
        self.assertEqual(D([], {A: dict.fromkeys(K, {'x'})}, P), []); self.assertEqual(D([], {A: dict.fromkeys(K[2:], {'x'})}, P), [])   # birkaç yeni pano listeye daha girmemiş: uyarı yok
        self.assertIn('20 panonun 15 tanesi', D([], {A: dict.fromkeys(K[:5], {'x'})}, P)[0])
        self.assertIn('başlık', D([{'durum': tp.LISTE_EKSIK, 'yol': A, 'ayrıntı': 'başlık yok'}], {}, P)[0]); self.assertEqual(D([{'durum': tp.LISTE_EKSIK, 'yol': 'U1PANOKODLARI'}], {A: dict.fromkeys(K, {'x'})}, P), [])   # çekimi olmayan fabrikanın listesi önemsiz

    def test_basligi_degismis_liste(self):
        import openpyxl
        a = self.t / 'a'; l = a / '01-PANO LİSTELERİ'; l.mkdir(parents=True); w = openpyxl.Workbook(); w.active.append(['PANO İSMİ', 'KOD']); w.active.append(['x', 'Ü2-09001']); w.save(l / 'Ü2 Pano Kodları.xlsx'); w.close()
        d = []; tp.load_catalogues(a, d); self.assertIn('başlıkları birlikte bulunamadı', next(x['ayrıntı'] for x in d if x['yol'] == 'U2PANOKODLARI'))

    def test_beklenmeyen_bicimde_ayar_ve_rapor_listesi(self):
        for m in ('null', '[]', '7', '[1, "a"]'):
            with mock.patch.object(ao, 'AYAR_F', self.t / '_ayarlar.json'):
                ao.AYAR_F.write_text(m, encoding='utf-8'); self.assertEqual(ao.ayar_oku(), {})
        self.assertTrue(list(self.t.glob('_ayarlar.json.bozuk_*'))); s = tr.sis(self.t / 'h'); s.mkdir(parents=True); (s / tr.DIZIN_YEDEK).write_text(json.dumps([{'yol': 'a.pdf'}]))
        with mock.patch.object(tr.time, 'sleep'):
            for m in ('null', '{}', '7', '[1, "a"]'):
                (s / '_dizin.json').write_text(m); self.assertEqual(tr.dizin_oku(self.t / 'h'), [{'yol': 'a.pdf'}], m)
            (s / '_dizin.json').write_text('[]'); self.assertEqual(tr.dizin_oku(self.t / 'h'), [])


if __name__ == '__main__':
    unittest.main()
