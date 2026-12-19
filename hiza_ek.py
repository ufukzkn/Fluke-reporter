"""Hizalamada üçüncü kademe (M4_PLUS; Antigravity deneyi tools/hiza_kalanlar_deney.py'den taşındı, 19.12.2026).

align() ve tanıklı ikinci deneme (thermal_alignment.witness_retry) sonrası hâlâ kabul edilmeyen çekimlerde sırayla:
  R1 epipolar : kameranın iki merceği üst üste → görünür/termal arası yatay kayma ~0, dikey ≤ ~60 px. Arama bu fiziksel
                tüple sınırlanır (yan sütuna atlama olmaz); gerekirse çok ölçekli + yerel kontrastlı (LCN) özelliklerle.
  R2 karanlık : karanlık fotoğrafta gölge açma (gamma) + CLAHE, sonra R1 ile aynı karar.
  R3 bulanık  : hafif bulanık (0,10 ≤ netlik < 0,20) fotoğrafta önizlemeyi aynı oranda yumuşatıp kaba ölçekle eşleme.
  R4 düz      : soğuk/düz termalde kamera ekranının (IR-Fusion) 5 bölgede çok yüksek tutarlılığına dayanan izdüşüm.
Kararlar deneyle birebir; tek fark: bu kademede sıcak-cihaz teyidi kullanılmaz (deneyde gözle tek yanlış kabul
U3-TR24ADP11/IR_00624 bu yoldan geliyordu; sıcak-cihaz teyidi ikinci denemede iç bölge kapısıyla zaten yapılıyor).
Bu kademeden gelen kabuller 'ucuncu_deneme': True taşır.
"""
from __future__ import annotations

import io
import math

import cv2 as cv
import numpy as np
from PIL import Image

import thermal_alignment as ta


