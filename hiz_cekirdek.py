"""Hizalamanın ağır hesapları, aynı sonuçla daha az işlemle (30.12.2026; fikir sohbetinin denemesinden, bütün arşivde eskiyle karşılaştırıldı).

  eslestir   : cv.matchTemplate yerine. İki kanallı şablon tek Fourier dönüşümüyle, 0/1 maske kutu toplamıyla hesaplanır.
  yuzdelik   : np.quantile ile aynı sayı; yalnız üst uçtaki değerler sıralanır.
  uclar      : np.percentile(v, [1, 99]) ile aynı.
  foto       : aynı JPEG bir kez açılır.
  bir_kez    : aynı girdiyle ikinci kez istenen sonuç saklanır.
  piramit    : fotoğraf ↔ ısı puanları yalnız aranan alanda; ikinci ve üçüncü deneme ilk denemenin puanlarını yeniden kullanır.
Saklananlar iş parçacığına özeldir (arayüz aynı anda iki çekim işleyebilir) ve az sayıdadır (bellek)."""
import collections
import copy
import hashlib
import io
import threading

import cv2 as cv
import numpy as np
from PIL import Image

_yerel = threading.local()


def _sakla(ad, n, anahtar, uret):
    """'ad' belleğinde anahtarın değeri; yoksa üretir. En çok n değer tutulur, en eski kullanılan düşer."""
    b = _yerel.__dict__.setdefault(ad, collections.OrderedDict())
    if anahtar in b:
        b.move_to_end(anahtar)
        return b[anahtar]
    v = b[anahtar] = uret()
    while len(b) > n:
        b.popitem(last=False)
    return v


def bir_kez(f, n=2):
    """f'nin son n sonucu saklanır; girdi içerikçe aynıysa kopyası döner."""
    def iz(x):
        return (x.shape, x.dtype.str, x.tobytes()) if isinstance(x, np.ndarray) else x if isinstance(x, bytes) else repr(x)

    def g(*a, **k):
        return copy.deepcopy(_sakla(f'{f.__module__}.{f.__name__}', n, (tuple(map(iz, a)), repr(sorted(k.items()))), lambda: f(*a, **k)))
    g.__doc__, g.__name__ = f.__doc__, f.__name__
    return g


def foto(b, kip):
    """JPEG baytları → PIL görüntüsü ('RGB' ya da 'L'). Dönen görüntü ortaktır: üstüne çizilmez."""
    if kip == 'RGB':
        return _sakla('foto', 6, (b, kip), lambda: Image.open(io.BytesIO(b)).convert('RGB'))
    return _sakla('foto', 6, (b, kip), lambda: foto(b, 'RGB').convert(kip))


# ---- şablon eşleme
def _donusum(tpl, H, W):
    def f():
        z = np.zeros((H, W, 2), np.float64); z[:tpl.shape[0], :tpl.shape[1]] = tpl
        return tpl, cv.dft(z)   # tpl de tutulur: yaşadıkça id'si başka diziye geçmez
    return _sakla('sablon', 3, (id(tpl), tpl.shape, H, W), f)[1]


def _capraz(P, tpl, H=0, W=0):
    """İki kanallı ilişki: kanallar tek karmaşık görüntüde (c1 + i·c2); sonucun gerçek kısmı iki kanalın toplamıdır."""
    h, w = P.shape[:2]; H = H or cv.getOptimalDFTSize(h); W = W or cv.getOptimalDFTSize(w)
    z = np.zeros((H, W, 2), np.float64); z[:h, :w] = P
    f = cv.mulSpectrums(cv.dft(z, nonzeroRows=h), _donusum(tpl, H, W), 0, conjB=True)
    return cv.idft(f, flags=cv.DFT_SCALE)[:h - tpl.shape[0] + 1, :w - tpl.shape[1] + 1, 0].astype(np.float32)


def _dikdortgenler(m):
    """0/1 maske → ayrık dikdörtgenler (y0, y1, x0, x1); çok parçalıysa None."""
    L = []; deg = np.r_[0, np.flatnonzero((m[1:] != m[:-1]).any(1)) + 1, len(m)]
    for y0, y1 in zip(deg[:-1], deg[1:]):
        s = np.diff(np.r_[0, m[y0] > 0, 0].astype(int))
        L += [(y0, y1, a, b) for a, b in zip(np.flatnonzero(s == 1), np.flatnonzero(s == -1))]
    return L if len(L) <= 60 else None


def _kutu_toplami(s2, maske):
    L = _sakla('maske', 8, (maske.shape, maske.tobytes()), lambda: _dikdortgenler(maske))
    if L is None:
        return cv.matchTemplate(s2, maske, cv.TM_CCORR)
    n, m = s2.shape[0] - maske.shape[0] + 1, s2.shape[1] - maske.shape[1] + 1
    I = cv.integral(s2, sdepth=cv.CV_64F); o = np.zeros((n, m))
    for a, b, c, d in L:
        o += I[b:b + n, d:d + m] - I[a:a + n, d:d + m] - I[b:b + n, c:c + m] + I[a:a + n, c:c + m]
    return o.astype(np.float32)


def eslestir(img, tpl):
    """cv.matchTemplate(img, tpl, TM_CCORR) ile aynı puanlar (float32 yuvarlamasına kadar)."""
    if tpl.size >= 4000:
        if tpl.ndim == 3 and tpl.shape[2] == 2:
            return _capraz(img, tpl)
        if tpl.ndim == 2 and np.all((tpl == 0) | (tpl == 1)):
            return _kutu_toplami(img, tpl)
    return cv.matchTemplate(img, tpl, cv.TM_CCORR)


