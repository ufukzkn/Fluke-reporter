"""Ortak klasörü paylaşan bilgisayarlar: kilit, rapor listesi, ayar ve not kayıtlarında veri kaybı olmasın (28.12.2026 denetimi)."""
import json
import multiprocessing
import os
import pathlib
import platform
import time
import unittest
from unittest import mock

import ortak
import arayuz_notlar as nt
import arayuz_ortak as ao
import rapor_index as ri
import toplu_rapor as tr


def birlestiren(h, no, n, kapi):   # ayrı süreç: iki bilgisayar gibi aynı listeye yazar
    tr.platform.node = lambda: 'PC-' + no
    kapi.wait()
    for i in range(n):
        tr.dizin_birlestir(pathlib.Path(h), [{'yol': f'G/{no}-{i}/r.pdf', 'birim': f'G/{no}-{i}', 'zaman': time.time()}])


class Kilit(ortak.Gecici):
    def setUp(self):
        super().setUp(); self.h = self.t / 'R' / 'Tam tarama'; self.k = tr.sis(self.h) / '_kilit' / 'x.json'; self.k.parent.mkdir(parents=True)

    def yaz(self, d, yas=0):
        self.k.write_text(d if isinstance(d, str) else json.dumps(d), encoding='utf-8'); t = time.time() - yas; os.utime(self.k, (t, t))

    def test_yazilmakta_olan_kilit_alinmaz(self):
        self.yaz(''); self.yama(tr.time, 'sleep', lambda s: None); self.assertEqual(tr.kilit_oku(self.k)['pc'], '?'); self.assertIsNotNone(tr.kilit_al(self.k)); self.assertTrue(self.k.exists())
        self.yaz('', tr.KILIT_OMUR + 60); self.assertIsNone(tr.kilit_al(self.k)); self.assertEqual(tr.kilit_oku(self.k)['pid'], os.getpid())

    def test_cokmus_surecin_kilidi_beklenmez(self):
        ben = platform.node(); self.yaz({'pc': ben, 'pid': 999999996}); self.assertIsNone(tr.kilit_oku(self.k)); self.assertIsNone(tr.kilit_al(self.k))
        for d in ({'pc': 'BASKA', 'pid': 999999996}, {'pc': ben, 'pid': os.getpid()}, {'pc': ben}):   # başka bilgisayarın süreci buradan görülmez · yaşayan · numarasız
            self.yaz(d); self.assertEqual(tr.kilit_oku(self.k), d)

    def test_iki_bilgisayar_liste_kaydi_dusurmez(self):
        N = 12; c = multiprocessing.get_context('spawn'); e = c.Event()
        for no in 'AB':
            for i in range(N):
                d = self.h / 'G' / f'{no}-{i}'; d.mkdir(parents=True); (d / 'r.pdf').write_bytes(b'x')
        P = [c.Process(target=birlestiren, args=(str(self.h), no, N, e)) for no in 'AB']; [p.start() for p in P]; time.sleep(1.5); e.set(); [p.join(90) for p in P]
        self.assertEqual([p.exitcode for p in P], [0, 0]); self.assertEqual(len(tr.dizin_oku(self.h)), 2 * N)

    def test_kopuk_ag_bos_liste_sayilmaz(self):
        self.yama(tr.time, 'sleep', lambda s: None); ex = FileNotFoundError(2, 'ağ yolu yok'); ex.winerror = 53
        with mock.patch.object(pathlib.Path, 'read_text', side_effect=ex):
            self.assertRaises(OSError, tr.dizin_oku, self.h)
        self.assertEqual(tr.dizin_oku(self.h), [])


class Ayar(ortak.Gecici):
    def test_okunamayan_ayarin_uzerine_yazilmaz(self):
        ao.ayar_yaz(arsiv='X'); f = ao.AYAR_F; once = f.read_bytes(); self.yama(ao.time, 'sleep', lambda s: None); asil = pathlib.Path.read_text
        with mock.patch.object(pathlib.Path, 'read_text', lambda p, *a, **k: (_ for _ in ()).throw(PermissionError(13, 'açık')) if p == f else asil(p, *a, **k)):
            self.assertRaises(OSError, ao.ayar_yaz, pdf=False)
        self.assertEqual(f.read_bytes(), once)


class ProgramAdi(unittest.TestCase):
    def test_yalniz_programin_dosyalari(self):
        for ad, v in (('Üretim 2 - Pres - 2 pano - Termal rapor 2026-12-01', 1), ('X - Termal hızlı tarama 2026-12-01', 1), ('X - Part 2', 1), ('rapor', 1), ('Müdürün notları', 0), ('Part 1 - işaretli', 0), ('X - Termal rapor 2026-12-01 kopya', 0)):
            self.assertEqual(bool(ri.program_adi(ad)), bool(v), ad)


