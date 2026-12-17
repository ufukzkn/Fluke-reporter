"""Hizalanamayan (belirsiz/uyumsuz) çekimler için yeni hizalama yöntemleri deneyi (16.12.2026).

Amaç: Arşivde hizalanamayan 636 çekimde (359 belirsiz + 277 uyumsuz) ve gerileme kontrolü için
rastgele 150 kabul çekiminde (foto_kalite_deney.py ile aynı tohum=16122026, toplam 786 çekim)
yeni hizalama yöntemlerini tek tek ve birleşik ikinci deneme (cascade) olarak ölçmek.

Veritabanı (index.sqlite), önbellek (ciktilar/onbellek) ve IS2 arşivi YALNIZ SALT OKUNUR açılır.

Varyantlar:
  O           Mevcut üretim yolu (thermal_alignment.align + hot_device_confirm)
  L           Önceki oturumun aydınlatma yöntemi (LAB-L CLAHE 2.0/8x8 + gamma 0.75)
  L_SAFE      Netlik (>=0.13) ve 4-yarı bölgesel önizleme tutarlılığı (>=0.16) kapılı güvenli aydınlatma
  M1_BLUR     Çift taraflı ölçek/bulanıklık uyumlu çok-ölçekli yönelim eşlemesi
  M2_LCN      Yerel gradyan enerji normalizasyonlu (LCN) kenar haritası + gölge CLAHE
  M3_PRIOR    1.832 kabul dağılımından çıkarılan fiziksel öncül (W=850, cx=646, cy=444) düzenlilemesi
  M4_WITNESS  Tamir edilmiş refine_to_ir (p2p98+CLAHE, %79 alan, 850px ölçek) + çoklu-tepe tanıklığı + 4-yarı kapısı
  M5_WIDE_ECC Pencere kenarına çarpan tepelerde geniş pencere araması + ince ölçek/konum yerel optimizasyonu
  M6_CASCADE  Önerilen birleşik ikinci deneme: O kabul değilse ve netlik>=0.13 ise birleşik yöntem, olmazsa L ile birleşik

Kullanım:
  .venv-ml/Scripts/python.exe -X utf8 tools/hiza_yeni_deney.py --cikti ciktilar/_deney/hiza_yeni --is 12 --n 150
"""
from __future__ import annotations

import os
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import argparse
import io
import json
import pathlib
import random
import sqlite3
import sys
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor, as_completed

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))


def aydinlat(b: bytes) -> bytes:
    """arayuz.py cimg(ayd=True) ile birebir aynı dönüşüm (LAB-L CLAHE 2.0/8x8 + gamma 0.75)."""
    import cv2 as cv
    import numpy as np
    im = cv.imdecode(np.frombuffer(b, np.uint8), cv.IMREAD_COLOR)
    lab = cv.cvtColor(im, cv.COLOR_BGR2LAB)
    lab[..., 0] = cv.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(lab[..., 0])
    im = cv.cvtColor(lab, cv.COLOR_LAB2BGR)
    lut = np.array([255 * (i / 255.0) ** 0.75 for i in range(256)], np.uint8)
    im = cv.LUT(im, lut)
    return cv.imencode('.jpg', im, [cv.IMWRITE_JPEG_QUALITY, 95])[1].tobytes()


def foto_netlik_hesapla(vis_b: bytes) -> float:
    """fluke_rapor.foto_netlik ile birebir aynı."""
    import cv2 as cv
    import numpy as np
    from PIL import Image
    g = np.asarray(Image.open(io.BytesIO(vis_b)).convert('L').resize((640, 480), Image.Resampling.BOX), np.float32)
    rng = float(np.percentile(g, 99) - np.percentile(g, 1)) + 1.0
    return float(np.percentile(np.abs(cv.Laplacian(g, cv.CV_32F)), 99)) / rng


def ekran_doymus_mu(pil_rgb) -> bool:
    """fluke_rapor.ekran_doymus ile aynı mantık."""
    import numpy as np
    g = np.asarray(pil_rgb, np.float32)
    return float(np.mean(np.abs(g - g.mean(axis=(0, 1), keepdims=True)))) < 6.0


def merkez(A):
    if not A:
        return None
    ax, bx, ay, by = A
    return [round((384.0 - bx) / ax, 1), round((288.0 - by) / ay, 1)]


def orient_ms(gray, blurs=(1.2, 2.8), weights=(0.55, 0.45), lcn=False):
    """Çok ölçekli ve isteğe bağlı hızlı yerel enerji normalizasyonlu (LCN) yönelim haritası (cos 2θ, sin 2θ)."""
    import cv2 as cv
    import numpy as np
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
        feat = np.stack(((gx * gx - gy * gy) * wt / nsq, 2.0 * gx * gy * wt / nsq), axis=-1)
        acc += w * feat
    return acc


def preview_quad_consistency(ve_640, te_640, mask_640, fit: dict | None) -> float:
    """Önizleme eşleşmesinin 4 yarıdaki (sol, sağ, üst, alt) en düşük benzerliğini döner."""
    import cv2 as cv
    import numpy as np
    import thermal_alignment as ta
    if not fit:
        return 0.0
    M = np.float32([[fit['scale'], 0.0, fit['tx']], [0.0, fit['scale'], fit['ty']]])
    vw = cv.warpAffine(ve_640, M, (ta.WIDTH, ta.HEIGHT))
    wm = (cv.warpAffine(np.ones((ta.HEIGHT, ta.WIDTH), np.float32), M, (ta.WIDTH, ta.HEIGHT)) > 0.99).astype(np.float32)
    valid = mask_640 * wm
    te_m = te_640 * valid[..., None]
    vw_m = vw * valid[..., None]

    def _sim(ys, xs):
        a = vw_m[ys, xs]
        b = te_m[ys, xs]
        bn = float(np.linalg.norm(b))
        if bn < 1e-4:
            return 0.0
        en = float(np.sum(a * a))
        return float(np.sum(a * b) / (np.sqrt(max(en, 1.0)) * bn + 1e-9))

    return round(min(
        _sim(slice(0, 480), slice(0, 320)),
        _sim(slice(0, 480), slice(320, 640)),
        _sim(slice(0, 240), slice(0, 640)),
        _sim(slice(240, 480), slice(0, 640)),
    ), 4)


