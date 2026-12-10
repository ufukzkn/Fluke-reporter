"""Hizalama gözle denetim görseli: termal (inferno) üstüne görünür fotoğrafın kenarları, verilen varyantın dönüşümüyle.

Kenarlar termal ısı sınırlarına (cihaz gövdeleri, kablolar) oturuyorsa hizalama doğrudur.
Kullanım: python -X utf8 tools/hiza_bak.py --liste yeni_kabul.json --varyant D --cikti <klasör> [--arsiv ...]
Liste: {varyant: [arşive göre IS2 yolu, ...]} (tools/hiza_deney.py çıktısından).
"""
import argparse
import io
import json
import pathlib
import sys
import zipfile

import cv2
import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tools'))
import fluke_rapor as fr  # noqa: E402
import is2_temp  # noqa: E402
import thermal_alignment as ta  # noqa: E402
from hiza_deney import VAR  # noqa: E402


def ciz(yol, opt, kw):
    z = zipfile.ZipFile(yol); names = z.namelist()
    main = max((n for n in names if n.startswith('Images/Main/') and n.endswith('.jpg')), key=lambda n: z.getinfo(n).file_size)
    vis_b = z.read(main); thumb_b = z.read(next(n for n in names if n.startswith('Thumbnails/')))
    T, _ = is2_temp.temperature(yol)
    al = ta.align(vis_b, thumb_b, T, opt=opt, **kw)
    A = al.get('affine')
    t = cv2.resize(np.asarray(T, np.float32), (768, 576))
    lo, hi = np.percentile(t, [1, 99.5])
    th = cv2.applyColorMap(np.clip((t - lo) / max(hi - lo, 1e-6) * 255, 0, 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
    vis = np.asarray(Image.open(io.BytesIO(vis_b)).convert('RGB').resize((1280, 960)))
    sol = cv2.cvtColor(cv2.resize(vis, (768, 576)), cv2.COLOR_RGB2BGR)
    sag = th.copy()
    if A:
        ax, bx, ay, by = A
        m = np.float32([[ax, 0, bx], [0, ay, by]])
        g = cv2.cvtColor(vis, cv2.COLOR_RGB2GRAY)
        g = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8)).apply(g)   # karanlık fotoğrafta da kenar çıksın
        e = cv2.Canny(cv2.GaussianBlur(g, (0, 0), 2), 40, 110)
        ew = cv2.warpAffine(e, m, (768, 576))
        sag[ew > 0] = (255, 255, 120)
    yaz = f"{pathlib.Path(yol).name} {al['status']} skor {al['direct']['score']:.2f}/{al['direct']['second']:.2f} {al.get('reason', '')}"
    out = np.hstack([sol, sag])
    cv2.putText(out, yaz[:110], (8, 22), cv2.FONT_HERSHEY_SIMPLEX, .55, (0, 0, 0), 3)
    cv2.putText(out, yaz[:110], (8, 22), cv2.FONT_HERSHEY_SIMPLEX, .55, (255, 255, 255), 1)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--liste', required=True); ap.add_argument('--varyant', default='D'); ap.add_argument('--cikti', required=True)
    a = ap.parse_args()
    L = json.load(open(a.liste, encoding='utf-8'))[a.varyant]
    opt, kw = VAR[a.varyant]
    out = pathlib.Path(a.cikti); out.mkdir(parents=True, exist_ok=True)
    for i, yol in enumerate(L, 1):
        img = ciz(yol, opt, kw)
        cv2.imwrite(str(out / f'{a.varyant}_{i:03d}.jpg'), cv2.resize(img, (1152, 432)), [cv2.IMWRITE_JPEG_QUALITY, 82])
    print(len(L), 'görsel')


if __name__ == '__main__':
    main()
