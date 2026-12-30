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

import hiz_cekirdek as hc
import thermal_alignment as ta


# ---- özellik ve skor piramidi ----
def orient_ms(gray, blurs=(1.2, 2.8), weights=(0.55, 0.45), lcn=False, q=0.90):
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
            denom = np.maximum(loc * 1.8, float(hc.yuzdelik(norm, 0.75))) + 1e-4
            wt = np.minimum(norm / denom, 1.0)
        else:
            wt = np.minimum(norm / (float(hc.yuzdelik(norm, q)) + 1e-4), 1.0)
        nsq = norm * norm
        acc += w * np.stack(((gx * gx - gy * gy) * wt / nsq, 2.0 * gx * gy * wt / nsq), axis=-1)
    return acc


def build_score_pyramid(vl_1280_proc, t_384_norm, widths=range(800, 921, 10), margin=12, feat_fn=None, precalc_vis_feat=False):
    if feat_fn is None:
        return ta._score_pyramid(vl_1280_proc, t_384_norm)
    tpl_full = feat_fn(t_384_norm, True)
    tpl = tpl_full[margin:288 - margin, margin:384 - margin]
    tn = float(np.linalg.norm(tpl))
    ones_tpl = np.ones(tpl.shape[:2], np.float32)
    fv_base = None
    if precalc_vis_feat:
        fv_base = feat_fn(cv.resize(vl_1280_proc, (640, 480), interpolation=cv.INTER_AREA), False)
    pyr = []
    for W in widths:
        f = 384.0 / W
        tw, th = round(1280 * f), round(960 * f)
        if fv_base is not None:
            fv = cv.resize(fv_base, (tw, th), interpolation=cv.INTER_AREA)
        else:
            vl_s = cv.resize(vl_1280_proc, (tw, th), interpolation=cv.INTER_AREA)
            fv = feat_fn(vl_s, False)
        cross = hc.eslestir(fv, tpl)
        energy = hc.eslestir(np.sum(fv * fv, axis=2), ones_tpl)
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


def ekran_maskesi():
    """Kamera ekranı (640×480): yazı/simge alanları 0, gerisi 1."""
    mask = np.ones((ta.HEIGHT, ta.WIDTH), np.float32)
    for x0, y0, x1, y1 in ta.SCREEN_GRAPHICS:
        mask[y0:y1, x0:x1] = 0.0
    return mask


def _bolge(ve, te, fit):
    return ta._quad_consistency(ve, te, ekran_maskesi(), fit)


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
    cross = hc.eslestir(fv, tpl)
    energy = hc.eslestir(np.sum(fv * fv, axis=2), np.ones(tpl.shape[:2], np.float32))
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
    vis_pil = hc.foto(vis_b, 'L')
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
            pil_dk = hc.foto(vis_dk, 'L')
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


# ---- dördüncü kademe: yaklaşık konum (Antigravity EKRAN_OPTIK_RL + KAPI, antigravity/deney_23aralik/hiza_zor; 23.12.2026) ----
# Üç kademeden sonra hâlâ kabul edilmeyen çekimde son yedek. Kamera ekranındaki görünür katman, kameranın o anki menü
# kesitine (VLImageInfo.gpbenc alan 15–18) göre yerleştirilir; ekran eşlemesi bu kesit çevresindeki el hareketi tüpüyle
# sınırlanır, sabit optik eksenle (52 kalibrasyon kabulü) IR ayak izine çevrilir, dikey paralaks termal kenarlarla incelenir.
# Ardından ısı ile fotoğraf kenarları doğrudan karşılaştırılarak dikey kayma düzeltilir ve dönmüş kadraj reddedilir
# (ciktilar/_deney/hiza_dogrulama/dikey.py). Konum yalnız yaklaşıktır: sonuç 'yaklasik': True taşır ve raporda not edilir.
W_ORAN, CX_OPT, CY_OPT = 1.0560, 647.4, 450.5   # IR ayak izi genişliği / ekran genişliği, optik eksen (1280×960)
UYUMSUZ_DA = True   # ilk hizası 'uyumsuz' olanlar da denenir: 287 uyumsuzdan 10'u geçti, gözle hepsi doğru; yanlış fotoğraf 320 denemede 0 kabul
DY_KAZANC, DONME_DERECE, DONME_KAZANC = 0.04, 8, 0.02   # dy eşiği: 394 doğru bilinen çekimde 0,02 → 3 kötüleşme, 0,04 → 0


def golge_ac(g_u8):
    """Karanlık gri görüntüde (fotoğraf ya da renksiz karanlık ekran) gürültü bastırmalı gölge açma + CLAHE."""
    bm = float(g_u8[120:360, 160:480].mean()) if g_u8.shape == (480, 640) else float(g_u8[240:720, 320:960].mean())
    if bm < 78.0:
        gam = float(np.clip(math.log(0.45) / math.log(max(12.0, bm) / 255.0), 0.36, 0.78))
        sm = cv.GaussianBlur(g_u8.astype(np.float32), (0, 0), 0.75)
        u8 = np.clip(((sm / 255.0) ** gam) * 255.0, 0, 255).astype(np.uint8)
        return cv.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8)).apply(u8)
    return cv.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(g_u8)


