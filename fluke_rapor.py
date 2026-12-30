"""ThermalReporter — uçtan uca rapor prototipi (05.12.2026).

Bir arşiv klasöründeki (fabrika, alan ya da tek pano) IS2 çekimlerini alır ve tek komutla:
  1. pano kimliği: klasör adı + IS2 içindeki QR kimliği → Excel pano listesindeki ad (termal_pilot)
  2. görünür fotoğraf, kamera ekranı ve piksel başına sıcaklık (tools/is2_temp)
  3. elemanları görünür fotoğrafta bulur (YOLO; yanında küçük sıra modeli, --sirasiz ile kapanır; --ensemble ile 3 model WBF)
  4. fotoğrafı termal kareye hizalar (thermal_alignment.align + sıcak-cihaz teyidi)
  5. cihaz bazlı kritiklik (config/esik_tablosu.json): mutlak sınır + ortam farkı + benzer eleman/faz farkı;
     eleman bulunamazsa genel sıcaklık yorumlayıcı (termal tepe noktaları + faz karşılaştırması)
  6. çıktı: ciktilar/<konum>/<konum> - Termal rapor <tarih>.pdf (yer imli) + .xlsx (Özet / Bulgular / Görseller / …)
           + .html (aynı içerik, tek dosya) + img/ + rapor.json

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
import math
import os
import pathlib
import re
import shutil
import sys
import time
import zipfile
from collections import Counter, defaultdict

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tools'))
import konsolsuz  # noqa: E402,F401  (alt süreçler konsol penceresi açmasın)
import hiz_cekirdek  # noqa: E402
import termal_pilot as tp  # noqa: E402
import thermal_alignment as ta  # noqa: E402
import is2_temp  # noqa: E402
from sample_report import thermal_sharpness, BLUR_T, DARK, BAND  # noqa: E402
import ayni_cihaz  # noqa: E402
import elle  # noqa: E402
import pano_secim  # noqa: E402
import sira_sayac  # noqa: E402
import tespit  # noqa: E402
from rapor_index import ANALIZ_SURUM, OUT, Index, cache_dir, imza, guncel_mi, konum_adi, klasor_sec, rapor_dosya, alan_adi, kod_okunur  # noqa: E402

CONF = 0.35
import rapor_index as _ri  # noqa: E402
MODEL, ESKI_MODEL, MODELS = _ri.model_yolu(_ri.ANA_MODEL), _ri.model_yolu(_ri.ESKI_MODEL), [_ri.model_yolu(m) for m in _ri.UCLU]   # MODELS: "3 model birleşik"
ESIK = _ri.esik_yukle()   # cihaz bazlı TASLAK eşikler (varsayılan + Eşikler sayfasında kaydedilenler)
SEV = [(None, 'Acil', '#c62828'), (None, 'Öncelikli', '#ef6c00'), (None, 'İzle', '#f9a825')]
SEV_ORDER = {'Acil': 0, 'Öncelikli': 1, 'İzle': 2, None: 3}
LV = ['İzle', 'Öncelikli', 'Acil']
AMB_PCT = 10          # pano içi ortam tahmini: karenin 10. yüzdeliği
PEAK_MIN = 5          # tepe adayı: ortamın en az 5 °C üstü
BIRLESTIR_PX = 80     # hızlı tarama: bu mesafedeki (IR 768 pikseli, ~%10 genişlik) sıcak noktalar tek bulgu
PEAK_WIN = 41         # tepe ayrımı (IR 768 pikseli)
TMIN_PLAUSIBLE = 65   # karenin en soğuk noktası bunun üstündeyse çözüm şüpheli. Arşiv taraması (2.947 dosya, tools/scan_tmin.py): sağlam çekimlerde Tmin ≤ 49,2 °C; 3 bozuk çekimde 83–135 °C, üçünde de kamera ekranı çok farklı (ör. IR_02454 kamera 17,6–66,7, çözüm 100–130; ekranda 'Kalibre ediliyor')


def _lvl(v, lims):
    r = None
    for name, lim in zip(LV, lims):
        if v is not None and v >= lim:
            r = name
    return r


def judge(cls, tmax, amb, dt_peer=None, peer_kind='benzerlerine göre'):
    """Cihaz bazlı kritiklik: mutlak sınır, pano içi ortama fark (NETA), benzer eleman/faz farkı (NETA uyarlaması).
    Fark ölçütleri, sıcaklık türün İzle sınırının altındaysa bir seviye düşürülür (ör. 41 °C'lik kontaktör ortamın
    +15 °C üstünde diye uyarı almaz; ancak +21 °C ('alt_izle') ve üstü fark İzle, +41 °C ve üstü Öncelikli olur).
    Acil yalnız mutlak sınırdan gelir; ortam ve benzer/faz farkı tek başına en çok Öncelikli verir (esikler.json
    'acil_yalniz_mutlak': false ile eski davranış).
    Döner: (seviye | None, [gerekçeler]). Sınıf tabloda yoksa '_genel' kuralı (eleman bulunamadığında da bu)."""
    c = ESIK['siniflar'].get(cls) or ESIK['siniflar']['_genel']
    lim = lambda d: [d['izle'], d['oncelikli'], d['acil']]  # noqa: E731
    alt = tmax < c['mutlak'][0]
    dus0 = lambda l: (None if l in (None, 'İzle') else LV[LV.index(l) - 1]) if alt and ESIK.get('fark_dusur', True) else l  # noqa: E731
    # Acil yalnız mutlak sınırdan (14.12 kullanıcı kararı, seçenek C): göreli farklar tek başına en çok Öncelikli
    dus1 = lambda l: 'Öncelikli' if dus0(l) == 'Acil' and ESIK.get('acil_yalniz_mutlak', True) else dus0(l)  # noqa: E731
    # türün İzle sınırının 10 °C+ altında göreli fark tek başına en çok İzle (ör. 43 °C'lik MPCB komşusundan +17 °C diye Öncelikli olmaz)
    dus = lambda l: 'İzle' if tmax < c['mutlak'][0] - 10 and dus1(l) in ('Öncelikli', 'Acil') else dus1(l)  # noqa: E731
    lv = _lvl(tmax, c['mutlak'])
    crit = [(lv, f"{tmax:.0f} °C ≥ {c['mutlak'][LV.index(lv)] if lv else c['mutlak'][0]} °C sınırı")]
    if c['ortam']:
        o = ESIK['ortam']; fark = tmax - amb; s = dus(_lvl(fark, lim(o)))
        if s is None and alt and fark >= min(o.get('alt_izle', o['oncelikli']), o['oncelikli']):
            s = 'İzle'
        crit.append((s, f"ortamın {tmax - amb:+.0f} °C üstü"))
    if dt_peer is not None and c.get('benzer', True):
        crit.append((dus(_lvl(dt_peer, lim(ESIK['benzer']))), f"{peer_kind} {dt_peer:+.0f} °C"))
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
# Sıra kutusu tek eleman değildir (sıcaklığı ölçülmez), ama içine düşen sahipsiz sıcak nokta sıraya bağlanır ve
# sıranın temel türünün eşiği uygulanır (device_row: karışık sıra → genel kural).
ROW_BASE = {'mcb_row': 'mcb', 'rcd_row': 'rcd', 'mpcb_row': 'mpcb', 'contactor_row': 'contactor', 'relay_row': 'relay',
            'fuse_row': 'fuse', 'capacitor_row': 'capacitor', 'device_row': '_genel'}
TR = {'mcb': 'Otomat (MCB)', 'rcd': 'Kaçak akım rölesi', 'mccb': 'Kompakt şalter', 'acb': 'Hava devre kesici',
      'contactor': 'Kontaktör', 'mpcb': 'Motor koruma şalteri', 'relay': 'Röle', 'special_relay': 'Özel röle',
      'plc': 'PLC / modül', 'vfd': 'Sürücü (VFD)', 'psu': 'Güç kaynağı', 'transformer': 'Trafo', 'fuse': 'Sigorta',
      'switch_disconnector': 'Yük ayırıcı', 'terminal_block': 'Klemens', 'busbar': 'Bara', 'capacitor': 'Kondansatör',
      'reactive_relay': 'Reaktif güç rölesi', 'fan': 'Fan', 'socket': 'Priz', 'current_transformer': 'Akım trafosu',
      'device_row': 'Cihaz sırası', 'mcb_row': 'Otomat sırası', 'contactor_row': 'Kontaktör sırası', 'unknown': 'Tanımsız eleman',
      'rcd_row': 'Kaçak akım rölesi sırası', 'mpcb_row': 'Motor koruma şalteri sırası', 'relay_row': 'Röle sırası',
      'fuse_row': 'Sigorta sırası', 'capacitor_row': 'Kondansatör sırası'}
ESIK_AD = {**TR, 'capacitor_ucu': 'Kondansatör bağlantı ucu'}   # eşik tablosunun satır adları; ucun kendi sınırı var ama ayrı bir eleman türü değil


def sev_color(name):
    return next((c for _, n, c in SEV if n == name), '#9e9e9e')


def find_root(p):
    for q in [p, *p.parents]:
        if not q.is_dir():   # tek IS2 dosyası verildiyse klasöründen başla
            continue
        if any(tp.liste_klasoru_mu(x.name) for x in q.iterdir() if x.is_dir()):
            return q
    raise SystemExit('Arşiv kökü (01-PANO LİSTELERİ klasörünü içeren) bulunamadı: ' + str(p))


# ---------------------------------------------------------------- tespit
def cihaz_sec(istek='oto'):
    """YOLO'nun çalışacağı cihaz: 'gpu' / 'intel' / 'cpu' / 'oto' (CUDA varsa GPU). (cihaz, okunur ad) döner."""
    if istek == 'intel':
        k = tespit.intel_kart()
        if k:
            return 'intel', 'Intel ekran kartı · ' + k[1]
        print('UYARI Intel ekran kartı istendi ama destek paketi ya da sürücüsü yok; işlemci kullanılıyor.', flush=True)
        return 'cpu', 'CPU'
    from importlib import metadata, util
    try:   # ekran kartı destekli torch yoksa torch hiç yüklenmez (açılışı birkaç saniye, ağ klasöründe dakikalar)
        var = istek != 'cpu' and '+cu' in metadata.version('torch') and util.find_spec('ultralytics') is not None
    except metadata.PackageNotFoundError:
        var = False
    if var:
        try:
            import torch
            if torch.cuda.is_available():
                return 0, 'GPU · ' + torch.cuda.get_device_name(0)
        except Exception as e:  # noqa: BLE001   bozuk kurulum: işlemci onsuz da çalışır
            print(f'UYARI ekran kartı paketi açılamadı ({type(e).__name__}); işlemci kullanılıyor.', flush=True)
    if istek == 'gpu':
        print('UYARI GPU istendi ama bu Python ortamında ekran kartı desteği yok; CPU kullanılıyor.', flush=True)
    return 'cpu', 'CPU'


def model_ac(yol, device):
    """İşlemcide ve Intel ekran kartında .onnx (hafif, torch'suz); NVIDIA ekran kartında ya da .onnx açılamıyorsa torch + ultralytics."""
    f = tespit.onnx_yolu(yol); neden = 'dosya yok'
    if device in ('cpu', 'intel') and f.exists():
        try:
            return tespit.Model(f, OUT / '_openvino' if device == 'intel' else None)
        except Exception as e:  # noqa: BLE001   paket yok ya da açılamıyor, dosya yarım inmiş: varsa .pt ile sürer
            neden = f'{type(e).__name__}: {str(e)[:200]}'; print(f'UYARI {f.name} açılamadı ({neden}); torch deneniyor', flush=True)
    try:
        from ultralytics import YOLO
    except ImportError as e:
        raise RuntimeError(f'Tanıma modeli açılamadı: {f} ({neden}). Program klasöründeki Kur.cmd dosyasını çalıştırın; düzelmezse programı yeniden kurun.') from e
    return YOLO(str(yol))


_DET = {}   # kalıcı işçide model bir kez yüklenir: (ağırlıklar, cihaz) → Detector


def detektor(weights, cihaz='oto', sira=False):
    k = (tuple(weights), cihaz, sira)
    if k not in _DET:
        _DET[k] = Detector(weights, cihaz, sira)
    else:
        print('CIHAZ ' + _DET[k].ad + ' (model zaten yüklü)', flush=True)
    return _DET[k]


class Detector:
    def __init__(self, weights, cihaz='oto', sira=False):
        self.device, self.ad = cihaz_sec(cihaz)
        self.models = [model_ac(ROOT / w, self.device) for w in weights]
        self.kucuk = 'cpu' if self.device == 'intel' else self.device   # küçük modeller işlemcide zaten hızlı; Intel kartta her biri ayrıca hazırlık ister
        self.sira = model_ac(ROOT / _ri.model_yolu(_ri.SIRA_MODELI), self.kucuk) if sira else None; self._ekran = None
        print('CIHAZ ' + self.ad, flush=True)

    def _bul(self, m, img, boy, sinir=CONF):   # "yoksay": eğitimde seçilemeyen eleman işareti, tespit değildir
        if isinstance(m, tespit.Model):
            return [d for d in m.bul(img, boy, sinir) if d[0] != 'yoksay']
        r = m.predict(img, imgsz=boy, conf=sinir, verbose=False, device='cpu' if self.device == 'intel' else self.device)[0]
        return [(m.names[int(c)], b, float(s)) for c, b, s in zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())
                if m.names[int(c)] != 'yoksay']

    def ekran(self, img):
        """Kamera ekranında (640×480 RGB dizi) eleman tespiti; model ilk gerektiğinde yüklenir."""
        if self._ekran is None:
            if not (f := ROOT / _ri.model_yolu(_ri.EKRAN_MODELI)).exists():
                return []
            self._ekran = model_ac(f, self.kucuk)
        g = cv2.createCLAHE(3, (8, 8)).apply(cv2.cvtColor(img, cv2.COLOR_RGB2GRAY))   # model gri ve kontrastı açılmış ekranla eğitildi
        return _sirala(t for t in self._bul(self._ekran, cv2.cvtColor(g, cv2.COLOR_GRAY2BGR), 640) if t[2] >= _ri.EKRAN_SINIR.get(t[0], 0))

    def __call__(self, img):
        per = [self._bul(m, img, 960, 0.05 if len(self.models) > 1 else CONF) for m in self.models]
        if len(per) == 1:
            out = per[0]
        else:
            from eval_unmasked import wbf
            out = [p for p in wbf(per) if p[2] >= CONF]
        out = _sirala(out)
        return siralari_ekle(out, _sirala(self._bul(self.sira, img, 640, SIRA_CONF))) if self.sira else out


def _sirala(L):
    return sorted(((c, [round(v) for v in b], round(s, 2)) for c, b, s in L), key=lambda t: -t[2])


def ortulen(b, kutular):
    """b kutusunun öteki kutularca örtülen payı (40×20 ızgara)."""
    xs = np.linspace(b[0], b[2], 42)[1:-1]; ys = np.linspace(b[1], b[3], 22)[1:-1]; m = np.zeros((20, 40), bool)
    for q in kutular:
        m |= ((ys >= q[1]) & (ys <= q[3]))[:, None] & ((xs >= q[0]) & (xs <= q[2]))[None, :]
    return float(m.mean())


SIRA_CONF = .25   # sıra modelinin güven sınırı


def _bos_parcalar(b, var):
    """Sıra kutusunun, tek tek bulunan cihazlarca (var) kaplanmayan parçaları, komşu cihazların genişliği (komşu yoksa None) ve uzun ekseni."""
    e = 0 if b[2] - b[0] >= b[3] - b[1] else 1; k = 1 - e; kisa = b[k + 2] - b[k]
    ic = [q for q in var if min(b[e + 2], q[e + 2]) > max(b[e], q[e]) and min(b[k + 2], q[k + 2]) - max(b[k], q[k]) >= .35 * min(kisa, q[k + 2] - q[k])]
    if not ic:
        return [b], None, e
    w = min(float(np.median([q[e + 2] - q[e] for q in ic])), 1.2 * kisa); out, x = [], b[e]
    for a, c in [*sorted((max(b[e], q[e]), min(b[e + 2], q[e + 2])) for q in ic), (b[e + 2], b[e + 2])]:
        if a - x >= max(w, .4 * kisa):
            q = list(b); q[e], q[e + 2] = x, a; out.append(q)
        x = max(x, c)
    return out, w, e


def siralari_ekle(tekler, siralar):
    """Sıra kutusu yalnız ana modelin boş bıraktığı yere eklenir: tek tek bulunan cihazların kapladığı yer çıkarılır, kalan her
    boş parça ayrı sıra olur. Bir cihazlık parça sıra değil, o türün tek cihazıdır; karışık sıranınki atılır (türü belli değil)."""
    var, ek = [b for _, b, _ in tekler], []
    for c, b, s in siralar:
        if c not in ROW_BASE:
            continue
        parca, w, e = _bos_parcalar(b, var)
        if not parca:   # öndeki cihazlar sırayı boydan boya kaplıyor ama arkadaki sıra açıkta: sıra bütün kalır
            parca, w = [b], None
        for q in parca:
            if ortulen(q, var + [x[1] for x in ek]) >= .5:
                continue
            if w and q != b and q[e + 2] - q[e] < 1.6 * w:
                if ROW_BASE[c] != '_genel':
                    ek.append((ROW_BASE[c], q, s))
            else:
                ek.append((c, q, s))
    return tekler + ek


# ---------------------------------------------------------------- tek çekim analizi (eşikten bağımsız; önbelleğe girer)
# ANALIZ_SURUM ve RAPOR_SURUM rapor_index.py'de: analizi ya da rapor içeriğini/görünümünü değiştiren her değişiklikte artırın.