def fit_preview_adaptive(vis_b: bytes, thumb_b: bytes, netlik: float, base_fit: dict | None = None):
    """Görünür fotoğraf bulanıksa (netlik < 0.18), önizlemeyi uyumlu Gaussian ile yumuşatıp yeniden eşler."""
    import cv2 as cv
    import numpy as np
    import thermal_alignment as ta
    if netlik >= 0.18:
        return base_fit if base_fit is not None else ta.fit_preview(vis_b, thumb_b)
    sigma = float(np.clip((0.20 - netlik) * 16.0, 0.8, 2.6))
    im = cv.imdecode(np.frombuffer(thumb_b, np.uint8), cv.IMREAD_COLOR)
    im = cv.GaussianBlur(im, (0, 0), sigma)
    tb = cv.imencode('.jpg', im, [cv.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()
    fit_b = ta.fit_preview(vis_b, tb)
    if base_fit is not None and fit_b is not None:
        return fit_b if fit_b['similarity'] >= base_fit['similarity'] else base_fit
    return fit_b or base_fit


def build_score_pyramid(vl_1280_proc, t_384_norm, widths=range(800, 921, 10), margin=12,
                        feat_fn=None, precalc_vis_feat=False):
    """13 ölçekli matchTemplate ham skor haritalarını hesaplar.
    Aynı piramitten farklı öncül (prior_lam) ve farklı arama pencereleri (dar/geniş) 1 ms içinde çıkarılır."""
    import cv2 as cv
    import numpy as np
    import thermal_alignment as ta
    tpl_full = ta._orient_features(t_384_norm, 1.2) if feat_fn is None else feat_fn(t_384_norm, True)
    tpl = tpl_full[margin:288 - margin, margin:384 - margin]
    tn = float(np.linalg.norm(tpl))
    ones_tpl = np.ones(tpl.shape[:2], np.float32)

    fv_base = None
    if precalc_vis_feat and feat_fn is not None:
        # 640x480 düzleminde 1 kez çok-ölçekli yönelim haritası çıkarıp ölçeklere INTER_AREA ile indirge (6x hızlı)
        vl_640 = cv.resize(vl_1280_proc, (640, 480), interpolation=cv.INTER_AREA)
        fv_base = feat_fn(vl_640, False)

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
        raw_score = cross / (np.sqrt(np.maximum(energy, 1.0)) * tn + 1e-9)
        pyr.append((int(W), f, raw_score))
    return pyr


def pick_from_pyramid(pyr, center_x=(580, 700), center_y=(330, 590), margin=12, prior_lam=0.0):
    """Önceden hesaplanmış skor piramidinden verilen pencere ve öncül cezasıyla en iyi tepeyi ve dilim adaylarını seçer."""
    import numpy as np
    best = None
    cands = {}
    for W, f, raw_score in pyr:
        ys, xs = np.mgrid[:raw_score.shape[0], :raw_score.shape[1]]
        x0, y0 = (xs - margin) / f, (ys - margin) / f
        cx_g, cy_g = x0 + W / 2.0, y0 + W * 0.375
        ok = (cx_g >= center_x[0]) & (cx_g <= center_x[1]) & (cy_g >= center_y[0]) & (cy_g <= center_y[1])
        if prior_lam > 0.0:
            pen = prior_lam * (
                np.maximum(0.0, np.abs(W - 850.0) - 15.0) / 25.0 +
                np.maximum(0.0, np.abs(cx_g - 646.0) - 15.0) / 22.0 +
                np.maximum(0.0, np.abs(cy_g - 444.0) - 25.0) / 34.0
            )
            eff_score = np.where(ok, raw_score - pen, -1.0)
        else:
            eff_score = np.where(ok, raw_score, -1.0)

        cyb = (cy_g // 25).astype(int)
        for b in np.unique(cyb[ok]):
            s = np.where(cyb == b, eff_score, -1.0)
            jj, ii = np.unravel_index(s.argmax(), s.shape)
            if s[jj, ii] > cands.get(b, {'eff': -2.0})['eff']:
                cands[b] = {'eff': float(s[jj, ii]), 'score': float(raw_score[jj, ii]),
                            'W': W, 'x0': float(x0[jj, ii]), 'y0': float(y0[jj, ii])}

        j, i = np.unravel_index(eff_score.argmax(), eff_score.shape)
        if best is None or eff_score[j, i] > best['eff']:
            far = np.hypot(ys - j, xs - i) > 22
            second_eff = float(np.where(far, eff_score, -1.0).max())
            second_raw = float(np.where(far, np.where(ok, raw_score, -1.0), -1.0).max())
            best = {'eff': float(eff_score[j, i]), 'second_eff': second_eff,
                    'score': float(raw_score[j, i]), 'second': second_raw,
                    'W': W, 'x0': float(x0[j, i]), 'y0': float(y0[j, i])}
    return best, cands


def prep_vis_mid_clahe(vl_1280):
    import cv2 as cv
    import numpy as np
    b_mid = float(vl_1280[240:720, 320:960].mean())
    u8 = np.clip(vl_1280, 0, 255).astype(np.uint8)
    if b_mid < 85:
        gam = 0.68 if b_mid < 45 else 0.82
        u8 = np.clip((u8 / 255.0) ** gam * 255, 0, 255).astype(np.uint8)
    return cv.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8)).apply(u8).astype(np.float32)


def refine_v2(vis_640_norm, t_640_norm, fit: dict, max_shift=72, margin=28):
    """İyileştirilmiş refine_to_ir: p2p98+CLAHE termal, _vis_norm görünür, %79 şablon alanı (margin=28) ve 850px ölçek düzeltmesi."""
    import cv2 as cv
    import numpy as np
    import thermal_alignment as ta
    sc = fit['scale'] * (800.0 / 850.0)
    xc = (320.0 - fit['tx']) / fit['scale']
    yc = (240.0 - fit['ty']) / fit['scale']
    tx_c = 320.0 - sc * xc
    ty_c = 240.0 - sc * yc
    P = max_shift
    m = np.float32([[sc, 0.0, tx_c + P - margin], [0.0, sc, ty_c + P - margin]])
    out_w = (ta.WIDTH - 2 * margin) + 2 * P
    out_h = (ta.HEIGHT - 2 * margin) + 2 * P
    warped = cv.warpAffine(vis_640_norm, m, (out_w, out_h))
    wmask = cv.warpAffine(np.ones_like(vis_640_norm), m, (out_w, out_h))
    fv = orient_ms(warped, blurs=(1.4, 2.8), weights=(0.5, 0.5)) * (wmask > 0.99)[..., None]
    tpl = orient_ms(t_640_norm, blurs=(1.3, 2.6), weights=(0.5, 0.5))[margin:ta.HEIGHT - margin, margin:ta.WIDTH - margin]
    cross = cv.matchTemplate(fv, tpl, cv.TM_CCORR)
    energy = cv.matchTemplate(np.sum(fv * fv, axis=2), np.ones(tpl.shape[:2], np.float32), cv.TM_CCORR)
    score = cross / (np.sqrt(np.maximum(energy, 1.0)) * float(np.linalg.norm(tpl)) + 1e-9)
    _, best, _, (x, y) = cv.minMaxLoc(score)
    dx, dy = P - x, P - y
    a = 0.6 * sc
    A = (a, 1.2 * (tx_c + dx), a, 1.2 * (ty_c + dy))
    return {'dx': dx, 'dy': dy, 'score': float(best), 'A': A, 'boundary': x in (0, 2 * P) or y in (0, 2 * P)}


def fine_local_ncc(fv_640_ms, tpl_384_ms, tn_ms: float, d_cand: dict):
    """Seçilen adayın çevresinde ince ölçek (W ± 6 px, 2 px adım) ve ±4 IR px pencerede çok hızlı yerel ince ayar."""
    import cv2 as cv
    import numpy as np
    margin = 12
    ones_tpl = np.ones(tpl_384_ms.shape[:2], np.float32)
    W0 = int(d_cand['W'])
    cx0 = d_cand['x0'] + W0 / 2.0
    cy0 = d_cand['y0'] + W0 * 0.375
    best = None
    for W in range(max(794, W0 - 6), min(928, W0 + 7), 2):
        f = 384.0 / W
        fv = cv.resize(fv_640_ms, (round(1280 * f), round(960 * f)), interpolation=cv.INTER_AREA)
        ix_c = round((cx0 - W / 2.0) * f + margin)
        iy_c = round((cy0 - W * 0.375) * f + margin)
        R = 4
        xa, ya = max(0, ix_c - R), max(0, iy_c - R)
        xb = min(fv.shape[1], ix_c + R + 1 + tpl_384_ms.shape[1] - 1)
        yb = min(fv.shape[0], iy_c + R + 1 + tpl_384_ms.shape[0] - 1)
        sub = fv[ya:yb, xa:xb]
        if sub.shape[0] < tpl_384_ms.shape[0] or sub.shape[1] < tpl_384_ms.shape[1]:
            continue
        cross = cv.matchTemplate(sub, tpl_384_ms, cv.TM_CCORR)
        energy = cv.matchTemplate(np.sum(sub * sub, axis=2), ones_tpl, cv.TM_CCORR)
        sc = cross / (np.sqrt(np.maximum(energy, 1.0)) * tn_ms + 1e-9)
        _, bval, _, (x, y) = cv.minMaxLoc(sc)
        gx = (xa + x - margin) / f
        gy = (ya + y - margin) / f
        if best is None or bval > best['fine_score']:
            best = {**d_cand, 'W': W, 'x0': float(gx), 'y0': float(gy), 'fine_score': float(bval)}
    return best or d_cand


def is_at_boundary(d: dict, center_x=(580, 700), center_y=(330, 590), tol=5.0) -> bool:
    cx = d['x0'] + d['W'] / 2.0
    cy = d['y0'] + d['W'] * 0.375
    return (cx <= center_x[0] + tol or cx >= center_x[1] - tol or
            cy <= center_y[0] + tol or cy >= center_y[1] - tol)


def hot_confirm_cached(al: dict, h: dict | None, safe_boundary: bool = True, center_x=(580, 700), center_y=(330, 590)):
    """Önceden hesaplanmış hot_device_surface (h) sonucuyla anında sıcak-cihaz teyidi yapar."""
    import numpy as np
    import thermal_alignment as ta
    if al['status'] != 'belirsiz' or not h or h['mass'] < 2000:
        return al
    if safe_boundary and is_at_boundary(h, center_x=center_x, center_y=center_y, tol=4.0):
        return al
    c_fn = lambda d: np.array([d['x0'] + d['W'] / 2.0, d['y0'] + d['W'] * 0.375])
    for name, d in (('ana tepe', al.get('direct')), ('ikincil aday', al.get('fallback'))):
        if d and (not safe_boundary or not is_at_boundary(d, center_x=center_x, center_y=center_y, tol=4.0)):
            if float(np.hypot(*(c_fn(h) - c_fn(d)))) <= 25.0:
                tag = f'sıcak-cihaz teyidi ({name}, kenar-güvenli)' if safe_boundary else f'sıcak-cihaz teyidi: ısının cihaz kutularına düştüğü konum {name} ile uyuştu'
                al.update(status='kabul', affine=ta._affine_768(direct=d), hot_device=h, reason=tag)
                return al
    al['hot_device'] = h
    return al


def strong_direct_ok(d: dict, fit: dict | None, quad_min: float, dist_to_witness: float | None,
                     scaled_feat: bool, use_eff: bool) -> bool:
    s_main = d['eff'] if use_eff else d['score']
    s_sec = d['second_eff'] if use_eff else d['second']
    marj = s_main - s_sec
    if not scaled_feat:
        return d['score'] >= 0.20 and marj >= 0.04
    if d['score'] < 0.235 or marj < 0.052:
        return False
    if fit and fit['similarity'] >= 0.20:
        if quad_min < 0.14 and d['score'] < 0.29:
            return False
        if dist_to_witness is not None and dist_to_witness > 36.0 and marj < 0.068:
            return False
    return True


def decide_standard(d: dict, cands: dict, fit: dict | None, ref: dict | None, h_surf: dict | None,
                    quad_min: float = 1.0, require_quad: bool = False, use_eff: bool = False,
                    scaled_feat: bool = False, safe_hot: bool = False, center_x=(580, 700), center_y=(330, 590)):
    import numpy as np
    import thermal_alignment as ta
    B = ta._affine_768(direct=d)
    al = {'status': 'belirsiz', 'affine': None, 'reason': '', 'direct': d, 'fit': fit, 'ref': ref, 'disagreement': None}
    dist = None
    if fit and ref:
        A = ta._affine_768(fit, ref)
        dist = float(np.hypot(A[0] * 640 + A[1] - B[0] * 640 - B[1], A[2] * 480 + A[3] - B[2] * 480 - B[3]))
        al['disagreement'] = round(dist, 1)

    if strong_direct_ok(d, fit, quad_min, dist, scaled_feat=scaled_feat, use_eff=use_eff):
        al.update(status='kabul', affine=B, reason='doğrudan eşleşme güçlü ve tekil')
        return al

    if dist is not None:
        min_sc = 0.125 if scaled_feat else 0.10
        quad_ok = (not require_quad) or (fit['similarity'] >= 0.22 and quad_min >= 0.16 and
                                         (d['score'] >= (0.15 if scaled_feat else 0.12) or
                                          (fit['similarity'] >= 0.35 and quad_min >= 0.24)))
        if dist <= 25.0 and d['score'] >= min_sc and quad_ok:
            al.update(status='kabul', affine=B, reason='iki yöntem merkezde uyuştu')
            return al

    if (not fit or fit['similarity'] < 0.20) and d['score'] < (0.15 if scaled_feat else 0.12):
        al.update(status='uyumsuz', reason='görünür fotoğraf termal kareyle aynı anı göstermiyor')
        return al

    fb = ta.fallback_pick({k: {'score': v['score'], 'W': v['W'], 'x0': v['x0'], 'y0': v['y0']} for k, v in cands.items()})
    if fb and fb['adj'] >= 0.10 and fb['adj'] - fb['adj_second'] >= 0.02:
        al['fallback'] = fb
        al['fallback_affine'] = ta._affine_768(direct=fb)
    hot_confirm_cached(al, h_surf, safe_boundary=safe_hot, center_x=center_x, center_y=center_y)
    return al


def decide_witness_v2(vis_640_norm, t_640_norm, h_surf: dict | None,
                      d: dict, cands: dict, fit: dict | None, quad_min: float,
                      rv2_cached: dict | None = None, fine_ctx: tuple | None = None,
                      use_eff: bool = True, scaled_feat: bool = False,
                      center_x=(580, 700), center_y=(330, 590)):
    import numpy as np
    import thermal_alignment as ta
    al = {'status': 'belirsiz', 'affine': None, 'reason': '', 'direct': d, 'fit': fit, 'disagreement': None}

    rv2 = rv2_cached
    dist_b0 = None
    if fit and fit['similarity'] >= 0.20:
        if rv2 is None:
            rv2 = refine_v2(vis_640_norm, t_640_norm, fit)
        if not rv2['boundary']:
            A = rv2['A']
            ax_w, ay_w = A[0] * 640.0 + A[1], A[2] * 480.0 + A[3]
            B0 = ta._affine_768(direct=d)
            dist_b0 = float(np.hypot(ax_w - (B0[0] * 640 + B0[1]), ay_w - (B0[2] * 480 + B0[3])))
            al['disagreement'] = round(dist_b0, 1)

    if strong_direct_ok(d, fit, quad_min, dist_b0, scaled_feat=scaled_feat, use_eff=use_eff):
        chosen = fine_local_ncc(*fine_ctx, d) if fine_ctx else d
        al.update(status='kabul', direct=chosen, affine=ta._affine_768(direct=chosen),
                  reason='doğrudan eşleşme güçlü ve tekil')
        return al

    if fit and fit['similarity'] >= 0.23 and quad_min >= 0.16 and rv2 and not rv2['boundary']:
        A = rv2['A']
        ax_w, ay_w = A[0] * 640.0 + A[1], A[2] * 480.0 + A[3]
        min_c_sc = 0.125 if scaled_feat else 0.10
        mid_c_sc = 0.165 if scaled_feat else 0.13
        ranked_c = sorted(cands.values(), key=lambda z: -z['eff'])
        for c in ranked_c:
            if c['score'] < min_c_sc or c['score'] < d['score'] - 0.035:
                continue
            if c['score'] < mid_c_sc and not (fit['similarity'] >= 0.35 and quad_min >= 0.24 and rv2['score'] >= 0.105):
                continue
            if rv2['score'] < 0.115 and fit['similarity'] < 0.35:
                continue
            if is_at_boundary(c, center_x=center_x, center_y=center_y, tol=3.0) and fit['similarity'] < 0.38:
                continue
            B = ta._affine_768(direct=c)
            dist = float(np.hypot(ax_w - (B[0] * 640.0 + B[1]), ay_w - (B[2] * 480.0 + B[3])))
            if dist <= 25.0:
                chosen = fine_local_ncc(*fine_ctx, c) if fine_ctx else c
                al.update(status='kabul', direct=chosen, affine=ta._affine_768(direct=chosen),
                          disagreement=round(dist, 1),
                          reason='iyileştirilmiş önizleme-IR çoklu tepe uzlaşması')
                return al

    if (not fit or fit['similarity'] < 0.20) and d['score'] < (0.15 if scaled_feat else 0.12):
        al.update(status='uyumsuz', reason='görünür fotoğraf termal kareyle aynı anı göstermiyor')
        return al

    fb = ta.fallback_pick({k: {'score': v['score'], 'W': v['W'], 'x0': v['x0'], 'y0': v['y0']} for k, v in cands.items()})
    if fb and fb['adj'] >= 0.10 and fb['adj'] - fb['adj_second'] >= 0.02:
        al['fallback'] = fb
        al['fallback_affine'] = ta._affine_768(direct=fb)
    hot_confirm_cached(al, h_surf, safe_boundary=True, center_x=center_x, center_y=center_y)
    return al


def pack(al: dict, dt_ms: float) -> dict:
    d = al.get('direct') or {}
    return {
        'durum': al['status'],
        'merkez': merkez(al.get('affine')),
        'affine': [round(float(v), 6) for v in al['affine']] if al.get('affine') else None,
        'neden': al.get('reason', ''),
        'skor': round(float(d.get('score', 0.0)), 3),
        'ikinci': round(float(d.get('second', 0.0)), 3),
        'onizleme': round(float((al.get('fit') or {}).get('similarity') or 0.0), 3),
        'fark': al.get('disagreement'),
        'ms': round(dt_ms, 1),
    }


def bir(job):
    import cv2 as cv
    cv.setNumThreads(1)
    import numpy as np
    from PIL import Image
    import is2_temp
    import thermal_alignment as ta

    sha, yol, align_db, sharp_t, boxes = job
    with zipfile.ZipFile(yol) as z:
        names = z.namelist()
        main = max((n for n in names if n.startswith('Images/Main/') and n.endswith('.jpg')), key=lambda n: z.getinfo(n).file_size)
        vis_b = z.read(main)
        thumb_b = z.read(next(n for n in names if n.startswith('Thumbnails/')))

    T, _ = is2_temp.temperature(yol)
    thumb = Image.open(io.BytesIO(thumb_b)).convert('RGB')
    if ekran_doymus_mu(thumb):
        lo_t, hi_t = np.percentile(T, 1), max(np.percentile(T, 99.8), np.percentile(T, 1) + 1e-6)
        cm = cv.applyColorMap(np.clip((T - lo_t) / (hi_t - lo_t) * 255, 0, 255).astype(np.uint8), cv.COLORMAP_INFERNO)
        thumb = Image.fromarray(cv.cvtColor(cm, cv.COLOR_BGR2RGB)).resize((640, 480))
        bio = io.BytesIO(); thumb.save(bio, 'JPEG', quality=90); thumb_b = bio.getvalue()

    vis_pil = Image.open(io.BytesIO(vis_b)).convert('L')
    w_v, h_v = vis_pil.size
    g_v = np.asarray(vis_pil, np.float32)
    bright = round(float(g_v.mean()), 1)
    bright_merkez = round(float(g_v[h_v // 4:3 * h_v // 4, w_v // 4:3 * w_v // 4].mean()), 1)
    netlik = round(foto_netlik_hesapla(vis_b), 4)

    vl_1280 = np.asarray(vis_pil.resize((1280, 960)), np.float32)
    vl_1280_norm = ta._vis_norm(vl_1280)
    vis_640_norm = ta._vis_norm(np.asarray(vis_pil.resize((ta.WIDTH, ta.HEIGHT)), np.float32))
    T_f32 = np.asarray(T, np.float32)
    t_384_norm = ta._t_norm(cv.resize(T_f32, (384, 288), interpolation=cv.INTER_AREA), 'p2p98')
    t_640_norm = ta._t_norm(cv.resize(T_f32, (ta.WIDTH, ta.HEIGHT)), 'p2p98')

    # Önizleme gradyan maskeleri (quad_consistency için 1 kez hesapla)
    ve_raw_640 = ta.gradient_features(ta.rgb(vis_b))
    te_640 = ta.gradient_features(ta.rgb(thumb_b))
    mask_640 = np.ones((ta.HEIGHT, ta.WIDTH), np.float32)
    for x0, y0, x1, y1 in ta.SCREEN_GRAPHICS:
        mask_640[y0:y1, x0:x1] = 0.0

    # Yerel ince ayar (fine_local_ncc) şablonu 1 kez
    fv_640_ms = orient_ms(vis_640_norm, blurs=(1.2, 2.6), weights=(0.55, 0.45))
    tpl_384_ms = orient_ms(t_384_norm, blurs=(1.2, 2.6), weights=(0.55, 0.45))[12:276, 12:372]
    tn_ms = float(np.linalg.norm(tpl_384_ms))
    fine_ctx_raw = (fv_640_ms, tpl_384_ms, tn_ms)

    # Sıcak-cihaz yüzeyi çekim başına 1 kez
    t_hs = time.perf_counter()
    h_std = ta.hot_device_surface(T, boxes) if boxes else None
    ms_h_std = (time.perf_counter() - t_hs) * 1000.0
    h_wide = None

    out = {
        'sha': sha, 'yol': yol, 'onbellek': align_db,
        'bright': bright, 'bright_merkez': bright_merkez,
        'netlik': netlik, 'sharp_termal': round(sharp_t, 4),
    }

    # --- Ham standart skor piramidi (O, M3_PRIOR, M4_WITNESS ve M5_WIDE_ECC için ortak!) ---
    t_pyr0 = time.perf_counter()
    pyr_raw = build_score_pyramid(vl_1280_norm, t_384_norm, feat_fn=None)
    ms_pyr_raw = (time.perf_counter() - t_pyr0) * 1000.0

    # --- 0) O: Mevcut baz çizgisi (pyr_raw üzerinden ta.align ile birebir aynı karar, çifte direct_to_ir yok!) ---
    t0 = time.perf_counter()
    d_o, c_o_25 = pick_from_pyramid(pyr_raw, prior_lam=0.0)
    B_o = ta._affine_768(direct=d_o)
    al_o = {'fit': None, 'ref': None, 'direct': d_o, 'status': 'belirsiz', 'affine': None, 'disagreement': None, 'reason': ''}
    if d_o['score'] >= 0.20 and (d_o['score'] - d_o['second']) >= 0.04:
        al_o.update(status='kabul', affine=B_o, reason='doğrudan eşleşme güçlü ve tekil')
        ms_fp_only = 0.0
    else:
        t_fp1 = time.perf_counter()
        fit_o = ta.fit_preview(vis_b, thumb_b)
        ref_o = ta.refine_to_ir(vis_b, T, fit_o) if fit_o else None
        ms_fp_only = (time.perf_counter() - t_fp1) * 1000.0
        al_o.update(fit=fit_o, ref=ref_o)
        if fit_o and ref_o:
            A_o = ta._affine_768(fit_o, ref_o)
            dist_o = float(np.hypot(A_o[0] * 640 + A_o[1] - B_o[0] * 640 - B_o[1], A_o[2] * 480 + A_o[3] - B_o[2] * 480 - B_o[3]))
            al_o['disagreement'] = round(dist_o, 1)
            if dist_o <= 25.0 and d_o['score'] >= 0.10:
                al_o.update(status='kabul', affine=B_o, reason='iki yöntem merkezde uyuştu')
        if al_o['status'] != 'kabul' and (not fit_o or fit_o['similarity'] < 0.20) and d_o['score'] < 0.12:
            al_o.update(status='uyumsuz', reason='görünür fotoğraf termal kareyle aynı anı göstermiyor (kamera hareketliyken kaydedilmiş)')
        if al_o['status'] == 'belirsiz':
            fb_o = ta.fallback_pick({k: {'score': v['score'], 'W': v['W'], 'x0': v['x0'], 'y0': v['y0']} for k, v in c_o_25.items()})
            if fb_o and fb_o['adj'] >= 0.10 and fb_o['adj'] - fb_o['adj_second'] >= 0.02:
                al_o['fallback'] = fb_o
                al_o['fallback_affine'] = ta._affine_768(direct=fb_o)
    ms_o_align = ms_pyr_raw + ms_fp_only
    used_hot_o = (al_o['status'] == 'belirsiz')
    hot_confirm_cached(al_o, h_std, safe_boundary=False)
    ms_o = ms_o_align + (ms_h_std if used_hot_o else 0.0)
    out['O'] = pack(al_o, ms_o)

    t_fp0 = time.perf_counter()
    fit_raw = al_o.get('fit')
    if fit_raw is None:
        fit_raw = ta.fit_preview(vis_b, thumb_b)
    ref_raw = al_o.get('ref')
    if ref_raw is None and fit_raw is not None:
        ref_raw = ta.refine_to_ir(vis_b, T, fit_raw)
    quad_raw = preview_quad_consistency(ve_raw_640, te_640, mask_640, fit_raw)
    rv2_raw = refine_v2(vis_640_norm, t_640_norm, fit_raw) if (fit_raw and fit_raw['similarity'] >= 0.20) else None
    ms_fp_raw = (time.perf_counter() - t_fp0) * 1000.0 if al_o.get('fit') is None else ms_fp_only

    # --- 1) L: Önceki oturum aydınlatma (pyr_L tek kez hesaplanır ve L, L_SAFE, M6_CASCADE ile paylaşılır!) ---
    t_l0 = time.perf_counter()
    vis_L = aydinlat(vis_b)
    vis_L_pil = Image.open(io.BytesIO(vis_L)).convert('L')
    vl_L_1280_norm = ta._vis_norm(np.asarray(vis_L_pil.resize((1280, 960)), np.float32))
    vis_L_640_norm = ta._vis_norm(np.asarray(vis_L_pil.resize((ta.WIDTH, ta.HEIGHT)), np.float32))
    ve_L_640 = ta.gradient_features(ta.rgb(vis_L))
    pyr_L = build_score_pyramid(vl_L_1280_norm, t_384_norm, feat_fn=None)
    d_l0, c_l_25 = pick_from_pyramid(pyr_L, prior_lam=0.0)
    ms_pyr_L = (time.perf_counter() - t_l0) * 1000.0

    B_l = ta._affine_768(direct=d_l0)
    al_l = {'fit': None, 'ref': None, 'direct': d_l0, 'status': 'belirsiz', 'affine': None, 'disagreement': None, 'reason': ''}
    if d_l0['score'] >= 0.20 and (d_l0['score'] - d_l0['second']) >= 0.04:
        al_l.update(status='kabul', affine=B_l, reason='doğrudan eşleşme güçlü ve tekil')
        ms_fp_L = 0.0
    else:
        t_fpl = time.perf_counter()
        fit_l0 = ta.fit_preview(vis_L, thumb_b)
        ref_l0 = ta.refine_to_ir(vis_L, T, fit_l0) if fit_l0 else None
        ms_fp_L = (time.perf_counter() - t_fpl) * 1000.0
        al_l.update(fit=fit_l0, ref=ref_l0)
        if fit_l0 and ref_l0:
            A_l = ta._affine_768(fit_l0, ref_l0)
            dist_l = float(np.hypot(A_l[0] * 640 + A_l[1] - B_l[0] * 640 - B_l[1], A_l[2] * 480 + A_l[3] - B_l[2] * 480 - B_l[3]))
            al_l['disagreement'] = round(dist_l, 1)
            if dist_l <= 25.0 and d_l0['score'] >= 0.10:
                al_l.update(status='kabul', affine=B_l, reason='iki yöntem merkezde uyuştu')
        if al_l['status'] != 'kabul' and (not fit_l0 or fit_l0['similarity'] < 0.20) and d_l0['score'] < 0.12:
            al_l.update(status='uyumsuz', reason='görünür fotoğraf termal kareyle aynı anı göstermiyor (kamera hareketliyken kaydedilmiş)')
        if al_l['status'] == 'belirsiz':
            fb_l = ta.fallback_pick({k: {'score': v['score'], 'W': v['W'], 'x0': v['x0'], 'y0': v['y0']} for k, v in c_l_25.items()})
            if fb_l and fb_l['adj'] >= 0.10 and fb_l['adj'] - fb_l['adj_second'] >= 0.02:
                al_l['fallback'] = fb_l
                al_l['fallback_affine'] = ta._affine_768(direct=fb_l)
    ms_l_align = ms_pyr_L + ms_fp_L
    used_hot_l = (al_l['status'] == 'belirsiz')
    hot_confirm_cached(al_l, h_std, safe_boundary=False)
    ms_l = ms_l_align + (ms_h_std if used_hot_l else 0.0)
    out['L'] = pack(al_l, ms_l)

    # --- 2) L_SAFE: Netlik ve 4-yarı bölgesel tutarlılık kapılı L ---
    t0 = time.perf_counter()
    if netlik < 0.13:
        al_lsafe = dict(al_o)
        quad_L = 0.0
        fit_L = al_l.get('fit')
    else:
        fit_L = al_l.get('fit') or ta.fit_preview(vis_L, thumb_b)
        ref_L = al_l.get('ref') or (ta.refine_to_ir(vis_L, T, fit_L) if fit_L else None)
        quad_L = preview_quad_consistency(ve_L_640, te_640, mask_640, fit_L)
        d_L = al_l['direct']
        c_L = {0: {'score': d_L['score'], 'eff': d_L['score'], 'W': d_L['W'], 'x0': d_L['x0'], 'y0': d_L['y0']}}
        al_lsafe = decide_standard(d_L, c_L, fit_L, ref_L, h_std, quad_min=quad_L, require_quad=True, safe_hot=True)
    out['L_SAFE'] = pack(al_lsafe, ms_l_align + (time.perf_counter() - t0) * 1000.0)

    # --- 3) M1_BLUR: Çift taraflı bulanıklık/ölçek uyumlu çok-ölçekli eşleme ---
    t0 = time.perf_counter()
    def feat_blur(g, is_th):
        if sharp_t < 0.020 and not is_th:
            g = cv.GaussianBlur(g, (0, 0), 1.6)
        elif netlik < 0.17 and is_th:
            g = cv.GaussianBlur(g, (0, 0), 1.4)
        wc = 0.60 if (sharp_t < 0.020 or netlik < 0.17) else 0.45
        return orient_ms(g, blurs=(1.2, 2.8), weights=(1.0 - wc, wc), lcn=False)

    pyr_m1 = build_score_pyramid(vl_1280_norm, t_384_norm, feat_fn=feat_blur, precalc_vis_feat=True)
    d_m1, c_m1 = pick_from_pyramid(pyr_m1)
    fit_m1 = fit_preview_adaptive(vis_b, thumb_b, netlik, base_fit=fit_raw)
    ref_m1 = ta.refine_to_ir(vis_b, T, fit_m1) if fit_m1 is not fit_raw and fit_m1 else ref_raw
    quad_m1 = preview_quad_consistency(ve_raw_640, te_640, mask_640, fit_m1) if fit_m1 is not fit_raw else quad_raw
    rv2_m1 = refine_v2(vis_640_norm, t_640_norm, fit_m1) if (fit_m1 is not fit_raw and fit_m1 and fit_m1['similarity'] >= 0.20) else rv2_raw
    al_m1 = decide_standard(d_m1, c_m1, fit_m1, ref_m1, h_std, quad_min=quad_m1, require_quad=True,
                            scaled_feat=True, safe_hot=True)
    ms_m1 = (time.perf_counter() - t0) * 1000.0 + (0.0 if netlik < 0.18 else ms_fp_raw)
    out['M1_BLUR'] = pack(al_m1, ms_m1)

    # --- 4) M2_LCN: Yerel enerji normalizasyonlu kenar haritası + gölge CLAHE ---
    t0 = time.perf_counter()
    feat_lcn = lambda g, is_th: orient_ms(g, blurs=(1.2, 2.5), weights=(0.60, 0.40), lcn=True)
    vl_mid = prep_vis_mid_clahe(vl_1280)
    pyr_m2 = build_score_pyramid(vl_mid, t_384_norm, feat_fn=feat_lcn, precalc_vis_feat=True)
    d_m2, c_m2 = pick_from_pyramid(pyr_m2)
    al_m2 = decide_standard(d_m2, c_m2, fit_raw, ref_raw, h_std, quad_min=quad_raw, require_quad=True,
                            scaled_feat=True, safe_hot=True)
    ms_m2 = (time.perf_counter() - t0) * 1000.0 + ms_fp_raw
    out['M2_LCN'] = pack(al_m2, ms_m2)

    # --- 5) M3_PRIOR: 1.832 kabul çekimden ampirik fiziksel öncül düzenlilemesi ---
    t0 = time.perf_counter()
    d_m3, c_m3 = pick_from_pyramid(pyr_raw, prior_lam=0.012)
    al_m3 = decide_standard(d_m3, c_m3, fit_raw, ref_raw, h_std, quad_min=quad_raw, require_quad=True,
                            use_eff=True, scaled_feat=False, safe_hot=True)
    ms_m3 = ms_pyr_raw + (time.perf_counter() - t0) * 1000.0 + ms_fp_raw
    out['M3_PRIOR'] = pack(al_m3, ms_m3)

    # --- 6) M4_WITNESS: Tamir edilmiş refine_v2 + çoklu-tepe (cands) uzlaşması + 4-yarı kapısı ---
    t0 = time.perf_counter()
    d_m4, c_m4 = pick_from_pyramid(pyr_raw, prior_lam=0.008)
    al_m4 = decide_witness_v2(vis_640_norm, t_640_norm, h_std,
                              d_m4, c_m4, fit_raw, quad_raw, rv2_cached=rv2_raw, fine_ctx=None,
                              use_eff=True, scaled_feat=False)
    ms_m4 = ms_pyr_raw + (time.perf_counter() - t0) * 1000.0 + ms_fp_raw
    out['M4_WITNESS'] = pack(al_m4, ms_m4)

    # --- 7) M5_WIDE_ECC: Kenar pencere genişletme + ince ölçek/konum optimizasyonu ---
    t0 = time.perf_counter()
    d0 = al_o['direct']
    if is_at_boundary(d0):
        cx_rng, cy_rng = (525, 755), (240, 650)
        d_m5, c_m5 = pick_from_pyramid(pyr_raw, center_x=cx_rng, center_y=cy_rng, prior_lam=0.004)
        if boxes:
            h_wide = ta.hot_device_surface(T, boxes, center_x=cx_rng, center_y=cy_rng)
        h_m5 = h_wide
    else:
        cx_rng, cy_rng = (580, 700), (330, 590)
        d_m5, c_m5 = d_m4, c_m4
        h_m5 = h_std
    al_m5 = decide_standard(d_m5, c_m5, fit_raw, ref_raw, h_m5, quad_min=quad_raw, require_quad=True,
                            use_eff=True, scaled_feat=False, safe_hot=True, center_x=cx_rng, center_y=cy_rng)
    if al_m5['status'] == 'kabul' and al_m5.get('direct'):
        fn_d = fine_local_ncc(*fine_ctx_raw, al_m5['direct'])
        al_m5.update(direct=fn_d, affine=ta._affine_768(direct=fn_d))
    ms_m5 = ms_pyr_raw + (time.perf_counter() - t0) * 1000.0 + ms_fp_raw
    out['M5_WIDE_ECC'] = pack(al_m5, ms_m5)

    # --- 8) M6_CASCADE: Önerilen Birleşik İkinci Deneme Stratejisi ---
    # Üretimde O çalıştığında pyr_raw, fit_raw ve h_std zaten hesaplanmış olur; ek süre yalnız yeni işlemlerin süresidir.
    t_cas = time.perf_counter()
    if al_o['status'] == 'kabul':
        out['M6_CASCADE'] = pack(al_o, 0.0)
    elif netlik < 0.13:
        out['M6_CASCADE'] = pack(al_o, 0.5)
    else:
        cx_r, cy_r = ((525, 755), (240, 650)) if is_at_boundary(d_m4) else ((580, 700), (330, 590))
        if cx_r != (580, 700) and h_wide is None and boxes:
            h_wide = ta.hot_device_surface(T, boxes, center_x=cx_r, center_y=cy_r)
        h_cas = h_wide if cx_r != (580, 700) else h_std
        d_a0, c_a0 = pick_from_pyramid(pyr_raw, center_x=cx_r, center_y=cy_r,
                                       prior_lam=0.004 if cx_r != (580, 700) else 0.008)
        al_cas = decide_witness_v2(vis_640_norm, t_640_norm, h_cas,
                                   d_a0, c_a0, fit_m1, quad_m1, rv2_cached=rv2_m1, fine_ctx=fine_ctx_raw,
                                   use_eff=True, scaled_feat=False, center_x=cx_r, center_y=cy_r)
        if al_cas['status'] != 'kabul':
            # M2_LCN ve M1_BLUR piramitlerinin birleşik ağırlıklı skoru (yeniden Sobel/matchTemplate hesaplamadan anında füzyon!)
            pyr_comb = [(w1, f1, 0.45 * s1 + 0.55 * s2) for (w1, f1, s1), (_, _, s2) in zip(pyr_m1, pyr_m2)]
            d_c, c_c = pick_from_pyramid(pyr_comb, center_x=cx_r, center_y=cy_r,
                                         prior_lam=0.008 if cx_r == (580, 700) else 0.004)
            al_cas = decide_witness_v2(vis_640_norm, t_640_norm, h_cas,
                                       d_c, c_c, fit_m1, quad_m1, rv2_cached=rv2_m1, fine_ctx=fine_ctx_raw,
                                       use_eff=True, scaled_feat=True, center_x=cx_r, center_y=cy_r)

        if al_cas['status'] == 'kabul':
            al_cas['reason'] = 'birleşik 2. deneme (ham): ' + al_cas['reason']
            ms_ek = (time.perf_counter() - t_cas) * 1000.0 + (ms_m1 - ms_fp_raw) * 0.5
            out['M6_CASCADE'] = pack(al_cas, ms_ek)
        else:
            fit_L2 = fit_L or ta.fit_preview(vis_L, thumb_b)
            quad_L2 = quad_L if netlik >= 0.13 else preview_quad_consistency(ve_L_640, te_640, mask_640, fit_L2)
            d_cl, c_cl = pick_from_pyramid(pyr_L, center_x=cx_r, center_y=cy_r,
                                           prior_lam=0.008 if cx_r == (580, 700) else 0.004)
            fv_L_640_ms = orient_ms(vis_L_640_norm, blurs=(1.2, 2.6), weights=(0.55, 0.45))
            al_cas_l = decide_witness_v2(vis_L_640_norm, t_640_norm, h_cas,
                                         d_cl, c_cl, fit_L2, quad_L2, rv2_cached=None,
                                         fine_ctx=(fv_L_640_ms, tpl_384_ms, tn_ms),
                                         use_eff=True, scaled_feat=False, center_x=cx_r, center_y=cy_r)
            ms_ek = (time.perf_counter() - t_cas) * 1000.0 + ms_l_align
            if al_cas_l['status'] == 'kabul':
                al_cas_l['reason'] = 'birleşik 2. deneme (aydınlatmalı): ' + al_cas_l['reason']
                out['M6_CASCADE'] = pack(al_cas_l, ms_ek)
            else:
                out['M6_CASCADE'] = pack(al_o, ms_ek)

    out['quad_raw'] = quad_raw
    return out


def load_ro_jobs(arsiv: pathlib.Path, n_kabul: int, shas: list[str] | None):
    """index.sqlite ve ciktilar/onbellek dosyalarını YALNIZ SALT OKUNUR (mode=ro) açarak hafif iş listesi döner."""
    import thermal_alignment as ta
    from rapor_index import DB, CACHE
    con = sqlite3.connect(f'file:{DB.as_posix()}?mode=ro', uri=True)
    con.row_factory = sqlite3.Row
    sql = 'SELECT a.sha, a.hiza, (SELECT MIN(yol) FROM dosya d WHERE d.sha=a.sha) yol FROM analiz a ORDER BY a.sha'
    rows = [dict(r) for r in con.execute(sql)]
    con.close()
    if shas:
        sec = [r for r in rows if r['sha'] in shas]
    else:
        rnd = random.Random(16122026)
        kab = [r for r in rows if r['hiza'] == 'kabul']
        rnd.shuffle(kab)
        sec = [r for r in rows if r['hiza'] in ('belirsiz', 'uyumsuz')] + kab[:n_kabul]
    jobs = []
    for r in sec:
        if not r['yol']:
            continue
        p = arsiv / r['yol']
        af = CACHE / r['sha'][:2] / r['sha'] / 'analiz.json'
        if p.exists() and af.exists():
            an = json.loads(af.read_text(encoding='utf-8'))
            W_im, H_im = an['W'], an['H']
            boxes = [[round(d['xyxy'][0] * 1280 / W_im, 1), round(d['xyxy'][1] * 960 / H_im, 1),
                      round(d['xyxy'][2] * 1280 / W_im, 1), round(d['xyxy'][3] * 960 / H_im, 1)]
                     for d in an['dets'] if d['cls'] not in ta.HOT_EXCLUDE]
            sharp_t = float(an.get('sharp') or 0.03)
            jobs.append((r['sha'], str(p), an['align'], sharp_t, boxes))
    return jobs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--arsiv', default=str(ROOT.parent / '2026 KAYITLARI'))
    ap.add_argument('--cikti', default=str(ROOT / 'ciktilar' / '_deney' / 'hiza_yeni'))
    ap.add_argument('--n', type=int, default=150, help='rastgele kabul örneği (gerileme kontrolü; 636 hizasızın tamamı alınır)')
    ap.add_argument('--is', dest='isci', type=int, default=10)
    ap.add_argument('--sha', nargs='*', help='yalnız bu çekimler')
    ap.add_argument('--devam', action='store_true', help='mevcut sonuc.json varsa kalan çekimlerden devam et')
    a = ap.parse_args()

    out_dir = pathlib.Path(a.cikti)
    out_dir.mkdir(parents=True, exist_ok=True)
    sonuc_f = out_dir / 'sonuc.json'

    jobs = load_ro_jobs(pathlib.Path(a.arsiv), a.n, a.sha)
    order_map = {j[0]: idx for idx, j in enumerate(jobs)}

    done_map = {}
    if a.devam and sonuc_f.exists():
        for item in json.loads(sonuc_f.read_text(encoding='utf-8')):
            if item['sha'] in order_map:
                done_map[item['sha']] = item
        print(f'Devam modu: {len(done_map)} hazır, {len(jobs) - len(done_map)} kalan.', flush=True)

    todo = [j for j in jobs if j[0] not in done_map]
    print(f'{len(todo)} çekim işlenecek (toplam hedef {len(jobs)}), {a.isci} işçi...', flush=True)

    t_start = time.time()
    res = list(done_map.values())
    if todo:
        with ProcessPoolExecutor(a.isci) as ex:
            futs = [ex.submit(bir, j) for j in todo]
            for i, fut in enumerate(as_completed(futs), 1):
                res.append(fut.result())
                if i % 50 == 0 or i == 1 or i == len(todo):
                    el = time.time() - t_start
                    print(f'{len(done_map) + i}/{len(jobs)} ({el:.1f}s)', flush=True)
                    res_sorted = sorted(res, key=lambda x: order_map.get(x['sha'], 999999))
                    sonuc_f.write_text(json.dumps(res_sorted, ensure_ascii=False), encoding='utf-8')

    res_sorted = sorted(res, key=lambda x: order_map.get(x['sha'], 999999))
    sonuc_f.write_text(json.dumps(res_sorted, ensure_ascii=False), encoding='utf-8')
    print(f'Bitti: {len(res_sorted)} çekim, toplam {time.time() - t_start:.1f}s', flush=True)


if __name__ == '__main__':
    main()
