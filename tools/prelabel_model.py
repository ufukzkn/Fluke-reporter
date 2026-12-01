"""Eğitilmiş modelle ön-etiket üretir ve kontrol görselleri çizer.

Çıktı: <out>/model_labels.json (claude_labels biçiminde, status='pending') ve
<review>/<görüntü> (numaralı kutular + 80 px ızgara). Claude bu görsellere bakıp
lab_patch.py ile düzeltir; onaylanınca status='done' yapılır.
Kullanım: python tools/prelabel_model.py <weights> <images_dir> <out_json> <review_dir> [conf]
"""

import json
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont
from ultralytics import YOLO

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from label_helper import draw_grid  # noqa: E402


def main():
    weights, img_dir, out_json, review = sys.argv[1:5]
    conf = float(sys.argv[5]) if len(sys.argv) > 5 else 0.3
    review = pathlib.Path(review)
    review.mkdir(parents=True, exist_ok=True)
    model = YOLO(weights)
    names = model.names
    try:
        font = ImageFont.truetype('arial.ttf', 15)
    except OSError:
        font = ImageFont.load_default()
    out = {}
    for p in sorted(pathlib.Path(img_dir).glob('*.jpg')):
        r = model.predict(str(p), imgsz=960, conf=conf, agnostic_nms=True, verbose=False)[0]
        boxes = []
        for c, b, s in sorted(zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist()),
                              key=lambda t: (round(t[1][1] / 80), t[1][0])):
            boxes.append({'cls': names[int(c)], 'xyxy': [round(v) for v in b],
                          'conf': 'high' if s >= 0.6 else 'low', 'note': f'model {s:.2f}'})
        out[p.name] = {'status': 'pending', 'note': 'Model ön-etiketi; Claude kontrolü bekliyor', 'boxes': boxes}
        im = draw_grid(Image.open(p).convert('RGB'), 80)
        d = ImageDraw.Draw(im)
        for i, b in enumerate(boxes, 1):
            col = (255, 60, 60) if b['conf'] == 'low' else (60, 255, 60)
            d.rectangle(b['xyxy'], outline=col, width=2)
            d.text((b['xyxy'][0] + 2, b['xyxy'][1] + 1), f"{i}:{b['cls']}", fill=(255, 255, 0), font=font,
                   stroke_width=2, stroke_fill='black')
        im.save(review / p.name, quality=82)
    lines = [f' {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}' for k, v in sorted(out.items())]
    pathlib.Path(out_json).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(out_json).write_text('{\n' + ',\n'.join(lines) + '\n}\n', encoding='utf-8')
    print(len(out), 'görüntü;', sum(len(v['boxes']) for v in out.values()), 'kutu')


if __name__ == '__main__':
    main()
