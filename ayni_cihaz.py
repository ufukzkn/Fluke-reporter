"""Aynı cihaz, aynı panonun peş peşe çekilmiş iki fotoğrafında da uyarı veriyorsa bir kez sayılır (30.12.2026).

Fotoğraflar birbirine oturtulur (ortak noktalar + perspektif), cihaz çerçevesi öteki fotoğrafa taşınır; iki yönde de en iyi eşi
birbiri olan aynı tür çerçeveler aynı cihazdır. Emin olunamayan her durumda cihazlar ayrı sayılır: hiçbir uyarı kaybolmaz.
Seviyesi (eşitse derecesi) yüksek olan sayılır; çekim sayfalarında ikisi de durur, yalnız sayılar ve listeler tekilleşir.
Yalnız aynı panoda uyarı veren ≥2 çekim karşılaştırılır; fotoğraf oturtması önbelleğe yazılır, ikinci kez hesaplanmaz."""
import datetime
import json
import zipfile
from collections import defaultdict

import cv2
import numpy as np

from elle import _ortusme, hepsi, uygula
from rapor_index import cache_dir, json_oku, yaz_atomik

SURUM = 1            # oturtma yöntemi değişirse artırın: önbellekteki sonuçlar yeniden hesaplanır
DAKIKA, KOMSU = 10, 4   # en çok bu kadar arayla ve bu kadar sıra ötesine bakılır
SIRA = {'Acil': 0, 'Öncelikli': 1, 'İzle': 2}


def _noktalar(yol):
    with zipfile.ZipFile(yol) as z:
        ad = max((n for n in z.namelist() if n.startswith('Images/Main/') and n.endswith('.jpg')), key=lambda n: z.getinfo(n).file_size)
        im = cv2.imdecode(np.frombuffer(z.read(ad), np.uint8), cv2.IMREAD_REDUCED_GRAYSCALE_2)
    im = cv2.createCLAHE(3, (8, 8)).apply(cv2.resize(im, (640, 480), interpolation=cv2.INTER_AREA))
    k, d = cv2.SIFT_create(1200, contrastThreshold=.02).detectAndCompute(im, None)
    return np.float32([q.pt for q in k]), d


def _oturt(A, B):
    """A fotoğrafından B'ye perspektif (3×3 liste, 640×480 düzleminde) ya da emin olunamıyorsa None."""
    if A[1] is None or B[1] is None or min(len(A[1]), len(B[1])) < 10:
        return None
    m = [x[0] for x in cv2.BFMatcher().knnMatch(A[1], B[1], k=2) if len(x) == 2 and x[0].distance < .75 * x[1].distance]
    if len(m) < 15:
        return None
    cv2.setRNGSeed(1)   # her bilgisayarda aynı sonuç
    H, ic = cv2.findHomography(A[0][[x.queryIdx for x in m]], B[0][[x.trainIdx for x in m]], cv2.RANSAC, 5)
    return H.tolist() if H is not None and ic.sum() >= 25 else None


def _ciftler(c, d, H):
    """[(c'deki no, d'deki no)]: iki çekimde de tam görünen, iki yönde de birbirinin en iyi eşi olan aynı tür cihazlar."""
    def kutu(x, b):
        return [b[0] * 640 / x['W'], b[1] * 480 / x['H'], b[2] * 640 / x['W'], b[3] * 480 / x['H']]

    def kesik(x, b):
        return b[0] <= 3 or b[1] <= 3 or b[2] >= x['W'] - 3 or b[3] >= x['H'] - 3
    if not c['dets'] or not d['dets']:
        return []
    P = np.zeros((len(c['dets']), len(d['dets'])))
    for i, (tur, b) in enumerate(c['dets']):
        q = kutu(c, b); t = cv2.perspectiveTransform(np.float32([[[q[0], q[1]], [q[2], q[1]], [q[2], q[3]], [q[0], q[3]]]]), np.float64(H))[0]
        t = (t[:, 0].min(), t[:, 1].min(), t[:, 0].max(), t[:, 1].max())
        for j, (tur2, b2) in enumerate(d['dets']):
            if tur == tur2:
                P[i, j] = _ortusme(t, kutu(d, b2))
    out = []
    for i in range(len(P)):
        j = int(P[i].argmax())
        if P[i, j] >= .5 and int(P[:, j].argmax()) == i and not kesik(c, c['dets'][i][1]) and not kesik(d, d['dets'][j][1]):
            out.append((i + 1, j + 1))
    return out


def _an(t):
    try:
        return datetime.datetime.fromisoformat(str(t)[:19])
    except ValueError:
        return None


