"""Fluke Reporter — uçtan uca rapor prototipi (05.12.2026).

Bir arşiv klasöründeki (fabrika, alan ya da tek pano) IS2 çekimlerini alır ve tek komutla:
  1. pano kimliği: klasör adı + IS2 içindeki QR kimliği → Excel pano listesindeki ad (termal_pilot)
  2. görünür fotoğraf, kamera ekranı ve piksel başına sıcaklık (tools/is2_temp)
  3. elemanları görünür fotoğrafta bulur (YOLO; --ensemble ile 3 model WBF)
  4. fotoğrafı termal kareye hizalar (thermal_alignment.align + sıcak-cihaz teyidi)
  5. cihaz bazlı kritiklik (config/esik_tablosu.json): mutlak sınır + ortam farkı + benzer eleman/faz farkı;
     eleman bulunamazsa genel sıcaklık yorumlayıcı (termal tepe noktaları + faz karşılaştırması)
  6. çıktı: rapor.pdf (paylaşım için) + rapor.xlsx (Bulgular / Çekimler / Eşik tablosu, filtreli)
           + rapor.html (aynı içerik, tek dosya) + img/

Kullanım:
  .venv-ml/Scripts/python.exe -X utf8 fluke_rapor.py "<arşiv>/04-ÜRETIM 2/07- PRES VE KURUTMALAR BÖLGESİ" [--cikti klasör]   (varsayılan ciktilar/rapor_<klasör adı>)
  ya da: klasörü Rapor.cmd üzerine sürükle-bırak (3 model birleşik, bitince raporu açar)
  seçenekler: --limit N (en fazla N çekim)  --ensemble  --model yol.pt
Kaynak IS2/Excel dosyalarına yazılmaz.
"""
from __future__ import annotations

import argparse
import base64
import html
import io
import json
import pathlib
import sys
import time
import zipfile
from collections import Counter, defaultdict

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tools'))
import termal_pilot as tp  # noqa: E402
import thermal_alignment as ta  # noqa: E402
import is2_temp  # noqa: E402
from sample_report import thermal_sharpness, BLUR_T, DARK, BAND  # noqa: E402

MODELS = ['models/runs/A_v12/weights/best.pt', 'models/runs/A_v13L/weights/best.pt', 'models/runs/A_v15/weights/best.pt']
CONF = 0.35
ESIK = json.loads((ROOT / 'config' / 'esik_tablosu.json').read_text(encoding='utf-8'))   # cihaz bazlı TASLAK eşikler
SEV = [(None, 'Acil', '#c62828'), (None, 'Öncelikli', '#ef6c00'), (None, 'İzle', '#f9a825')]
SEV_ORDER = {'Acil': 0, 'Öncelikli': 1, 'İzle': 2, None: 3}
LV = ['İzle', 'Öncelikli', 'Acil']
AMB_PCT = 10          # pano içi ortam tahmini: karenin 10. yüzdeliği
PEAK_MIN = 5          # tepe adayı: ortamın en az 5 °C üstü
PEAK_WIN = 41         # tepe ayrımı (IR 768 pikseli)
TMIN_PLAUSIBLE = 50   # karenin en soğuk noktası bunun üstündeyse çözüm şüpheli (kamera kalibrasyon anı: IR_02454'te kamera 17,6–66,7 °C, çözüm 100–130 °C)


def _lvl(v, lims):
    r = None
    for name, lim in zip(LV, lims):
        if v is not None and v >= lim:
            r = name
    return r


def judge(cls, tmax, amb, dt_peer=None, peer_kind='benzer elemanlardan'):
    """Cihaz bazlı kritiklik: mutlak sınır, pano içi ortama fark (NETA), benzer eleman/faz farkı (NETA uyarlaması).
    Döner: (seviye | None, [gerekçeler]). Sınıf tabloda yoksa '_genel' kuralı (eleman bulunamadığında da bu)."""
    c = ESIK['siniflar'].get(cls) or ESIK['siniflar']['_genel']
    lim = lambda d: [d['izle'], d['oncelikli'], d['acil']]  # noqa: E731
    crit = [(_lvl(tmax, c['mutlak']), f"mutlak {tmax:.0f} °C (bu tür için eşikler {'/'.join(map(str, c['mutlak']))} °C)")]
    if c['ortam']:
        crit.append((_lvl(tmax - amb, lim(ESIK['ortam'])), f"pano içi ortamın {tmax - amb:+.0f} °C üstünde"))
    if dt_peer is not None and c.get('benzer', True):
        lv = _lvl(dt_peer, lim(ESIK['benzer']))
        if lv == 'Acil' and tmax < c['mutlak'][0]:
            lv = 'Öncelikli'   # mutlak sıcaklık düşükken yalnız fark yüzünden Acil verilmez
        crit.append((lv, f"{peer_kind} {dt_peer:+.1f} °C farklı"))
    worst = min((l for l, _ in crit), key=lambda l: SEV_ORDER[l])
    return worst, [t for l, t in crit if l == worst and l]


def peaks(T, amb):
    """Termal tepe noktaları: bulanıklaştırılmış haritanın yerel en büyükleri (ortam + PEAK_MIN üstü)."""
    s = cv2.GaussianBlur(np.asarray(T, np.float32), (0, 0), 3)
    dil = cv2.dilate(s, np.ones((PEAK_WIN, PEAK_WIN), np.uint8))
    ys, xs = np.where((s >= dil - 1e-4) & (s >= amb + PEAK_MIN))
    out = []
    for x, y in sorted(zip(xs.tolist(), ys.tolist()), key=lambda p: -s[p[1], p[0]]):
        if all((x - a) ** 2 + (y - b) ** 2 > 30 ** 2 for a, b, _ in out):
            out.append((x, y, float(T[max(0, y - 4):y + 5, max(0, x - 4):x + 5].max())))
    return out


