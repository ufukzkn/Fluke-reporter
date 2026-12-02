"""Eşit bölünmüş (note 'eşit') yatay satırları cihaz aralıklarına oturtur.

Her satır (aynı dosya, aynı y0/y1, aynı sınıf, bitişik kutular) için satır şeridinin sütun parlaklık profili
çıkarılır; adım (pitch) ±%20 ve faz ±%50 taranarak sınırların en karanlık sütunlara denk geldiği düzenli ızgara
seçilir. Kazanç (sınır karanlığı − ortalama) yetersizse satır olduğu gibi bırakılır.
Kullanım: python tools/snap_rows.py <labels.json> <images_dir> [--apply] [--preview out_dir] [--cls relay]
"""
import argparse, collections, json, pathlib
import numpy as np
from PIL import Image, ImageDraw

ap = argparse.ArgumentParser()
ap.add_argument('lab'); ap.add_argument('img'); ap.add_argument('--apply', action='store_true')
ap.add_argument('--preview'); ap.add_argument('--cls'); ap.add_argument('--min_gain', type=float, default=0.06)
a = ap.parse_args()
d = json.loads(pathlib.Path(a.lab).read_text(encoding='utf-8'))
prev = pathlib.Path(a.preview) if a.preview else None
if prev: prev.mkdir(parents=True, exist_ok=True)
stats = collections.Counter()
for name, e in sorted(d.items()):
    if e['status'] != 'done': continue
    rows = collections.defaultdict(list)
    for i, b in enumerate(e['boxes']):
        if 'eşit' in b.get('note', '') and not b.get('uncertain') and (not a.cls or b['cls'] == a.cls):
            rows[(b['cls'], b['xyxy'][1], b['xyxy'][3])].append(i)
    if not rows: continue
    im = None
    for (cls, y0, y1), idx in rows.items():
        idx.sort(key=lambda i: e['boxes'][i]['xyxy'][0])
        bx = [e['boxes'][i]['xyxy'] for i in idx]
        n = len(bx)
        if n < 2 or (bx[0][2] - bx[0][0]) > (y1 - y0) * 1.5:  # dikey/geniş satırlar atlanır
            stats['atlandı'] += 1; continue
        if im is None:
            im = np.asarray(Image.open(pathlib.Path(a.img) / name).convert('L'), dtype=np.float32) / 255
        X0, X1 = bx[0][0], bx[-1][2]; p0 = (X1 - X0) / n
        lo, hi = max(0, int(X0 - p0)), min(im.shape[1], int(X1 + p0))
        ya, yb = int(y0 + 0.2 * (y1 - y0)), int(y1 - 0.2 * (y1 - y0))
        prof = im[ya:yb, lo:hi].mean(0)
        prof = np.convolve(prof, np.ones(3) / 3, mode='same')
        best = None
        for pitch in np.linspace(0.9 * p0, 1.1 * p0, 11):
            for ph in np.linspace(-0.5 * p0, 0.5 * p0, 21):
                xs = X0 + ph + pitch * np.arange(n + 1) - lo
                if xs[0] < 0 or xs[-1] >= len(prof) - 1: continue
                v = prof[np.round(xs).astype(int)].mean()
                if best is None or v < best[0]: best = (v, pitch, ph)
        base = prof[np.round(X0 + p0 * np.arange(n + 1) - lo).astype(int).clip(0, len(prof) - 1)].mean()
        gain = prof.mean() - best[0]
        if best is None or gain < a.min_gain or best[0] > base - 0.01:
            stats['değişmedi'] += 1; continue
        _, pitch, ph = best
        new = [[round(X0 + ph + pitch * k), y0, round(X0 + ph + pitch * (k + 1)), y1] for k in range(n)]
        shift = abs(new[0][0] - X0) / p0 + abs(pitch - p0) / p0
        if shift > 0.45:
            stats['büyük kayma, bırakıldı'] += 1; continue
        stats['oturtuldu'] += 1
        if prev and stats['oturtuldu'] <= 60:
            g = Image.open(pathlib.Path(a.img) / name).convert('RGB')
            cx0, cy0, cx1, cy1 = max(0, lo - 10), max(0, int(y0 - 20)), min(g.width, hi + 10), min(g.height, int(y1 + 20))
            c = g.crop((cx0, cy0, cx1, cy1)); s = 900 / c.width; c = c.resize((900, max(1, int(c.height * s)))); dr = ImageDraw.Draw(c)
            for q in bx: dr.rectangle([(q[0] - cx0) * s, (q[1] - cy0) * s + 2, (q[2] - cx0) * s, (q[3] - cy0) * s - 2], outline=(255, 0, 0), width=1)
            for q in new: dr.rectangle([(q[0] - cx0) * s + 1, (q[1] - cy0) * s, (q[2] - cx0) * s - 1, (q[3] - cy0) * s], outline=(0, 255, 0), width=2)
            dr.text((3, 3), f'{name[:30]} {cls} n={n} kazanç={gain:.2f} kayma={shift:.2f}', fill=(255, 255, 0))
            c.save(prev / f'{stats["oturtuldu"]:03d}.jpg', quality=80)
        if a.apply:
            for i, q in zip(idx, new):
                e['boxes'][i]['xyxy'] = q
                e['boxes'][i]['note'] += ' | aralığa oturtuldu (snap_rows)'
if a.apply:
    lines = [f' {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}' for k, v in sorted(d.items())]
    pathlib.Path(a.lab).write_text('{\n' + ',\n'.join(lines) + '\n}\n', encoding='utf-8')
print(dict(stats))
