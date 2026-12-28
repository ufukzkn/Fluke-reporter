"""Eleman envanteri kartlarının örnek fotoğrafları: arşivin kendi analizlerinden kendiliğinden seçilir.

Aday: hizalaması kabul edilmiş çekimde, model güveni en az %70, kenarda kesilmeyen, yeterince büyük eleman. Adaylar güven, boy,
netlik ve ışığa göre sıralanır; bir panodan bir fotoğraf alınır. TERCIH: gözle bakılıp seçilen çekimler (arşivde varsa öne geçer).
Sonuç ciktilar/_ornekler altında tutulur, arşiv ya da analizler değişince arkada yenilenir."""
import io
import json
import threading

from rapor_index import OUT, cache_dir, yaz_atomik

D = OUT / '_ornekler'
SURUM = 1
ADET = 4
# Röle küçük ve çoğu karede bulanık; güven puanı da netliği söylemiyor → 32 adaydan gözle seçildi (22.12.2026)
TERCIH = {'relay': ('0195ea', 'ee6a18', '604cb4', 'd5c09f'), 'contactor': ('98a5fd',), 'transformer': ('219825',),
          'current_transformer': ('18eb58',)}
_kilit = threading.Lock()


def adaylar(idx):
    """{eleman türü: [(puan, güven, sha, kutu 0-1, pano)]}, iyi olan önce."""
    pano = {r['sha']: r['pano'] for r in idx.q('SELECT sha, pano FROM dosya WHERE sha IS NOT NULL')}
    T = {}
    for r in idx.q("SELECT sha FROM analiz WHERE hiza='kabul'"):
        s = r['sha']
        if s not in pano:
            continue
        try:
            a = json.loads((cache_dir(s) / 'analiz.json').read_text(encoding='utf-8')); W, H = a['W'], a['H']
        except (OSError, ValueError, KeyError):
            continue
        if a.get('ekran_konum'):   # kutular fotoğrafta değil kamera ekranında
            continue
        for d in a.get('dets') or []:
            tercih = s[:6] in TERCIH.get(d['cls'], ()); g = d.get('score') or 0
            if d['cls'].endswith('_row') or g < .7:
                continue
            x0, y0, x1, y1 = d['xyxy']; w, h = x1 - x0, y1 - y0
            if not tercih and (min(x0, y0) < 8 or x1 > W - 8 or y1 > H - 8 or min(w, h) < 60):
                continue
            puan = g * (.55 + .45 * min(1, (w * h) ** .5 / 260))
            if tercih:
                puan += 10 - TERCIH[d['cls']].index(s[:6])
            T.setdefault(d['cls'], []).append((puan, g, s, [x0 / W, y0 / W, x1 / W, y1 / W], pano[s]))   # y de W'ya bölünür: foto aynı orandadır
    for L in T.values():
        L.sort(key=lambda x: -x[0])
    return T


def _imza(idx, kok):
    r = idx.q('SELECT COUNT(*) n, MAX(olusma) o FROM analiz')[0]; d = idx.q('SELECT COUNT(DISTINCT sha) n FROM dosya')[0]
    return f"{SURUM}|{kok}|{r['n']}|{r['o']}|{d['n']}"


def kayit():
    try:
        return json.loads((D / 'ornek.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def uret(idx, foto, kok):
    """foto(sha) → görünür fotoğrafın JPEG'i (yoksa None)."""
    import cv2
    import numpy as np
    from PIL import Image
    D.mkdir(parents=True, exist_ok=True); imza = _imza(idx, kok); out = {}
    for tur, L in adaylar(idx).items():
        M = []; gor = set()
        for puan, g, s, b, p in L:   # pano başına en iyi aday; en çok 25 fotoğraf açılır
            if p in gor:
                continue
            gor.add(p); j = foto(s)
            if not j:
                continue
            im = Image.open(io.BytesIO(j)).convert('RGB'); W, H = im.size
            x0, y0, x1, y1 = (z * W for z in b)
            q = np.asarray(im.crop((int(x0), int(y0), int(x1) + 1, int(y1) + 1)).convert('L'))
            net = cv2.Laplacian(cv2.resize(q, (160, 160)), cv2.CV_64F).var(); isik = float(q.mean())
            r = min(max(x1 - x0, y1 - y0) * .62, W / 2, H / 2)
            cx, cy = min(max((x0 + x1) / 2, r), W - r), min(max((y0 + y1) / 2, r), H - r)
            kes = im.crop((int(cx - r), int(cy - r), int(cx + r), int(cy + r))).resize((240, 240), Image.LANCZOS)
            M.append((puan if puan >= 5 else puan * min(1, net / 400) ** .4 * (1 if 60 < isik < 200 else .6), g, s, p, kes))
            if len(M) == 25:
                break
        M.sort(key=lambda x: -x[0]); out[tur] = []
        for i, (_, g, s, p, kes) in enumerate(M[:ADET]):
            kes.save(D / f'{tur}_{i}.jpg', quality=85); out[tur].append({'sha': s, 'pano': p, 'guven': round(g, 2)})
    yaz_atomik(D / 'ornek.json', json.dumps({'imza': imza, 'tur': out}, ensure_ascii=False), 5)
    return out


def durum(idx, foto, kok):
    """{tur: {...}, surer}; arşiv değiştiyse yenisini arkada hazırlar, o sırada eskisi gösterilir (başka arşivinki gösterilmez)."""
    k = kayit(); imza = _imza(idx, kok)
    if k.get('imza') != imza and _kilit.acquire(blocking=False):
        def calis():
            try:
                uret(idx, foto, kok)
            except Exception as e:  # noqa: BLE001
                from rapor_index import _kayit
                _kayit(f'ORNEK foto seçilemedi: {type(e).__name__}: {e}')
            finally:
                _kilit.release()
        threading.Thread(target=calis, daemon=True).start()
    ayni = str(k.get('imza', '')).split('|')[:2] == imza.split('|')[:2]
    return {'tur': k.get('tur', {}) if ayni else {}, 'imza': k.get('imza', ''), 'surer': _kilit.locked()}
