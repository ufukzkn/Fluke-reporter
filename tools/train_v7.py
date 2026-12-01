"""7. tur: düzeltilmiş test etiketleri + train-v5 (82 yeni etiketli görüntü) ile iki eğitim, art arda.

Akış: veriyi kurar (data/yolo/ours_v7 = train-v1..v4 split_labels + train-v5 claude_labels) →
  A_v7_train      : A_pretrain_v2'den 960 px (A_v6 tarifi, en çok 2,5 saat)
  A_v7_1280_train : A_pretrain_v2'den 1280 px, batch 4 (küçük röle/otomat için, en çok 3 saat)
Her eğitimden sonra düzeltilmiş test etiketleriyle (test-v1 split_labels.json) maskesiz değerlendirme;
karşılaştırma için A_v6 da aynı etiketlerle değerlendirilir. Her adım models/train_v7.log'a yazılır; son satır 'bitti'.
Kullanım: python tools/train_v7.py
"""
import os
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOG = ROOT / 'models/train_v7.log'
PY = sys.executable
RUNS = ROOT / 'models/runs'


def log(m):
    line = time.strftime('%Y-%m-%d %H:%M:%S ') + m
    print(line, flush=True)
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def run(args, env=None):
    r = subprocess.run([PY, '-X', 'utf8', *args], cwd=ROOT, capture_output=True, text=True, encoding='utf-8',
                       env={**os.environ, **(env or {})})
    return r.returncode, (r.stdout + r.stderr).strip()


def evaluate(name, imgsz):
    w = RUNS / name / 'weights/best.pt'
    if not w.exists():
        log(f'HATA {name}: ağırlık yok'); return
    code, out = run(['tools/eval_unmasked.py', str(w), str(imgsz), '0.25'],
                    {'TEST_LABELS': 'split_labels.json', 'EVAL_TAG': '_fixed'})
    log(f'{name} maskesiz (düzeltilmiş test, {imgsz}px): ' + (out.splitlines() or ['?'])[-1])


def train(name, imgsz, batch, hours):
    from ultralytics import YOLO
    log(f'{name} eğitimi başlıyor ({imgsz}px)')
    try:
        YOLO(str(RUNS / 'A_pretrain_v2/weights/best.pt')).train(
            data=str(ROOT / 'data/yolo/ours_v7/data.yaml'), project=str(RUNS), name=name,
            exist_ok=True, imgsz=imgsz, batch=batch, epochs=150, patience=40, workers=4, cache='ram', cos_lr=True,
            close_mosaic=0, degrees=5, fliplr=0.5, hsv_v=0.6, seed=20261203, time=hours)
    except Exception as e:  # noqa: BLE001
        log(f'HATA eğitim {name}: {e!r}'); return False
    return True


def main():
    import ctypes
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    log('A_v7 başladı')
    code, out = run(['tools/build_v5.py'], {'DATA_OUT': 'data/yolo/ours_v7', 'WITH_V5': '1'})
    log(f'veri kuruldu (kod {code}): ' + ' | '.join(out.splitlines()[:1]))
    if code:
        log('HATA veri kurulamadı:\n' + out[-2000:]); return
    evaluate('A_v6_train', 960)
    if train('A_v7_train', 960, 8, 2.5):
        evaluate('A_v7_train', 960)
    if train('A_v7_1280_train', 1280, 4, 3.0):
        evaluate('A_v7_1280_train', 1280)
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
    log('bitti')


if __name__ == '__main__':
    main()
