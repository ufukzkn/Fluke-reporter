"""Bekleyen (pending) görüntülerin ön-etiketlerini verilen modelin tahminleriyle yeniler.
Kullanım: python tools/prelabel_pending.py <labels.json> <images_dir> <weights> [conf]"""
import json
import pathlib
import sys

from ultralytics import YOLO

lab, img_dir, w = sys.argv[1:4]
conf = float(sys.argv[4]) if len(sys.argv) > 4 else 0.3
m = YOLO(w)
p = pathlib.Path(lab)
d = json.loads(p.read_text(encoding='utf-8'))
n = 0
for name, e in d.items():
    if e['status'] != 'pending':
        continue
    r = m.predict(str(pathlib.Path(img_dir) / name), imgsz=960, conf=conf, verbose=False)[0]
    e['boxes'] = [{'cls': m.names[int(c)], 'xyxy': [round(v) for v in b], 'conf': 'low', 'note': f'model {s:.2f} (A_v6)'}
                  for c, b, s in zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())]
    e['boxes'].sort(key=lambda b: (b['xyxy'][1] // 80, b['xyxy'][0]))
    e['note'] = 'A_v6 ön-etiketi; Claude kontrolü bekliyor'
    n += 1
lines = [f' {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}' for k, v in sorted(d.items())]
p.write_text('{\n' + ',\n'.join(lines) + '\n}\n', encoding='utf-8')
print(n, 'görüntü yeniden ön-etiketlendi')