def phase_ref(x, y, pk):
    """Faz/sıra karşılaştırması: aynı yatay (ya da dikey) hizada ≥2 başka tepe varsa onların medyanı.
    Eleman tanınmasa da üç fazlı sigorta/klemens/kablo uçlarında dengesizliği yakalar."""
    best = None
    for horiz in (True, False):
        peers = [t for a, b, t in pk if (a, b) != (x, y) and
                 (abs(b - y) <= 20 and 15 < abs(a - x) <= 220 if horiz else abs(a - x) <= 20 and 15 < abs(b - y) <= 220)]
        if len(peers) >= 2 and (best is None or len(peers) > len(best)):
            best = peers
    return float(np.median(best)) if best else None
NO_TEMP = {'device_row', 'mcb_row', 'rcd_row', 'mpcb_row', 'contactor_row', 'relay_row', 'fuse_row', 'capacitor_row'}
TR = {'mcb': 'Otomat (MCB)', 'rcd': 'Kaçak akım rölesi', 'mccb': 'Kompakt şalter', 'acb': 'Hava devre kesici',
      'contactor': 'Kontaktör', 'mpcb': 'Motor koruma şalteri', 'relay': 'Röle', 'special_relay': 'Özel röle',
      'plc': 'PLC / modül', 'vfd': 'Sürücü (VFD)', 'psu': 'Güç kaynağı', 'transformer': 'Trafo', 'fuse': 'Sigorta',
      'switch_disconnector': 'Yük ayırıcı', 'terminal_block': 'Klemens', 'busbar': 'Bara', 'capacitor': 'Kondansatör',
      'reactive_relay': 'Reaktif güç rölesi', 'fan': 'Fan', 'socket': 'Priz', 'current_transformer': 'Akım trafosu',
      'device_row': 'Cihaz sırası', 'mcb_row': 'Otomat sırası', 'contactor_row': 'Kontaktör sırası', 'unknown': 'Tanımsız eleman'}


def sev_color(name):
    return next((c for _, n, c in SEV if n == name), '#9e9e9e')


def find_root(p):
    for q in [p, *p.parents]:
        if any(x.name.startswith('01') and 'PANO' in x.name.upper() for x in q.iterdir() if x.is_dir()):
            return q
    raise SystemExit('Arşiv kökü (01-PANO LİSTELERİ klasörünü içeren) bulunamadı: ' + str(p))


# ---------------------------------------------------------------- tespit
class Detector:
    def __init__(self, weights):
        from ultralytics import YOLO
        self.models = [YOLO(str(ROOT / w)) for w in weights]

    def __call__(self, img):
        per = []
        for m in self.models:
            r = m.predict(img, imgsz=960, conf=0.05 if len(self.models) > 1 else CONF, verbose=False)[0]
            per.append([(m.names[int(c)], b, float(s)) for c, b, s in
                        zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())])
        if len(per) == 1:
            out = per[0]
        else:
            from eval_unmasked import wbf
            out = [p for p in wbf(per) if p[2] >= CONF]
        return sorted(((c, [round(v) for v in b], round(s, 2)) for c, b, s in out), key=lambda t: -t[2])


