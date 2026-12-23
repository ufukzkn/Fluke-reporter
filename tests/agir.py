"""Gerçek Edge ile PDF ve temizlik, robocopy ile yerel kopya (≈1–2 dk; pencere açılmaz). Hızlı takıma girmez:
.venv-ml/Scripts/python.exe -X utf8 tests/agir.py
Uydurma arşivle rapor üretir; Edge profilleri geçici klasördedir, yalnız kendi açtığı Edge'lere bakar."""
import contextlib
import io
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest

import psutil

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent), str(pathlib.Path(__file__).resolve().parents[1])]
import ortak
import edge_pdf
import edge_temizlik as et
import fluke_rapor as fr
import toplu_rapor as tr

A, B = ortak.A_BOLGE, ortak.B_BOLGE


@unittest.skipUnless(edge_pdf.edge_yolu(), 'Edge kurulu değil')
class Gercek(ortak.Gecici):
    def setUp(self):
        super().setUp(); self.yama(tempfile, 'tempdir', str(self.t)); self.addCleanup(self.kapat); self.h = self.t / 'a.html'
        self.h.write_text('<!doctype html><meta charset=utf-8><style>@page{size:A4}h1{break-before:page}</style><p>giriş<h1>Birinci ü</h1><h1>İkinci</h1>', encoding='utf-8')

    def kapat(self):
        edge_pdf.kapat()
        for _ in range(2):   # kapatılırken yeni yardımcı süreç doğabiliyor (23.12.2026: 55 denemede 1): bir kez daha bakılır
            et.oldur(et.surecler(self.t), 15)
        self.bitti(90)

    def acik(self):
        """Bu denemenin klasöründeki profille çalışan Edge'ler. Kapanan Edge tek iş parçacığıyla dakikalarca listede kalabiliyor
        (23.12.2026: Alienware servisi açıkken 125 sn); o sayılmaz."""
        def calisiyor(p):
            try:
                return p.num_threads() > 1
            except psutil.Error:
                return False
        return [p for p in et.surecler(self.t) if calisiyor(p)]

    def bitti(self, sure):
        """Bu denemenin klasöründeki profille çalışan Edge kalmadı."""
        son = time.time() + sure
        while (L := self.acik()) and time.time() < son:
            time.sleep(.5)
        self.assertEqual([p.pid for p in L], [], 'geride Edge kaldı')

    def pdf_mi(self, f, sayfa=None):
        b = f.read_bytes(); self.assertTrue(b.startswith(b'%PDF') and b'%%EOF' in b[-1024:]); self.assertFalse(f.with_name(f.name + '.yaziliyor').exists())
        if sayfa:
            from pypdf import PdfReader
            r = PdfReader(f); self.assertEqual((len(r.pages), [x.title for x in r.outline]), (sayfa, ['Birinci ü', 'İkinci']))

    def test_kalici_ve_tek(self):
        try:
            import pypdf  # noqa: F401
            n = 3
        except ImportError:
            n = None
        a, b, c = (self.t / f'{x}.pdf' for x in 'abc'); edge_pdf.yazdir(self.h, a); e = edge_pdf._EDGE; edge_pdf.yazdir(self.h, b); self.assertIs(edge_pdf._EDGE, e); self.assertEqual(len(list(self.t.glob(et.ONEK + '*'))), 1); [self.pdf_mi(x, n) for x in (a, b)]
        self.assertTrue(et.surecler(self.t)); self.kapat(); self.assertTrue(edge_pdf.yazdir_tek(self.h, c)[0]); self.pdf_mi(c, n); self.bitti(30)

    def test_oldurulen_programin_edgei_kalmaz(self):
        """Görev Yöneticisi / İptal: Python zorla kapanır, Edge de kapanır."""
        kod = f"import sys,time,tempfile; sys.path.insert(0,{str(ortak.KOK)!r}); tempfile.tempdir={str(self.t)!r}; import edge_pdf; edge_pdf.Edge(); print('acik',flush=True); time.sleep(120)"
        p = subprocess.Popen([sys.executable, '-X', 'utf8', '-c', kod], stdout=subprocess.PIPE, text=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)); self.addCleanup(p.stdout.close)
        try:
            self.assertEqual(p.stdout.readline().strip(), 'acik'); self.assertTrue(et.surecler(self.t)); L = [q for q in psutil.Process(p.pid).children() if q.name().lower().startswith('python')]; [q.kill() for q in [*L, p]]   # yalnız Python'lar: Edge kendiliğinden kapanmalı
            p.wait(20); self.bitti(45)
        finally:
            p.poll() is None and p.kill()

    def test_temizle_oksuzu_kapatir(self):
        e = edge_pdf.EdgeSureci('--remote-debugging-port=0', 'about:blank'); son = time.time() + 20
        while not et.surecler(self.t) and time.time() < son:
            time.sleep(.2)
        bul = et.bul; k = os.path.normcase(str(self.t)); self.yama(et, 'sekme_kayitlarini_sil', lambda: 0); self.yama(et, 'YENI_SN', 0); self.yama(et, 'bul', lambda: [x for x in bul() if x['prof'].startswith(k)])   # yalnız bu denemenin Edge'i
        self.assertEqual(et.temizle()['kullanimda'], 1); self.assertTrue(et.surecler(self.t)); (pathlib.Path(e.prof) / '_sahip.json').write_text('{"pid": 999999999, "t": 1}'); r = et.temizle(); self.assertEqual((r['kalmis'], r['kullanimda']), (1, 0)); self.bitti(45)

    def test_rapor_uretimi(self):
        a = ortak.arsiv_yap(self.t / 'arsiv'); r = self.out / 'R'; self.yama(fr, 'EXCEL', False); self.yama(fr, 'PDF', True); self.yama(fr, 'DURAKLAT', None)
        with contextlib.redirect_stdout(io.StringIO()):
            fr.main([str(a / ortak.A_BOLGE), '--kok', str(a), '--isci', '1', '--hizli', f'--cikti={r}'])
        f = list(r.glob('*.pdf')); self.assertEqual(len(f), 1); self.pdf_mi(f[0]); self.assertGreater(f[0].stat().st_size, 20000)


