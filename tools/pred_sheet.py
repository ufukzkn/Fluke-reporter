"""review_test.py diff.json'larındaki yüksek güvenli eşleşmeyen tahminleri numaralı kesit sayfalarına döker.
Kırmızı = tahmin, yeşil = mevcut etiketler. Karar için: apply_preds.py.
Kullanım: python tools/pred_sheet.py <out_dir> <min_conf> <diff.json:labels.json:images_dir> ..."""
import json, pathlib, sys
from PIL import Image, ImageDraw, ImageFont
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True); mc = float(sys.argv[2])
items = []
for spec in sys.argv[3:]:
    df, lab, img = spec.split('|')
    d = json.loads(pathlib.Path(df).read_text(encoding='utf-8'))
    for n, e in sorted(d.items()):
        for k, (c, b, s) in e['pred'].items():
            if s >= mc:
                items.append({'id': len(items) + 1, 'src': lab, 'img': img, 'name': n, 'cls': c, 'xyxy': b, 'score': s})
f = ImageFont.truetype('arial.ttf', 15); T, C = 300, 5
labs = {}
for s0 in range(0, len(items), 20):
    sh = Image.new('RGB', (T * C, T * 4)); dr = ImageDraw.Draw(sh)
    for k, it in enumerate(items[s0:s0 + 20]):
        im = Image.open(pathlib.Path(it['img']) / it['name']).convert('RGB')
        lab = labs.setdefault(it['src'], json.loads(pathlib.Path(it['src']).read_text(encoding='utf-8')))[it['name']]['boxes']
        x0, y0, x1, y1 = it['xyxy']; p = int(0.6 * max(x1 - x0, y1 - y0)) + 10
        cx0, cy0, cx1, cy1 = max(0, x0 - p), max(0, y0 - p), min(im.width, x1 + p), min(im.height, y1 + p)
        c = im.crop((cx0, cy0, cx1, cy1)); r = min((T - 4) / c.width, (T - 22) / c.height); c = c.resize((int(c.width * r), int(c.height * r)))
        ox, oy = (k % C) * T, (k // C) * T; sh.paste(c, (ox + 2, oy + 20))
        q = lambda bb: [(bb[0] - cx0) * r + ox + 2, (bb[1] - cy0) * r + oy + 20, (bb[2] - cx0) * r + ox + 2, (bb[3] - cy0) * r + oy + 20]
        for b in lab:
            bb = b['xyxy']
            if bb[2] > cx0 and bb[0] < cx1 and bb[3] > cy0 and bb[1] < cy1:
                g = (120, 120, 120) if b.get('uncertain') or b.get('group') else (0, 220, 0)
                dr.rectangle(q(bb), outline=g, width=1)
        dr.rectangle(q(it['xyxy']), outline=(255, 40, 40), width=2)
        dr.text((ox + 3, oy + 1), f"{it['id']}:{it['cls'][:8]} {it['score']}", fill=(255, 255, 0), font=f)
    sh.save(out / f'p_{s0 // 20 + 1:02d}.jpg', quality=82)
(out / 'index.json').write_text(json.dumps(items, ensure_ascii=False), encoding='utf-8')
print(len(items), 'tahmin,', (len(items) + 19) // 20, 'sayfa')
