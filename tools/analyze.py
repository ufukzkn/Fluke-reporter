"""Bir modelin test setindeki hatalarını sınıf bazında çıkarır ve görselleştirir.

TP/FP/FN (IoU>=0.5, aynı sınıf), sınıf karışıklıkları (IoU>=0.5, farklı sınıf),
yerelleştirme hataları (aynı sınıf, 0.1<=IoU<0.5) sayılır. Her test görüntüsü için
GT (yeşil) ve tahmin (kırmızı) çizimli bir görsel yazılır.

Kullanım: python tools/analyze.py <weights> <data.yaml> <çıktı klasörü> [conf]
"""

import collections
import json
import pathlib
import sys

import yaml
from PIL import Image, ImageDraw, ImageFont
from ultralytics import YOLO


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u else 0


def main():
    weights, data, out = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3])
    conf = float(sys.argv[4]) if len(sys.argv) > 4 else 0.25
    out.mkdir(parents=True, exist_ok=True)
    cfg = yaml.safe_load(open(data, encoding='utf-8'))
    names = cfg['names']
    root = pathlib.Path(cfg['path'])
    imgs = sorted((root / 'test' / 'images').glob('*.jpg'))
    model = YOLO(weights)
    stats = collections.defaultdict(collections.Counter)
    confusion = collections.Counter()
    per_image = []
    try:
        font = ImageFont.truetype('arial.ttf', 15)
    except OSError:
        font = ImageFont.load_default()
    for p in imgs:
        im = Image.open(p).convert('RGB')
        W, H = im.size
        gt = []
        for line in (root / 'test' / 'labels' / f'{p.stem}.txt').read_text().splitlines():
            c, x, y, w, h = line.split()
            x, y, w, h = map(float, (x, y, w, h))
            gt.append((int(c), [(x - w / 2) * W, (y - h / 2) * H, (x + w / 2) * W, (y + h / 2) * H]))
        r = model.predict(str(p), imgsz=960, conf=conf, verbose=False)[0]
        pred = [(int(c), b.tolist(), float(s)) for c, b, s in zip(r.boxes.cls, r.boxes.xyxy, r.boxes.conf)]
        used = set()
        tp = fp = 0
        for pc, pb, ps in sorted(pred, key=lambda t: -t[2]):
            best, bi = 0, None
            for i, (gc, gb) in enumerate(gt):
                if i in used or gc != pc:
                    continue
                v = iou(pb, gb)
                if v > best:
                    best, bi = v, i
            if best >= 0.5:
                used.add(bi)
                stats[names[pc]]['tp'] += 1
                tp += 1
                continue
            other = max(((iou(pb, gb), gc) for gc, gb in gt), default=(0, None))
            if other[0] >= 0.5 and other[1] != pc:
                confusion[(names[other[1]], names[pc])] += 1
                stats[names[pc]]['fp_class'] += 1
            elif best >= 0.1:
                stats[names[pc]]['fp_loc'] += 1
            else:
                stats[names[pc]]['fp_bg'] += 1
            fp += 1
        fn = 0
        for i, (gc, gb) in enumerate(gt):
            if i not in used:
                stats[names[gc]]['fn'] += 1
                fn += 1
        d = ImageDraw.Draw(im)
        for gc, gb in gt:
            d.rectangle(gb, outline=(0, 220, 0), width=3)
        for pc, pb, ps in pred:
            d.rectangle(pb, outline=(255, 40, 40), width=2)
            d.text((pb[0] + 3, pb[3] - 18), f'{names[pc]} {ps:.2f}', fill=(255, 255, 0), font=font,
                   stroke_width=2, stroke_fill='black')
        for gc, gb in gt:
            d.text((gb[0] + 3, gb[1] + 2), names[gc], fill=(120, 255, 120), font=font, stroke_width=2,
                   stroke_fill='black')
        im.thumbnail((1280, 960))
        im.save(out / f'{p.stem}.jpg', quality=80)
        per_image.append({'image': p.stem, 'gt': len(gt), 'pred': len(pred), 'tp': tp, 'fp': fp, 'fn': fn})
    rep = {'weights': weights, 'conf': conf,
           'per_class': {k: dict(v) for k, v in sorted(stats.items())},
           'confusion_gt_to_pred': {f'{a} -> {b}': n for (a, b), n in confusion.most_common()},
           'per_image': per_image}
    (out / 'analysis.json').write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({k: rep[k] for k in ('per_class', 'confusion_gt_to_pred')}, ensure_ascii=False, indent=0))


if __name__ == '__main__':
    main()
