"""5. tur: A_v4 ile aynı tarif, tek fark etiketler (grup kutuları auto_split ile gerçek etikete çevrildi + device_row).

A/B karşılaştırması maskesiz test ile yapılır (tools/eval_unmasked.py). Claude oturumundan bağımsız çalışır.
Kullanım: python tools/train_v5.py   Log: models/train_v5.log
"""
import json
import pathlib
import subprocess
import sys
import time

from ultralytics import YOLO

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNS = ROOT / 'models/runs'
DATA = str(ROOT / 'data/yolo/ours_v5/data.yaml')
START = RUNS / 'A_pretrain_v2/weights/best.pt'
FT = dict(imgsz=960, batch=8, epochs=150, patience=40, workers=4, cache='ram', cos_lr=True, close_mosaic=0,
          degrees=5, fliplr=0.5, hsv_v=0.6, seed=20261201, time=2.0)


def log(m):
    line = time.strftime('%H:%M:%S ') + m
    print(line, flush=True)
    with open(ROOT / 'models/train_v5.log', 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def main():
    import ctypes
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # eğitim boyunca uyku yok
    log('A_v5 başlıyor')
    YOLO(START).train(data=DATA, project=str(RUNS), name='A_v5_train', exist_ok=True, **FT)
    w = RUNS / 'A_v5_train/weights/best.pt'
    r = subprocess.run([sys.executable, '-X', 'utf8', str(ROOT / 'tools/eval_unmasked.py'), str(w), '960', '0.25'],
                       cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    log('A_v5 maskesiz: ' + (r.stdout.strip().splitlines() or ['?'])[-1])
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
    log('bitti')


if __name__ == '__main__':
    main()