# ---------------------------------------------------------------- tek çekim analizi
def analyze(path, det):
    z = zipfile.ZipFile(path); names = z.namelist()
    main = max((n for n in names if n.startswith('Images/Main/') and n.endswith('.jpg')), key=lambda n: z.getinfo(n).file_size)
    vis_b = z.read(main); thumb_b = z.read(next(n for n in names if n.startswith('Thumbnails/')))
    vis = Image.open(io.BytesIO(vis_b)).convert('RGB'); W, H = vis.size
    bright = float(np.asarray(vis.convert('L')).mean())
    T, info = is2_temp.temperature(str(path))
    med = float(np.median(T))
    amb = float(np.percentile(T, AMB_PCT))
    al = ta.align(vis_b, thumb_b, T)
    preds = det(vis) if al['status'] != 'uyumsuz' else []
    ta.hot_device_confirm(al, T, [[b[0] * 1280 / W, b[1] * 960 / H, b[2] * 1280 / W, b[3] * 960 / H]
                                  for c, b, s in preds if c not in ta.HOT_EXCLUDE])
    ok = al['status'] == 'kabul'

    def to_ir(b):
        ax, bx, ay, by = al['affine']
        q = [ax * b[0] * 1280 / W + bx, ay * b[1] * 960 / H + by, ax * b[2] * 1280 / W + bx, ay * b[3] * 960 / H + by]
        return [int(np.clip(q[0], 0, 767)), int(np.clip(q[1], 0, 575)), int(np.clip(q[2], 1, 768)), int(np.clip(q[3], 1, 576))]

    dets = []
    for c, b, s in preds:
        d = {'cls': c, 'ad': TR.get(c, c), 'xyxy': b, 'score': s}
        if ok and c not in NO_TEMP:
            q = to_ir(b)
            if q[2] - q[0] > 2 and q[3] - q[1] > 2:
                sub = T[q[1]:q[3], q[0]:q[2]]
                d.update(ir=q, tmax=round(float(sub.max()), 1))
                d['dt'] = round(d['tmax'] - amb, 1)
        dets.append(d)
    # benzer eleman karşılaştırması: aynı türden ≥2 başka eleman varsa onların medyanına fark (NETA "benzer eleman")
    for k, d in enumerate(dets):
        if 'tmax' in d:
            others = [o['tmax'] for j, o in enumerate(dets) if j != k and o['cls'] == d['cls'] and 'tmax' in o]
            if len(others) >= 2:
                d['dt_benzer'] = round(d['tmax'] - float(np.median(others)), 1)
            d['sev'], d['neden'] = judge(d['cls'], d['tmax'], amb, d.get('dt_benzer'))
    # genel sıcaklık yorumlayıcı: termal tepe noktaları (eleman tanınmasa da sessiz kalmaz)
    pk = peaks(T, amb)
    gen_lims = ESIK['siniflar']['_genel']['mutlak']
    spots = []
    for x, y, tmax in pk:
        ref_f = phase_ref(x, y, pk)
        dt_f = round(tmax - ref_f, 1) if ref_f is not None else None
        if tmax < amb + ESIK['ortam']['izle'] and tmax < gen_lims[0] and (dt_f is None or dt_f < ESIK['benzer']['izle']):
            continue
        owner = alt = None
        if ok:
            for di, d in enumerate(dets):
                q = d.get('ir')
                if q and q[0] - 6 <= x <= q[2] + 6 and q[1] - 6 <= y <= q[3] + 6 and (owner is None or d['score'] > dets[owner]['score']):
                    owner = di
            if owner is not None:
                alt = next((di for di, d in enumerate(dets) if di != owner and d.get('ir') and
                            d['ir'][0] - BAND <= x <= d['ir'][2] + BAND and d['ir'][1] - BAND <= y <= d['ir'][3] + BAND), None)
        near = None
        if ok and owner is None:  # sahipsiz: 60 px (IR 768) içindeki en yakın eleman ipucu olarak
            dist = [(max(d['ir'][0] - x, 0, x - d['ir'][2]) ** 2 + max(d['ir'][1] - y, 0, y - d['ir'][3]) ** 2, di)
                    for di, d in enumerate(dets) if d.get('ir')]
            if dist and min(dist)[0] <= 60 ** 2:
                near = min(dist)[1]
        sp = {'x': x, 'y': y, 'tmax': round(tmax, 1), 'dt': round(tmax - amb, 1), 'dt_faz': dt_f, 'owner': owner, 'alt': alt, 'near': near}
        if owner is not None:   # elemana bağlı: o cihazın eşikleri, benzer eleman farkı yoksa faz farkı
            d = dets[owner]
            pd, kind = (d.get('dt_benzer'), 'benzer elemanlardan') if d.get('dt_benzer') is not None else (dt_f, 'aynı hizadaki komşu noktalardan (faz)')
            sp['sev'], sp['neden'] = judge(d['cls'], tmax, amb, pd, kind)
        else:                   # eleman yok: genel kural (mutlak + ortam + faz karşılaştırması)
            sp['sev'], sp['neden'] = judge('_genel', tmax, amb, dt_f, 'aynı hizadaki komşu noktalardan (faz)')
        spots.append(sp)
    spots.sort(key=lambda s: (SEV_ORDER[s['sev']], -s['tmax'])); spots = spots[:8]
    notes = []
    if al['status'] == 'uyumsuz':
        notes.append('Görünür fotoğraf termal kareyle aynı anı göstermiyor (kamera hareketliyken kaydedilmiş). Termal ölçüm geçerli; '
                     'yalnız sıcak bölge kuralı uygulandı, kamera ekran görüntüsü gösteriliyor.')
    elif not ok:
        notes.append('Fotoğraf termal kareye güvenle hizalanamadı; elemanlara sıcaklık atanmadı, yalnız sıcak bölge kuralı uygulandı.')
    if bright < DARK:
        notes.append(f'Görünür fotoğraf karanlık ({bright:.0f}/255); eleman tanıma güvenilmez.')
    sharp = thermal_sharpness(T)
    if sharp < BLUR_T:
        notes.append('Termal görüntü bulanık/odak dışı olabilir; sıcak noktanın sahibi bu karede güvenilir değil.')
    suspect = float(T.min()) > TMIN_PLAUSIBLE
    if suspect:
        notes.insert(0, f'Sıcaklık çözümü şüpheli: karenin en soğuk noktası {float(T.min()):.0f} °C (pano içinde olası değil; kamera '
                        'kalibrasyon anında kaydetmiş olabilir). Sıcaklıklar DOĞRULANMADI, kritiklik verilmedi; kamera ekran görüntüsüne bakın.')
    if info.get('extrapolated'):
        notes.append('Kamera iç sıcaklığı doğrulama aralığı dışında: sıcaklıklar DOĞRULANMADI.')
    return dict(vis=vis, thumb=Image.open(io.BytesIO(thumb_b)).convert('RGB'), T=T, med=round(med, 1), amb=round(amb, 1),
                tmax=round(float(T.max()), 1), tmin=round(float(T.min()), 1), align=al['status'], align_reason=al['reason'],
                dets=dets, spots=spots, notes=notes, emis=info.get('emissivity'), verified=not (info.get('extrapolated') or suspect), suspect=suspect)


