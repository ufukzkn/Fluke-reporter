"""Hizalanamayan çekimler — 2. Tur Deneyi: M4_WITNESS sonrası kalanlar, karanlık/bulanık/düz-termal ve epipolar kısıt (18.12.2026).

Amaç:
  1) M4_WITNESS'in bilinen tek yanlış kabulünü (#8 U2-TR21ADP15/IR_00152 (2)) iç-bölge tutarlılık kapısı
     (core_sim, y=105..385, x=150..490) ile doğrulardan 0 kayıpla elemek (M4_CORE).
  2) Fluke TiS75+ dikey çift-lens epipolar geometrisini (cx_true ≈ cx_fit + 0.6 ± 6 px, W_true ≈ 1.0625 * W_fit ± 11 px;
     paralaks yalnız dikey cy ekseninde!) kullanarak M4 sonrası kalan 232 belirsiz ve 278 uyumsuz çekimde
     süreden aşırı kaybetmeden güvenli kazanç sağlamak:
       - R1_EPIPOLAR : Dikey epipolar kısıtlı refine_epi (max_dx=12, max_dy=56) + 2B-NMS + (W_fit, cx_fit) tüp araması
                       + zayıf kenarda hızlı çok-ölçekli/LCN (640x480 önhazırlıklı, +70 ms) yedekleme.
       - R2_DARK     : Yalnız karanlık/gölgeli çekimlerde (bright < 72 veya bright_merkez < 78) ön-gürültü bastırmalı
                       adaptif gölge-gamma + LAB-CLAHE (görünür + önizleme L kanalı) ile yeniden fit_preview + R1_EPIPOLAR.
       - R3_BLUR     : Yalnız yumuşak/hafif bulanık çekimlerde (0.10 <= netlik < 0.20) aşağı-ölçekli PSF yumuşatmalı
                       fit_preview + kaba yapısal ölçek (sigma=2.4, 4.8) epipolar eşleme (0.10..0.13 aralığında sıkı kapılı).
       - R4_FLAT     : Soğuk/düz termal panolarda (sharp_termal < 0.020) çok yüksek 5-bölge önizleme tutarlılığı
                       (oniz >= 0.45, q4 >= 0.32, core >= 0.32) varsa düşük eşikli epipolar tepe uzlaşması.
       - R_COMBO     : Önerilen hızlı kademeli (cascade) ikinci deneme (O kabul değilse: R1_EPIPOLAR -> koşullu R2_DARK / R3_BLUR / R4_FLAT).
  3) Uyumsuz ama fotoğrafı net (netlik >= 0.13) çekimlerde kamera ekranı (Thumbnails/) IR-Fusion kenar zenginliği
     ve kullanılabilirlik metriklerini ölçmek.

Kurallar:
  - Arşiv (2026 KAYITLARI), index.sqlite ve ciktilar/onbellek YALNIZ SALT OKUNUR açılır.
  - Üretim koduna dokunulmaz; çıktılar ciktilar/_deney/hiza_kalanlar/ altına yazılır.

Kullanım:
  .venv-ml/Scripts/python.exe -X utf8 tools/hiza_kalanlar_deney.py --cikti ciktilar/_deney/hiza_kalanlar --is 10
"""
from __future__ import annotations

import os
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import argparse
import io
import json
import math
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


def dark_shadow_lift(vis_b: bytes, bright_merkez: float) -> bytes:
    """Karanlık/gölgeli panolar için JPEG blok gürültüsünü patlatmadan adaptif gölge açma + LAB-CLAHE."""
    import cv2 as cv
    import numpy as np
    im = cv.imdecode(np.frombuffer(vis_b, np.uint8), cv.IMREAD_COLOR)
    # 1) Karanlık bölgelerdeki 8-bit JPEG kuantizasyon basamaklarını hafifçe yumuşat
    im_dn = cv.GaussianBlur(im, (0, 0), 0.75)
    lab = cv.cvtColor(im_dn, cv.COLOR_BGR2LAB)
    L = lab[..., 0].astype(np.float32)
    # 2) Merkez parlaklığı hedef ~110 seviyesine çekecek adaptif gamma (0.38..0.72 aralığında sınırlı)
    bm = max(14.0, min(120.0, float(bright_merkez)))
    gamma = float(np.clip(math.log(0.43) / math.log(bm / 255.0), 0.38, 0.72))
    L_gam = np.clip(((L / 255.0) ** gamma) * 255.0, 0, 255).astype(np.uint8)
    # 3) Yerel kontrast (CLAHE)
    lab[..., 0] = cv.createCLAHE(clipLimit=2.6, tileGridSize=(8, 8)).apply(L_gam)
    out = cv.cvtColor(lab, cv.COLOR_LAB2BGR)
    return cv.imencode('.jpg', out, [cv.IMWRITE_JPEG_QUALITY, 94])[1].tobytes()


def preview_clahe(thumb_b: bytes) -> bytes:
    """Karanlık panolarda kamera ekranındaki soluk IR-Fusion görünür katmanını belirginleştirir."""
    import cv2 as cv
    import numpy as np
    im = cv.imdecode(np.frombuffer(thumb_b, np.uint8), cv.IMREAD_COLOR)
    lab = cv.cvtColor(im, cv.COLOR_BGR2LAB)
    lab[..., 0] = cv.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(lab[..., 0])
    out = cv.cvtColor(lab, cv.COLOR_LAB2BGR)
    return cv.imencode('.jpg', out, [cv.IMWRITE_JPEG_QUALITY, 94])[1].tobytes()


def preview_region_metrics(ve_640, te_640, mask_640, fit: dict | None) -> tuple[float, float]:
    """Önizleme eşleşmesinin 4-yarı minimumunu (q4) ve dış pano kasasını dışarıda bırakan iç-bölge (core) benzerliğini döner."""
    import cv2 as cv
    import numpy as np
    import thermal_alignment as ta
    if not fit:
        return 0.0, 0.0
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

    q4 = min(
        _sim(slice(0, 480), slice(0, 320)),
        _sim(slice(0, 480), slice(320, 640)),
        _sim(slice(0, 240), slice(0, 640)),
        _sim(slice(240, 480), slice(0, 640)),
    )
    # İç bölge (core): dış metal pano çerçevesini dışarıda bırakan orta cihaz bölgesi
    core = _sim(slice(105, 385), slice(150, 490))
    return round(q4, 4), round(core, 4)


