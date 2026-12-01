"""İki modeli eğitir ve test setinde karşılaştırır.

B: COCO ağırlıklı YOLO11s → sadece bizim veri
A: COCO → açık setlerle ön-eğitim → bizim veriyle ince ayar

Çıktılar: models/runs/<ad>/ ; özet: models/runs/summary.json
Kullanım (.venv-ml ile, repo kökünden):  python tools/train.py [B] [A]
"""

import json
import pathlib
import sys
import time

from ultralytics import YOLO

RUNS = pathlib.Path('models/runs').resolve()
OURS = 'data/yolo/ours/data.yaml'
PUBLIC = 'data/yolo/public/data.yaml'
BASE = str(pathlib.Path('models/yolo11s.pt').resolve())
FT = dict(imgsz=960, epochs=150, patience=40, batch=8, workers=2, cos_lr=True, close_mosaic=15,
          degrees=5, fliplr=0.5, hsv_v=0.5, seed=20261201)


def log(msg):
    print(time.strftime('%H:%M:%S'), msg, flush=True)


def evaluate(weights, name):
    m = YOLO(weights)
    r = m.val(data=OURS, split='test', imgsz=960, batch=8, project=str(RUNS), name=f'{name}_test', exist_ok=True, plots=True)
    per_class = {m.names[c]: round(float(r.box.maps[c]), 3) for c in r.box.ap_class_index}
    return {'mAP50': round(float(r.box.map50), 3), 'mAP50_95': round(float(r.box.map), 3),
            'precision': round(float(r.box.mp), 3), 'recall': round(float(r.box.mr), 3), 'per_class_mAP50_95': per_class}


def main():
    which = sys.argv[1:] or ['B', 'A']
    summary_path = RUNS / 'summary.json'
    summary = json.loads(summary_path.read_text()) if summary_path.exists() else {}
    if 'B' in which:
        log('B: sadece bizim veri')
        YOLO(BASE).train(data=OURS, project=str(RUNS), name='B_ours', exist_ok=True, **FT)
        summary['B'] = evaluate(RUNS / 'B_ours/weights/best.pt', 'B')
        summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=1))
        log(f"B test: {summary['B']['mAP50']}")
    if 'A' in which:
        log('A1: açık setlerle ön-eğitim')
        YOLO(BASE).train(data=PUBLIC, project=str(RUNS), name='A_pretrain', exist_ok=True,
                         imgsz=640, epochs=25, batch=16, workers=2, patience=10, seed=20261201)
        log('A2: bizim veriyle ince ayar')
        YOLO(RUNS / 'A_pretrain/weights/best.pt').train(data=OURS, project=str(RUNS), name='A_finetune', exist_ok=True, **FT)
        summary['A'] = evaluate(RUNS / 'A_finetune/weights/best.pt', 'A')
        summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=1))
        log(f"A test: {summary['A']['mAP50']}")
    log('bitti')


if __name__ == '__main__':
    main()
