"""Test etiketleri ile model tahminleri arasındaki uyuşmazlıkları görselleştirir (etiket kontrolü için).

Her görüntü için: etiket kutuları yeşil (1 tabanlı numara), eşleşmeyen etiketler kalın;
model tahminleri (conf>=CONF) kırmızı, harfle numaralı. Yalnızca uyuşmazlık olan görüntüler çizilir.
Model kutuları etikete KOPYALANMAZ; görsel yalnızca insan/Claude incelemesi içindir.
Kullanım: python tools/review_test.py <labels.json> <images_dir> <weights> <out_dir>
Çıktı: <out>/<görüntü>.jpg (tam görüntü, 1600 px genişlik) + <out>/diff.json
"""
import json
import os
import pathlib
import string
import sys

from PIL import Image, ImageDraw, ImageFont
from ultralytics import YOLO

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import build_v2 as v2  # noqa: E402
from eval_unmasked import cover, iou  # noqa: E402

CONF = float(os.environ.get('CONF', '0.3'))


def main():
    lab, img_dir, weights, out = sys.argv[1:5]
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    d = json.loads(pathlib.Path(lab).read_text(encoding='utf-8'))
    m = YOLO(weights)
    try:
        font = ImageFont.truetype('arial.ttf', 15)
    except OSError:
        font = ImageFont.load_default()
    diff = {}
    for name, e in sorted(d.items()):
        if e['status'] not in ('done', 'pending'):
            continue
        im = Image.open(pathlib.Path(img_dir) / name).convert('RGB')
        r = m.predict(im, imgsz=960, conf=CONF, verbose=False)[0]
        pr = [(m.names[int(c)], [round(x) for x in b], round(float(s), 2)) for c, b, s in
              zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())]
        boxes = e['boxes']
        keep = [i for i, b in enumerate(boxes) if v2.kind(b) == 'keep' and not b['cls'].endswith('_row')]
        ign = [b['xyxy'] for i, b in enumerate(boxes) if i not in keep]
        used, um_p = set(), []
        for pc, pb, ps in sorted(pr, key=lambda t: -t[2]):
            best, bi = 0, None
            for i in keep:
                if i in used or boxes[i]['cls'] != pc:
                    continue
                v = iou(pb, boxes[i]['xyxy'])
                if v > best:
                    best, bi = v, i
            if best >= 0.5:
                used.add(bi)
            elif not any(cover(pb, g) >= 0.5 for g in ign):
                um_p.append((pc, pb, ps))
        um_g = [i for i in keep if i not in used]
        if not um_g and not um_p and not os.environ.get('ALL'):
            continue
        diff[name] = {'gt': {str(i + 1): [boxes[i]['cls'], boxes[i]['xyxy']] for i in um_g},
                      'pred': {string.ascii_uppercase[k % 26] + str(k // 26 or ''): [c, b, s] for k, (c, b, s) in enumerate(um_p)}}
        W, H = im.size
        sc = 1600 / W
        im = im.resize((1600, int(H * sc)), Image.Resampling.LANCZOS)
        dr = ImageDraw.Draw(im)
        S = lambda b: [v * sc for v in b]
        for i, b in enumerate(boxes):
            col = (0, 255, 0) if v2.kind(b) == 'keep' else (150, 150, 150)
            dr.rectangle(S(b['xyxy']), outline=col, width=3 if i in um_g else 1)
            if i in um_g or v2.kind(b) == 'keep':
                dr.text((b['xyxy'][0] * sc + 2, b['xyxy'][1] * sc + 1), f'{i + 1}:{b["cls"][:6]}', fill=col, font=font,
                        stroke_width=2, stroke_fill='black')
        for k, (tag, (c, b, s)) in enumerate(diff[name]['pred'].items()):
            dr.rectangle(S(b), outline=(255, 40, 40), width=2)
            dr.text((b[0] * sc + 2, b[3] * sc - 16), f'{tag}:{c[:6]} {s}', fill=(255, 220, 0), font=font, stroke_width=2,
                    stroke_fill='black')
        im.save(out / f'{pathlib.Path(name).stem}.jpg', quality=88)
    (out / 'diff.json').write_text(json.dumps(diff, ensure_ascii=False, indent=1), encoding='utf-8')
    print(len(diff), 'uyuşmazlıklı görüntü;', sum(len(v['gt']) for v in diff.values()), 'eşleşmeyen etiket,',
          sum(len(v['pred']) for v in diff.values()), 'eşleşmeyen tahmin')


if __name__ == '__main__':
    main()
