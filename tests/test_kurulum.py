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


@unittest.skipUnless(os.name == 'nt', 'yalnız Windows')
class Kaldirma(unittest.TestCase):
    """Kaldırma yalnız programın dosyalarını siler: kurulum klasörünün içine konmuş arşiv ve kullanıcı dosyası kalır (28.12.2026)."""
    def kur(self, t):
        h = t / 'Prog'
        for f in ('kurulum_bilgisi.json', 'arayuz.py', 'SURUM', 'Kur.cmd', 'ciktilar/_ayarlar.json', 'ciktilar/R/rapor.json', 'config/siniflar.json', 'config/esik_kullanici.json', 'config/esik_tablolari.json',
                  '.venv-ml/Lib/x.py', 'models/m.pt', '2026 KAYITLARI/A/IR_1.IS2', 'data/IR_2.is2', 'Notlar.xlsx'):
            (h / f).parent.mkdir(parents=True, exist_ok=True); (h / f).write_text('{}')
        return h

    def calistir(self, t, *ek):
        return subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(KOK / 'ThermalReporter_Kaldir.ps1'), '-Sessiz', *ek],
                              capture_output=True, timeout=100, env=dict(os.environ, TEMP=str(t)), creationflags=subprocess.CREATE_NO_WINDOW)

    def kalan(self, h):
        return {f.relative_to(h).as_posix() for f in h.rglob('*') if f.is_file()} if h.exists() else None

    def test_kullanicinin_dosyalari_kalir(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); h = self.kur(t); r = self.calistir(t, '-Hedef', str(h)); self.assertEqual(r.returncode, 0, r.stdout[-800:])
            self.assertEqual(self.kalan(h), {'2026 KAYITLARI/A/IR_1.IS2', 'data/IR_2.is2', 'Notlar.xlsx'})

    def test_arsiv_sil_secilirse(self):   # kullanıcı pencerede açıkça seçerse klasördeki arşiv de gider; komşu klasöre dokunulmaz
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); h = self.kur(t); (t / 'Baska').mkdir(); (t / 'Baska' / 'IR_9.IS2').write_text('x')
            subprocess.run(['cmd', '/c', 'mklink', '/J', str(h / 'bag'), str(t / 'Baska')], capture_output=True)   # bağlı klasörün içi silinmez, yalnız bağ
            subprocess.run(['cmd', '/c', 'mklink', '/J', str(h / '2026 KAYITLARI' / 'ic bag'), str(t / 'Baska')], capture_output=True); self.assertTrue((h / '2026 KAYITLARI' / 'ic bag' / 'IR_9.IS2').exists())
            r = self.calistir(t, '-Hedef', str(h), '-ArsivSil'); self.assertEqual(r.returncode, 0, r.stdout[-800:])
            self.assertFalse(h.exists()); self.assertTrue((t / 'Baska' / 'IR_9.IS2').exists())

    def test_ayarlar_sakla(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); h = self.kur(t); r = self.calistir(t, '-Hedef', str(h), '-AyarSakla'); self.assertEqual(r.returncode, 0, r.stdout[-800:])
            self.assertEqual(self.kalan(h), {'2026 KAYITLARI/A/IR_1.IS2', 'data/IR_2.is2', 'Notlar.xlsx', 'ciktilar/_ayarlar.json', 'ciktilar/R/rapor.json', 'config/esik_kullanici.json', 'config/esik_tablolari.json'})

    def test_yalniz_raporlar_sakla(self):   # klasörlere göre ayrı üretilenlerin yanında rapor.json yok: ayarlarla birlikte siliniyordu
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); h = self.kur(t); f = h / 'ciktilar/Klasör raporları/Ü3/a/b.pdf'; f.parent.mkdir(parents=True); f.write_text('x'); r = self.calistir(t, '-Hedef', str(h), '-RaporSakla'); self.assertEqual(r.returncode, 0, r.stdout[-800:])
            self.assertEqual(self.kalan(h), {'2026 KAYITLARI/A/IR_1.IS2', 'data/IR_2.is2', 'Notlar.xlsx', 'ciktilar/R/rapor.json', 'ciktilar/Klasör raporları/Ü3/a/b.pdf'})

    def test_temiz_kurulum_tamamen_silinir(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); h = self.kur(t); [(h / f).unlink() for f in ('2026 KAYITLARI/A/IR_1.IS2', 'data/IR_2.is2', 'Notlar.xlsx')]; (h / '2026 KAYITLARI' / 'A').rmdir(); (h / '2026 KAYITLARI').rmdir()
            r = self.calistir(t, '-Hedef', str(h)); self.assertEqual(r.returncode, 0, r.stdout[-800:]); self.assertFalse(h.exists())

    def test_hedefsiz_ve_yabanci_klasor(self):   # sağ tıkla doğrudan çalıştırınca %TEMP% içeriği siliniyordu
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); (t / 'x.py').write_text('a'); y = t / 'yabanci'; y.mkdir(); (y / 'arayuz.py').write_text('a')
            for ek in ((), ('-Hedef', ' '), ('-Hedef', str(y))):
                self.assertEqual(self.calistir(t, *ek).returncode, 1)
            self.assertTrue((t / 'x.py').exists() and (y / 'arayuz.py').exists())


