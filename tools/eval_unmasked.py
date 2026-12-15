"""Maskesiz (orijinal) test değerlendirmesi.

Model orijinal görünür fotoğrafta çalışır (gri maske yok). Grup / belirsiz / unknown /
sınıf dışı kutular "yok sayılacak bölge" olur: bu bölgeyle >=%50 örtüşen tahminler
ne doğru ne yanlış sayılır. Kalan tahminler, kalan referans kutularıyla aynı sınıf ve
IoU>=0.5 koşuluyla güven sırasına göre bire bir eşleşir.

Çıktı: genel ve sınıf bazında P/R/F1 + AP50 (VOC tarzı, tüm nokta). Kullanım:
  python tools/eval_unmasked.py <weights> [imgsz] [conf]
  EVAL_SET=v3 python tools/eval_unmasked.py <weights>   → test-v3 (çıktı: *_unmasked_<imgsz>_v3.json)
"""
import collections
import json
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))

import os
LABEL_FILE = os.environ.get('TEST_LABELS', 'claude_labels.json')
# EVAL_SET=v12 (varsayılan): eski test (test-v1 + test-v2). EVAL_SET=v3: test-v3 (02.12.2026, elle seçilmiş
# 58 görüntülük temiz set; panoları build_v5/select_extra ile eğitimden yalıtıldı). İkisi ayrı ölçülür, karıştırılmaz.
TEST_SETS = {'v12': [(f'labels/test-v1/{LABEL_FILE}', 'prelabels/test-v1/images'),
                     ('labels/test-v2/claude_labels.json', 'prelabels/test-v2/images')],
             'v3': [('labels/test-v3/claude_labels.json', 'prelabels/test-v3/images')],
             # v4 (03.12.2026): test-v3 + test panolarının ek çekimleri (labels/test-v4); yalnız status=done sayılır
             'v4': [('labels/test-v3/claude_labels.json', 'prelabels/test-v3/images'),
                    ('labels/test-v4/claude_labels.json', 'prelabels/test-v4/images')]}
EVAL_SET = os.environ.get('EVAL_SET', 'v12')
TESTS = TEST_SETS[EVAL_SET]
IGNORE_CLS = {'device_row', 'mcb_row', 'rcd_row', 'mpcb_row', 'contactor_row', 'relay_row', 'fuse_row', 'capacitor_row'}


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u else 0


def cover(p, region):
    ix = max(0, min(p[2], region[2]) - max(p[0], region[0]))
    iy = max(0, min(p[3], region[3]) - max(p[1], region[1]))
    area = (p[2] - p[0]) * (p[3] - p[1])
    return ix * iy / area if area else 0


def ap(scores_tp, n_gt):
    if n_gt == 0:
        return None
    s = sorted(scores_tp, key=lambda t: -t[0])
    tp = np.cumsum([t[1] for t in s]) if s else np.array([0])
    fp = np.cumsum([1 - t[1] for t in s]) if s else np.array([0])
    rec = tp / n_gt
    prec = tp / np.maximum(tp + fp, 1e-9)
    mrec = np.concatenate([[0], rec, [1]])
    mpre = np.concatenate([[1], prec, [0]])
    for i in range(len(mpre) - 2, -1, -1):
        mpre[i] = max(mpre[i], mpre[i + 1])
    idx = np.where(mrec[1:] != mrec[:-1])[0]
    return float(np.sum((mrec[idx + 1] - mrec[idx]) * mpre[idx + 1]))


def wbf(preds_per_model, thr=0.55):
    """Basit ağırlıklı kutu birleştirme (WBF): aynı sınıf ve IoU>thr kümeleri skor ağırlıklı ortalanır,
    skor = küme skorları toplamı / model sayısı (az modelin gördüğü kutu cezalanır)."""
    n = len(preds_per_model)
    allp = sorted((p for ps in preds_per_model for p in ps), key=lambda t: -t[2])
    clusters = []  # [cls, fused_box, [(box, score)]]
    for c, b, sc in allp:
        for cl in clusters:
            if cl[0] == c and iou(cl[1], b) > thr:
                cl[2].append((b, sc)); w = sum(x[1] for x in cl[2])
                cl[1] = [sum(x[0][k] * x[1] for x in cl[2]) / w for k in range(4)]
                break
        else:
            clusters.append([c, list(b), [(b, sc)]])
    return [(c, fb, min(1.0, sum(x[1] for x in m[:n]) / n)) for c, fb, m in clusters]


