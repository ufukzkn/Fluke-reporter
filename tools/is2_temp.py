"""IS2 radyometrik veri okuyucu (Fluke TiS75+ CalTempDataRex.gpbenc).

Yapı (tersine mühendislik, 01.12.2026):
  üst alan 4 → {1:1, 3:16384, 4×16384: sıcaklık LUT'u (0,1 °C), 11×(W*H): ham piksel, 12×256: palet}
  sensör W×H, ImageProperties.json'daki IRPROP_IR_SENSOR_WIDTH/HEIGHT (384×288).
Referans: ImageProperties.json IRPROP_THERMAL_IMAGE_{MIN,MAX,CENTER_POINT,AVG}_TEMP_C.
"""
import json
import sys
import zipfile

import numpy as np


def _varint(b, i):
    r = s = 0
    while True:
        c = b[i]; i += 1
        r |= (c & 0x7f) << s; s += 7
        if c < 0x80:
            return r, i


def _fields(b):
    i = 0
    while i < len(b):
        key, i = _varint(b, i)
        f, wt = key >> 3, key & 7
        if wt == 2:
            n, i = _varint(b, i); yield f, b[i:i + n]; i += n
        elif wt == 0:
            v, i = _varint(b, i); yield f, (v - (1 << 64) if v >= 1 << 63 else v)
        elif wt == 5:
            yield f, b[i:i + 4]; i += 4
        else:
            yield f, b[i:i + 8]; i += 8


def read_raw(path):
    z = zipfile.ZipFile(path)
    props = json.loads(z.read('ImageProperties.json')) if 'ImageProperties.json' in z.namelist() else {}
    top = dict(_fields(z.read('CalTempDataRex.gpbenc')))
    lut, px = [], []
    for f, v in _fields(top[4]):
        if f == 4:
            lut.append(v)
        elif f == 11:
            px.append(v)
    w, h = int(props.get('IRPROP_IR_SENSOR_WIDTH', 384)), int(props.get('IRPROP_IR_SENSOR_HEIGHT', 288))
    return np.array(lut), np.array(px).reshape(h, w), props, top


def ref(props):
    g = lambda k: float(props[f'IRPROP_THERMAL_IMAGE_{k}_TEMP_C'])
    return {'min': g('MIN'), 'max': g('MAX'), 'center': g('CENTER_POINT'), 'avg': g('AVG')}


if __name__ == '__main__':
    lut, px, props, top = read_raw(sys.argv[1])
    print(px.shape, px.min(), px.max(), ref(props))


_MODEL = None
S_RANGE = (2.46, 5.21)   # modelin uydurulduğu alan 7.23/1000 aralığı; dışı = dış kestirim


def temperature(path, full=True):
    """°C sıcaklık matrisi döndürür: (T, bilgi). full=True → IR kare boyutu (768×576, en yakın komşu ile 2×).

    Model: tools/temp_model.json (tools/fit_temp.py ile 24 çekimin ekran değerlerinden uyduruldu;
    birini-dışarıda-bırak hatası ort. 0,2 °C, maks. 0,7 °C). Emisivite 0,95 / BG 19 °C ile (kamera ayarı).
    """
    global _MODEL
    import os
    if _MODEL is None:
        _MODEL = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'temp_model.json')))['w']
    lut, px, props, top = read_raw(path)
    f7 = dict(_fields(top[7])); f1 = dict(_fields(top[1]))
    s, u = f7[23] / 1000, f7[26] / 1000
    w = _MODEL
    idx = w[0] * px + w[1] * s + w[2] * u + w[3] * px * s + w[4]
    T = np.interp(idx, np.arange(len(lut)), lut) / 10.0
    info = {'s': s, 'u': u, 'extrapolated': not (S_RANGE[0] - 0.1 <= s <= S_RANGE[1] + 0.1),
            'emissivity': f1.get(1, 0) / 100, 'bg_C': f1.get(4), 'sensor_shape': px.shape,
            'saturated': bool((idx <= 1094).any() or (idx >= 9403).any())}
    if full:
        T = np.repeat(np.repeat(T, 2, axis=0), 2, axis=1)
    return T, info
