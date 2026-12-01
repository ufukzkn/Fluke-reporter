"""3. tur: 2. turun açık-veri ön-eğitimli ağırlığından (A_pretrain_v2) başlayıp genişletilmiş veriyle ince ayar.
Karanlık çekimler için parlaklık augmentasyonu artırıldı (hsv_v 0.6).
Kullanım: python tools/train_v3.py
"""
import json, pathlib, time
from ultralytics import YOLO

RUNS = pathlib.Path('models/runs').resolve()
DATA = 'data/yolo/ours_v3/data.yaml'
START = RUNS / 'A_pretrain_v2/weights/best.pt'
FT = dict(imgsz=960, epochs=150, patience=40, batch=8, workers=6, cache='ram', cos_lr=True, close_mosaic=15,
          degrees=5, fliplr=0.5, hsv_v=0.6, seed=20261201)

def log(m): print(time.strftime('%H:%M:%S'), m, flush=True)


def main():
    log('A_v3: ince ayar başlıyor')
    YOLO(START).train(data=DATA, project=str(RUNS), name='A_finetune_v3', exist_ok=True, **FT)
    m = YOLO(RUNS / 'A_finetune_v3/weights/best.pt')
    r = m.val(data=DATA, split='test', imgsz=960, batch=8, project=str(RUNS), name='A_v3_test', exist_ok=True, plots=True)
    s = json.loads((RUNS / 'summary.json').read_text())
    s['A_v3'] = {'mAP50': round(float(r.box.map50), 3), 'mAP50_95': round(float(r.box.map), 3),
                 'precision': round(float(r.box.mp), 3), 'recall': round(float(r.box.mr), 3),
                 'per_class_mAP50_95': {m.names[c]: round(float(r.box.maps[c]), 3) for c in r.box.ap_class_index}}
    (RUNS / 'summary.json').write_text(json.dumps(s, ensure_ascii=False, indent=1))
    log(f"A_v3 test mAP50: {s['A_v3']['mAP50']}")


if __name__ == '__main__':
    main()