def ekran_termal_soy(thumb_rgb_640, T):
    """Kamera ekranından sıcaklığa bağlı palet rengini ve yerel doğrusal sıcaklık eğimini söker (altta görünür katman kalır)."""
    t640 = cv.resize(np.asarray(T, np.float32), (640, 480), interpolation=cv.INTER_LINEAR).astype(np.float32)
    mask = ekran_maskesi() > 0.5
    th = thumb_rgb_640.astype(np.float32)
    chroma = (th.max(axis=-1) - th.min(axis=-1)).astype(np.float32)
    lum = (0.299 * th[..., 0] + 0.587 * th[..., 1] + 0.114 * th[..., 2]).astype(np.float32)
    w_col = np.clip((chroma - 6.0) / 18.0, 0.0, 1.0).astype(np.float32)
    col_frac = float(w_col[mask].mean())
    col_mask = mask & (chroma > 10.0)
    if int(col_mask.sum()) > 1500:
        lo, hi = np.percentile(t640[col_mask], [0.5, 99.5])
        if hi - lo > 1e-3:
            NB = 96
            bins = np.clip(((t640 - lo) / (hi - lo) * (NB - 1)).astype(np.int32), 0, NB - 1)
            lut = np.zeros((NB, 3), np.float32); counts = np.zeros(NB, np.int32)
            fb, frgb = bins[col_mask], th[col_mask]
            for b in range(NB):
                sel = fb == b
                if np.any(sel):
                    lut[b] = np.median(frgb[sel], axis=0); counts[b] = int(sel.sum())
            v_idx = np.flatnonzero(counts > 0)
            if len(v_idx) >= 2:
                for c in range(3):
                    lut[:, c] = np.interp(np.arange(NB), v_idx, lut[v_idx, c]).astype(np.float32)
                    lut[:, c] = cv.GaussianBlur(lut[:, c].reshape(-1, 1), (1, 5), 1.0).ravel()
                cont = np.clip((t640 - lo) / (hi - lo) * (NB - 1), 0.0, NB - 1.0).astype(np.float32)
                b0 = np.floor(cont).astype(np.int32); b1 = np.minimum(b0 + 1, NB - 1)
                wf = (cont - b0)[..., None].astype(np.float32)
                exp_rgb = (1.0 - wf) * lut[b0] + wf * lut[b1]
                exp_lum = (0.299 * exp_rgb[..., 0] + 0.587 * exp_rgb[..., 1] + 0.114 * exp_rgb[..., 2]).astype(np.float32)
                lum = (lum - w_col * (exp_lum - np.float32(np.median(lum[mask])))).astype(np.float32)
    k = (25, 25)
    m_t, m_l = cv.boxFilter(t640, cv.CV_32F, k), cv.boxFilter(lum, cv.CV_32F, k)
    cov_tl = cv.boxFilter(t640 * lum, cv.CV_32F, k) - m_t * m_l
    var_t = np.maximum(cv.boxFilter(t640 * t640, cv.CV_32F, k) - m_t * m_t, np.float32(0.0))
    a = cv.GaussianBlur((cov_tl / (var_t + np.float32(0.25))).astype(np.float32), (0, 0), 4.0)
    clean = (lum - a * (t640 - m_t)).astype(np.float32)
    p2, p98 = np.percentile(clean[mask], [2, 98])
    u8 = np.clip((clean - p2) / (p98 - p2 + 1e-4) * 255.0, 0, 255).astype(np.uint8)
    if col_frac < 0.08 and float(lum[mask].mean()) < 70.0:
        return golge_ac(u8), col_frac
    return cv.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8)).apply(u8), col_frac


def _yon(gray, sigma):
    """Tek ölçekli yönelim haritası (gri 0..255 ya da 0..1)."""
    g = gray.astype(np.float32)
    return orient_ms(g / 255.0 if g.max() > 2.0 else g, blurs=(sigma,), weights=(1.0,), q=0.91)


def _ekran_merkezi(vl):
    return vl.get(15, 246) + vl.get(17, 800) / 2.0, vl.get(16, 140) + vl.get(18, 600) / 2.0


def onizleme_tupu(vis_640_u8, te_640, mask_640, vl, rx=84, ry=74):
    """Ekran eşlemesi, VLImageInfo kesiti merkezli el hareketi tüpünde: ölçek 1,42–1,78, kayma ±rx/±ry (640 px).
    Yanlış ölçeğe ya da tabana atlamayı fiziksel olarak önler. Döner: fit_preview biçiminde sözlük + bölge skorları."""
    scales = [round(1.42 + 0.02 * i, 2) for i in range(19)]
    ve_640 = _yon(vis_640_u8, 1.1)
    te_m = te_640 * mask_640[..., None]
    norm_full = float(np.linalg.norm(te_m))
    if norm_full < 1e-6:
        return None
    cx_cam, cy_cam = _ekran_merkezi(vl)
    f = 4
    tpl_c = cv.resize(te_m, (160, 120), interpolation=cv.INTER_AREA)
    m_c = (cv.resize(mask_640, (160, 120), interpolation=cv.INTER_AREA) > 0.99).astype(np.float32)
    tpl_c *= m_c[..., None]
    tn_c = float(np.linalg.norm(tpl_c))
    pad_x, pad_y = 180, 160

    def kose(sc):
        w, h = round(640 * sc), round(480 * sc)
        return w, h, round((cx_cam / 1280.0) * w - 320.0) + pad_x - rx, round((cy_cam / 960.0) * h - 240.0) + pad_y - ry
    kaba = []
    for idx in range(0, len(scales), 2):
        w, h, x0, y0 = kose(scales[idx])
        sw, sh = (2 * rx + 1 + 640) // f, (2 * ry + 1 + 480) // f
        hw, hh = round(w / f), round(h / f)
        img = cv.resize(ve_640, (hw, hh), interpolation=cv.INTER_AREA)
        ox, oy = round((pad_x - x0) / f), round((pad_y - y0) / f)
        win = np.zeros((sh, sw, 2), np.float32)
        ax, ay = max(0, -ox), max(0, -oy)
        bx, by = min(hw, sw - ox), min(hh, sh - oy)
        if bx > ax and by > ay:
            win[oy + ay:oy + by, ox + ax:ox + bx] = img[ay:by, ax:bx]
        sc_map = ta._match_score(win, tpl_c, m_c, tn_c)
        _, sim, _, (xm, ym) = cv.minMaxLoc(sc_map)
        yy, xx = np.mgrid[:sc_map.shape[0], :sc_map.shape[1]]
        far_s = float(np.where(np.hypot(xx - xm, yy - ym) > 8, sc_map, -1.0).max())
        kaba.append((float(sim), far_s, idx, f * xm, f * ym))
    aday = {}
    for sim, _, idx, x, y in sorted(kaba, reverse=True)[:3]:
        for j in range(max(0, idx - 1), min(len(scales), idx + 2)):
            aday.setdefault(j, (x, y))
    best = None
    for j, (xk, yk) in sorted(aday.items()):
        sc = scales[j]
        w, h, x0, y0 = kose(sc)
        frame = cv.copyMakeBorder(cv.resize(ve_640, (w, h)), pad_y, pad_y, pad_x, pad_x, cv.BORDER_CONSTANT, value=0)
        R = 6
        xa, ya = max(0, xk - R), max(0, yk - R)
        xb, yb = min(2 * rx, xk + R + 1), min(2 * ry, yk + R + 1)
        sub = frame[y0 + ya:y0 + yb + 480 - 1, x0 + xa:x0 + xb + 640 - 1]
        _, sim, _, (xm, ym) = cv.minMaxLoc(ta._match_score(sub.copy(), te_m, mask_640, norm_full))
        x, y = xm + xa, ym + ya
        if best is None or sim > best['similarity']:
            best = {'similarity': float(sim), 'scale': sc, 'tx': float(pad_x - x0 - x), 'ty': float(pad_y - y0 - y),
                    'boundary': x in (0, 2 * rx) or y in (0, 2 * ry) or sc in (scales[0], scales[-1])}
    if not best:
        return None
    top_c = max(kaba, key=lambda t: t[0])
    other = [t[1] for t in kaba if t[2] == top_c[2]] + [t[0] for t in kaba if math.hypot(t[3] - top_c[3], t[4] - top_c[4]) > 32]
    marj_c = top_c[0] - (max(other) if other else 0.0)
    M = np.float32([[best['scale'], 0.0, best['tx']], [0.0, best['scale'], best['ty']]])
    vw = cv.warpAffine(ve_640, M, (640, 480))
    wm = (cv.warpAffine(np.ones((480, 640), np.float32), M, (640, 480)) > 0.99).astype(np.float32)
    valid = mask_640 * wm
    v_frac = float(valid.sum() / (mask_640.sum() + 1e-6))
    te_v, vw_v = te_640 * valid[..., None], vw * valid[..., None]

    def rsim(ys, xs):
        a, b = vw_v[ys, xs], te_v[ys, xs]
        bn = float(np.linalg.norm(b))
        return 0.0 if bn < 1e-4 else float(np.sum(a * b) / (np.sqrt(max(float(np.sum(a * a)), 1.0)) * bn + 1e-9))
    qs = sorted([rsim(slice(0, 480), slice(0, 320)), rsim(slice(0, 480), slice(320, 640)),
                 rsim(slice(0, 240), slice(0, 640)), rsim(slice(240, 480), slice(0, 640))])
    best.update(q4=round(qs[0], 4), q3=round(qs[1], 4), core=round(rsim(slice(105, 385), slice(150, 490)), 4),
                v_frac=round(v_frac, 3), marj_c=round(float(marj_c), 4))
    return best