# ---------------------------------------------------------------- bulgular
def findings(a):
    """Rapor satırları: elemana bağlı sıcak bölgeler + ΔT eşiğini aşan elemanlar + sahipsiz sıcak bölgeler."""
    out, seen = [], set()
    if a['suspect']:
        return out   # çözüm şüpheli: kritiklik verilmez (not çekim sayfasında)
    for i, sp in enumerate(a['spots'], 1):
        if not sp['sev']:
            continue
        if sp['owner'] is not None:
            if sp['owner'] in seen:
                continue  # aynı elemanın ikinci sıcak noktası: en kötüsü zaten yazıldı
            d = a['dets'][sp['owner']]; seen.add(sp['owner'])
            alt = a['dets'][sp['alt']]['ad'] if sp['alt'] is not None else None
            txt = f"{d['ad']} (#{sp['owner'] + 1}) üzerinde {sp['tmax']} °C: " + '; '.join(sp['neden'])
            if alt:
                txt += f". Hizalama payı içinde komşu {alt} de olabilir"
            out.append(dict(sev=sp['sev'], eleman=d['ad'], no=sp['owner'] + 1, tmax=sp['tmax'], dt=sp['dt'], aciklama=txt + '.'))
        else:
            where = 'eleman tanınamadı' if a['align'] == 'kabul' else 'hizalama olmadığı için eleman belirlenemedi'
            if sp.get('near') is not None:
                nd = a['dets'][sp['near']]
                where = f"eleman kutusu dışında, en yakın {nd['ad']} (#{sp['near'] + 1}); bağlantı/kablo ucu olabilir"
            out.append(dict(sev=sp['sev'], eleman='— (nokta S%d)' % i, no=None, tmax=sp['tmax'], dt=sp['dt'],
                            aciklama=f"Sıcak nokta S{i}: {sp['tmax']} °C, " + '; '.join(sp['neden']) + f" ({where}, genel kural). Yerinde bakılması önerilir."))
    for k, d in enumerate(a['dets']):
        if k not in seen and d.get('sev'):
            out.append(dict(sev=d['sev'], eleman=d['ad'], no=k + 1, tmax=d['tmax'], dt=d['dt'],
                            aciklama=f"{d['ad']} (#{k + 1}) en yüksek {d['tmax']} °C: " + '; '.join(d['neden']) + '.'))
    return sorted(out, key=lambda f: (SEV_ORDER[f['sev']], -f['tmax']))


