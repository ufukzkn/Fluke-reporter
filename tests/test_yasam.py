"""Çekimin yaşam döngüsü: üstüne yazma, silme, taşıma, ağ yokken karar, dolu ya da yazılamayan klasör. Sayılar tutmalı, not kaybolmamalı."""
import errno
import os
import shutil
import unittest

import ortak

import arayuz  # noqa: E402
import arayuz_ortak as ao  # noqa: E402
import pano_secim as ps  # noqa: E402
import rapor_index as ri  # noqa: E402
import termal_pilot as tp  # noqa: E402
import toplu_rapor as tr  # noqa: E402

P1, P2 = f'{ortak.A_BOLGE}/Ü2-90001', f'{ortak.A_BOLGE}/Ü2-90002'
Y1, Y3 = f'{P1}/IR_90001.IS2', f'{P2}/IR_90003.IS2'


class Cekim(ortak.Gecici):
    def setUp(self):
        super().setUp(); self.a = ortak.arsiv_yap(self.t / 'ars'); self.s = ortak.durum_kur(self, self.a); self.s.secili = True; self.yama(self.s, 'ortak_al', lambda: 0); self.yama(arayuz, 'olcum_tazele', lambda *a, **k: None); self.tara(); self.oku()
        for y, s in self.sha().items():   # analizli gibi: her çekimde bir Acil satırı
            self.s.idx.put_analysis(s, ri.ANALIZ_SURUM + '|M', {'surum': ri.ANALIZ_SURUM, 'align': 'kabul', 'dets': [], 'peaks': [], 'suspect': False, 'tmin': 1, 'tmax': 95, 'notes': []}, ortaga=False)
            self.s.idx.put_measurements(s, [(1, 'mcb', 'Otomat (MCB)', 95, 60, 'Acil', y)])
        self.s.notort.ekle(self.sha()[Y1], 'Diğer', 'klemens gevşek')

    def tara(self):
        self.s.refresh()

    def oku(self):   # üretimin yaptığı: yeni ya da değişmiş dosyaları okuyup kaydeder
        import fluke_rapor as fr
        S, _ = tp.inventory(self.a, [], self.out); fr.collect([self.a], self.a, tp.load_catalogues(self.a, []), S, self.s.idx)

    def sha(self):
        return {r['yol']: r['sha'] for r in self.s.idx.q('SELECT yol, sha FROM dosya')}

    def durum(self):
        """(Acil sayısı, {pano: çekim}, notun panosu, arşivde yok mu)"""
        n = self.s.not_liste()[0]; P = {}
        for c in self.s.cekimler({}):
            P[c['pano']] = P.get(c['pano'], 0) + 1
        return self.s.ozet()['say']['Acil']['bulgu'], P, n['pano'], bool(n.get('yok'))

    def test_silinen_cekim_sayilmaz_notu_kalir(self):
        self.assertEqual(self.durum(), (4, {'Ü2-90001': 2, 'Ü2-90002': 1, 'Ü3-91001': 1}, 'Ü2-90001', False)); f = self.a / Y1; b, z = f.read_bytes(), f.stat().st_mtime; f.unlink(); self.tara()
        self.assertEqual(self.durum(), (3, {'Ü2-90001': 1, 'Ü2-90002': 1, 'Ü3-91001': 1}, 'Ü2-90001', True)); e = self.s.not_liste()[0]['sha']; self.assertEqual(self.s.eski_yeri([e])[e]['yol'], Y1)
        f.write_bytes(b); os.utime(f, (z, z)); self.tara(); self.assertEqual(self.durum()[2:], ('Ü2-90001', False)); self.assertEqual(self.durum()[0], 4)   # geri gelince her şey yerinde

    def test_sayilan_cekim_silinince_kardesi_sayilir(self):   # 1.26.0: aynı cihaz iki çekimde bir kez sayılır; sayılanı silinince uyarı büsbütün kaybolmasın
        S = self.sha(); self.s.idx.db.execute('INSERT INTO tekrar VALUES(?,1,?,1)', (S[f'{P1}/IR_90002.IS2'], S[Y1])); self.s.idx.db.commit(); say = lambda: self.s.ozet()['say']['Acil']['bulgu']  # noqa: E731
        self.assertEqual(say(), 3); (self.a / Y1).unlink(); self.tara(); self.assertEqual(say(), 3)

    def test_adi_degisen_ve_tasinan(self):
        (self.a / P1).rename(self.a / ortak.A_BOLGE / 'Ü2-90009'); self.tara(); self.assertEqual(self.durum(), (4, {'Ü2-90009': 2, 'Ü2-90002': 1, 'Ü3-91001': 1}, 'Ü2-90009', False))
        shutil.move(self.a / ortak.A_BOLGE / 'Ü2-90009/IR_90001.IS2', self.a / P2 / 'IR_90001.IS2'); self.tara(); self.assertEqual(self.durum(), (4, {'Ü2-90009': 1, 'Ü2-90002': 2, 'Ü3-91001': 1}, 'Ü2-90002', False))
        (self.a / ortak.A_BOLGE).rename(self.a / '04-ÜRETİM 2/90- YENİ AD'); self.tara(); self.assertEqual(self.durum()[:2], (4, {'Ü2-90009': 1, 'Ü2-90002': 2, 'Ü3-91001': 1})); self.assertEqual({r['alan'] for r in self.s.idx.q("SELECT alan FROM dosya WHERE grup='Üretim 2'")}, {'90- YENİ AD'})

    def test_ag_koparsa_kayit_silinmez(self):
        self.yama(tr, 'var_mi', lambda f: True); (self.a / Y1).unlink(); self.tara(); self.assertEqual(self.durum()[0], 4)

    def test_yerel_kopya_eksikse_kayit_silinmez(self):   # tarama yerel kopyadan yapılır; "yok" kararı arşivin kendisine sorulur
        k = self.t / 'kopya'; shutil.copytree(self.a, k); (k / Y1).unlink(); self.yama(self.s, 'tarama_koku', lambda *a: k); self.tara(); self.assertEqual(self.durum()[0], 4)
        (self.a / Y1).unlink(); self.tara(); self.assertEqual(self.durum()[0], 3)

    def test_ustune_yazilan(self):
        """Aynı adla yeniden çekim: eski işaret yeni çekime geçmez, notu panosuyla durur; yeni dosyanın derecesi eski çekimde gösterilmez."""
        e = self.sha()[Y1]; self.assertEqual(ao.cekim_yolu(self.s.idx, self.a, e), self.a / Y1); ortak.is2_yap(self.a / Y1, 30, ((200, 200, 60),), 'Ü2-90001', ek='yeni', zaman=ortak.ZAMAN + 900)
        self.assertIsNone(ao.cekim_yolu(self.s.idx, self.a, e)); self.assertIsNone(self.s.tgrid(e)); self.oku(); y = self.sha()[Y1]; self.assertNotEqual(y, e)
        n = self.s.not_liste()[0]; self.assertEqual((n['sha'], n['pano'], n['yol'], n['yok']), (e, 'Ü2-90001', Y1, 1)); self.assertFalse([x for x in self.s.not_liste() if x['sha'] == y]); self.assertTrue(self.s.tgrid(y))

    def test_ag_yokken_pano_secilir(self):
        s = self.sha()[Y3]; self.a.rename(self.t / 'uzak'); r = self.s.secim_yap({'sha': [s], 'kod': 'Ü2-90001'}); self.assertEqual(r['kod'], 'Ü2-90001'); self.assertEqual(ps.etkin()[s]['kod'], 'Ü2-90001')
        self.s._books = None
        with self.assertRaisesRegex(ValueError, 'ulaşılamıyor'):
            self.s.secim_yap({'sha': [s], 'kod': 'Ü2-90001'})