def fit_to_ir_prior(fit: dict) -> tuple[float, float, float]:
    """160 yüksek güvenli kabul çekiminden kalibre edilen fit_preview -> 1280x960 IR ayak izi tahmini:
       W_est = 1.0625 * (1280 / scale)   [850/800 optik oran, MAE = 11.0 px]
       cx_est = 2 * (320 - tx) / scale + 0.6   [dikey lens dizilimi -> yatay paralaks std = 5.6 px]
       cy_est = 2 * (240 - ty) / scale + 13.4  [dikey paralaks medyan +13.4 px, std = 32.5 px]
    """
    sc = fit['scale']
    w_est = 1.0625 * (1280.0 / sc)
    cx_est = 2.0 * (320.0 - fit['tx']) / sc + 0.6
    cy_est = 2.0 * (240.0 - fit['ty']) / sc + 13.4
    return w_est, cx_est, cy_est


def refine_epipolar(vis_640_norm, t_640_norm, fit: dict, max_dx=14, max_dy=58, margin=28,
                    blurs=(1.4, 2.8), weights=(0.5, 0.5)):
    """Dikey epipolar kısıtlı önizleme->IR ince kayma araması.
    Eski refine_v2 ±72x±72 px kare ararken burada yatay kayma ±14 px (1280'de ±28 px > 4.5 sigma) ile sınırlanır;
    yan pano dikmesine/kablo kanalına yatay sıçrama engellenir ve ~3x hızlı çalışır (~55 ms)."""
    import cv2 as cv
    import numpy as np
    import thermal_alignment as ta
    from hiza_yeni_deney import orient_ms

    sc = fit['scale'] * (800.0 / 850.0)
    xc = (320.0 - fit['tx']) / fit['scale']
    yc = (240.0 - fit['ty']) / fit['scale']
    tx_c = 320.0 - sc * xc
    ty_c = 240.0 - sc * yc
    Px, Py = max_dx, max_dy
    m = np.float32([[sc, 0.0, tx_c + Px - margin], [0.0, sc, ty_c + Py - margin]])
    out_w = (ta.WIDTH - 2 * margin) + 2 * Px
    out_h = (ta.HEIGHT - 2 * margin) + 2 * Py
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
    A = (a, 1.2 * (tx_c + dx), a, 1.2 * (ty_c + dy))
    # Yatayda sınıra dayanmak yan sütuna çekilme belirtisidir; yalnız dikey sınır veya her ikisi kontrol edilir
    bnd_y = (y in (0, 2 * Py))
    bnd_x = (x in (0, 2 * Px))
    return {'dx': dx, 'dy': dy, 'score': float(best), 'A': A, 'boundary': bnd_y, 'boundary_x': bnd_x}


def pick_2d_nms(pyr, center_x=(580, 700), center_y=(330, 590), margin=12, prior_lam=0.008,
                epi_prior: tuple[float, float, float] | None = None, top_k=14, nms_px=20.0):
    """Skor piramidinden 2B Non-Maximum Suppression ile en güçlü top_k tepeyi çıkarır.
    epi_prior=(W_est, cx_est, cy_est) verilirse aramayı fiziksel epipolar tüp (|W-W_est|<=24, |cx-cx_est|<=18, |cy-cy_est|<=62)
    içinde yapar; yatay yan sütun ve yanlış ölçek tepeleri tamamen elenir (~2 ms)."""
    import numpy as np
    best = None
    raw_peaks = []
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
            pen = prior_lam * (
                np.maximum(0.0, np.abs(W - 850.0) - 15.0) / 25.0 +
                np.maximum(0.0, np.abs(cx_g - 646.0) - 15.0) / 22.0 +
                np.maximum(0.0, np.abs(cy_g - 444.0) - 25.0) / 34.0
            )
            if epi_prior is not None:
                pen = pen + 0.006 * (np.abs(cx_g - epi_prior[1]) / 12.0 + np.abs(W - epi_prior[0]) / 18.0)
            eff_score = np.where(ok, raw_score - pen, -1.0)
        else:
            eff_score = np.where(ok, raw_score, -1.0)

        # Her ölçekte yerel en iyi 4 tepeyi topla (22 IR px maskeyle)
        work = eff_score.copy()
        for _ in range(4):
            j, i = np.unravel_index(work.argmax(), work.shape)
            val = float(work[j, i])
            if val <= -0.5:
                break
            far = np.hypot(ys - j, xs - i) > 18
            sec_eff = float(np.where(far, eff_score, -1.0).max())
            sec_raw = float(np.where(far, np.where(ok, raw_score, -1.0), -1.0).max())
            cand = {
                'eff': val, 'second_eff': sec_eff,
                'score': float(raw_score[j, i]), 'second': sec_raw,
                'W': int(W), 'x0': float(x0[j, i]), 'y0': float(y0[j, i]),
                'cx': float(cx_g[j, i]), 'cy': float(cy_g[j, i]),
            }
            raw_peaks.append(cand)
            if best is None or val > best['eff']:
                best = cand
            work = np.where(np.hypot(ys - j, xs - i) > 14, work, -1.0)

    # Ölçekler arası 2B-NMS (1280x960 merkez mesafesi nms_px ve ölçek farkı <=20 ise birleştir)
    raw_peaks.sort(key=lambda c: -c['eff'])
    nms_list = []
    for c in raw_peaks:
        if any(math.hypot(c['cx'] - k['cx'], c['cy'] - k['cy']) < nms_px and abs(c['W'] - k['W']) <= 20 for k in nms_list):
            continue
        nms_list.append(c)
        if len(nms_list) >= top_k:
            break
    return best, nms_list


def core_gate_ok(fit: dict | None, q4: float, core: float) -> bool:
    """#8 (U2-TR21ADP15/IR_00152 (2), core=0.064) gibi dış kasa eşleşip pano içi farklı olan komşu hücre çekimlerini eler."""
    if not fit or fit['similarity'] < 0.23:
        return True  # saf termal ekranlarda önizleme tanığı zaten kullanılmaz
    if core >= 0.10:
        return True
    # Ekran ortasındaki nişangâh/etiket küçük kutuyu örttüyse ancak genel ve 4-yarı benzerliği çok yüksekse izin ver (ör. IR_00632: oniz=0.45, q4=0.40)
    return fit['similarity'] >= 0.40 and q4 >= 0.35


