"""Test setinde uçtan uca örnek çıktı: tespit + hizalama + sıcaklık + statik sıcaklık kuralı.

Her test çekimi için: IS2'den görünür foto, kamera ekranı (hizalama için) ve piksel sıcaklığı okunur;
model elemanları bulur; kutular termal kareye taşınır ve kutu içi en yüksek sıcaklık okunur.
Statik kural: kare medyanının ΔT_KURAL üstündeki sıcak bölgeler bulunur; bir eleman kutusuna
düşmeyenler "eleman tanınamadı ama sıcak" notu olur. Etiketlerle karşılaştırma da yapılır.
Çıktı: <out>/data.json ve <out>/img/*.jpg (rapor HTML'i bunlardan üretilir).
Kullanım: python tools/sample_report.py <weights> <out_dir>
"""
import io
import json
import pathlib
import sys
import zipfile

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from ultralytics import YOLO

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tools'))
import thermal_alignment as ta  # noqa: E402
import is2_temp  # noqa: E402
import build_v2 as v2  # noqa: E402
from eval_unmasked import iou, cover  # noqa: E402

CONF = 0.35
DT_KURAL = 10.0          # kare medyanının üstü (°C) — sıcak bölge eşiği (taslak)
SEVERITY = [(40, 'acil'), (20, 'öncelikli'), (10, 'izle')]  # ΔT eşikleri (taslak, NETA benzeri)
DARK = 45                # görünür ortalama parlaklık altı = karanlık


def severity(dt):
    for lim, name in SEVERITY:
        if dt >= lim:
            return name
    return None


def shots():
    m = json.load(open(ROOT / 'tests/fixtures/thermal/v1/test_set_manifest.json', encoding='utf-8-sig'))
    lab1 = json.load(open(ROOT / 'labels/test-v1/split_labels.json', encoding='utf-8'))
    for s in m['samples']:
        p = ROOT / 'tests/fixtures/thermal/v1' / s['path']
        key = f"{p.parent.name}_{p.stem}.jpg"
        if key in lab1:
            yield p, lab1[key], 'test-v1'
    lab2 = json.load(open(ROOT / 'labels/test-v2/claude_labels.json', encoding='utf-8'))
    for c in json.load(open(ROOT / 'prelabels/test-v2/adp_candidates.json', encoding='utf-8')):
        e = lab2.get(c['image'])
        if e and e['status'] == 'done':
            yield ROOT.parent / '2026 KAYITLARI' / c['path'], e, 'test-v2'


