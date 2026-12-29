"""Eleman tanıma modellerini torch'suz çalıştırır (onnxruntime, işlemci). Modeller: ağırlık dosyasının yanındaki aynı adlı .onnx
(tools/onnx_cevir.py üretir). Ön işleme ve eleme ultralytics'inkiyle aynıdır; bütün arşivde aynı sonuç denetlendi (28.12.2026).
Ekran kartıyla çalışma ve .onnx'i olmayan modeller torch + ultralytics ister (fluke_rapor.Detector)."""
import ast
import pathlib
import threading

import cv2
import numpy as np

ADIM, IOU, EN_COK, SINIF_PAY = 32, 0.5, 300, 7680   # ultralytics değerleri: adım, çakışma sınırı, en çok kutu, sınıfları ayıran kaydırma


def onnx_yolu(agirlik):
    return pathlib.Path(agirlik).with_suffix('.onnx')


def oturum(yol):
    import onnxruntime as ort
    o = ort.SessionOptions(); o.add_session_config_entry('session.intra_op.allow_spinning', '0')   # iş beklerken işlemciyi boşa döndürmesin (yan yana birkaç rapor süreci var)
    return ort.InferenceSession(pathlib.Path(yol).read_bytes(), o, providers=['CPUExecutionProvider'])   # bayt: yolda Türkçe harf olabilir


def intel_kart():
    """OpenVINO kuruluysa ve Intel ekran kartını görüyorsa (cihaz kodu, adı); yoksa None."""
    try:
        import openvino as ov
        c = ov.Core()
        return next(((d, ad) for d in c.available_devices if d.startswith('GPU') and 'Intel' in (ad := c.get_property(d, 'FULL_DEVICE_NAME'))), None)
    except Exception:  # noqa: BLE001   paket ya da sürücü yok: işlemciyle sürer
        return None


class Intel:
    """onnxruntime oturumunun yerine geçer; aynı .onnx'i Intel ekran kartında tam hassasiyetle (f32) çalıştırır: 40 fotoğrafta işlemciyle
    aynı kutular (29.12.2026; yarım hassasiyet 8'inde farklıydı). Derleme fotoğraf boyutu başına bir kez, önbellekten. Hata olursa işlemci sürer."""
    BOY = 2   # en çok bu kadar farklı fotoğraf boyutu derlenir (ilki ~15 sn); seyrek boyutlar işlemcide

    def __init__(self, yol, onbellek):
        self.cpu = oturum(yol); self.get_inputs, self.get_modelmeta = self.cpu.get_inputs, self.cpu.get_modelmeta
        self.bayt = pathlib.Path(yol).read_bytes(); self.q = {}; self.kilit = threading.Lock()
        try:
            import openvino as ov
            self.cihaz = intel_kart()[0]; self.c = ov.Core(); self.c.set_property({'CACHE_DIR': str(onbellek)})
        except Exception as e:  # noqa: BLE001
            self._birak(e)

    def _birak(self, e):
        print(f'UYARI Intel ekran kartı kullanılamadı ({type(e).__name__}); işlemci kullanılıyor.', flush=True); self.q, self.BOY = {}, 0

    def run(self, adlar, girdi):
        try:
            with self.kilit:
                boy = next(iter(girdi.values())).shape
                if boy not in self.q and len(self.q) < self.BOY:
                    m = self.c.read_model(self.bayt); m.reshape(list(boy))
                    self.q[boy] = self.c.compile_model(m, self.cihaz, {'PERFORMANCE_HINT': 'LATENCY', 'INFERENCE_PRECISION_HINT': 'f32'}).create_infer_request()
                if boy in self.q:
                    return [np.array(v) for v in self.q[boy].infer(girdi).values()]
        except Exception as e:  # noqa: BLE001
            self._birak(e)
        return self.cpu.run(adlar, girdi)


class Model:
    def __init__(self, yol, intel=None):
        """intel: Intel ekran kartında çalışırken derleme önbelleğinin klasörü; None ise işlemci."""
        self.o = Intel(yol, intel) if intel else oturum(yol); self.giris = self.o.get_inputs()[0].name
        self.names = ast.literal_eval(self.o.get_modelmeta().custom_metadata_map['names'])

    def bul(self, img, boy, sinir):
        """img: PIL görüntüsü ya da BGR dizi. Döner: [(ad, [x0, y0, x1, y1], güven)], güveni yüksek olan önce."""
        g = img if isinstance(img, np.ndarray) else cv2.cvtColor(np.asarray(img.convert('RGB')), cv2.COLOR_RGB2BGR)
        H, W = g.shape[:2]; r = min(boy / H, boy / W); w, h = round(W * r), round(H * r); dw, dh = (boy - w) % ADIM / 2, (boy - h) % ADIM / 2
        if (W, H) != (w, h):
            g = cv2.resize(g, (w, h), interpolation=cv2.INTER_LINEAR)
        ust, alt, sol, sag = round(dh - .1), round(dh + .1), round(dw - .1), round(dw + .1)
        g = cv2.copyMakeBorder(g, ust, alt, sol, sag, cv2.BORDER_CONSTANT, value=(114, 114, 114))
        p = self.o.run(None, {self.giris: np.ascontiguousarray(g[..., ::-1].transpose(2, 0, 1))[None].astype(np.float32) / 255})[0][0].T
        c = p[:, 4:].argmax(1); q = p[np.arange(len(p)), 4 + c]; k = q > sinir; p, c, q = p[k], c[k], q[k]
        b = np.concatenate([p[:, :2] - p[:, 2:4] / 2, p[:, :2] + p[:, 2:4] / 2], 1); i = np.argsort(-q, kind='stable'); b, c, q = b[i], c[i], q[i]
        tut = ele(b + c[:, None] * SINIF_PAY)
        b = (b[tut] - [sol, ust, sol, ust]) / r; b[:, 0::2] = b[:, 0::2].clip(0, W); b[:, 1::2] = b[:, 1::2].clip(0, H)
        return [(self.names[int(x)], y.tolist(), float(v)) for x, y, v in zip(c[tut], b, q[tut])]


def ele(z):
    """Aynı sınıfta üst üste binen kutulardan en güvenlisi kalır (z güvene göre sıralı). Döner: kalanların sırası."""
    al = (z[:, 2] - z[:, 0]) * (z[:, 3] - z[:, 1]); sira, tut = np.arange(len(z)), []
    while len(sira) and len(tut) < EN_COK:
        j, d = sira[0], sira[1:]; tut.append(j)
        a = np.clip(np.minimum(z[j, 2:], z[d, 2:]) - np.maximum(z[j, :2], z[d, :2]), 0, None).prod(1)
        sira = d[a / (al[j] + al[d] - a) <= IOU]
    return tut


def kucult(a, h, w):
    """Görüntüyü (h, w, 3) boyuna getirir; torch'un antialias'lı 'bilinear' küçültmesiyle aynı (sıra sayacı onunla eğitildi)."""
    a = np.asarray(a, np.float32)
    for eksen, yeni in ((1, w), (0, h)):
        eski = a.shape[eksen]; o = eski / yeni; d = max(o, 1.); m = (np.arange(yeni) + .5) * o
        K = np.clip(1 - np.abs((np.arange(eski)[None] + .5 - m[:, None]) / d), 0, None); K /= K.sum(1, keepdims=True)
        a = np.moveaxis(np.tensordot(K.astype(np.float32), a, (1, eksen)), 0, eksen)
    return a