def decide_m4_core(vis_640_norm, t_640_norm, h_surf, d, cands, fit, q4: float, core: float, rv2_cached=None):
    """M4_WITNESS + core_sim iç-bölge tutarlılık kapısı."""
    import numpy as np
    import thermal_alignment as ta
    from hiza_yeni_deney import refine_v2, is_at_boundary, hot_confirm_cached

    al = {'status': 'belirsiz', 'affine': None, 'reason': '', 'direct': d, 'fit': fit, 'disagreement': None}
    if d is None:
        return al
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

    # 1) Öncüllü güçlü doğrudan tepe: ham marj < 0.040 ve skor < 0.24 ise (öncül desteğiyle geçtiyse) core_gate_ok şart!
    raw_marj = d['score'] - d['second']
    eff_marj = d['eff'] - d['second_eff']
    if d['score'] >= 0.20 and eff_marj >= 0.04:
        if raw_marj >= 0.040 or d['score'] >= 0.24 or core_gate_ok(fit, q4, core):
            al.update(status='kabul', affine=ta._affine_768(direct=d), reason='doğrudan eşleşme güçlü ve tekil (core korumalı)')
            return al

    # 2) Çoklu-tepe önizleme-IR uzlaşması (core_gate_ok zorunlu!)
    if fit and fit['similarity'] >= 0.23 and q4 >= 0.16 and core_gate_ok(fit, q4, core) and rv2 and not rv2['boundary']:
        A = rv2['A']
        ax_w, ay_w = A[0] * 640.0 + A[1], A[2] * 480.0 + A[3]
        ranked_c = sorted(cands.values() if isinstance(cands, dict) else cands, key=lambda z: -z['eff'])
        for c in ranked_c:
            if c['score'] < 0.10 or c['score'] < d['score'] - 0.035:
                continue
            if c['score'] < 0.13 and not (fit['similarity'] >= 0.35 and q4 >= 0.24 and rv2['score'] >= 0.105):
                continue
            if rv2['score'] < 0.115 and fit['similarity'] < 0.35:
                continue
            if is_at_boundary(c, tol=3.0) and fit['similarity'] < 0.38:
                continue
            B = ta._affine_768(direct=c)
            dist = float(np.hypot(ax_w - (B[0] * 640.0 + B[1]), ay_w - (B[2] * 480.0 + B[3])))
            if dist <= 25.0:
                al.update(status='kabul', direct=c, affine=B, disagreement=round(dist, 1),
                          reason='iyileştirilmiş önizleme-IR çoklu tepe uzlaşması (core korumalı)')
                return al

    if (not fit or fit['similarity'] < 0.20) and d['score'] < 0.12:
        al.update(status='uyumsuz', reason='görünür fotoğraf termal kareyle aynı anı göstermiyor')
        return al

    c_dict = cands if isinstance(cands, dict) else {i: c for i, c in enumerate(cands)}
    fb = ta.fallback_pick({k: {'score': v['score'], 'W': v['W'], 'x0': v['x0'], 'y0': v['y0']} for k, v in c_dict.items()})
    if fb and fb['adj'] >= 0.10 and fb['adj'] - fb['adj_second'] >= 0.02:
        al['fallback'] = fb
        al['fallback_affine'] = ta._affine_768(direct=fb)
    if core_gate_ok(fit, q4, core):
        hot_confirm_cached(al, h_surf, safe_boundary=True)
    return al


