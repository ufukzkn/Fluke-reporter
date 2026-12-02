"""Etiket ile modelin aynı yere (IoU>=0.6) farklı sınıf ve yüksek güvenle (>=conf) verdiği tahmin çakışmalarını listeler ve sayfaya döker.
Kullanım: python tools/class_conflicts.py <out_dir> <weights> <conf> <labels.json|images_dir> ..."""
import json, pathlib, sys
from PIL import Image, ImageDraw, ImageFont
from ultralytics import YOLO
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import build_v2 as v2  # noqa: E402
from eval_unmasked import iou  # noqa: E402
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True); m = YOLO(sys.argv[2]); mc = float(sys.argv[3])
items = []
for spec in sys.argv[4:]:
    lab, img = spec.split('|'); d = json.loads(pathlib.Path(lab).read_text(encoding='utf-8'))
    for n, e in sorted(d.items()):
        if e['status'] != 'done': continue
        keep = [(i, b) for i, b in enumerate(e['boxes'], 1) if v2.kind(b) == 'keep' and b['cls'] not in ('device_row', 'unknown')]
        if not keep: continue
        r = m.predict(str(pathlib.Path(img) / n), imgsz=960, conf=mc, verbose=False)[0]
        pr = [(m.names[int(c)], bb, float(s)) for c, bb, s in zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())]
        for i, b in keep:
            same = max((iou(b['xyxy'], pb) for pc, pb, s in pr if pc == b['cls']), default=0)
            if same >= 0.5: continue
            best = max(((iou(b['xyxy'], pb), pc, s) for pc, pb, s in pr if pc != b['cls'] and pc != 'device_row'), default=(0, None, 0))
            if best[0] >= 0.6:
                items.append({'id': len(items) + 1, 'src': lab, 'img': img, 'name': n, 'box_idx': i, 'cls': b['cls'], 'xyxy': b['xyxy'], 'pred': best[1], 'score': round(best[2], 2)})
f = ImageFont.truetype('arial.ttf', 14); T, C = 240, 6
for s0 in range(0, len(items), 24):
    sh = Image.new('RGB', (T * C, T * 4)); dr = ImageDraw.Draw(sh)
    for k, it in enumerate(items[s0:s0 + 24]):
        im = Image.open(pathlib.Path(it['img']) / it['name']).convert('RGB'); x0, y0, x1, y1 = it['xyxy']; p = int(0.3 * max(x1 - x0, y1 - y0)) + 8
        cx0, cy0 = max(0, x0 - p), max(0, y0 - p); c = im.crop((cx0, cy0, min(im.width, x1 + p), min(im.height, y1 + p)))
        r = min((T - 4) / c.width, (T - 36) / c.height); c = c.resize((max(1, int(c.width * r)), max(1, int(c.height * r))))
        ox, oy = (k % C) * T, (k // C) * T; sh.paste(c, (ox + 2, oy + 34))
        dr.rectangle([(x0 - cx0) * r + ox + 2, (y0 - cy0) * r + oy + 34, (x1 - cx0) * r + ox + 2, (y1 - cy0) * r + oy + 34], outline=(0, 255, 0), width=2)
        dr.text((ox + 3, oy + 1), f"{it['id']} E:{it['cls'][:9]}", fill=(0, 255, 0), font=f)
        dr.text((ox + 3, oy + 17), f"M:{it['pred'][:9]} {it['score']}", fill=(255, 120, 120), font=f)
    sh.save(out / f'c_{s0 // 24 + 1:02d}.jpg', quality=82)
(out / 'index.json').write_text(json.dumps(items, ensure_ascii=False), encoding='utf-8')
import collections
print(len(items), 'çakışma;', collections.Counter((it['cls'], it['pred']) for it in items).most_common(12))
