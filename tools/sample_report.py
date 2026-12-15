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

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tools'))
import thermal_alignment as ta  # noqa: E402
import is2_temp  # noqa: E402
from eval_unmasked import iou, cover  # noqa: E402

CONF = 0.35
DT_KURAL = 10.0          # kare medyanının üstü (°C) — sıcak bölge eşiği (taslak)
SEVERITY = [(40, 'acil'), (20, 'öncelikli'), (10, 'izle')]  # ΔT eşikleri (taslak, NETA benzeri)
DARK = 45                # görünür ortalama parlaklık altı = karanlık


BAND = 17  # hizalama hata payı, IR 768×576 pikseli
BLUR_T = 0.02  # termal keskinlik eşiği (14 elle bakılmış arşiv karesinden; bulanıklar 0,009–0,018, keskinler 0,03–0,14)


def thermal_sharpness(T):
    """Sıcaklık haritasının keskinliği: Laplace yanıtının 99. yüzdeliği / sıcaklık aralığı (384×288'de)."""
    t = cv2.resize(np.asarray(T, np.float32), (384, 288), interpolation=cv2.INTER_AREA)
    rng = np.percentile(t, 99) - np.percentile(t, 1) + 1e-3
    g = cv2.Laplacian(cv2.GaussianBlur(t, (0, 0), .7), cv2.CV_32F)
    return float(np.percentile(np.abs(g), 99) / rng)


def severity(dt):
    for lim, name in SEVERITY:
        if dt >= lim:
            return name
    return None


def shots_v3():
    """test-v3 (57 temiz çekim): görüntü adından pano + IR no → arşivdeki IS2."""
    import re
    lab = json.load(open(ROOT / 'labels/test-v3/claude_labels.json', encoding='utf-8'))
    arch = ROOT.parent / '2026 KAYITLARI'
    idx = {}
    for p in arch.rglob('IR_*.IS2'):
        if 'RAPORLAR' not in p.parts:
            idx[(p.parent.name.upper().replace('Ü', 'U'), p.stem)] = p
    for name, e in lab.items():
        if e['status'] != 'done':
            continue
        # adlar: "003_PANO_IR_00492.jpg", önek numarasız "PANO_IR_02572.jpg", kopya "…_IR_00492__2_.jpg" (= "IR_00492 (2).IS2")
        m = re.match(r'(?:\d+_)?(.+?)_(IR_\d+)(?:__(\d+)_)?\.jpg$', name)
        stem = m and (m.group(2) + (f' ({m.group(3)})' if m.group(3) else ''))
        p = m and idx.get((m.group(1).upper().replace('Ü', 'U'), stem))
        if p:
            yield p, e, 'test-v3'
        else:
            print('IS2 bulunamadı:', name)


