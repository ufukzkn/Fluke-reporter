"""Testlerin ortak parçaları: uydurma IS2 ve küçük arşiv, bütün yazma yollarının geçici klasöre çevrilmesi.
Gerçek arşive, ayarlara ve çıktılara dokunulmaz; buradaki pano kodları ve adlar uydurmadır."""
import contextlib
import functools
import io
import json
import os
import pathlib
import platform
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from unittest import mock

KOK = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))
import numpy as np  # noqa: E402
from openpyxl import Workbook  # noqa: E402
from PIL import Image  # noqa: E402

import rapor_index  # noqa: E402

ZAMAN = 1_780_000_000   # uydurma dosyaların değişme zamanı (sabit: imzalar her çalıştırmada aynı)
platform.uname()   # önden sorulup saklanır: yük altında WMI yetişmezse Python 'ver' komutunu çalıştırır, testin sahte süreci onu bozar
_ESKI_OUT, _KONFIG = rapor_index.OUT, (rapor_index.ESIK_KULLANICI, rapor_index.ESIK_TABLOLAR)


def _v(n):
    n &= (1 << 64) - 1; b = bytearray()
    while n > 127:
        b.append(n & 127 | 128); n >>= 7
    b.append(n); return bytes(b)


def _alan(no, deger):
    return _v(no << 3) + _v(deger) if isinstance(deger, int) else _v(no << 3 | 2) + _v(len(deger)) + deger


@functools.lru_cache(None)
def _w():
    return json.loads((KOK / 'tools' / 'temp_model.json').read_text(encoding='utf-8'))['w']


