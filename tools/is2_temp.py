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


# Sensörün üretebileceği ham değerin çok dışı (tüm arşivde 2.947 dosyada geçerli pikseller -1.738…+8.403; 155 °C'ye çıkan gerçek
# sıcak noktalar dahil). 3 çekimde en alt satır baştan sona bozuk bayt (±32.000'e varan değerler, 157 sıcak + 34 soğuk piksel, üç
# dosyada aynı desen; eşiğin altında kalan pikselleri de üst satırla tutarsız; kamera ekranında da -30/155 °C görünüyor). Böyle bir
# değer içeren satır ölçüm değildir: tamamı komşu satırla değiştirilir, analizde not düşülür.
HAM_SINIR = 15000


def bozuk_onar(px):
    """İmkânsız ham değer içeren sensör satırlarını komşu satırla değiştirir. Döner: (px, değiştirilen satır sayısı)."""
    bad = np.flatnonzero((np.abs(px) > HAM_SINIR).any(axis=1))
    if not len(bad):
        return px, 0
    iyi = np.setdiff1d(np.arange(px.shape[0]), bad)
    if not len(iyi):
        return px, 0
    px = px.copy()
    for r in bad:
        px[r] = px[iyi[np.abs(iyi - r).argmin()]]
    return px, int(len(bad))


BOZUK_PIKSEL, PIKSEL_FARK = (248, 247), 3.0   # 28.12.2026, 2.473 çekim: bu tek piksel 148 çekimde komşularından 3–18 °C sıcak; başka 300 pikselde 741.900 ölçümün en büyüğü 2,2 °C


def piksel_onar(T):
    """Kameranın bilinen bozuk pikselini, yalnız 8 komşusunun en sıcağını da PIKSEL_FARK'tan çok aştığında komşularının ortancasıyla
    değiştirir (yerinde). Gerçek sıcak nokta komşularını da ısıtır, bu sınıra ulaşmaz. Döner: silinen değer (°C) ya da None."""
    r, c = BOZUK_PIKSEL
    if T.shape != (288, 384):
        return None
    k = np.delete(T[r - 1:r + 2, c - 1:c + 2].ravel(), 4); eski = float(T[r, c])
    if eski - k.max() <= PIKSEL_FARK:
        return None
    T[r, c] = np.median(k)
    return round(eski, 1)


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
    px, bozuk = bozuk_onar(px)
    f7 = dict(_fields(top[7])); f1 = dict(_fields(top[1]))
    s, u = f7[23] / 1000, f7[26] / 1000
    w = _MODEL
    idx = w[0] * px + w[1] * s + w[2] * u + w[3] * px * s + w[4]
    T = np.interp(idx, np.arange(len(lut)), lut) / 10.0
    piksel = piksel_onar(T)
    info = {'s': s, 'u': u, 'extrapolated': not (S_RANGE[0] - 0.1 <= s <= S_RANGE[1] + 0.1),
            'emissivity': f1.get(1, 0) / 100, 'bg_C': f1.get(4), 'sensor_shape': px.shape,
            'saturated': bool((idx <= 1094).any() or (idx >= 9403).any()), 'bozuk_satir': bozuk, 'bozuk_piksel': piksel}
    if full:
        T = np.repeat(np.repeat(T, 2, axis=0), 2, axis=1)
    return T, info