class Yazma(ortak.Gecici):
    def test_nedeni_soylenir(self):
        d = OSError(errno.ENOSPC, 'x'); self.assertIn('yer kalmamış', tr.yazma_nedeni(d)); self.assertIn('izniniz yok', tr.yazma_nedeni(PermissionError(13, 'x'))); self.assertIn('VPN', tr.yazma_nedeni(OSError(53, 'x')))
        f = self.t / 'a.pdf'; f.write_bytes(b'x'); bek = []; self.yama(tr.time, 'sleep', bek.append)

        def dolu(k, h, **kw):
            with open(h, 'wb') as g:
                g.write(b'y')
            raise d
        self.yama(shutil, 'copy2', dolu); h = self.t / 'h'; h.mkdir(); self.assertFalse(tr.kopyala_atomik(f, h / 'a.pdf')); self.assertEqual((bek, list(h.iterdir())), ([], [])); self.assertIn('yer kalmamış', tr.KOPYA_NEDEN.metin)

    def test_uretimden_once_bakilir(self):
        self.assertEqual(tr.yazma_engeli(self.t / 'henuz' / 'yok'), ''); self.assertEqual(list(self.t.glob('_yazma*')), []); self.assertIn('MB boş', tr.yazma_engeli(self.t, 1e18))
        self.yama(tr.pathlib.Path, 'write_text', lambda *a, **k: (_ for _ in ()).throw(PermissionError(13, 'x'))); self.assertIn('izniniz yok', tr.yazma_engeli(self.t))

    def test_liste_yazilamazsa_uretim_dusmez(self):
        h = self.t / 'h'; tr.sis(h).mkdir(parents=True); self.yama(tr, 'yaz_atomik', lambda *a, **k: (_ for _ in ()).throw(OSError(errno.ENOSPC, 'x'))); self.assertIsNone(tr.dizin_birlestir(h, [{'yol': 'a/b.pdf', 'birim': 'a'}])); self.assertFalse((tr.sis(h) / '_dizin.kilit').exists())


if __name__ == '__main__':
    unittest.main()
