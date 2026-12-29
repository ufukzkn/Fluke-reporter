"""Torch'suz tanıma (tespit.py): modeller yanlarındaki .onnx ile açılıyor, programın kendi paketleri yetiyor, eleme ve küçültme doğru."""
import json
import pathlib
import subprocess
import sys
import unittest

import numpy as np

import ortak  # noqa: F401  (proje kökünü yola ekler)
import rapor_index as ri
import tespit

KOK = pathlib.Path(ri.__file__).resolve().parent


class Tespit(unittest.TestCase):
    def test_eleme(self):   # güvene göre sıralı kutular: üst üste binen ikincisi gider, uzaktaki ve yarıdan az binen kalır
        self.assertEqual(tespit.ele(np.array([[0, 0, 10, 10], [1, 0, 11, 10], [20, 0, 30, 10], [6, 0, 16, 10]], float)), [0, 2, 3])
        self.assertEqual(tespit.ele(np.zeros((0, 4))), [])

    def test_kucultme(self):
        a = np.zeros((8, 12, 3), np.float32); a[:, 6:] = 100; k = tespit.kucult(a, 4, 6); self.assertEqual(k.shape, (4, 6, 3)); self.assertAlmostEqual(float(k.mean()), 50, 3); self.assertTrue((np.diff(k[0, :, 0]) >= 0).all())
        self.assertTrue(np.allclose(tespit.kucult(a, 8, 12), a))

    def test_torchsuz_calisir(self):
        """Yeni kurulumda torch ve ultralytics yok: ikisi de engellenmişken dört model açılır ve çalışır."""
        kod = ("import sys;sys.modules['torch']=sys.modules['ultralytics']=None\n"
               "import json,numpy as np,fluke_rapor as F,sira_sayac,tespit\nfrom PIL import Image\n"
               "d=F.Detector([F.MODEL],'cpu',True);im=Image.fromarray(np.full((480,640,3),90,np.uint8))\n"
               "print(json.dumps([F.cihaz_sec('oto'),isinstance(d.models[0],tespit.Model),d(im),d.ekran(np.asarray(im)),sira_sayac.say(im,'relay_row',[10,10,300,90])]))")
        r = subprocess.run([sys.executable, '-X', 'utf8', '-c', kod], cwd=KOK, capture_output=True, text=True, encoding='utf-8'); self.assertEqual(r.returncode, 0, r.stderr[-800:])
        c = json.loads(r.stdout.strip().splitlines()[-1]); self.assertEqual(c[:2], [['cpu', 'CPU'], True]); self.assertIsInstance(c[2], list); self.assertIsInstance(c[4], int)

    def test_sira_bolunur(self):   # tek tek bulunan cihazlar da sıra kutusu da kaybolmaz: sıra yalnız boş yerde kalır
        from fluke_rapor import siralari_ekle
        tek = [('mcb', [x, 0, x + 20, 60], .9) for x in (100, 120)]; ek = lambda c, b, t=tek: siralari_ekle(t, [(c, b, .5)])[len(t):]
        self.assertEqual(ek('mcb_row', [0, 0, 240, 60]), [('mcb_row', [0, 0, 100, 60], .5), ('mcb_row', [140, 0, 240, 60], .5)])
        self.assertEqual(ek('mcb_row', [75, 0, 140, 60]), [('mcb', [75, 0, 100, 60], .5)])   # tek cihazlık boşluk
        self.assertEqual(ek('device_row', [75, 0, 140, 60]), []); self.assertEqual(ek('mcb_row', [100, 0, 140, 60]), [])
        self.assertEqual(ek('mcb_row', [0, 200, 240, 260]), [('mcb_row', [0, 200, 240, 260], .5)]); self.assertEqual(ek('mcb_row', [0, 0, 240, 60], []), [('mcb_row', [0, 0, 240, 60], .5)])
        self.assertEqual(ek('mcb_row', [0, -70, 240, 60], [('mcb', [x, 0, x + 20, 60], .9) for x in range(0, 240, 20)]), [('mcb_row', [0, -70, 240, 60], .5)])   # öndekiler boydan boya, arka sıra açıkta: kaybolmaz

    def test_bozuk_model_ve_paket(self):   # yarım inmiş .onnx ya da açılamayan paket: torch varsa onunla sürer, yoksa ne yapılacağını yazar
        import tempfile
        from unittest import mock
        import fluke_rapor as F
        with tempfile.TemporaryDirectory() as t, mock.patch('builtins.print'):
            y = pathlib.Path(t) / 'm.pt'; y.with_suffix('.onnx').write_bytes(b'yarim')
            with mock.patch.dict(sys.modules, {'ultralytics': None}), self.assertRaisesRegex(RuntimeError, 'Kur.cmd'):
                F.model_ac(y, 'cpu')
            with mock.patch.dict(sys.modules, {'ultralytics': mock.Mock(YOLO=lambda p: 'torch:' + pathlib.Path(p).name)}):
                self.assertEqual(F.model_ac(y, 'cpu'), 'torch:m.pt')
            with mock.patch('importlib.metadata.version', lambda ad: '2.0+cu1'), mock.patch('importlib.util.find_spec', lambda ad: 1), mock.patch.dict(sys.modules, {'torch': None}):
                self.assertEqual(F.cihaz_sec('oto'), ('cpu', 'CPU'))

    def test_intel_istege_bagli(self):
        """Intel seçeneği: kart varsa orada çalışır; seyrek fotoğraf boyutu ve hata işlemciye düşer; kart yoksa işlemci seçilir."""
        import tempfile
        import types
        from unittest import mock
        import fluke_rapor as F
        derlenen = []

        class Cekirdek:
            available_devices = ['CPU', 'GPU.0', 'GPU.1']
            def get_property(self, d, _): return {'CPU': 'Intel(R) Core', 'GPU.0': 'NVIDIA RTX', 'GPU.1': 'Intel(R) Graphics'}[d]
            def set_property(self, _): pass
            def read_model(self, _): return types.SimpleNamespace(reshape=lambda b: derlenen.append(tuple(b)))
            def compile_model(self, m, cihaz, ayar):
                self.cihaz = cihaz; assert ayar['INFERENCE_PRECISION_HINT'] == 'f32'
                return types.SimpleNamespace(create_infer_request=lambda: types.SimpleNamespace(infer=infer))
        infer = mock.Mock(side_effect=lambda g: {0: np.array([1.])}); cpu = mock.Mock(); cpu.run.return_value = ['islemci']
        with mock.patch.dict(sys.modules, {'openvino': types.SimpleNamespace(Core=Cekirdek)}), mock.patch.object(tespit, 'oturum', lambda y: cpu), \
                tempfile.TemporaryDirectory() as t, mock.patch('builtins.print') as yaz:
            f = pathlib.Path(t) / 'm.onnx'; f.write_bytes(b'x'); self.assertEqual(F.cihaz_sec('intel'), ('intel', 'Intel ekran kartı · Intel(R) Graphics'))
            o = tespit.Intel(f, t); g = lambda n: {'images': np.zeros((1, 3, n, n), np.float32)}  # noqa: E731
            self.assertEqual([o.run(None, g(n))[0] for n in (32, 32, 64, 96)], [1., 1., 1., 'islemci']); self.assertEqual((derlenen, o.c.cihaz), ([(1, 3, 32, 32), (1, 3, 64, 64)], 'GPU.1'))
            infer.side_effect = RuntimeError('sürücü'); self.assertEqual([o.run(None, g(32)) for _ in 'ab'], [['islemci']] * 2); self.assertEqual(yaz.call_count, 1)
            with mock.patch.object(Cekirdek, 'set_property', side_effect=RuntimeError('sürücü')):   # destek paketi hiç açılamazsa da işlemci
                self.assertEqual(tespit.Intel(f, t).run(None, g(32)), ['islemci'])
        with mock.patch.dict(sys.modules, {'openvino': None}), mock.patch('builtins.print'):
            self.assertEqual(F.cihaz_sec('intel'), ('cpu', 'CPU'))

    def test_sicak_nokta_listesi_kesilmez(self):   # 30'dan çok nokta: hepsi listede, faz karşılaştırması en sıcak 30'la
        import fluke_rapor as F
        T = np.full((576, 768), 25., np.float32)
        for i in range(40):
            y, x = 60 + 90 * (i // 8), 50 + 90 * (i % 8); T[y - 8:y + 9, x - 8:x + 9] = 90 - i * .5
        L = F.tepeler(T, 25., [], False); self.assertEqual(len(L), 40); self.assertAlmostEqual(min(p['tmax'] for p in L), 70.5, 1)

    def test_onnx_dosyalari_imzada(self):   # .onnx değişince analizler yenilenir; hepsi pakette
        for m in (ri.ANA_MODEL, ri.SIRA_MODELI, ri.EKRAN_MODELI):
            y = tespit.onnx_yolu(ri.model_yolu(m)); self.assertTrue((KOK / y).exists(), y); self.assertIn(y.as_posix(), [pathlib.Path(x).as_posix() for x in ri.MODEL_DOSYALARI])


if __name__ == '__main__':
    unittest.main()