def _js(o):
    """numpy türlerini JSON'a uygun Python türlerine çevirir."""
    if isinstance(o, dict):
        return {k: _js(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_js(v) for v in o]
    if isinstance(o, np.generic):
        return o.item()
    return o


TEPE_KARSI = 30   # faz karşılaştırması en sıcak bu kadar noktayla yapılır; nokta listesi kesilmez (29.12.2026'ya dek o da 30'da kesiliyordu)


def kutu_sahibi(dets, x, y):
    """Noktanın içinde (±6 px) durduğu eleman: önce kutusu noktayı gerçekten içeren, sonra güveni yüksek olan (30.12.2026: yandaki cihaza yazılabiliyordu)."""
    L = [(q[0] <= x <= q[2] and q[1] <= y <= q[3], d['score'], di) for di, d in enumerate(dets) if (q := d.get('ir')) and q[0] - 6 <= x <= q[2] + 6 and q[1] - 6 <= y <= q[3] + 6]
    return max(L, key=lambda t: t[:2])[2] if L else None


def cizgi(q):
    """Karenin dışında kaldığı için kenarda çizgiye dönmüş kutu (elemanda atılır; sıra kutusunda kenardaki sıcak nokta ona yazılıyordu, 30.12.2026)."""
    return q[2] - q[0] <= 2 or q[3] - q[1] <= 2


def kutu_komsusu(dets, owner, x, y):
    return next((di for di, d in enumerate(dets) if di != owner and d.get('ir') and
                 d['ir'][0] - BAND <= x <= d['ir'][2] + BAND and d['ir'][1] - BAND <= y <= d['ir'][3] + BAND), None)


def tepeler(T, amb, dets, ok):
    """Termal tepe noktaları ve elemanlarla ilişkileri.
    Sahip (owner): nokta eleman kutusunun içinde (±6 px); ya da noktanın SICAK BÖLGESİ (tepeye bağlı, ortam ile tepe arasındaki
    yarı yüksekliği aşan pikseller) kutuyla belirgin örtüşüyor (bölgenin ≥%20'si ya da kutunun ≥%30'u kutuda). İkincisi,
    hizalama payı yüzünden sıcak gövdenin kutudan taşan kısmını aynı elemana bağlar (ör. trafonun üst kenarı).
    Yakın (near): sahibi yoksa 50 px içindeki en yakın eleman (yorumda adıyla anılır)."""
    sm = cv2.GaussianBlur(np.asarray(T, np.float32), (0, 0), 3)
    hepsi = peaks(T, amb); pk = hepsi[:TEPE_KARSI]
    tepe = []
    for x, y, tmax in hepsi:
        ref_f = phase_ref(x, y, pk)
        owner = alt = near = sira = None; bolge = False
        if ok:
            owner = kutu_sahibi(dets, x, y)
            if owner is None and any(d.get('ir') for d in dets):
                thr = amb + 0.5 * (float(sm[y, x]) - amb)
                _, lab = cv2.connectedComponents((sm >= thr).astype(np.uint8), connectivity=8)
                reg = lab == lab[y, x]; area = int(reg.sum())
                best = None
                for di, d in enumerate(dets):
                    q = d.get('ir')
                    if not q:
                        continue
                    box = max(1, (q[2] - q[0]) * (q[3] - q[1])); ins = int(reg[q[1]:q[3], q[0]:q[2]].sum())
                    gap = np.hypot(max(q[0] - x, 0, x - q[2]), max(q[1] - y, 0, y - q[3]))
                    if (ins >= .2 * area or ins >= .3 * box) and area <= 4 * box and gap <= 120 and (best is None or ins > best[0]):
                        best = (ins, di)
                if best:
                    owner, bolge = best[1], True
            if owner is not None:
                alt = kutu_komsusu(dets, owner, x, y)
            else:
                rs = [di for di, d in enumerate(dets) if d.get('ir_sira') and not cizgi(d['ir_sira']) and d['ir_sira'][0] - 6 <= x <= d['ir_sira'][2] + 6
                      and d['ir_sira'][1] - 6 <= y <= d['ir_sira'][3] + 6]
                if rs:   # birden çok sıra üst üste: en küçük kutu (en özgül)
                    sira = min(rs, key=lambda di: (dets[di]['ir_sira'][2] - dets[di]['ir_sira'][0]) * (dets[di]['ir_sira'][3] - dets[di]['ir_sira'][1]))
                dist = [(max(d['ir'][0] - x, 0, x - d['ir'][2]) ** 2 + max(d['ir'][1] - y, 0, y - d['ir'][3]) ** 2, di)
                        for di, d in enumerate(dets) if d.get('ir')]
                if dist and min(dist)[0] <= 50 ** 2 and sira is None:
                    near = min(dist)[1]
        tepe.append({'x': x, 'y': y, 'tmax': round(tmax, 1), 'dt': round(tmax - amb, 1),
                     'dt_faz': round(tmax - ref_f, 1) if ref_f is not None else None, 'owner': owner, 'alt': alt, 'near': near,
                     'bolge': bolge, 'sira': sira})
    return tepe


def pano_disi(a, sp, pay=40):
    """Sahipsiz sıcak nokta, tanınan elemanların (≥4) termaldeki kapsama kutusunun pay px dışında mı? Hizalama güvenliyse
    ve aynı sütunda eleman yoksa (hat) pano dışı (tavan, arka plan, başka makine) olabilir. Sıra kutularını da sayan geniş alan: zarf_uzak."""
    if a.get('align') != 'kabul':
        return False
    qs = [d['ir'] for d in a['dets'] if d.get('ir')]
    if len(qs) < 4 or hat(a, sp) is not None:
        return False
    x0, y0 = min(q[0] for q in qs) - pay, min(q[1] for q in qs) - pay
    x1, y1 = max(q[2] for q in qs) + pay, max(q[3] for q in qs) + pay
    return not (x0 <= sp['x'] <= x1 and y0 <= sp['y'] <= y1)


DISARI_NOT = 'tanınan elemanların dışında: pano dışı ya da tanınmayan bir eleman olabilir, fotoğrafla kontrol edin'
DISARI_UZAK = 100   # px: bir elemana bağlanan nokta da bu kadar uzaktaysa "pano dışı da olabilir" notu alır


def zarf_uzak(a, sp):
    """Nokta, tanınan bütün elemanların (tekil + sıra kutuları) kapladığı alanın kaç px dışında (yatay/dikey, büyüğü)?
    İçindeyse 0; alan güvenilir çıkarılamıyorsa None."""
    if a.get('align') != 'kabul':
        return None
    qs = [d[k] for d in a['dets'] for k in ('ir', 'ir_sira') if d.get(k)]
    if len(qs) < 3:
        return None
    x0, y0, x1, y1 = min(q[0] for q in qs), min(q[1] for q in qs), max(q[2] for q in qs), max(q[3] for q in qs)
    if len(qs) < 4 and not (x1 - x0 >= 180 and y1 - y0 >= 160):   # 3 kutu: ancak iki yönde de yayılmışsa pano alanını temsil eder
        return None
    return max(x0 - sp['x'], sp['x'] - x1, y0 - sp['y'], sp['y'] - y1, 0)


def disarida(f):
    return f['eleman'].endswith('eleman alanı dışında')


def hat(a, sp):
    """Sahipsiz sıcak noktayı aynı sütundaki elemana bağlar (kablo çıkışı / giriş bağlantısı): nokta elemanın termal
    kutusunun yatay aralığında (±10 px) ve dikeyde kutu yüksekliğinin en çok 2 katı uzakta. Döner (eleman no, 'altında'/'üstünde') ya da None."""
    if a.get('align') != 'kabul':
        return None
    x, y, best = sp['x'], sp['y'], None
    for di, d in enumerate(a['dets']):
        q = d.get('ir')
        if not q or not (q[0] - 10 <= x <= q[2] + 10):
            continue
        g = q[1] - y if y < q[1] else y - q[3] if y > q[3] else 0
        if 0 < g <= 2 * (q[3] - q[1]) and (best is None or g < best[0]):
            best = (g, di, 'üstünde' if y < q[1] else 'altında')
    return best and (best[1], best[2])


HIZLI_AL = dict(status='atlandi', reason='hızlı tarama: hizalama ve eleman tanıma yapılmadı', affine=None, direct=None)


def is2_fotograflari(path):
    """IS2 içindeki (görünür fotoğraf, kamera ekranı) JPEG baytları."""
    z = zipfile.ZipFile(path); names = z.namelist()
    main = max((n for n in names if n.startswith('Images/Main/') and n.endswith('.jpg')), key=lambda n: z.getinfo(n).file_size)
    return z.read(main), z.read(next(n for n in names if n.startswith('Thumbnails/')))


def vl_bilgisi(path):
    """IS2 içindeki VLImageInfo.gpbenc tamsayı alanları (15–18: kameranın o anki menü kesiti x, y, w, h); yoksa {}."""
    with zipfile.ZipFile(path) as z:
        ad = next((n for n in z.namelist() if n.endswith('VLImageInfo.gpbenc')), None)
        return {f: v for f, v in is2_temp._fields(z.read(ad)) if isinstance(v, int)} if ad else {}


def _isi_haritasi(T, lo, aralik):   # sıcaklıklar → renkli görüntü
    return Image.fromarray(cv2.cvtColor(cv2.applyColorMap(np.clip((T - lo) / aralik * 255, 0, 255).astype(np.uint8), cv2.COLORMAP_INFERNO), cv2.COLOR_BGR2RGB))


def olcumden_ekran(T):
    """Kamera ekranı tek renkse onun yerine geçen, ölçümden çizilmiş termal (640×480)."""
    return _isi_haritasi(T, np.percentile(T, 1), max(np.percentile(T, 99.8) - np.percentile(T, 1), 1e-6)).resize((640, 480))


def temel_gorseller(vis, thumb, T):
    """Önbellekteki temel görseller ({'v','k','t'}) ve termal renk aralığı (alt, üst)."""
    lo, hi = float(np.percentile(T, 1)), float(max(np.percentile(T, 99.8), np.percentile(T, 1) + 5)); W, H = vis.size
    return {'v': vis.resize((880, round(880 * H / W))), 'k': thumb, 't': _isi_haritasi(T, lo, hi - lo)}, lo, hi


def hazirla(path, hizli=False):
    """Analizin GPU gerektirmeyen ağır kısmı (IS2 okuma, sıcaklık, hizalama ~4 s işlemci). İşçi süreçte çalışabilir.
    hizli: hizalama atlanır (modelsiz genel tarama; yalnız termal sıcak noktalar ve genel kural)."""
    vis_b, thumb_b = is2_fotograflari(path)
    T, info = is2_temp.temperature(str(path))
    thumb = Image.open(io.BytesIO(thumb_b)).convert('RGB'); doymus = ekran_doymus(thumb)
    if doymus:
        # Kamera Manuel aralıkta kalmış, sahne aralık dışında: ekran tek renk ve hizalamanın önizleme tanığı çalışamaz.
        # Kamera ekranı IR karesinin tamamını birebir gösterir (6 çekimde ölçek 1,00, kayma 0 px), bu yüzden yerine
        # ölçümden çizilen termal konur; ekran yazıları (Fluke logosu vb.) olmadığından eşleşme yalnız daha temiz olur.
        thumb = olcumden_ekran(T)
        bio = io.BytesIO(); thumb.save(bio, 'JPEG', quality=90); thumb_b = bio.getvalue()
    es = None
    if not (hizli or doymus):
        import hiza_ek
        es = hiza_ek.ekran_eslesmesi(vis_b, thumb_b, T)
    al = dict(HIZLI_AL) if hizli else ta.align(vis_b, thumb_b, T)
    return dict(vis_b=vis_b, thumb_b=thumb_b, T=T, info=info, doymus=doymus, vl=vl_bilgisi(path), eslesme=es, al=al,
                piramit=None if hizli or al['status'] == 'kabul' else hiz_cekirdek.piramit_al())   # sonraki denemeler aynı puanları ister (≈0,3 MB)


def gorsel_uret(path):
    """Önbellekteki temel görselleri ({'v','k','t'}) modelsiz, yalnız IS2'den üretir; analyze() ile aynı yöntem (ortak analiz
    arşivinden gelen ya da görüntüleri temizlenmiş çekimler için). ~0,5 s/çekim (sıcaklık çözümü)."""
    vis, thumb = (Image.open(io.BytesIO(b)).convert('RGB') for b in is2_fotograflari(path))
    T, _ = is2_temp.temperature(str(path))
    if ekran_doymus(thumb):   # hazirla() ile aynı: kamera ekranı tek renkse ölçümden çizilen termal
        thumb = olcumden_ekran(T)
    return temel_gorseller(vis, thumb, T)[0]


def gorsel_kaydet(cd, imgs):
    cd = pathlib.Path(cd); cd.mkdir(parents=True, exist_ok=True)
    for t, q in (('v', 82), ('k', 85), ('t', 88)):   # yarıda kesilirse eksik görsel tam sanılmasın
        b = io.BytesIO(); imgs[t].save(b, 'JPEG', quality=q); _ri.yaz_atomik(cd / f'{t}.jpg', b.getvalue(), 5)


def gorsel_tamamla(sha, path):
    """Önbellekte görselleri eksikse IS2'den yeniden üretir. Döner: üretildiyse True."""
    cd = cache_dir(sha)
    if all((cd / f'{t}.jpg').exists() for t in 'vkt'):
        return False
    gorsel_kaydet(cd, gorsel_uret(path)); return True


def kaynak_birlestir(ekran, foto):
    """Kamera ekranında ve fotoğrafta bulunan elemanlar (ikisi de ekran pikselinde): çok bulan esas alınır, ötekinden yalnız üst üste
    binmeyenler eklenir. Yer her zaman ekrandan gelir (ısıyla aynı kare): ikisinde de bulunan ekrandaki kutusunu alır, yalnız fotoğrafta bulunan
    ortakların ortanca kayması kadar kaydırılır. Fotoğrafın sıra kutuları ve ekranın dışına düşenler alınmaz."""
    alan = lambda b: max(1, (b[2] - b[0]) * (b[3] - b[1]))  # noqa: E731
    ortak = lambda a, b: max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))  # noqa: E731
    tekil = [d for d in ekran if d[0] not in NO_TEMP]
    foto = [d for d in foto if d[0] not in NO_TEMP]
    benzer = lambda a, b: ortak(a, b) / (alan(a) + alan(b) - ortak(a, b))  # noqa: E731
    es, kalan = {}, list(range(len(tekil)))
    for i, k in sorted(((i, k) for i in range(len(foto)) for k in kalan), key=lambda q: -benzer(foto[q[0]][1], tekil[q[1]][1])):
        if i not in es and k in kalan and benzer(foto[i][1], tekil[k][1]) >= .3:
            es[i] = tekil[k][1]; kalan.remove(k)
    fark = np.median([np.subtract(b, foto[i][1]) for i, b in es.items()], axis=0) if es else np.zeros(4)
    kay = [round(float(fark[0] + fark[2]) / 2), round(float(fark[1] + fark[3]) / 2)]
    foto = [(c, es.get(i) or [b[0] + kay[0], b[1] + kay[1], b[2] + kay[0], b[3] + kay[1]], s) for i, (c, b, s) in enumerate(foto)]
    foto = [(c, [max(0, b[0]), max(0, b[1]), min(640, b[2]), min(480, b[3])], s) for c, b, s in foto if ortak(b, (0, 0, 640, 480)) >= .5 * alan(b)]
    esas, yan = (foto, tekil) if len(foto) > len(tekil) else (tekil, foto)
    return _sirala(esas + [d for d in yan if all(ortak(d[1], k[1]) <= .3 * min(alan(d[1]), alan(k[1])) for k in esas)]) + [d for d in ekran if d[0] in NO_TEMP]


def analyze(path, det, hazir=None):
    """Tek IS2 çekiminin eşikten bağımsız analizi. Döner: (analiz sözlüğü, temel görseller {'v','k','t'}).
    hazir: hazirla(path) sonucu (işçi süreçte önceden hesaplanmış); yoksa burada hesaplanır."""
    hz = hazir or hazirla(path)
    vis_b, thumb_b, T, info, doymus, al = hz['vis_b'], hz['thumb_b'], hz['T'], hz['info'], hz['doymus'], hz['al']
    vis = Image.open(io.BytesIO(vis_b)).convert('RGB'); W, H = vis.size
    if hz.get('piramit'):
        hiz_cekirdek.piramit_koy(*hz['piramit'])
    bright = float(np.asarray(vis.convert('L')).mean())
    med = float(np.median(T))
    amb = float(np.percentile(T, AMB_PCT))
    thumb = Image.open(io.BytesIO(thumb_b)).convert('RGB')
    hizli = al['status'] == 'atlandi'
    preds = det(vis) if al['status'] not in ('uyumsuz', 'atlandi') else []
    netlik = foto_netlik(vis_b)
    if not hizli:
        boxes = [[b[0] * 1280 / W, b[1] * 960 / H, b[2] * 1280 / W, b[3] * 960 / H] for c, b, s in preds if c not in ta.HOT_EXCLUDE]
        ta.hot_device_confirm(al, T, boxes)
        ilk = al['status']
        # tanıklı ikinci deneme (M4_WITNESS): yalnız hâlâ belirsiz ve fotoğrafı net karede (bulanıkta yanlış kabul riski)
        if al['status'] == 'belirsiz' and netlik >= FOTO_BULANIK:
            al = ta.witness_retry(vis_b, thumb_b, T, al, boxes)
        # üçüncü deneme (hiza_ek: epipolar, karanlık, hafif bulanık, düz termal)
        if ilk in ('belirsiz', 'uyumsuz') and al['status'] != 'kabul':
            import hiza_ek
            al3 = hiza_ek.ucuncu_deneme(vis_b, thumb_b, T, ilk, al.get('fit'), netlik, thermal_sharpness(T), doymus)
            if al3:
                al = al3
                if not preds:
                    preds = det(vis)
        # dördüncü kademe, son yedek: yaklaşık konum (kamera ekranı kesiti + optik eksen; hiza_ek.yaklasik_konum)
        if ilk in ('belirsiz', 'uyumsuz') and al['status'] != 'kabul':
            import hiza_ek
            al4, _ = hiza_ek.yaklasik_konum(vis_b, thumb_b, T, ilk, netlik, thermal_sharpness(T), doymus, hz.get('vl'))
            if al4:
                al = al4
                if not preds:
                    preds = det(vis)
        # hakem: fotoğraf ↔ kamera ekranı eşleşmesi (kaymış yeri düzeltir ya da geri alır, oturmamışı oturtur)
        if hz.get('eslesme'):
            import hiza_ek
            al = hiza_ek.kopru_denetimi(al, hz['eslesme'], vis_b, thumb_b, T, hz.get('vl'))
            al = hiza_ek.kenar_denetimi(al, hz['eslesme'], vis_b, thumb_b, T, hz.get('vl'))
            if al['status'] == 'kabul' and not preds:
                preds = det(vis)
        if al['status'] == 'uyumsuz':
            preds = []
    ekran_konum = False
    # beşinci kademe: fotoğraf oturmadı; kamera ekranı termalle aynı anda çekilmiştir, elemanlar onun üstünde aranır (28.12.2026)
    if not hizli and al['status'] != 'kabul' and not doymus and float(T.min()) <= TMIN_PLAUSIBLE and hasattr(det, 'ekran'):
        import hiza_ek
        e = np.asarray(thumb.resize((640, 480)))
        A = hiza_ek.ekran_konumu(e, T, hz.get('vl')); bulunan = det.ekran(e) if A else []
        if A and (dik := hiza_ek.ekrana_tasinan(vis_b, hz.get('eslesme'), A, hz.get('vl'))):   # fotoğraf dönük ya da kaymış: dik çevrilip onda da aranır
            bulunan = kaynak_birlestir(bulunan, [(c, [round(v) for v in dik[1](b)], s) for c, b, s in det(Image.fromarray(dik[0]))])
        if bulunan:
            preds, (W, H), ekran_konum = bulunan, (640, 480), True   # kutular bundan sonra ekran pikselinde
            al = {**al, 'status': 'kabul', 'affine': A, 'reason': 'elemanlar kamera ekranından bulundu; fotoğraf: ' + al['reason']}
    ok = al['status'] == 'kabul'

    def to_ir(b, A):
        ax, bx, ay, by = A
        q = [ax * b[0] * 1280 / W + bx, ay * b[1] * 960 / H + by, ax * b[2] * 1280 / W + bx, ay * b[3] * 960 / H + by]
        return [int(np.clip(q[0], 0, 767)), int(np.clip(q[1], 0, 575)), int(np.clip(q[2], 1, 768)), int(np.clip(q[3], 1, 576))]

    cand = al.get('fallback_affine') or (ta._affine_768(direct=al['direct']) if al.get('direct') else None)
    dets = []
    for c, b, s in preds:
        d = {'cls': c, 'ad': TR.get(c, c), 'xyxy': b, 'score': s}
        if ok and c not in NO_TEMP:
            q = to_ir(b, al['affine'])
            if q[2] - q[0] > 2 and q[3] - q[1] > 2:
                sub = T[q[1]:q[3], q[0]:q[2]]
                d.update(ir=q, tmax=round(float(sub.max()), 1))
                d['dt'] = round(d['tmax'] - amb, 1)
        elif ok:
            d['ir_sira'] = to_ir(b, al['affine'])   # sıra kutusu: sıcaklığı ölçülmez, sahipsiz tepeleri toplar
            if (n := sira_sayac.say(vis, c, b)) is not None:
                d['adet'] = n
        elif cand is not None and c not in NO_TEMP:
            d['ir_aday'] = to_ir(b, cand)   # yalnız inceleme modunda gösterilir (aday hizalamayla nereye düşerdi)
        dets.append(d)
    # benzer eleman karşılaştırması: aynı türden ≥2 başka eleman varsa onların medyanına fark (NETA "benzer eleman")
    for k, d in enumerate(dets):
        if 'tmax' in d:
            others = [o['tmax'] for j, o in enumerate(dets) if j != k and o['cls'] == d['cls'] and 'tmax' in o]
            if len(others) >= 2:
                d['dt_benzer'] = round(d['tmax'] - float(np.median(others)), 1)
    # termal tepe noktaları (eşik süzgeci rapor anında; burada hepsi saklanır)
    tepe = tepeler(T, amb, dets, ok)
    notes = []
    if al['status'] == 'uyumsuz':
        notes.append('Görünür fotoğraf termal kareyle aynı anı göstermiyor (kamera hareketliyken kaydedilmiş). Termal ölçüm geçerli; '
                     'yalnız genel sıcaklık kuralı uygulandı, kamera ekran görüntüsü gösteriliyor.')
    elif not ok and not hizli:
        notes.append('Fotoğraf termal kareye güvenle hizalanamadı; elemanlara sıcaklık atanmadı, yalnız genel sıcaklık kuralı uygulandı.')
    elif ekran_konum:
        notes.append(EKRAN_NOT)
    elif al.get('ucuncu_deneme'):
        notes.append('Hizalama şüpheli: fotoğraf termal kareye ancak ek denemeyle (karanlık/düz/zayıf görüntü) oturtuldu; eleman eşleşmesini görselden kontrol edin.')
    elif al.get('yaklasik'):
        notes.append(YAKLASIK_NOT)
    if bright < DARK and not hizli and not ekran_konum:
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
    if info.get('bozuk_satir'):
        notes.append(_ri.bozuk_not(info['bozuk_satir']))
    if float(T.max()) >= 154.9:
        notes.append('En sıcak nokta kameranın ölçüm üst sınırında (155 °C); gerçek sıcaklık daha yüksek olabilir.')
    imgs, lo, hi = temel_gorseller(vis, thumb, T)
    dr = al.get('direct') or {}
    an = dict(surum=ANALIZ_SURUM, W=W, H=H, med=round(med, 1), amb=round(amb, 1), tmax=round(float(T.max()), 1), tmin=round(float(T.min()), 1),
              lo=lo, hi=hi, align=al['status'], align_reason=al['reason'], affine=al['affine'], aday_affine=cand,
              hiza_skor=dr.get('score'), hiza_ikinci=dr.get('second'), hiza_W=dr.get('W'), hiza_fark=al.get('disagreement'),
              onizleme_benzerlik=(al.get('fit') or {}).get('similarity'), aday_var=bool(al.get('fallback')),
              kamera_doymus=doymus, bright=round(bright), sharp=round(sharp, 4), dets=dets, peaks=tepe, notes=notes, emis=info.get('emissivity'),
              verified=not (info.get('extrapolated') or suspect), suspect=suspect, extrap=bool(info.get('extrapolated')),
              netlik=round(netlik, 4), bozuk_satir=info.get('bozuk_satir', 0), **({'hiza_yaklasik': True} if al.get('yaklasik') or ekran_konum else {}), **({'ekran_konum': True} if ekran_konum else {}))
    foto_notu(an)
    return _js(an), imgs


NOKTA_SINIR = 24   # çekim başına sıcak nokta (24.12.2026'ya dek 8). PDF'te İzle bulguları ayrıca yalnız sayfada kalan yere yazılır (sigmayan_izle)


UC_PAY = 25   # px: kondansatörün üst bağlantı ucu tanıma kutusunun en çok bu kadar üstünde kalıyor (25.12.2026, 106 çekim: 15 px'te 12, 25'te 26 nokta)


def kondansator_ucu(an, sp):
    """Sahipsiz nokta bir kondansatör kutusunun hemen üstünde (bağlantı ucu) ve gövdesinden sıcaksa o kondansatörün sırası, yoksa None."""
    if an['align'] != 'kabul' or sp['owner'] is not None or sp.get('sira') is not None:
        return None
    L = [(d['ir'][1] - sp['y'], k) for k, d in enumerate(an['dets']) if d['cls'] == 'capacitor' and d.get('ir') and 'tmax' in d
         and d['ir'][0] - 6 <= sp['x'] <= d['ir'][2] + 6 and 0 < d['ir'][1] - sp['y'] <= UC_PAY and sp['tmax'] > d['tmax']]
    return min(L)[1] if L else None