# ---- özellik ve skor piramidi ----
def orient_ms(gray, blurs=(1.2, 2.8), weights=(0.55, 0.45), lcn=False):
    gray = gray.astype(np.float32)
    acc = np.zeros((*gray.shape, 2), np.float32)
    for b, w in zip(blurs, weights):
        g = cv.GaussianBlur(gray, (0, 0), b)
        gx, gy = cv.Sobel(g, cv.CV_32F, 1, 0), cv.Sobel(g, cv.CV_32F, 0, 1)
        norm = np.sqrt(gx * gx + gy * gy) + 1e-4
        if lcn:
            small = cv.resize(norm * norm, (max(4, gray.shape[1] // 4), max(4, gray.shape[0] // 4)), interpolation=cv.INTER_AREA)
            loc_s = cv.GaussianBlur(small, (0, 0), 4.0)
            loc = np.sqrt(np.maximum(cv.resize(loc_s, (gray.shape[1], gray.shape[0]), interpolation=cv.INTER_LINEAR), 0.0))
            denom = np.maximum(loc * 1.8, float(np.quantile(norm, 0.75))) + 1e-4
            wt = np.minimum(norm / denom, 1.0)
        else:
            wt = np.minimum(norm / (float(np.quantile(norm, 0.90)) + 1e-4), 1.0)
        nsq = norm * norm
        acc += w * np.stack(((gx * gx - gy * gy) * wt / nsq, 2.0 * gx * gy * wt / nsq), axis=-1)
    return acc


def build_score_pyramid(vl_1280_proc, t_384_norm, widths=range(800, 921, 10), margin=12, feat_fn=None, precalc_vis_feat=False):
    tpl_full = ta._orient_features(t_384_norm, 1.2) if feat_fn is None else feat_fn(t_384_norm, True)
    tpl = tpl_full[margin:288 - margin, margin:384 - margin]
    tn = float(np.linalg.norm(tpl))
    ones_tpl = np.ones(tpl.shape[:2], np.float32)
    fv_base = None
    if precalc_vis_feat and feat_fn is not None:
        fv_base = feat_fn(cv.resize(vl_1280_proc, (640, 480), interpolation=cv.INTER_AREA), False)
    pyr = []
    for W in widths:
        f = 384.0 / W
        tw, th = round(1280 * f), round(960 * f)
        if fv_base is not None:
            fv = cv.resize(fv_base, (tw, th), interpolation=cv.INTER_AREA)
        else:
            vl_s = cv.resize(vl_1280_proc, (tw, th), interpolation=cv.INTER_AREA)
            fv = ta._orient_features(vl_s, 1.2) if feat_fn is None else feat_fn(vl_s, False)
        cross = cv.matchTemplate(fv, tpl, cv.TM_CCORR)
        energy = cv.matchTemplate(np.sum(fv * fv, axis=2), ones_tpl, cv.TM_CCORR)
        pyr.append((int(W), f, cross / (np.sqrt(np.maximum(energy, 1.0)) * tn + 1e-9)))
    return pyr


def prep_vis_mid_clahe(vl_1280):
    b_mid = float(vl_1280[240:720, 320:960].mean())
    u8 = np.clip(vl_1280, 0, 255).astype(np.uint8)
    if b_mid < 85:
        gam = 0.68 if b_mid < 45 else 0.82
        u8 = np.clip((u8 / 255.0) ** gam * 255, 0, 255).astype(np.uint8)
    return cv.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8)).apply(u8).astype(np.float32)


def dark_shadow_lift(vis_b, bright_merkez):
    im = cv.imdecode(np.frombuffer(vis_b, np.uint8), cv.IMREAD_COLOR)
    lab = cv.cvtColor(cv.GaussianBlur(im, (0, 0), 0.75), cv.COLOR_BGR2LAB)
    L = lab[..., 0].astype(np.float32)
    bm = max(14.0, min(120.0, float(bright_merkez)))
    gamma = float(np.clip(math.log(0.43) / math.log(bm / 255.0), 0.38, 0.72))
    lab[..., 0] = cv.createCLAHE(clipLimit=2.6, tileGridSize=(8, 8)).apply(np.clip(((L / 255.0) ** gamma) * 255.0, 0, 255).astype(np.uint8))
    return cv.imencode('.jpg', cv.cvtColor(lab, cv.COLOR_LAB2BGR), [cv.IMWRITE_JPEG_QUALITY, 94])[1].tobytes()


def preview_clahe(thumb_b):
    lab = cv.cvtColor(cv.imdecode(np.frombuffer(thumb_b, np.uint8), cv.IMREAD_COLOR), cv.COLOR_BGR2LAB)
    lab[..., 0] = cv.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(lab[..., 0])
    return cv.imencode('.jpg', cv.cvtColor(lab, cv.COLOR_LAB2BGR), [cv.IMWRITE_JPEG_QUALITY, 94])[1].tobytes()


def _bolge(ve, te, fit):
    mask = np.ones((ta.HEIGHT, ta.WIDTH), np.float32)
    for x0, y0, x1, y1 in ta.SCREEN_GRAPHICS:
        mask[y0:y1, x0:x1] = 0.0
    return ta._quad_consistency(ve, te, mask, fit)


# ---- epipolar geometri ----
def fit_to_ir_prior(fit):
    """160 yüksek güvenli kabulden kalibre: W = 1,0625·1280/ölçek; cx yatay paralaks ~0; cy dikey +13,4 px."""
    sc = fit['scale']
    return 1.0625 * (1280.0 / sc), 2.0 * (320.0 - fit['tx']) / sc + 0.6, 2.0 * (240.0 - fit['ty']) / sc + 13.4


def refine_epipolar(vis_640_norm, t_640_norm, fit, max_dx=14, max_dy=58, margin=28, blurs=(1.4, 2.8), weights=(0.5, 0.5)):
    sc = fit['scale'] * (800.0 / 850.0)
    xc = (320.0 - fit['tx']) / fit['scale']
    yc = (240.0 - fit['ty']) / fit['scale']
    tx_c, ty_c = 320.0 - sc * xc, 240.0 - sc * yc
    Px, Py = max_dx, max_dy
    m = np.float32([[sc, 0.0, tx_c + Px - margin], [0.0, sc, ty_c + Py - margin]])
    out_w, out_h = (ta.WIDTH - 2 * margin) + 2 * Px, (ta.HEIGHT - 2 * margin) + 2 * Py
    warped = cv.warpAffine(vis_640_norm, m, (out_w, out_h))
    wmask = cv.warpAffine(np.ones_like(vis_640_norm), m, (out_w, out_h))
    fv = orient_ms(warped, blurs=blurs, weights=weights) * (wmask > 0.99)[..., None]
    tpl = orient_ms(t_640_norm, blurs=blurs, weights=weights)[margin:ta.HEIGHT - margin, margin:ta.WIDTH - margin]
    cross = cv.matchTemplate(fv, tpl, cv.TM_CCORR)
    energy = cv.matchTemplate(np.sum(fv * fv, axis=2), np.ones(tpl.shape[:2], np.float32), cv.TM_CCORR)
    score = cross / (np.sqrt(np.maximum(energy, 1.0)) * float(np.linalg.norm(tpl)) + 1e-9)
    _, best, _, (x, y) = cv.minMaxLoc(score)
    dx, dy = Px - x, Py - y
    a = 0.6 * sc
    return {'dx': dx, 'dy': dy, 'score': float(best), 'A': (a, 1.2 * (tx_c + dx), a, 1.2 * (ty_c + dy)),
            'boundary': y in (0, 2 * Py), 'boundary_x': x in (0, 2 * Px)}


def pick_2d_nms(pyr, center_x=(580, 700), center_y=(330, 590), margin=12, prior_lam=0.008, epi_prior=None, top_k=14, nms_px=20.0):
    best, raw_peaks = None, []
    for W, f, raw_score in pyr:
        if epi_prior is not None and abs(W - epi_prior[0]) > 25.0:
            continue
        ys, xs = np.mgrid[:raw_score.shape[0], :raw_score.shape[1]]
        x0, y0 = (xs - margin) / f, (ys - margin) / f
        cx_g, cy_g = x0 + W / 2.0, y0 + W * 0.375
        ok = (cx_g >= center_x[0]) & (cx_g <= center_x[1]) & (cy_g >= center_y[0]) & (cy_g <= center_y[1])
        if epi_prior is not None:
            ok = ok & (np.abs(cx_g - epi_prior[1]) <= 18.0) & (np.abs(cy_g - epi_prior[2]) <= 62.0)
        if not np.any(ok):
            continue
        if prior_lam > 0.0:
            pen = prior_lam * (np.maximum(0.0, np.abs(W - 850.0) - 15.0) / 25.0 + np.maximum(0.0, np.abs(cx_g - 646.0) - 15.0) / 22.0 +
                               np.maximum(0.0, np.abs(cy_g - 444.0) - 25.0) / 34.0)
            if epi_prior is not None:
                pen = pen + 0.006 * (np.abs(cx_g - epi_prior[1]) / 12.0 + np.abs(W - epi_prior[0]) / 18.0)
            eff_score = np.where(ok, raw_score - pen, -1.0)
        else:
            eff_score = np.where(ok, raw_score, -1.0)
        work = eff_score.copy()
        for _ in range(4):
            j, i = np.unravel_index(work.argmax(), work.shape)
            val = float(work[j, i])
            if val <= -0.5:
                break
            far = np.hypot(ys - j, xs - i) > 18
            cand = {'eff': val, 'second_eff': float(np.where(far, eff_score, -1.0).max()),
                    'score': float(raw_score[j, i]), 'second': float(np.where(far, np.where(ok, raw_score, -1.0), -1.0).max()),
                    'W': int(W), 'x0': float(x0[j, i]), 'y0': float(y0[j, i]), 'cx': float(cx_g[j, i]), 'cy': float(cy_g[j, i])}
            raw_peaks.append(cand)
            if best is None or val > best['eff']:
                best = cand
            work = np.where(np.hypot(ys - j, xs - i) > 14, work, -1.0)
    raw_peaks.sort(key=lambda c: -c['eff'])
    nms_list = []
    for c in raw_peaks:
        if any(math.hypot(c['cx'] - k['cx'], c['cy'] - k['cy']) < nms_px and abs(c['W'] - k['W']) <= 20 for k in nms_list):
            continue
        nms_list.append(c)
        if len(nms_list) >= top_k:
            break
    return best, nms_list


def _sinirda(d, center_x=(580, 700), center_y=(330, 590), tol=5.0):
    cx, cy = d['x0'] + d['W'] / 2.0, d['y0'] + d['W'] * 0.375
    return cx <= center_x[0] + tol or cx >= center_x[1] - tol or cy <= center_y[0] + tol or cy >= center_y[1] - tol


def _merkez_uzaklik(A, c):
    B = ta._affine_768(direct=c)
    return float(np.hypot(A[0] * 640.0 + A[1] - (B[0] * 640.0 + B[1]), A[2] * 480.0 + A[3] - (B[2] * 480.0 + B[3]))), B


# ---- kararlar (deneyle birebir; sıcak-cihaz teyidi yok) ----
def decide_epipolar(pyr_raw, pyr_ms_fn, vis_640, t_640, fit, q4, core, sharp_t, etiket, strict_blur=False, scaled_direct=False):
    d_std, _ = pick_2d_nms(pyr_raw, prior_lam=0.008)
    al = {'status': 'belirsiz', 'affine': None, 'reason': '', 'direct': d_std, 'fit': fit, 'disagreement': None}
    if d_std is None:
        return al
    if not strict_blur:
        raw_marj, eff_marj = d_std['score'] - d_std['second'], d_std['eff'] - d_std['second_eff']
        if d_std['score'] >= (0.245 if scaled_direct else 0.20) and eff_marj >= (0.054 if scaled_direct else 0.04):
            if (not scaled_direct and (raw_marj >= 0.040 or d_std['score'] >= 0.24)) or ta._core_ok(fit, q4, core):
                if not (scaled_direct and fit and fit['similarity'] >= 0.22 and q4 < 0.15 and d_std['score'] < 0.29):
                    al.update(status='kabul', affine=ta._affine_768(direct=d_std), reason=f'{etiket}: doğrudan eşleşme güçlü ve tekil')
                    return al
    min_fit, min_q4, min_core, max_agree = (0.34, 0.22, 0.20, 18.0) if strict_blur else (0.23, 0.16, 0.10, 25.0)
    if fit and not fit.get('boundary') and fit['similarity'] >= min_fit and q4 >= min_q4 and (core >= min_core or (not strict_blur and ta._core_ok(fit, q4, core))):
        epi_p = fit_to_ir_prior(fit)
        d_epi, c_epi = pick_2d_nms(pyr_raw, prior_lam=0.008, epi_prior=epi_p)
        repi = refine_epipolar(vis_640, t_640, fit, blurs=(1.8, 3.6) if (sharp_t < 0.020 or strict_blur) else (1.4, 2.8))
        if not repi['boundary'] and d_epi is not None:
            for c in c_epi:
                if c['score'] < (0.115 if strict_blur else 0.095):
                    continue
                if c['score'] < (0.135 if strict_blur else 0.125) and not (fit['similarity'] >= 0.35 and q4 >= 0.24 and core >= 0.18 and repi['score'] >= 0.10):
                    continue
                if repi['score'] < 0.105 and fit['similarity'] < 0.36:
                    continue
                if _sinirda(c, tol=3.0) and fit['similarity'] < 0.38:
                    continue
                dist, B = _merkez_uzaklik(repi['A'], c)
                if dist <= max_agree:
                    al.update(status='kabul', direct=c, affine=B, disagreement=round(dist, 1), reason=f'{etiket}: epipolar tüp çoklu-tepe uzlaşması')
                    return al
        if pyr_ms_fn is not None:
            d_ms, c_ms = pick_2d_nms(pyr_ms_fn(), prior_lam=0.008, epi_prior=epi_p)
            repi_c = refine_epipolar(vis_640, t_640, fit, blurs=(2.2, 4.4), weights=(0.5, 0.5))
            for rw in (repi, repi_c):
                if rw['boundary'] or d_ms is None:
                    continue
                for c in c_ms:
                    if c['score'] < (0.14 if strict_blur else 0.12):
                        continue
                    if c['score'] < 0.16 and not (fit['similarity'] >= 0.36 and q4 >= 0.25 and core >= 0.20 and rw['score'] >= 0.105):
                        continue
                    if rw['score'] < 0.11 and fit['similarity'] < 0.38:
                        continue
                    if _sinirda(c, tol=3.0) and fit['similarity'] < 0.40:
                        continue
                    dist, B = _merkez_uzaklik(rw['A'], c)
                    if dist <= max_agree:
                        al.update(status='kabul', direct=c, affine=B, disagreement=round(dist, 1), reason=f'{etiket}: çok-ölçekli LCN epipolar uzlaşma')
                        return al
    if not strict_blur and pyr_ms_fn is not None and (not fit or fit['similarity'] < 0.23):
        d0, _ = pick_2d_nms(pyr_ms_fn(), prior_lam=0.008)
        if d0 and d0['score'] >= 0.255 and (d0['eff'] - d0['second_eff']) >= 0.055 and not _sinirda(d0, tol=4.0):
            al.update(status='kabul', direct=d0, affine=ta._affine_768(direct=d0), reason=f'{etiket}: saf-termal ekranda güçlü çok-ölçekli doğrudan eşleşme')
    return al


def decide_flat(pyr_raw, vis_640, t_640, fit, q4, core, sharp_t, t_span):
    al = {'status': 'belirsiz', 'affine': None, 'reason': '', 'direct': None, 'fit': fit, 'disagreement': None}
    if not (sharp_t < 0.020 or t_span < 5.5) or not fit or fit.get('boundary') or fit['similarity'] < 0.45 or q4 < 0.32 or core < 0.32:
        return al
    w_est, cx_est, cy_est = fit_to_ir_prior(fit)
    if not (805.0 <= w_est <= 905.0 and 595.0 <= cx_est <= 692.0 and 345.0 <= cy_est <= 560.0):
        return al
    repi = refine_epipolar(vis_640, t_640, fit, max_dx=10, max_dy=48, blurs=(2.2, 4.5))
    _, c_epi = pick_2d_nms(pyr_raw, prior_lam=0.010, epi_prior=(w_est, cx_est, cy_est))
    if not repi['boundary'] and repi['score'] >= 0.085 and c_epi:
        for c in c_epi:
            if c['score'] < 0.070:
                continue
            dist, B = _merkez_uzaklik(repi['A'], c)
            if dist <= 24.0:
                al.update(status='kabul', direct=c, affine=B, disagreement=round(dist, 1), reason='düz termal: kamera ekranı + zayıf termal epipolar uzlaşma')
                return al
    if sharp_t < 0.016 and t_span < 6.0 and fit['similarity'] >= 0.50 and q4 >= 0.38 and core >= 0.38:
        if not repi['boundary'] and repi['score'] >= 0.090:
            A = repi['A']
            w_f, x0_f, y0_f = 768.0 / A[0], -A[1] / A[0], -A[3] / A[2]
        else:
            cy_cal = 0.50 * cy_est + 0.50 * (0.195 * (cy_est - 13.4) + 360.4)
            w_f = float(np.clip(w_est, 815.0, 890.0))
            x0_f, y0_f = cx_est - w_f / 2.0, cy_cal - w_f * 0.375
        d = {'score': round(float(repi['score']), 3), 'second': 0.0, 'W': round(w_f, 1), 'x0': round(x0_f, 1), 'y0': round(y0_f, 1)}
        al.update(status='kabul', direct=d, affine=ta._affine_768(direct=d), disagreement=0.0, reason='düz termal: kamera ekranının kalibreli izdüşümü')
    return al


# ---- kademe ----
def ucuncu_deneme(vis_b, thumb_b, T, ilk_durum, fit, netlik, sharp_t, doymus=False):
    """ilk_durum: align()'ın ilk kararı ('belirsiz' | 'uyumsuz'). Kabul bulunursa align() biçiminde sözlük, yoksa None."""
    T = np.asarray(T, np.float32)
    p2, p98 = np.percentile(T, [2, 98]); t_span = float(p98 - p2)
    vis_pil = Image.open(io.BytesIO(vis_b)).convert('L')
    w_v, h_v = vis_pil.size
    g = np.asarray(vis_pil, np.float32)
    merkez = g[h_v // 4:3 * h_v // 4, w_v // 4:3 * w_v // 4]
    bright, bright_merkez, p25_merkez = float(g.mean()), float(merkez.mean()), float(np.percentile(merkez, 25))
    karanlik = bright < 72.0 or bright_merkez < 78.0 or p25_merkez < 38.0
    yumusak = 0.10 <= netlik < 0.20
    duz = sharp_t < 0.020 or t_span < 5.5
    if ilk_durum == 'belirsiz':
        sira = [k for k, ok in (('R1', netlik >= 0.13), ('R2', karanlik and netlik >= 0.125), ('R3', yumusak), ('R4', netlik >= 0.13 and duz)) if ok]
    elif ilk_durum == 'uyumsuz' and karanlik and netlik >= 0.13 and bright_merkez < 58.0:
        sira = ['R2']
    else:
        return None
    if not sira:
        return None
    vl_1280 = np.asarray(vis_pil.resize((1280, 960)), np.float32)
    vl_norm = ta._vis_norm(vl_1280)
    vis_640 = ta._vis_norm(np.asarray(vis_pil.resize((ta.WIDTH, ta.HEIGHT)), np.float32))
    t_384 = ta._t_norm(cv.resize(T, (384, 288), interpolation=cv.INTER_AREA), 'p2p98')
    t_640 = ta._t_norm(cv.resize(T, (ta.WIDTH, ta.HEIGHT)), 'p2p98')
    ve, te = ta.gradient_features(ta.rgb(vis_b)), ta.gradient_features(ta.rgb(thumb_b))
    if fit is None:
        fit = ta.fit_preview(vis_b, thumb_b)
    q4, core = _bolge(ve, te, fit)
    pyr_raw = build_score_pyramid(vl_norm, t_384)
    _ms = []

    def pyr_ms():
        if not _ms:
            def feat(gr, is_th):
                if sharp_t < 0.020 and not is_th:
                    gr = cv.GaussianBlur(gr, (0, 0), 1.5)
                return orient_ms(gr, blurs=(1.3, 2.8, 4.4), weights=(0.40, 0.35, 0.25), lcn=True)
            _ms.append(build_score_pyramid(prep_vis_mid_clahe(vl_1280), t_384, feat_fn=feat, precalc_vis_feat=True))
        return _ms[0]

    for k in sira:
        if k == 'R1':
            al = decide_epipolar(pyr_raw, pyr_ms, vis_640, t_640, fit, q4, core, sharp_t, 'epipolar')
        elif k == 'R2':
            vis_dk = dark_shadow_lift(vis_b, bright_merkez)
            th_dk = thumb_b if doymus else preview_clahe(thumb_b)
            fit_dk = ta.fit_preview(vis_dk, th_dk)
            q4_dk, core_dk = _bolge(ta.gradient_features(ta.rgb(vis_dk)), ta.gradient_features(ta.rgb(th_dk)), fit_dk)
            fu, qu, cu = (fit, q4, core) if (fit and (q4 + core) >= (q4_dk + core_dk)) else (fit_dk, q4_dk, core_dk)
            pil_dk = Image.open(io.BytesIO(vis_dk)).convert('L')
            vl_dk = ta._vis_norm(np.asarray(pil_dk.resize((1280, 960)), np.float32))
            al = decide_epipolar(build_score_pyramid(vl_dk, t_384),
                                 lambda: build_score_pyramid(vl_dk, t_384, feat_fn=lambda gr, is_th: orient_ms(gr, blurs=(1.4, 3.0, 4.6), weights=(0.35, 0.40, 0.25), lcn=True), precalc_vis_feat=True),
                                 ta._vis_norm(np.asarray(pil_dk.resize((ta.WIDTH, ta.HEIGHT)), np.float32)), t_640, fu, qu, cu, sharp_t,
                                 'karanlık fotoğraf (gölge açma + CLAHE)', strict_blur=netlik < 0.13)
            if ilk_durum == 'uyumsuz' and al['status'] == 'kabul' and (al.get('fit') or {}).get('similarity', 0) < 0.28:
                al['status'] = 'belirsiz'
        elif k == 'R3':
            sig = float(np.clip((0.21 - netlik) * 18.0, 0.9, 2.8))
            tb_bl = cv.imencode('.jpg', cv.GaussianBlur(cv.imdecode(np.frombuffer(thumb_b, np.uint8), cv.IMREAD_COLOR), (0, 0), sig), [cv.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()
            fit_bl = ta.fit_preview(vis_b, tb_bl)
            q4_bl, core_bl = _bolge(ve, ta.gradient_features(ta.rgb(tb_bl)), fit_bl)
            fu, qu, cu = (fit, q4, core) if (fit and (q4 + core) > (q4_bl + core_bl) + 0.04) else (fit_bl, q4_bl, core_bl)
            t_384_bl = cv.GaussianBlur(t_384, (0, 0), min(2.0, sig * 0.7))
            pyr_bl = build_score_pyramid(vl_norm, t_384_bl, feat_fn=lambda gr, is_th: orient_ms(gr, blurs=(2.2, 4.4), weights=(0.50, 0.50), lcn=True), precalc_vis_feat=True)
            al = decide_epipolar(pyr_bl, None, vis_640, cv.GaussianBlur(t_640, (0, 0), min(2.2, sig * 0.8)), fu, qu, cu, sharp_t,
                                 'hafif bulanık fotoğraf', strict_blur=netlik < 0.13, scaled_direct=True)
        else:
            al = decide_flat(pyr_raw, vis_640, t_640, fit, q4, core, sharp_t, t_span)
        if al['status'] == 'kabul':
            al['reason'] = 'üçüncü deneme: ' + al['reason']
            al['ucuncu_deneme'] = True
            al.setdefault('ref', None)
            return al
    return None
