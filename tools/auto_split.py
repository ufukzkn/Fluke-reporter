"""Grup kutularını gri maske yerine gerçek etiketlere çevirir (kural tabanlı, sonra Claude örneklem kontrolü).

Kurallar (her grup kutusu için):
  1. terminal_block grubu → normal terminal_block kutusu (eğitim tanımı zaten "klemens sırası").
  2. Notunda karanlık/bulanık geçen ya da sınıfı unknown olan grup → gri kalır (group_reason).
  3. Model önerileri (agnostik NMS, skor >= MIN_SCORE, merkezi grup içinde, grup ile aynı sınıf ailesinde)
     grup genişliğinin (ya da yüksekliğinin, dikey sıralarda) >= COVER kadarını kaplıyor ve en az 2 tane ise
     → öneriler tekil kutu olarak kabul edilir; grup silinir.
  4. Aksi halde → yeni sınıf `device_row` ("modüler cihaz sırası") olarak normal kutu.
Orijinal etiket dosyasına dokunmaz; çıktı: <labels_dir>/split_labels.json + split_report.json
Kullanım: python tools/auto_split.py <weights> <labels.json> <images_dir> [imgsz]
"""
import collections
import json
import pathlib
import sys

from ultralytics import YOLO

MIN_SCORE = 0.40
COVER = 0.60
FAMILY = {
    'mcb': {'mcb', 'rcd', 'mpcb'}, 'rcd': {'mcb', 'rcd'}, 'mpcb': {'mpcb', 'mcb', 'contactor'},
    'contactor': {'contactor', 'mpcb', 'relay', 'special_relay'}, 'relay': {'relay', 'special_relay', 'contactor'},
    'special_relay': {'special_relay', 'relay'}, 'fuse': {'fuse', 'mcb'}, 'plc': {'plc'}, 'psu': {'psu'},
    'vfd': {'vfd'}, 'mccb': {'mccb'}, 'capacitor': {'capacitor'}, 'socket': {'socket'},
    'transformer': {'transformer'}, 'fan': {'fan'},
}
DARK = ('karanlık', 'bulanık', 'kesik')


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u else 0


def merged_cover(intervals, lo, hi):
    iv = sorted((max(lo, a), min(hi, b)) for a, b in intervals if b > lo and a < hi)
    tot, cur = 0, None
    for a, b in iv:
        if cur is None or a > cur[1]:
            if cur:
                tot += cur[1] - cur[0]
            cur = [a, b]
        else:
            cur[1] = max(cur[1], b)
    if cur:
        tot += cur[1] - cur[0]
    return tot / max(1, hi - lo)


def main():
    weights, lab, img_dir = sys.argv[1:4]
    imgsz = int(sys.argv[4]) if len(sys.argv) > 4 else 1280
    lab = pathlib.Path(lab)
    d = json.loads(lab.read_text(encoding='utf-8'))
    model = YOLO(weights)
    names = model.names
    rep = collections.Counter()
    detail = []
    for name, e in sorted(d.items()):
        if e['status'] != 'done' or not any(b.get('group') for b in e['boxes']):
            continue
        r = model.predict(str(pathlib.Path(img_dir) / name), imgsz=imgsz, conf=MIN_SCORE, agnostic_nms=True,
                          verbose=False)[0]
        preds = [(names[int(c)], [round(v) for v in b], float(s)) for c, b, s in
                 zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())]
        out = []
        taken = set()
        for b in e['boxes']:
            if not b.get('group'):
                out.append(b)
                continue
            x0, y0, x1, y1 = b['xyxy']
            note = b.get('note', '').lower()
            if b['cls'] == 'terminal_block':
                out.append({**{k: v for k, v in b.items() if k != 'group'}, 'note': note + ' | auto: klemens sırası'})
                rep['klemens_sirasi'] += 1
                detail.append((name, b['cls'], 'terminal_row', 0))
                continue
            if b['cls'] == 'unknown' or any(w in note for w in DARK):
                out.append({**b, 'group_reason': 'karanlik_bulanik_veya_unknown'})
                rep['gri_kaldi'] += 1
                detail.append((name, b['cls'], 'gray', 0))
                continue
            fam = FAMILY.get(b['cls'], {b['cls']})
            inside = [(i, p) for i, p in enumerate(preds) if i not in taken and p[0] in fam
                      and x0 <= (p[1][0] + p[1][2]) / 2 <= x1 and y0 <= (p[1][1] + p[1][3]) / 2 <= y1]
            horizontal = (x1 - x0) >= (y1 - y0)
            span = (x1 - x0) if horizontal else (y1 - y0)
            # Sıranın tamamını kaplayan "satır" tahminleri tekil cihaz değildir; ayrıca çakışan önerilerden yalnız en güçlüsü
            inside = [(i, p) for i, p in inside
                      if ((p[1][2] - p[1][0]) if horizontal else (p[1][3] - p[1][1])) <= 0.5 * span]
            kept = []
            for i, p in sorted(inside, key=lambda t: -t[1][2]):
                if all(iou(p[1], q[1]) < 0.3 for _, q in kept):
                    kept.append((i, p))
            inside = kept
            cov = merged_cover([(p[1][0], p[1][2]) if horizontal else (p[1][1], p[1][3]) for _, p in inside],
                               x0 if horizontal else y0, x1 if horizontal else y1)
            if len(inside) >= 2 and cov >= COVER:
                for i, p in inside:
                    taken.add(i)
                    out.append({'cls': p[0], 'xyxy': p[1], 'conf': 'low',
                                'note': f'auto-split ({b["cls"]} grubu, model {p[2]:.2f})'})
                rep['bolundu'] += 1
                rep['tekil_kutu'] += len(inside)
                detail.append((name, b['cls'], 'split', len(inside)))
            else:
                out.append({'cls': 'device_row', 'xyxy': b['xyxy'], 'conf': 'low',
                            'note': f'auto: {b["cls"]} sırası (tekil ayrılamadı, kapsama {cov:.2f}, öneri {len(inside)})'})
                rep['device_row'] += 1
                detail.append((name, b['cls'], 'row', len(inside)))
        e['boxes'] = out
    target = lab.parent / 'split_labels.json'
    lines = [f' {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}' for k, v in sorted(d.items())]
    target.write_text('{\n' + ',\n'.join(lines) + '\n}\n', encoding='utf-8')
    (lab.parent / 'split_report.json').write_text(json.dumps({'counts': rep, 'detail': detail}, ensure_ascii=False,
                                                             indent=0), encoding='utf-8')
    print(lab.parent.name, dict(rep))


if __name__ == '__main__':
    main()