def gorunen_pay(an, d):
    """Eleman kutusunun termal karede kalan bölümü (0-1). Fotoğraf termalden geniştir: kenardaki elemanın yalnız ucu ölçülmüş olabilir."""
    if not d.get('ir') or not an.get('affine') or d.get('elle'):
        return 1.0
    ax, bx, ay, by = an['affine']; b = d['xyxy']; kx, ky = 1280 / an['W'], 960 / an['H']
    x0, x1, y0, y1 = ax * b[0] * kx + bx, ax * b[2] * kx + bx, ay * b[1] * ky + by, ay * b[3] * ky + by
    return max(0, min(x1, 768) - max(x0, 0)) * max(0, min(y1, 576) - max(y0, 0)) / max(1e-6, (x1 - x0) * (y1 - y0))


KENAR_NOT = 'cihazın çoğu termal karenin dışında, derece yalnız görünen kısmından'


def birlestir(spots, ilk):
    """Hızlı tarama: yakın noktaları birleştirir (en sıcağı kalır, çevresindekiler sayılır). Elle kapatılan nokta komşusunu yutmaz,
    elle seviye verilen yutulmaz. ilk: noktanın hesaplanan seviyesi; sıra ona göre, kapatılınca ötekilerin S numarası değişmez."""
    kept = []
    for sp in sorted((x for x in spots if x['sev'] or ilk.get(id(x))), key=lambda x: -x['tmax']):
        k = None if not sp['sev'] or sp.get('elle_sev') else next((o for o in kept if o['sev'] and abs(o['x'] - sp['x']) <= BIRLESTIR_PX and abs(o['y'] - sp['y']) <= BIRLESTIR_PX), None)
        if k:
            k['yakin'] = k.get('yakin', 0) + 1
        else:
            kept.append(sp)
    sira = lambda s: (SEV_ORDER[ilk.get(id(s))], -s['tmax'])  # noqa: E731
    return sorted(kept, key=sira) + [x for x in spots if not x['sev'] and not ilk.get(id(x))]


def classify(an):
    """Güncel eşik tablosuyla kritiklik: elemanlar, tepe noktalarından süzülen sıcak noktalar (S1…), bulgular."""
    amb = an['amb']; gen = ESIK['siniflar']['_genel']['mutlak']; hizli = an['align'] == 'atlandi'
    for d in an['dets']:
        if 'tmax' in d:
            d['sev'], d['neden'] = judge(d['cls'], d['tmax'], amb, d.get('dt_benzer'))
    spots = []; govde = {}   # govde: bağlantı ucu bulgusu olan elemanın kendi seviyesi (notta ucun yanında yazar)
    for p in an['peaks']:
        dt_f = p.get('dt_faz')
        if p['owner'] is not None and not p.get('bolge') and not an['dets'][p['owner']].get('elle') and (o := kutu_sahibi(an['dets'], p['x'], p['y'])) not in (None, p['owner']):
            p['owner'], p['alt'] = o, kutu_komsusu(an['dets'], o, p['x'], p['y'])   # önceki sürümün analizi: yeniden taramadan düzelir
        if p.get('sira') is not None and cizgi(an['dets'][p['sira']]['ir_sira']):
            p['sira'] = None
        sp = dict(p)
        if (u := kondansator_ucu(an, sp)) is not None:   # uç, kutunun dışında kalsa da kondansatöre yazılır; sınırı eşik tablosunda ayrı satır
            sp.update(owner=u, near=None, uc=True)
        tur = 'capacitor_ucu' if sp.get('uc') else an['dets'][sp['owner']]['cls'] if sp['owner'] is not None else \
            ROW_BASE.get(an['dets'][sp['sira']]['cls'], '_genel') if sp.get('sira') is not None else '_genel'
        alt = min(gen[0], (ESIK['siniflar'].get(tur) or ESIK['siniflar']['_genel'])['mutlak'][0])   # türün kendi sınırı genelden düşük olabilir (sıcak panoda ortam farkı küçük kalır)
        if p['tmax'] < amb + ESIK['ortam']['izle'] and p['tmax'] < alt and (dt_f is None or dt_f < ESIK['benzer']['izle']):
            continue
        if sp['owner'] is not None:
            d = an['dets'][sp['owner']]
            faz_ok = (ESIK['siniflar'].get(d['cls']) or ESIK['siniflar']['_genel']).get('faz', True)   # tek gövdeli cihazlarda (trafo, sürücü …) faz yok
            pd, kind = (d.get('dt_benzer'), 'benzerlerine göre') if d.get('dt_benzer') is not None else ((dt_f, 'faz komşularına göre') if faz_ok else (None, ''))
            sp['sev'], sp['neden'] = judge('capacitor_ucu' if sp.get('uc') else d['cls'], sp['tmax'], amb, pd, kind)
            if sp.get('uc'):
                sp['govde_sev'] = govde.setdefault(sp['owner'], d.get('sev'))
            if sp.get('uc') and SEV_ORDER[sp['sev']] < SEV_ORDER[d.get('sev')]:   # kutunun rengi ve eleman tablosu da bulguyla aynı seviyede
                d['sev'], d['neden'] = sp['sev'], sp['neden']
        elif sp.get('sira') is not None:   # sıra kutusunun içinde: sıranın temel türü
            base = ROW_BASE.get(an['dets'][sp['sira']]['cls'], '_genel')
            faz_ok = (ESIK['siniflar'].get(base) or ESIK['siniflar']['_genel']).get('faz', True)
            sp['sev'], sp['neden'] = judge(base, sp['tmax'], amb, dt_f if faz_ok else None, 'faz komşularına göre')
        else:   # hızlı taramada yalnız mutlak sıcaklık: komşu farkı eleman bilinmeden öznel kalıyor (kullanıcı kararı 14.12.2026)
            sp['sev'], sp['neden'] = judge('_genel', sp['tmax'], amb, None if hizli else dt_f, 'faz komşularına göre')
            if hizli and sp['sev'] and min(sp['x'], sp['y'], 767 - sp['x'], 575 - sp['y']) <= 25:
                # eleman bilinmiyor; arşivde kenardaki hızlı Acil'lerin ~yarısı tam taramada pano dışı (fırın, tavan) çıktı
                sp['neden'] = sp['neden'] + ['karenin kenarında: pano dışı olabilir, fotoğrafla kontrol edin']
            # seviye hiç inmez, yalnız not (kullanıcı kararı 22.12.2026): 66 çekimde tek tek bakıldı, Öncelikli olanların yarıya yakını gerçekten pano içiydi
            if sp['sev'] and (u := zarf_uzak(an, sp)) is not None:
                if sp.get('near') is None and hat(an, sp) is None:
                    if u > 40 or pano_disi(an, sp):
                        sp['disari'] = True; sp['neden'] = sp['neden'] + [DISARI_NOT]
                elif u >= DISARI_UZAK:   # aynı sütundaki elemana bağlandı ama çok uzakta (ör. U3-08006)
                    sp['neden'] = sp['neden'] + ['elemanlardan uzakta: pano dışı da olabilir, fotoğrafla kontrol edin']
        spots.append(sp)
    spots.sort(key=lambda s: (SEV_ORDER[s['sev']], -s['tmax'])); an['spots'] = spots
    if hizli:   # önce elle işaretler, sonra birleştirme: kapatılan nokta yanındaki sıcak noktayı da götürmesin
        ilk = {id(s): s['sev'] for s in spots}
        elle.karar_isle(an, SEV_ORDER); spots = an['spots'] = birlestir(spots, ilk)
        n = len(spots); L = [ilk.get(id(s)) for s in spots]; K = max(NOKTA_SINIR, sum(s in ('Acil', 'Öncelikli') for s in L)); ilk = L[:K]
    else:
        n = len(spots); K = max(NOKTA_SINIR, sum(s['sev'] in ('Acil', 'Öncelikli') for s in spots)); ilk = [s['sev'] for s in spots[:K]]
        elle.karar_isle(an, SEV_ORDER)
    # Acil ve Öncelikli hep, İzle toplam NOKTA_SINIR'a kadar; elle kapatılan yer tutmaz: sıradaki sona eklenir, öncekilerin S numarası değişmez
    bos = sum(1 for o, s in zip(ilk, spots) if o and not s['sev'])
    acik = [i for i, s in enumerate(spots[K:n], K) if s['sev'] and not s.get('elle_sev')][:bos]
    an['spots'] = [s for i, s in enumerate(spots) if i < K or i >= n or i in acik or s.get('elle_sev')]
    an['findings'] = findings(an)
    if an.get('suspect') or an.get('extrap'):   # kutunun ve noktanın rengi de bulgularla aynı kuralda (şüpheli çözüm: seviye yok; kalibrasyon dışı: Acil yok)
        for x in (*an['dets'], *an['spots']):
            if x.get('sev') and not x.get('elle_sev'):
                x['sev'] = None if an.get('suspect') else 'Öncelikli' if x['sev'] == 'Acil' else x['sev']
    return an


def measurement_rows(an):
    """Arama indeksine giden satırlar: (no, tür, eleman, tmax, dt, kritiklik, açıklama).
    Sıcaklık çözümü şüpheliyse (an['suspect']) raporda olduğu gibi kritiklik yok: elemanların kendi 'sev'i (classify ham
    sonucu) Özet/Bulgular'a Acil diye girmesin (21.12.2026: 3 çekimde 9 doğrulanmamış Acil, rapor 147 · Özet 156)."""
    fmap = {f['no']: f for f in an['findings'] if f['no']}
    rows = []
    kapali = [e for e in an.get('elle_karar') or [] if e['karar'] == 'kapat']; kmap = {e['no']: elle.karar_yazi(e) for e in kapali if e['no']}
    for k, d in enumerate(an['dets'], 1):
        if d.get('elle') and 'tmax' not in d:   # elle eklendi ama hizalama yok: tür aramasında yine çıksın
            rows.append((k, d['cls'], d['ad'], None, None, 'Normal', 'eleman elle eklendi; hizalama olmadığı için sıcaklığı okunamadı'))
        if 'tmax' in d:
            f = fmap.get(k)
            if an.get('suspect'):
                rows.append((k, d['cls'], d['ad'], d['tmax'], d.get('dt'), 'Normal', 'sıcaklık doğrulanmadı (çözüm şüpheli)'))
                continue
            t, dt = (f['tmax'], f['dt']) if f else (d['tmax'], d.get('dt'))   # listede de raporla aynı derece
            rows.append((k, d['cls'], d['ad'], t, dt, f['sev'] if f else (d.get('sev') or 'Normal'), f['aciklama'] if f else kmap.get(k) or ('eleman elle eklendi' if d.get('elle') else KENAR_NOT if gorunen_pay(an, d) < .5 else '')))
    rows += [(None, '_nokta', e['ad'], e['tmax'], e['dt'], 'Normal', elle.karar_yazi(e)) for e in kapali if not e['no']]
    for f in an['findings']:
        if not f['no']:
            rows.append((None, '_nokta', f['eleman'], f['tmax'], f['dt'], f['sev'], f['aciklama']))
    return rows


# ---------------------------------------------------------------- bulgular
KOMSU_PAY = 48   # 768 IR pikseli


def komsudan(a, k):
    """Kutudaki en yüksek sıcaklık yandaki elemandan ya da kablodan mı taşıyor: kutunun içinde/dibinde, en az o kadar sıcak ve en az o
    kadar ağır başka bir nokta zaten kendi satırında yazılıyor. (27.12.2026: 9 çekime gözle bakıldı, 8'inde böyleydi.)"""
    d = a['dets'][k]; x0, y0, x1, y1 = d['ir']
    return any(s['owner'] != k and s['sev'] and s['tmax'] >= d['tmax'] - .05 and SEV_ORDER[s['sev']] <= SEV_ORDER[d['sev']]
               and x0 - KOMSU_PAY <= s['x'] <= x1 + KOMSU_PAY and y0 - KOMSU_PAY <= s['y'] <= y1 + KOMSU_PAY for s in a['spots'])


def findings(a):
    """Rapor satırları (kısa): eleman/yer + gerekçe. Ne yapılacağı kritiklik seviyesinden okunur (rapor başındaki açıklama)."""
    out, seen = [], set()
    if a['suspect']:
        return out   # çözüm şüpheli: kritiklik verilmez (not çekim sayfasında)
    sira_basi = {}   # sıranın satırını yazan nokta: en ağırı. Elle seviye verilen nokta kendi satırını alır, ötekileri gizlemez
    for sp in a['spots']:
        if sp['sev'] and sp['owner'] is None and sp.get('sira') is not None and not sp.get('elle_sev'):
            sira_basi[sp['sira']] = min(sira_basi.get(sp['sira'], sp), sp, key=lambda s: SEV_ORDER[s['sev']])
    for i, sp in enumerate(a['spots'], 1):
        if not sp['sev']:
            continue
        if sp['owner'] is not None:
            if sp['owner'] in seen:
                continue  # aynı elemanın ikinci sıcak noktası: en kötüsü zaten yazıldı
            d = a['dets'][sp['owner']]
            if SEV_ORDER[d.get('sev')] < SEV_ORDER[sp['sev']] and (sp.get('uc') or not komsudan(a, sp['owner'])):
                continue   # gövdenin sonucu daha ağır (ucun sınırı yüksek ya da bu nokta daha serin): satırı aşağıda gövde yazar, ağır bulgu kaybolmaz
            seen.add(sp['owner'])
            txt = '; '.join(sp['neden']) + (' · sıcak bölge kutunun dışına taşıyor' if sp.get('bolge') else '')
            if sp.get('uc'):   # önce seviyeyi belirleyen uç, parantezde gövdenin kendi sıcaklığı ve seviyesi (kullanıcı isteği 25.12.2026)
                g = '' if any(k['no'] == sp['owner'] + 1 for k in a.get('elle_karar') or []) else 'Öncelikli' if a.get('extrap') and sp['govde_sev'] == 'Acil' else sp['govde_sev'] or 'Normal'
                txt = f"Bağlantı ucu (S{i}): {txt} (gövde {d['tmax']:.1f} °C{', ' + g if g else ''})"
            if d.get('elle'):
                txt += ' · eleman elle eklendi'
            if sp['alt'] is not None:
                txt += f" · komşu {a['dets'][sp['alt']]['ad']} de olabilir"
            out.append(dict(sev=sp['sev'], eleman=f"{d['ad']} #{sp['owner'] + 1}", no=sp['owner'] + 1, tmax=sp['tmax'], dt=sp['dt'], aciklama=txt))
        else:
            txt = '; '.join(sp['neden'])
            if sp.get('sira') is not None:
                if not sp.get('elle_sev') and sp is not sira_basi[sp['sira']]:
                    continue  # aynı sıranın ikinci sıcak noktası: en kötüsü zaten yazıldı
                rd = a['dets'][sp['sira']]; elem = f"S{i} · {rd['ad']} #{sp['sira'] + 1} içinde"
                n = sum(1 for o in a['spots'] if o.get('sira') == sp['sira'] and o['owner'] is None and o['sev'])
                if ek := ', '.join(([f"yaklaşık {rd['adet']} cihaz"] if rd.get('adet') else []) + ([f'{n} sıcak nokta'] if n > 1 else [])):
                    txt += ' · ' + ek   # sıra olduğu eleman adında yazıyor ("Röle sırası #17 içinde"), burada yinelenmez
            elif sp.get('near') is not None:
                nd = a['dets'][sp['near']]; elem = f"S{i} · {nd['ad']} #{sp['near'] + 1} yanı"
                txt += ' · bağlantı/kablo ucu olabilir'
                out.append(dict(sev=sp['sev'], eleman=elem, no=None, tmax=sp['tmax'], dt=sp['dt'], aciklama=txt, _hat=(sp['near'], 'yanında')))
                continue
            elif (h := hat(a, sp)) is not None:
                hd, yon = h; elem = f"S{i} · {a['dets'][hd]['ad']} #{hd + 1} {yon}"
                txt += ' · aynı hatta bağlantı/kablo olabilir'
                out.append(dict(sev=sp['sev'], eleman=elem, no=None, tmax=sp['tmax'], dt=sp['dt'], aciklama=txt, _hat=(hd, yon)))
                continue
            elif sp.get('yakin'):
                elem = f"S{i} · " + {'kabul': 'eleman tanınamadı', 'atlandi': 'sıcak bölge'}.get(a['align'], 'hizalama yok')
                txt += f" · yakınında {sp['yakin']} sıcak nokta daha"
            elif sp.get('disari'):
                elem = f"S{i} · eleman alanı dışında"
            else:
                elem = f"S{i} · " + {'kabul': 'eleman tanınamadı', 'atlandi': 'sıcak nokta'}.get(a['align'], 'hizalama yok')
            out.append(dict(sev=sp['sev'], eleman=elem, no=None, tmax=sp['tmax'], dt=sp['dt'], aciklama=txt))
    for k, d in enumerate(a['dets']):
        if k not in seen and d.get('sev'):
            out.append(dict(sev=d['sev'], eleman=f"{d['ad']} #{k + 1}", no=k + 1, tmax=d['tmax'], dt=d['dt'], aciklama='; '.join(d['neden']) + (' · eleman elle eklendi' if d.get('elle') else '')))
    for i, sp in enumerate(a['spots'], 1):   # satırı gövde yazdıysa daha sıcak olan ucun derecesi de notta görünür
        f = next((o for o in out if sp.get('uc') and sp['sev'] and o['no'] == sp['owner'] + 1), None)
        if f and sp['tmax'] > f['tmax']:
            f['aciklama'] += f" · üstteki bağlantı ucu da {sp['tmax']:.0f} °C, {sp['sev']} (S{i})"
    # bulgusu olan elemanın hattındaki (altı/üstü) sıcak kablo ayrı bulgu değil, o elemanın bulgusuna not olarak eklenir
    kablo = {}   # (satır, yön) → kablo sıcaklıkları: aynı elemanın aynı yönündeki kablolar tek notta, en sıcağıyla
    for f in [f for f in out if f.get('_hat')]:
        hd, yon = f.pop('_hat'); ana = next((o for o in out if o.get('no') == hd + 1), None)
        if ana and SEV_ORDER[f['sev']] >= SEV_ORDER[ana['sev']]:   # kablo elemandan daha kritikse ayrı kalır
            kablo.setdefault((hd, yon), (ana, []))[1].append(f['tmax'])
            out.remove(f)
    for (_, yon), (ana, t) in kablo.items():
        ana['aciklama'] += (f" · {dict(altında='altındaki', üstünde='üstündeki').get(yon, 'yanındaki')} "
                            + (f"kablo/bağlantı da {len(t)} noktada sıcak, en çok {max(t):.0f} °C" if len(t) > 1 else f"kablo/bağlantı da {t[0]:.0f} °C"))
    if a.get('extrap'):   # sıcaklık kalibrasyon aralığı dışında (doğrulanmadı): Acil verilmez
        for f in out:
            if f['sev'] == 'Acil' and 'elle verildi' not in f['aciklama']:
                f['sev'] = 'Öncelikli'; f['aciklama'] += ' · sıcaklık doğrulanmadı (kalibrasyon dışı)'
    for f in out:
        if f['no'] and gorunen_pay(a, a['dets'][f['no'] - 1]) < .5:
            f['aciklama'] += ' · ' + KENAR_NOT
    if a.get('hiza_yaklasik') or hiza_supheli(a) or any(n.startswith('Hizalama şüpheli') for n in a.get('notes') or []):   # bulgu listesinde ve Excel'de çekimin notu görünmez, uyarı satırda da dursun
        for f in out:
            f['aciklama'] += ' · ' + YER_NOT
    return sorted(out, key=lambda f: (SEV_ORDER[f['sev']], -f['tmax']))


TOPLA_FARK = 5   # °C


def satir_topla(a, F):
    """Gösterim satırları: aynı sırada yan yana duran, aynı tür ve aynı seviyedeki (Acil / Öncelikli) bulgular tek satır olur. Satırda
    bütün numaralar, en düşük ve en yüksek derece kalır; en sıcağın gerekçesi ve ötekilerin notları yazar. Sayılar ve Excel değişmez.
    Gruptaki derece farkı en çok TOPLA_FARK'tır; arada gruba girmeyen bir cihaz varsa birleşmez."""
    D = a['dets']; ir = lambda f: D[f['no'] - 1]['ir']; alan = lambda q: (q[2] - q[0]) * (q[3] - q[1])  # noqa: E731
    uygun = [f for f in F if f['no'] and f['sev'] in ('Acil', 'Öncelikli') and 'ir' in D[f['no'] - 1] and 'elle' not in f['aciklama']]
    G = []

    def yan(g, f):
        p, q = ir(g[-1]), ir(f); h = min(p[3] - p[1], q[3] - q[1]); t = [x['tmax'] for x in [*g, f]]
        if (g[-1]['sev'], D[g[-1]['no'] - 1]['cls']) != (f['sev'], D[f['no'] - 1]['cls']) or max(t) - min(t) > TOPLA_FARK \
                or abs(p[1] + p[3] - q[1] - q[3]) / 2 >= h / 2 or max(p[0], q[0]) - min(p[2], q[2]) >= min(p[2] - p[0], q[2] - q[0]):
            return False
        no = {x['no'] for x in g} | {f['no']}; x0, x1, y = (p[0] + p[2]) / 2, (q[0] + q[2]) / 2, (p[1] + p[3] + q[1] + q[3]) / 4
        return not any(k not in no and (z := d.get('ir')) and x0 < (z[0] + z[2]) / 2 < x1 and abs((z[1] + z[3]) / 2 - y) < h / 2
                       and alan(z) > .3 * min(alan(p), alan(q)) for k, d in enumerate(D, 1))
    for f in sorted(uygun, key=lambda f: ir(f)[0]):
        g = next((g for g in G if yan(g, f)), None)
        if g:
            g.append(f)
        else:
            G.append([f])
    yer = {id(max(g, key=lambda f: f['tmax'])): g for g in G if len(g) > 1}; gizli = {id(f) for g in yer.values() for f in g}; out = []
    for f in F:
        if g := yer.get(id(f)):
            g = sorted(g, key=lambda x: x['no']); notlar = {}   # not metni → numaralar: aynı not bir kez yazılır
            for x in g:
                for p in x['aciklama'].split(' · ')[1:]:
                    notlar.setdefault(p, []).append(f"#{x['no']}")
            out.append({**f, 'eleman': f"{D[f['no'] - 1]['ad']} " + ', '.join(f"#{x['no']}" for x in g), 'nolar': [x['no'] for x in g],
                        'tmin': min(x['tmax'] for x in g), 'aciklama': ' · '.join([f"yan yana {len(g)} cihaz, en sıcağı #{f['no']}: {f['aciklama'].split(' · ')[0]}",
                                                                                  *(p if p == YER_NOT else f"{', '.join(k)}: {p}" for p, k in notlar.items())])})
        elif id(f) not in gizli:
            out.append(f)
    return out


