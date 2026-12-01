"""Grup kutularını yakın kesitte incelemek için görsel üretir.

Her grup kutusu için: orijinal görüntüden kenar payıyla kesit, ~1100 px genişliğe büyütülmüş,
20 px'lik koordinat ızgarası (orijinal piksel cinsinden) ve modelin bu bölgedeki tekil
önerileri (numaralı, kırmızı). Grup kutusu yeşil kesikli çizgiyle.
Çıktı: <out>/<görüntü>__g<idx>.jpg ve <out>/proposals.json
  {"<görüntü>": {"<grup idx>": [{"cls","xyxy","score"}...]}}
Kullanım: python tools/group_crops.py <labels.json> <images_dir> <weights> <out_dir> [imgsz]
"""
import json
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont
from ultralytics import YOLO

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from label_helper import draw_grid  # noqa: E402


def main():
    lab, img_dir, weights, out = sys.argv[1:5]
    imgsz = int(sys.argv[5]) if len(sys.argv) > 5 else 1280
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    d = json.loads(pathlib.Path(lab).read_text(encoding='utf-8'))
    model = YOLO(weights)
    names = model.names
    try:
        font = ImageFont.truetype('arial.ttf', 16)
    except OSError:
        font = ImageFont.load_default()
    props = {}
    n = 0
    for name, e in sorted(d.items()):
        if e['status'] != 'done':
            continue
        groups = [(i, b) for i, b in enumerate(e['boxes'], 1) if b.get('group') or b['cls'] == 'device_row']
        if not groups:
            continue
        im = Image.open(pathlib.Path(img_dir) / name).convert('RGB')
        W, H = im.size
        r = model.predict(im, imgsz=imgsz, conf=0.15, agnostic_nms=True, verbose=False)[0]
        preds = [(names[int(c)], [round(v) for v in b], round(float(s), 2)) for c, b, s in
                 zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())]
        props[name] = {}
        for gi, g in groups:
            x0, y0, x1, y1 = g['xyxy']
            pad = max(20, int(0.15 * max(x1 - x0, y1 - y0)))
            cx0, cy0, cx1, cy1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad)
            inside = [p for p in preds if (p[1][0] + p[1][2]) / 2 >= x0 and (p[1][0] + p[1][2]) / 2 <= x1
                      and (p[1][1] + p[1][3]) / 2 >= y0 and (p[1][1] + p[1][3]) / 2 <= y1]
            inside.sort(key=lambda p: (p[1][0], p[1][1]))
            props[name][str(gi)] = [{'cls': c, 'xyxy': b, 'score': s} for c, b, s in inside]
            crop = im.crop((cx0, cy0, cx1, cy1))
            scale = int(__import__('os').environ.get('CROP_W', '1100')) / max(1, cx1 - cx0)
            if (cy1 - cy0) * scale > int(__import__('os').environ.get('CROP_H', '900')):
                scale = int(__import__('os').environ.get('CROP_H', '900')) / (cy1 - cy0)
            crop = crop.resize((int((cx1 - cx0) * scale), int((cy1 - cy0) * scale)), Image.Resampling.LANCZOS)
            step = 20 if (cx1 - cx0) < 400 else 40
            draw_grid(crop, step, (cx0, cy0), scale)
            dr = ImageDraw.Draw(crop)
            gx = [(x0 - cx0) * scale, (y0 - cy0) * scale, (x1 - cx0) * scale, (y1 - cy0) * scale]
            dr.rectangle(gx, outline=(0, 255, 0), width=2)
            for k, (c, b, s) in enumerate(inside, 1):
                bb = [(b[0] - cx0) * scale, (b[1] - cy0) * scale, (b[2] - cx0) * scale, (b[3] - cy0) * scale]
                dr.rectangle(bb, outline=(255, 50, 50), width=2)
                dr.text((bb[0] + 2, bb[3] - 18), f'{k}:{c} {s}', fill=(255, 255, 0), font=font, stroke_width=2,
                        stroke_fill='black')
            dr.text((4, 4), f'{name} grup#{gi} {g["cls"]} | {g["note"][:60]}', fill=(255, 255, 255), font=font,
                    stroke_width=2, stroke_fill='black')
            crop.save(out / f'{pathlib.Path(name).stem}__g{gi}.jpg', quality=85)
            n += 1
    (out / 'proposals.json').write_text(json.dumps(props, ensure_ascii=False, indent=1), encoding='utf-8')
    print(n, 'grup kesiti')


if __name__ == '__main__':
    main()
