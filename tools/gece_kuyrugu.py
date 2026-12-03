"""Gece kuyruğu (03.12.2026): A_v11b ve eşleştirici GPU denemesi bitince sırayla deney eğitimleri.

Aynı veri (data/yolo/ours_v12: train-v1..v2x, o anki etiketler) üzerinde:
  1. A_v12   : taban A_pretrain_v2 (açık veri ön-eğitimi), standart tarif — referans
  2. A_v12r  : aynı + nadir sınıf tekrar örnekleme (LVIS repeat-factor, t=0.10)
  3. B_v12   : taban yolo11s.pt (yalnız COCO) — açık veri ön-eğitimi hâlâ işe yarıyor mu?
  4-6. A_v12_f0..f2 : pano bazlı 3-katlı çapraz doğrulama (ölçüm gürültüsü / güven aralığı)
Her eğitim en çok 1,25 saat. Değerlendirme: test-v3 ve v12. Günlük: models/gece_kuyrugu.log, son satır 'bitti'.
"""
import collections
import math
import pathlib
import random
import time

import yaml

import train_v11b as t  # log/run/evaluate yardımcıları

ROOT = t.ROOT
t.LOG = ROOT / 'models/gece_kuyrugu.log'
FLAG = ROOT.parent / 'codex/eslestirici/gpu_bitti.flag'


def wait(cond, what, max_h):
    t0 = time.time()
    while not cond():
        if time.time() - t0 > max_h * 3600:
            t.log(f'{what} beklenirken süre doldu, devam'); return
        time.sleep(120)


def build(out, **env):
    code, o = t.run(['tools/build_v5.py'], {'DATA_OUT': out, 'WITH_V5': '1', **env})
    t.log(f'{out} kuruldu (kod {code}): ' + ' | '.join(o.splitlines()[:2]))
    return code == 0


def repeat_factor(root, thr=0.10):
    """LVIS repeat-factor: nadir sınıf içeren görüntüler eğitimde sqrt(thr/f) kat tekrar görülür."""
    labs = {p: {int(l.split()[0]) for l in p.read_text().splitlines() if l.strip()}
            for p in (root / 'train/labels').glob('*.txt')}
    n = len(labs); f = collections.Counter(c for s in labs.values() for c in s)
    rc = {c: max(1.0, math.sqrt(thr / (f[c] / n))) for c in f}
    rng = random.Random(0); lines = []
    for p, s in labs.items():
        r = max([rc[c] for c in s], default=1.0)
        k = int(r) + (rng.random() < r - int(r))
        img = (root / 'train/images' / (p.stem + '.jpg')).resolve()
        lines += [str(img)] * k
    (root / 'train_rfs.txt').write_text('\n'.join(lines), encoding='utf-8')
    y = yaml.safe_load(open(root / 'data.yaml', encoding='utf-8')); y['train'] = str((root / 'train_rfs.txt').resolve())
    yaml.safe_dump(y, open(root / 'data.yaml', 'w', encoding='utf-8'), allow_unicode=True, sort_keys=False)
    names = y['names']
    t.log(f'tekrar örnekleme: {n} → {len(lines)} görüntü; kat: ' +
          ', '.join(f'{names[c]} {rc[c]:.1f}' for c in sorted(rc, key=rc.get, reverse=True) if rc[c] > 1))


def train(name, data, base='A_pretrain_v2', base_path=None):
    from ultralytics import YOLO
    t.log(f'{name} eğitimi başlıyor ({data})')
    w = base_path or str(t.RUNS / base / 'weights/best.pt')
    try:
        YOLO(w).train(data=str(ROOT / data / 'data.yaml'), project=str(t.RUNS), name=name, exist_ok=True, imgsz=960,
                      batch=8, epochs=150, patience=40, workers=4, cache='ram', cos_lr=True, close_mosaic=0, degrees=5,
                      fliplr=0.5, hsv_v=0.6, time=1.25, seed=20261204)
    except Exception as e:  # noqa: BLE001
        t.log(f'HATA eğitim {name}: {e!r}'); return
    t.evaluate(name, 960)


def main():
    import ctypes
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    t.log('gece kuyruğu başladı; A_v11b bekleniyor')
    wait(lambda: 'bitti' in (ROOT / 'models/train_v11b.log').read_text(encoding='utf-8'), 'A_v11b', 4)
    t.log('eşleştirici GPU denemesi bekleniyor (en çok 3 saat)')
    wait(FLAG.exists, 'eşleştirici bayrağı', 3)
    if build('data/yolo/ours_v12'):
        train('A_v12', 'data/yolo/ours_v12')
    if build('data/yolo/ours_v12r'):
        repeat_factor(ROOT / 'data/yolo/ours_v12r')
        train('A_v12r', 'data/yolo/ours_v12r')
    train('B_v12', 'data/yolo/ours_v12', base_path=str(ROOT / 'models/yolo11s.pt'))
    for i in range(3):
        d = f'data/yolo/ours_v12_f{i}'
        if build(d, FOLD=f'{i}/3'):
            train(f'A_v12_f{i}', d)
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
    t.log('bitti')


if __name__ == '__main__':
    main()