def pano_tekrar(cekimler):
    """Bir panonun çekimleri → {(sha, no): (sayılan sha, no)}. çekim: {sha, yol, tarih, W, H, dets: [(tür, kutu)], bulgu: {no: (seviye, derece)}}."""
    L = sorted((c for c in cekimler if c['bulgu'] and _an(c['tarih'])), key=lambda c: (c['tarih'], c['sha'])); nokta = {}; bag = []
    for i, c in enumerate(L):
        f = cache_dir(c['sha']) / 'ayni.json'; K = json_oku(f) or {}; K = K if K.get('surum') == SURUM else {'surum': SURUM}; yeni = False
        for d in L[i + 1:i + 1 + KOMSU]:
            if abs((_an(d['tarih']) - _an(c['tarih'])).total_seconds()) > DAKIKA * 60 or not {c['dets'][n - 1][0] for n in c['bulgu']} & {d['dets'][n - 1][0] for n in d['bulgu']}:
                continue
            if d['sha'] not in K:
                try:
                    for x in (c, d):
                        if x['sha'] not in nokta:
                            nokta[x['sha']] = _noktalar(x['yol'])
                    K[d['sha']] = _oturt(nokta[c['sha']], nokta[d['sha']]); yeni = True
                except (OSError, ValueError, KeyError, zipfile.BadZipFile, cv2.error):   # fotoğraf o an okunamadı: ayrı sayılır, sonraki seferde yeniden denenir
                    continue
            if K[d['sha']]:
                bag += [((c['sha'], a), (d['sha'], b)) for a, b in _ciftler(c, d, K[d['sha']]) if a in c['bulgu'] and b in d['bulgu']]
        if yeni:
            try:
                f.parent.mkdir(parents=True, exist_ok=True); yaz_atomik(f, json.dumps(K))
            except OSError:
                pass
    kume = {}
    for a, b in bag:
        k = kume.get(a, {a}) | kume.get(b, {b})
        if len({s for s, _ in k}) < len(k):   # aynı çekimin iki cihazı tek cihaz olamaz: bağ kurulmaz
            continue
        for x in k:
            kume[x] = k
    B = {(c['sha'], n): (SIRA[v[0]], -v[1], c['tarih'], c['sha'], n) for c in L for n, v in c['bulgu'].items()}; out = {}
    for x, k in kume.items():
        ana = min(k, key=B.get)
        if x != ana:
            out[x] = ana
    return out


def tazele(idx, kok, shalar=None):
    """İndeksteki tekrar tablosunu yazar (Özet, Bulgular ve envanter bunu kullanır). shalar: yalnız bu çekimlerin panoları."""
    import pathlib
    yer = {r['sha']: r for r in idx.q("SELECT sha, MIN(yol) yol, grup, alan, pano, tarih FROM dosya WHERE sha!='' GROUP BY sha")}
    ad = lambda s: tuple(yer[s][k] for k in ('grup', 'alan', 'pano'))  # noqa: E731
    istenen = None if shalar is None else {ad(s) for s in shalar if s in yer}
    B = defaultdict(dict); P = defaultdict(list)
    for r in idx.q("SELECT sha, no, sev, tmax FROM olcum WHERE no IS NOT NULL AND sev!='Normal'"):
        if r['sha'] in yer and (istenen is None or ad(r['sha']) in istenen):
            B[r['sha']][r['no']] = (r['sev'], r['tmax'])
    for s in B:
        P[ad(s)].append(s)
    satir = []; E = hepsi() if P else {}
    for S in P.values():
        if len(S) < 2:
            continue
        L = []
        for s in S:
            an = json_oku(cache_dir(s) / 'analiz.json') or {}; yol = pathlib.Path(kok) / yer[s]['yol']
            if an.get('dets') is not None and s in E:   # elle eklenen cihazlar analiz dosyasında yok, rapordaki gibi sona eklenir
                uygula(an, s, E[s], yol)
            D = [(d['cls'], d['xyxy']) for d in an.get('dets') or []]
            if D and max(B[s]) <= len(D):   # numarası tutmayan çekim (analizi değişmiş) ayrı sayılır
                L.append({'sha': s, 'yol': yol, 'tarih': yer[s]['tarih'], 'W': an['W'], 'H': an['H'], 'dets': D, 'bulgu': B[s]})
        satir += [(*x, *y) for x, y in pano_tekrar(L).items()]
    with idx.db.islem():
        if istenen is None:
            idx.db.execute('DELETE FROM tekrar')
        else:
            idx.db.executemany('DELETE FROM tekrar WHERE sha=?', [(s,) for s in yer if ad(s) in istenen])
        idx.db.executemany('INSERT OR REPLACE INTO tekrar VALUES(?,?,?,?)', satir)
    return len(satir)
