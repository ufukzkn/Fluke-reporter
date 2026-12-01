"""İki modeli eğitir ve test setinde karşılaştırır.

B: COCO ağırlıklı YOLO11s → sadece bizim veri
A: COCO → açık setlerle ön-eğitim → bizim veriyle ince ayar

Çıktılar: models/runs/<ad>/ ; özet: models/runs/summary.json
Kullanım (.venv-ml ile, repo kökünden):  python tools/train.py [B] [A]
"""

import json
import os
import pathlib
import sys
import time

from ultralytics import YOLO

RUNS = pathlib.Path('models/runs').resolve()

TAG = os.environ.get('ROUND', '')  # '' = 1. tur, '_v2' = 2. tur
OURS = f'data/yolo/ours{TAG}/data.yaml'
PUBLIC = f'data/yolo/public{TAG}/data.yaml'
BASE = str(pathlib.Path(os.environ.get('BASE', 'models/yolo11s.pt')).resolve())
# cache='ram': küçük setimiz (~1 GB) RAM'de çözülmüş tutulur; sonuç istatistiksel olarak aynıdır.
FT = dict(imgsz=960, epochs=150, patience=40, batch=8, workers=6, cache='ram', cos_lr=True, close_mosaic=15,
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
        YOLO(BASE).train(data=OURS, project=str(RUNS), name=f'B_ours{TAG}', exist_ok=True, **FT)
        summary[f'B{TAG}'] = evaluate(RUNS / f'B_ours{TAG}/weights/best.pt', f'B{TAG}')
        summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=1))
        log(f"B test: {summary[f'B{TAG}']['mAP50']}")
    if 'A' in which:
        log('A1: açık setlerle ön-eğitim')
        YOLO(BASE).train(data=PUBLIC, project=str(RUNS), name=f'A_pretrain{TAG}', exist_ok=True,
                         imgsz=640, epochs=50, batch=16, workers=6, cache='ram', patience=15, seed=20261201)
        # cache='disk': 6.000 görüntü RAM'e sığmayabilir; çözülmüş .npy diske yazılır (deterministik)
        log('A2: bizim veriyle ince ayar')
        YOLO(RUNS / f'A_pretrain{TAG}/weights/best.pt').train(data=OURS, project=str(RUNS), name=f'A_finetune{TAG}', exist_ok=True, **FT)
        summary[f'A{TAG}'] = evaluate(RUNS / f'A_finetune{TAG}/weights/best.pt', f'A{TAG}')
        summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=1))
        log(f"A test: {summary[f'A{TAG}']['mAP50']}")
    log('bitti')


if __name__ == '__main__':
    main()
