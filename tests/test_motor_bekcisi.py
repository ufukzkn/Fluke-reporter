"""Motor bekçisi: donan motor kapanır, yavaş çalışana dokunulmaz; bellek azken klasörler teker teker işlenir."""
import pathlib
import subprocess
import sys
import threading
import time
import unittest

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent), str(pathlib.Path(__file__).resolve().parents[1])]
import ortak  # noqa: E402

import motor_bekcisi as mb  # noqa: E402


class Donma(ortak.Gecici):
    def setUp(self):
        super().setUp(); self.log = self.t / 'uretim.log'; self.log.write_text('1/5\n', encoding='utf-8')
        self.iz = [0., 0., .5]; self.yazi, self.kapanan = [], []; self.saat = [1000.]; self.yama(mb.time, 'time', lambda: self.saat[0])
        self.b = mb.Bekci(self.yazi.append, self.kapanan.append, iz=lambda pid: tuple(self.iz)); self.p = type('P', (), {'pid': 1})(); self.b.gir(self.p, self.log, 'A bölüm 2')

    def dakika(self, n, is_=lambda: None, sn=60):
        for _ in range(n):
            self.saat[0] += sn; is_(); self.b.bak()

    def test_donan_kapanir(self):
        self.dakika(mb.DONMA_DK); self.assertEqual(self.kapanan, [])   # ilk bakış yalnız ölçer
        self.dakika(1); self.assertEqual(self.kapanan, [self.p]); self.assertIn('A bölüm 2', self.yazi[0]); self.assertTrue(self.b.cik()); self.assertFalse(self.b.cik())

    def test_yavas_calisana_dokunulmaz(self):
        def cpu(): self.iz[0] += 1
        def disk(): self.iz[1] += 2e6
        def gunluk(): self.log.write_text(self.log.read_text(encoding='utf-8') + 'x\n', encoding='utf-8')
        for f in (cpu, disk, gunluk):
            self.dakika(40, f)
        self.assertEqual(self.kapanan, [])

    def test_arada_calisirsa_sayim_bastan(self):
        for _ in range(5):
            self.dakika(mb.DONMA_DK - 1); self.iz[0] += 5; self.dakika(1)
        self.assertEqual(self.kapanan, [])

    def test_bilgisayar_uyuyunca_donmus_sayilmaz(self):
        self.dakika(mb.DONMA_DK - 1); self.dakika(1, sn=50000); self.dakika(mb.DONMA_DK - 1); self.assertEqual(self.kapanan, [])

    def test_bitmis_ise_dokunulmaz(self):
        self.dakika(5); self.assertFalse(self.b.cik()); self.dakika(20); self.assertEqual(self.kapanan, [])

    def test_gercek_surec_izi(self):
        p = subprocess.Popen([sys.executable, '-c', 'import time\nt=time.time()\nwhile time.time()-t<20: pass'])
        try:
            time.sleep(.6); a = mb.surec_izi(p.pid); time.sleep(1); b = mb.surec_izi(p.pid); self.assertGreater(b[0] - a[0], .3); self.assertGreater(b[2], 0)
        finally:
            p.kill(); p.wait()
        self.assertIsNone(mb.surec_izi(2 ** 31 - 5))


class Bellek(unittest.TestCase):
    def setUp(self):
        self.bos, self.yazi = 5., []; self.b = mb.Bekci(self.yazi.append, None, par=2, bellek=True, iz=lambda pid: (0, 0, 1.), bos=lambda: self.bos)

    def test_iki_olcum_gerekir_ve_geri_doner(self):
        self.bos = 1.; self.b.bak(); self.assertFalse(self.b.dar); self.bos = 5.; self.b.bak(); self.bos = 1.; self.b.bak(); self.assertFalse(self.b.dar)
        self.b.bak(); self.assertTrue(self.b.dar); self.bos = 1.95; self.b.bak(); self.assertTrue(self.b.dar); self.bos = 2.5; self.b.bak(); self.assertFalse(self.b.dar); self.assertEqual(len(self.yazi), 2)

    def test_kendi_kullandigi_az_sayilmaz(self):
        self.b.gir(type('P', (), {'pid': 1})(), 'yok', 'A'); self.bos = 1.2   # 1,2 boş + 1,0 kendi motoru
        for _ in range(5): self.b.bak()
        self.assertFalse(self.b.dar)

    def test_tek_kanalda_ve_elle_verilince_karismaz(self):
        for k in ({'par': 1, 'bellek': True}, {'par': 2, 'bellek': False}):
            b = mb.Bekci(self.yazi.append, None, iz=None, bos=lambda: .1, **k)
            for _ in range(4): b.bak()
            self.assertFalse(b.dar)

    def calistir(self, dar):
        self.b.dar = dar; ayni, en, kilit, bosaltilan, sira = [0], [0], threading.Lock(), [], []

        def kanal(ad):
            for bolum in range(3):
                self.assertTrue(self.b.sira(lambda: False, lambda: bosaltilan.append(ad))); self.b.gir(None, 'yok', ad)
                with kilit: ayni[0] += 1; en[0] = max(en[0], ayni[0]); sira.append(ad)
                time.sleep(.05)
                with kilit: ayni[0] -= 1
                self.b.cik()
            self.b.birak()
        L = [threading.Thread(target=kanal, args=(x,), daemon=True) for x in 'AB']
        [x.start() for x in L]; [x.join(20) for x in L]; self.assertFalse(any(x.is_alive() for x in L)); self.assertEqual(len(sira), 6); return en[0], bosaltilan

    def test_darken_teker_teker(self):
        en, bosaltilan = self.calistir(True); self.assertEqual(en, 1); self.assertTrue(bosaltilan)

    def test_normalde_birlikte(self):
        self.assertEqual(self.calistir(False), (2, []))

    def test_durdurulunca_beklemez(self):
        self.b.dar = True; self.b.oncelik = -1; self.assertFalse(self.b.sira(lambda: True, lambda: None))


if __name__ == '__main__':
    unittest.main()