class PaketTest(unittest.TestCase):
    def test_kullanilan_her_paket_listede(self):   # psutil yalnız ultralytics ile geliyordu: torch kalkınca yeni kurulumda eksik kaldı
        import ast
        import sys
        AD = {'PIL': 'pillow', 'cv2': 'opencv-python-headless', 'webview': 'pywebview'}; SECMELI = {'torch', 'ultralytics', 'openvino', 'System', 'clr'}   # ekran kartı desteği; pywebview'in .NET köprüsü
        F = [*KOK.glob('*.py'), KOK / 'tools/is2_temp.py', KOK / 'tools/surecler.py', KOK / 'tools/teshis.py']; yerel = {f.stem for f in [*F, *(KOK / "tools").glob("*.py")]}; kul = set()
        for f in F:
            for n in ast.walk(ast.parse(f.read_text(encoding='utf-8'))):
                kul |= {a.name.split('.')[0] for a in n.names} if isinstance(n, ast.Import) else {n.module.split('.')[0]} if isinstance(n, ast.ImportFrom) and n.module and not n.level else set()
        liste = {re.split(r'[<>=]', s)[0].strip().lower() for s in (KOK / 'requirements.txt').read_text(encoding='utf-8').splitlines() if s.strip() and not s.startswith('#')}
        self.assertEqual({AD.get(k, k).lower() for k in kul - yerel - SECMELI - set(sys.stdlib_module_names)} - liste, set())

    def test_yenilikler_surumle_baslar(self):   # 1.14.0'ın başlığı biçim açıklamasının ortasına yazılmıştı: program o sürümü hiç göstermiyordu
        import arayuz_guncelle
        y = arayuz_guncelle.yenilikler((KOK / 'YENILIKLER.md').read_text(encoding='utf-8'), en_cok=1)[0]
        self.assertEqual(y['surum'], (KOK / 'SURUM').read_text(encoding='utf-8').strip()); self.assertTrue(y['maddeler'])

    def test_paket_depo_acilinca_guncellenir(self):
        """Zip'ten kurulan program: depo kapalıyken final sürüm yazar, açılınca git'e bağlanıp güncellenir; ayar kalır, yerel değişiklik ezilmez."""
        import shutil
        from unittest import mock
        import arayuz_guncelle as g
        import depo
        with tempfile.TemporaryDirectory(prefix='fluke_test_', ignore_cleanup_errors=True) as t:
            t = pathlib.Path(t); d = t / 'depo'; (d / 'tests').mkdir(parents=True); (d / 'config').mkdir(); k = t / 'kurulu ü'

            def git(*a):
                return subprocess.run(['git', '-c', 'user.name=d', '-c', 'user.email=d@d', *a], cwd=d, capture_output=True, encoding='utf-8', check=True).stdout.strip()

            def kaydet(sv):
                (d / 'SURUM').write_text(sv); (d / 'YENILIKLER.md').write_text(f'## {sv} — 01.01.2026\n- yeni {sv}\n', encoding='utf-8'); (d / 'a.py').write_text(f'x = "{sv}"\n'); git('add', '-A'); git('commit', '-qm', sv); return git('log', '-1', '--format=%h')
            git('init', '-qb', 'main'); git('config', 'core.autocrlf', 'true'); (t / 'gitcfg').write_text('[core]\n\tautocrlf = false\n'); (d / '.gitignore').write_text('ciktilar/\nPAKET.txt\n'); (d / 'tests' / 't.py').write_text('t'); (d / 'config' / 'esik_tablosu.json').write_text('{}'); h = kaydet('1.0.0')

            def kur():
                shutil.rmtree(k, ignore_errors=True); shutil.copytree(d, k, ignore=shutil.ignore_patterns('.git', 'tests')); (k / 'PAKET.txt').write_text(f'1.0.0 ({h})'); (k / 'ciktilar').mkdir(); (k / 'ciktilar' / '_ayarlar.json').write_text('{"a": 1}')
            kur(); acik = [str(t / 'yok.git')]
            with mock.patch.object(g, 'ROOT', k), mock.patch.object(g.rapor_index, 'OUT', k / 'ciktilar'), mock.patch.object(depo, 'ADRESLER', acik), mock.patch.object(g, 'yavas_kaydet'), \
                    mock.patch.dict(os.environ, {'GIT_CONFIG_GLOBAL': str(t / 'gitcfg')}):   # git satır sonu ayarı kapalı bilgisayar: paketteki CRLF dosyalar "yerel değişiklik" sayılmaz
                self.assertIn('final sürümünde', g.guncelleme_durum(True)['bilgi']); self.assertIn('hata', g.guncelle()); self.assertTrue((k / 'PAKET.txt').exists()); self.assertFalse((k / '.git').exists())
                acik[:] = [d.as_uri()]; self.assertEqual(g.guncelleme_durum(True)['geride'], 0)
                y = kaydet('1.0.1'); self.assertEqual(g.guncelleme_durum(True)['geride'], 1); r = g.guncelle(); self.assertTrue(r.get('ok'), r); self.assertEqual((r['numara'], [x['surum'] for x in r['gelecek']]), ('1.0.1', ['1.0.1']))
                self.assertEqual((k / 'a.py').read_text(), 'x = "1.0.1"\n'); self.assertEqual((k / 'ciktilar' / '_ayarlar.json').read_text(), '{"a": 1}'); self.assertFalse((k / 'PAKET.txt').exists() or (k / '_bag').exists())
                kaydet('1.0.2'); q = g.guncelleme_durum(True); self.assertEqual((q['geride'], q['yerel_degisiklik'], q['yeni_numara']), (1, False, '1.0.2')); self.assertTrue(g.guncelle().get('ok'))   # sonrası git kurulumu gibi
                bas = subprocess.run(['git', 'rev-parse', '--short', 'HEAD'], cwd=k, capture_output=True, text=True).stdout.strip(); subprocess.run(['git', 'remote', 'set-url', 'origin', str(t / 'yok.git')], cwd=k)
                (k / 'PAKET.txt').write_text(f'1.0.2 ({bas})'); kaydet('1.0.3'); self.assertTrue(g.guncelle().get('ok')); self.assertFalse((k / 'PAKET.txt').exists())   # git kurulumunun üstüne paket, eski depo adresi kapanmış
                subprocess.run(['cmd', '/c', 'rmdir', '/s', '/q', str(k)], capture_output=True); kur(); (k / 'a.py').write_text('benim'); self.assertIn('yerel değişiklik', g.guncelle()['hata']); self.assertEqual((k / 'a.py').read_text(), 'benim'); self.assertNotEqual(y, h)

    def test_paket_icerigi(self):
        """Sürüm paketi: programın kullandığı her dosya içinde, saha verisi / etiket / test / not dışında; kurulunca program yüklenir."""
        with tempfile.TemporaryDirectory(prefix='fluke_test_', ignore_cleanup_errors=True) as t:
            t = pathlib.Path(t); r = subprocess.run(['cmd', '/c', str(KOK / 'tools' / 'Surum_Paketi_Olustur.cmd'), str(t)], capture_output=True, timeout=120, creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertEqual(r.returncode, 0, r.stdout[-500:]); z = zipfile.ZipFile(next(t.glob('*.zip'))); T = [n for n in z.namelist() if not n.endswith('/')]; ad = {n.split('/', 1)[1] for n in T if '/' in n}
            self.assertEqual({n.split('/')[0] for n in T}, {'ThermalReporter_Kurulum.cmd', 'ThermalReporter'})   # kökte tek .cmd ve yanında klasör
            self.assertNotIn(b'\n', z.read('ThermalReporter_Kurulum.cmd').replace(b'\r\n', b''))
            self.assertEqual([n for n in ad if n.split('/')[0] in ('labels', 'tests', 'docs', 'data', 'ciktilar', 'yerel') or n.lower().endswith(('.is2', '.xlsx', '.jpg'))], [])
            for f in ('PAKET.txt', 'SURUM', 'ThermalReporter_Kurulum.cmd', 'Kur.ps1', 'requirements.txt', 'config/esik_tablosu.json', 'tools/temp_model.json', *(str(m).replace('\\', '/') for m in ri.MODEL_DOSYALARI)):
                self.assertIn(f, ad)
            z.extractall(t / 'a b'); k = t / 'a b' / 'ThermalReporter'   # yol boşluklu olabilir
            r = subprocess.run([sys.executable, '-X', 'utf8', '-c', 'import arayuz, toplu_rapor, fluke_rapor, hiza_ek, sira_sayac, teshis_gonder; import eval_unmasked, sample_report, build_v2; print(arayuz.__file__)'], cwd=k,
                               capture_output=True, text=True, encoding='utf-8', timeout=120, env=dict(os.environ, FLUKE_CIKTI=str(t / 'c'), PYTHONPATH=str(k / 'tools')), creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertIn(str(k), r.stdout, r.stderr[-800:])

            def kur(cmd, hedef):
                return subprocess.run(f'"{cmd}" -Hedef "{hedef}" -Sessiz -OrtamAtla -KisayolYok -Acma', stdin=subprocess.DEVNULL, capture_output=True, timeout=120, creationflags=subprocess.CREATE_NO_WINDOW)
            (k / 'ciktilar').mkdir(exist_ok=True); (k / 'ciktilar' / '_ayarlar.json').write_text('{"arsiv": "C:/yok"}')
            r = kur(t / 'a b' / 'ThermalReporter_Kurulum.cmd', k); self.assertIn('çıkarıldığı yerde', (k / 'kurulum_bilgisi.json').read_text(encoding='utf-8'), r.stdout[-800:])   # çıkarıldığı yerde kurulum
            h = t / 'eski'; (h / 'ciktilar').mkdir(parents=True); (h / 'arayuz.py').write_text('eski'); (h / 'ciktilar' / '_ayarlar.json').write_text('{"arsiv": "C:/yok"}')   # var olan kurulumun güncellenmesi
            kur(t / 'a b' / 'ThermalReporter_Kurulum.cmd', h); self.assertEqual((h / 'arayuz.py').read_bytes(), (k / 'arayuz.py').read_bytes()); self.assertTrue((h / 'PAKET.txt').exists())
            for y in (h, k):
                self.assertIn('C:/yok', (y / 'ciktilar' / '_ayarlar.json').read_text())
            g = t / 'x_ThermalReporter.zip.ab1'; g.mkdir(); (g / 'ThermalReporter_Kurulum.cmd').write_bytes(z.read('ThermalReporter_Kurulum.cmd'))   # zip açılmadan çift tıklama: GitHub'a gidilmez
            r = subprocess.run(['cmd', '/c', str(g / 'ThermalReporter_Kurulum.cmd')], stdin=subprocess.DEVNULL, capture_output=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertEqual(r.returncode, 1); self.assertIn(b'zipin icinden', r.stdout)



class SurumDenetimi(unittest.TestCase):
    def test_final_yazisi_yalniz_denetimden_sonra(self):
        """Ayarlar açılınca denetlenmez; Denetle yenisini bulamazsa "final" olur ve sonraki açılışlarda kalır."""
        import arayuz_guncelle as g
        from unittest import mock
        with tempfile.TemporaryDirectory() as t, mock.patch.object(g.rapor_index, 'OUT', pathlib.Path(t)), mock.patch.object(g, 'ROOT', pathlib.Path(t)), \
                mock.patch.object(g, 'surum_no', lambda: '1.22.0'), mock.patch.object(g, '_guncelleme_bak') as bak:
            bak.side_effect = lambda getir: {'dal': 'main', 'geride': 0}
            r = g.guncelleme_durum(False); self.assertEqual((r['final'], r['denetim']), (False, None))
            self.assertTrue(g.guncelleme_durum(True)['final']); self.assertTrue(g.guncelleme_durum(False)['final'])
            bak.side_effect = AssertionError('final sürümde sayfa açılınca git sorulmaz'); self.assertTrue(g.guncelleme_durum(False)['final'])
            (pathlib.Path(t) / '.git/logs').mkdir(parents=True); (pathlib.Path(t) / '.git/logs/HEAD').write_text('x'); self.assertRaises(AssertionError, g.guncelleme_durum, False)   # program değişti: yeniden bakılır
            bak.side_effect = lambda getir: {'dal': 'main', 'geride': 2}; self.assertFalse(g.guncelleme_durum(True)['final'])
            bak.side_effect = lambda getir: {'dal': 'dev', 'geride': 0}; self.assertFalse(g.guncelleme_durum(False)['final'])
            with mock.patch.object(g, 'surum_no', lambda: '1.21.0'):
                bak.side_effect = lambda getir: {'dal': 'main', 'geride': 0}; self.assertFalse(g.guncelleme_durum(True)['final'])
            (pathlib.Path(t) / 'PAKET.txt').write_text('1.22.0 (abc1234)', encoding='utf-8')   # zip kurulumu: sonuç saklanır
            bak.side_effect = lambda getir: {'dal': 'main', 'geride': 0, 'numara': '1.22.0'} if getir else {'bilgi': 'paket', 'numara': '1.22.0'}
            self.assertFalse(g.guncelleme_durum(False)['final']); self.assertTrue(g.guncelleme_durum(True)['final']); self.assertTrue(g.guncelleme_durum(False)['final'])


class OlcumBetigi(unittest.TestCase):
    def test_intel_olcumu_paket_adini_bulur(self):
        """OpenVINO_Olc.cmd paketi kurulu olmayan bilgisayarda kurar; paket adı State içinde (29.12.2026: modülde aranıyordu)."""
        import ast
        import arayuz
        for d in ast.walk(ast.parse((KOK / 'tools/openvino_olcum.py').read_text(encoding='utf-8'))):
            if isinstance(d, ast.Attribute) and isinstance(d.value, ast.Name) and d.value.id == 'arayuz':
                self.assertTrue(hasattr(arayuz, d.attr), d.attr)
        self.assertTrue(arayuz.State.INTEL_PAKET.startswith('openvino=='))

    def test_sonuclar_gonderilir(self):   # openvino_ sonucu ne ölçünce ne de "Sonuçları gönder" ile gidiyordu (29.12.2026)
        gonder = (KOK / 'tools/TeshisGonder.cmd').read_text(encoding='utf-8')
        for f in ('openvino_olcum.py', 'torchsuz_olcum.py'):
            self.assertIn('teshis_gonder.gonder(', (KOK / 'tools' / f).read_text(encoding='utf-8')); self.assertIn(f"'{f.split('_')[0]}_'", gonder)


if __name__ == '__main__':
    unittest.main()