def optik_tahmin(fit, vl):
    """Ekran eşlemesi → IR ayak izi (W, merkez x, merkez y öncülü) ve el hareketi (dx, dy; 1280 px)."""
    w_fit = 1280.0 / fit['scale']
    cx_fit = 2.0 * (320.0 - fit['tx']) / fit['scale']
    cy_fit = 2.0 * (240.0 - fit['ty']) / fit['scale']
    cx_cam, cy_cam = _ekran_merkezi(vl)
    sc_hand = w_fit / max(vl.get(17, 800), 1.0)
    return W_ORAN * w_fit, cx_fit + sc_hand * (CX_OPT - cx_cam), cy_fit + sc_hand * (CY_OPT - cy_cam), cx_fit - cx_cam, cy_fit - cy_cam


def satir_sutun_temizle(T):
    """Termalde satır/sütun sabit desenini (sensör çizgileri) giderir."""
    T = np.asarray(T, np.float32)
    hp = T - cv.GaussianBlur(T, (0, 0), 6.0)
    r = np.median(hp, axis=1, keepdims=True)
    c = np.median(hp - r, axis=0, keepdims=True)
    return (T - r - c).astype(np.float32)


def rl_sonumlu(T, sigma=2.4, iters=16):
    """Sönümlü Richardson–Lucy keskinleştirme (odak dışı termal)."""
    T = np.asarray(T, np.float32)
    lo = float(T.min())
    x = (T - lo + 1.0).astype(np.float32)
    y = cv.GaussianBlur(x, (0, 0), 0.7)
    for _ in range(iters):
        est = cv.GaussianBlur(x, (0, 0), sigma) + 1e-5
        x = x * cv.GaussianBlur(np.clip(y / est, 0.5, 2.0).astype(np.float32), (0, 0), sigma)
    return (x + lo - 1.0).astype(np.float32)


def epipolar_karma(vis_640_enh, T, W_pred, cx_pred, cy_prior, sharp_t):
    """Optik öncül çevresinde (±9 × ±32 px, 640) makro ve sönümlü RL yönelim yüzeylerinin ortalamasıyla ince ayar."""
    T_clean = satir_sutun_temizle(T)
    t640 = ta._t_norm(cv.resize(T_clean, (640, 480), interpolation=cv.INTER_AREA), 'p2p98')
    sc, sc_640 = 640.0 / W_pred, 1280.0 / W_pred
    Px, Py, margin = 9, 32, 28
    x0_640, y0_640 = (cx_pred - W_pred / 2.0) * 0.5, (cy_prior - W_pred * 0.375) * 0.5
    M = np.float32([[sc_640, 0.0, -sc_640 * x0_640 + Px - margin], [0.0, sc_640, -sc_640 * y0_640 + Py - margin]])
    out_w, out_h = (640 - 2 * margin) + 2 * Px, (480 - 2 * margin) + 2 * Py
    vis_f = vis_640_enh.astype(np.float32)
    warped = cv.warpAffine(vis_f, M, (out_w, out_h))
    wmask = (cv.warpAffine(np.ones_like(vis_f), M, (out_w, out_h)) > 0.99).astype(np.float32)
    yy, xx = np.mgrid[:2 * Py + 1, :2 * Px + 1]
    prior_pen = 0.020 * (((Px - xx) / 7.0) ** 2 + ((Py - yy) / 21.0) ** 2).astype(np.float32)

    def yuzey(tn, blurs):
        fv = orient_ms(warped, blurs=blurs, weights=(0.35, 0.40, 0.25), q=0.88) * wmask[..., None]
        tpl = orient_ms(tn, blurs=blurs, weights=(0.35, 0.40, 0.25), q=0.88)[margin:480 - margin, margin:640 - margin]
        ones = np.ones(tpl.shape[:2], np.float32)
        return hc.eslestir(fv, tpl) / (
            np.sqrt(np.maximum(hc.eslestir(np.sum(fv * fv, axis=2), ones), 1.0)) * float(np.linalg.norm(tpl)) + 1e-9)
    sc_m = yuzey(t640, (3.5, 7.5, 13.0) if sharp_t < 0.022 else (1.8, 4.0, 8.0))
    T_rl = rl_sonumlu(cv.resize(T_clean, (384, 288), interpolation=cv.INTER_AREA), sigma=2.4 if sharp_t < 0.016 else 1.7)
    sc_r = yuzey(ta._t_norm(cv.resize(T_rl, (640, 480), interpolation=cv.INTER_CUBIC), 'p2p98'), (1.8, 4.2, 8.0))
    sc_comb = 0.5 * sc_m + 0.5 * sc_r
    j, i = np.unravel_index((sc_comb - prior_pen).argmax(), sc_comb.shape)
    raw_val = float(sc_comb[j, i])
    if raw_val >= 0.090 and j not in (0, 2 * Py):
        return W_pred, cx_pred - float(Px - i) / sc, cy_prior - float(Py - j) / sc, round(raw_val, 4)
    return W_pred, cx_pred, cy_prior, round(raw_val, 4)