def decide_epipolar(pyr_raw, pyr_ms_lazy_fn, vis_640_norm, t_640_norm, h_surf,
                    fit: dict | None, q4: float, core: float, sharp_t: float,
                    tag_prefix: str = 'epipolar', strict_blur: bool = False, scaled_direct: bool = False):
    """Dikey epipolar kısıtlı (cx_fit, W_fit tüpü + refine_epipolar) + çok-ölçekli/LCN yedekli hızlı karar."""
    import numpy as np
    import thermal_alignment as ta
    from hiza_yeni_deney import is_at_boundary, hot_confirm_cached

    d_std, c_std = pick_2d_nms(pyr_raw, prior_lam=0.008, epi_prior=None)
    al = {'status': 'belirsiz', 'affine': None, 'reason': '', 'direct': d_std, 'fit': fit, 'disagreement': None}
    if d_std is None:
        return al

    # Bulanık sınır bölgesinde (0.10 <= netlik < 0.13) tek taraflı direct kabulüne izin verme; çok sıkı 5-bölge önizleme şart
    if not strict_blur:
        raw_marj = d_std['score'] - d_std['second']
        eff_marj = d_std['eff'] - d_std['second_eff']
        min_ds = 0.245 if scaled_direct else 0.20
        min_dm = 0.054 if scaled_direct else 0.04
        if d_std['score'] >= min_ds and eff_marj >= min_dm:
            if (not scaled_direct and (raw_marj >= 0.040 or d_std['score'] >= 0.24)) or core_gate_ok(fit, q4, core):
                if not (scaled_direct and fit and fit['similarity'] >= 0.22 and q4 < 0.15 and d_std['score'] < 0.29):
                    al.update(status='kabul', affine=ta._affine_768(direct=d_std),
                              reason=f'{tag_prefix}: doğrudan eşleşme güçlü ve tekil')
                    return al

    min_fit = 0.34 if strict_blur else 0.23
    min_q4 = 0.22 if strict_blur else 0.16
    min_core = 0.20 if strict_blur else 0.10
    max_agree = 18.0 if strict_blur else 25.0

    if fit and not fit.get('boundary') and fit['similarity'] >= min_fit and q4 >= min_q4 and (core >= min_core or (not strict_blur and core_gate_ok(fit, q4, core))):
        epi_p = fit_to_ir_prior(fit)
        # 1) Önce ham skor piramidinde epipolar tüp içindeki 2B-NMS adaylarına bak
        d_epi, c_epi = pick_2d_nms(pyr_raw, prior_lam=0.008, epi_prior=epi_p)
        repi = refine_epipolar(vis_640_norm, t_640_norm, fit,
                               blurs=(1.8, 3.6) if (sharp_t < 0.020 or strict_blur) else (1.4, 2.8))
        if not repi['boundary'] and d_epi is not None:
            A = repi['A']
            ax_w, ay_w = A[0] * 640.0 + A[1], A[2] * 480.0 + A[3]
            for c in c_epi:
                if c['score'] < (0.115 if strict_blur else 0.095):
                    continue
                if c['score'] < (0.135 if strict_blur else 0.125) and not (fit['similarity'] >= 0.35 and q4 >= 0.24 and core >= 0.18 and repi['score'] >= 0.10):
                    continue
                if repi['score'] < 0.105 and fit['similarity'] < 0.36:
                    continue
                if is_at_boundary(c, tol=3.0) and fit['similarity'] < 0.38:
                    continue
                B = ta._affine_768(direct=c)
                dist = float(np.hypot(ax_w - (B[0] * 640.0 + B[1]), ay_w - (B[2] * 480.0 + B[3])))
                if dist <= max_agree:
                    al.update(status='kabul', direct=c, affine=B, disagreement=round(dist, 1),
                              reason=f'{tag_prefix}: epipolar tüp çoklu-tepe uzlaşması')
                    return al

        # 2) Ham piramitte uzlaşma çıkmadıysa: kaba çok-ölçekli + LCN özellik piramidini yalnız bu çekim için üret (~70 ms)
        if pyr_ms_lazy_fn is not None:
            pyr_ms = pyr_ms_lazy_fn()
            d_ms, c_ms = pick_2d_nms(pyr_ms, prior_lam=0.008, epi_prior=epi_p)
            repi_c = refine_epipolar(vis_640_norm, t_640_norm, fit, blurs=(2.2, 4.4), weights=(0.5, 0.5))
            for rw in (repi, repi_c):
                if rw['boundary'] or d_ms is None:
                    continue
                A = rw['A']
                ax_w, ay_w = A[0] * 640.0 + A[1], A[2] * 480.0 + A[3]
                for c in c_ms:
                    if c['score'] < (0.14 if strict_blur else 0.12):
                        continue
                    if c['score'] < 0.16 and not (fit['similarity'] >= 0.36 and q4 >= 0.25 and core >= 0.20 and rw['score'] >= 0.105):
                        continue
                    if rw['score'] < 0.11 and fit['similarity'] < 0.38:
                        continue
                    if is_at_boundary(c, tol=3.0) and fit['similarity'] < 0.40:
                        continue
                    B = ta._affine_768(direct=c)
                    dist = float(np.hypot(ax_w - (B[0] * 640.0 + B[1]), ay_w - (B[2] * 480.0 + B[3])))
                    if dist <= max_agree:
                        al.update(status='kabul', direct=c, affine=B, disagreement=round(dist, 1),
                                  reason=f'{tag_prefix}: çok-ölçekli LCN epipolar uzlaşma')
                        return al

    # Saf-termal/karanlık ekran yüzünden fit_preview düşük kaldığında çok-ölçekli LCN doğrudan eşleşmesi çok güçlüyse (>=0.255, marj>=0.055)
    if not strict_blur and pyr_ms_lazy_fn is not None and (not fit or fit['similarity'] < 0.23):
        pyr_ms = pyr_ms_lazy_fn()
        d_ms0, _ = pick_2d_nms(pyr_ms, prior_lam=0.008, epi_prior=None)
        if d_ms0 and d_ms0['score'] >= 0.255 and (d_ms0['eff'] - d_ms0['second_eff']) >= 0.055 and not is_at_boundary(d_ms0, tol=4.0):
            al.update(status='kabul', direct=d_ms0, affine=ta._affine_768(direct=d_ms0),
                      reason=f'{tag_prefix}: saf-termal ekranda güçlü çok-ölçekli doğrudan eşleşme')
            return al

    if not strict_blur and core_gate_ok(fit, q4, core):
        c_dict = {i: c for i, c in enumerate(c_std)}
        fb = ta.fallback_pick({k: {'score': v['score'], 'W': v['W'], 'x0': v['x0'], 'y0': v['y0']} for k, v in c_dict.items()})
        if fb and fb['adj'] >= 0.10 and fb['adj'] - fb['adj_second'] >= 0.02:
            al['fallback'] = fb
            al['fallback_affine'] = ta._affine_768(direct=fb)
        hot_confirm_cached(al, h_surf, safe_boundary=True)
    return al


def decide_flat_thermal_fusion(pyr_raw, vis_640_norm, t_640_norm, fit: dict | None,
                               q4: float, core: float, sharp_t: float, t_span_p98_p2: float):
    """Soğuk / düz termal panolar (sharp_termal < 0.020 veya p98-p2 < 5.5°C):
    Termalde ısınan eleman olmadığı için kenar enerjisi gürültü seviyesindedir; ancak kamera IR-Fusion ekranı
    görünür fotoğrafla 5 bölgede de çok yüksek tutarlılıkla (oniz >= 0.45, q4 >= 0.32, core >= 0.32) eşleşiyorsa
    kalibreli epipolar tüp içindeki en uyumlu zayıf termal tepeyi (veya kalibreli dikey ince ayarı) seçer."""
    import numpy as np
    import thermal_alignment as ta

    al = {'status': 'belirsiz', 'affine': None, 'reason': '', 'direct': None, 'fit': fit, 'disagreement': None}
    if not (sharp_t < 0.020 or t_span_p98_p2 < 5.5):
        return al
    if not fit or fit.get('boundary') or fit['similarity'] < 0.45 or q4 < 0.32 or core < 0.32:
        return al

    w_est, cx_est, cy_est = fit_to_ir_prior(fit)
    if not (805.0 <= w_est <= 905.0 and 595.0 <= cx_est <= 692.0 and 345.0 <= cy_est <= 560.0):
        return al

    repi = refine_epipolar(vis_640_norm, t_640_norm, fit, max_dx=10, max_dy=48, blurs=(2.2, 4.5))
    d_epi, c_epi = pick_2d_nms(pyr_raw, prior_lam=0.010, epi_prior=(w_est, cx_est, cy_est))

    # Yöntem A: Epipolar tüpte zayıf da olsa (score >= 0.070) refine_epipolar ile <= 24 px uyuşan tepe varsa onu al
    if not repi['boundary'] and repi['score'] >= 0.085 and c_epi:
        A = repi['A']
        ax_w, ay_w = A[0] * 640.0 + A[1], A[2] * 480.0 + A[3]
        for c in c_epi:
            if c['score'] < 0.070:
                continue
            B = ta._affine_768(direct=c)
            dist = float(np.hypot(ax_w - (B[0] * 640.0 + B[1]), ay_w - (B[2] * 480.0 + B[3])))
            if dist <= 24.0:
                al.update(status='kabul', direct=c, affine=B, disagreement=round(dist, 1),
                          reason='soğuk/düz termal: yüksek güvenli IR-Fusion + zayıf termal epipolar uzlaşma')
                return al

    # Yöntem B (yalnız gerçekten soğuk/düz panoda: p98-p2 < 6.0°C ve sharp_t < 0.016, oniz >= 0.50, q4 >= 0.38, core >= 0.38):
    # refine_epipolar tepe skoru >= 0.09 ise onun dikey konumunu, değilse doğrusal kalibreli cy_cal = 0.195*(cy_est-13.4)+360.4 ile harmanla
    if sharp_t < 0.016 and t_span_p98_p2 < 6.0 and fit['similarity'] >= 0.50 and q4 >= 0.38 and core >= 0.38:
        if not repi['boundary'] and repi['score'] >= 0.090:
            A = repi['A']
            w_f = 768.0 / A[0]
            x0_f = -A[1] / A[0]
            y0_f = -A[3] / A[2]
        else:
            cy_raw = cy_est - 13.4
            cy_cal = 0.50 * cy_est + 0.50 * (0.195 * cy_raw + 360.4)
            w_f = float(np.clip(w_est, 815.0, 890.0))
            x0_f = cx_est - w_f / 2.0
            y0_f = cy_cal - w_f * 0.375
        d_syn = {'score': round(float(repi['score']), 3), 'second': 0.0, 'W': round(w_f, 1), 'x0': round(x0_f, 1), 'y0': round(y0_f, 1)}
        al.update(status='kabul', direct=d_syn, affine=ta._affine_768(direct=d_syn), disagreement=0.0,
                  reason='soğuk/düz termal: yüksek güvenli (5-bölge >=0.38) kalibreli IR-Fusion izdüşümü')
    return al


