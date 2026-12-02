"""10. tur: veri = train-v1..v7, test-v3 panoları yalıtılmış (data/yolo/ours_v10).

  A_v10 : A_pretrain_v2'den (A_v6'dan DEĞİL, o test-v3 panolarını gördü), A_v9 tarifi, en çok 2,5 saat.
Değerlendirme: test-v3 (EVAL_SET=v3, asıl ölçüm) ve eski test (v12, _fixed3). Günlük: models/train_v10.log, son satır 'bitti'.
Kullanım: python tools/train_v10.py
"""
import os
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOG = ROOT / 'models/train_v10.log'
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
    for es, tag in (('v3', ''), ('v12', '_fixed3')):
        code, out = run(['tools/eval_unmasked.py', str(w), str(imgsz), '0.25'],
                        {'TEST_LABELS': 'split_labels.json', 'EVAL_TAG': tag, 'EVAL_SET': es})
        log(f'{name} maskesiz ({es}, {imgsz}px): ' + (out.splitlines() or ['?'])[-1])


def train(name, imgsz, batch, hours, base='A_pretrain_v2', **kw):
    from ultralytics import YOLO
    log(f'{name} eğitimi başlıyor ({imgsz}px)')
    try:
        YOLO(str(RUNS / base / 'weights/best.pt')).train(
            data=str(ROOT / 'data/yolo/ours_v10/data.yaml'), project=str(RUNS), name=name,
            **{'exist_ok': True, 'imgsz': imgsz, 'batch': batch, 'epochs': 150, 'patience': 40, 'workers': 4, 'cache': 'ram',
               'cos_lr': True, 'close_mosaic': 0, 'degrees': 5, 'fliplr': 0.5, 'hsv_v': 0.6, 'time': hours, 'seed': 20261203, **kw})
    except Exception as e:  # noqa: BLE001
        log(f'HATA eğitim {name}: {e!r}'); return False
    return True


def main():
    import ctypes
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    log('A_v10 başladı (train-v1..v7, test-v3 yalıtılmış)')
    code, out = run(['tools/build_v5.py'], {'DATA_OUT': 'data/yolo/ours_v10', 'WITH_V5': '1'})
    log(f'veri kuruldu (kod {code}): ' + ' | '.join(out.splitlines()[:2]))
    if code:
        log('HATA veri kurulamadı: ' + out[-2000:]); return
    if train('A_v10', 960, 8, 2.5, seed=20261204):
        evaluate('A_v10', 960)
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
    log('bitti')


if __name__ == '__main__':
    main()