def _kenar(a, s):
    a = cv.GaussianBlur(a.astype(np.float32), (0, 0), s)
    return cv.Sobel(a, cv.CV_32F, 1, 0), cv.Sobel(a, cv.CV_32F, 0, 1)


def _kenar_gucu(T2):
    m = np.hypot(*T2); c = np.minimum(m, np.percentile(m, 97))
    return m, c, (c ** 2).sum()


def _kenar_uyumu(T2, P2, guc=None):
    """Yön uyumlu kenar benzerliği: işaretten bağımsız |g1·g2|, uç değerleri kırpılmış ağırlıkla. guc: _kenar_gucu(T2) (aynı T2 çok kez sorulacaksa)."""
    a, b = T2; c, d = P2; (m1, m1c, e1), (m2, m2c, e2) = guc or _kenar_gucu(T2), _kenar_gucu(P2)
    cos2 = ((a * c + b * d) / (m1 * m2 + 1e-6)) ** 2
    return float((m1c * m2c * cos2).sum() / np.sqrt(e1 * e2 + 1e-9))


@hc.bir_kez
def _kenar_olcusu(vis_b, T):
    """Fotoğrafın (1280×960, gri) ve ısının (384×288, kenarları) doğrudan karşılaştırmaya hazır hâli."""
    v = cv.cvtColor(np.asarray(hc.foto(vis_b, 'RGB').resize((1280, 960))), cv.COLOR_RGB2GRAY)
    v = cv.createCLAHE(3, (8, 8)).apply(v)
    T = np.asarray(T, np.float32); lo, hi = np.percentile(T, [1, 99])
    return v, _kenar(cv.resize(np.clip((T - lo) / max(hi - lo, 1.5), 0, 1) * 255, (384, 288)), 2.0)


def dikey_ve_donme(vis_b, T, A):
    """Isı ve fotoğraf kenarlarını doğrudan karşılaştırır: dikey kayma (768 IR pikseli) ve kadraj dönmesi taraması."""
    v, G = _kenar_olcusu(vis_b, T); ax, bx, ay, by = A; guc = _kenar_gucu(G); bilinen = {}

    def foto(dy, rot):
        M = np.float32([[ax, 0, bx], [0, ay, by + dy]]) * .5
        if rot:
            R = np.vstack([cv.getRotationMatrix2D((192, 144), rot, 1), [0, 0, 1]])
            M = (R @ np.vstack([M, [0, 0, 1]]))[:2].astype(np.float32)
        return cv.warpAffine(v, M, (384, 288), borderMode=cv.BORDER_REPLICATE)

    def skor(dy, rot=0):
        if (dy, rot) not in bilinen:
            bilinen[dy, rot] = _kenar_uyumu(G, _kenar(foto(dy, rot), 2.0), guc)
        return bilinen[dy, rot]
    dys = list(range(-72, 73, 6)); S = [skor(y) for y in dys]; y0 = dys[int(np.argmax(S))]
    s1, y1 = max((skor(y), y) for y in range(y0 - 5, y0 + 6, 2))
    rots = [(skor(y1 if abs(y1) < 40 else 0, a), a) for a in range(-24, 25, 4)]
    sr, ar = max(rots)
    return dict(dy=y1, s0=S[dys.index(0)], s1=s1, rot=ar, srot=sr, srot0=dict((a, s) for s, a in rots)[0])