# ---------------------------------------------------------------- görseller
def draw(a, stem, img_dir):
    f = ImageFont.truetype('arial.ttf', 22); fs = ImageFont.truetype('arial.ttf', 15)
    show_thumb = a['align'] == 'uyumsuz' or a['suspect']
    im = (a['thumb'] if show_thumb else a['vis']).copy(); dr = ImageDraw.Draw(im)
    if not show_thumb:
        for i, d in enumerate(a['dets'], 1):
            if d['cls'] in NO_TEMP:
                continue
            col = sev_color(d.get('sev')) if d.get('sev') else ('#29b6f6' if 'tmax' in d else '#bdbdbd')
            dr.rectangle(d['xyxy'], outline=col, width=3)
            tag = f"{i}" + (f" {d['tmax']:.0f}°" if 'tmax' in d else '')
            tw = dr.textlength(tag, font=f); b = d['xyxy']
            dr.rectangle([b[0], b[1] - 26, b[0] + tw + 8, b[1]], fill=col)
            dr.text((b[0] + 4, b[1] - 25), tag, fill='black', font=f)
    im.thumbnail((880, 660)); im.save(img_dir / f'{stem}_v.jpg', quality=72)
    T = a['T']; lo, hi = float(np.percentile(T, 1)), float(max(np.percentile(T, 99.8), np.percentile(T, 1) + 5))
    th = cv2.applyColorMap(np.clip((T - lo) / (hi - lo) * 255, 0, 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
    th = Image.fromarray(cv2.cvtColor(th, cv2.COLOR_BGR2RGB)); dt = ImageDraw.Draw(th)
    for i, d in enumerate(a['dets'], 1):
        if 'ir' in d:
            dt.rectangle(d['ir'], outline=sev_color(d['sev']) if d.get('sev') else 'white', width=2)
            dt.text((d['ir'][0] + 3, d['ir'][1] + 2), str(i), fill='white', font=fs, stroke_width=2, stroke_fill='black')
    for i, sp in enumerate(a['spots'], 1):
        cl = '#4fc3f7' if sp['owner'] is not None else '#ff5252'
        dt.ellipse([sp['x'] - 13, sp['y'] - 13, sp['x'] + 13, sp['y'] + 13], outline=cl, width=3)
        dt.text((sp['x'] + 15, sp['y'] - 12), f"S{i} {sp['tmax']:.0f}°", fill=cl, font=fs, stroke_width=3, stroke_fill='black')
    # sıcaklık skalası
    bar = np.linspace(255, 0, 576).astype(np.uint8)[:, None].repeat(22, 1)
    bar = Image.fromarray(cv2.cvtColor(cv2.applyColorMap(bar, cv2.COLORMAP_INFERNO), cv2.COLOR_BGR2RGB))
    canvas = Image.new('RGB', (768 + 80, 576), (24, 24, 28)); canvas.paste(th, (0, 0)); canvas.paste(bar, (776, 0))
    dc = ImageDraw.Draw(canvas)
    for frac in (0, .25, .5, .75, 1):
        y = int(frac * 575); dc.text((802, max(0, min(560, y - 8))), f"{hi - frac * (hi - lo):.0f}°", fill='white', font=fs)
    canvas.save(img_dir / f'{stem}_t.jpg', quality=74)


# ---------------------------------------------------------------- HTML
CSS = """
:root{--ink:#16181d;--mut:#5f6673;--line:#e3e5ea;--bg:#fff;--soft:#f6f7f9;--acc:#d84315}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,Segoe UI,Arial,sans-serif;color:var(--ink);background:var(--bg)}
.wrap{max-width:1200px;margin:0 auto;padding:24px max(4vw,16px)}
h1{font-size:34px;line-height:1.1;margin:0 0 6px;letter-spacing:-.02em}h2{font-size:22px;margin:36px 0 10px}
.sub{color:var(--mut)}.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:18px 0}
.kpi{border:1px solid var(--line);border-radius:8px;padding:12px 14px}.kpi b{display:block;font-size:28px;font-variant-numeric:tabular-nums}
.kpi span{color:var(--mut);font-size:13px}.pill{display:inline-block;padding:1px 9px;border-radius:10px;color:#fff;font-size:12.5px;font-weight:600;white-space:nowrap}
.tbl{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
th{background:var(--soft);font-weight:600}td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.pano{border-top:3px solid var(--ink);margin-top:34px;padding-top:10px;break-before:page}
.crumb{color:var(--mut);font-size:13px}.pano h3{font-size:21px;margin:2px 0 4px}
.shot{margin:16px 0 22px;padding:12px;border:1px solid var(--line);border-radius:8px;break-inside:avoid}
.imgs{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.1fr);gap:10px}.imgs img{width:100%;border-radius:4px;display:block}
.cap{font-size:12.5px;color:var(--mut);margin-top:3px}.note{background:#fff8e1;border-left:3px solid #f9a825;padding:5px 10px;margin:6px 0;font-size:13.5px}
.ok{color:#2e7d32}.warn{color:#b26a00}.bars{display:flex;height:14px;border-radius:7px;overflow:hidden;margin:6px 0 2px;background:var(--soft)}
.legend{font-size:13px;color:var(--mut)}a{color:inherit}
@media (max-width:640px){.imgs{grid-template-columns:1fr}h1{font-size:28px}}
@media print{.wrap{padding:0}.shot{border:none}a{text-decoration:none}}
"""


def pill(s):
    return f'<span class="pill" style="background:{sev_color(s)}">{html.escape(s or "Normal")}</span>'


def _src(out, name, embed):
    if not embed:
        return 'img/' + name
    return 'data:image/jpeg;base64,' + base64.b64encode((out / 'img' / name).read_bytes()).decode()


def render_html(out, shots, meta, embed=True):
    e = html.escape
    allf = [(s, f) for s in shots for f in s['findings']]
    cnt = Counter(f['sev'] for _, f in allf)
    panels = defaultdict(list)
    for s in shots:
        panels[(s['group'], s['section'], s['panel'])].append(s)
    al = Counter(s['align'] for s in shots)
    n_el = sum(len([d for d in s['dets'] if d['cls'] not in NO_TEMP]) for s in shots)
    n_t = sum(1 for s in shots for d in s['dets'] if 'tmax' in d)
    k = [(len(panels), 'pano'), (len(shots), 'çekim'), (n_el, 'tespit edilen eleman'), (n_t, 'sıcaklığı okunan eleman'),
         (sum(1 for s in shots if not s.get('verified', True)), 'sıcaklığı doğrulanamayan çekim'), (cnt['Acil'], 'acil bulgu'), (cnt['Öncelikli'], 'öncelikli bulgu'), (cnt['İzle'], 'izlenecek bulgu')]
    tot = max(1, len(shots))
    bars = ''.join(f'<div style="width:{al[x] / tot * 100:.1f}%;background:{c}" title="{x}"></div>'
                   for x, c in (('kabul', '#2e7d32'), ('belirsiz', '#f9a825'), ('uyumsuz', '#9e9e9e')))
    h = [f'<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
         f'<title>Termal Pano Raporu</title><style>{CSS}</style></head><body><div class="wrap">',
         f'<div class="crumb">Fluke Reporter prototip · {e(meta["kapsam"])}</div><h1>Termal pano raporu</h1>',
         f'<div class="sub">{e(meta["tarih_araligi"])} · rapor üretimi {e(meta["uretim"])} · model {e(meta["model"])}</div>',
         '<div class="kpis">' + ''.join(f'<div class="kpi"><b>{v}</b><span>{e(t)}</span></div>' for v, t in k) + '</div>',
         f'<div class="legend">Hizalama: <span class="ok">■ kabul {al["kabul"]}</span> · <span class="warn">■ belirsiz {al["belirsiz"]}</span>'
         f' · ■ fotoğraf uyumsuz {al["uyumsuz"]} — hizalanamayan çekimlerde elemana sıcaklık yazılmaz, sıcak bölge kuralı çalışır.</div>'
         f'<div class="bars">{bars}</div>',
         '<h2>Aksiyon listesi</h2>']
    if allf:
        hdr = '<div class="tbl"><table><tr><th>Kritiklik</th><th>Pano</th><th>Çekim</th><th>Eleman</th><th>Tmax</th><th>ΔT ortam</th><th>Açıklama</th></tr>'
        h.append(hdr)
        izle_open = False
        for s, f in sorted(allf, key=lambda t: (SEV_ORDER[t[1]['sev']], -t[1]['tmax'])):
            if f['sev'] == 'İzle' and not izle_open:
                izle_open = True
                h.append(f'</table></div><details class="izle"><summary>İzlenecek bulgular ({cnt["İzle"]})</summary>' + hdr)
            h.append(f'<tr><td>{pill(f["sev"])}</td><td><a href="#{s["anchor"]}">{e(s["panel"])}</a><br><span class="cap">{e(s["title"] or "")}</span></td>'
                     f'<td>{e(s["file"])}</td><td>{e(f["eleman"])}</td><td class="n">{f["tmax"]} °C</td><td class="n">{f["dt"]:+}</td>'
                     f'<td>{e(f["aciklama"])}</td></tr>')
        h.append('</table></div>' + ('</details>' if izle_open else ''))
    else:
        h.append('<p>Eşik üstü bulgu yok.</p>')
    for (g, sec, pan), ss in sorted(panels.items()):
        worst = min((SEV_ORDER[f['sev']] for s in ss for f in s['findings']), default=3)
        ws = next((n for n, o in SEV_ORDER.items() if o == worst), None)
        h.append(f'<section class="pano"><div class="crumb">{e(g)} › {e(sec)}</div><h3>{e(pan)} {pill(ws)}</h3>'
                 f'<div class="sub">{e(ss[0]["title"] or "Pano adı Excel listesinde eşleşmedi")} · {len(ss)} çekim</div>')
        for s in ss:
            h.append(f'<div class="shot" id="{s["anchor"]}"><b>{e(s["file"])}</b> <span class="cap">· {e(s["date"])} · '
                     f'kare {s["tmin"]}–{s["tmax"]} °C, pano içi ortam ≈{s.get("amb", s["med"])} °C · ε {s["emis"]} · hizalama: {e(s["align"])}</span>'
                     f'<div class="imgs"><div><img src="{_src(out, s["stem"] + "_v.jpg", embed)}" loading="lazy" alt="görünür"><div class="cap">'
                     f'{"Kamera ekranı" if s["align"] == "uyumsuz" or s.get("suspect") else "Görünür fotoğraf, tespit edilen elemanlar"}</div></div>'
                     f'<div><img src="{_src(out, s["stem"] + "_t.jpg", embed)}" loading="lazy" alt="termal"><div class="cap">Termal (°C); S = sıcak nokta (mavi: elemana bağlı, kırmızı: eleman bulunamadı → genel kural)</div></div></div>')
            for n in s['notes']:
                h.append(f'<div class="note">{e(n)}</div>')
            if s['findings']:
                h.append('<div class="tbl"><table><tr><th>Kritiklik</th><th>Eleman</th><th>Tmax</th><th>ΔT ortam</th><th>Açıklama</th></tr>')
                for f in s['findings']:
                    h.append(f'<tr><td>{pill(f["sev"])}</td><td>{e(f["eleman"])}</td><td class="n">{f["tmax"]} °C</td>'
                             f'<td class="n">{f["dt"]:+}</td><td>{e(f["aciklama"])}</td></tr>')
                h.append('</table></div>')
            el = [(i, d) for i, d in enumerate(s['dets'], 1) if 'tmax' in d]
            if el:
                h.append('<details><summary class="cap">Tüm eleman ölçümleri (%d)</summary><div class="tbl"><table><tr><th>No</th><th>Eleman</th>'
                         '<th>Tmax</th><th>ΔT ortam</th><th>ΔT benzer</th><th>Güven</th></tr>' % len(el))
                for i, d in el:
                    h.append(f'<tr><td>{i}</td><td>{e(d["ad"])}</td><td class="n">{d["tmax"]}</td><td class="n">{d["dt"]:+}</td>'
                             f'<td class="n">{"" if d.get("dt_benzer") is None else format(d["dt_benzer"], "+")}</td><td class="n">{d["score"]}</td></tr>')
                h.append('</table></div></details>')
            h.append('</div>')
        h.append('</section>')
    h.append(method_html())
    h.append('</div></body></html>')
    (out / 'rapor.html').write_text(''.join(h), encoding='utf-8')


def method_html():
    e = html.escape; o = ESIK['ortam']; b = ESIK['benzer']
    rows = ''.join(f'<tr><td>{e(TR.get(k, "Eleman bulunamadı (genel kural)" if k == "_genel" else k))}</td>'
                   f'<td class="n">{v["mutlak"][0]}</td><td class="n">{v["mutlak"][1]}</td><td class="n">{v["mutlak"][2]}</td>'
                   f'<td>{"evet" if v["ortam"] else "hayır"}</td><td>{e(v.get("not", ""))}</td><td>{e(v["kaynak"])}</td></tr>'
                   for k, v in ESIK['siniflar'].items())
    src = ''.join(f'<li><b>{e(k)}</b>: {e(v)}</li>' for k, v in ESIK['_kaynaklar'].items())
    return ('<h2>Kritiklik ölçütleri</h2><p class="sub">Her bulgunun seviyesi üç ölçütün en kötüsüdür; gerekçe bulgu satırında yazılıdır. '
            '<b>Eşikler taslaktır</b>, bakım ekibi onayına kadar değiştirilebilir (config/esik_tablosu.json).</p><ol class="sub">'
            f'<li><b>Mutlak sıcaklık</b>, cihaz türüne göre (tablo). Eleman bulunamadığında genel satır kullanılır.</li>'
            f'<li><b>Pano içi ortama fark</b> (NETA ortam sütunu): +{o["izle"]} İzle, +{o["oncelikli"]} Öncelikli, +{o["acil"]} °C Acil. '
            f'Ortam, karenin %{AMB_PCT} yüzdelik sıcaklığından tahmin edilir (IS2 dosyasında ortam ölçümü yok). Normalde sıcak çalışan cihazlarda kullanılmaz.</li>'
            f'<li><b>Benzer eleman / faz farkı</b> (NETA benzer eleman sütunundan uyarlandı): aynı türden diğer elemanların ya da aynı hizadaki '
            f'≥2 komşu sıcak noktanın medyanına göre +{b["izle"]} İzle, +{b["oncelikli"]} Öncelikli, +{b["acil"]} °C Acil. '
            'Eleman tanınmasa da üç fazlı uçlardaki dengesizliği yakalar.</li></ol>'
            '<div class="tbl"><table><tr><th>Eleman türü</th><th>İzle ≥</th><th>Öncelikli ≥</th><th>Acil ≥</th><th>Ortam farkı</th><th>Not</th><th>Kaynak</th></tr>'
            + rows + '</table></div><ul class="sub" style="font-size:13px">' + src + '</ul>'
            '<h2>Yöntem ve sınırlar</h2><ul class="sub">'
            '<li>Sıcaklıklar IS2 içindeki radyometrik veriden okunur (Fluke Connect ekran değerleriyle ort. 0,2 °C fark); emisivite kamera ayarıdır.</li>'
            '<li>Yük durumu IS2 dosyasında yok; ΔT yük altında anlamlıdır (NETA: mümkün olan en yüksek yükte ölçüm).</li>'
            '<li>Elemanlar görünür fotoğraftan yapay zekâ modeliyle bulunur; fotoğraf termal kareye otomatik hizalanır. Hizalama güvenli değilse '
            'elemana sıcaklık yazılmaz, yalnız genel sıcaklık kuralı çalışır.</li><li>Bu bir prototiptir; bulgular yerinde doğrulanmalıdır.</li></ul>')


def render_xlsx(out, shots):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook(); ws = wb.active; ws.title = 'Bulgular'
    hdr = ['Kritiklik', 'Grup', 'Alan', 'Pano', 'Pano adı', 'Dosya', 'Tarih', 'Eleman', 'No', 'Tmax °C', 'ΔT ortam °C', 'Açıklama']
    ws.append(hdr)
    for s in shots:
        for f in s['findings']:
            ws.append([f['sev'], s['group'], s['section'], s['panel'], s['title'], s['file'], s['date'], f['eleman'], f['no'], f['tmax'], f['dt'], f['aciklama']])
            ws.cell(ws.max_row, 1).fill = PatternFill('solid', fgColor=sev_color(f['sev'])[1:])
    w2 = wb.create_sheet('Çekimler')
    w2.append(['Grup', 'Alan', 'Pano', 'Pano adı', 'Dosya', 'Tarih', 'Tmin', 'Tmax', 'Medyan', 'Hizalama', 'Eleman sayısı',
               'Sıcaklığı okunan', 'Bulgu sayısı', 'En yüksek kritiklik', 'Notlar', 'Kaynak'])
    for s in shots:
        worst = min((f['sev'] for f in s['findings']), key=lambda x: SEV_ORDER[x], default=None)
        w2.append([s['group'], s['section'], s['panel'], s['title'], s['file'], s['date'], s['tmin'], s['tmax'], s['med'], s['align'],
                   len([d for d in s['dets'] if d['cls'] not in NO_TEMP]), sum(1 for d in s['dets'] if 'tmax' in d),
                   len(s['findings']), worst or 'Normal', ' | '.join(s['notes']), s['source']])
    for sh in (ws, w2):
        for c in sh[1]:
            c.font = Font(bold=True)
        sh.auto_filter.ref = sh.dimensions; sh.freeze_panes = 'A2'
        for col in sh.columns:
            sh.column_dimensions[col[0].column_letter].width = min(60, max(9, max(len(str(c.value or '')) for c in col[:200]) + 2))
    w3 = wb.create_sheet('Eşik tablosu')
    w3.append(['Eleman türü', 'İzle ≥ °C', 'Öncelikli ≥ °C', 'Acil ≥ °C', 'Ortam farkı kullanılır', 'Not', 'Kaynak'])
    for k, v in ESIK['siniflar'].items():
        w3.append([TR.get(k, 'Genel (eleman yok)' if k == '_genel' else k), *v['mutlak'], 'evet' if v['ortam'] else 'hayır', v.get('not', ''), v['kaynak']])
    w3.append([]); w3.append(['Ortam farkı (NETA)', ESIK['ortam']['izle'], ESIK['ortam']['oncelikli'], ESIK['ortam']['acil']])
    w3.append(['Benzer eleman / faz farkı', ESIK['benzer']['izle'], ESIK['benzer']['oncelikli'], ESIK['benzer']['acil']])
    for k, v in ESIK['_kaynaklar'].items():
        w3.append([k, v])
    wb.save(out / 'rapor.xlsx')


# ---------------------------------------------------------------- ana akış
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('kaynak'); ap.add_argument('--cikti', default='')
    ap.add_argument('--limit', type=int, default=0); ap.add_argument('--ensemble', action='store_true')
    ap.add_argument('--model', default=MODELS[0])
    a = ap.parse_args()
    src = pathlib.Path(a.kaynak).resolve(); root = find_root(src)
    out = pathlib.Path(a.cikti or ROOT / 'ciktilar' / ('rapor_' + src.name.replace(' ', '_'))).resolve(); (out / 'img').mkdir(parents=True, exist_ok=True)
    diag = []
    books = tp.load_catalogues(root, diag)
    strata, _ = tp.inventory(root, diag, out)
    caps = [c for (g, sec), folders in sorted(strata.items()) for f, cs in sorted(folders.items()) for c in cs
            if c.path.resolve().is_relative_to(src)]
    if a.limit:
        caps = caps[:a.limit]
    weights = MODELS if a.ensemble else [a.model]
    det = Detector(weights)
    seen, shots, t0 = {}, [], time.time()
    for i, cap in enumerate(caps):
        try:
            info, dup = tp.read_capture(cap, root, books, seen)
        except Exception as ex:  # noqa: BLE001
            diag.append({'durum': 'Okunamadı', 'yol': str(cap.path.relative_to(root)), 'ayrıntı': repr(ex)}); continue
        if info is None:
            continue  # bayt bayt aynı kopya
        try:
            an = analyze(cap.path, det)
        except Exception as ex:  # noqa: BLE001
            diag.append({'durum': 'Analiz hatası', 'yol': info['source'], 'ayrıntı': repr(ex)}); continue
        stem = f'{len(shots):04d}'
        draw(an, stem, out / 'img')
        s = {k: info[k] for k in ('group', 'section', 'panel', 'title', 'date', 'source')}
        s['date'] = str(s['date'] or '')
        s.update(file=cap.path.name, stem=stem, anchor='c' + stem, **{k: an[k] for k in
                 ('med', 'amb', 'verified', 'suspect', 'tmax', 'tmin', 'align', 'dets', 'spots', 'notes', 'emis')})
        if info['note']:
            s['notes'] = s['notes'] + ['Kimlik/okuma: ' + info['note']]
        s['findings'] = findings(an)
        shots.append(s)
        print(f'{i + 1}/{len(caps)} {s["panel"]} {cap.path.name} hiza={an["align"]} eleman={len(an["dets"])} bulgu={len(s["findings"])}', flush=True)
    dates = sorted(s['date'] for s in shots if s['date'])
    meta = {'kapsam': str(src.relative_to(root)), 'uretim': time.strftime('%d.%m.%Y %H:%M'),
            'tarih_araligi': f'Çekimler {dates[0][:10]} – {dates[-1][:10]}' if dates else '',
            'model': ' + '.join(pathlib.Path(w).parent.parent.name for w in weights)}
    render_html(out, shots, meta); render_xlsx(out, shots); make_pdf(out)
    slim = [{k: v for k, v in s.items()} for s in shots]
    (out / 'rapor.json').write_text(json.dumps({'meta': meta, 'shots': slim, 'diagnostics': diag}, ensure_ascii=False, default=str), encoding='utf-8')
    print(f'{len(shots)} çekim, {time.time() - t0:.0f} s → {out / "rapor.html"}')


EDGE = [pathlib.Path(r'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'),
        pathlib.Path(r'C:/Program Files/Microsoft/Edge/Application/msedge.exe')]


def make_pdf(out):
    """rapor.html → rapor.pdf (Edge başsız yazdırma; katlanır bölümler açık). Edge yoksa atlanır."""
    import subprocess
    edge = next((e for e in EDGE if e.exists()), None)
    if not edge:
        print('Edge bulunamadı; PDF atlandı (HTML tarayıcıdan PDF olarak yazdırılabilir).'); return
    tmp = out / '_yazdir.html'
    tmp.write_text((out / 'rapor.html').read_text(encoding='utf-8').replace('<details class="izle">', '<details open>'), encoding='utf-8')
    subprocess.run([str(edge), '--headless=new', '--disable-gpu', '--no-pdf-header-footer',
                    f'--print-to-pdf={out / "rapor.pdf"}', tmp.resolve().as_uri()], capture_output=True, timeout=600)
    tmp.unlink(missing_ok=True)


def reclassify(s):
    """Kayıtlı ölçümlerden kritikliği güncel config/esik_tablosu.json ile yeniden hesaplar (analizi tekrarlamadan)."""
    amb = s['amb']
    for d in s['dets']:
        if 'tmax' in d:
            d['sev'], d['neden'] = judge(d['cls'], d['tmax'], amb, d.get('dt_benzer'))
    for sp in s['spots']:
        if sp['owner'] is not None:
            d = s['dets'][sp['owner']]
            pd, kind = (d.get('dt_benzer'), 'benzer elemanlardan') if d.get('dt_benzer') is not None else (sp.get('dt_faz'), 'aynı hizadaki komşu noktalardan (faz)')
            sp['sev'], sp['neden'] = judge(d['cls'], sp['tmax'], amb, pd, kind)
        else:
            sp['sev'], sp['neden'] = judge('_genel', sp['tmax'], amb, sp.get('dt_faz'), 'aynı hizadaki komşu noktalardan (faz)')
    s['findings'] = findings(s)


def rerender(out):
    out = pathlib.Path(out); d = json.loads((out / 'rapor.json').read_text(encoding='utf-8'))
    for s in d['shots']:
        reclassify(s)
    (out / 'rapor.json').write_text(json.dumps(d, ensure_ascii=False, default=str), encoding='utf-8')
    render_html(out, d['shots'], d['meta']); render_xlsx(out, d['shots']); make_pdf(out)


if __name__ == '__main__':
    if sys.argv[1:2] == ['--yeniden']:
        rerender(sys.argv[2])
    else:
        main()
