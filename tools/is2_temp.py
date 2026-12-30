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


def _toplu_oku(b):
    """Yalnız sayılardan oluşan bölümü tek seferde çözer (_fields ile aynı sonuç, ~5 kat hızlı). Döner: (alan noları, değerler); başka türde alan varsa None."""
    a = np.frombuffer(b, np.uint8)
    son = np.flatnonzero(a < 0x80)
    if not len(son) or son[-1] != len(a) - 1:
        return None
    bas = np.r_[0, son[:-1] + 1]
    n = son - bas + 1; uzun = int(n.max())
    if uzun > 10:
        return None
    v = (a[bas] & 127).astype(np.uint64)
    for k in range(1, uzun):
        m = np.flatnonzero(n > k)
        v[m] |= (a[bas[m] + k] & 127).astype(np.uint64) << np.uint64(7 * k)
    if len(v) % 2 or np.any(v[::2] & np.uint64(7)):
        return None
    return (v[::2] >> np.uint64(3)).astype(np.int64), v[1::2].astype(np.int64)


def read_raw(path):
    z = zipfile.ZipFile(path)
    props = json.loads(z.read('ImageProperties.json')) if 'ImageProperties.json' in z.namelist() else {}
    top = dict(_fields(z.read('CalTempDataRex.gpbenc')))
    if (r := _toplu_oku(top[4])) is not None:
        lut, px = r[1][r[0] == 4], r[1][r[0] == 11]
    else:   # içinde sayı dışında alan var: tek tek oku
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


YAYICILIK, ARKA_PLAN, KAMERA = 95, (10, 35), 'TiS75'   # derece modelinin uyduğu kamera ve ayarları (2.947 çekimin hepsi: %95, 19 ya da 22 °C, TiS75+)
NOKTA_FARK, AYNI = 2.0, .5   # °C. Kamera en sıcak / en soğuk noktanın yerini dosyaya ayrıca yazar: arşivde çözülen kareyle farkı en çok 0,5 (satırı bozuk 3 çekim dışında)


def denetim(kaynak):
    """Çözülen sıcaklık karesi kameranın dosyaya yazdığı öteki bilgilerle uyuşuyor mu? Döner: kullanıcıya sade uyarılar (sorun yoksa []).
    Dereceleri değiştirmez. Dosya hiç çözülemiyorsa da [] döner: onu analiz zaten bildirir."""
    v = lambda x: f'{x:g}'.replace('.', ',')  # noqa: E731
    try:
        T, bilgi = temperature(kaynak, full=False); out = []
        with zipfile.ZipFile(kaynak) as z:
            ad = set(z.namelist())
            if not bilgi['bozuk_satir']:   # satırı onarılan çekimin kendi notu var
                for n, tepe in (('Hotpoint', True), ('Coldpoint', False)):
                    if f'Markers/Standard/{n}.gpbenc' not in ad:
                        continue
                    m = dict(_fields(z.read(f'Markers/Standard/{n}.gpbenc'))).get(1); m = dict(_fields(m)) if isinstance(m, bytes) else {}
                    y, x = min(m.get(2, 0) // 2, T.shape[0] - 1), min(m.get(1, 0) // 2, T.shape[1] - 1); W = T[max(0, y - 2):y + 3, max(0, x - 2):x + 3]
                    if (T.max() - W.max() if tepe else W.min() - T.min()) > NOKTA_FARK:
                        out.append(f"sıcaklık verisi bozuk görünüyor, kameranın en {'sıcak' if tepe else 'soğuk'} dediği yer {W.max() if tepe else W.min():.0f} °C "
                                   f"ama karede {T.max() if tepe else T.min():.0f} °C var. Derecelere güvenmeyin"); break
            if T.max() - T.min() < AYNI:
                out.append('karenin her yeri aynı derecede, ısı verisi kaydedilmemiş olabilir')
            k = dict(_fields(z.read('CameraInfo.gpbenc'))).get(26) if 'CameraInfo.gpbenc' in ad else None
        k = k.decode('utf-8', 'replace') if isinstance(k, bytes) else ''
        if k and not k.startswith(KAMERA):
            out.append(f'başka model kamera ({k}). Dereceler yalnız TiS75+ ile doğrulandı')
        e, bg, g = round(bilgi['emissivity'] * 100), bilgi['bg_C'], bilgi['gecirgenlik']
        ayar = ([f'yayıcılık {v(e / 100)}'] if e and e != YAYICILIK else []) + ([f'geçirgenlik {v(g / 100)}'] if g and g != 100 else []) \
            + ([f'arka plan {bg} °C'] if bg is not None and not ARKA_PLAN[0] <= bg <= ARKA_PLAN[1] else [])
        if ayar:
            out.append(f"kamera ayarı alışılmışın dışında ({', '.join(ayar)}). Dereceler yayıcılık 0,95 varsayılarak hesaplandı, yanlış olabilir")
        return out
    except Exception:  # noqa: BLE001
        return []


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
    info = {'s': s, 'u': u, 'extrapolated': not (S_RANGE[0] - 0.1 <= s <= S_RANGE[1] + 0.1),
            'emissivity': f1.get(1, 0) / 100, 'bg_C': f1.get(4), 'gecirgenlik': f1.get(5), 'sensor_shape': px.shape,
            'saturated': bool((idx <= 1094).any() or (idx >= 9403).any()), 'bozuk_satir': bozuk}
    if full:
        T = np.repeat(np.repeat(T, 2, axis=0), 2, axis=1)
    return T, info