def yaklasik_konum(vis_b, thumb_b, T, ilk_durum, netlik, sharp_t, doymus, vl):
    """Son yedek. vl: VLImageInfo alanları (yoksa çalışmaz). Döner: (al biçiminde sonuç ya da None, ayrıntı sözlüğü)."""
    ayr = {'red': []}
    if not vl:
        ayr['red'].append('vl_yok'); return None, ayr
    if doymus or netlik < 0.075:   # aşağıdaki kapıdan geçemez, eşleştirme boşa yapılmasın
        ayr['red'].append('ekran_doymus' if doymus else 'agir_bulanik'); return None, ayr
    vis_raw = np.asarray(hc.foto(vis_b, 'L').resize((640, 480), Image.Resampling.BILINEAR), np.uint8)
    vis_enh = golge_ac(vis_raw)
    th_rgb = ta.rgb(thumb_b)
    th_strip, _ = ekran_termal_soy(th_rgb, T)
    mask = ekran_maskesi()
    sig = 1.1 if netlik >= 0.14 else float(np.clip((0.20 - netlik) * 18.0, 1.3, 2.8))
    v_main = vis_enh if float(vis_raw[120:360, 160:480].mean()) < 85.0 else vis_raw
    cands = [x for x in (onizleme_tupu(v_main, _yon(th_strip, sig), mask, vl),
                         onizleme_tupu(vis_raw, _yon(cv.cvtColor(th_rgb, cv.COLOR_RGB2GRAY), sig), mask, vl)) if x is not None]
    if not cands:
        ayr['red'].append('ekran_eslesmedi'); return None, ayr
    fit = max(cands, key=lambda z: z['similarity'] + 0.6 * z['q4'] + 0.6 * z['core'])
    W_pred, cx_pred, cy_prior, dx_h, dy_h = optik_tahmin(fit, vl)
    sim, q4, q3, core, mc, vf = fit['similarity'], fit['q4'], fit['q3'], fit['core'], fit['marj_c'], fit['v_frac']
    ayr.update(sim=round(sim, 3), q4=q4, q3=q3, core=core, marj=mc, ortusme=vf)
    red = ayr['red']   # kapı (deneyle birebir eşikler)
    if ilk_durum == 'uyumsuz' and not UYUMSUZ_DA:
        red.append('ilk_uyumsuz')
    if doymus:
        red.append('ekran_doymus')
    if fit['boundary']:
        red.append('pencere_siniri')
    if vf < 0.85:
        red.append('dusuk_ortusme')
    if not (785.0 <= W_pred <= 925.0 and 555.0 <= cx_pred <= 732.0 and 355.0 <= cy_prior <= 535.0):
        red.append('optik_zarf_disi')
    if abs(dx_h) > 95.0 or abs(dy_h) > 85.0:
        red.append('el_hareketi_fazla')
    if netlik >= 0.13:
        bolge_ok = (q4 >= 0.20) or (q4 >= 0.13 and q3 >= 0.27 and sim >= 0.29)
        if not (sim >= 0.28 and bolge_ok and core >= 0.24 and mc >= 0.045):
            red.append('ekran_guven_dusuk')
    elif netlik >= 0.075:
        if not (sim >= 0.44 and q4 >= 0.34 and core >= 0.45 and mc >= 0.12):
            red.append('bulanik_sikikapi')
    else:
        red.append('agir_bulanik')
    if red:
        return None, ayr
    W, cx, cy, ayr['ir_skor'] = epipolar_karma(vis_enh, T, W_pred, cx_pred, cy_prior, sharp_t)   # pahalı ince ayar: yalnız kapıları geçende
    A = tuple(round(x, 4) for x in ta._affine_768(direct={'W': W, 'x0': cx - W / 2.0, 'y0': cy - W * 0.375}))   # deneydeki gibi 4 basamak
    dk = dikey_ve_donme(vis_b, T, A)
    ayr['dikey'] = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in dk.items()}
    if abs(dk['rot']) >= DONME_DERECE and dk['srot'] - dk['srot0'] > DONME_KAZANC:
        red.append('kadraj_donuk'); return None, ayr
    dy = dk['dy'] if dk['s1'] - dk['s0'] > DY_KAZANC else 0
    A = (A[0], A[1], A[2], A[3] + dy)
    return {'status': 'kabul', 'affine': A, 'yaklasik': True, 'fit': fit, 'ref': None,
            'reason': f'yaklaşık konum: kamera ekranı kesiti + optik eksen' + (f', dikey {dy:+d} px düzeltildi' if dy else '')}, ayr


# ---------------------------------------------------------------- kamera ekranı (son yedek)
EKRAN_OLCEK, EKRAN_FARK = .941, .05   # ekrandaki fotoğraf katmanının ısı düzlemine oranı; en iyi yerin ikinciye en az farkı (28.12.2026: 86 çekimde 2 yanlış)


def _ekran_kenari(a, sigma):
    gx, gy = cv.Sobel(a := cv.GaussianBlur(a.astype(np.float32), (0, 0), sigma), 5, 1, 0), cv.Sobel(a, 5, 0, 1)
    m = np.hypot(gx, gy); o = np.arctan2(gy, gx) * 2; m = np.minimum(m, np.percentile(m, 95)); m /= m.max() + 1e-6
    return np.dstack([m * np.cos(o), m * np.sin(o)])


def ekran_affine(x=0, y=0):
    """Kamera ekranı (640×480) → termal; x, y: fotoğraf katmanının ekrandaki kayması."""
    o = EKRAN_OLCEK
    return .6 * o, 1.2 * ((1 - o) * 320 + x), .6 * o, 1.2 * ((1 - o) * 240 + y)


EKRAN_Y, EKRAN_X = (-113.6, .732), .7   # fotoğraf katmanının ekrandaki yeri ≈ y: a + b·(VLImageInfo alan 16), x: sabit (884 çekimle ölçüldü, yarısı 7, %95'i 27 pikselden az sapıyor)


@hc.bir_kez
def ekran_konumu(ekran_rgb, T, vl=None):
    """Kamera ekranındaki fotoğraf katmanı ısı düzleminin neresinde? Ekrandaki ısı rengi önce sökülür (yoksa kaymasız yer kendini
    doğrular). En iyi yer ikinciden açıkça iyi değilse kameranın dosyaya yazdığı yerin (vl) çevresindeki en iyi yer alınır: doğrusu
    bilinen 200 çekimde %93'ü 16 piksel içinde (28.12.2026). Döner: ekran (640×480) kutularını termale taşıyan dönüşüm (analyze'daki
    affine biçimi) ya da yer bilgisi de yoksa None."""
    w0, h0 = 320, 240; o = EKRAN_OLCEK
    p = ekran_termal_soy(ekran_rgb, T)[0]; t = np.clip(T, *np.percentile(T, [2, 98])).astype(np.float32)
    P = _ekran_kenari(cv.resize(p, (w0, h0), interpolation=cv.INTER_AREA), 1.2) * cv.resize(ekran_maskesi(), (w0, h0))[..., None]
    K = _ekran_kenari(cv.resize(t, (w0, h0), interpolation=cv.INTER_AREA), 1.2); kk = float((K * K).sum()); rx, ry = 7, 40
    # fotoğraf bir kez küçültülür, bütün kaymalar tek taramada puanlanır (eskiden 1.215 ayrı kaydırma: çekim başına ~0,7 sn)
    G = cv.warpAffine(P, np.float32([[o, 0, (1 - o) * w0 / 2 + rx], [0, o, (1 - o) * h0 / 2 + ry]]), (w0 + 2 * rx, h0 + 2 * ry))
    puan = hc.eslestir(G, K) / (np.sqrt(np.maximum(hc.eslestir(np.sum(G * G, axis=2), np.ones((h0, w0), np.float32)), 0) * kk) + 1e-6)
    b = sorted(((float(puan[ry - oy, rx - ox]), 2 * ox, 2 * oy) for oy in range(-ry, ry + 1) for ox in range(-rx, rx + 1)), reverse=True); s, x, y = b[0]
    if s - next((q[0] for q in b if abs(q[1] - x) + abs(q[2] - y) > 16), 0) < EKRAN_FARK:
        if not vl or 16 not in vl:
            return None
        px, py = EKRAN_X, EKRAN_Y[0] + EKRAN_Y[1] * vl[16]
        yakin = [(q[0] - .005 * (((q[1] - px) / 5) ** 2 + ((q[2] - py) / 9) ** 2), *q[1:]) for q in b if abs(q[1] - px) <= 13 and abs(q[2] - py) <= 25]
        if not yakin:
            return None
        _, x, y = max(yakin)
    return ekran_affine(x, y)