class NotSaati(ortak.Gecici):
    def pc(self, ad):
        class S:
            idx = ri.Index(self.t / f'{ad}.sqlite'); kok = self.t / 'arsiv' / 'RAPORLAR'
            cikti_kok = classmethod(lambda c: c.kok)
        self.addCleanup(S.idx.db.close); n = type('N', (nt.NotOrtak,), {'pc': staticmethod(lambda: ad)})(S()); return n

    def durum(self, n):
        return [r['durum'] for r in n.st.idx.q('SELECT durum FROM notlar')]

    def test_saati_ileri_bilgisayar_sonraki_karari_ezmez(self):
        (self.t / 'arsiv' / 'RAPORLAR').mkdir(parents=True); a, b = self.pc('A'), self.pc('B'); a.ekle('a' * 64, 'Diğer', 'x'); a.esitle(True); b.esitle(True)
        with b.st.idx.db.islem():   # B'nin saati 10 dk ileri: kapatma kaydı gelecekten
            b.st.idx.db.execute("UPDATE notlar SET durum='çözüldü', durum_bekler=?", (time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(time.time() + 600)),))
        with mock.patch.object(tr, 'simdi', lambda d: time.time() - 600):
            b.esitle(True)
        a.esitle(True); self.assertEqual(self.durum(a), ['çözüldü']); a.durum(1, 'açık'); a.esitle(True); b.esitle(True); self.assertEqual((self.durum(a), self.durum(b)), (['açık'], ['açık']))

    def test_rapor_klasoru_degisip_donunce(self):   # arada verilen karar ve eklenen not eski klasöre de yazılır (30.12.2026)
        k1, k2 = self.t / 'arsiv' / 'RAPORLAR', self.t / 'arsiv2' / 'RAPORLAR'; k1.mkdir(parents=True); k2.mkdir(parents=True); a, b = self.pc('A'), self.pc('B'); f = k1 / '_sistem' / 'notlar' / 'A.jsonl'
        a.ekle('a' * 64, 'Diğer', 'x'); a.durum(1, 'çözüldü'); a.esitle(True); type(a.st).kok = k2; a.esitle(True); a.durum(1, 'açık'); a.ekle('b' * 64, 'Diğer', 'y'); a.esitle(True)
        type(a.st).kok = k1; a.esitle(True); a2 = self.pc('A'); a2.esitle(True); b.esitle(True); self.assertEqual((self.durum(a2), self.durum(b)), (['açık', 'açık'],) * 2)
        n = f.stat().st_size; type(a.st).kok = k2; a.esitle(True); type(a.st).kok = k1; a.esitle(True); self.assertEqual(f.stat().st_size, n)   # değişiklik yoksa dosya büyümez


class Bakim(ortak.Gecici):
    def test_yedegi_olmayan_analiz_silinmez(self):   # ortakta yalnız eski sürümün sonucu varken yereldeki güncel analiz siliniyordu (30.12.2026)
        import ortak_kayit
        i = ri.Index(); self.addCleanup(i.db.close); sis = self.t / 'R' / '_sistem'; o = ri.OrtakAnaliz(sis / 'analiz_ortak'); s = 'a' * 64; M = '|T_final+sira'; an = dict(align='kabul', dets=[], peaks=[], notes=[], suspect=False, tmin=1, tmax=2)

        def bakim(surum):
            i.put_analysis(s, ri.ANALIZ_SURUM + M, {**an, 'surum': ri.ANALIZ_SURUM}, ortaga=False); o.yaz(s, surum + M, {**an, 'surum': surum}); o.bekle(); d = ri.cache_dir(s); os.utime(d, (1e9, 1e9))
            ao.onbellek_bakim({'b' * 64}, sis / 'analiz_ortak', zorla=True); return d.exists()
        self.assertTrue(bakim('a12-2026-12-28')); self.assertFalse(bakim(ri.ANALIZ_SURUM))
        self.assertEqual(ortak_kayit.analizleri_al(i, sis, ri.ANALIZ_SURUM, {s}, lambda s, a: []), 1); self.assertIsNotNone(i.load_analysis(s))   # silinen, ortaktan geri gelir


class HazirIsaret(NotSaati):
    def test_iki_kez_calistirilir_ve_karar_ezilmez(self):
        import sys
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'tools')); import pano_disi_isaretle as pd
        k = self.t / 'arsiv' / 'RAPORLAR'; k.mkdir(parents=True); L = json.loads(pd.LISTE.read_text(encoding='utf-8')); a = self.pc('A'); bilinen = {x[0] for x in L[1:]}
        yok = sum(x[0] == L[0][0] for x in L); bilinen.discard(L[0][0]); s, m = L[-1]
        a.ekle(s, 'Yanlış alarm', m); a.esitle(True)   # bu satıra elle karar verilmiş: hazır işaret eklenmez
        self.assertEqual(pd.ekle(k, bilinen, L), (len(L) - yok - 1, 1, yok)); self.assertEqual(pd.ekle(k, bilinen, L), (0, len(L) - yok, yok))
        a.esitle(True); self.assertEqual(len(self.durum(a)), len(L) - yok); self.assertEqual({r['sha'] for r in a.st.idx.q('SELECT sha FROM notlar')}, bilinen)
        self.assertTrue(all(pd.elle.karar(pd.ETIKET, m)['karar'] == 'kapat' for _, m in L))



if __name__ == '__main__':
    unittest.main()
