"""Görünmez Edge'in açılış, kapanış ve temizlik kuralları, Edge açmadan (sahte süreçler). Gerçek Edge: tests/agir.py."""
import json
import os
import pathlib
import subprocess
import tempfile
import time
import unittest
from unittest import mock

import psutil

import ortak
import edge_pdf
import edge_temizlik as et
import fluke_rapor as fr


class Surec:
    def __init__(self, pid, ad, komut='', yas=100, cocuk=()):
        self.pid, self.info, self.k, self.t, self.c, self.oldu = pid, {'name': ad}, komut, time.time() - yas, list(cocuk), False

    def name(self): return self.info['name']  # noqa: E704
    def cmdline(self): return self.k.split(' ')  # noqa: E704
    def create_time(self): return self.t  # noqa: E704
    def children(self, recursive=False): return self.c  # noqa: E704
    def memory_info(self): return mock.Mock(rss=10e6)  # noqa: E704
    def kill(self): self.oldu = True  # noqa: E704


class Edge(ortak.Gecici):
    def setUp(self):
        super().setUp(); self.yama(tempfile, 'tempdir', str(self.t)); self.L = []; self.yama(psutil, 'process_iter', lambda *a, **k: iter(self.L)); self.yama(psutil, 'wait_procs', lambda L, timeout=0: ([p for p in L if p.oldu], []))
        self.yama(et, 'sekme_kayitlari', lambda: []); self.yama(psutil, 'Process', self.surec)

    def surec(self, pid=None):
        if pid is None:
            return mock.Mock(create_time=lambda: 5.0)
        x = next((p for p in self.L if p.pid == pid), None)
        if x is None:
            raise psutil.NoSuchProcess(pid)
        return x

    def prof(self, ad, sahip=None, yas=0):
        d = self.t / (et.ONEK + ad); d.mkdir()
        if sahip:
            (d / '_sahip.json').write_text(json.dumps(sahip), encoding='utf-8')
        os.utime(d, (time.time() - yas,) * 2); return d

    def edge(self, pid, d, **k):
        p = Surec(pid, 'msedge.exe', f'msedge.exe --headless=new --user-data-dir={d} --x', **k); self.L.append(p); return p

    def test_yalniz_sahipsizler_kapanir(self):
        rapor = Surec(1, 'python.exe', 'python fluke_rapor.py', yas=500); alt = Surec(21, 'msedge.exe'); kendi = Surec(30, 'msedge.exe', 'msedge.exe --user-data-dir=C:\\Users\\x\\Edge'); wv = Surec(31, 'msedgewebview2.exe', f'--user-data-dir={self.t / "fluke_edge_wv"}'); self.L += [rapor, alt, kendi, wv]
        kullanilan = self.edge(10, dk := self.prof('sahipli', {'pid': 1, 't': rapor.t})); kalan = self.edge(20, do := self.prof('oksuz', {'pid': 99, 't': 1}), cocuk=[alt]); gecmis = self.edge(22, self.prof('numara', {'pid': 1, 't': 1})); yeni = self.edge(23, self.prof('yeni', {'pid': 99, 't': 1}), yas=5)
        d = et.durum(); self.assertEqual((d['kalmis'], d['kalmis_surec'], d['kullanimda']), (2, 3, 2)); self.assertFalse(any(p.oldu for p in self.L)); r = et.temizle()
        self.assertEqual({p.pid for p in self.L if p.oldu}, {20, 21, 22}); self.assertEqual((r['kalmis'], r['kapanan'], r['kullanimda']), (2, 3, 2)); self.assertTrue(dk.exists()); self.assertFalse(do.exists()); self.assertFalse(kullanilan.oldu or kendi.oldu or wv.oldu or yeni.oldu); self.assertTrue(kalan.oldu and gecmis.oldu)

    def test_sahip_dosyasi_olmayan_eski_surum(self):
        self.edge(10, self.prof('a')); self.assertEqual(et.durum()['kalmis'], 1); self.L.append(Surec(1, 'python.exe', 'python toplu_rapor.py', yas=500)); self.assertEqual(et.durum()['kalmis'], 0); self.L[1] = Surec(1, 'python.exe', 'python toplu_rapor.py', yas=50); self.assertEqual(et.durum()['kalmis'], 1)

    def test_profil_klasorleri(self):
        e, y, k = self.prof('eski', yas=3700), self.prof('yeni', yas=3000), self.prof('kullanimda', yas=9999); b = self.t / 'baska'; b.mkdir(); os.utime(b, (1, 1)); et.profilleri_sil({os.path.normcase(str(k))}); self.assertEqual([x.exists() for x in (e, y, k, b)], [False, True, True, True])

    def test_edge_kapanma_garantisiyle_baslar(self):
        """Profil geçici, sahibi yazılı, süreç önce askıda ve iş nesnesinde: program çökse de Edge kalmaz."""
        P = self.yama(edge_pdf.subprocess, 'Popen', mock.Mock()); self.yama(edge_pdf, 'edge_yolu', lambda: 'msedge.exe'); self.yama(edge_pdf, '_is_bos', lambda: 77); I = self.yama(edge_pdf, '_ise_al_ve_baslat', mock.Mock()); e = edge_pdf.EdgeSureci('--x'); c = P.call_args.args[0]
        self.assertEqual((c[0], c[1], c[-1]), ('msedge.exe', '--headless=new', '--x')); self.assertIn(f'--user-data-dir={e.prof}', c); self.assertTrue(pathlib.Path(e.prof).name.startswith(et.ONEK)); self.assertEqual(json.loads((pathlib.Path(e.prof) / '_sahip.json').read_text())['pid'], os.getpid())
        self.assertTrue(P.call_args.kwargs['creationflags'] & 0x4); I.assert_called_once_with(77, P.return_value); self.assertTrue(any(x.startswith('--disable-features=') and edge_pdf.SEKME_KAYDI in x for x in c)); self.yama(edge_pdf, 'edge_yolu', lambda: None); self.assertRaises(edge_pdf.CDPHata, edge_pdf.EdgeSureci)

    @unittest.skipUnless(os.name == 'nt', 'yalnız Windows')
    def test_is_nesnesi_sureci_kapatir(self):
        import ctypes
        job = edge_pdf._is_bos(); p = subprocess.Popen(['cmd', '/c', 'pause'], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, creationflags=0x08000000 | 0x4); self.addCleanup(p.stdin.close); self.addCleanup(lambda: p.poll() is None and p.kill()); self.assertTrue(edge_pdf._ise_al_ve_baslat(job, p)); self.assertIsNone(p.poll()); ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(job)); p.wait(10)

    def test_pdf_tamam_mi(self):
        f = self.t / 'a.pdf'; self.assertIsNone(edge_pdf._pdf_boyu(f, 0)); f.write_bytes(b'%PDF' + b'0' * 3000); self.assertIsNone(edge_pdf._pdf_boyu(f, 0)); f.write_bytes(b'%PDF' + b'0' * 3000 + b'%%EOF'); self.assertEqual(edge_pdf._pdf_boyu(f, 0), 3009); self.assertIsNone(edge_pdf._pdf_boyu(f, time.time() + 9))   # önceki üretimin dosyası sayılmaz

    def yaz(self, ilk, tek):
        (self.t / 'R.html').write_text('<h1>ü', encoding='utf-8'); y = []; self.yama(edge_pdf, 'edge_yolu', lambda: 'x'); self.yama(edge_pdf, 'yazdir', lambda h, p, bekle: (y.append('kalici'), ilk())); self.yama(edge_pdf, 'yazdir_tek', lambda h, p, bekle: (y.append('tek'), (tek, ''))[1]); import contextlib; import io; s = io.StringIO()
        with contextlib.redirect_stdout(s):
            try:
                self.oldu = fr.make_pdf(self.t, 'R')
            finally:
                self.assertFalse((self.t / '_yazdir.html').exists())
        return y, s.getvalue()

    def test_yedek_yol(self):
        def hata():
            raise edge_pdf.CDPHata('koptu')
        self.assertEqual(self.yaz(lambda: None, True), (['kalici'], '')); self.assertIs(self.oldu, True); y, s = self.yaz(hata, True); self.assertIs(self.oldu, True); self.assertEqual(y, ['kalici', 'tek']); self.assertNotIn('UYARI', s); self.assertIn('UYARI', self.yaz(hata, False)[1]); self.assertIs(self.oldu, False)

    def test_duraklat_yedek_yola_gecmez(self):
        def dur():
            raise fr.Duraklatildi()
        self.assertRaises(fr.Duraklatildi, self.yaz, dur, True)

    def test_hata_olunca_edge_kapanir(self):
        e = mock.Mock(); e.canli.return_value = True; e.pdf.side_effect = OSError; self.yama(edge_pdf, '_EDGE', e); self.assertRaises(OSError, edge_pdf.yazdir, 'a', 'b'); e.kapat.assert_called_once(); self.assertIsNone(edge_pdf._EDGE)


if __name__ == '__main__':
    unittest.main()