# ---------------------------------------------------------------- fotoğraf ↔ kamera ekranı eşleşmesi (29.12.2026)
# Fotoğraf ile ısı karesi arasında kamera oynarsa ısıya bakan aramalar benzer bir komşu sıraya oturabiliyor. Kamera ekranı ısıyla aynı anda
# çekildiği ve içinde fotoğraf da olduğu için hakemdir: fotoğraf → ekran (aynı tür görüntü, nokta nokta) → ısı (ekran_konumu).
KOPRU_SAPMA = 48   # programın yeri, kameranın dosyaya yazdığı yerden en çok bu kadar ekran pikseli sapabilir (sağlam 160 çekimde en çok 44; kaymış 45 çekimde 50–335)
KOPRU_NOKTA, KOPRU_YENI = 15, 20   # denetim için ve oturmamış fotoğrafı oturtmak için en az ortak nokta
KOPRU_HATA = 16   # dönmeyi tutmayan dönüşümün bırakabileceği en çok hata (termal piksel, %90'lık)


def ekran_rengi_sok(e, T, m):
    """Kamera ekranından ısı rengini çıkarır: ısı → renk eşlemesi ekrandaki renk çubuğunun sırasına göre görüntünün kendisinden bulunur. Döner: 480×640 gri uint8."""
    cr = lambda x: x - x.mean(-1, keepdims=True); e = e.astype(np.float32)
    s = np.median(e[84:384, 614:622], axis=1)[::-1]; s = np.stack([cv.medianBlur(np.ascontiguousarray(s[:, i:i + 1]), 5)[:, 0] for i in range(3)], 1)
    P = np.stack([np.interp(np.linspace(0, len(s) - 1, 256), np.arange(len(s)), s[:, i]) for i in range(3)], 1).astype(np.float32)[::2]; n = len(P)
    t = cv.resize(np.asarray(T, np.float32), (640, 480)); k = (slice(None, None, 2),) * 2; mk = m[k]; u = t[k][mk]; sr = np.argsort(u, kind='stable'); z = u[sr]
    kn = np.unique(np.r_[np.quantile(z, np.linspace(0, 1, 33)), np.linspace(z[0], z[-1], 33)])
    if len(kn) < 3:
        return cv.cvtColor(e.astype(np.uint8), cv.COLOR_RGB2GRAY)
    # ısıya göre sıralı olduğundan her ısı dilimi ardışık bir parçadır
    B = cr(e[k][mk])[sr]; K = len(kn) - 1; w = np.bincount(np.clip(np.searchsorted(kn, z, 'right') - 1, 0, K - 1), minlength=K); son = np.r_[0, np.cumsum(w)]; w = w.astype(np.float32); ok = np.flatnonzero(w >= 12)
    C = np.stack([np.median(B[son[i]:son[i + 1]], 0) for i in ok]); mid = np.array([np.median(z[son[i]:son[i + 1]]) for i in ok]); W = np.sqrt(w[ok]); Q = cr(P)
    pay = np.arange(.1, 1., .05); D = np.stack([np.abs(C[:, None] - a * Q[None]).sum(-1) * W[:, None] for a in pay])   # a: ısı renginin karışım payı; ısı arttıkça renk çubukta geri gidemez
    for i in range(1, D.shape[1]):
        D[:, i] += np.minimum.accumulate(D[:, i - 1], axis=1)
    q = int(np.argmin([D[i, -1].min() + .4 * a * W.sum() for i, a in enumerate(pay)])); a = min(float(pay[q]), .9); D = D[q]
    j = int(D[-1].argmin()); I = np.empty(len(D), np.float32); I[-1] = j
    for i in range(len(D) - 2, -1, -1):
        j -= int(D[i, :j + 1][::-1].argmin()); I[i] = j
    # küçük parçalar hâlinde: ara diziler işlemcinin önbelleğinde kalır
    N, AD = t.size, 16384; tr = t.ravel(); E = e.reshape(-1, 3).T.astype(np.float64); f = np.empty((3, N)); P6 = P.T.astype(np.float64)
    for x in range(0, N, AD):
        sl = slice(x, x + AD); q = np.interp(tr[sl], mid, I); i0 = q.astype(np.intp); wf = q - i0; i1 = np.minimum(i0 + 1, n - 1)
        for c in range(3):
            v = (1 - wf) * P6[c].take(i0); v += wf * P6[c].take(i1); v *= a; np.subtract(E[c, sl], v, out=v); v /= 1 - a; f[c, sl] = v
    lo, hi = hc.uclar(f[:, m.ravel()].ravel()); u8 = np.empty((N, 3), np.uint8); h = hi - lo + 1e-6
    for x in range(0, N, AD):
        sl = slice(x, x + AD)
        for c in range(3):
            v = f[c, sl] - lo; v /= h; v *= 255; u8[sl, c] = np.clip(v, 0, 255, out=v)
    return cv.cvtColor(u8.reshape(480, 640, 3), cv.COLOR_RGB2GRAY)


