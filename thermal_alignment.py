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


def fit_preview(visible, preview):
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
    best = None
    for scale in SCALES:
        width, height = round(WIDTH * scale), round(HEIGHT * scale)
        frame = cv.copyMakeBorder(cv.resize(visible_edges, (width, height)), pad_y, pad_y, pad_x, pad_x,
                                  cv.BORDER_CONSTANT, value=0)
        cx, cy = (width - WIDTH) // 2 + pad_x, (height - HEIGHT) // 2 + pad_y
        x0, y0 = cx - 105, cy - 95
        search = frame[y0:cy + 96 + HEIGHT, x0:cx + 106 + WIDTH].copy()
        cross = cv.matchTemplate(search, thermal_edges, cv.TM_CCORR)
        energy = cv.matchTemplate(np.sum(search * search, axis=2), mask, cv.TM_CCORR)
        score = cross / (np.sqrt(np.maximum(energy, 1)) * norm)
        _, similarity, _, (x, y) = cv.minMaxLoc(score)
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
    fit = fit_preview(visible, preview)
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
