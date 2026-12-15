"""Estimate visible-to-preview alignment without using annotated regions."""

import io
import math

import cv2 as cv
import numpy as np
from PIL import Image

WIDTH, HEIGHT = 640, 480
MIN_SIMILARITY = .35
SCALES = tuple(i / 100 for i in range(104, 193, 2))
# Screen graphics in the Fluke thumbnail are excluded from matching.
SCREEN_GRAPHICS = ((0, 0, 640, 58), (0, 304, 239, 378), (190, 74, 500, 143),
                   (601, 48, 640, 459), (0, 448, 640, 480), (295, 213, 346, 264))


def gradient_features(image):
    gray = cv.cvtColor(image.astype(np.float32) / 255, cv.COLOR_RGB2GRAY)
    blurred = cv.GaussianBlur(gray, (0, 0), 1.1)
    gx = cv.Sobel(blurred, cv.CV_32F, 1, 0)
    gy = cv.Sobel(blurred, cv.CV_32F, 0, 1)
    norm = np.sqrt(gx * gx + gy * gy) + 1e-4
    weight = np.minimum(norm / np.quantile(norm, .91), 1)
    return np.stack(((gx * gx - gy * gy) * weight / norm**2, 2 * gx * gy * weight / norm**2), axis=-1)


def rgb(image_bytes):
    with Image.open(io.BytesIO(image_bytes)) as image:
        return np.asarray(image.convert('RGB').resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR))


def _match_score(search, tpl, mask, norm):
    cross = cv.matchTemplate(search, tpl, cv.TM_CCORR)
    energy = cv.matchTemplate(np.sum(search * search, axis=2), mask, cv.TM_CCORR)
    return cross / (np.sqrt(np.maximum(energy, 1)) * norm)


def _search_window(visible_edges, scale, pad_x, pad_y):
    """Ölçeklenmiş görünür kenarların çerçevesinde arama penceresi (tam çözünürlük) ve köşesi."""
    width, height = round(WIDTH * scale), round(HEIGHT * scale)
    frame = cv.copyMakeBorder(cv.resize(visible_edges, (width, height)), pad_y, pad_y, pad_x, pad_x,
                              cv.BORDER_CONSTANT, value=0)
    cx, cy = (width - WIDTH) // 2 + pad_x, (height - HEIGHT) // 2 + pad_y
    x0, y0 = cx - 105, cy - 95
    return frame[y0:cy + 96 + HEIGHT, x0:cx + 106 + WIDTH], x0, y0


def _coarse_window(visible_edges, scale, pad_x, pad_y, f):
    """_search_window'un 1/f çözünürlüklü karşılığı; büyük çerçeve hiç kurulmaz."""
    width, height = round(WIDTH * scale), round(HEIGHT * scale)
    cx, cy = (width - WIDTH) // 2 + pad_x, (height - HEIGHT) // 2 + pad_y
    x0, y0 = cx - 105, cy - 95
    sw, sh = (cx + 106 + WIDTH - x0) // f, (cy + 96 + HEIGHT - y0) // f
    hw, hh = round(width / f), round(height / f)
    img = cv.resize(visible_edges, (hw, hh), interpolation=cv.INTER_AREA)
    ox, oy = round((pad_x - x0) / f), round((pad_y - y0) / f)
    out = np.zeros((sh, sw, 2), np.float32)
    ax, ay, bx, by = max(0, -ox), max(0, -oy), min(hw, sw - ox), min(hh, sh - oy)
    out[oy + ay:oy + by, ox + ax:ox + bx] = img[ay:by, ax:bx]
    return out