def main():
    import build_v2 as v2   # yalnız eğitim/değerlendirme komutunda: rapor üretimi yaml vb. eğitim paketlerine bağlı kalmasın
    weights = sys.argv[1]  # virgülle ayrılmış birden çok ağırlık → WBF topluluğu; EVAL_AUGMENT=1 → TTA
    imgsz = int(sys.argv[2]) if len(sys.argv) > 2 else 960
    conf_thr = float(sys.argv[3]) if len(sys.argv) > 3 else 0.25
    from ultralytics import YOLO   # tembel: wbf/iou kullanan modüller (fluke_rapor) yüklemeyi ödemesin
    models = [YOLO(w) for w in weights.split(',')]
    model = models[0]
    names = model.names
    aug = os.environ.get('EVAL_AUGMENT') == '1'
    per_cls = collections.defaultdict(list)   # cls -> [(score, is_tp)] (tüm güvenler, AP için)
    n_gt = collections.Counter()
    at_thr = collections.defaultdict(collections.Counter)
    ignored_preds = 0
    for lab, img_dir in TESTS:
        d = json.loads(pathlib.Path(lab).read_text(encoding='utf-8'))
        for name, e in d.items():
            if e['status'] != 'done':
                continue
            gt = [(b['cls'], b['xyxy']) for b in e['boxes'] if v2.kind(b) == 'keep' and b['cls'] not in IGNORE_CLS]
            ign = [b['xyxy'] for b in e['boxes'] if v2.kind(b) != 'keep' or b['cls'] in IGNORE_CLS]
            for c, _ in gt:
                n_gt[c] += 1
            per_model = []
            for mdl in models:
                r = mdl.predict(str(pathlib.Path(img_dir) / name), imgsz=imgsz, conf=0.01, verbose=False, augment=aug)[0]
                per_model.append([(mdl.names[int(c)], b, float(s)) for c, b, s in
                                  zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())])
            preds = sorted(per_model[0] if len(models) == 1 else wbf(per_model), key=lambda t: -t[2])
            used = set()
            for pc, pb, ps in preds:
                best, bi = 0, None
                for i, (gc, gb) in enumerate(gt):
                    if i in used or gc != pc:
                        continue
                    v = iou(pb, gb)
                    if v > best:
                        best, bi = v, i
                if pc in IGNORE_CLS:
                    continue
                if best >= 0.5:
                    used.add(bi)
                    per_cls[pc].append((ps, 1))
                    if ps >= conf_thr:
                        at_thr[pc]['tp'] += 1
                    continue
                if any(cover(pb, rg) >= 0.5 for rg in ign):
                    if ps >= conf_thr:
                        ignored_preds += 1
                    continue
                per_cls[pc].append((ps, 0))
                if ps >= conf_thr:
                    at_thr[pc]['fp'] += 1
    out = {'weights': weights, 'imgsz': imgsz, 'conf': conf_thr, 'ignored_preds_at_conf': ignored_preds, 'classes': {}}
    aps = []
    TP = FP = 0
    for c in sorted(n_gt):
        a = ap(per_cls[c], n_gt[c])
        tp, fp = at_thr[c]['tp'], at_thr[c]['fp']
        TP += tp
        FP += fp
        out['classes'][c] = {'gt': n_gt[c], 'tp': tp, 'fp': fp, 'recall': round(tp / n_gt[c], 3),
                             'precision': round(tp / (tp + fp), 3) if tp + fp else None, 'AP50': round(a, 3)}
        aps.append(a)
    G = sum(n_gt.values())
    out['overall'] = {'mAP50': round(float(np.mean(aps)), 3), 'precision': round(TP / max(TP + FP, 1), 3),
                      'recall': round(TP / G, 3), 'tp': TP, 'fp': FP, 'gt': G}
    out['eval_set'] = EVAL_SET
    print(EVAL_SET, json.dumps(out['overall'], ensure_ascii=False), 'yok sayılan tahmin:', ignored_preds)
    stem = pathlib.Path(weights.split(',')[0]).parent.parent.name + ('_ens' if ',' in weights else '') + ('_tta' if aug else '')
    pathlib.Path('models/eval').mkdir(parents=True, exist_ok=True)
    pathlib.Path(f'models/eval/{stem}_unmasked_{imgsz}{"" if EVAL_SET == "v12" else "_" + EVAL_SET}{os.environ.get("EVAL_TAG", "")}.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
