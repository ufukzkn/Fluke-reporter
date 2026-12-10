"""Hizalama varyant deneyi (10.12.2026): Antigravity'nin önerdiği değişikliklerin parça parça ölçümü. Sonuç: D varsayılan oldu
(thermal_alignment.VARSAYILAN; ayrıntı devir notu 9).

Varyantlar (thermal_alignment.align(opt=...)):
  A  mevcut yöntem
  M  yalnız 2B ikinci-tepe maskesi (m2)
  B  M + termal %2–%98 kırpma + CLAHE (tn=p2p98)
  C  B + karanlık fotoğrafta gamma + CLAHE (vis)
  D  C + gevşek tekil-tepe eşiği (strong .20, margin .04)
Önbellekteki analizlerin çekimleri kullanılır (eleman kutuları sıcak-cihaz teyidi için önbellekten). IS2 salt okunur.
Çıktı: --cikti klasörüne sonuc.json; her çekim için durum ve ayak izi merkezi (görünür fotoğrafta, 1280×960).
Kullanım: .venv-ml/Scripts/python.exe -X utf8 tools/hiza_deney.py --cikti <klasör> [--n 250] [--is 4]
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

ESKI = {'strong': .25, 'margin': .05}   # 10.12.2026 öncesi eşikler (varsayılan artık D)
VAR = {'A': ({}, ESKI), 'M': ({'m2': True}, ESKI), 'B': ({'m2': True, 'tn': 'p2p98'}, ESKI),
       'C': ({'m2': True, 'tn': 'p2p98', 'vis': True}, ESKI),
       'D': ({'m2': True, 'tn': 'p2p98', 'vis': True}, {'strong': .20, 'margin': .04})}


def merkez(A):
    """IR karesinin merkezinin (384, 288) görünür fotoğraftaki yeri (1280×960)."""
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
    sha, yol, an = job
    z = zipfile.ZipFile(yol); names = z.namelist()
    main = max((n for n in names if n.startswith('Images/Main/') and n.endswith('.jpg')), key=lambda n: z.getinfo(n).file_size)
    vis_b = z.read(main); thumb_b = z.read(next(n for n in names if n.startswith('Thumbnails/')))
    T, _ = is2_temp.temperature(yol)
    thumb = Image.open(io.BytesIO(thumb_b)).convert('RGB')
    if fr.ekran_doymus(thumb):
        thumb = Image.fromarray(cv2.cvtColor(cv2.applyColorMap(np.clip((T - np.percentile(T, 1)) / max(np.percentile(T, 99.8) - np.percentile(T, 1), 1e-6) * 255, 0, 255)
                                                               .astype(np.uint8), cv2.COLORMAP_INFERNO), cv2.COLOR_BGR2RGB)).resize((640, 480))
        bio = io.BytesIO(); thumb.save(bio, 'JPEG', quality=90); thumb_b = bio.getvalue()
    W, H = an['W'], an['H']
    boxes = [[d['xyxy'][0] * 1280 / W, d['xyxy'][1] * 960 / H, d['xyxy'][2] * 1280 / W, d['xyxy'][3] * 960 / H]
             for d in an['dets'] if d['cls'] not in ta.HOT_EXCLUDE]
    out = {'sha': sha, 'yol': yol, 'onbellek': an['align'], 'onbellek_merkez': merkez(an.get('affine')), 'bright': an.get('bright')}
    for k, (opt, kw) in VAR.items():
        al = ta.align(vis_b, thumb_b, T, opt=opt, **kw)
        ta.hot_device_confirm(al, T, boxes)
        out[k] = {'durum': al['status'], 'merkez': merkez(al.get('affine')), 'neden': al.get('reason', ''),
                  'skor': round(al['direct']['score'], 3), 'ikinci': round(al['direct']['second'], 3)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--arsiv', default=str(ROOT.parent / '2026 KAYITLARI')); ap.add_argument('--cikti', required=True)
    ap.add_argument('--n', type=int, default=250, help='rastgele kabul örneği (belirsiz/uyumsuzların hepsi alınır)')
    ap.add_argument('--is', dest='isci', type=int, default=4)
    a = ap.parse_args()
    from rapor_index import Index
    idx = Index(); arsiv = pathlib.Path(a.arsiv)
    rows = idx.q('SELECT a.sha, a.hiza, (SELECT MIN(yol) FROM dosya d WHERE d.sha=a.sha) yol FROM analiz a ORDER BY a.sha')
    rnd = random.Random(10122026)
    kab = [r for r in rows if r['hiza'] == 'kabul']; rnd.shuffle(kab)
    sec = [r for r in rows if r['hiza'] != 'kabul'] + kab[:a.n]
    jobs = [(r['sha'], str(arsiv / r['yol']), idx.load_analysis(r['sha'])) for r in sec if r['yol'] and (arsiv / r['yol']).exists()]
    out = pathlib.Path(a.cikti); out.mkdir(parents=True, exist_ok=True)
    res = []
    with ProcessPoolExecutor(a.isci) as ex:
        for i, r in enumerate(ex.map(bir, jobs, chunksize=2), 1):
            res.append(r)
            if i % 25 == 0:
                print(f'{i}/{len(jobs)}', flush=True)
                (out / 'sonuc.json').write_text(json.dumps(res, ensure_ascii=False), encoding='utf-8')
    (out / 'sonuc.json').write_text(json.dumps(res, ensure_ascii=False), encoding='utf-8')
    print('bitti', len(res))


if __name__ == '__main__':
    main()
