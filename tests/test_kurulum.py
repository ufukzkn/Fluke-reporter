"""Kurulum sihirbazı git olmayan bilgisayarda (zip ile): geçici klasörde, yerel bir zip'le; kısayol, kayıt defteri ve GitHub kullanılmaz."""
import functools
import http.server
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile

from ortak import KOK
import rapor_index as ri


@unittest.skipUnless(os.name == 'nt', 'yalnız Windows')
class ZipKurulumu(unittest.TestCase):
    def test_modeller_zipten_gelir(self):   # yanında model olmayan ortak klasörden: yeni sürümün modelleri de kurulmalı
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); (t / 'www').mkdir(); (t / 'ortak').mkdir(); (t / 'temp').mkdir(); h = t / 'kurulum'
            (h / 'ciktilar').mkdir(parents=True); (h / 'arayuz.py').write_text('eski'); (h / 'ciktilar' / '_ayarlar.json').write_text('{"arsiv": "C:/yok"}')
            with zipfile.ZipFile(t / 'www' / 'main.zip', 'w') as z:
                for f in ('arayuz.py', *ri.MODEL_DOSYALARI):
                    z.writestr('Fluke-reporter-main/' + str(f).replace('\\', '/'), 'yeni ' + str(f))

            class Sessiz(http.server.SimpleHTTPRequestHandler):
                def log_message(self, *a):
                    pass
            s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Sessiz, directory=str(t / 'www'))); self.addCleanup(s.server_close); self.addCleanup(s.shutdown)
            threading.Thread(target=s.serve_forever, daemon=True).start(); adres = f'http://127.0.0.1:{s.server_port}/'
            ps = (KOK / 'ThermalReporter_Kurulum.ps1').read_text(encoding='utf-8-sig')
            ps, n = re.subn(r'(?m)^\$ZIP = .*$', f"$ZIP = '{adres}main.zip'", ps); ps, m = re.subn(r'"https://github\.com/ufukzkn/\$d"', f'"{adres}"', ps); self.assertEqual((n, m), (1, 1))
            (t / 'k.ps1').write_text(ps, encoding='utf-8-sig')
            r = subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(t / 'k.ps1'), '-Kaynak', str(t / 'ortak'), '-Hedef', str(h),
                                '-Sessiz', '-OrtamAtla', '-KisayolYok', '-Acma', '-GitYok'], capture_output=True, timeout=120, env=dict(os.environ, TEMP=str(t / 'temp')), creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertEqual(r.returncode, 0, r.stdout[-800:])
            for f in ('arayuz.py', *ri.MODEL_DOSYALARI):
                self.assertTrue((h / f).exists() and (h / f).read_text().startswith('yeni'), f)
            self.assertIn('C:/yok', (h / 'ciktilar' / '_ayarlar.json').read_text()); self.assertEqual(list((t / 'temp').glob('fluke_reporter*')), [])


class PaketTest(unittest.TestCase):
    def test_paket_icerigi(self):
        """Sürüm paketi: programın kullandığı her dosya içinde, saha verisi / etiket / test / not dışında; kurulunca program yüklenir."""
        with tempfile.TemporaryDirectory(prefix='fluke_test_', ignore_cleanup_errors=True) as t:
            t = pathlib.Path(t); r = subprocess.run(['cmd', '/c', str(KOK / 'tools' / 'Surum_Paketi_Olustur.cmd'), str(t)], capture_output=True, timeout=120, creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertEqual(r.returncode, 0, r.stdout[-500:]); z = zipfile.ZipFile(next(t.glob('*.zip'))); ad = {n.split('/', 1)[1] for n in z.namelist() if not n.endswith('/')}
            self.assertEqual([n for n in ad if n.split('/')[0] in ('labels', 'tests', 'docs', 'data', 'ciktilar', 'yerel') or n.lower().endswith(('.is2', '.xlsx', '.jpg'))], [])
            for f in ('PAKET.txt', 'SURUM', 'ThermalReporter_Kurulum.cmd', 'Kur.ps1', 'requirements.txt', 'config/esik_tablosu.json', 'tools/temp_model.json', *(str(m).replace('\\', '/') for m in ri.MODEL_DOSYALARI)):
                self.assertIn(f, ad)
            z.extractall(t / 'a'); k = next((t / 'a').iterdir())
            r = subprocess.run([sys.executable, '-X', 'utf8', '-c', 'import arayuz, toplu_rapor, fluke_rapor, hiza_ek, sira_sayac, teshis_gonder; import eval_unmasked, sample_report, build_v2; print(arayuz.__file__)'], cwd=k,
                               capture_output=True, text=True, encoding='utf-8', timeout=120, env=dict(os.environ, FLUKE_CIKTI=str(t / 'c'), PYTHONPATH=str(k / 'tools')), creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertIn(str(k), r.stdout, r.stderr[-800:])


if __name__ == '__main__':
    unittest.main()
