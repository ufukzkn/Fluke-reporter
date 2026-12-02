"""Belirsiz (uncertain) tekil kutuları numaralı kesit sayfalarına döker (gözle sınıf kararı için).
Kullanım: python tools/uncertain_sheet.py <out_dir>   → sheet_XX.jpg + index.json [{id,src,name,box_idx,cls,xyxy}]"""
import json, os, pathlib, sys
CLS = os.environ.get('CLS')  # verilirse: bu sınıfın kesin (belirsiz olmayan) kutuları
from PIL import Image, ImageDraw, ImageFont
SRC = [(f'labels/train-v{i}/split_labels.json', f'prelabels/train-v{i}/images') for i in (1, 2, 3, 4)] + \
      [('labels/train-v5/claude_labels.json', 'prelabels/train-v5/images'), ('labels/train-v6/claude_labels.json', 'prelabels/train-v6/images')]
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
items = []
for lab, img in SRC:
    d = json.loads(pathlib.Path(lab).read_text(encoding='utf-8'))
    for n, e in sorted(d.items()):
        if e['status'] != 'done':
            continue
        for i, b in enumerate(e['boxes'], 1):
            if (b['cls'] == CLS and not b.get('uncertain') and not b.get('group')) if CLS else (b.get('uncertain') and b['cls'] not in ('unknown', 'device_row')):
                x0, y0, x1, y1 = b['xyxy']
                if (x1 - x0) * (y1 - y0) < 15 * 15:
                    continue
                items.append({'id': len(items) + 1, 'src': lab, 'img': img, 'name': n, 'box_idx': i, 'cls': b['cls'], 'xyxy': b['xyxy']})
f = ImageFont.truetype('arial.ttf', 16)
T, C = 240, 6
for s in range(0, len(items), 24):
    sheet = Image.new('RGB', (T * C, T * 4), 'black'); dr = ImageDraw.Draw(sheet)
    for k, it in enumerate(items[s:s + 24]):
        im = Image.open(pathlib.Path(it['img']) / it['name']).convert('RGB')
        x0, y0, x1, y1 = it['xyxy']; p = int(0.25 * max(x1 - x0, y1 - y0)) + 6
        c = im.crop((max(0, x0 - p), max(0, y0 - p), min(im.width, x1 + p), min(im.height, y1 + p)))
        r = min((T - 4) / c.width, (T - 24) / c.height); c = c.resize((max(1, int(c.width * r)), max(1, int(c.height * r))))
        ox, oy = (k % C) * T, (k // C) * T
        sheet.paste(c, (ox + 2, oy + 22))
        bx = [(x0 - max(0, x0 - p)) * r + ox + 2, (y0 - max(0, y0 - p)) * r + oy + 22, (x1 - max(0, x0 - p)) * r + ox + 2, (y1 - max(0, y0 - p)) * r + oy + 22]
        dr.rectangle(bx, outline=(0, 255, 0), width=2)
        dr.text((ox + 3, oy + 2), f"{it['id']}:{it['cls'][:9]}", fill=(255, 255, 0), font=f)
    sheet.save(out / f'sheet_{s // 24 + 1:02d}.jpg', quality=82)
(out / 'index.json').write_text(json.dumps(items, ensure_ascii=False, indent=0), encoding='utf-8')
print(len(items), 'kutu,', (len(items) + 23) // 24, 'sayfa')