def shots():
    import os
    if os.environ.get('TEST_SET') == 'v3':
        yield from shots_v3(); return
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
    import build_v2 as v2   # yalnız eğitim/değerlendirme komutunda: rapor üretimi yaml vb. eğitim paketlerine bağlı kalmasın
    from ultralytics import YOLO   # yalnız burada: fluke_rapor bu modülü içe aktarırken 15 s'lik yüklemeyi ödemesin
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
        al = ta.align(vis_b, thumb, T)
        fit, ref, ok = al['fit'], al['ref'], al['status'] == 'kabul'

        def to_ir(b):
            ax, bx, ay, by = al['affine']
            X0, Y0, X1, Y1 = b[0] * 1280 / W, b[1] * 960 / H, b[2] * 1280 / W, b[3] * 960 / H
            q = [ax * X0 + bx, ay * Y0 + by, ax * X1 + bx, ay * Y1 + by]
            return [int(np.clip(q[0], 0, 767)), int(np.clip(q[1], 0, 575)), int(np.clip(q[2], 1, 768)), int(np.clip(q[3], 1, 576))]

        r = model.predict(vis, imgsz=960, conf=CONF, verbose=False)[0]
        preds = sorted(((model.names[int(c)], [round(v) for v in b], float(s)) for c, b, s in
                        zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())), key=lambda t: -t[2])
        # sıcak-cihaz teyidi: belirsiz hizalamayı, ısının tespit edilen cihazlara düştüğü konum doğrularsa kabul et
        ta.hot_device_confirm(al, T, [[b[0] * 1280 / W, b[1] * 960 / H, b[2] * 1280 / W, b[3] * 960 / H]
                                      for c, b, s in preds if c not in ta.HOT_EXCLUDE])
        ok = al['status'] == 'kabul'
        gt = [(b['cls'], b['xyxy']) for b in lab['boxes'] if v2.kind(b) == 'keep' and not b['cls'].endswith('_row')]
        ign = [b['xyxy'] for b in lab['boxes'] if v2.kind(b) != 'keep' or b['cls'].endswith('_row')]
        used, dets = set(), []
        for c, b, s in preds:
            best, bi = 0, None
            for i, (gc, gb) in enumerate(gt):
                if i not in used and gc == c and iou(b, gb) > best:
                    best, bi = iou(b, gb), i
            if best >= .5:
                used.add(bi); st = 'doğru'
            elif c.endswith('_row') or any(cover(b, g) >= .5 for g in ign):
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
            owner, alt = None, None
            if ok:
                for di, d in enumerate(dets):
                    q = d.get('ir')
                    if q and not d['cls'].endswith('_row') and q[0] - 6 <= x <= q[2] + 6 and q[1] - 6 <= y <= q[3] + 6:
                        owner = di if owner is None or d['score'] > dets[owner]['score'] else owner
                # Atama güveni: hizalama hata payı (~7 px / 320 → ~17 px / 768) içinde başka bir cihaz kutusu varsa
                # sıcak nokta o cihaza da ait olabilir. Raporda "iki elemandan birine ait olabilir" denir.
                if owner is not None:
                    for di, d in enumerate(dets):
                        q = d.get('ir')
                        if di != owner and q and not d['cls'].endswith('_row') and d['eval'] != 'yok sayılan' and                                 q[0] - BAND <= x <= q[2] + BAND and q[1] - BAND <= y <= q[3] + BAND:
                            alt = di; break
            dt = round(tmax - med, 1)
            spots.append({'x': x, 'y': y, 'tmax': round(tmax, 1), 'dt': dt, 'sev': severity(dt), 'owner': owner, 'alt': alt,
                          'area_px': int(stats[j, cv2.CC_STAT_AREA]) * 4})
        spots.sort(key=lambda s: -s['tmax']); spots = spots[:6]
        notes = []
        if bright < DARK:
            notes.append(f'Görünür fotoğraf karanlık (ortalama parlaklık {bright:.0f}/255); eleman tanıma güvenilmez.')
        if al['status'] == 'uyumsuz':
            notes.append('Görünür fotoğraf termal kareyle aynı anı göstermiyor (kamera hareket hâlindeyken kaydedilmiş). '
                         'Termal ölçüm geçerli; eleman tanınamadı, yalnız sıcak bölge kuralı uygulandı. Kamera ekran görüntüsüne bakın.')
        elif not ok:
            why = (f" (iki bağımsız hizalama yöntemi {al['disagreement']:.0f} px ayrıştı)" if al['disagreement'] is not None else '')
            notes.append('Görünür fotoğraf termal kareye güvenle hizalanamadı' + why +
                         '; elemanlara sıcaklık atanmadı, yalnız sıcak bölge kuralı uygulandı.')
        sharp = thermal_sharpness(T)
        if sharp < BLUR_T:
            notes.append(f'Termal görüntü bulanık/odak dışı olabilir (keskinlik {sharp:.3f} < {BLUR_T}); sıcak noktanın hangi '
                         'elemana ait olduğu bu karede güvenilir değil. Termal görüntüye elle bakın.')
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
                     'date': info.get('date', ''), 'bright': round(bright), 'sharp': round(sharp, 4), 'aligned': ok, 'align_status': al['status'], 'disagreement': al['disagreement'],
                     'direct': al['direct'], 'align_reason': al['reason'],
                     'sim': round(fit['similarity'], 2) if fit else None,
                     'ref': {'dx': ref['dx'], 'dy': ref['dy'], 'score': round(ref['score'], 2)} if ref else None, 'tmax': round(float(T.max()), 1),
                     'tmin': round(float(T.min()), 1), 'tmed': round(med, 1), 'extrap': bool(info.get('extrapolated')),
                     'dets': dets, 'missed': missed, 'spots': spots, 'notes': notes, 'count': cnt, 'gt': len(gt)})
        print(k, path.name, cnt, 'kaçan', len(missed), 'hiza', ok, 'not', len(notes))
    (out / 'data.json').write_text(json.dumps(recs, ensure_ascii=False), encoding='utf-8')


if __name__ == '__main__':
    main()