def derece_yazi(f):
    return f"{f['tmin']}–{f['tmax']} °C" if f.get('tmin', f['tmax']) != f['tmax'] else f"{f['tmax']} °C"


YAN_RX = re.compile(r'(kablo/bağlantı|bağlantı ucu) da (?:\d+ noktada sıcak, en çok )?(\d+) °C')   # arayuz.html `yanDerece` ile aynı


def yan_derece(f):
    """Satırdaki cihazdan daha sıcak kablosu / bağlantı ucu varsa derecesi ("kablo 87°"); yoksa ''. Seviye ve sayılar değişmez:
    cihazdan daha kritik kablo zaten kendi satırında durur (kullanıcı kararı 28.12.2026)."""
    t, ad = max(((int(d), k) for k, d in YAN_RX.findall(f['aciklama'])), default=(0, ''))
    return f"{'uç' if 'ucu' in ad else 'kablo'} {t}°" if t > math.floor(f['tmax'] + .5) else ''   # .5 yukarı: arayüz de (Math.round) böyle yuvarlar


def derece_html(f):
    y = yan_derece(f)
    return derece_yazi(f).replace('–', '–<br>') + (f'<br><span class="gv">{y}</span>' if y else '')


# ---------------------------------------------------------------- görseller
def _fonts():
    return ImageFont.truetype('arialbd.ttf', 20), ImageFont.truetype('arialbd.ttf', 16), ImageFont.truetype('arial.ttf', 14)


def scale_bar(th, lo, hi):
    fs = _fonts()[1]
    bar = np.linspace(255, 0, th.height).astype(np.uint8)[:, None].repeat(22, 1)
    bar = Image.fromarray(cv2.cvtColor(cv2.applyColorMap(bar, cv2.COLORMAP_INFERNO), cv2.COLOR_BGR2RGB))
    canvas = Image.new('RGB', (th.width + 80, th.height), (24, 24, 28)); canvas.paste(th, (0, 0)); canvas.paste(bar, (th.width + 8, 0))
    dc = ImageDraw.Draw(canvas)
    for frac in (0, .25, .5, .75, 1):
        y = int(frac * (th.height - 1)); dc.text((th.width + 34, max(0, min(th.height - 16, y - 8))), f"{hi - frac * (hi - lo):.0f}°", fill='white', font=fs)
    return canvas


def ekran_doymus(img):
    """Kamera ekranı görüntüsü tek renk mi? (Kamera Manuel aralıkta ve sahne aralığın dışındaysa ekran doymuş görünür;
    radyometrik veri etkilenmez, ama ekran görüntüsü bilgi taşımaz.)"""
    g = np.asarray(img.convert('L'), np.float32)
    h, w = g.shape; c = g[int(h * .2):int(h * .8), int(w * .08):int(w * .85)]
    return float(np.mean(np.abs(c - np.median(c)) < 10)) > 0.8   # 92 çekimde: doymuş ekranlar 0,86–0,87, diğerleri ≤ 0,70


def foto_netlik(vis_b):
    """Görünür fotoğrafın netliği (termal thermal_sharpness ile aynı mantık): 640×480 gride Laplace yanıtının 99. yüzdeliği /
    parlaklık aralığı (%1–%99). Karanlık ama net fotoğraf düşük çıkmaz; bulanıklık (odak, el titremesi) düşürür."""
    g = np.asarray(Image.open(io.BytesIO(vis_b)).convert('L').resize((640, 480), Image.Resampling.BOX), np.float32)
    rng = float(np.percentile(g, 99) - np.percentile(g, 1)) + 1.0
    return float(np.percentile(np.abs(cv2.Laplacian(g, cv2.CV_32F)), 99)) / rng


FOTO_BULANIK = 0.13   # görünür fotoğraf netliği (foto_netlik) bunun altındaysa bulanık notu; 16.12.2026 ayrıntı: docs/devir_notu.md
BULANIK_NOT = 'Fotoğraf bulanık; hizalama güvenilmez.'
BULANIK_NOT_KABUL = 'Fotoğraf bulanık; hizalama kabul edildi ama eleman tanıma ve konum daha az kesin.'   # hizası kabul edilmiş çekimde
YAKLASIK_NOT = ('Yaklaşık konum: fotoğraf termal kareye yalnız kamera ekranı ve kamera optiğiyle oturtuldu; elemanlara atanan '
                'sıcaklıklar yaklaşık, eleman eşleşmesini görselden kontrol edin.')
EKRAN_NOT = ('Yaklaşık konum: fotoğraf termal kareye oturmadı; elemanlar kameranın kendi ekranında bulundu ve o görüntünün üstünde '
             'gösteriliyor. Eleman sıcaklıkları yaklaşık, görselden kontrol edin.')


YER_NOT = 'yeri kesin değil'
SUPHELI_NOT = 'Hizalama şüpheli: fotoğraf termal kareye oturtuldu ama kamera ekranı bunu iyi doğrulamıyor; eleman eşleşmesini görselden kontrol edin.'


def hiza_supheli(an):
    """Kabul edilmiş ama kanıtı zayıf hizalama: kamera ekranı benzerliği düşük ve en iyi yer ikinciye yakın. 28.12.2026 göz denetimi
    (1.146 hizalı çekim, 34'ü yanlış): 37 çekimi işaretledi, 14'i gerçekten yanlıştı. Yalnız uyarı içindir, seviye değiştirmez."""
    if an.get('align') != 'kabul' or an.get('hiza_yaklasik') or an.get('hiza_fark') is None or an.get('hiza_skor') is None:
        return False
    ikinci = an.get('hiza_ikinci')   # None: ikinci en iyi yer hesaplanmamış, farkın büyük olduğu bilinmiyor
    return (an.get('onizleme_benzerlik') or 0) < .25 and (ikinci is None or an['hiza_skor'] - ikinci < .05)


def foto_notu(an, sha=None):
    """Görünür fotoğraf bulanıksa analiz notuna ekler (yerinde). Netlik eski önbellek kayıtlarında yoksa önbellekteki
    fotoğraftan (v.jpg, 880 px) hesaplanır: orijinalden %5 içinde aynı. Hızlı taramada (hizalama yok) eklenmez."""
    an['notes'] = _ri.bozuk_yenile(an['notes'])
    if hiza_supheli(an) and not any(n.startswith('Hizalama şüpheli') for n in an['notes']):
        an['notes'].append(SUPHELI_NOT)
    if an.get('align') == 'atlandi' or an.get('ekran_konum'):   # elemanlar fotoğraftan alınmadı
        return an
    if an.get('netlik') is None and sha:
        try:
            an['netlik'] = round(foto_netlik((cache_dir(sha) / 'v.jpg').read_bytes()), 4)
        except OSError:
            return an
    if an.get('netlik') is not None and an['netlik'] < FOTO_BULANIK:
        # hizası kabul edilmiş çekimde "hizalama güvenilmez" çelişir; eski önbellekteki metin yerinde değiştirilir (çift not olmaz)
        metin = BULANIK_NOT_KABUL if an.get('align') == 'kabul' else BULANIK_NOT
        eski = [i for i, x in enumerate(an['notes']) if x in (BULANIK_NOT, BULANIK_NOT_KABUL)]
        an['notes'] = [x for x in an['notes'] if x not in (BULANIK_NOT, BULANIK_NOT_KABUL)]
        an['notes'].insert(eski[0] if eski else len(an['notes']), metin)
    return an


def ekran_notu(an, notlar, ekran=True):
    """Fotoğraf yerine kamera ekranı gösterilen (ekran) ya da fotoğrafı ısıyla eşleşmeyen çekimin notları: başa nedeni tek kısa cümleyle yazılır, aynı şeyi uzun anlatan notlar çıkar
    ("yaklaşık konum" / "hizalama yok" başlıkta zaten yazar). Yalnız sıcaklığı şüpheli olduğu için ekran gösterilende kendi notu yeter."""
    if not an.get('ekran_konum') and an['align'] not in ('uyumsuz', 'belirsiz'):
        return notlar
    neden = 'bulanık' if (an.get('netlik') or 1) < FOTO_BULANIK else 'ısı görüntüsüyle eşleşmiyor'
    kalan = [n for n in notlar if n not in (EKRAN_NOT, BULANIK_NOT) and not n.startswith(('Fotoğraf termal', 'Görünür fotoğraf termal'))]
    if not ekran:
        return [f'Fotoğraf {neden}; sıcak yeri göstermeyebilir, ısı görüntüsüne bakın.'] + kalan
    return [f'Fotoğraf {neden}; bu yüzden kameranın kendi ekran görüntüsü kullanıldı.'] + kalan


def kamera_doymus(an, sha):
    """Analizde işaretlendiyse ondan; eski önbellek kayıtlarında kamera ekranı görüntüsünden."""
    if 'kamera_doymus' in an:
        return an['kamera_doymus']
    return ekran_doymus(Image.open(cache_dir(sha) / 'k.jpg'))


def ekran_mi(an, sha):
    """Raporda görünür fotoğraf yerine kamera ekranı gösterilsin mi (elemanlar ekranda bulunduysa ya da
    sıcaklık şüpheliyse; ekran doymamışsa). Hiç eşleşmeyen çekimde fotoğraf gösterilir (Ufuk'un kararı, 29.12.2026)."""
    return bool(an.get('ekran_konum')) or an['suspect'] and not kamera_doymus(an, sha)


# Hızlı taramada fotoğraf hizalanmaz; sıcak noktaların fotoğraftaki YAKLAŞIK yeri, termal karenin fotoğraftaki ortalama
# izdüşümüyle bulunur (601 güvenli hizalı çekimin ortancası, 1280×960 fotoğrafta: genişlik 850, merkez 644, 445; köşe
# hatası ortanca ≈33 px, devir notu (v)). Fotoğraf başka anda çekildiyse (tam analizde ~%8) işaret yanlış yere düşebilir.
HIZLI_IZ = (850, 644, 445)
BLUR_GUCLU = 0.012   # bulanık notu bu keskinliğin altında (0,012–0,020 arası karelerin çoğu okunur; 14.12.2026 görsel kontrol)


def ir_foto(x, y, W=1280):
    w, cx, cy = HIZLI_IZ; k = w / 768
    return ((cx - w / 2 + x * k) * W / 1280, (cy - 576 * k / 2 + y * k) * W / 1280)


def foto_ir(x, y, W=1280):
    """ir_foto'nun tersi."""
    w, cx, cy = HIZLI_IZ; k = w / 768
    return ((x * 1280 / W - cx + w / 2) / k, (y * 1280 / W - cy + 576 * k / 2) / k)


def draw_images(an, sha):
    """Rapor görselleri (sade): yalnız bulgu veren elemanlar renkli ve numaralı; diğer ölçülen elemanlar ince çerçeve, yazısız.
    Termalde yalnız elemana bağlanamayan bulgu noktaları (S1 …; hizası kabul edilen fotoğrafta da) ve bulgu veren elemanların ince çerçevesi; değerler tabloda."""
    f, fs, _ = _fonts(); cd = cache_dir(sha)
    show_thumb = ekran_mi(an, sha)
    im = Image.open(cd / ('k.jpg' if show_thumb else 'v.jpg')).convert('RGB'); dr = ImageDraw.Draw(im, 'RGBA')
    satir = {f['no'] - 1: f['sev'] for f in an['findings'] if f['no']}   # kutunun rengi tablodaki satırın seviyesi: satırı üstündeki sıcak nokta da yazmış olabilir
    flagged = set(satir) | {k for k, d in enumerate(an['dets']) if d.get('sev')} | {sp['owner'] for sp in an['spots'] if sp.get('sev') and sp['owner'] is not None}
    if not show_thumb or an.get('ekran_konum'):   # ekran_konum: kutular kamera ekranının pikselinde
        r = im.width / an['W']
        for k, d in enumerate(an['dets']):
            if d['cls'] in NO_TEMP or 'tmax' not in d or d.get('yaklasik'):   # yaklasik: hizalama yok, elle eklenenin fotoğraftaki yeri kesin değil
                continue
            b = [v * r for v in d['xyxy']]
            if k in flagged:
                sv = satir.get(k) or d.get('sev') or next(sp['sev'] for sp in an['spots'] if sp['owner'] == k and sp.get('sev'))
                col = sev_color(sv); dr.rectangle(b, outline=col, width=4)
                tag = str(k + 1); tw = dr.textlength(tag, font=f)
                dr.rectangle([b[0], b[1] - 24, b[0] + tw + 10, b[1]], fill=col); dr.text((b[0] + 5, b[1] - 23), tag, fill='white', font=f)
            else:
                dr.rectangle(b, outline=(255, 255, 255, 140), width=2)
        if an['align'] == 'atlandi' and not an['suspect']:   # hızlı tarama: yaklaşık yer, kesikli halka
            for i, sp in enumerate(an['spots'], 1):
                if not sp.get('sev'):
                    continue
                x, y = ir_foto(sp['x'], sp['y'], im.width); rr = 46 * im.width / 1280
                for a0 in range(0, 360, 30):
                    dr.arc([x - rr, y - rr, x + rr, y + rr], a0, a0 + 18, fill=sev_color(sp['sev']), width=4)
                dr.text((x + rr + 3, y - 12), f"S{i}", fill=sev_color(sp['sev']), font=f, stroke_width=3, stroke_fill='black')
    th = Image.open(cd / 't.jpg').convert('RGB'); dt = ImageDraw.Draw(th)
    A = an.get('affine') if an['align'] == 'kabul' and not show_thumb else None   # S noktası, hizası kabul edilen fotoğrafta da halkalanır
    if not an['suspect']:
        for k, d in enumerate(an['dets']):
            if 'ir' in d and k in flagged:
                dt.rectangle(d['ir'], outline='white', width=1)
                dt.text((d['ir'][0] + 3, d['ir'][1] + 2), str(k + 1), fill='white', font=fs, stroke_width=2, stroke_fill='black')
        for i, sp in enumerate(an['spots'], 1):
            if not sp.get('sev') or (sp['owner'] is not None and not sp.get('uc')):
                continue   # elemana bağlı noktalar eleman numarasıyla zaten gösteriliyor
            x, y = sp['x'], sp['y']
            dt.ellipse([x - 11, y - 11, x + 11, y + 11], outline='#00e5ff', width=3)
            dt.text((x + 13, y - 10), f"S{i}", fill='#00e5ff', font=fs, stroke_width=3, stroke_fill='black')
            if A:
                q = im.width / 1280; x, y = (x - A[1]) / A[0] * q, (y - A[3]) / A[2] * q; col = sev_color(sp['sev'])
                for w, c in ((7, 'black'), (4, col)):
                    dr.ellipse([x - 14, y - 14, x + 14, y + 14], outline=c, width=w)
                dr.text((x + 18, y - 12), f"S{i}", fill=col, font=f, stroke_width=3, stroke_fill='black')
    return im, scale_bar(th, an['lo'], an['hi']), show_thumb


def draw(an, sha, img_dir, stem):
    v, t, thumb = draw_images(an, sha)
    v.save(img_dir / f'{stem}_v.jpg', quality=72); t.save(img_dir / f'{stem}_t.jpg', quality=74)
    return thumb


def debug_images(an, sha, src_path=None):
    """İnceleme modu görselleri (her şey görünür): tüm tespitler + güven, tüm tepe noktaları, kamera ekranı,
    hizalama bindirmesi (görünür fotoğraf kenarları termalin üstünde; kabul edilmemişse aday hizalamayla)."""
    f, fs, fsm = _fonts(); cd = cache_dir(sha); out = {}
    im = Image.open(cd / ('k.jpg' if an.get('ekran_konum') else 'v.jpg')).convert('RGB'); dr = ImageDraw.Draw(im, 'RGBA'); r = im.width / an['W']
    for k, d in enumerate(an['dets'], 1):
        b = [v * r for v in d['xyxy']]; row = d['cls'] in NO_TEMP
        col = (180, 180, 180, 200) if row else ((41, 182, 246, 255) if 'tmax' in d else (255, 193, 7, 255))
        dr.rectangle(b, outline=col, width=2 if row else 3)
        tag = f"{k} {d['cls']} {d['score']:.2f}"; tw = dr.textlength(tag, font=fsm)
        dr.rectangle([b[0], b[1] - 17, b[0] + tw + 6, b[1]], fill=col); dr.text((b[0] + 3, b[1] - 16), tag, fill='black', font=fsm)
    out['v'] = im
    out['k'] = Image.open(cd / 'k.jpg').convert('RGB')
    th = Image.open(cd / 't.jpg').convert('RGB'); dt = ImageDraw.Draw(th)
    for k, d in enumerate(an['dets'], 1):
        q = d.get('ir') or d.get('ir_aday')
        if q:
            dt.rectangle(q, outline='white' if 'ir' in d else '#ffd54f', width=1)
            dt.text((q[0] + 2, q[1] + 1), str(k), fill='white', font=fsm, stroke_width=2, stroke_fill='black')
    for i, p in enumerate(an['peaks'], 1):
        dt.ellipse([p['x'] - 8, p['y'] - 8, p['x'] + 8, p['y'] + 8], outline='#00e5ff', width=2)
        dt.text((p['x'] + 10, p['y'] - 8), f"P{i} {p['tmax']:.0f}°", fill='#00e5ff', font=fsm, stroke_width=2, stroke_fill='black')
    out['t'] = scale_bar(th, an['lo'], an['hi'])
    A = None if an.get('ekran_konum') else an.get('affine') or an.get('aday_affine')
    if A and src_path:
        z = zipfile.ZipFile(src_path)
        main = max((n for n in z.namelist() if n.startswith('Images/Main/') and n.endswith('.jpg')), key=lambda n: z.getinfo(n).file_size)
        g = cv2.cvtColor(np.asarray(Image.open(io.BytesIO(z.read(main))).convert('RGB').resize((1280, 960))), cv2.COLOR_RGB2GRAY)
        e = cv2.Canny(cv2.GaussianBlur(g, (0, 0), 1.5), 40, 110)
        M = np.float32([[A[0], 0, A[1]], [0, A[2], A[3]]])
        ew = cv2.warpAffine(e, M, (768, 576)) > 0
        base = np.asarray(Image.open(cd / 't.jpg').convert('RGB')).copy()
        base[ew] = (0, 255, 120) if an.get('affine') else (255, 213, 79)
        out['o'] = Image.fromarray(base)
    return out