def thumb_fusion_metrics(thumb_rgb_640, t_640_norm, mask_640, doymus: bool) -> dict:
    """Kamera ekranı (Thumbnails/) görüntüsünün görünür kaynak olarak kullanılabilirliğini ölçer:
    - ekran_grafik_oran: SCREEN_GRAPHICS tarafından örtülen alan oranı
    - yuksek_frekans_enerji: Termalde olmayan ince görünür kenar enerjisi (IR-Fusion açık mı, saf termal mi?)
    - termal_kenar_korelasyon: Ekrandaki kenarların T matrisiyle sıfır-kaymadaki uyumu vs en iyi (dx,dy) paralaks kayması
    """
    import cv2 as cv
    import numpy as np
    from hiza_yeni_deney import orient_ms
    if doymus:
        return {'kip': 'doymus', 'hf_oran': 0.0, 'ir_sim_0': 0.0, 'paralaks_px': None}
    g = cv.cvtColor(thumb_rgb_640.astype(np.float32), cv.COLOR_RGB2GRAY)
    # İnce kenar (sigma=0.9 - sigma=3.0 farkı) enerjisi: saf termalde çok düşük, IR-Fusion'da yüksek
    hp_th = np.abs(cv.Laplacian(cv.GaussianBlur(g, (0, 0), 0.8), cv.CV_32F)) * mask_640
    hp_ir = np.abs(cv.Laplacian(cv.GaussianBlur(t_640_norm, (0, 0), 1.2), cv.CV_32F)) * mask_640
    hf_e = float(np.percentile(hp_th[mask_640 > 0.5], 90))
    ir_e = float(np.percentile(hp_ir[mask_640 > 0.5], 90)) + 1e-3
    hf_ratio = round(hf_e / ir_e, 3)

    # Ekrandaki görünür kenarlar ile gerçek T kenarları arasındaki iç paralaks kayması (±36 px pencerede)
    fe_scr = orient_ms(g, blurs=(1.3, 2.4)) * mask_640[..., None]
    margin = 44
    tpl_ir = orient_ms(t_640_norm, blurs=(1.3, 2.4))[margin:480 - margin, margin:640 - margin]
    m_sub = mask_640[margin:480 - margin, margin:640 - margin]
    tpl_ir = tpl_ir * m_sub[..., None]
    tn = float(np.linalg.norm(tpl_ir))
    ir_sim_0 = 0.0
    p_shift = None
    if tn > 1.0:
        cross = cv.matchTemplate(fe_scr, tpl_ir, cv.TM_CCORR)
        en = cv.matchTemplate(np.sum(fe_scr * fe_scr, axis=2), m_sub, cv.TM_CCORR)
        sc = cross / (np.sqrt(np.maximum(en, 1.0)) * tn + 1e-9)
        ir_sim_0 = round(float(sc[margin, margin]), 3)
        _, bval, _, (x, y) = cv.minMaxLoc(sc)
        if bval >= 0.14:
            # 1280x960 eşdeğeri paralaks (640x480 pikselinin ~1.5x karşılığı)
            p_shift = round(float(math.hypot(margin - x, margin - y)), 1)

    kip = 'ir_fusion_zengin' if hf_e >= 8.5 else ('ir_fusion_zayif' if hf_e >= 4.2 else 'saf_termal')
    return {'kip': kip, 'hf_p90': round(hf_e, 2), 'hf_oran': hf_ratio, 'ir_sim_0': ir_sim_0, 'paralaks_640_px': p_shift}


