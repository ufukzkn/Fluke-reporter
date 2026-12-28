"""Kurulum sihirbazı git olmayan bilgisayarda (zip ile): geçici klasörde, yerel bir zip'le; kısayol, kayıt defteri ve GitHub kullanılmaz."""
import functools
import http.server
import os
import pathlib
import re
import subprocess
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


if __name__ == '__main__':
    unittest.main()