def ekran_eslesmesi(vis_b, thumb_b, T):
    """Fotoğraf (640×480) → kamera ekranı (640×480) dönüşümü ve onu tutan ortak nokta sayısı; güvenilir değilse None. Önce küçük boyda (~0,2 s), tutmazsa bir kez tam boyda."""
    v = np.asarray(hc.foto(vis_b, 'L').resize((640, 480), Image.BOX)); m = ekran_maskesi() > .5
    f = ekran_rengi_sok(np.asarray(hc.foto(thumb_b, 'RGB').resize((640, 480))), T, m); C = cv.createCLAHE(3, (8, 8)); v, f = C.apply(v), C.apply(f)
    mm = cv.erode(m.astype(np.uint8), np.ones((9, 9))) * 255
    for n, q in ((1500, .75), (4000, 1)):
        S = cv.SIFT_create(n, contrastThreshold=.015); r = (lambda im, i: im) if q == 1 else (lambda im, i: cv.resize(im, None, fx=q, fy=q, interpolation=i))
        k1, b = S.detectAndCompute(r(v, cv.INTER_AREA), None); k2, d = S.detectAndCompute(r(f, cv.INTER_AREA), r(mm, cv.INTER_NEAREST))
        if b is None or d is None or len(b) < 8 or len(d) < 8:
            continue
        D = np.maximum((d * d).sum(1)[:, None] + (b * b).sum(1)[None] - 2 * (d @ b.T), 0); i = D.argmin(1); j = np.arange(len(D)); en = D[j, i].copy(); D[j, i] = np.inf
        ok = np.flatnonzero(en < .64 * D.min(1))   # en yakın nokta ikinciden açıkça yakın (oran 0,8)
        if len(ok) < 6:
            continue
        cv.setRNGSeed(1)
        A, ic = cv.estimateAffinePartial2D(np.float32([k1[i[x]].pt for x in ok]) / q, np.float32([k2[x].pt for x in ok]) / q, method=cv.RANSAC, ransacReprojThreshold=5, maxIters=3000)
        if A is not None and ic.sum() >= KOPRU_NOKTA and .7 < np.hypot(*A[:, 0]) < 2.5 and abs(math.degrees(math.atan2(A[1, 0], A[0, 0]))) < 12:
            return A, int(ic.sum())
    return None


def kopru_sapmasi(A, affine, vl):
    """Programın yeri doğruysa fotoğraf katmanı ekranda nerede olmalıydı; kameranın dosyaya yazdığı yerden ne kadar uzak (ekran pikseli)?"""
    X = np.array([[x, y, 1] for x in (160, 480) for y in (120, 360)], float).T; o = EKRAN_OLCEK
    P = np.array([affine[0] * 2 * X[0] + affine[1], affine[2] * 2 * X[1] + affine[3]]) / 1.2
    g = (P - (o * (A @ X) + (1 - o) * np.array([[320], [240]]))).mean(1)
    return float(np.hypot(g[0] - EKRAN_X, g[1] - EKRAN_Y[0] - EKRAN_Y[1] * vl[16]))


def kopru_affine(A, B, alan=.5):
    """Fotoğraf → ekran (A) ve ekran → termal (B, ekran_konumu) zincirinin dönmesiz karşılığı (1280×960 → 768×576); dönme fazlaysa ya da fotoğraf ısı karesinin 'alan' payından azını kaplıyorsa None."""
    gy, gx = np.mgrid[0:960:40, 0:1280:40]; X, Y = gx.ravel().astype(float), gy.ravel().astype(float); E = A @ np.array([X / 2, Y / 2, np.ones(X.size)])
    x, y = B[0] * 2 * E[0] + B[1], B[2] * 2 * E[1] + B[3]; ok = (x >= 0) & (x < 768) & (y >= 0) & (y < 576); s = 2 * B[0] * float(np.hypot(*A[:, 0])) / 2
    if ok.sum() * 1600 * s * s < alan * 768 * 576:
        return None
    a, b = np.polyfit(X[ok], x[ok], 1), np.polyfit(Y[ok], y[ok], 1); e = np.hypot(a[0] * X[ok] + a[1] - x[ok], b[0] * Y[ok] + b[1] - y[ok])
    return tuple(float(q) for q in (a[0], a[1], b[0], b[1])) if np.percentile(e, 90) <= KOPRU_HATA else None


KAYMA_FARK, KAYMA_KAZANC = 28, .003   # bütün arşivde ölçüldü (30.12.2026): ikisi birden tutunca 24 çekim, bakılanların hepsinde yeni yer daha iyi


def _kaymissa_duzelt(al, yeni, n, vis_b, T):
    """Isıya oturmuş fotoğraf kamera ekranının gösterdiği yerden belirgin uzaksa ve fotoğrafın kenarları ısınınkilere orada daha iyi
    uyuyorsa oraya taşınır. İki kanıttan biri eksikse al aynen döner."""
    if not yeni:
        return al
    (a, b, c, d), (e, f, g, h) = al['affine'], yeni
    if max(np.hypot(a * x + b - e * x - f, c * y + d - g * y - h) for x in (320, 960) for y in (240, 720)) <= KAYMA_FARK:
        return al
    foto, G = _kenar_olcusu(vis_b, T)
    uyum = lambda A: _kenar_uyumu(G, _kenar(cv.warpAffine(foto, np.float32([[A[0], 0, A[1]], [0, A[2], A[3]]]) * .5, (384, 288)), 2.))  # noqa: E731
    if uyum(yeni) - uyum(al['affine']) < KAYMA_KAZANC:
        return al
    return {**al, 'affine': tuple(float(q) for q in yeni), 'kopru': True, 'yaklasik': False, 'reason': f'kaymış yer kamera ekranı üzerinden düzeltildi ({n} ortak nokta)'}


