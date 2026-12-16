"""Görünür fotoğraf kalitesi ↔ hizalama deneyi (16.12.2026, oturum foto-kalite).

Soru: hizalanamayan (belirsiz/uyumsuz) çekimlerin bir kısmı görünür fotoğrafın karanlık ya da bulanık olmasından mı, ve
hizalamadan önce fotoğrafı aydınlatmak (arayüzdeki cimg(ayd=True) ile aynı: LAB L kanalında CLAHE 2.0/8×8 + gamma 0,75)
ya da hafif keskinleştirmek (unsharp mask) kaç çekimi kabule geçirir? Yalnız hizalama kararı ölçülür; sıcaklık/bulgu yok.

Varyantlar (thermal_alignment.align varsayılan ayarlarla, ardından önbellekteki kutularla hot_device_confirm):
  O   ham fotoğraf (bugünkü yol)
  L   aydınlatma (arayüzdeki ayd ile birebir)
  S   hafif keskinleştirme (unsharp: sigma 1,5, miktar 0,6)
  LS  aydınlatma + keskinleştirme
Ölçüler: bright (ortalama gri), bright_merkez (orta yarı), netlik = foto_netlik() (fluke_rapor'a da eklendi).
IS2 salt okunur. Çıktı: --cikti/sonuc.json (her çekim bir satır).
Kullanım: .venv-ml/Scripts/python.exe -X utf8 tools/foto_kalite_deney.py --cikti <klasör> [--n 150] [--is 8] [--sha <sha> ...]
"""
import argparse
import io
import json
import pathlib
import random
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tools'))


def aydinlat(b):
    """arayuz.py cimg(ayd=True) ile aynı dönüşüm."""
    import cv2
    import numpy as np
    im = cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)
    lab = cv2.cvtColor(im, cv2.COLOR_BGR2LAB)
    lab[..., 0] = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(lab[..., 0])
    im = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
    im = cv2.LUT(im, np.array([255 * (i / 255) ** 0.75 for i in range(256)], np.uint8))
    return cv2.imencode('.png', im)[1].tobytes()


def keskinlestir(b, sigma=1.5, miktar=.6):
    import cv2
    import numpy as np
    im = cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR).astype(np.float32)
    im = np.clip(im * (1 + miktar) - cv2.GaussianBlur(im, (0, 0), sigma) * miktar, 0, 255).astype(np.uint8)
    return cv2.imencode('.png', im)[1].tobytes()


def merkez(A):
    if not A:
        return None
    ax, bx, ay, by = A
    return [round((384 - bx) / ax, 1), round((288 - by) / ay, 1)]


def bir(job):
    import cv2
    import numpy as np
    from PIL import Image
    import fluke_rapor as fr
    import is2_temp
    import thermal_alignment as ta
    sha, yol, an, varyantlar = job
    z = zipfile.ZipFile(yol); names = z.namelist()
    main = max((n for n in names if n.startswith('Images/Main/') and n.endswith('.jpg')), key=lambda n: z.getinfo(n).file_size)
    vis_b = z.read(main); thumb_b = z.read(next(n for n in names if n.startswith('Thumbnails/')))
    T, _ = is2_temp.temperature(yol)
    thumb = Image.open(io.BytesIO(thumb_b)).convert('RGB')
    if fr.ekran_doymus(thumb):
        thumb = Image.fromarray(cv2.cvtColor(cv2.applyColorMap(np.clip((T - np.percentile(T, 1)) / max(np.percentile(T, 99.8) - np.percentile(T, 1), 1e-6) * 255, 0, 255)
                                                               .astype(np.uint8), cv2.COLORMAP_INFERNO), cv2.COLOR_BGR2RGB)).resize((640, 480))
        bio = io.BytesIO(); thumb.save(bio, 'JPEG', quality=90); thumb_b = bio.getvalue()
    vis = Image.open(io.BytesIO(vis_b)).convert('L'); w, h = vis.size
    g = np.asarray(vis, np.float32)
    W, H = an['W'], an['H']
    boxes = [[d['xyxy'][0] * 1280 / W, d['xyxy'][1] * 960 / H, d['xyxy'][2] * 1280 / W, d['xyxy'][3] * 960 / H]
             for d in an['dets'] if d['cls'] not in ta.HOT_EXCLUDE]
    out = {'sha': sha, 'yol': yol, 'onbellek': an['align'], 'bright': round(float(g.mean()), 1),
           'bright_merkez': round(float(g[h // 4:3 * h // 4, w // 4:3 * w // 4].mean()), 1),
           'netlik': round(fr.foto_netlik(vis_b), 4), 'sharp_termal': an.get('sharp')}
    fn = {'O': lambda b: b, 'L': aydinlat, 'S': keskinlestir, 'LS': lambda b: keskinlestir(aydinlat(b))}
    for k in varyantlar:
        al = ta.align(fn[k](vis_b), thumb_b, T)
        ta.hot_device_confirm(al, T, boxes)
        out[k] = {'durum': al['status'], 'merkez': merkez(al.get('affine')), 'affine': al.get('affine'), 'neden': al.get('reason', ''),
                  'skor': round(al['direct']['score'], 3), 'ikinci': round(al['direct']['second'], 3),
                  'onizleme': round((al.get('fit') or {}).get('similarity') or 0, 3), 'fark': al.get('disagreement')}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--arsiv', default=str(ROOT.parent / '2026 KAYITLARI')); ap.add_argument('--cikti', required=True)
    ap.add_argument('--n', type=int, default=150, help='rastgele kabul örneği (gerileme kontrolü; belirsiz/uyumsuzların hepsi alınır)')
    ap.add_argument('--is', dest='isci', type=int, default=8)
    ap.add_argument('--sha', nargs='*', help='yalnız bu çekimler')
    ap.add_argument('--var', default='O,L,S,LS')
    a = ap.parse_args()
    from rapor_index import Index
    idx = Index(); arsiv = pathlib.Path(a.arsiv); var = a.var.split(',')
    rows = idx.q('SELECT a.sha, a.hiza, (SELECT MIN(yol) FROM dosya d WHERE d.sha=a.sha) yol FROM analiz a ORDER BY a.sha')
    if a.sha:
        sec = [r for r in rows if r['sha'] in a.sha]
    else:
        rnd = random.Random(16122026)
        kab = [r for r in rows if r['hiza'] == 'kabul']; rnd.shuffle(kab)
        sec = [r for r in rows if r['hiza'] in ('belirsiz', 'uyumsuz')] + kab[:a.n]
    jobs = [(r['sha'], str(arsiv / r['yol']), idx.load_analysis(r['sha']), var) for r in sec if r['yol'] and (arsiv / r['yol']).exists()]
    print(f'{len(jobs)} çekim, varyantlar {var}, {a.isci} işçi', flush=True)
    out = pathlib.Path(a.cikti); out.mkdir(parents=True, exist_ok=True)
    res = []
    with ProcessPoolExecutor(a.isci) as ex:
        for i, r in enumerate(ex.map(bir, jobs, chunksize=2), 1):
            res.append(r)
            if i % 25 == 0 or i == 1:
                print(f'{i}/{len(jobs)}', flush=True)
                (out / 'sonuc.json').write_text(json.dumps(res, ensure_ascii=False), encoding='utf-8')
    (out / 'sonuc.json').write_text(json.dumps(res, ensure_ascii=False), encoding='utf-8')
    print('bitti', len(res), flush=True)


if __name__ == '__main__':
    main()