# ---------------------------------------------------------------- HTML
CSS = """
:root{--ink:#1b1e24;--mut:#626a77;--line:#e2e5ea;--bg:#fff;--soft:#f5f6f8;--link:#1a5fb4}
*{box-sizing:border-box}body{margin:0;font:14px/1.5 system-ui,"Segoe UI",Arial,sans-serif;color:var(--ink);background:var(--bg)}
.wrap{max-width:1100px;margin:0 auto;padding:24px max(4vw,16px)}
h1{font-size:28px;line-height:1.15;margin:0 0 4px;letter-spacing:-.01em}h2{font-size:17px;margin:26px 0 8px}
.sub,.crumb{color:var(--mut);font-size:12.5px}a{color:var(--link);text-decoration:none}
.kpis{display:flex;flex-wrap:wrap;gap:8px 28px;margin:16px 0 6px;padding:12px 0;border-block:1px solid var(--line)}
.kpi b{font-size:24px;font-variant-numeric:tabular-nums;margin-right:6px}.kpi span{color:var(--mut);font-size:12.5px}
.pill{display:inline-block;padding:0 8px;border-radius:9px;color:#fff;font-size:11.5px;font-weight:600;white-space:nowrap;line-height:18px}
.tbl{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:12.5px}
th,td{border-bottom:1px solid var(--line);padding:4px 7px;text-align:left;vertical-align:top}th{font-weight:600;color:var(--mut);font-size:11.5px}
td.k{white-space:nowrap}td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}td.z{color:#c0c4cc}
.sev{display:grid;grid-template-columns:max-content 1fr;gap:4px 12px;font-size:12.5px;margin:6px 0}
.legend{font-size:12px;color:var(--mut);margin:6px 0}.bars{display:flex;height:8px;border-radius:4px;overflow:hidden;margin:4px 0;background:var(--soft);max-width:420px}
.pano{margin-top:26px;padding-top:8px;border-top:2px solid var(--ink);break-before:page}
.page{position:relative;margin:26px 0;padding:0;break-before:page;display:flex;flex-direction:column}
.band{display:flex;justify-content:space-between;align-items:baseline;gap:12px;border-bottom:2px solid var(--ink);padding-bottom:3px;margin-bottom:6px;font-size:12px;color:var(--mut)}
.band h1.alan,.band span{font-size:12px;font-weight:600;color:var(--mut);margin:0;letter-spacing:0}
.ph h2,.ph .h2{font-size:17px;font-weight:700;margin:0;line-height:1.25}.ph{margin-bottom:6px}
.yorum{margin:5px 0 2px;padding:5px 9px;border-left:4px solid #2e7d32;background:var(--soft);font-size:12.5px;line-height:1.35}.yr{font-size:11.5px;color:var(--mut);line-height:1.3;margin-top:2px}
h1.ek{font-size:20px;margin:0 0 6px}
.shot{margin:8px 0 10px;padding-top:6px;border-top:1px solid var(--line)}.shot .hd{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap;margin-bottom:4px}
.shot h3{font-size:13.5px;margin:0}.warn{color:#b26a00;font-weight:600}.ok{color:#2e7d32}.gv{font-size:.85em;color:#666;white-space:nowrap}
.imgs{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.1fr);gap:6px}.im{height:300px;background:#111;border-radius:3px;overflow:hidden}
.im img{width:100%;height:100%;object-fit:contain;display:block}
.ozl{display:grid;grid-template-columns:max-content max-content 1fr;gap:3px 10px;margin:14px 0 8px;padding:10px 0;border-block:1px solid var(--line);font-size:13.5px;align-items:baseline}
.ozl b{font-size:19px;text-align:right;font-variant-numeric:tabular-nums}.ozl .dl{color:var(--mut)}.ozl .ad{font-weight:600}
table.gr{border:1px solid #c9ced6}table.gr th,table.gr td{border:1px solid #d5d9e0;vertical-align:middle}table.gr th{background:var(--soft);color:var(--ink)}
table.gr th.c,table.gr td.c{text-align:center;font-variant-numeric:tabular-nums;white-space:nowrap}
table.gr th.sv{color:#fff}table.gr td.z{color:#c0c4cc}
.notes{margin:3px 0}.note{color:#7a5b00;font-size:11.5px;margin-right:8px}.note::before{content:"⚠ "}
table.bt{table-layout:fixed;margin-top:4px}table.bt td{overflow:hidden}table.bt td.dis{background:#f3f4f6;color:#444}
.foot{margin-top:auto;padding-top:4px;border-top:1px solid var(--line);font-size:10.5px;color:var(--mut)}
details>summary{cursor:pointer;color:var(--mut);font-size:12.5px}
@media screen{.pdfde{display:none}}
@media (max-width:640px){.imgs{grid-template-columns:1fr}}
@page{size:A4;margin:10mm 11mm}
@media print{body{font-size:9.5pt}.wrap{padding:0;max-width:none}.noprint{display:none!important}h1{font-size:20pt}
 thead{display:table-header-group}tr{break-inside:avoid}
 .page{min-height:276mm;margin:0;break-after:page}.page.uzun .shot{break-inside:auto}
 .foot{padding-top:1px}.im{height:70mm}.shot{margin:2mm 0 3mm;break-inside:avoid}
 table.bt{font-size:8.5pt}table.bt th,table.bt td{padding:2px 5px}}
"""


# Pano sayfaları: çekimler bulgu sayısına göre yerleştirilir (sayfada en çok 2 çekim). Yükseklikler mm, PDF ölçüsünden (A4, 10 mm
# kenar, 9,5 pt): fotoğraf satırı 70 + başlık ≈ 12, bulgu tablosu başlığı 6 + satırlar (satir_yuk).
SAYFA, SAYFA_ILK = 250, 228   # kullanılabilir yükseklik: bant + pano başlığı düşülmüş; ilk sayfada değerlendirme kutusu da var


def satir_yuk(f):
    """Bulgu satırının PDF'teki yüksekliği (mm, üstten yuvarlanmış): gerekçe ya da eleman adı alt satıra kayarsa artar."""
    return 1.6 + 4.6 * max(math.ceil(len(f['aciklama'].replace('; ' + DISARI_NOT, '')) / 54), math.ceil(len(f['eleman']) / 32), (2 if 'nolar' in f else 1) + bool(yan_derece(f)))   # derece aralığı iki satırdır, kablonun derecesi bir satır daha


def gorunur_notlar(s):
    """Çekimin altında yazılan notlar. Hizalama uyarısı başlıkta zaten yazdığı için aynı şeyi söyleyen not tekrarlanmaz."""
    return [nt for nt in s.get('notes') or [] if not (s.get('align') != 'kabul' and nt.startswith(('Fotoğraf termal', 'Görünür fotoğraf termal')))]


def shot_yuk(s, fs=None):
    """Çekimin sayfada tuttuğu yer. Yalnız Acil ve Öncelikli bulgular yer ayırır; İzle kalan boşluğa yazılır (kullanıcı kararı 24.12.2026)."""
    fs = [f for f in s['satirlar'] if f['sev'] != 'İzle'] if fs is None else fs
    return 84 + 6 + sum(map(satir_yuk, fs)) + (6 if any(map(disarida, fs)) else 0) + (6 if any(f['sev'] == 'İzle' for f in s['findings']) else 0) + (1 + 5 * math.ceil(sum(len(x) + 4 for x in nt) / 115) if (nt := gorunur_notlar(s)) else 0) \
        + (7 if s.get('hiza_yaklasik') or s.get('align', 'kabul') not in ('kabul', 'atlandi') and (len(s.get('file', '')) > 12 or s['tmax'] >= 100) else 0)   # uyarı, uzun dosya adında başlığı ikinci satıra taşırır


def sigmayan_izle(grup, alan):
    """PDF sayfasında yer kalmadığı için yazılmayan İzle bulguları: çekim başına kimlik kümesi. Sayfa hiçbir zaman İzle yüzünden uzamaz;
    Acil/Öncelikli zaten taşırdıysa son sayfanın boşluğu da kullanılır. Yer, çekimlere sırayla ve en sıcaktan başlayarak verilir."""
    kalan = alan - sum(map(shot_yuk, grup))
    if -15 < kalan < 0:   # taşma kesin değil (yükseklikler üstten yuvarlanmış): İzle kendisi sayfa açmasın
        kalan = 0
    while kalan < 0:
        kalan += SAYFA
    bekle = [[f for f in s['satirlar'] if f['sev'] == 'İzle'] for s in grup]; dis = [any(disarida(f) for f in s['satirlar'] if f['sev'] != 'İzle') for s in grup]
    while any(bekle):
        yazildi = False
        for i, L in enumerate(bekle):
            if L:
                y = satir_yuk(L[0]) + (6 if disarida(L[0]) and not dis[i] else 0)
                if y <= kalan:
                    kalan -= y; dis[i] = dis[i] or disarida(L[0]); L.pop(0); yazildi = True
        if not yazildi:
            break
    for L in bekle:   # hepsi yazılınca "+ N İzle bulgusu daha" satırının yeri (6 mm) boşa çıkar
        if L and not any(map(disarida, L)) and sum(map(satir_yuk, L)) <= kalan + 6:
            kalan -= sum(map(satir_yuk, L)) - 6; L.clear()
    return [set(map(id, L)) for L in bekle]


def sayfala(ss):
    sayfalar, cur, y = [], [], 0
    for s in ss:
        alan = SAYFA_ILK if not sayfalar else SAYFA
        if cur and (len(cur) >= 2 or y + shot_yuk(s) > alan):
            sayfalar.append(cur); cur, y = [], 0
        cur.append(s); y += shot_yuk(s)
    if cur:
        sayfalar.append(cur)
    return sayfalar


def pill(s):
    return f'<span class="pill" style="background:{sev_color(s)}">{html.escape(s or "Normal")}</span>'


def _src(out, name, embed):
    if not embed:
        return 'img/' + name
    return 'data:image/jpeg;base64,' + base64.b64encode((out / 'img' / name).read_bytes()).decode()


AKSIYON = {'Acil': 'Derhal müdahale: yükü azaltın, bağlantı/temas ve sıkılığı kontrol edip onarın, sonra tekrar ölçün.',
           'Öncelikli': 'İlk planlı duruşta onarım; o zamana kadar yakından izleyin.',
           'İzle': 'Acil işlem gerekmez; bir sonraki periyodik ölçümde tekrar kontrol edin.'}


def sayilan(shots):
    """Sayılan bulgular [(çekim, bulgu)]: aynı cihazın öteki çekimdeki tekrarı (ayni_cihaz) çekim sayfasında durur, sayıya ve listeye girmez."""
    return [(s, f) for s in shots for f in s['findings'] if not f.get('tekrar')]


def tekrar_isle(shots, analizler, kok):
    """Aynı panonun peş peşe çekimlerinde aynı cihazın uyarısı bir kez sayılır; iki satıra da ötekinin adı yazılır."""
    P = defaultdict(list); S = {}
    for s, an in zip(shots, analizler):
        b = {f['no']: (f['sev'], f['tmax']) for f in s['findings'] if f['no']}
        if b and an['align'] != 'atlandi':
            S[s['sha']] = s
            P[(s['group'], s['section'], s['panel'], s['title'] or '')].append({'sha': s['sha'], 'yol': pathlib.Path(kok) / s['source'], 'tarih': s['date'], 'W': an['W'], 'H': an['H'],
                                                                               'dets': [(d['cls'], d['xyxy']) for d in an['dets']], 'bulgu': b})
    F = lambda x: next(f for f in S[x[0]]['findings'] if f['no'] == x[1])  # noqa: E731
    ad = lambda x: pathlib.Path(S[x[0]]['file']).stem; es = defaultdict(list)  # noqa: E731
    for L in P.values():
        for x, ana in (ayni_cihaz.pano_tekrar(L) if len(L) > 1 else {}).items():
            F(x)['tekrar'] = S[ana[0]]['sha']; F(x)['aciklama'] += f' · aynı cihaz, {ad(ana)} çekiminde sayıldı'; es[ana].append(ad(x))
    for ana, L in es.items():
        F(ana)['aciklama'] += f" · aynı cihaz, {', '.join(sorted(L))} çekiminde de var"
    for s, an in zip(shots, analizler):
        if any('aynı cihaz, ' in f['aciklama'] for f in s['findings']):
            s['satirlar'] = satir_topla(an, s['findings'])


def panel_summary(shots):
    """Pano bazında özet: [(grup, alan, pano, ad, çekim, {sev: sayı}, en yüksek bulgu sıcaklığı, ilk çekim çapası)] — en kötü önce."""
    panels = defaultdict(list)
    for s in shots:
        panels[(s['group'], s['section'], s['panel'], s['title'] or '')].append(s)   # aynı kodu taşıyan iki ayrı pano ayrı satır
    rows = []
    for (g, sec, pan, _), ss in panels.items():
        c = Counter(f['sev'] for _, f in sayilan(ss))
        tm = max((f['tmax'] for s in ss for f in s['findings']), default=None)
        rows.append((g, sec, pan, ss[0]['title'] or '', len(ss), c, tm, 'p' + ss[0]['stem'], ss))
    rows.sort(key=lambda r: (-r[5]['Acil'], -r[5]['Öncelikli'], -r[5]['İzle'], r[0], r[1], r[2]))
    return rows


PANO_ICI_SICAK = 40   # IEC 61439-1: pano çevresi havası en çok +40 °C (24 saat ort. ≤ 35 °C); pano içi bunu aşıyorsa soğutma sorgulanır
YORUM_BASI = {'Acil': 'Acil müdahale gerekli', 'Öncelikli': 'Planlı duruşta onarılmalı', 'İzle': 'Genel durum iyi, hafif ısınma izlenmeli'}


def pano_yorum(ss):
    """Pano başına tek cümlelik genel değerlendirme: (seviye | None, cümle). Eleman tanımaya bağlı değildir; çekimlerin
    bulgularını ve pano içi sıcaklığı özetler. Yeni uyarı üretmez — seviye, bulguların en kötüsüdür; pano içi sıcaklık
    cümlesi bilgi amaçlıdır."""
    ok = [s for s in ss if not s.get('suspect')]
    if not ok:
        return None, 'Sıcaklık doğrulanamadı; kamera ekran görüntüsüne bakılmalı.'
    amb = max(s.get('amb', s['med']) for s in ok); tmax = max(s['tmax'] for s in ok)
    ek = f' Pano içi sıcak (≈{amb:.0f} °C, normal en çok {PANO_ICI_SICAK} °C): havalandırma/fan kontrol edilmeli.' if amb >= PANO_ICI_SICAK else ''
    fs = [f for _, f in sayilan(ok)]
    if not fs and len(ok) < len(ss):
        return None, f'{len(ss) - len(ok)} çekimin sıcaklığı doğrulanamadı; kamera ekran görüntüsüne bakılmalı. Öbür çekimlerde eşik üstü ısınma yok (en sıcak nokta {tmax:.0f} °C).' + ek
    if not fs:
        return None, f'Normal: eşik üstü ısınma yok (en sıcak nokta {tmax:.0f} °C, pano içi ≈{amb:.0f} °C).' + ek
    f0 = min(fs, key=lambda f: (SEV_ORDER[f['sev']], disarida(f), -f['tmax']))
    if disarida(f0):
        return f0['sev'], (f"{f0['sev']}: tanınan elemanların dışında bir sıcak nokta ({f0['tmax']:.0f} °C); pano dışı olabilir, fotoğrafla kontrol edilmeli."
                           + (f' Toplam {len(fs)} bulgu.' if len(fs) > 1 else '') + ek)
    yer = f0['eleman'].split(' · ', 1)[-1] if f0['eleman'].startswith('S') and ' · ' in f0['eleman'] else f0['eleman']
    if yer in ('eleman tanınamadı', 'hizalama yok', 'sıcak nokta'):
        yer = 'bir sıcak nokta'
    neden = re.sub(r' \(gövde [^)]*\)', '', f0['aciklama']).split(' · ')[0].split('; ')[0].replace('Bağlantı ucu', 'bağlantı ucu')
    n = len(fs)
    return f0['sev'], (f"{YORUM_BASI[f0['sev']]}: {yer}, {neden}." + (f' Toplam {n} bulgu.' if n > 1 else '') + ek)


def gerekce_html(t):
    """Gerekçe metni; gövdenin kendi derecesi küçük yazılır (seviyeyi bağlantı ucu belirledi)."""
    return re.sub(r'\(gövde [^)]*\)', r'<span class="gv">\g<0></span>', html.escape(t))