def kopru_denetimi(al, es, vis_b, thumb_b, T, vl):
    """Son kademe ve hakem. Oturmuş fotoğrafın yeri kameranın yazdığı yerle açıkça çelişiyorsa yeri düzeltir, düzeltilemiyorsa kabulü geri alır;
    oturmamış fotoğrafı güçlü eşleşmeyle oturtur. Öteki her durumda al aynen döner."""
    if not es or not vl or 16 not in vl:
        return al
    A, n = es; kabul = al['status'] == 'kabul'
    yakin = kabul and kopru_sapmasi(A, al['affine'], vl) < KOPRU_SAPMA
    if not kabul and n < KOPRU_YENI:
        return al
    B = ekran_konumu(np.asarray(hc.foto(thumb_b, 'RGB').resize((640, 480))), T, vl)
    if yakin:
        return _kaymissa_duzelt(al, kopru_affine(A, B) if B else None, n, vis_b, T)
    yeni = kopru_affine(A, B, .5 if kabul else .8) if B else None   # oturmamışta fotoğraf kareyi az kaplıyorsa kamera ekranı daha çok cihaz görür
    if yeni and kopru_sapmasi(A, yeni, vl) < KOPRU_SAPMA:
        return {'status': 'kabul', 'affine': yeni, 'fit': al.get('fit'), 'ref': None, 'kopru': True, 'reason': f'fotoğraf kamera ekranı üzerinden oturtuldu ({n} ortak nokta)'}
    if kabul:
        return {'status': 'belirsiz', 'affine': None, 'fit': al.get('fit'), 'ref': None, 'reason': 'fotoğraf ile ısı karesi arasında kamera oynamış; önceki yer geri alındı: ' + al['reason']}
    return al

def _zincir(A, B):
    """Fotoğraf (1280×960) → termal (768×576), dönme dahil 2×3: fotoğraf → ekran (A), ekran → termal (B)."""
    return (np.array([[B[0] * 2, 0, B[1]], [0, B[2] * 2, B[3]], [0, 0, 1.]]) @ np.vstack([A @ np.diag([.5, .5, 1.]), [0, 0, 1]]))[:2]


def _yazili_yere_uyar(B, vl):
    """Fotoğraf katmanının ekranda bulunan yeri, kameranın dosyaya yazdığı yere yakın mı (KOPRU_SAPMA)?"""
    _, x0, _, y0 = ekran_affine()
    return np.hypot((B[1] - x0) / 1.2 - EKRAN_X, (B[3] - y0) / 1.2 - EKRAN_Y[0] - EKRAN_Y[1] * vl[16]) < KOPRU_SAPMA


KENAR_X, KENAR_Y = (583, 697), (333, 587)   # doğrudan aramanın baktığı alanın kenarı (direct_to_ir: 580–700, 330–590)
KENAR_KAZANC, KENAR_FARK = .03, 16   # yeni yer en az bu kadar daha iyi uymalı ve bu kadar termal pikselden uzak olmalı


def kenarda(affine):
    """Fotoğrafın bulunan yeri, doğrudan aramanın baktığı alanın kenarında mı?"""
    ax, bx, ay, by = affine; cx, cy = (384 - bx) / ax, (288 - by) / ay
    return not (KENAR_X[0] < cx < KENAR_X[1] and KENAR_Y[0] < cy < KENAR_Y[1])


def kenar_denetimi(al, es, vis_b, thumb_b, T, vl):
    """Oturmuş fotoğrafın yeri aranan alanın tam kenarındaysa doğrusu dışarıda kalmış olabilir: kamera ekranı üzerinden bilinen yerin
    çevresine de bakılır, açıkça daha iyi uyuyorsa oraya geçilir. Öteki her durumda al aynen döner."""
    if al['status'] != 'kabul' or al.get('kopru') or al.get('yaklasik') or not es or es[1] < KOPRU_YENI or not vl or 16 not in vl:
        return al
    if not kenarda(al['affine']):
        return al
    ax, bx, ay, by = al['affine']; cx, cy = (384 - bx) / ax, (288 - by) / ay
    B = ekran_konumu(np.asarray(hc.foto(thumb_b, 'RGB').resize((640, 480))), T, vl)
    if B is None:
        return al
    M = _zincir(es[0], B); c = np.linalg.solve(M[:, :2], np.array([384, 288.]) - M[:, 2])

    def ara(x, y, W0, r, dw):
        W = [w for w in range(800, 921, 10) if abs(w - W0) <= dw]; r = r * W0 / 768
        d = ta.direct_to_ir(vis_b, T, W, (x - r, x + r), (y - r, y + r), opt=ta.VARSAYILAN) if W else None
        return d if d and d['score'] > 0 else None
    yeni, eski = ara(*c, 768 / np.hypot(*M[:, 0]), 36, 20), ara(cx, cy, 768 / ax, 8, 6)
    if not yeni or not eski or yeni['score'] - eski['score'] < KENAR_KAZANC:
        return al
    N = ta._affine_768(direct=yeni)
    if max(np.hypot(ax * x + bx - N[0] * x - N[1], ay * y + by - N[2] * y - N[3]) for x in (250, 1030) for y in (180, 780)) <= KENAR_FARK:
        return al
    return {**al, 'affine': tuple(float(q) for q in N), 'direct': yeni, 'reason': f'aranan alanın dışında daha iyi uyan yer kamera ekranı üzerinden bulundu ({es[1]} ortak nokta)'}


def ekrana_tasinan(vis_b, es, B, vl):
    """Isıya oturmayan (dönük ya da kaymış) fotoğraf kamera ekranıyla güçlü eşleşiyorsa ısıya göre dik çevrilir ki elemanlar onda da aranabilsin.
    Döner: (dik fotoğraf RGB, onun kutusunu 640×480 kamera ekranına taşıyan işlev) ya da None."""
    if not es or es[1] < KOPRU_YENI or not vl or 16 not in vl or not _yazili_yere_uyar(B, vl):
        return None
    im = np.asarray(hc.foto(vis_b, 'RGB')); H, W = im.shape[:2]
    M = es[0] @ np.diag([640 / W, 480 / H, 1.]); s = float(np.hypot(*M[:, 0])); R = M[:, :2] / s; c = np.array([W / 2, H / 2])   # fotoğrafın kendi pikseli → ekran
    o = cv.warpAffine(im, np.hstack([R, (c - R @ c)[:, None]]), (W, H), flags=cv.INTER_CUBIC, borderValue=(114, 114, 114)); t = M @ np.array([*c, 1]) - s * c
    return o, lambda b: [b[0] * s + t[0], b[1] * s + t[1], b[2] * s + t[0], b[3] * s + t[1]]