class YerelKopya(ortak.Gecici):
    def test_esitlenir(self):
        a = ortak.arsiv_yap(self.t / 'a'); s = []; y = tr.ayna_kapsam(a, [f'{A}/Ü2-90001', f'{B}/Ü3-91001/IR_90004.IS2'], s.append); self.assertEqual(y, tr.ayna_yolu(a)); self.assertIn('3 çekim yerelde, doğrulandı', s[-1])
        self.assertEqual(tr.ortak_imza(y, [y / A / 'Ü2-90001'], 'hizli'), tr.ortak_imza(a, [a / A / 'Ü2-90001'], 'hizli')); self.assertTrue(list((y / '01-PANO LİSTELERİ').glob('*.xlsx')))
        (a / A / 'Ü2-90001/IR_90002.IS2').unlink(); ortak.is2_yap(a / A / 'Ü2-90001/IR_90001.IS2', ek='yeni', zaman=ortak.ZAMAN + 9); self.assertEqual(tr.kopya_ihtiyaci(a, [f'{A}/Ü2-90001'])['cekim'], 1); tr.ayna_kapsam(a, [f'{A}/Ü2-90001'], s.append)
        self.assertEqual([p.name for p in (y / A / 'Ü2-90001').iterdir()], ['IR_90001.IS2']); self.assertEqual((y / A / 'Ü2-90001/IR_90001.IS2').read_bytes(), (a / A / 'Ü2-90001/IR_90001.IS2').read_bytes())


if __name__ == '__main__':
    unittest.main(verbosity=2, argv=sys.argv[:1])
