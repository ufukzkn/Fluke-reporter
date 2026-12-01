"""CalTempDataRex ham piksel → sıcaklık modeli uydurma/doğrulama.

Referans: kamera ekran görüntüsündeki (Thumbnails/*.jpg) MAKS / MİN / merkez değerleri, elle okundu.
Model: idx = w0*px + w1*s + w2*u + w3*px*s + w4 ; T = LUT[idx]/10
  s = CalTempDataRex alan 7.23/1000, u = 7.26/1000 (iç sıcaklık ×100 sanılıyor; birini-dışarıda-bırak ile seçildi)
IR_02019 maks dışarıda: ekrandaki HI işareti kaydedilen sıcak noktadan farklı yerde (küçük resim başka an).
"""
import glob
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from is2_temp import read_raw, _fields  # noqa: E402

REF = {  # dosya: (maks, min, merkez) — kamera ekranından
    'IR_00777': (49.4, 18.5, 30.5), 'IR_00889': (55.3, 40.2, 50.4), 'IR_01018': (67.1, 36.4, 50.4),
    'IR_01114': (44.8, 26.8, 36.2), 'IR_01288': (24.1, 18.1, 21.2), 'IR_01346': (40.1, 21.6, 28.5),
    'IR_01435': (23.7, 19.6, 20.4), 'IR_01459': (56.7, 22.5, None), 'IR_01532': (37.9, 21.3, 24.7),
    'IR_01708': (34.2, 29.0, 30.3), 'IR_01768': (54.3, 22.4, 37.7), 'IR_01811': (44.8, 17.6, 20.7),
    'IR_01856': (48.5, 23.2, 26.5), 'IR_02006': (31.8, 17.1, 25.9), 'IR_02013': (22.6, 7.0, 16.4),
    'IR_02019': (29.5, 8.5, 12.7), 'IR_02078': (32.2, 14.2, 21.6), 'IR_02080': (18.2, 11.8, 16.4),
    'IR_02211': (31.0, 20.4, 27.3), 'IR_02387': (41.6, 30.5, 32.1), 'IR_02431': (33.8, 16.3, 23.3),
    'IR_02515': (48.0, 25.7, 31.6), 'IR_02534': (36.4, 32.7, 33.3), 'IR_02572': (61.9, 20.8, 26.9),
}


def feat(p, s, u):
    return [p, s, u, p * s, 1.0]


EXCLUDE = {('IR_02019', 'max')}


def points(keys, files):
    D = []
    for k in keys:
        lut, px, _, top = read_raw(files[k])
        f7 = dict(_fields(top[7])); s, u = f7[23] / 1000, f7[26] / 1000
        inv = lambda t: np.interp(t * 10, lut[1094:9403], np.arange(1094, 9403))
        h, w = px.shape
        for nm, p, t in (('max', px.max(), REF[k][0]), ('min', px.min(), REF[k][1]), ('c', px[h // 2, w // 2], REF[k][2])):
            if t is not None and (k, nm) not in EXCLUDE:
                D.append((k, nm, float(p), (s, u), inv(t), t))
    return D, lut


def fit(D):
    X = np.array([feat(d[2], *d[3]) for d in D]); y = np.array([d[4] for d in D])
    return np.linalg.lstsq(X, y, rcond=None)[0]


def err(D, w, lut):
    X = np.array([feat(d[2], *d[3]) for d in D])
    tp = np.interp(X @ w, np.arange(len(lut)), lut) / 10
    return tp - np.array([d[5] for d in D])


if __name__ == '__main__':
    files = {os.path.basename(f)[:-4]: f for f in glob.glob('tests/fixtures/thermal/v1/**/*.IS2', recursive=True)}
    keys = sorted(REF)
    A, B = keys[:12], keys[12:]
    Da, lut = points(A, files); Db, _ = points(B, files)
    w = fit(Da); e = err(Db, w, lut)
    print('ilk 12 ile uydur → son 12 test: maks %.2f ort %.2f °C' % (abs(e).max(), abs(e).mean()))
    w2 = fit(Db); e2 = err(Da, w2, lut)
    print('son 12 ile uydur → ilk 12 test: maks %.2f ort %.2f °C' % (abs(e2).max(), abs(e2).mean()))
    Dall = Da + Db
    le = []
    for k in keys:
        w_ = fit([d for d in Dall if d[0] != k]); le += list(err([d for d in Dall if d[0] == k], w_, lut))
    le = np.abs(le)
    print('birini-dışarıda-bırak (dosya): maks %.2f ort %.2f p90 %.2f °C' % (le.max(), le.mean(), np.percentile(le, 90)))
    wa = fit(Dall); ea = err(Dall, wa, lut)
    print('tümü (eğitim hatası): maks %.2f ort %.2f °C' % (abs(ea).max(), abs(ea).mean()))
    for d, x in zip(Dall, ea):
        if abs(x) > 0.3:
            print('  ', d[0], d[1], d[5], '%+.2f' % x)
    json.dump({'w': list(map(float, wa)), 'feat': 'px, s, u, px*s, 1', 's': 'CalTempDataRex.7.23/1000', 'u': 'CalTempDataRex.7.26/1000',
               'n_points': len(Dall), 'max_err_C': float(abs(ea).max()), 'mean_err_C': float(abs(ea).mean())},
              open(os.path.join(os.path.dirname(__file__), 'temp_model.json'), 'w'), indent=1)