def bir_r2(job):
    import cv2 as cv
    cv.setNumThreads(1)
    import numpy as np
    from PIL import Image
    import is2_temp
    import thermal_alignment as ta
    from hiza_yeni_deney import (
        foto_netlik_hesapla, ekran_doymus_mu, orient_ms, build_score_pyramid,
        pick_from_pyramid, refine_v2, fit_preview_adaptive, prep_vis_mid_clahe,
        hot_confirm_cached, pack,
    )

    sha, yol, align_db, sharp_t, boxes = job
    with zipfile.ZipFile(yol) as z:
        names = z.namelist()
        main = max((n for n in names if n.startswith('Images/Main/') and n.endswith('.jpg')), key=lambda n: z.getinfo(n).file_size)
        vis_b = z.read(main)
        thumb_b_orig = z.read(next(n for n in names if n.startswith('Thumbnails/')))

    T, _ = is2_temp.temperature(yol)
    T_f32 = np.asarray(T, np.float32)
    p2, p98 = np.percentile(T_f32, [2, 98])
    t_span = round(float(p98 - p2), 2)

    thumb_orig_pil = Image.open(io.BytesIO(thumb_b_orig)).convert('RGB')
    doymus = ekran_doymus_mu(thumb_orig_pil)
    thumb_b = thumb_b_orig
    if doymus:
        lo_t, hi_t = np.percentile(T_f32, 1), max(np.percentile(T_f32, 99.8), np.percentile(T_f32, 1) + 1e-6)
        cm = cv.applyColorMap(np.clip((T_f32 - lo_t) / (hi_t - lo_t) * 255, 0, 255).astype(np.uint8), cv.COLORMAP_INFERNO)
        thumb_fix = Image.fromarray(cv.cvtColor(cm, cv.COLOR_BGR2RGB)).resize((640, 480))
        bio = io.BytesIO(); thumb_fix.save(bio, 'JPEG', quality=90); thumb_b = bio.getvalue()

    vis_pil = Image.open(io.BytesIO(vis_b)).convert('L')
    w_v, h_v = vis_pil.size
    g_v = np.asarray(vis_pil, np.float32)
    bright = round(float(g_v.mean()), 1)
    bright_merkez = round(float(g_v[h_v // 4:3 * h_v // 4, w_v // 4:3 * w_v // 4].mean()), 1)
    p25_merkez = round(float(np.percentile(g_v[h_v // 4:3 * h_v // 4, w_v // 4:3 * w_v // 4], 25)), 1)
    netlik = round(foto_netlik_hesapla(vis_b), 4)

    vl_1280 = np.asarray(vis_pil.resize((1280, 960)), np.float32)
    vl_1280_norm = ta._vis_norm(vl_1280)
    vis_640_norm = ta._vis_norm(np.asarray(vis_pil.resize((ta.WIDTH, ta.HEIGHT)), np.float32))
    t_384_norm = ta._t_norm(cv.resize(T_f32, (384, 288), interpolation=cv.INTER_AREA), 'p2p98')
    t_640_norm = ta._t_norm(cv.resize(T_f32, (ta.WIDTH, ta.HEIGHT)), 'p2p98')

    ve_raw_640 = ta.gradient_features(ta.rgb(vis_b))
    te_640 = ta.gradient_features(ta.rgb(thumb_b))
    mask_640 = np.ones((ta.HEIGHT, ta.WIDTH), np.float32)
    for x0, y0, x1, y1 in ta.SCREEN_GRAPHICS:
        mask_640[y0:y1, x0:x1] = 0.0

    h_std = ta.hot_device_surface(T, boxes) if boxes else None

    # --- Baz O ---
    t0 = time.perf_counter()
    pyr_raw = build_score_pyramid(vl_1280_norm, t_384_norm, feat_fn=None)
    d_o, c_o_25 = pick_from_pyramid(pyr_raw, prior_lam=0.0)
    B_o = ta._affine_768(direct=d_o)
    al_o = {'fit': None, 'ref': None, 'direct': d_o, 'status': 'belirsiz', 'affine': None, 'disagreement': None, 'reason': ''}
    if d_o['score'] >= 0.20 and (d_o['score'] - d_o['second']) >= 0.04:
        al_o.update(status='kabul', affine=B_o, reason='doğrudan eşleşme güçlü ve tekil')
    else:
        fit_o = ta.fit_preview(vis_b, thumb_b)
        ref_o = ta.refine_to_ir(vis_b, T, fit_o) if fit_o else None
        al_o.update(fit=fit_o, ref=ref_o)
        if fit_o and ref_o:
            A_o = ta._affine_768(fit_o, ref_o)
            dist_o = float(np.hypot(A_o[0] * 640 + A_o[1] - B_o[0] * 640 - B_o[1], A_o[2] * 480 + A_o[3] - B_o[2] * 480 - B_o[3]))
            al_o['disagreement'] = round(dist_o, 1)
            if dist_o <= 25.0 and d_o['score'] >= 0.10:
                al_o.update(status='kabul', affine=B_o, reason='iki yöntem merkezde uyuştu')
        if al_o['status'] != 'kabul' and (not fit_o or fit_o['similarity'] < 0.20) and d_o['score'] < 0.12:
            al_o.update(status='uyumsuz', reason='görünür fotoğraf termal kareyle aynı anı göstermiyor')
        if al_o['status'] == 'belirsiz':
            fb_o = ta.fallback_pick({k: {'score': v['score'], 'W': v['W'], 'x0': v['x0'], 'y0': v['y0']} for k, v in c_o_25.items()})
            if fb_o and fb_o['adj'] >= 0.10 and fb_o['adj'] - fb_o['adj_second'] >= 0.02:
                al_o['fallback'] = fb_o
                al_o['fallback_affine'] = ta._affine_768(direct=fb_o)
    hot_confirm_cached(al_o, h_std, safe_boundary=False)
    ms_o = (time.perf_counter() - t0) * 1000.0

    fit_raw = al_o.get('fit') or ta.fit_preview(vis_b, thumb_b)
    q4_raw, core_raw = preview_region_metrics(ve_raw_640, te_640, mask_640, fit_raw)

    out = {
        'sha': sha, 'yol': yol, 'onbellek': align_db,
        'bright': bright, 'bright_merkez': bright_merkez, 'p25_merkez': p25_merkez,
        'netlik': netlik, 'sharp_termal': round(sharp_t, 4), 't_span': t_span,
        'doymus': doymus, 'q4_raw': q4_raw, 'core_raw': core_raw,
        'O': pack(al_o, ms_o),
    }

    # Uyumsuz çekimler için kamera ekranı (Thumbnails/) analiz metrikleri
    if al_o['status'] == 'uyumsuz' or align_db == 'uyumsuz':
        out['ekran_analiz'] = thumb_fusion_metrics(np.asarray(thumb_orig_pil.resize((640, 480))), t_640_norm, mask_640, doymus)

    # --- 1) M4_CORE (M4_WITNESS + core_sim kapısı) ---
    t1 = time.perf_counter()
    if netlik < 0.13:
        al_m4c = dict(al_o)
    else:
        d_m4, c_m4 = pick_from_pyramid(pyr_raw, prior_lam=0.008)
        rv2_raw = refine_v2(vis_640_norm, t_640_norm, fit_raw) if (fit_raw and fit_raw['similarity'] >= 0.20) else None
        al_m4c = decide_m4_core(vis_640_norm, t_640_norm, h_std, d_m4, c_m4, fit_raw, q4_raw, core_raw, rv2_cached=rv2_raw)
    ms_m4c = (time.perf_counter() - t1) * 1000.0
    out['M4_CORE'] = pack(al_m4c, ms_m4c)

    # Ortak tembel (lazy) çok-ölçekli + LCN piramit üretici (yalnız gerektiğinde 1 kez çalışır, ~70 ms)
    _pyr_ms_cache = []
    def get_pyr_ms():
        if not _pyr_ms_cache:
            vl_mid = prep_vis_mid_clahe(vl_1280)
            def feat_ms_lcn(g, is_th):
                if sharp_t < 0.020 and not is_th:
                    g = cv.GaussianBlur(g, (0, 0), 1.5)
                return orient_ms(g, blurs=(1.3, 2.8, 4.4), weights=(0.40, 0.35, 0.25), lcn=True)
            _pyr_ms_cache.append(build_score_pyramid(vl_mid, t_384_norm, feat_fn=feat_ms_lcn, precalc_vis_feat=True))
        return _pyr_ms_cache[0]

    # --- 2) R1_EPIPOLAR (Dikey epipolar kısıt + 2B-NMS + LCN yedek, netlik >= 0.13) ---
    t2 = time.perf_counter()
    if netlik < 0.13:
        al_r1 = dict(al_o)
    else:
        al_r1 = decide_epipolar(pyr_raw, get_pyr_ms, vis_640_norm, t_640_norm, h_std,
                                fit_raw, q4_raw, core_raw, sharp_t, tag_prefix='R1_epipolar', strict_blur=False)
    ms_r1 = (time.perf_counter() - t2) * 1000.0
    out['R1_EPIPOLAR'] = pack(al_r1, ms_r1)

    # --- 3) R2_DARK (Karanlık/gölgeli çekim kurtarma: bright < 72 veya bright_merkez < 78 veya p25_merkez < 38) ---
    is_dark = (bright < 72.0 or bright_merkez < 78.0 or p25_merkez < 38.0)
    t3 = time.perf_counter()
    if not is_dark or netlik < 0.125:
        al_r2 = dict(al_o)
        ms_r2 = 0.0
    else:
        vis_dk = dark_shadow_lift(vis_b, bright_merkez)
        thumb_dk = thumb_b if doymus else preview_clahe(thumb_b)
        fit_dk = ta.fit_preview(vis_dk, thumb_dk)
        ve_dk_640 = ta.gradient_features(ta.rgb(vis_dk))
        te_dk_640 = ta.gradient_features(ta.rgb(thumb_dk))
        q4_dk, core_dk = preview_region_metrics(ve_dk_640, te_dk_640, mask_640, fit_dk)
        # Hangi fit daha tutarlıysa onu kullan
        if fit_raw and (q4_raw + core_raw) >= (q4_dk + core_dk):
            fit_use, q4_use, core_use = fit_raw, q4_raw, core_raw
        else:
            fit_use, q4_use, core_use = fit_dk, q4_dk, core_dk
        vis_dk_pil = Image.open(io.BytesIO(vis_dk)).convert('L')
        vl_dk_1280 = ta._vis_norm(np.asarray(vis_dk_pil.resize((1280, 960)), np.float32))
        vis_dk_640 = ta._vis_norm(np.asarray(vis_dk_pil.resize((ta.WIDTH, ta.HEIGHT)), np.float32))
        pyr_dk = build_score_pyramid(vl_dk_1280, t_384_norm, feat_fn=None)
        def get_pyr_dk_ms():
            return build_score_pyramid(
                vl_dk_1280, t_384_norm,
                feat_fn=lambda g, is_th: orient_ms(g, blurs=(1.4, 3.0, 4.6), weights=(0.35, 0.40, 0.25), lcn=True),
                precalc_vis_feat=True,
            )
        al_r2 = decide_epipolar(pyr_dk, get_pyr_dk_ms, vis_dk_640, t_640_norm, h_std,
                                fit_use, q4_use, core_use, sharp_t,
                                tag_prefix='R2_karanlik', strict_blur=(netlik < 0.13))
        ms_r2 = (time.perf_counter() - t3) * 1000.0
    out['R2_DARK'] = pack(al_r2, ms_r2)

    # --- 4) R3_BLUR (Yumuşak/hafif bulanık 0.10 <= netlik < 0.20 aşağı-ölçekli PSF + kaba yapısal gradyan) ---
    is_soft = (0.10 <= netlik < 0.20)
    t4 = time.perf_counter()
    if not is_soft:
        al_r3 = dict(al_o)
        ms_r3 = 0.0
    else:
        sigma_psf = float(np.clip((0.21 - netlik) * 18.0, 0.9, 2.8))
        im_th = cv.imdecode(np.frombuffer(thumb_b, np.uint8), cv.IMREAD_COLOR)
        im_th_bl = cv.GaussianBlur(im_th, (0, 0), sigma_psf)
        tb_bl = cv.imencode('.jpg', im_th_bl, [cv.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()
        fit_bl = ta.fit_preview(vis_b, tb_bl)
        te_bl_640 = ta.gradient_features(ta.rgb(tb_bl))
        q4_bl, core_bl = preview_region_metrics(ve_raw_640, te_bl_640, mask_640, fit_bl)
        if fit_raw and (q4_raw + core_raw) > (q4_bl + core_bl) + 0.04:
            fit_b_use, q4_b_use, core_b_use = fit_raw, q4_raw, core_raw
        else:
            fit_b_use, q4_b_use, core_b_use = fit_bl, q4_bl, core_bl

        t_384_bl = cv.GaussianBlur(t_384_norm, (0, 0), min(2.0, sigma_psf * 0.7))
        t_640_bl = cv.GaussianBlur(t_640_norm, (0, 0), min(2.2, sigma_psf * 0.8))
        def get_pyr_blur():
            return build_score_pyramid(
                vl_1280_norm, t_384_bl,
                feat_fn=lambda g, is_th: orient_ms(g, blurs=(2.2, 4.4), weights=(0.50, 0.50), lcn=True),
                precalc_vis_feat=True,
            )
        pyr_bl0 = get_pyr_blur()
        al_r3 = decide_epipolar(pyr_bl0, None, vis_640_norm, t_640_bl, h_std,
                                fit_b_use, q4_b_use, core_b_use, sharp_t,
                                tag_prefix='R3_bulanik', strict_blur=(netlik < 0.13), scaled_direct=True)
        ms_r3 = (time.perf_counter() - t4) * 1000.0
    out['R3_BLUR'] = pack(al_r3, ms_r3)

    # --- 5) R4_FLAT (Soğuk / düz termal panolarda yüksek güvenli 5-bölge IR-Fusion eşlemesi, netlik >= 0.13) ---
    t5 = time.perf_counter()
    if netlik < 0.13:
        al_r4 = dict(al_o)
    else:
        al_r4 = decide_flat_thermal_fusion(pyr_raw, vis_640_norm, t_640_norm, fit_raw, q4_raw, core_raw, sharp_t, t_span)
    ms_r4 = (time.perf_counter() - t5) * 1000.0
    out['R4_FLAT'] = pack(al_r4, ms_r4)

    # --- 6) R_COMBO (Önerilen Hızlı Kademeli İkinci Deneme: O kabul değilse sırayla dene) ---
    # Not: Uyumsuzlarda yalnız karanlık kurtarma (R2_DARK, sıkı kapılı) denenir; belirsizlerde R1 -> R2 -> R3 -> R4.
    if al_o['status'] == 'kabul':
        out['R_COMBO'] = pack(al_o, 0.0)
    else:
        ek_ms = 0.0
        chosen = None
        if al_o['status'] == 'belirsiz':
            if netlik >= 0.13:
                ek_ms += ms_r1
                if al_r1['status'] == 'kabul':
                    chosen = al_r1
            if chosen is None and is_dark and netlik >= 0.125:
                ek_ms += ms_r2
                if al_r2['status'] == 'kabul':
                    chosen = al_r2
            if chosen is None and is_soft:
                ek_ms += ms_r3
                if al_r3['status'] == 'kabul':
                    chosen = al_r3
            if chosen is None and netlik >= 0.13 and (sharp_t < 0.020 or t_span < 5.5):
                ek_ms += ms_r4
                if al_r4['status'] == 'kabul':
                    chosen = al_r4
        elif al_o['status'] == 'uyumsuz':
            # Karanlık olduğu için fit_preview < 0.20 ve direct < 0.12 çıkıp yanlışlıkla uyumsuza düşen çekimleri kurtar!
            if is_dark and netlik >= 0.13 and bright_merkez < 58.0:
                ek_ms += ms_r2
                if al_r2['status'] == 'kabul' and (al_r2.get('fit') or {}).get('similarity', 0) >= 0.28:
                    chosen = al_r2
        out['R_COMBO'] = pack(chosen if chosen is not None else al_o, ek_ms)

    return out


def load_r2_jobs(arsiv: pathlib.Path, n_kabul: int, shas: list[str] | None):
    from rapor_index import DB, CACHE
    import thermal_alignment as ta
    tum_p = ROOT / 'ciktilar/_deney/hiza_tum/sonuc.json'
    tum_map = {}
    if tum_p.exists():
        tum_map = {x['sha']: x for x in json.load(open(tum_p, encoding='utf-8'))}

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
        kab_set = {r['sha'] for r in kab[:n_kabul]}
        # Önbellekte hizasız olanların tamamı + hiza_tum'da O!='kabul' olanlar + 150 kabul kontrol seti
        sec = [
            r for r in rows
            if r['hiza'] != 'kabul'
            or r['sha'] in kab_set
            or (r['sha'] in tum_map and tum_map[r['sha']]['O']['durum'] != 'kabul')
        ]

    jobs = []
    for r in sec:
        yol = arsiv / r['yol']
        if not yol.exists():
            continue
        sha = r['sha']
        af = CACHE / sha[:2] / sha / 'analiz.json'
        if not af.exists():
            af = CACHE / sha / 'analiz.json'
        sharp_t = 0.0
        boxes = []
        if af.exists():
            an = json.loads(af.read_text(encoding='utf-8'))
            sharp_t = float(an.get('sharp') or 0.0)
            W_a = float(an.get('W') or 1280.0)
            H_a = float(an.get('H') or 960.0)
            boxes = [
                [d['xyxy'][0] * 1280.0 / W_a, d['xyxy'][1] * 960.0 / H_a,
                 d['xyxy'][2] * 1280.0 / W_a, d['xyxy'][3] * 960.0 / H_a]
                for d in an.get('dets', []) if d.get('cls') not in ta.HOT_EXCLUDE
            ]
        jobs.append((sha, str(yol), r['hiza'], sharp_t, boxes))
    return jobs


def main():
    from arayuz import ayar_oku
    ap = argparse.ArgumentParser()
    ap.add_argument('--arsiv', default=ayar_oku().get('arsiv') or str(ROOT.parent / '2026 KAYITLARI'))
    ap.add_argument('--cikti', required=True)
    ap.add_argument('--n', type=int, default=150)
    ap.add_argument('--is', dest='isci', type=int, default=10)
    ap.add_argument('--sha', nargs='*')
    ap.add_argument('--devam', action='store_true')
    args = ap.parse_args()

    out_dir = pathlib.Path(args.cikti)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / 'sonuc.json'

    existing = {}
    if args.devam and out_file.exists():
        try:
            for item in json.load(open(out_file, encoding='utf-8')):
                existing[item['sha']] = item
        except Exception:
            existing = {}

    all_jobs = load_r2_jobs(pathlib.Path(args.arsiv), args.n, set(args.sha) if args.sha else None)
    todo = [j for j in all_jobs if j[0] not in existing]
    print(f'Toplam {len(all_jobs)} çekim (hazır: {len(existing)}, çalışacak: {len(todo)}), {args.isci} işçi', flush=True)

    res = list(existing.values())
    t_start = time.perf_counter()
    if args.isci <= 1 or len(todo) <= 2:
        for i, j in enumerate(todo, 1):
            res.append(bir_r2(j))
            print(f'{len(existing)+i}/{len(all_jobs)} ({time.perf_counter()-t_start:.1f}s)', flush=True)
    else:
        with ProcessPoolExecutor(max_workers=args.isci) as ex:
            futs = {ex.submit(bir_r2, j): j[0] for j in todo}
            for i, fut in enumerate(as_completed(futs), 1):
                res.append(fut.result())
                done_n = len(existing) + i
                if i == 1 or i % 40 == 0 or done_n == len(all_jobs):
                    print(f'{done_n}/{len(all_jobs)} ({time.perf_counter()-t_start:.1f}s)', flush=True)
                if i % 80 == 0:
                    out_file.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')

    res.sort(key=lambda x: x['sha'])
    out_file.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'Bitti: {len(res)} kayıt -> {out_file} ({time.perf_counter()-t_start:.1f}s)', flush=True)


if __name__ == '__main__':
    main()
