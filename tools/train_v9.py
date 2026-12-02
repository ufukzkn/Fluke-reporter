"""9. tur: veri = train-v1..v5 (belirsiz kutu ve priz düzeltmeleri dahil), data/yolo/ours_v9.

  A_v9_ft   : A_v6 ağırlığından ince ayar (lr0 0.002, en çok 60 epok / 1,5 saat)
  A_v9      : A_pretrain_v2den sıfırdan, A_v7 tarifi (en çok 2 saat)
Değerlendirme: düzeltilmiş test etiketleri (EVAL_TAG _fixed2). Günlük: models/train_v9.log, son satır 'bitti'.
Önce A_v8'in bitmesini bekler (en çok 5 saat). Kullanım: python tools/train_v9.py
"""
import os
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOG = ROOT / 'models/train_v9.log'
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
                    {'TEST_LABELS': 'split_labels.json', 'EVAL_TAG': '_fixed3'})
    log(f'{name} maskesiz (düzeltilmiş test, {imgsz}px): ' + (out.splitlines() or ['?'])[-1])


def train(name, imgsz, batch, hours, base='A_pretrain_v2', **kw):
    from ultralytics import YOLO
    log(f'{name} eğitimi başlıyor ({imgsz}px)')
    try:
        YOLO(str(RUNS / base / 'weights/best.pt')).train(
            data=str(ROOT / 'data/yolo/ours_v9/data.yaml'), project=str(RUNS), name=name,
            **{'exist_ok': True, 'imgsz': imgsz, 'batch': batch, 'epochs': 150, 'patience': 40, 'workers': 4, 'cache': 'ram',
               'cos_lr': True, 'close_mosaic': 0, 'degrees': 5, 'fliplr': 0.5, 'hsv_v': 0.6, 'time': hours, 'seed': 20261203, **kw})
    except Exception as e:  # noqa: BLE001
        log(f'HATA eğitim {name}: {e!r}'); return False
    return True


def main():
    import ctypes
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    log('A_v9 planlandı; A_v8 bekleniyor')
    t0 = time.time()
    while time.time() - t0 < 5 * 3600:
        f = ROOT / 'models/train_v8.log'
        if f.exists() and 'bitti' in f.read_text(encoding='utf-8'):
            break
        time.sleep(60)
    log('A_v9 başladı (röle satırları aralığa oturtulmuş veri)')
    code, out = run(['tools/build_v5.py'], {'DATA_OUT': 'data/yolo/ours_v9', 'WITH_V5': '1'})
    log(f'veri kuruldu (kod {code}): ' + ' | '.join(out.splitlines()[:1]))
    if code:
        log('HATA veri kurulamadı:\n' + out[-2000:]); return
    evaluate('A_v6_train', 960)
    if train('A_v9_ft', 960, 8, 1.5, base='A_v6_train', lr0=0.002, warmup_epochs=1, epochs=60, patience=25):
        evaluate('A_v9_ft', 960)
    if train('A_v9', 960, 8, 2.0, seed=20261203):
        evaluate('A_v9', 960)
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
    log('bitti')


if __name__ == '__main__':
    main()