# Kaba-ince arama (15.12.2026, oturum hizalama-hafif; varsayılan): önce 1/4 çözünürlükte her 2. ölçek, sonra en iyi 3 ölçek ±1
# komşusuyla tam çözünürlükte ±5 px pencerede. Tam aramadan ~6 kat hızlı. Tüm arşivde (2.945 çekim) 8 çekimde hizalama kararı
# değişti (3 kabul→belirsiz, 4 belirsiz→kabul, 1 belirsiz→uyumsuz; çok tepeli zayıf önizleme eşleşmeleri). Ayarlardaki
# "Hassas hizalama" tam aramayı kullanır (tam=True).
COARSE = dict(f=4, adim=2, K=3, komsu=1, R=5)


def fit_preview(visible, preview, tam=False):
    """Görünür fotoğrafı kamera ekranına (önizleme) eşler. tam=True: eski tam arama (45 ölçek, tam çözünürlük)."""
    visible_edges = gradient_features(rgb(visible))
    thermal_edges = gradient_features(rgb(preview))
    mask = np.ones((HEIGHT, WIDTH), np.float32)
    for x0, y0, x1, y1 in SCREEN_GRAPHICS:
        mask[y0:y1, x0:x1] = 0
    thermal_edges *= mask[..., None]
    norm = np.linalg.norm(thermal_edges)
    if norm < 1e-6:
        return None
    pad_x, pad_y = 160, 125
    if tam:
        aday = {k: None for k in range(len(SCALES))}
    else:
        f, c = COARSE['f'], COARSE
        tpl = cv.resize(thermal_edges, (WIDTH // f, HEIGHT // f), interpolation=cv.INTER_AREA)
        m = (cv.resize(mask, (WIDTH // f, HEIGHT // f), interpolation=cv.INTER_AREA) > .999).astype(np.float32)
        tpl *= m[..., None]
        tn = np.linalg.norm(tpl)
        kaba = []
        for k in range(0, len(SCALES), c['adim']):
            _, sim, _, (x, y) = cv.minMaxLoc(_match_score(_coarse_window(visible_edges, SCALES[k], pad_x, pad_y, f), tpl, m, tn))
            kaba.append((sim, k, f * x, f * y))
        aday = {}
        for sim, k, x, y in sorted(kaba, reverse=True)[:c['K']]:
            for j in range(max(0, k - c['komsu']), min(len(SCALES), k + c['komsu'] + 1)):
                aday.setdefault(j, (x, y))
    best = None
    for k, xy in sorted(aday.items()):
        scale = SCALES[k]
        search, x0, y0 = _search_window(visible_edges, scale, pad_x, pad_y)
        xa = ya = 0
        if xy is not None:   # yalnız kaba tepenin çevresi (±R px)
            R = COARSE['R']
            xa, ya = max(0, xy[0] - R), max(0, xy[1] - R)
            xb, yb = min(210, xy[0] + R + 1), min(190, xy[1] + R + 1)
            search = search[ya:yb + HEIGHT - 1, xa:xb + WIDTH - 1]
        _, similarity, _, (x, y) = cv.minMaxLoc(_match_score(search.copy(), thermal_edges, mask, norm))
        x, y = x + xa, y + ya
        if best is None or similarity > best['similarity']:
            best = {'similarity': similarity, 'scale': scale, 'tx': pad_x - x0 - x, 'ty': pad_y - y0 - y,
                    'boundary': x in (0, 210) or y in (0, 190) or scale in (SCALES[0], SCALES[-1])}
    return best


def map_regions(visible, preview, annotations):
    """Project existing annotations. Return review statuses, with no temperature inference."""
    regions = annotations.get('thermal_candidates', [])
    if not visible or not preview or not regions:
        return {'status': 'Görüntü veya işaret eksik', 'fit': None, 'regions': []}
    ref = annotations['frame_reference']
    fit = fit_preview(visible, preview, tam=True)   # eski pilot yolu: sınır bayrağı karar veriyor, tam arama korunur
    accepted = fit and fit['similarity'] >= MIN_SIMILARITY and not fit['boundary']
    yy, xx = np.ogrid[:HEIGHT, :WIDTH]
    results = []
    for region in regions:
        cx, cy, rx, ry = (v * s for v, s in zip(region['cx_cy_rx_ry'], (WIDTH/ref['width'], HEIGHT/ref['height'])*2))
        thermal = [cx, cy, rx, ry]
        candidates = []
        if accepted and rx > 0 and ry > 0:
            scale, tx, ty = (fit[k] for k in ('scale', 'tx', 'ty'))
            ellipse = ((xx - cx)/rx)**2 + ((yy - cy)/ry)**2 <= 1
            area = int(ellipse.sum())
            for component in annotations.get('visible_regions', []):
                original = [v*s for v,s in zip(component['xyxy'], (WIDTH/ref['width'], HEIGHT/ref['height'])*2)]
                projected = [scale*v+t for v,t in zip(original, (tx,ty)*2)]
                x0, y0 = max(0, math.ceil(projected[0])), max(0, math.ceil(projected[1]))
                x1, y1 = min(WIDTH, math.ceil(projected[2])), min(HEIGHT, math.ceil(projected[3]))
                if area == 0 or x1 <= x0 or y1 <= y0:
                    continue
                overlap = int(ellipse[y0:y1,x0:x1].sum())
                if overlap/area >= .04 and overlap/((x1-x0)*(y1-y0)) >= .12:
                    candidates.append({'id': component['id'], 'label': component['label'], 'status': component['status'],
                                       'xyxy': original, 'overlap_percent': round(overlap/area*100)})
        results.append({'id': region['id'], 'thermal': thermal, 'candidates': candidates})
    return {'status': 'Görsel hizalama adayı' if accepted else 'Elle inceleme gerekli', 'fit': fit, 'regions': results}


def _orient_features(gray, blur):
    g = cv.GaussianBlur(gray.astype(np.float32), (0, 0), blur)
    gx, gy = cv.Sobel(g, cv.CV_32F, 1, 0), cv.Sobel(g, cv.CV_32F, 0, 1)
    norm = np.sqrt(gx * gx + gy * gy) + 1e-4
    weight = np.minimum(norm / np.quantile(norm, .9), 1)
    return np.stack(((gx * gx - gy * gy) * weight / norm**2, 2 * gx * gy * weight / norm**2), axis=-1)


def refine_to_ir(visible, temperature, fit, radius=80):
    """2. aşama: kamera ekranındaki birleşik görüntü (fusion) IR'ye göre paralaks kadar kayık olabilir.
    Ekran eşleşmesiyle (fit) yerleştirilmiş görünür kenarları doğrudan sıcaklık matrisinin kenarlarıyla
    eşleyip ek kaymayı (dx, dy; 640×480 ekran pikseli) bulur. temperature: IR kare °C (herhangi boyut)."""
    vis = np.asarray(Image.open(io.BytesIO(visible)).convert('L').resize((WIDTH, HEIGHT)), np.float32)
    m = np.float32([[fit['scale'], 0, fit['tx']], [0, fit['scale'], fit['ty']]])
    fv = _orient_features(cv.warpAffine(vis, m, (WIDTH, HEIGHT)), 3.0) * \
        cv.warpAffine(np.ones_like(vis), m, (WIDTH, HEIGHT))[..., None]
    t = cv.resize(np.asarray(temperature, np.float32), (WIDTH, HEIGHT))
    t = (t - t.min()) / (np.ptp(t) + 1e-6) * 255
    tpl = _orient_features(t, 1.5)[radius:HEIGHT - radius, radius:WIDTH - radius]
    cross = cv.matchTemplate(fv, tpl, cv.TM_CCORR)
    energy = cv.matchTemplate(np.sum(fv * fv, axis=2), np.ones(tpl.shape[:2], np.float32), cv.TM_CCORR)
    score = cross / (np.sqrt(np.maximum(energy, 1)) * np.linalg.norm(tpl) + 1e-9)
    _, best, _, (x, y) = cv.minMaxLoc(score)
    return {'dx': radius - x, 'dy': radius - y, 'score': float(best), 'score_at_zero': float(score[radius, radius]),
            'boundary': x in (0, 2 * radius) or y in (0, 2 * radius)}


def _t_norm(t, mode):
    """Termal → 0..255. 'ptp': min–maks (tek sıcak nokta kenarları bastırabilir); 'p2p98': %2–%98 kırpma + CLAHE."""
    if mode == 'p2p98':
        lo, hi = np.percentile(t, [2, 98])
        if hi - lo < 1.0:
            lo, hi = float(t.min()), float(t.max())
        u8 = np.clip((t - lo) / (hi - lo + 1e-6) * 255, 0, 255).astype(np.uint8)
        return cv.createCLAHE(clipLimit=2.0, tileGridSize=(6, 6)).apply(u8).astype(np.float32)
    return (t - t.min()) / (np.ptp(t) + 1e-6) * 255


def _vis_norm(vl):
    """Karanlık fotoğrafta (ortalama < 65) gamma + CLAHE (yalnız eşleme özelliği için)."""
    b = float(vl.mean())
    u8 = np.clip(vl, 0, 255).astype(np.uint8)
    if b < 65:
        u8 = np.clip((u8 / 255.0) ** (0.65 if b < 42 else 0.80) * 255, 0, 255).astype(np.uint8)
    return cv.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8)).apply(u8).astype(np.float32)


def direct_to_ir(visible, temperature, widths=range(800, 921, 10), center_x=(580, 700), center_y=(330, 590), margin=12,
                 cands=None, opt=None):
    """Önizlemeye bakmadan görünür fotoğrafı (1280×960'a indirgenmiş) doğrudan sıcaklık kenarlarına eşler.
    IR karesinin görünür fotoğraftaki ayak izi: genişlik W, sol üst (x0, y0). 200 arşiv çekiminde güvenilir
    eşleşmelerde W medyan 850 (830–860), merkez x 643±8, merkez y 387–469 bulundu (yakın çekimde 548 görüldü) (kameranın VLImageInfo'ya
    yazdığı 800 px / 246 / y değeri gerçek paralaksla ilişkisiz). Aralıklar bu dağılımın genişletilmiş hâlidir."""
    opt = opt or {}
    vl = np.asarray(Image.open(io.BytesIO(visible)).convert('L').resize((1280, 960)), np.float32)
    if opt.get('vis'):
        vl = _vis_norm(vl)
    t = cv.resize(np.asarray(temperature, np.float32), (384, 288), interpolation=cv.INTER_AREA)
    t = _t_norm(t, opt.get('tn', 'ptp'))
    tpl = _orient_features(t, 1.2)[margin:288 - margin, margin:384 - margin]
    tn = np.linalg.norm(tpl)
    best = None
    for W in widths:
        f = 384 / W
        fv = _orient_features(cv.resize(vl, (round(1280 * f), round(960 * f)), interpolation=cv.INTER_AREA), 1.2)
        cross = cv.matchTemplate(fv, tpl, cv.TM_CCORR)
        energy = cv.matchTemplate(np.sum(fv * fv, axis=2), np.ones(tpl.shape[:2], np.float32), cv.TM_CCORR)
        score = cross / (np.sqrt(np.maximum(energy, 1)) * tn + 1e-9)
        ys, xs = np.mgrid[:score.shape[0], :score.shape[1]]
        x0, y0 = (xs - margin) / f, (ys - margin) / f
        ok = ((x0 + W / 2 >= center_x[0]) & (x0 + W / 2 <= center_x[1]) &
              (y0 + W * .375 >= center_y[0]) & (y0 + W * .375 <= center_y[1]))
        score = np.where(ok, score, -1)
        if cands is not None:   # merkez y'nin 30 px'lik dilimlerinde en iyi tepe (ikincil yöntem için)
            cyb = ((y0 + W * .375) // 30).astype(int)
            for b in np.unique(cyb[ok]):
                s = np.where(cyb == b, score, -1); jj, ii = np.unravel_index(s.argmax(), s.shape)
                if s[jj, ii] > cands.get(b, {'score': -2})['score']:
                    cands[b] = {'score': float(s[jj, ii]), 'W': W, 'x0': float(x0[jj, ii]), 'y0': float(y0[jj, ii])}
        j, i = np.unravel_index(score.argmax(), score.shape)
        if best is None or score[j, i] > best['score']:
            far = np.hypot(ys - j, xs - i) > 22 if opt.get('m2') else np.abs(ys - j) > 12   # m2: 2B maske (tepenin omzu ikinci tepe sayılmaz)
            second = float(np.where(far, score, -1).max())
            best = {'score': float(score[j, i]), 'second': second, 'W': W, 'x0': float(x0[j, i]), 'y0': float(y0[j, i])}
    return best


# 200 arşiv çekiminin güvenilir 78 eşleşmesinde ayak izi merkezi: y medyan ~432 (yarısı 405–458), x 645±15.
PRIOR_CY, PRIOR_CY_BAND, PRIOR_CX, PRIOR_CX_BAND, PRIOR_K = 432, 40, 645, 25, .002


def fallback_pick(cands):
    """İkincil yöntem: dilim tepeleri arasından, tipik kamera geometrisinden uzaklığa ceza vererek seç.
    Puan = eşleşme − PRIOR_K × (bandın dışına taşan px). Pano yüzündeki tekrar eden yatay yapılar (raylar,
    kanallar) yüzünden iki tepe neredeyse berabere kaldığında çoğu zaman doğru olanı tipik konumdaki tepe."""
    def pen(c):
        cy, cx = c['y0'] + c['W'] * .375, c['x0'] + c['W'] / 2
        return PRIOR_K * (max(0, abs(cy - PRIOR_CY) - PRIOR_CY_BAND) + max(0, abs(cx - PRIOR_CX) - PRIOR_CX_BAND))
    ranked = sorted(({**c, 'adj': c['score'] - pen(c)} for c in cands.values()), key=lambda c: -c['adj'])
    if not ranked:
        return None
    top = ranked[0]; cy = lambda c: c['y0'] + c['W'] * .375
    # ikinci aday: aynı tepenin komşu dilimi değil, en az 30 px uzaktaki farklı bir tepe
    top['adj_second'] = max((c['adj'] for c in ranked[1:] if abs(cy(c) - cy(top)) > 30), default=-1)
    return top


def _affine_768(fit=None, ref=None, direct=None):
    """IR 768×576 düzlemine eksen hizalı dönüşüm: u = ax·X + bx, v = ay·Y + by (X, Y: 1280×960 görünür piksel)."""
    if direct:
        a = 768 / direct['W']
        return a, -direct['x0'] * a, a, -direct['y0'] * a
    a = .6 * fit['scale']
    return a, 1.2 * (fit['tx'] + ref['dx']), a, 1.2 * (fit['ty'] + ref['dy'])


# 10.12.2026 varsayılanı (tools/hiza_deney.py varyant D; 372 çekim: 80 belirsizden 20 yeni kabul, gözle 16 doğru / 3 belirsiz /
# 0 yanlış; 250 kabulden 2 kayıp, kalanların konumu medyan 1,5 px değişti): 2B ikinci-tepe maskesi, termalde %2–%98 + CLAHE,
# karanlık fotoğrafta gamma + CLAHE, tekil tepe eşiği .20 / fark .04 (önceki: maske yok, min–maks, .25 / .05).
VARSAYILAN = {'m2': True, 'tn': 'p2p98', 'vis': True}


def align(visible, preview, temperature, agree_px=25, min_score=.10, strong=.20, margin=.04, fb_margin=.02, opt=None, erken=True, hassas=False):
    """Hizalama kararı. Dönüşüm her zaman doğrudan IR eşlemesinden (direct_to_ir) gelir; ölçeği gerçek
    ayak izine göre bulur. Önizleme yöntemi (fit_preview + refine_to_ir) kameranın 800 px varsayımını
    taşıdığı için kenarlarda sistematik ~%6 ölçek hatası yapar; bu yüzden yalnız bağımsız tanık olarak,
    kare merkezinde (ölçekten etkilenmeyen nokta) karşılaştırılır.
    'kabul': merkezde iki yöntem agree_px içinde uyuşuyor, ya da doğrudan eşleşme güçlü (≥ strong) ve tekil
    (ikinci tepeden ≥ margin yüksek). Aksi 'belirsiz': elemana sıcaklık yazılmaz, yalnız statik kural.
    erken (15.12.2026): doğrudan eşleşme güçlü ve tekilse karar her durumda 'kabul' ve dönüşüm doğrudan eşlemeden geldiği
    için önizleme tanığı (fit_preview, işlemcide ~2,5 s) hiç hesaplanmaz; fit/ref/disagreement None kalır (yalnız tanılama).
    Tüm arşivde (2.945 çekim) 1.640 çekimde devreye girdi, karar/dönüşüm/bulgu farkı 0. erken=False: eski davranış.
    hassas: önizleme tanığı tam aramayla (yavaş, eski davranış); varsayılan kaba-ince arama."""
    if opt is None:
        opt = VARSAYILAN
    cands = {}
    direct = direct_to_ir(visible, temperature, cands=cands, opt=opt)
    B = _affine_768(direct=direct)
    out = {'fit': None, 'ref': None, 'direct': direct, 'status': 'belirsiz', 'affine': None, 'disagreement': None, 'reason': ''}
    if erken and direct['score'] >= strong and direct['score'] - direct['second'] >= margin:
        out.update(status='kabul', affine=B, reason='doğrudan eşleşme güçlü ve tekil')
        return out
    fit = fit_preview(visible, preview, tam=hassas)
    ref = refine_to_ir(visible, temperature, fit) if fit else None
    out.update(fit=fit, ref=ref)
    if fit and ref:
        A = _affine_768(fit, ref)
        d = float(np.hypot(A[0] * 640 + A[1] - B[0] * 640 - B[1], A[2] * 480 + A[3] - B[2] * 480 - B[3]))
        out['disagreement'] = round(d, 1)
        if d <= agree_px and direct["score"] >= min_score:
            out.update(status='kabul', affine=B, reason='iki yöntem merkezde uyuştu')
    if out['status'] != 'kabul' and direct['score'] >= strong and direct['score'] - direct['second'] >= margin:
        out.update(status='kabul', affine=B, reason='doğrudan eşleşme güçlü ve tekil')
    # Fotoğraf başka an: kamera görünür fotoğrafı termal kareden önce/sonra, hareket hâlinde kaydedebiliyor.
    # Belirti: fotoğraf ne kamera ekranına ne IR kenarlarına benziyor. 200 rastgele çekimde %9 (gözle 8/8 doğrulandı).
    # Bu çekimlerde termal ölçüm sağlam; eleman tanıma fotoğraftan yapılamaz, raporda kamera ekranı gösterilmeli.
    if out['status'] != 'kabul' and (not fit or fit['similarity'] < .2) and direct['score'] < .12:
        out.update(status='uyumsuz', reason='görünür fotoğraf termal kareyle aynı anı göstermiyor (kamera hareketliyken kaydedilmiş)')
    # İkincil öneri: yalnız 'belirsiz' karede (uyumsuzda boşa çalışmaz). Otomatik eleman ataması yapılmaz;
    # raporda "aday hizalama" olarak gözden geçirmeye sunulur.
    if out['status'] == 'belirsiz':
        fb = fallback_pick(cands)
        if fb and fb['adj'] >= min_score and fb['adj'] - fb['adj_second'] >= fb_margin:
            out['fallback'] = fb; out['fallback_affine'] = _affine_768(direct=fb)
    return out


# --- Sıcak-cihaz teyidi (02.12.2026) ---------------------------------------------------------------
# Sıcak kütlenin tespit edilen cihaz kutularına en çok düştüğü dönüşüm, tek başına zayıf bir konum bulucu
# (kabul edilmiş 110 çekimin yalnız 27'sinde ana yöntemle 25 px içinde; aday hakemi olarak 36'da 10 doğru).
# Ama BAĞIMSIZ bir tanık: 'belirsiz' karede ana tepe ya da ikincil aday ile uyuşursa (200 çekimde 5/54, gözle 5/5 doğru)
# kare kabul edilir. Sıra/bara/klemens kutuları kullanılmaz (geniş, ısıyı yapay toplar).
HOT_EXCLUDE = {'device_row', 'mcb_row', 'rcd_row', 'mpcb_row', 'contactor_row', 'relay_row', 'fuse_row', 'capacitor_row',
               'busbar', 'terminal_block'}


def hot_device_surface(temperature, boxes, widths=range(800, 921, 10), center_x=(580, 700), center_y=(330, 590),
                       margin=12, dt=4.0):
    """boxes: görünür 1280×960 düzleminde [x0, y0, x1, y1]. Döner {frac, W, x0, y0, mass} ya da None."""
    t = cv.resize(np.asarray(temperature, np.float32), (384, 288), interpolation=cv.INTER_AREA)
    h = np.clip(t - (np.median(t) + dt), 0, None)[margin:288 - margin, margin:384 - margin]
    tot = float(h.sum())
    if tot <= 0 or not boxes:
        return None
    mask = np.zeros((960, 1280), np.float32)
    for x0, y0, x1, y1 in boxes:
        mask[max(0, int(y0)):int(y1), max(0, int(x0)):int(x1)] = 1
    best = None
    for W in widths:
        f = 384 / W
        m = cv.resize(mask, (round(1280 * f), round(960 * f)), interpolation=cv.INTER_AREA)
        s = cv.matchTemplate(m, h, cv.TM_CCORR) / tot
        ys, xs = np.mgrid[:s.shape[0], :s.shape[1]]
        X0, Y0 = (xs - margin) / f, (ys - margin) / f
        ok = ((X0 + W / 2 >= center_x[0]) & (X0 + W / 2 <= center_x[1]) &
              (Y0 + W * .375 >= center_y[0]) & (Y0 + W * .375 <= center_y[1]))
        s = np.where(ok, s, -1); j, i = np.unravel_index(s.argmax(), s.shape)
        if best is None or s[j, i] > best['frac']:
            best = {'frac': float(s[j, i]), 'W': W, 'x0': float(X0[j, i]), 'y0': float(Y0[j, i]), 'mass': tot}
    return best


def hot_device_confirm(al, temperature, boxes, agree_px=25, min_mass=2000):
    """align() sonucu 'belirsiz' ise ve sıcak-cihaz konumu ana tepe ya da ikincil adayla uyuşuyorsa kabul eder (yerinde günceller)."""
    if al['status'] != 'belirsiz':
        return al
    h = hot_device_surface(temperature, boxes)
    if not h or h['mass'] < min_mass:
        return al
    c = lambda d: np.array([d['x0'] + d['W'] / 2, d['y0'] + d['W'] * .375])
    for name, d in (('ana tepe', al['direct']), ('ikincil aday', al.get('fallback'))):
        if d and np.hypot(*(c(h) - c(d))) <= agree_px:
            al.update(status='kabul', affine=_affine_768(direct=d), hot_device=h,
                      reason=f'sıcak-cihaz teyidi: ısının cihaz kutularına düştüğü konum {name} ile uyuştu')
            return al
    al['hot_device'] = h
    return al