def render_html(out, shots, meta, embed=True):
    """Rapor: 1. sayfa özet (acil bulgular + pano tablosu, bağlantılı), sonra pano sayfaları, en sonda ölçütler."""
    e = html.escape
    allf = sayilan(shots)
    cnt = Counter(f['sev'] for _, f in allf)
    prow = panel_summary(shots)
    yorum = {r[7]: pano_yorum(r[8]) for r in prow}
    al = Counter(s['align'] for s in shots); tot = max(1, len(shots))
    hizli = al['atlandi'] == len(shots) and shots
    nv = sum(1 for s in shots if not s.get('verified', True))
    gs = sorted({x['group'] for x in shots}); als = sorted({(x['group'], x['section']) for x in shots})
    if len(gs) == 1 and len(als) == 1:
        baslik = f"{gs[0]} › {alan_adi(kod_okunur(als[0][1]))}" if als[0][1] and als[0][1] != '—' else gs[0]
    elif len(gs) == 1:
        baslik = f"{gs[0]} › {len(als)} alan"
    else:
        baslik = ', '.join(gs) if len(gs) <= 3 else f'{len(gs)} grup'
    alt = ' · '.join(alan_adi(kod_okunur(a)) for _, a in als) if len(gs) == 1 and len(als) > 1 else ''
    tur = 'Termal pano raporu' + (' — hızlı tarama' if hizli else '') + (f" · part {meta['parca']}" if meta.get('parca') else '')
    # panoların en ağır durumuna göre sayım (özet listesi): hangi pano hangi durumda, tablo aşağıda
    pdur = Counter(next((k for k in ('Acil', 'Öncelikli', 'İzle') if r[5][k]), 'Doğrulanamadı' if any(x.get('suspect') for x in r[8]) else 'Normal') for r in prow)
    # her satır kendi başına okunur: "6 panoda acil bulgu var · bu panolarda toplam 23 acil bulgu" (bir pano birden çok satırda olabilir)
    sat = [(len(prow), 'pano incelendi', f'toplam {len(shots)} çekim', None)]
    for k, ad in (('Acil', 'acil'), ('Öncelikli', 'öncelikli'), ('İzle', 'izlenecek')):
        pk = sum(1 for r in prow if r[5][k])
        if pk:
            sat.append((pk, f'panoda {ad} bulgu var', f'bu panolarda toplam {cnt[k]} {ad} bulgu', k))
    sat.append((pdur['Normal'], 'pano normal', 'eşik üstü ısınma yok', 'Normal'))
    if pdur['Doğrulanamadı']:
        sat.append((pdur['Doğrulanamadı'], 'panoda sıcaklık doğrulanamadı', 'kamera ekran görüntüsüne bakılmalı', None))
    h = [f'<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
         f'<title>{e(meta.get("dosya_adi") or "Termal pano raporu")}</title><style>{CSS}</style></head><body><div class="wrap" id="ozet">',
         f'<div class="crumb">{e(tur)}</div><h1>{e(baslik)}</h1>' + (f'<div class="sub">{e(alt)}</div>' if alt else ''),
         f'<div class="sub">{e(meta["tarih_araligi"])} · üretim {e(meta["uretim"])} · model {e(meta["model"])}</div>' + (f'<div class="sub"><b>{e(girmeyen_yaz(meta["girmeyen"]))}</b></div>' if meta.get('girmeyen') else ''),
         '<div class="ozl">' + ''.join(
             f'<b' + (f' style="color:{sev_color(k)}"' if k in ('Acil', 'Öncelikli') else ' style="color:#2e7d32"' if k == 'Normal' else '') + f'>{v}</b>'
             f'<span class="ad">{e(t)}</span><span class="dl">{e(d)}</span>' for v, t, d, k in sat) + '</div>']
    acil = sorted([(s, f) for s, f in allf if f['sev'] == 'Acil'], key=lambda t: -t[1]['tmax'])
    # aynı çekimde elemana bağlanamayan acil noktalar özette tek satır (ör. "S1–S4 · 4 sıcak nokta (eleman tanınamadı)")
    _tani = lambda f: f['no'] is None and ' · ' in f['eleman'] and f['eleman'].split(' · ', 1)[1] in ('eleman tanınamadı', 'sıcak nokta', 'sıcak bölge', 'hizalama yok')  # noqa: E731
    grp = {}
    for s, f in acil:
        if _tani(f):
            grp.setdefault(id(s), []).append(f)
    tek = {}   # aynı çekimin acil bulguları özette tek satır (elemana bağlananlar da)
    yeni = []
    for s, f in acil:
        g = grp.get(id(s)) if _tani(f) else None
        if g and len(g) > 1:
            if f is not g[0]:
                continue
            ad = f['eleman'].split(' · ', 1)[1]; nolar = [x['eleman'].split(' · ')[0] for x in g]
            f = dict(f, eleman=f"{min(nolar, key=lambda t: int(t[1:]))}–{max(nolar, key=lambda t: int(t[1:]))} · {len(g)} sıcak nokta ({ad})",
                     aciklama=f"{min(x['tmax'] for x in g):.0f}–{f['tmax']:.0f} °C; " + f['aciklama'].split('; ')[-1])
        yeni.append((s, f))
    for s, f in yeni:
        tek.setdefault(id(s), (s, []))[1].append(f)
    acil = []
    for s, fs in tek.values():
        if len(fs) == 1:
            acil.append((s, fs[0])); continue
        yerler = {}   # 'S1 · Sürücü #1 yanı' + 'S2 · Sürücü #1 yanı' → 'S1, S2 · Sürücü #1 yanı'
        for x in fs:
            no, _, yer = x['eleman'].partition(' · ') if x['eleman'][:1] == 'S' and ' · ' in x['eleman'] else ('', '', x['eleman'])
            yerler.setdefault(yer, []).append(no)
        adlar = [(', '.join(n for n in ns if n) + ' · ' if any(ns) else '') + y for y, ns in yerler.items()]
        acil.append((s, dict(fs[0], eleman=' · '.join(adlar) if len(adlar) <= 3 else f"{' · '.join(adlar[:3])} +{len(adlar) - 3}",
                             tmax=max(x['tmax'] for x in fs), dt=max(x['dt'] for x in fs),
                             aciklama=f"{len(fs)} acil bulgu; " + fs[0]['aciklama'])))
    acil.sort(key=lambda t: -t[1]['tmax'])
    if acil:
        h.append(f'<h2>Acil bulgular ({len(acil)} çekim)</h2><div class="tbl"><table class="gr"><tr><th>Pano</th><th>Çekim</th><th>Eleman / yer</th><th class="c">Tmax</th><th class="c">ΔT ortam</th><th>Gerekçe</th></tr>')
        for s, f in acil[:15]:
            h.append(f'<tr><td><a href="#{s["anchor"]}"><b>{e(kod_okunur(s["panel"]))}</b></a><br><span class="sub">{e(s["title"] or "")}</span></td><td>{e(s["file"])}</td>'
                     f'<td>{e(f["eleman"])}</td><td class="c">{f["tmax"]} °C</td><td class="c">{f["dt"]:+}</td><td>{gerekce_html(f["aciklama"])}</td></tr>')
        h.append('</table></div>' + (f'<p class="sub">… ve {len(acil) - 15} çekimde daha acil bulgu (pano sayfalarında{" ve Excel'de" if EXCEL else ""}).</p>' if len(acil) > 15 else ''))
    tek_alan = len({(r[0], r[1]) for r in prow}) == 1   # tek alanlı raporda alan sütunu gereksiz (başlıkta yazıyor)
    def sv(k, v):
        return (f'<td class="c" style="background:{sev_color(k)}22;color:{sev_color(k) if k != "İzle" else "#8a6100"};font-weight:700">{v}</td>'
                if v else '<td class="c z">·</td>')
    h.append(f'<h2>Panolar ({len(prow)})</h2><div class="tbl"><table class="gr"><tr><th>Pano</th><th>Ad / değerlendirme</th>' + ('' if tek_alan else '<th>Alan</th>')
             + '<th class="c">Durum</th><th class="c">Çekim</th>'
             + ''.join(f'<th class="c sv" style="background:{sev_color(k)}">{k}</th>' for k in ('Acil', 'Öncelikli', 'İzle')) + '</tr>')
    for g, sec, pan, ad, n, c, tm, anc, ss in prow:
        ws = next((k for k in ('Acil', 'Öncelikli', 'İzle') if c[k]), None)
        dr = pill(ws) if ws else ('<span class="pill" style="background:#757575">Doğrulanamadı</span>' if any(x.get('suspect') for x in ss)
                                  else '<span class="pill" style="background:#2e7d32">Normal</span>')
        h.append(f'<tr><td class="k"><a href="#{anc}"><b>{e(kod_okunur(pan))}</b></a></td><td>{e(ad)}<div class="yr">{e(yorum[anc][1])}</div></td>'
                 + ('' if tek_alan else f'<td class="sub">{e(alan_adi(sec))}</td>') + f'<td class="c">{dr}</td><td class="c">{n}</td>'
                 f'{sv("Acil", c["Acil"])}{sv("Öncelikli", c["Öncelikli"])}{sv("İzle", c["İzle"])}</tr>')
    h.append('</table></div>')
    bars = ''.join(f'<div style="width:{al[x] / tot * 100:.1f}%;background:{c}"></div>'
                   for x, c in (('kabul', '#2e7d32'), ('belirsiz', '#f9a825'), ('uyumsuz', '#9e9e9e')))
    if hizli:
        h.append('<p class="legend"><b>Hızlı tarama:</b> eleman tanıma ve fotoğraf–termal hizalaması yapılmadı. Termal karedeki sıcak noktalar '
                 '(S1, S2 …) genel sıcaklık kuralı ve faz komşularıyla karşılaştırma ile değerlendirildi; fotoğraftaki kesikli halka noktanın '
                 '<b>yaklaşık</b> yeridir (fotoğraf başka anda çekildiyse kayabilir). Eleman bazında ayrıntı için tam rapor üretin.'
                 + (f' {nv} çekimde sıcaklık doğrulanamadı.' if nv else '') + (' Ayrıntılı ve süzülebilir liste Excel dosyasındadır.' if EXCEL else '') + '</p>')
    else:
      h.append(f'<p class="legend"><b>Görseller:</b> renkli çerçeve + numara = bulgu veren eleman; ince beyaz çerçeve = ölçülüp normal bulunan eleman; '
             f'S1, S2 … = elemana bağlanamayan sıcak nokta.{" Ayrıntılı ve süzülebilir liste Excel dosyasındadır." if EXCEL else ""}</p>'
             f'<div style="break-inside:avoid"><p class="legend"><b>Veri kalitesi:</b> fotoğraf–termal hizalaması {al["kabul"]} çekimde güvenli, {al["belirsiz"]} belirsiz, '
             f'{al["uyumsuz"]} uyumsuz (bunlarda elemana sıcaklık yazılmaz, genel sıcaklık kuralı uygulanır)'
             + (f'; {nv} çekimde sıcaklık doğrulanamadı' if nv else '') + f'.</p><div class="bars">{bars}</div></div>')
    if allf:   # yalnız HTML'de: tüm bulgular, katlanır
        h.append(f'<details class="noprint" style="margin-top:14px"><summary>Tüm bulgular listesi ({len(allf)})</summary><div class="tbl"><table>'
                 '<tr><th>Kritiklik</th><th>Pano</th><th>Çekim</th><th>Eleman / yer</th><th>Tmax</th><th>Gerekçe</th></tr>')
        for s, f in sorted(allf, key=lambda t: (SEV_ORDER[t[1]['sev']], -t[1]['tmax'])):
            h.append(f'<tr><td>{pill(f["sev"])}</td><td><a href="#{s["anchor"]}">{e(s["panel"])}</a></td><td>{e(s["file"])}</td>'
                     f'<td>{e(f["eleman"])}</td><td class="n">{derece_html(f)}</td><td>{gerekce_html(f["aciklama"])}</td></tr>')
        h.append('</table></div></details>')
    # Pano sayfaları: sabit A4 sayfalar, sayfa başına en fazla 2 çekim; her sayfanın üst bandı konum + pano künyesi taşır
    # (sayfa tek başına okunabilsin). PDF kenar çubuğu (yer imleri) başlıklardan: h1 özet / alan / ek, h2 pano, h3 çekim.
    son_alan = None
    for g, sec, pan, ad, n, c, tm, anc, ss in sorted(prow, key=lambda r: (r[0], r[1], -r[5]['Acil'], -r[5]['Öncelikli'], -r[5]['İzle'], r[2])):
        ws = next((k for k in ('Acil', 'Öncelikli', 'İzle') if c[k]), None)
        cs = ' · '.join(f"{c[k]} {k.replace('İ', 'i').lower()}" for k in ('Acil', 'Öncelikli', 'İzle') if c[k]) or 'bulgu yok'
        ss = sorted(ss, key=lambda s: (min((SEV_ORDER[f['sev']] for f in s['findings']), default=3), s['date']))
        sayfalar = sayfala(ss)
        for pi, grup in enumerate(sayfalar):
            yeni_alan = (g, sec) != son_alan; son_alan = (g, sec)
            yer = f'{e(g)} › {e(alan_adi(sec))}'
            ptitle = f'{e(pan)}{" · " + e(ad) if ad else ""}{" " + pill(ws) if ws else ""}'
            psub = f'{n} çekim · {cs}' + (f' · sayfa {pi + 1}/{len(sayfalar)}' if len(sayfalar) > 1 else '')
            sayfa_alan = SAYFA_ILK if pi == 0 else SAYFA
            uzun = sum(map(shot_yuk, grup)) > sayfa_alan   # tek çekimin Acil/Öncelikli bulguları sayfaya sığmıyor: sonraki sayfaya akar
            h.append(f'<section class="page{" uzun" if uzun else ""}"{f" id={chr(34)}{anc}{chr(34)}" if pi == 0 else ""}>'
                     f'<div class="band">{f"<h1 class={chr(34)}alan{chr(34)}>{yer}</h1>" if yeni_alan else f"<span>{yer}</span>"}'
                     f'<a href="#ozet">↑ özet</a></div>'
                     f'<div class="ph">{f"<h2>{ptitle}</h2>" if pi == 0 else f"<div class={chr(34)}h2{chr(34)}>{ptitle}</div>"}'
                     f'<div class="sub">{"" if ad else "Pano adı listede eşleşmedi · "}{psub}</div>'
                     + (f'<div class="yorum"{f" style={chr(34)}border-color:{sev_color(yorum[anc][0])}{chr(34)}" if yorum[anc][0] else ""}><b>Değerlendirme:</b> {e(yorum[anc][1])}</div>' if pi == 0 else '')
                     + '</div>')
            for s, gizli in zip(grup, sigmayan_izle(grup, sayfa_alan)):
                sw = min((f['sev'] for f in s['findings']), key=lambda x: SEV_ORDER[x], default=None)
                hz = (' · <b class="warn">yaklaşık konum: eleman sıcaklıkları yaklaşık</b>' if s.get('hiza_yaklasik') else
                      '' if s['align'] in ('kabul', 'atlandi') else ' · <b class="warn">elemanlar eşleştirilemedi</b>')
                h.append(f'<div class="shot" id="{s["anchor"]}"><div class="hd"><h3>{e(s["file"])}{" " + pill(sw) if sw else ""}</h3>'
                         f'<span class="sub">{e(s["date"][:16])} · ortam ≈{s.get("amb", s["med"])} °C · en sıcak {s["tmax"]} °C{hz}</span></div>'
                         f'<div class="imgs"><div class="im"><img src="{_src(out, s["stem"] + "_v.jpg", embed)}" alt="{"kamera ekranı" if s.get("ekran") else "görünür fotoğraf"}"></div>'
                         f'<div class="im"><img src="{_src(out, s["stem"] + "_t.jpg", embed)}" alt="termal"></div></div>')
                notlar = gorunur_notlar(s)
                if notlar:
                    h.append('<div class="notes">' + ' '.join(f'<span class="note">{e(nt)}</span>' for nt in notlar) + '</div>')
                fs = s['satirlar']
                if fs:
                    h.append('<table class="bt"><colgroup><col style="width:22mm"><col style="width:52mm"><col style="width:17mm"><col style="width:17mm"><col></colgroup>'
                             '<tr><th>Kritiklik</th><th>Eleman / yer</th><th class="n">Tmax</th><th class="n">ΔT ortam</th><th>Gerekçe</th></tr>')
                    dis = [f for f in fs if disarida(f)]; npr = ' class="noprint"'
                    for f in [f for f in fs if not disarida(f)] + dis:   # bütün bulgular (15.12.2026'ya dek 5 / 12'de kesiliyordu; kalanlar yalnız Excel'deydi)
                        if dis and f is dis[0]:
                            h.append(f'<tr{npr if all(id(x) in gizli for x in dis) else ""}><td colspan="5" class="dis"><b>Eleman alanı dışında</b> · ' + e(DISARI_NOT.split(': ', 1)[1]) + '</td></tr>')
                        h.append(f'<tr{npr if id(f) in gizli else ""}><td>{pill(f["sev"])}</td><td>{e(f["eleman"])}</td><td class="n">{derece_html(f)}</td>'
                                 f'<td class="n">{f["dt"]:+}</td><td>{gerekce_html(f["aciklama"].replace("; " + DISARI_NOT, ""))}</td></tr>')   # not, ara başlıkta yazıyor
                    h.append('</table>')
                    if gizli:
                        h.append(f'<div class="sub pdfde">+ {len(gizli)} İzle bulgusu daha (daha az kritik): programda{" ve raporun Excel dosyasında" if EXCEL else ""}.</div>')
                else:
                    h.append('<div class="sub ok">Eşik üstü bulgu yok.</div>')
                el = [(i, d) for i, d in enumerate(s['dets'], 1) if 'tmax' in d]
                if el:
                    h.append('<details class="noprint"><summary>Tüm eleman ölçümleri (%d)</summary><div class="tbl"><table><tr><th>No</th><th>Eleman</th>'
                             '<th>Tmax</th><th>ΔT ortam</th><th>ΔT benzer</th><th>Güven</th></tr>' % len(el))
                    for i, d in el:
                        h.append(f'<tr><td>{i}</td><td>{e(d["ad"])}</td><td class="n">{d["tmax"]}</td><td class="n">{d["dt"]:+}</td>'
                                 f'<td class="n">{"" if d.get("dt_benzer") is None else format(d["dt_benzer"], "+")}</td><td class="n">{d["score"]}</td></tr>')
                    h.append('</table></div></details>')
                h.append('</div>')
            h.append(f'<div class="foot">{e(meta.get("dosya_adi", ""))}</div></section>')
    h.append('<section class="pano" id="ek">' + method_html() + '</section>')
    h.append('</div></body></html>')
    (out / f'{meta["dosya_adi"]}.html').write_text(''.join(h), encoding='utf-8')


def method_html():
    e = html.escape; o = ESIK['ortam']; b = ESIK['benzer']
    rows = ''.join(f'<tr><td>{e(ESIK_AD.get(k, "Eleman bulunamadı (genel kural)" if k == "_genel" else k))}</td>'
                   f'<td class="n">{v["mutlak"][0]}</td><td class="n">{v["mutlak"][1]}</td><td class="n">{v["mutlak"][2]}</td>'
                   f'<td>{"evet" if v["ortam"] else "hayır"}</td><td>{e(v.get("not", ""))}</td><td>{e(v["kaynak"])}</td></tr>'
                   for k, v in ESIK['siniflar'].items())
    src = ''.join(f'<li><b>{e(k)}</b>: {e(v)}</li>' for k, v in ESIK['_kaynaklar'].items())
    return ('<h1 class="ek">Ek: kritiklik ölçütleri ve yöntem</h1><p class="sub">Her bulgunun seviyesi üç ölçütün en kötüsüdür; gerekçe bulgu satırında yazılıdır. '
            '<b>Eşikler taslaktır</b>, bakım ekibi onayına kadar değiştirilebilir (config/esik_tablosu.json).</p><ol class="sub">'
            f'<li><b>Mutlak sıcaklık</b>, cihaz türüne göre (tablo). Eleman bulunamadığında genel satır kullanılır. '
            f'Sıcaklık türün İzle sınırının altındaysa aşağıdaki iki fark ölçütü <b>bir seviye düşürülür</b> (sınırın altında ortam farkı ancak +{min(o.get("alt_izle", o["oncelikli"]), o["oncelikli"])} °C\'den itibaren İzle verir).</li>'
            f'<li><b>Pano içi ortama fark</b> (NETA ortam sütunundan uyarlandı): +{o["izle"]} İzle, +{o["oncelikli"]} Öncelikli, +{o["acil"]} °C Acil. '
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


def girmeyen_yaz(L):
    """Rapora giremeyen çekimler (bozuk ya da okunamayan dosya) raporun kendisinde de yazsın."""
    return f"Rapora girmeyen {len(L)} çekim: {', '.join(L[:10])}" + (f' ve {len(L) - 10} çekim daha' if len(L) > 10 else '') if L else ''


def render_xlsx(out, shots, base, girmeyen=()):
    """Excel: Özet (pano tablosu) · Bulgular (süzülebilir; her satırdan görsele bağlantı) · Görseller (çekim başına fotoğraf + termal)
    · Çekimler · Eşik tablosu."""
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image as XImage
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.hyperlink import Hyperlink

    def git(cell, row):   # çalışma kitabı içi bağlantı (Görseller sayfasındaki çekim bloğu)
        cell.hyperlink = Hyperlink(ref=cell.coordinate, location=f"'Görseller'!A{row}", display=str(cell.value))
    bold = Font(bold=True); link = Font(color='1A5FB4', underline='single'); top = Alignment(vertical='top', wrap_text=True)
    wb = Workbook(); wo = wb.active; wo.title = 'Özet'
    wf = wb.create_sheet('Bulgular'); wg = wb.create_sheet('Görseller'); wc = wb.create_sheet('Çekimler'); we = wb.create_sheet('Eşik tablosu')
    hz = lambda s: 'yaklaşık konum' if s.get('hiza_yaklasik') else {   # Excel'de iç kod yerine okunur metin
        'atlandi': 'yapılmadı (hızlı tarama)', 'kabul': 'uyumlu', 'belirsiz': 'belirsiz', 'uyumsuz': 'uyumsuz'}.get(s['align'], s['align'])
    # Görseller: çekim başına bir blok (bilgi | fotoğraf | termal); diğer sayfalar buraya bağlanır
    wg.append(['Çekim', 'Fotoğraf', 'Termal (°C)']); grow = {}
    wg.column_dimensions['A'].width = 46; wg.column_dimensions['B'].width = 50; wg.column_dimensions['C'].width = 56
    for s in shots:
        r = wg.max_row + 1; grow[s['stem']] = r
        lines = [f"{s['panel']} · {s['title'] or ''}", f"{s['group']} › {s['section']}", f"{s['file']} · {s['date'][:16]}",
                 f"ortam ≈{s.get('amb', s['med'])} °C · en sıcak {s['tmax']} °C · hizalama {hz(s)}", '']
        lines += [f"{f['sev']}: {f['eleman']} {f['tmax']} °C — {f['aciklama']}" for f in s['findings']] or ['Bulgu yok']
        wg.cell(r, 1, '\n'.join(lines)).alignment = top
        for col, suf, wpx in (('B', '_v.jpg', 340), ('C', '_t.jpg', 380)):
            im = Image.open(out / 'img' / (s['stem'] + suf)); bio = io.BytesIO()
            im.resize((wpx, round(wpx * im.height / im.width))).save(bio, 'JPEG', quality=75); bio.seek(0)
            xi = XImage(bio); xi.anchor = f'{col}{r}'; wg.add_image(xi)
        wg.row_dimensions[r].height = 215
    # Bulgular
    hdr = ['Kritiklik', 'Pano', 'Pano adı', 'Grup', 'Alan', 'Dosya', 'Tarih', 'Eleman / yer', 'Tmax °C', 'ΔT ortam °C', 'Gerekçe', 'Görsel']
    wf.append(hdr)
    for s in shots:
        for f in sorted((f for _, f in sayilan([s])), key=lambda f: SEV_ORDER[f['sev']]):
            wf.append([f['sev'], s['panel'], s['title'], s['group'], s['section'], s['file'], s['date'][:16], f['eleman'], f['tmax'], f['dt'], f['aciklama'], 'görsel →'])
            r = wf.max_row
            wf.cell(r, 1).fill = PatternFill('solid', fgColor=sev_color(f['sev'])[1:]); wf.cell(r, 1).font = Font(bold=True, color='FFFFFF')
            c = wf.cell(r, 12); git(c, grow[s['stem']]); c.font = link
    # Özet
    wo.append(['Termal pano raporu']); wo['A1'].font = Font(bold=True, size=14)
    wo.append([' · '.join([f'{len(shots)} çekim'] + [f'{k}: {v}' for k, v in Counter(f['sev'] for _, f in sayilan(shots)).most_common()])])   # bulgusuzda sonda ayraç kalmasın
    if girmeyen:
        wo.append([girmeyen_yaz(girmeyen)])
    wo.append([]); wo.append(['Pano', 'Pano adı', 'Grup', 'Alan', 'Çekim', 'Acil', 'Öncelikli', 'İzle', 'Durum', 'Görseller', 'Değerlendirme'])
    for g, sec, pan, ad, n, c, tm, anc, ss in panel_summary(shots):
        ws = next((k for k in ('Acil', 'Öncelikli', 'İzle') if c[k]), 'Doğrulanamadı' if any(x.get('suspect') for x in ss) else 'Normal')
        wo.append([pan, ad, g, sec, n, c['Acil'] or None, c['Öncelikli'] or None, c['İzle'] or None, ws, 'görsel →', pano_yorum(ss)[1]])
        dc = wo.cell(wo.max_row, 9); dc.fill = PatternFill('solid', fgColor=(sev_color(ws) if ws in SEV_ORDER else '#757575' if ws == 'Doğrulanamadı' else '#2e7d32')[1:]); dc.font = Font(bold=True, color='FFFFFF')
        x = wo.cell(wo.max_row, 10); git(x, grow[ss[0]['stem']]); x.font = link
    wo.append([]); wo.append(['Kritiklik ne demek?'])
    wo.cell(wo.max_row, 1).font = bold
    for k, v in AKSIYON.items():
        wo.append([k, v]); wo.cell(wo.max_row, 1).fill = PatternFill('solid', fgColor=sev_color(k)[1:]); wo.cell(wo.max_row, 1).font = Font(bold=True, color='FFFFFF')
    # Çekimler
    wc.append(['Grup', 'Alan', 'Pano', 'Pano adı', 'Dosya', 'Tarih', 'Tmin', 'Tmax', 'Ortam', 'Hizalama', 'Eleman sayısı',
               'Sıcaklığı okunan', 'Bulgu sayısı', 'En yüksek kritiklik', 'Notlar', 'Kaynak', 'Görsel'])
    for s in shots:
        worst = min((f['sev'] for f in s['findings']), key=lambda x: SEV_ORDER[x], default=None)
        wc.append([s['group'], s['section'], s['panel'], s['title'], s['file'], s['date'][:16], s['tmin'], s['tmax'], s.get('amb'), hz(s),
                   len([d for d in s['dets'] if d['cls'] not in NO_TEMP]), sum(1 for d in s['dets'] if 'tmax' in d),
                   len(s['findings']), worst or ('Doğrulanamadı' if s.get('suspect') else 'Normal'), ' | '.join(s['notes']), s['source'], 'görsel →'])
        x = wc.cell(wc.max_row, 17); git(x, grow[s['stem']]); x.font = link
    for sh, hr in ((wf, 1), (wc, 1), (wo, 5 if girmeyen else 4)):   # okunamayan çekim yazısı başlığı bir satır iter
        for c in sh[hr]:
            c.font = bold
        sh.freeze_panes = f'A{hr + 1}'
        if sh is not wo:
            sh.auto_filter.ref = sh.dimensions
        for i, col in enumerate(sh.iter_cols(min_row=hr), 1):
            sh.column_dimensions[get_column_letter(i)].width = min(60, max(9, max(len(str(c.value or '')) for c in col[:300]) + 2))
    wo.column_dimensions['A'].width = 16
    # Eşik tablosu
    we.append(['Eleman türü', 'İzle ≥ °C', 'Öncelikli ≥ °C', 'Acil ≥ °C', 'Ortam farkı kullanılır', 'Not', 'Kaynak'])
    for k, v in ESIK['siniflar'].items():
        we.append([ESIK_AD.get(k, 'Genel (eleman yok)' if k == '_genel' else k), *v['mutlak'], 'evet' if v['ortam'] else 'hayır', v.get('not', ''), v['kaynak']])
    we.append([]); we.append(['Ortam farkı (NETA)', ESIK['ortam']['izle'], ESIK['ortam']['oncelikli'], ESIK['ortam']['acil']])
    we.append(['Benzer eleman / faz farkı', ESIK['benzer']['izle'], ESIK['benzer']['oncelikli'], ESIK['benzer']['acil']])
    for k, v in ESIK['_kaynaklar'].items():
        we.append([k, v])
    for c in we[1]:
        c.font = bold
    wb.save(out / f'{base}.xlsx')


# ---------------------------------------------------------------- ana akış
def gecici_hata(ex):
    """Çekim o an okunamadı (dosya açık, ağ koptu, bellek yetmedi, ekran kartı hata verdi) mı, yoksa dosyanın kendisi mi bozuk? İlkinde rapor eksiktir,
    güncel sayılmaz ve sonraki üretim yeniden dener; ikincisinde yeniden denemek sonucu değiştirmez."""
    return isinstance(ex, MemoryError) or isinstance(ex, OSError) and ex.errno is not None or any(x in str(ex).lower() for x in ('memory', 'cuda', 'cudnn', 'new thread'))


def bozuk_neden(yol):
    """Rapora giremeyen dosyanın nesi eksik, sade sözle; anlaşılamıyorsa boş."""
    try:
        if not os.path.getsize(yol):
            return 'dosya boş, 0 bayt'
        with zipfile.ZipFile(yol) as z:
            ad = z.namelist()
            if not any(n.startswith('Images/Main/') and n.endswith('.jpg') for n in ad):
                return 'içinde fotoğraf yok'
            if not any(n.startswith('Thumbnails/') for n in ad):
                return 'içinde kamera ekranı yok'
            if 'CalTempDataRex.gpbenc' not in ad:
                return 'içinde sıcaklık verisi yok'
            return 'dosyanın bir bölümü bozuk'
    except zipfile.BadZipFile:
        return 'yarım kopyalanmış ya da IS2 değil'
    except OSError:
        return ''


def collect(sources, root, books, strata, idx, limit=0):
    """Kaynak klasör/dosyalarındaki çekimler → indeks satırları (yeni/değişen dosyalar okunur, diğerleri indeksten)."""
    srcs = [pathlib.Path(s).resolve() for s in sources]
    caps = [c for (g, sec), folders in sorted(strata.items()) for f, cs in sorted(folders.items()) for c in cs
            if any(c.path.resolve() == s or c.path.resolve().is_relative_to(s) for s in srcs)]
    if limit:
        caps = caps[:limit]
    rows, diag = [], []; dolu = {str(p) for c in caps for p in (c.path.resolve(), *c.path.resolve().parents)}
    if not limit:   # istenen klasörde hiç çekim yoksa (o arada silinmiş, adı değişmiş) rapor bunu söylesin
        diag += [{'durum': 'Okunamadı', 'yol': s.relative_to(root).as_posix() if s.is_relative_to(root) else str(s), 'ayrıntı': 'çekim bulunamadı', 'neden': 'çekim bulunamadı', 'gecici': False}
                 for s in srcs if str(s) not in dolu]
    for cap in caps:
        rel = cap.path.relative_to(root).as_posix()
        try:
            st = cap.path.stat()
        except OSError as ex:   # listelendikten sonra silindi ya da ağ koptu
            diag.append({'durum': 'Okunamadı', 'yol': rel, 'ayrıntı': repr(ex), 'gecici': True}); continue
        row = idx.file(rel, st.st_size, st.st_mtime)
        if row and (row['grup'] != tp.GROUPS.get(cap.group, cap.group) or row['alan'] != cap.stratum):
            row = None   # klasör kökü/yapısı değişti (ör. başka üst klasör seçildi): grup/alan adı yeniden çıkarılır
        if not row:
            try:
                info, _ = tp.read_capture(cap, root, books, {})
            except Exception as ex:  # noqa: BLE001
                diag.append({'durum': 'Okunamadı', 'yol': rel, 'ayrıntı': repr(ex), 'gecici': gecici_hata(ex), 'neden': bozuk_neden(cap.path)}); continue
            idx.put_file(rel, st.st_size, st.st_mtime, info)
        rows.append((cap, rel, st))
    pano_secim.tazele(idx, [(rel, c.group, c.panel) for c, rel, _ in rows], books)   # güncel pano listesi ve uygulamada seçilen panolar
    return [(c, idx.file(rel, st.st_size, st.st_mtime)) for c, rel, st in rows], diag


def shot_record(row, an, stem):
    s = {'group': row['grup'], 'section': row['alan'], 'panel': row['pano'], 'title': row['ad'], 'date': row['tarih'] or '',
         'source': row['yol'], 'file': pathlib.Path(row['yol']).name, 'sha': row['sha'], 'stem': stem, 'anchor': 'c' + stem}
    foto_notu(an, row['sha'])
    s.update({k: an[k] for k in ('med', 'amb', 'verified', 'suspect', 'tmax', 'tmin', 'align', 'dets', 'spots', 'notes', 'emis', 'findings')})
    s['hiza_yaklasik'] = bool(an.get('hiza_yaklasik')); s['satirlar'] = satir_topla(an, an['findings'])
    if an.get('sharp') is not None and an['sharp'] >= BLUR_GUCLU:   # hafif yumuşak kareler okunur; not yalnız belirgin bulanıkta
        s['notes'] = [n for n in s['notes'] if not n.startswith('Termal görüntü bulanık')]
    if an['align'] == 'atlandi' and an.get('bright') is not None and an['bright'] < DARK:
        s['notes'] = s['notes'] + [f"Görünür fotoğraf karanlık ({an['bright']}/255): sıcak noktanın yeri fotoğrafta seçilemeyebilir."]
    kapali = [e for e in an.get('elle_karar') or [] if e['karar'] == 'kapat']; disi = sum(e['neden'] == 'pano dışı' for e in kapali)
    if disi:   # panoya ait olmayan yerler tek tek yazılmaz; bir kısa satır iz bırakır
        s['notes'] = s['notes'] + [f'{disi} sıcak yer pano dışı, bulgu sayılmadı (elle işaretlendi).']
    for e in kapali:   # raporda iz kalsın: kapatılan bulgu sessizce kaybolmaz
        if e['neden'] != 'pano dışı':
            s['notes'] = s['notes'] + [f"{e['ad']} ({e['tmax']:g} °C) {elle.karar_yazi(e)}."]
    if row['okuma_notu']:
        N = row['okuma_notu'].split('; '); D = [n for n in N if n.startswith(tp.DENETIM)]; N = [n for n in N if n not in D]
        s['notes'] = s['notes'] + D + (['Kimlik/okuma: ' + '; '.join(N)] if N else [])
    return s


DURAKLAT = None   # arayüzün "Duraklat" isteği dosyası (main kurar); analiz, görsel ve rapor aşamalarının hepsinde bakılır


class Duraklatildi(Exception):
    pass


def duraklat_bak(nerede):
    if DURAKLAT is not None and DURAKLAT.exists():
        DURAKLAT.unlink(missing_ok=True)
        raise Duraklatildi(nerede)


EXCEL = PDF = True   # main --excelsiz / --pdfsiz ile kapatır


def build(out, items, meta, idx):
    """items: [(indeks satırı, analiz)] → sınıflama, görseller, HTML/Excel/PDF, indeks kaydı."""
    _ri.esik_denetle(); (out / 'img').mkdir(parents=True, exist_ok=True)
    t_gorsel = time.time()
    if not meta.get('parca'):
        (out / _ri.PARCA_ISARET).unlink(missing_ok=True)
    (out / 'rapor.json').unlink(missing_ok=True)   # yarıda kalan (duraklatılan) üretim "güncel" sayılmasın; sonda yeniden yazılır
    meta['esik'] = _ri.esik_ozeti(ESIK); shots, seen = [], set()
    analizler = []; ilk, ayni = {}, []   # aynı dosya iki ayrı panoda: rapora ilk panoda girer, ikincisi sessizce kaybolmasın
    E, H = elle.hepsi(), elle.hepsi(hizli=True); meta['elle'] = {}   # elle işaretler (not) → rapora hangi hâliyle girdi
    for row, an in items:
        duraklat_bak('rapor görselleri')
        if row['sha'] in seen:   # bayt bayt aynı kopya ("(2)" dosyaları)
            if ilk[row['sha']] != row['pano']:
                ayni.append(f"{row['pano']} / {pathlib.Path(row['yol']).name} ({ilk[row['sha']]} klasöründeki çekimin aynısı)")
            continue
        ilk[row['sha']] = row['pano']
        seen.add(row['sha'])
        if L := (H if an.get('align') == 'atlandi' else E).get(row['sha']):   # hızlı taramada eleman eklenmez, yalnız kararlar geçerli
            elle.uygula(an, row['sha'], L, pathlib.Path(meta.get('kok') or '.') / row['yol'])
            if an.get('_elle'):   # IS2 okunamadıysa yazılmaz: rapor eski görünür
                meta['elle'][row['sha']] = elle.anahtar(L)
        classify(an)
        stem = f'{len(shots):04d}'
        ekran = draw(an, row['sha'], out / 'img', stem)
        if an['align'] != 'atlandi':   # hızlı tarama arama indeksindeki tam ölçümlerin yerini almaz
            idx.put_measurements(row['sha'], measurement_rows(an))
        shots.append(shot_record(row, an, stem)); shots[-1]['ekran'] = ekran; analizler.append(an)
        shots[-1]['notes'] = ekran_notu(an, shots[-1]['notes'], ekran)
    if analizler:
        tekrar_isle(shots, analizler, meta.get('kok') or '.')
        try:
            ayni_cihaz.tazele(idx, meta.get('kok') or '.', [s['sha'] for s in shots])
        except Exception as ex:  # noqa: BLE001   (arama indeksi raporu durdurmasın; açılışta yeniden yazılır)
            print(f'UYARI tekrar tablosu yazılamadı: {ex!r}', flush=True)
    if ayni:
        meta['girmeyen'] = list(dict.fromkeys([*meta.get('girmeyen', ()), *ayni])); print(f'UYARI {len(ayni)} çekim iki ayrı panoda aynı: ' + ', '.join(ayni[:5]), flush=True)
    dates = sorted(s['date'] for s in shots if s['date']); dates = [d for d in dates if '2015' <= d[:4] and d[:10] <= time.strftime('%Y-%m-%d', time.localtime(time.time() + 86400))] or dates   # kamerasının saati yanlış çekim raporun adını ve tarih aralığını bozmasın
    meta['tarih_araligi'] = f'Çekimler {dates[0][:10]} – {dates[-1][:10]}' if dates else ''
    meta['uretim'] = time.strftime('%d.%m.%Y %H:%M')
    meta['konum'] = konum_adi((s['group'], s['section'], s['panel']) for s in shots)
    hizli = bool(shots) and all(s['align'] == 'atlandi' for s in shots)
    base = meta['dosya_adi'] = f"{meta['ad_kok']} - Part {meta['parca'].split('/')[0]}" if meta.get('ad_kok') else f"{meta.get('ad') or meta['konum']}{meta.get('ad_ek', '')} - Termal {'hızlı tarama' if hizli else 'rapor'} {(dates[-1][:10] if dates else time.strftime('%Y-%m-%d'))}" + (
        f" - Part {meta['parca'].split('/')[0]}" if meta.get('parca') else '')
    t_html = time.time(); sure = {'görseller': t_html - t_gorsel}
    duraklat_bak('HTML raporu'); print('ASAMA HTML raporu', flush=True); render_html(out, shots, meta); sure['html'] = time.time() - t_html
    if EXCEL:
        t = time.time(); duraklat_bak('Excel'); print('ASAMA Excel', flush=True); render_xlsx(out, shots, base, meta.get('girmeyen') or ()); sure['excel'] = time.time() - t
    else:
        (out / f'{base}.xlsx').unlink(missing_ok=True)   # istenmeyen biçimin eski (bayat) kopyası kalmasın
    if PDF:
        t = time.time(); duraklat_bak('PDF'); print('ASAMA PDF', flush=True); pdf_oldu = make_pdf(out, base); sure['pdf'] = time.time() - t
    else:
        (out / f'{base}.pdf').unlink(missing_ok=True)
    if PDF and not pdf_oldu:   # yerinde eski PDF duruyor olabilir (dosya açıktı): rapor güncel sayılmasın, sonraki üretim yeniden denesin
        meta['imza'] = ''
    for f in out.iterdir():   # önceki üretimin (eski adlı) çıktıları: yeni rapor yazıldıktan SONRA (yarıda kesilen üretim eskisini götürmesin)
        if f.suffix in ('.pdf', '.xlsx', '.html') and f.stem != base and not f.name.startswith('_') and _ri.program_adi(f.stem):   # kullanıcının koyduğu dosya kalır
            f.unlink(missing_ok=True)
    print('SURELER ' + ' · '.join(f'{k} {v:.1f} s' for k, v in sure.items()), flush=True)
    (out / 'rapor.json').write_text(json.dumps({'meta': meta, 'kaynaklar': [r['yol'] for r, _ in items], 'shots': shots},
                                               ensure_ascii=False, default=str), encoding='utf-8')
    if meta['esik'] != _ri.esik_ozeti() or E != elle.hepsi():   # üretim sürerken eşik ya da işaret değişti: Özet/Bulgular'a yazılan satırlar eski, yeniden sayılsın
        (OUT / '_olcum_imza.txt').unlink(missing_ok=True)
    idx.put_report(out.name, meta['kapsam'], [s['sha'] for s in shots], Counter(f['sev'] for _, f in sayilan(shots)))
    return shots


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('kaynak', nargs='*', help='arşivdeki klasör(ler) ya da IS2 dosya(ları)')
    ap.add_argument('--liste', help='kaynak yollarını (arşive göre) satır satır içeren metin dosyası')
    ap.add_argument('--cikti', default=''); ap.add_argument('--kapsam', default='')
    ap.add_argument('--ad', default='', help='Rapor üret › Rapor adı: dosya adı konum yerine bununla başlar')
    ap.add_argument('--ad-ek', default='', help='aynı adla başka seçimden rapor varsa klasöre eklenen " (abc123)"; dosya adına da eklenir')
    ap.add_argument('--parca', default='', help='toplu üretimde bölüm bilgisi, ör. 1/3 (dosya adına ve başlığa eklenir)')
    ap.add_argument('--limit', type=int, default=0); ap.add_argument('--ensemble', action='store_true')
    import os
    ap.add_argument('--kok', help='arşiv kökü (verilmezse 01-PANO LİSTELERİ klasörü aranır)')
    ap.add_argument('--isci', type=int, default=max(1, min(6, (os.cpu_count() or 2) // 2)), help='hizalama için işçi süreç sayısı (1: paralel yok)')
    ap.add_argument('--model', default=MODEL)
    ap.add_argument('--eski-model', action='store_const', dest='model', const=ESKI_MODEL, help='önceki ana modelle (Ayarlar › Önceki tanıma modelini kullan)')
    ap.add_argument('--sirasiz', action='store_true', help='küçük sıra modelini çalıştırma (Ayarlar › Sıkışık sıraları da ara kapalıyken)')
    ap.add_argument('--zorla', action='store_true', help='rapor güncel olsa da yeniden üret')
    ap.add_argument('--cihaz', choices=('oto', 'gpu', 'intel', 'cpu'), default='oto', help='YOLO cihazı (oto: CUDA varsa GPU)')
    ap.add_argument('--excelsiz', action='store_true', help='Excel üretme (yalnız PDF; HTML ara dosya olarak kalır)')
    ap.add_argument('--pdfsiz', action='store_true', help='PDF üretme (yalnız Excel; HTML ara dosya olarak kalır)')
    ap.add_argument('--hizli', action='store_true', help='modelsiz hızlı genel tarama: hizalama ve eleman tanıma yok, yalnız termal sıcak noktalar')
    ap.add_argument('--max-mb', type=float, default=0, help='PDF bu boyutu (MB) aşarsa ayrıca pano sınırından "Part 1, Part 2…" '
                    'parçalarına da bölünür (tam PDF kalır). 0: bölme yok (varsayılan)')
    ap.add_argument('--yalniz-analiz', action='store_true', help='rapor üretme; çekimleri analiz edip önbelleğe yaz (arayüzde "Analiz et ve incele")')
    ap.add_argument('--onbellekten', action='store_true', help='yeni analiz gerekiyorsa rapora dokunmadan dur (eşik değişince yenileme)')
    a = ap.parse_args(argv)
    global ESIK   # kalıcı işçi birçok raporu yazar: eşik arada değişmiş olabilir. Önce baytlar: arada değişirse rapor eski sayılır
    esik_b = _ri.esik_baytlari(); ESIK = _ri.esik_yukle()
    sources = list(a.kaynak)
    if a.liste:
        sources += [l for l in pathlib.Path(a.liste).read_text(encoding='utf-8').split('\n') if l.strip()]   # kırpılmaz: klasör adı boşlukla (görünmez olanı da) bitebilir, kırpılınca pano sessizce düşüyordu
    if not sources:
        raise SystemExit('kaynak verilmedi')
    first = pathlib.Path(sources[0])
    root = pathlib.Path(a.kok).resolve() if a.kok else find_root((first if first.is_absolute() or first.exists() else pathlib.Path.cwd()).resolve())
    sources = [s if pathlib.Path(s).is_absolute() or pathlib.Path(s).exists() else str(root / s) for s in sources]
    sources = [str(pathlib.Path(s).resolve()) for s in sources]
    out = pathlib.Path(a.cikti).resolve() if a.cikti else None   # verilmediyse konum adından (kaynaklar okunduktan sonra)
    global EXCEL, PDF
    EXCEL, PDF = not a.excelsiz, not a.pdfsiz
    if a.excelsiz and a.pdfsiz:
        raise SystemExit('PDF ve Excel ikisi birden kapatılamaz; en az biri seçilmeli.')
    weights = MODELS if a.ensemble else [a.model]
    if a.ensemble and not all((ROOT / w).exists() for w in MODELS):   # ek modeller depoda yok (yalnız eğitim makinesinde)
        print('UYARI: 3 model birleşik için ek model dosyaları kurulu değil; tek modelle devam ediliyor.', flush=True)
        weights = [MODEL]
    tek = weights in ([MODEL], [ESKI_MODEL]); sira = tek and not a.sirasiz and (ROOT / _ri.model_yolu(_ri.SIRA_MODELI)).exists()
    model_ad = _ri.model_anahtari(sira=sira, eski=weights == [ESKI_MODEL]) if tek else '+'.join(pathlib.Path(w).parent.parent.name for w in weights)
    mkey = ('hizli' if a.hizli else model_ad) + (f'|limit{a.limit}' if a.limit else '')
    if out and not a.zorla and not a.yalniz_analiz and guncel_mi(out, sources, mkey, EXCEL, PDF, root) \
            and not parca_eksik(out, a.max_mb):
        return guncel_cikis(out, not a.onbellekten)
    if not a.yalniz_analiz:
        _ri.esik_denetle()
    imza_b = imza(sources, mkey, root, esik_b)   # çekim listesinden önce: üretim sürerken gelen çekim raporu eski saydırsın
    idx = Index(); diag = []
    adlar = pano_secim.kapsam(root, sources)   # adlar okunmadan önce: üretim sürerken yapılan seçim raporu eski saydırsın
    books = tp.load_catalogues(root, diag, onbellek=OUT / '_pano_listeleri.json')
    strata, _ = tp.inventory(root, diag, OUT, sadece=[s if pathlib.Path(s).is_absolute() else root / s for s in sources])
    rows, d2 = collect(sources, root, books, strata, idx, a.limit); diag += d2
    if out is None:
        out = klasor_sec((konum_adi((r['grup'], r['alan'], r['pano']) for _, r in rows) if rows else 'rapor') + (' - hızlı tarama' if a.hizli else ''), sources, root).resolve()
        if not a.zorla and not a.yalniz_analiz and guncel_mi(out, sources, mkey, EXCEL, PDF, root) \
            and not parca_eksik(out, a.max_mb):
            return guncel_cikis(out)
    key = ANALIZ_SURUM + '|' + ('hizli' if a.hizli else model_ad)
    det, items, t0, yeni = None, [], time.time(), 0
    global DURAKLAT
    dur = DURAKLAT = out / '_duraklat'   # arayüzün "Duraklat" isteği; dosyayı başlatmadan önce arayüz siler. Burada silinmez:
    # hazırlık (envanter, özet) sırasında basılan Duraklat da geçerli kalır (14.12.2026'da kayboluyordu)
    print(f'TOPLAM {len(rows)}', flush=True)
    # Hizalama işlemcide ~4 s/çekim: önbellekte olmayan çekimlerin hazırlığı işçi süreçlerde önden yürür, GPU tespiti
    # ana süreçte sırayla yapılır (10.12.2026). Bellek için en çok 3×işçi çekim önde bekler.
    t_an = time.time()   # analiz aşamasının süresi (önbellek/ortak okuma + yeni analiz + eksik görsel)
    idx.ortak_onden([row['sha'] for _, row in rows], key)   # paylaşılan analiz arşivi (toplu üretimde): paralel okuma
    onb = {i: idx.analysis(row['sha'], key) for i, (cap, row) in enumerate(rows, 1)}
    bekle = [i for i, v in onb.items() if v is None]
    atla = set()
    if a.onbellekten:   # rapordaki bir çekim artık bulunamıyorsa (taşınmış, silinmiş, okunamıyor) rapor eksik yazılmaz
        kayip = {s['sha'] for s in (_ri.json_oku(out / 'rapor.json') or {}).get('shots') or []} - {r['sha'] for _, r in rows}
        if kayip:
            raise SystemExit(f'Rapordaki {len(kayip)} çekim arşivde bulunamadı.')
    if a.onbellekten:   # üretimde de analiz edilemeyip rapora girmemiş çekim yenilemeyi durdurmaz; tanı kaydında kalır
        eski = set((_ri.json_oku(out / 'rapor.json') or {}).get('kaynaklar') or [])
        hatali = {(x['yol'], x['sha']) for x in _ri.json_oku(out / 'tani.json') or [] if x.get('durum') == 'Analiz hatası' and not x.get('gecici') and x.get('sha') and x['yol'] not in eski}   # sha: dosya sağlamıyla değiştirildiyse yeni çekimdir
        atla = {i for i in bekle if (rows[i - 1][1]['yol'], rows[i - 1][1]['sha']) in hatali}; bekle = [i for i in bekle if i not in atla]
    if a.onbellekten and (bekle or not rows):
        raise SystemExit(f'{len(bekle)} çekim yeni ya da yeniden analiz istiyor; rapor değiştirilmedi.' if rows else 'Çekimlere ulaşılamadı; rapor değiştirilmedi.')
    ilk = {}   # bayt bayt aynı kopya ("(2)" dosyaları) bir kez analiz edilir; ötekiler sonucu indeksten alır (30.12.2026: ADP'de 474 çekim iki kez analiz ediliyordu)
    bekle = [i for i in bekle if ilk.setdefault(rows[i - 1][1]['sha'], i) == i]
    isci = max(1, min(a.isci, len(bekle)))
    havuz = None; gelecek = {}
    if isci > 1 and len(bekle) > 2:
        import concurrent.futures as cf
        havuz = cf.ProcessPoolExecutor(isci)

    def doldur(simdi):
        for j in bekle:
            if len(gelecek) >= 3 * isci:
                break
            if j >= simdi and j not in gelecek:
                gelecek[j] = havuz.submit(hazirla, rows[j - 1][0].path, a.hizli)
    for i, (cap, row) in enumerate(rows, 1):
        if dur.exists():
            dur.unlink(missing_ok=True)
            if havuz:
                havuz.shutdown(wait=False, cancel_futures=True)
            idx.ortak_bekle()
            print(f'DURAKLATILDI {i - 1}/{len(rows)} (analizler önbellekte; devam edince kaldığı yerden sürer)', flush=True)
            sys.exit(3)
        an = onb.pop(i); kay = 'önbellek'
        if i in atla:
            diag.append({'durum': 'Analiz hatası', 'yol': row['yol'], 'sha': row['sha'], 'ayrıntı': 'önceki üretimde analiz edilemedi'}); continue
        if an is None and ilk.get(row['sha'], i) < i:
            an = idx.analysis(row['sha'], key)
        if an is None:
            kay = 'yeni'
            if det is None and not a.hizli:
                det = detektor(weights, a.cihaz, sira)
            try:
                hz = None
                if havuz:
                    try:
                        doldur(i)
                        hz = gelecek.pop(i).result() if i in gelecek else None   # kopyanın ilki analiz edilememişse sırada yoktur
                        doldur(i + 1)
                    except cf.BrokenExecutor:   # yardımcı süreçlerden biri kapandı (ör. bellek yetmedi): ötekiler de düşer, kalan çekimler tek tek
                        havuz = hz = None; print('Yardımcı süreç kapandı; kalan çekimler tek tek analiz ediliyor (daha yavaş).', flush=True)
                an, imgs = analyze(cap.path, det, hz or (hazirla(cap.path, True) if a.hizli else None))
            except Exception as ex:  # noqa: BLE001
                diag.append({'durum': 'Analiz hatası', 'yol': row['yol'], 'sha': row['sha'], 'ayrıntı': repr(ex), 'gecici': gecici_hata(ex), 'neden': bozuk_neden(cap.path)}); continue
            gorsel_kaydet(cache_dir(row['sha']), imgs)
            idx.put_analysis(row['sha'], key, an); yeni += 1
        else:
            try:   # analiz ortak arşivden geldiyse ya da görüntüler temizlendiyse: görselleri IS2'den (modelsiz) üret
                gorsel_tamamla(row['sha'], cap.path)
            except Exception as ex:  # noqa: BLE001
                if a.onbellekten:
                    raise SystemExit(f"Çekim görüntüsü hazırlanamadı ({row['yol']}: {ex}); rapor değiştirilmedi.") from ex
                diag.append({'durum': 'Görsel üretilemedi', 'yol': row['yol'], 'ayrıntı': repr(ex), 'gecici': gecici_hata(ex)}); continue
        items.append((row, an))
        print(f'{i}/{len(rows)} {row["pano"]} {cap.path.name} hiza={an["align"]} eleman={len(an["dets"])} kaynak={kay}', flush=True)
    if havuz:
        havuz.shutdown()
    idx.ortak_bekle()   # ortak arşive kuyruktaki yazmalar (paralel) biter
    t_an = time.time() - t_an; ortaktan = min(idx.ortaktan, len(items) - yeni)
    if a.yalniz_analiz:
        print('ANALIZ ' + ' '.join(row['sha'] for row, _ in items), flush=True)
        print(f'{len(items)} çekim analiz edildi ({yeni} yeni), rapor üretilmedi', flush=True)
        return
    meta = {'kapsam': a.kapsam or ' + '.join(pathlib.Path(s).resolve().relative_to(root).as_posix() for s in sources[:6])
            + (f' … (+{len(sources) - 6})' if len(sources) > 6 else ''),
            'model': 'yok (hızlı tarama)' if a.hizli else model_ad.replace('+', ' + '),
            'kaynak_yollar': sources, 'model_anahtari': mkey, 'parca': a.parca, 'ad': a.ad, 'ad_ek': a.ad_ek}
    meta['imza'] = imza_b; meta['kok'] = str(root); meta['adlar'] = adlar
    if not items:
        okunamayan = sum(1 for d in diag if d.get('durum') == 'Okunamadı')
        raise SystemExit('Okunabilir IS2 çekimi yok' + (f' ({okunamayan} dosya okunamadı: bozuk ya da yarım kopyalanmış olabilir)' if okunamayan else '')
                         + '; rapor üretilmedi.')
    girmeyen = [d for d in diag if 'gecici' in d or d.get('durum') == 'Analiz hatası']; eksik = sum(d.get('gecici', False) for d in girmeyen)
    if eksik:   # eksik rapor güncel sayılmasın: sonraki üretim yeniden dener
        meta.update(imza='', eksik=eksik)
    if girmeyen:
        print(f'UYARI {len(girmeyen)} çekim rapora girmedi (' + (f'{eksik} çekim o an açılamadı ya da analiz edilemedi, yeniden üretin' if eksik else 'dosya bozuk') + '): '
              + ', '.join(pathlib.PurePath(d['yol']).name for d in girmeyen[:5]) + (' …' if len(girmeyen) > 5 else ''), flush=True)
    meta['girmeyen'] = [' / '.join(pathlib.PurePath(d['yol']).parts[-2:]) + (f" ({n})" if (n := 'o an açılamadı' if d.get('gecici') else d.get('neden')) else '') for d in girmeyen]
    shots = build(out, items, meta, idx)
    if a.max_mb and PDF:
        parcalara_bol(out, items, meta, idx, a.max_mb)
    if diag:
        (out / 'tani.json').write_text(json.dumps(diag, ensure_ascii=False, indent=1), encoding='utf-8')
    else:
        (out / 'tani.json').unlink(missing_ok=True)   # önceki üretimin sorunları
    if not a.onbellekten:   # eşik yenilemesi kullanıcının son ürettiği raporu değiştirmez
        son_rapor(out)
    print(f'{len(shots)} çekim ({yeni} yeni analiz, {len(items) - yeni - ortaktan} önbellekten, {ortaktan} ortak arşivden; '
          f'analiz {t_an:.0f} s), {time.time() - t0:.0f} s → {rapor_dosya(out, ".pdf" if PDF else ".xlsx")}')


def parca_eksik(out, max_mb):
    return PDF and _ri.parca_eksik(out, max_mb)


class _SessizIndeks:   # parça raporları indekse ayrı rapor olarak yazılmasın (ölçümler tam raporla zaten yazıldı)
    def __init__(self, i):
        self._i = i

    def put_report(self, *a, **k):
        pass

    def put_measurements(self, *a, **k):
        pass

    def __getattr__(self, n):
        return getattr(self._i, n)


def parcalara_bol(out, items, meta, idx, max_mb):
    """Rapor üret › "PDF'i parçalara böl" (22.12.2026): tam PDF max_mb'yi aşarsa çekimler pano sırasıyla, pano bölünmeden
    eşit parçalara ayrılır ve her parça ayrı PDF olur ("<ad> - Part i.pdf", başlıkta "part i/k"); tam PDF yerinde kalır.
    Toplu rapordaki parçalamanın aynısı (orada parçalar baştan ayrı üretilir); sınır %90 payla, boyut tam PDF'ten ölçülür."""
    global EXCEL
    (out / _ri.PARCA_ISARET).unlink(missing_ok=True)
    pdf = rapor_dosya(out, '.pdf')
    for f in out.glob(f'{pdf.stem} - Part *.pdf'):   # önceki (yarım ya da farklı sınırlı) parçalama
        f.unlink(missing_ok=True)
    if not pdf.exists() or pdf.stat().st_size <= max_mb * 1e6:
        return
    gruplar = {}
    for row, an in items:   # pano klasörü sırası korunur
        gruplar.setdefault(row['yol'].rsplit('/', 1)[0], []).append((row, an))
    gl = list(gruplar.values())
    if len(gl) < 2:
        (out / _ri.PARCA_ISARET).write_text(json.dumps({'max_mb': max_mb, 'bolunemez': True}), encoding='utf-8')   # her açılışta baştan üretilmesin
        print('UYARI tek pano bölünemez; PDF parçalara ayrılmadı', flush=True); return
    k = min(len(gl), math.ceil(pdf.stat().st_size / (max_mb * 1e6 * 0.9)))
    hedef = len(items) / k
    parcalar, cur = [], []
    for g in gl:
        if cur and len(cur) + len(g) > hedef * 1.15 and len(parcalar) < k - 1:
            parcalar.append(cur); cur = []
        cur += g
    if cur:
        parcalar.append(cur)
    k = len(parcalar); gecici = out / '_parcalar'; ex = EXCEL; EXCEL = False; adlar = []
    try:
        for i, p in enumerate(parcalar, 1):
            print(f'ASAMA PDF parça {i}/{k}', flush=True)
            d = gecici / str(i)
            build(d, p, {**meta, 'parca': f'{i}/{k}', 'ad_kok': pdf.stem}, _SessizIndeks(idx))
            f = rapor_dosya(d, '.pdf')
            if f.exists():
                shutil.move(str(f), str(out / f.name)); adlar.append(f.name)
        if len(adlar) == k:   # yalnız bütün parçalar yazıldıysa "tamam" işareti
            (out / _ri.PARCA_ISARET).write_text(json.dumps({'max_mb': max_mb, 'dosyalar': adlar}, ensure_ascii=False), encoding='utf-8')
    finally:
        EXCEL = ex; shutil.rmtree(gecici, ignore_errors=True)
    print(f'PARCA {k} parça (≤{max_mb:g} MB hedefi)', flush=True)


def son_rapor(out):
    """Rapor.cmd'nin açacağı HTML yolu."""
    (OUT / '_son_rapor.txt').write_text(str(rapor_dosya(out, '.html')), encoding='utf-8')


def guncel_cikis(out, son=True):
    if son:
        son_rapor(out)
    print(f'Rapor güncel (kaynak dosyalar, eşikler ve kod değişmedi); yeniden üretilmedi → {rapor_dosya(out, ".pdf" if PDF else ".xlsx")}')


def make_pdf(out, base):
    """<ad>.html → <ad>.pdf. Önce kalıcı görünmez Edge; olmazsa her PDF için ayrı açılan Edge (ikisi de edge_pdf).
    Başlıklardan PDF yer imleri (kenar çubuğu) üretilir. Edge yoksa atlanır. Döner: PDF yazıldı mı."""
    import edge_pdf
    if not edge_pdf.edge_yolu():
        print('Edge bulunamadı; PDF atlandı (HTML tarayıcıdan PDF olarak yazdırılabilir).'); return False
    tmp = out / '_yazdir.html'; pdf = (out / f'{base}.pdf').resolve(); bekle = lambda: duraklat_bak('PDF')  # noqa: E731
    tmp.write_text((out / f'{base}.html').read_text(encoding='utf-8'), encoding='utf-8')
    try:
        if os.environ.get('FLUKE_PDF_ESKI') != '1':
            try:
                edge_pdf.yazdir(tmp, pdf, bekle=bekle)
                return True
            except Duraklatildi:
                raise
            except Exception as e:  # noqa: BLE001
                print(f'Kalıcı Edge ile PDF olmadı ({e}); eski yolla deneniyor.', flush=True)
        oldu, cikti = edge_pdf.yazdir_tek(tmp, pdf, bekle=bekle)
        if not oldu:
            print('UYARI PDF yazılamadı. PDF açıksa kapatıp yeniden üretin.', flush=True); print(cikti)
        return oldu
    finally:
        tmp.unlink(missing_ok=True)


def acik_ciktilar(out):
    """Raporun başka programda açık olduğu için üstüne yazılamayan PDF/Excel dosyaları (adları)."""
    acik = []
    for f in sorted(pathlib.Path(out).iterdir()):
        if f.suffix.lower() in ('.pdf', '.xlsx') and not f.name.startswith(('~$', '_')):
            try:
                with open(f, 'r+b'):
                    pass
            except OSError:
                acik.append(f.name)
    return acik


def rerender(out):
    """Raporu güncel eşiklerle, kayıtlı seçimleriyle (kaynak, tarama türü, PDF/Excel, parça sınırı, ad) yeniden üretir. Üretimin tek yolu
    main'dir; ayrı kopyası yeni çekimi atlayıp raporu yine de güncel damgalıyordu (22.12.2026). Yeni ya da yeniden analiz isteyen çekim
    varsa ya da arşiv eksikse (ağ kapalı, pano taşınmış) rapor kayıtlı çekimleriyle yenilenir ve "güncel değil" görünür."""
    out = pathlib.Path(out).resolve(); ham = (out / 'rapor.json').read_text(encoding='utf-8'); d = json.loads(ham); m = d['meta']
    if acik := acik_ciktilar(out):   # yarısı yeni yarısı eski rapor kalmasın
        raise SystemExit(f'Dosya başka programda açık ({", ".join(acik)}); rapor değiştirilmedi.')
    kaynak = m.get('kaynak_yollar') or d.get('kaynaklar')
    if not kaynak:
        raise SystemExit('Bu rapor eski biçimde; kaynak klasörle yeniden üretin.')
    anahtar, _, limit = (m.get('model_anahtari') or 'A_v12_tum').partition('|limit')
    ag = {pathlib.Path(w).parent.parent.name: w for w in MODELS}; tekler = {_ri.model_anahtari(sira=x, eski=e): ['--eski-model' if e else f'--model={MODEL}', *([] if x else ['--sirasiz'])] for e in (False, True) for x in (True, False)}
    if anahtar != 'hizli':   # üretildiği modelin analizi artık yoksa (eski üçlü) eldeki tek modelli analizle yenilenir ve öyle damgalanır
        idx = Index(); var = {r['anahtar'].removeprefix(ANALIZ_SURUM + '|') for s in d.get('shots', []) for r in idx.q('SELECT anahtar FROM analiz WHERE sha=?', (s['sha'],))}
        if anahtar not in var:
            anahtar = next((x for x in tekler if x in var), anahtar)
    arsiv = (_ri.json_oku(_ri.AYAR) or {}).get('arsiv'); kok = m.get('kok') or arsiv   # ilk sürümlerin raporunda arşiv yolu yazmıyordu
    if arsiv and kok != arsiv and _ayna_mi(kok, arsiv):   # ağdaki arşivin yerel kopyasından üretilmiş; kopya iş bitince silinir
        kaynak = [str(pathlib.Path(arsiv) / pathlib.Path(k).relative_to(kok)) if pathlib.Path(k).is_relative_to(kok) else k for k in kaynak]; kok = arsiv
    tur = {'hizli': ['--hizli'], '+'.join(ag): ['--ensemble'], **tekler}.get(anahtar, ['--model', ag[anahtar]] if anahtar in ag else None)
    if tur is None:
        raise SystemExit(f'Raporun modeli ({anahtar}) bu bilgisayarda yok; yeniden üretin.')
    pdf, excel = (rapor_dosya(out, x).exists() for x in ('.pdf', '.xlsx'))
    try:
        parca_mb = json.loads((out / _ri.PARCA_ISARET).read_text(encoding='utf-8')).get('max_mb', 0)
    except (OSError, ValueError):
        parca_mb = 0
    secim = [x for ad, v in (('--kok', kok), ('--kapsam', m.get('kapsam')), ('--ad', m.get('ad')), ('--ad-ek', m.get('ad_ek')), ('--parca', m.get('parca')),
                             ('--limit', limit), ('--max-mb', parca_mb)) if v for x in [f'{ad}={v}']]
    try:
        try:
            if kok and not pathlib.Path(kok).is_dir():
                raise SystemExit(f'Arşive ulaşılamadı ({kok}).')
            main([*kaynak, f'--cikti={out}', '--onbellekten', *tur, *secim, *([] if excel or not pdf else ['--excelsiz']), *([] if pdf or not excel else ['--pdfsiz'])])
        except (SystemExit, OSError) as e:
            if isinstance(e, SystemExit) and not isinstance(e.code, str) or not (out / 'rapor.json').exists():   # duraklatma ya da yazarken hata
                raise
            _kayittan_yenile(out, d, anahtar + (f'|limit{limit}' if limit else ''), kok, kaynak, parca_mb, pdf or not excel, excel or not pdf, str(e).replace('; rapor değiştirilmedi', ''))
    except BaseException:
        if not (out / 'rapor.json').exists():   # yazarken durdu (ör. Excel dosyası açık): kayıt kalsın ki sonra yine yenilenebilsin
            (out / 'rapor.json').write_text(json.dumps({**d, 'meta': {**m, 'imza': ''}}, ensure_ascii=False), encoding='utf-8')   # HTML yenilenmiş olabilir: güncel sayılmasın
        raise


def _ayna_mi(kok, arsiv):
    import toplu_rapor
    return pathlib.Path(kok) in (toplu_rapor.ayna_yolu(pathlib.Path(arsiv)), toplu_rapor.ayna_yolu(pathlib.Path(arsiv).resolve()))


def _kayittan_yenile(out, d, mkey, kok, kaynak, parca_mb, pdf, excel, neden):
    """Arşivdeki dosyalara bakmadan, raporda kayıtlı çekimlerin hepsiyle ve eldeki analizlerle yeniler. İmza boş bırakılır: klasörün
    şimdiki hâli bilinmediği için rapor güncel sayılmaz. Kayıtlı çekimlerden biri bile eksikse rapora dokunulmaz."""
    global EXCEL, PDF
    idx = Index(); items = []; sha = {s.get('source'): s['sha'] for s in d.get('shots') or []}
    for yol in d.get('kaynaklar') or []:
        r = idx.q('SELECT * FROM dosya WHERE yol=?', (yol,)) or idx.q('SELECT * FROM dosya_diger WHERE yol=? ORDER BY sha=? DESC, mtime DESC LIMIT 1', (yol, sha.get(yol)))   # arşivden kaldırılmış çekimin kaydı kenarda durur
        s = r and r[0]['sha']
        an = idx.analysis(s, ANALIZ_SURUM + '|' + mkey.partition('|limit')[0]) if s and sha.get(yol, s) == s else None
        if an is None:
            raise SystemExit(f'{neden} {yol} için kayıtlı analiz de yok; rapor değiştirilmedi.')
        try:
            gorsel_tamamla(s, pathlib.Path(kok or '.') / yol)
        except Exception as e:  # noqa: BLE001
            raise SystemExit(f'{neden} Çekim görüntüsü de hazırlanamadı ({yol}: {e}); rapor değiştirilmedi.') from e
        items.append((r[0], an))
    if not items:
        raise SystemExit(f'{neden} Rapor değiştirilmedi.')
    print(f'UYARI {neden} Rapor kayıtlı {len(items)} çekimiyle yenilendi, {_ri.KAYITTAN}.', flush=True)
    m = {**d['meta'], 'imza': '', 'kok': str(kok or ''), 'kaynak_yollar': kaynak, 'model_anahtari': mkey}
    if mkey.partition('|limit')[0] != (d['meta'].get('model_anahtari') or 'A_v12_tum').partition('|limit')[0]:
        m['model'] = mkey.partition('|limit')[0]
    EXCEL, PDF = excel, pdf
    build(out, items, m, idx)
    if parca_mb and PDF:
        parcalara_bol(out, items, m, idx, parca_mb)


def isci_modu():
    """Kalıcı işçi (toplu_rapor): stdin'den satır satır {"argv": [...], "log": yol} alır, her işi main(argv) ile yürütür,
    çıktıyı o işin günlüğüne yazar, sonunda gerçek stdout'a 'SONUC <kod>' basar. Model ilk tam işte bir kez yüklenir."""
    import contextlib, traceback
    asil = sys.stdout
    for satir in sys.stdin:
        if not satir.strip():
            continue
        is_ = json.loads(satir)
        with open(is_['log'], 'w', encoding='utf-8', errors='replace') as lf, contextlib.redirect_stdout(lf), contextlib.redirect_stderr(lf):
            try:
                main(is_['argv']); kod = 0
            except Duraklatildi as e:
                print(f'DURAKLATILDI ({e} aşamasında; analizler önbellekte, devam edince hızla kaldığı yere gelir)', flush=True); kod = 3
            except SystemExit as e:
                kod = e.code if isinstance(e.code, int) else (print(e.code, flush=True) or 1)
            except BaseException:  # noqa: BLE001
                traceback.print_exc(); kod = 1
            lf.flush()
        asil.write(f'SONUC {kod}\n'); asil.flush()


if __name__ == '__main__':
    if sys.argv[1:2] == ['--isci-modu']:
        isci_modu()
    elif sys.argv[1:2] == ['--yeniden']:
        rerender(sys.argv[2])
    else:
        try:
            main()
        except Duraklatildi as e:
            print(f'DURAKLATILDI ({e} aşamasında; analizler önbellekte, devam edince hızla kaldığı yere gelir)', flush=True)
            sys.exit(3)