# ---- yüzdelikler
def _ara(x, y, g):
    """numpy'nin doğrusal ara değeri (aynı yuvarlama)."""
    return x + (y - x) * g if g < .5 else y - (y - x) * (1 - g)


def yuzdelik(a, q):
    if a.size < 20000 or q < .6:
        return np.quantile(a, q)
    v = a.ravel(); p = (v.size - 1) * q; i = int(p); s = v[::97]; k = int(len(s) * (q - .05))
    u = v[v >= np.partition(s, k)[k]]; j = i - (v.size - u.size)
    if j < 0:
        return np.quantile(a, q)
    j1 = min(j + 1, u.size - 1); u = np.partition(u, (j, j1))
    return _ara(u[j], u[j1], a.dtype.type(p - i))


def uclar(v):
    N = v.size; o = np.sort(v[::199]); a, b = o[int(len(o) * .03)], o[int(len(o) * .97)]; x, y = v[v <= a], v[v >= b]; r = []
    for q, u, k0 in ((.01, x, 0), (.99, y, N - y.size)):
        p = (N - 1) * q; i = int(p); j = i - k0
        if j < 0 or j + 1 >= u.size:
            return np.percentile(v, [1, 99])
        u = np.partition(u, (j, j + 1)); r.append(_ara(u[j], u[j + 1], p - i))
    return r


# ---- doğrudan aramanın puan piramidi
PAY = 12   # şablonun kenar payı (direct_to_ir'in margin'i)
GENISLIKLER = tuple(range(800, 921, 10))


def _yon_penceresi(g, k):
    """thermal_alignment._orient_features(g, 1.2)'nin yalnız k penceresi; yüzdelik yine bütün görüntüden."""
    a, b, c, d = k; g = cv.GaussianBlur(g.astype(np.float32), (0, 0), 1.2)
    x, y = cv.Sobel(g, cv.CV_32F, 1, 0), cv.Sobel(g, cv.CV_32F, 0, 1); n = np.sqrt(x * x + y * y) + 1e-4; q = yuzdelik(n, .9)
    x, y, n = x[a:b, c:d], y[a:b, c:d], n[a:b, c:d]; w = np.minimum(n / q, 1); n2 = n ** 2
    return np.stack(((x * x - y * y) * w / n2, 2 * x * y * w / n2), -1)


def piramit(vl, sablon, genislikler, cx, cy):
    """Her genişlik için (W, f, xa, ya, tam boy, puanlar): puanlar yalnız ayak izi merkezi cx × cy içinde kalan yerlerde.
    vl: 1280×960 fotoğraf, sablon: kenar payı düşülmüş ısı yönleri. Aranacak yer yoksa None."""
    tn = np.linalg.norm(sablon); th, tw = sablon.shape[:2]; A = []
    for W in genislikler:
        f = 384 / W; w, h = round(1280 * f), round(960 * f)
        X = (np.arange(w - tw + 1) - PAY) / f + W / 2; Y = (np.arange(h - th + 1) - PAY) / f + W * .375
        ix, iy = np.flatnonzero((X >= cx[0]) & (X <= cx[1])), np.flatnonzero((Y >= cy[0]) & (Y <= cy[1]))
        if not len(ix) or not len(iy):
            return None
        A.append((W, f, w, h, ix[0], ix[-1] + 1, iy[0], iy[-1] + 1))
    if not A:
        return None
    H_, W_ = cv.getOptimalDFTSize(max(a[7] - a[6] for a in A) + th - 1), cv.getOptimalDFTSize(max(a[5] - a[4] for a in A) + tw - 1); o = []
    for W, f, w, h, xa, xb, ya, yb in A:
        P = _yon_penceresi(cv.resize(vl, (w, h), interpolation=cv.INTER_AREA), (ya, yb + th - 1, xa, xb + tw - 1))
        I = cv.integral(P[..., 0] * P[..., 0] + P[..., 1] * P[..., 1], sdepth=cv.CV_64F)
        e = (I[th:, tw:] - I[:-th, tw:] - I[th:, :-tw] + I[:-th, :-tw]).astype(np.float32)
        o.append((W, f, int(xa), int(ya), (h - th + 1, w - tw + 1), _capraz(P, sablon, H_, W_) / (np.sqrt(np.maximum(e, 1)) * tn + 1e-9)))
    return o


def piramit_izi(vl, t):
    return hashlib.blake2b(np.ascontiguousarray(vl), digest_size=16).digest() + hashlib.blake2b(np.ascontiguousarray(t), digest_size=16).digest()


def piramit_koy(iz, p):
    """Son çekimin puanları (yalnız bir tane tutulur). iz: piramit_izi."""
    _yerel.piramit = (iz, p)


def piramit_al():
    """(iz, puanlar) ya da None; hazirla() bunu ana işleme taşır."""
    return getattr(_yerel, 'piramit', None)


def tam_piramit(vl, t, sablon):
    """Standart aralığın puanları tam boyda [(W, f, puan)] (aranan alanın dışı 0; çağıranlar orayı zaten maskeler)."""
    iz = piramit_izi(vl, t); k = piramit_al()
    if not k or k[0] != iz:
        piramit_koy(iz, piramit(vl, sablon, GENISLIKLER, (580, 700), (330, 590))); k = piramit_al()
    R = []
    for W, f, xa, ya, boy, s in k[1]:
        z = np.zeros(boy, np.float32); z[ya:ya + s.shape[0], xa:xa + s.shape[1]] = s; R.append((int(W), f, z))
    return R