@functools.lru_cache(64)
def _is2_ic(ortam, noktalar, s, u, tarih):
    """noktalar: ((x, y, °C), …) termal pikselde (768×576). Tablo: °C = sıra/50 (yaklaşık 22–180 °C arası ölçülebilir)."""
    T = np.full((288, 384), float(ortam))
    for x, y, t in noktalar:
        T[max(0, y // 2 - 6):y // 2 + 7, max(0, x // 2 - 6):x // 2 + 7] = t
    w = _w(); px = np.rint((T * 50 + 2 - w[1] * s - w[2] * u - w[4]) / (w[0] + w[3] * s)).astype(int)
    kod = {int(p): _alan(11, int(p)) for p in np.unique(px)}
    ic4 = b''.join(_alan(4, i // 5) for i in range(10000)) + b''.join(kod[p] for p in px.ravel().tolist())
    ham = _alan(1, _alan(1, 95) + _alan(4, 19)) + _alan(4, ic4) + _alan(7, _alan(23, round(s * 1000)) + _alan(26, round(u * 1000)))
    g = np.zeros((480, 640, 3), np.uint8); g[:] = (120, 140, 160); g[::40] = 30; g[:, ::50] = 220
    ex = Image.Exif(); ex[306] = tarih; foto, ekran = io.BytesIO(), io.BytesIO()
    Image.fromarray(g).save(foto, 'JPEG', quality=80, exif=ex)
    Image.fromarray(np.uint8(np.stack([np.clip((T - T.min()) / max(np.ptp(T), 1) * 255, 0, 255)] * 3, -1))).resize((640, 480)).save(ekran, 'JPEG')
    return ham, foto.getvalue(), ekran.getvalue()


def is2_yap(yol, ortam=30, noktalar=(), kod='', tarih='2026:12:01 10:00:00', s=4.0, u=4.0, ek='', zaman=ZAMAN):
    """Programın gerçekten okuyabildiği uydurma IS2. ek: aynı içerikli iki dosyanın özeti farklı olsun diye."""
    ham, foto, ekran = _is2_ic(ortam, tuple(noktalar), s, u, tarih); yol = pathlib.Path(yol); yol.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(yol, 'w', zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for ad, b in (('Images/Main/a.jpg', foto), ('Thumbnails/a.jpg', ekran), ('CalTempDataRex.gpbenc', ham),
                      ('ImageProperties.json', json.dumps({'IRPROP_IR_SENSOR_WIDTH': '384', 'IRPROP_IR_SENSOR_HEIGHT': '288'})),
                      ('metadata.json', json.dumps({'assetInfo': {'assetID': kod}, 'ek': ek}))):
            z.writestr(zipfile.ZipInfo(ad, (2026, 1, 1, 0, 0, 0)), b)
    os.utime(yol, (zaman, zaman)); return yol


def sicaklik_hatirla(test):
    """IS2 çözümü çekim başına ≈0,4 sn: aynı içerik testler boyunca bir kez çözülür (çözümün kendisi test_rapor_uretimi.Okuma'da denenir)."""
    import fluke_rapor
    asil = fluke_rapor.is2_temp.temperature

    def oku(yol, full=True):
        with zipfile.ZipFile(yol) as z:
            k = (z.getinfo('CalTempDataRex.gpbenc').CRC, full)
        if k not in _COZULEN:
            _COZULEN[k] = asil(yol, full)
        T, b = _COZULEN[k]; return T.copy(), dict(b)
    test.yama(fluke_rapor.is2_temp, 'temperature', oku)


_COZULEN = {}


def hafif_gorsel(test, excel=False):
    """Rapor görselleri 8×8, Excel tek satır: içeriği denenmeyen testlerde çizim ve dosya beklenmesin
    (virüs tarayıcısı yeni yazılan her dosyanın ilk okunuşunu ≈0,1 sn geciktiriyor)."""
    import fluke_rapor
    from PIL import Image
    im = Image.new('RGB', (8, 8), 'red')

    def ciz(an, sha, d, ad):
        for u in 'vt':
            im.save(d / f'{ad}_{u}.jpg')
        return bool(an.get('ekran_konum'))
    test.yama(fluke_rapor, 'draw', ciz); test.yama(fluke_rapor, '_src', lambda out, ad, gomulu: ad)
    excel or test.yama(fluke_rapor, 'render_xlsx', lambda out, shots, ad, g=(): (out / f'{ad}.xlsx').write_bytes(b'x'))


def liste_yaz(yol, satirlar):
    wb = Workbook(); ws = wb.active; ws.title = 'PANOLAR'; ws.append(['PANO ADI', 'PANO KISA KODU'])
    for kod, ad in satirlar:
        ws.append([ad, kod])
    yol.parent.mkdir(parents=True, exist_ok=True); wb.save(yol); os.utime(yol, (ZAMAN, ZAMAN)); return yol


A_BOLGE, B_BOLGE = '04-ÜRETİM 2/90- DENEME BÖLGESİ', '05-ÜRETİM 3/91- ÖRNEK BÖLGESİ'
PANOLAR = {f'{A_BOLGE}/Ü2-90001': [(30, ((200, 200, 95),)), (30, ())], f'{A_BOLGE}/Ü2-90002': [(30, ((300, 300, 80),))],
           f'{B_BOLGE}/Ü3-91001': [(30, ((400, 200, 65),))]}   # sırasıyla Acil + bulgusuz, Öncelikli, İzle (hızlı taramada)


def arsiv_yap(a, panolar=None):
    """Pano listeli küçük uydurma arşiv: iki grup, iki bölge, üç pano, dört çekim."""
    a = pathlib.Path(a); L = {'2': [], '3': []}; no = 90000
    for yol, cekimler in (panolar or PANOLAR).items():
        kod = yol.rsplit('/', 1)[1]; L.setdefault(kod[1], []).append((kod, f'Deneme panosu {kod[-3:]}'))
        for ortam, nk in cekimler:
            no += 1; is2_yap(a / yol / f'IR_{no}.IS2', ortam, nk, kod, ek=str(no))
    for u, s in L.items():
        liste_yaz(a / '01-PANO LİSTELERİ' / f'Ü{u} PANO KODLARI.xlsx', s or [(f'Ü{u}-99999', 'Yok')])
    return a


@contextlib.contextmanager
def yonlendir(yeni):
    """Yüklü program modüllerindeki bütün çıktı/ayar yollarını (ada göre içe aktarılanlar dahil) `yeni` klasörüne çevirir."""
    yeni = pathlib.Path(yeni); yeni.mkdir(parents=True, exist_ok=True); geri = []

    def cevir(p):
        for eski in (_ESKI_OUT, KOK / 'ciktilar'):
            if p == eski or p.is_relative_to(eski):
                return yeni / p.relative_to(eski)
        return yeni / '_config' / p.name if p in _KONFIG else None
    (yeni / '_config').mkdir(exist_ok=True)
    for ad, m in list(sys.modules.items()):
        f = getattr(m, '__file__', None)
        if not f or pathlib.Path(f).parent != KOK:
            continue
        for k, v in list(vars(m).items()):
            if isinstance(v, pathlib.Path) and (y := cevir(v)):
                geri.append((m, k, v)); setattr(m, k, y)
    ilk = rapor_index.Index.__init__.__defaults__; rapor_index.Index.__init__.__defaults__ = (rapor_index.DB,)
    try:
        yield yeni
    finally:
        rapor_index.Index.__init__.__defaults__ = ilk
        for m, k, v in geri:
            setattr(m, k, v)


SUREKLI = ('_worker', 'iptal_izle', 'nabiz', 'gozcu', 'serve_forever')   # süreç boyu dönen ya da bekleyen iş parçacıkları


class Gecici(unittest.TestCase):
    """Her test kendi geçici klasöründe (self.t); programın yazdığı her şey self.t/ciktilar altına gider."""
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='fluke_test_', ignore_cleanup_errors=True); self.addCleanup(t.cleanup); self._acik = []; self._isler = set(threading.enumerate())
        self.yama(sqlite3, 'connect', self._izle(sqlite3.connect))
        for m in ('toplu_rapor', 'arayuz_isler', 'arayuz_toplu'):
            if m in sys.modules:
                self.yama(sys.modules[m], 'open', self._izle(open), create=True)
        self.t = pathlib.Path(t.name).resolve(); y = yonlendir(self.t / 'ciktilar'); self.out = y.__enter__(); self.addCleanup(y.__exit__, None, None, None)

    def _izle(self, asil):
        def ac(*a, **k):
            f = asil(*a, **k); self._acik.append(f); return f
        return ac

    def doCleanups(self):
        """Önce programın arka plan işleri biter: yamalar kalkınca gerçek klasöre yazabilir, veritabanı altından kapanırsa Python çöker."""
        if not hasattr(self, '_isler'):   # ortak kurulumu sınıf düzeyinde yapan testler (test_sunucu)
            return super().doCleanups()
        son = time.time() + 20; bitti = False
        while time.time() < son and not (bitti := not (L := [x for x in set(threading.enumerate()) - self._isler if getattr(getattr(x, '_target', None), '__name__', '') not in SUREKLI])):
            L[0].join(.5)
        for f in self._acik if bitti else []:   # açık veritabanı ve günlük, Windows'ta klasörün silinmesini engeller
            with contextlib.suppress(Exception):
                f.close()
        return super().doCleanups()

    def yama(self, hedef, ad, *a, **k):
        p = mock.patch.object(hedef, ad, *a, **k); m = p.start(); self.addCleanup(p.stop); return m


def durum_kur(test, arsiv, tara=False):
    """arayuz.State, arka plan işleri (tarama, sıra, sistem denetimi) kapalı. tara=True: arşiv burada, eşzamanlı taranır."""
    import arayuz
    for ad in ('refresh_arka', '_kuyruk_isle', 'sistem_denetle'):
        test.yama(arayuz.State, ad, lambda self: None)
    test.yama(arayuz.ALAN_KANON, 'imza', None)   # süreç boyunca bir kez kurulur; her testin veritabanı ayrı
    s = arayuz.State(pathlib.Path(arsiv)); s._paket_tamam = True; test.addCleanup(s.idx.db.close)
    if tara:
        s.refresh()
    return s


class SahteSurec:
    """subprocess.Popen yerine: komutu saklar, kod atanana dek çalışıyor görünür."""
    pid = 0

    def __init__(self, cmd, **k):
        self.cmd, self.ek, self.kod = [str(x) for x in cmd], k, None

    def poll(self):
        return self.kod


TESPIT = [('contactor', [150, 150, 200, 200], .9), ('mcb', [300, 150, 350, 200], .8), ('mcb_row', [250, 100, 450, 225], .7)]


def sahte_model(test, det):
    """Tam tarama modelsiz: tespitleri det(görüntü) verir, hizalama birebir (fotoğraf → termal .6)."""
    import fluke_rapor as fr
    test.yama(fr, 'detektor', lambda w, c='oto', s=False: det); test.yama(fr.sira_sayac, 'say', lambda *a: 3); test.yama(fr.ta, 'hot_device_confirm', lambda *a: None)
    test.yama(fr.ta, 'align', lambda v, k, T: dict(status='kabul', reason='', affine=(.6, 0, .6, 0), direct=None))
