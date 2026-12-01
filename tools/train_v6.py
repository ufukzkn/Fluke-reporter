"""6. tur: elle tek tek bölünmüş eğitim satırları (row_dec.py kararları) ile yeniden kurulan veri + A_v5 tarifi.

Akış: A_v5 bitene kadar bekler (models/train_v5.log içinde 'bitti', en çok 4 saat) → veriyi kurar
(data/yolo/ours_v6, etiketler o anki split_labels.json) → A_pretrain_v2'den 960 px eğitim (en çok 2,5 saat) →
iki test etiketiyle maskesiz değerlendirme. Her adım models/train_v6.log'a yazılır; son satır 'bitti' olmalı.
Kullanım: python tools/train_v6.py
"""
import os
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOG = ROOT / 'models/train_v6.log'
PY = sys.executable


def log(m):
    line = time.strftime('%Y-%m-%d %H:%M:%S ') + m
    print(line, flush=True)
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def run(args, env=None):
    r = subprocess.run([PY, '-X', 'utf8', *args], cwd=ROOT, capture_output=True, text=True, encoding='utf-8',
                       env={**os.environ, **(env or {})})
    return r.returncode, (r.stdout + r.stderr).strip()


def main():
    import ctypes
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    log('A_v6 planlandı; A_v5 bekleniyor')
    t0 = time.time()
    v5 = ROOT / 'models/train_v5.log'
    while time.time() - t0 < 4 * 3600:
        if v5.exists() and 'bitti' in v5.read_text(encoding='utf-8'):
            break
        time.sleep(60)
    else:
        log('UYARI: A_v5 4 saatte bitmedi, yine de devam')
    code, out = run(['tools/build_v5.py'], {'DATA_OUT': 'data/yolo/ours_v6'})
    log(f'veri kuruldu (kod {code}): ' + ' | '.join(out.splitlines()[:1]))
    if code:
        log('HATA veri kurulamadı:\n' + out[-2000:]); return
    from ultralytics import YOLO
    log('A_v6 eğitimi başlıyor')
    try:
        YOLO(str(ROOT / 'models/runs/A_pretrain_v2/weights/best.pt')).train(
            data=str(ROOT / 'data/yolo/ours_v6/data.yaml'), project=str(ROOT / 'models/runs'), name='A_v6_train',
            exist_ok=True, imgsz=960, batch=8, epochs=150, patience=40, workers=4, cache='ram', cos_lr=True,
            close_mosaic=0, degrees=5, fliplr=0.5, hsv_v=0.6, seed=20261202, time=2.5)
    except Exception as e:  # noqa: BLE001
        log(f'HATA eğitim: {e!r}'); return
    w = str(ROOT / 'models/runs/A_v6_train/weights/best.pt')
    for lab in ('claude_labels.json', 'split_labels.json'):
        code, out = run(['tools/eval_unmasked.py', w, '960', '0.25'], {'TEST_LABELS': lab})
        log(f'A_v6 maskesiz [{lab}]: ' + (out.splitlines() or ['?'])[-1])
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
    log('bitti')


if __name__ == '__main__':
    main()