def main():
    model = YOLO(sys.argv[1]); out = pathlib.Path(sys.argv[2]); (out / 'img').mkdir(parents=True, exist_ok=True)
    font = ImageFont.truetype('arial.ttf', 17); small = ImageFont.truetype('arial.ttf', 14)
    recs = []
    for k, (path, lab, src) in enumerate(shots()):
        z = zipfile.ZipFile(path); names = z.namelist()
        vis_b = max((n for n in names if n.startswith('Images/Main/') and n.endswith('.jpg')), key=lambda n: z.getinfo(n).file_size)
        vis_b = z.read(vis_b); thumb = z.read(next(n for n in names if n.startswith('Thumbnails/')))
        meta = json.loads(z.read('metadata.json')) if 'metadata.json' in names else {}
        asset = (meta.get('assetInfo') or {}).get('assetID', '')
        vis = Image.open(io.BytesIO(vis_b)).convert('RGB'); W, H = vis.size
        bright = float(np.asarray(vis.convert('L')).mean())
        T, info = is2_temp.temperature(str(path))
        med = float(np.median(T))
        fit = ta.fit_preview(vis_b, thumb)
        ref = ta.refine_to_ir(vis_b, T, fit) if fit else None
        # 1. aşama (kamera ekranı) + 2. aşama (IR kenarları). Biri güçlü, ikincisi kenara dayanmamış olmalı.
        ok = bool(fit and ref and not ref['boundary'] and not fit['boundary']
                  and (fit['similarity'] >= ta.MIN_SIMILARITY or ref['score'] >= 0.18))
        dxy = (ref['dx'], ref['dy']) if ok else (0, 0)

        def to_ir(b):
            s, tx, ty = fit['scale'], fit['tx'], fit['ty']
            tx, ty = tx + dxy[0], ty + dxy[1]
            q = [(s * b[0] * 640 / W + tx) * 1.2, (s * b[1] * 480 / H + ty) * 1.2,
                 (s * b[2] * 640 / W + tx) * 1.2, (s * b[3] * 480 / H + ty) * 1.2]
            return [int(np.clip(q[0], 0, 767)), int(np.clip(q[1], 0, 575)), int(np.clip(q[2], 1, 768)), int(np.clip(q[3], 1, 576))]

        r = model.predict(vis, imgsz=960, conf=CONF, verbose=False)[0]
        preds = sorted(((model.names[int(c)], [round(v) for v in b], float(s)) for c, b, s in
                        zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())), key=lambda t: -t[2])
        gt = [(b['cls'], b['xyxy']) for b in lab['boxes'] if v2.kind(b) == 'keep' and b['cls'] != 'device_row']
        ign = [b['xyxy'] for b in lab['boxes'] if v2.kind(b) != 'keep' or b['cls'] == 'device_row']
        used, dets = set(), []
        for c, b, s in preds:
            best, bi = 0, None
            for i, (gc, gb) in enumerate(gt):
                if i not in used and gc == c and iou(b, gb) > best:
                    best, bi = iou(b, gb), i
            if best >= .5:
                used.add(bi); st = 'doğru'
            elif c == 'device_row' or any(cover(b, g) >= .5 for g in ign):
                st = 'yok sayılan'
            else:
                st = 'yanlış'
            d = {'cls': c, 'xyxy': b, 'score': round(s, 2), 'eval': st}
            if ok:
                q = to_ir(b)
                if q[2] > q[0] and q[3] > q[1]:
                    sub = T[q[1]:q[3], q[0]:q[2]]
                    d.update(ir=q, tmax=round(float(sub.max()), 1), tmed=round(float(np.median(sub)), 1))
                    d['dt'] = round(d['tmax'] - med, 1); d['sev'] = severity(d['dt'])
            dets.append(d)
        missed = [{'cls': gc, 'xyxy': gb} for i, (gc, gb) in enumerate(gt) if i not in used]
        # statik kural: sıcak bölgeler
        small_T = T[::2, ::2]
        mask = (small_T >= med + DT_KURAL).astype(np.uint8)
        n, lbl, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
        spots = []
        for j in range(1, n):
            if stats[j, cv2.CC_STAT_AREA] < 6:
                continue
            ys, xs = np.where(lbl == j); v = small_T[ys, xs]; m_i = int(np.argmax(v))
            x, y = int(xs[m_i]) * 2, int(ys[m_i]) * 2; tmax = float(v[m_i])
            owner = None
            if ok:
                for di, d in enumerate(dets):
                    q = d.get('ir')
                    if q and d['cls'] != 'device_row' and q[0] - 6 <= x <= q[2] + 6 and q[1] - 6 <= y <= q[3] + 6:
                        owner = di if owner is None or d['score'] > dets[owner]['score'] else owner
            dt = round(tmax - med, 1)
            spots.append({'x': x, 'y': y, 'tmax': round(tmax, 1), 'dt': dt, 'sev': severity(dt), 'owner': owner,
                          'area_px': int(stats[j, cv2.CC_STAT_AREA]) * 4})
        spots.sort(key=lambda s: -s['tmax']); spots = spots[:6]
        notes = []
        if bright < DARK:
            notes.append(f'Görünür fotoğraf karanlık (ortalama parlaklık {bright:.0f}/255); eleman tanıma güvenilmez.')
        if not ok:
            notes.append('Görünür fotoğraf termal kareye hizalanamadı; elemanlara sıcaklık atanmadı, yalnız sıcak bölge kuralı uygulandı.')
        if info.get('extrapolated'):
            notes.append('Kamera iç sıcaklığı doğrulama aralığının dışında: sıcaklıklar DOĞRULANMADI.')
        for i, sp in enumerate(spots, 1):
            if sp['owner'] is None:
                notes.append(f"Sıcak bölge {i}: {sp['tmax']} °C (kare medyanı +{sp['dt']} °C). Bu bölgedeki eleman "
                             f"{'tanınamadı' if ok else 'hizalama olmadığı için belirlenemedi'}; sıcaklığa yerinde bakılması önerilir.")
        # görseller
        im = vis.copy(); dr = ImageDraw.Draw(im)
        col = {'doğru': (40, 200, 90), 'yanlış': (255, 140, 0), 'yok sayılan': (150, 150, 150)}
        for m_ in missed:
            b = m_['xyxy']
            for t in range(0, int(b[2] - b[0]), 10):
                dr.line([b[0] + t, b[1], min(b[0] + t + 5, b[2]), b[1]], fill=(230, 40, 60), width=3)
                dr.line([b[0] + t, b[3], min(b[0] + t + 5, b[2]), b[3]], fill=(230, 40, 60), width=3)
            for t in range(0, int(b[3] - b[1]), 10):
                dr.line([b[0], b[1] + t, b[0], min(b[1] + t + 5, b[3])], fill=(230, 40, 60), width=3)
                dr.line([b[2], b[1] + t, b[2], min(b[1] + t + 5, b[3])], fill=(230, 40, 60), width=3)
        for i, d in enumerate(dets, 1):
            b = d['xyxy']; c = col[d['eval']]
            dr.rectangle(b, outline=c, width=3)
            tag = f"{i}" + (f" {d['tmax']:.0f}°" if 'tmax' in d else '')
            tw = dr.textlength(tag, font=font)
            dr.rectangle([b[0], b[1] - 22, b[0] + tw + 8, b[1]], fill=c)
            dr.text((b[0] + 4, b[1] - 21), tag, fill=(0, 0, 0), font=font)
        im.resize((960, 720)).save(out / 'img' / f'{k:02d}_v.jpg', quality=80)
        lo, hi = np.percentile(T, 1), max(np.percentile(T, 99.8), np.percentile(T, 1) + 5)
        th = cv2.applyColorMap(np.clip((T - lo) / (hi - lo) * 255, 0, 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
        th = Image.fromarray(cv2.cvtColor(th, cv2.COLOR_BGR2RGB)); dt_ = ImageDraw.Draw(th)
        for i, d in enumerate(dets, 1):
            if 'ir' in d and d['eval'] != 'yok sayılan':
                dt_.rectangle(d['ir'], outline=(255, 255, 255), width=2)
                dt_.text((d['ir'][0] + 3, d['ir'][1] + 2), str(i), fill=(255, 255, 255), font=small, stroke_width=2, stroke_fill=(0, 0, 0))
        for i, sp in enumerate(spots, 1):
            cl = (90, 220, 255) if sp['owner'] is not None else (255, 80, 80)
            dt_.ellipse([sp['x'] - 12, sp['y'] - 12, sp['x'] + 12, sp['y'] + 12], outline=cl, width=3)
            dt_.text((sp['x'] + 14, sp['y'] - 10), f"S{i}", fill=cl, font=font, stroke_width=3, stroke_fill=(0, 0, 0))
        th.save(out / 'img' / f'{k:02d}_t.jpg', quality=80)
        cnt = {s: sum(1 for d in dets if d['eval'] == s) for s in ('doğru', 'yanlış', 'yok sayılan')}
        recs.append({'id': k, 'src': src, 'file': path.name, 'pano': path.parent.name, 'asset': asset,
                     'date': info.get('date', ''), 'bright': round(bright), 'aligned': ok,
                     'sim': round(fit['similarity'], 2) if fit else None,
                     'ref': {'dx': ref['dx'], 'dy': ref['dy'], 'score': round(ref['score'], 2)} if ref else None, 'tmax': round(float(T.max()), 1),
                     'tmin': round(float(T.min()), 1), 'tmed': round(med, 1), 'extrap': bool(info.get('extrapolated')),
                     'dets': dets, 'missed': missed, 'spots': spots, 'notes': notes, 'count': cnt, 'gt': len(gt)})
        print(k, path.name, cnt, 'kaçan', len(missed), 'hiza', ok, 'not', len(notes))
    (out / 'data.json').write_text(json.dumps(recs, ensure_ascii=False), encoding='utf-8')


if __name__ == '__main__':
    main()
