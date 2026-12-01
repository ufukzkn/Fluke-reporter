"""Görüntüden ızgaralı yakın kesit (orijinal piksel koordinatlı) — elle kutu koordinatı okumak için.
Kullanım: python tools/grid_crop.py <image> x0,y0,x1,y1 <out.jpg> [step] [labels.json]
labels.json verilirse o görüntünün kutuları yeşil, numaralı çizilir."""
import json
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from label_helper import draw_grid  # noqa: E402

img, box, out = sys.argv[1], [int(v) for v in sys.argv[2].split(',')], sys.argv[3]
step = int(sys.argv[4]) if len(sys.argv) > 4 else 20
im = Image.open(img).convert('RGB')
x0, y0, x1, y1 = box
c = im.crop(box)
sc = min(1400 / (x1 - x0), 1000 / (y1 - y0))
c = c.resize((int((x1 - x0) * sc), int((y1 - y0) * sc)), Image.Resampling.LANCZOS)
draw_grid(c, step, (x0, y0), sc)
if len(sys.argv) > 5:
    d = json.loads(pathlib.Path(sys.argv[5]).read_text(encoding='utf-8'))[pathlib.Path(img).name]
    dr = ImageDraw.Draw(c)
    f = ImageFont.truetype('arial.ttf', 14)
    for i, b in enumerate(d['boxes'], 1):
        q = b['xyxy']
        r = [(q[0] - x0) * sc, (q[1] - y0) * sc, (q[2] - x0) * sc, (q[3] - y0) * sc]
        dr.rectangle(r, outline=(0, 255, 0), width=2)
        dr.text((r[0] + 2, r[1] + 2), f'{i}:{b["cls"][:6]}', fill=(0, 255, 0), font=f, stroke_width=2, stroke_fill='black')
c.save(out, quality=88)
