"""Etiket dosyasındaki bir görüntünün kutularını numaralı çizer (1600 px genişlik).
Kullanım: python tools/render_labels.py <labels.json> <images_dir> <görüntü öneki> <out.jpg>"""
import json
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

lab, img_dir, prefix, out = sys.argv[1:5]
d = json.loads(pathlib.Path(lab).read_text(encoding='utf-8'))
name = next(k for k in d if k.startswith(prefix))
im = Image.open(pathlib.Path(img_dir) / name).convert('RGB')
W, H = im.size
sc = 1600 / W
im = im.resize((1600, int(H * sc)), Image.Resampling.LANCZOS)
dr = ImageDraw.Draw(im)
f = ImageFont.truetype('arial.ttf', 15)
for i, b in enumerate(d[name]['boxes'], 1):
    q = [v * sc for v in b['xyxy']]
    col = (150, 150, 150) if b.get('uncertain') or b.get('group') else (0, 255, 0)
    dr.rectangle(q, outline=col, width=2)
    dr.text((q[0] + 2, q[1] + 1), f'{i}:{b["cls"][:7]} {b.get("note", "")[6:10]}', fill=(255, 255, 0), font=f,
            stroke_width=2, stroke_fill='black')
im.save(out, quality=85)
print(name, W, H, len(d[name]['boxes']))
