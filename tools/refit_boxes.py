"""Seçili kutuları, modelin aynı sınıftan ve kutu içinde merkezli en güvenli tahminiyle yeniden çizer (kutu kuralı tutarlılığı).
stdin: {"refit": [id...], "uncertain": [id...], "delete": [id...]}; argv: index.json weights [out_preview.jpg]
Bulunamayan refit → uncertain. Önizleme: eski kutu kırmızı, yeni kutu yeşil."""
import json, pathlib, sys
from PIL import Image, ImageDraw, ImageFont
from ultralytics import YOLO
idx = {it['id']: it for it in json.loads(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8'))}
m = YOLO(sys.argv[2]); dec = json.loads(sys.stdin.read())
files, prev, cache = {}, [], {}
def box(it):
    d = files.setdefault(it['src'], json.loads(pathlib.Path(it['src']).read_text(encoding='utf-8')))
    b = d[it['name']]['boxes'][it['box_idx'] - 1]; assert b['xyxy'] == it['xyxy']; return b
for i in dec.get('refit', []):
    it = idx[i]; b = box(it); p = pathlib.Path(it['img']) / it['name']
    if p not in cache:
        r = m.predict(str(p), imgsz=960, conf=0.1, verbose=False)[0]
        cache[p] = [(m.names[int(c)], [round(v) for v in bb], float(s)) for c, bb, s in zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())]
    x0, y0, x1, y1 = b['xyxy']
    cand = [(s, bb) for c, bb, s in cache[p] if c == it['cls'] and x0 <= (bb[0] + bb[2]) / 2 <= x1 and y0 <= (bb[1] + bb[3]) / 2 <= y1]
    if cand:
        s, bb = max(cand)
        nb = [max(x0, bb[0]), max(y0, bb[1]), min(x1, bb[2]), min(y1, bb[3])]
        prev.append((it, b['xyxy'], nb)); b['xyxy'] = nb; b['note'] = b.get('note', '') + f' | kutu kuralı: priz gövdesi (model {s:.2f}), Claude'
    else:
        b['uncertain'] = True; prev.append((it, b['xyxy'], None))
for i in dec.get('uncertain', []):
    box(idx[i])['uncertain'] = True
dels = {}
for i in dec.get('delete', []):
    it = idx[i]; box(it); dels.setdefault((it['src'], it['name']), set()).add(it['box_idx'])
for (src, n), ks in dels.items():
    e = files[src][n]; e['boxes'] = [b for j, b in enumerate(e['boxes'], 1) if j not in ks]
for src, d in files.items():
    lines = [f' {json.dumps(a, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}' for a, v in sorted(d.items())]
    pathlib.Path(src).write_text('{\n' + ',\n'.join(lines) + '\n}\n', encoding='utf-8')
if len(sys.argv) > 3 and prev:
    T, C = 240, 6; rows = (len(prev) + C - 1) // C
    sh = Image.new('RGB', (T * C, T * rows)); dr = ImageDraw.Draw(sh); f = ImageFont.truetype('arial.ttf', 15)
    for k, (it, ob, nb) in enumerate(prev):
        im = Image.open(pathlib.Path(it['img']) / it['name']).convert('RGB'); x0, y0, x1, y1 = ob; pd = 20
        cx0, cy0 = max(0, x0 - pd), max(0, y0 - pd); c = im.crop((cx0, cy0, min(im.width, x1 + pd), min(im.height, y1 + pd)))
        r = min((T - 4) / c.width, (T - 22) / c.height); c = c.resize((int(c.width * r), int(c.height * r)))
        ox, oy = (k % C) * T, (k // C) * T; sh.paste(c, (ox + 2, oy + 20)); q = lambda bb: [(bb[0] - cx0) * r + ox + 2, (bb[1] - cy0) * r + oy + 20, (bb[2] - cx0) * r + ox + 2, (bb[3] - cy0) * r + oy + 20]
        dr.rectangle(q(ob), outline=(255, 0, 0), width=1)
        if nb: dr.rectangle(q(nb), outline=(0, 255, 0), width=2)
        dr.text((ox + 3, oy + 1), f"{it['id']}" + ('' if nb else ' YOK→gri'), fill=(255, 255, 0), font=f)
    sh.save(sys.argv[3], quality=85)
print(len(prev), 'yeniden çizildi;', sum(1 for p in prev if p[2] is None), 'bulunamadı')
