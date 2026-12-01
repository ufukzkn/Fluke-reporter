"""Mesai bitimine kadar eğitim kuyruğu. Claude oturumundan bağımsız çalışır (ayrı süreç olarak başlatılır).

Sıra (önceki iş bitince sonraki başlar; summary.json'da sonucu olan iş atlanır):
  1. 3. turun (A_v3) bitmesini bekle.
  2. A_v4      : A_pretrain_v2 -> ours_v4, yolo11s, 960 px (3. turla aynı tarif, sadece veri farklı).
  3. A_v4_1280 : aynı tarif, 1280 px (küçük otomat/röle/klemens için yüksek çözünürlük denemesi).
  4. B_v4      : COCO yolo11s -> ours_v4, 960 px (açık veri ön-eğitiminin hâlâ katkısı var mı?).
Her iş, kalan mesai süresiyle sınırlanır (Ultralytics `time`); bitişe MIN_LEFT_H'den az kaldıysa yeni iş başlamaz.
Yalnızca yerel ağırlıklar kullanılır, internetten bir şey indirilmez.
Çalışırken Windows'un uykuya geçmesini engeller; iş bitince kendiliğinden bırakır.

Kullanım: python tools/queue_runs.py [--until 18:00]
Log: models/queue.log
"""
import argparse, ctypes, datetime as dt, json, pathlib, sys, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNS = ROOT / 'models/runs'
SUMMARY = RUNS / 'summary.json'
LOG = ROOT / 'models/queue.log'
DATA = str(ROOT / 'data/yolo/ours_v4/data.yaml')
MIN_LEFT_H = 0.75
MAX_JOB_H = 2.0  # Ultralytics `time` verilince epoch sayısını süreye yayar; tek iş bütün mesaiyi yemesin
# close_mosaic=0: 3. tur 136. epoch'ta "Closing dataloader mosaic" adımında (Windows'ta veri yükleyici
# yeniden kurulurken) kilitlendi ve 45 dk boşta kaldı. Mozaiği sona kadar açık tutup bu adımı hiç tetiklemiyoruz.
BASE = dict(epochs=150, patience=40, workers=4, cache='ram', cos_lr=True, close_mosaic=0,
            degrees=5, fliplr=0.5, hsv_v=0.6, seed=20261201)
JOBS = [
    ('A_v4', RUNS / 'A_pretrain_v2/weights/best.pt', dict(imgsz=960, batch=8)),
    ('A_v4_1280', RUNS / 'A_pretrain_v2/weights/best.pt', dict(imgsz=1280, batch=4)),
    ('B_v4', ROOT / 'models/yolo11s.pt', dict(imgsz=960, batch=8)),
]


def log(m):
    line = f"{dt.datetime.now():%H:%M:%S} {m}"
    print(line, flush=True)
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def awake(on):
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)
    except Exception:
        pass


def summary():
    try:
        return json.loads(SUMMARY.read_text(encoding='utf-8'))
    except Exception:
        return {}


def evaluate(name, weights, imgsz, data=DATA):
    from ultralytics import YOLO
    m = YOLO(weights)
    r = m.val(data=data, split='test', imgsz=imgsz, batch=4, project=str(RUNS), name=f'{name}_test',
              exist_ok=True, plots=True)
    s = summary()
    s[name] = {'mAP50': round(float(r.box.map50), 3), 'mAP50_95': round(float(r.box.map), 3),
               'precision': round(float(r.box.mp), 3), 'recall': round(float(r.box.mr), 3),
               'per_class_mAP50_95': {m.names[c]: round(float(r.box.maps[c]), 3) for c in r.box.ap_class_index}}
    SUMMARY.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding='utf-8')
    log(f"{name} test mAP50={s[name]['mAP50']} P={s[name]['precision']} R={s[name]['recall']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--until', default='18:00')
    a = ap.parse_args()
    hh, mm = map(int, a.until.split(':'))
    end = dt.datetime.now().replace(hour=hh, minute=mm, second=0, microsecond=0)
    awake(True)
    log(f'kuyruk başladı, bitiş {a.until}')
    if 'A_v3' not in summary():
        # 3. tur kilitlendiği için durduruldu; en iyi ağırlık (81. epoch) test setinde ölçülür.
        log('A_v3 test ölçümü (A_finetune_v3/best.pt)')
        try:
            evaluate('A_v3', RUNS / 'A_finetune_v3/weights/best.pt', 960, str(ROOT / 'data/yolo/ours_v3/data.yaml'))
        except Exception as e:
            log(f'A_v3 HATA: {e!r}')
    from ultralytics import YOLO
    for name, start, extra in JOBS:
        if name in summary():
            log(f'{name} zaten var, atlandı')
            continue
        left = (end - dt.datetime.now()).total_seconds() / 3600
        if left < MIN_LEFT_H:
            log(f'{name} başlatılmadı: mesai bitimine {left:.2f} saat kaldı')
            break
        log(f'{name} başlıyor ({start.name}, {extra}, en fazla {left:.2f} saat)')
        try:
            YOLO(start).train(data=DATA, project=str(RUNS), name=f'{name}_train', exist_ok=True,
                              time=round(min(MAX_JOB_H, left - 0.15), 2), **BASE, **extra)
            evaluate(name, RUNS / f'{name}_train/weights/best.pt', extra['imgsz'])
        except Exception as e:  # bir iş patlarsa sıradakine geç
            log(f'{name} HATA: {e!r}')
    awake(False)
    log('kuyruk bitti')


if __name__ == '__main__':
    main()
