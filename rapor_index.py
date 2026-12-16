"""Fluke Reporter — analiz önbelleği ve SQLite indeksi (05.12.2026).

Kurgu ("bir kez analiz et, çok kez raporla"):
  - dosya   : arşivdeki her IS2 → (boyut, değişme zamanı) ile tanınır; SHA-256, pano kimliği/adı, tarih.
              Boyut ve zaman değişmediyse dosya yeniden okunmaz (artımlı tarama).
  - analiz  : SHA başına bir analiz (model + analiz sürümüyle). Ayrıntılar ve temel görseller önbellek klasöründe:
              ciktilar/onbellek/<sha[:2]>/<sha>/{analiz.json, v.jpg (görünür), k.jpg (kamera ekranı), t.jpg (termal)}.
              Aynı bayttaki "(2)" kopyalar aynı SHA'yı paylaşır, bir kez analiz edilir.
  - olcum   : eleman ölçümleri ve bulgular (arama için düz tablo; eşik değişince yeniden yazılır).
  - rapor / rapor_oge : üretilen raporlar ve içerdikleri çekimler (durum ekranı: raporlandı mı?).
  - notlar  : inceleme modunda kullanıcının işaretlediği sorunlar (hizalama yanlış, eksik eleman …).
Kritiklik analizde değil rapor anında hesaplanır; eşik tablosu değişince IS2 dosyalarına tekrar dokunulmaz.
"""
from __future__ import annotations

import json
import os
import pathlib
import random
import sqlite3
import time

ROOT = pathlib.Path(__file__).resolve().parent


def _ag_yolu(p):
    """Program ağ klasöründe mi (\\\\sunucu\\… ya da eşlenmiş ağ sürücüsü)?"""
    s = str(p)
    if s.startswith('\\\\'):
        return True
    try:
        import ctypes
        return ctypes.windll.kernel32.GetDriveTypeW(s[:3]) == 4   # DRIVE_REMOTE
    except Exception:  # noqa: BLE001
        return False


# Ayarlar (arşiv/çıktı klasörü) programın yanında: program ortak klasördeyse herkes aynı ayarı görür.
AYAR = ROOT / 'ciktilar' / '_ayarlar.json'
# Önbellek, veritabanı, ara dosyalar: program ağ klasöründeyse kullanıcının kendi diskinde (SQLite ağda güvenli değil,
# binlerce küçük dosya ağda yavaş). FLUKE_CIKTI ortam değişkeniyle elle de verilebilir.
_yerel = os.environ.get('FLUKE_CIKTI')
OUT = pathlib.Path(_yerel) if _yerel else (
    pathlib.Path(os.environ.get('LOCALAPPDATA', pathlib.Path.home())) / 'FlukeReporter' / 'ciktilar' if _ag_yolu(ROOT) else ROOT / 'ciktilar')
# Sürümler: rapor ve toplu imzaları kodun kendisini değil bunları içerir; böylece programın her güncellemesi bütün
# raporları "eskimiş" saymaz (15.12.2026'ya dek fluke_rapor.py'nin baytları imzadaydı: her güncellemede tüm arşiv yeniden).
# ANALIZ_SURUM: çekim analizini (hizalama, tespit, sıcak nokta) değiştiren her değişiklikte artırılır → önbellek yeniden.
# RAPOR_SURUM: rapordaki içeriği ya da görünümü (PDF/Excel/HTML düzeni, sınıflama, bulgu metinleri) değiştiren her
# değişiklikte artırılır → raporlar yeniden üretilir. Yalnız arayüz / hız / toplu üretim değişikliklerinde artırılmaz.
ANALIZ_SURUM = 'a5-2026-12-10'   # a3: tepe ↔ eleman sıcak bölge; a4: sahipsiz tepe sıra kutusuna; a5: hizalama varyant D (yeniden analiz gerekir)
RAPOR_SURUM = 'r5-2026-12-16'   # r5: görünür fotoğraf bulanıksa not (fluke_rapor.foto_notu); r4: ADP'de trafo öneki alan sayılmaz (adlarda "2 alan" yok); r3: bölüm adı 'Part N', ilk sayfa özeti açıklayıcı; r2: PDF'te bütün bulgular (kesme yok), sayfalar bulgu sayısına göre
SURUM_IMZASI = f'{ANALIZ_SURUM}|{RAPOR_SURUM}'.encode()
CACHE = OUT / 'onbellek'
DB = OUT / 'index.sqlite'

def surumler(metin=None):
    """DEGISIKLIKLER.md: [{'surum': '1.0', 'tarih': '16.12.2026', 'maddeler': [...]}, ...] (en yeni başta)."""
    import re
    if metin is None:
        try:
            metin = (ROOT / 'DEGISIKLIKLER.md').read_text(encoding='utf-8')
        except OSError:
            return []
    out = []
    for satir in metin.splitlines():
        m = re.match(r'^##\s+([0-9][^\s·]*)\s*(?:·\s*(.*))?$', satir.strip())
        if m:
            out.append({'surum': m.group(1), 'tarih': (m.group(2) or '').strip(), 'maddeler': []})
        elif out and satir.startswith('- '):
            out[-1]['maddeler'].append(satir[2:].strip())
    return out


def yeni_surumler(eski, liste=None):
    """eski sürümden sonra gelenler (en yeni başta). eski bilinmiyorsa yalnız en son sürüm."""
    liste = surumler() if liste is None else liste
    if not eski:
        return liste[:1]
    for i, s in enumerate(liste):
        if s['surum'] == eski:
            return liste[:i]
    return liste[:1]


PROGRAM_SURUM = (surumler() or [{'surum': ''}])[0]['surum']


def is2_bilgi(yollar):
    """{yol: (boyut, değişme zamanı)}: verilen klasörlerin altındaki (ya da verilen) IS2 dosyaları.
    Boyut/zaman klasör listesinin kendisinden gelir (os.scandir; Windows'ta dosya başına ayrı istek yok). Ağdaki arşivde
    dosya başına stat() 2.948 çekimde dakikalar sürüyordu (16.12.2026: ortak klasörde ~55 ms/dosya)."""
    import os
    out = {}

    def gez(d):
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            gez(e.path)
                        elif pathlib.PurePath(e.name).suffix.lower() == '.is2':
                            st = e.stat(); out[pathlib.Path(e.path)] = (st.st_size, st.st_mtime)
                    except OSError:
                        pass
        except OSError:
            pass
    for y in yollar:
        p = pathlib.Path(y)
        if p.is_file():
            if p.suffix.lower() == '.is2':
                st = p.stat(); out[p] = (st.st_size, st.st_mtime)
        else:
            gez(str(p))
    return out


def imza(yollar, model_anahtari, kok=None):
    """Rapor imzası: kaynaklardaki IS2 dosyaları (yol, boyut, zaman) + eşik tablosu + analiz/rapor sürümü + model.
    Rapor klasöründeki rapor.json aynı imzayı taşıyorsa rapor günceldir, yeniden üretilmez."""
    import hashlib
    h = hashlib.sha256(model_anahtari.encode())
    h.update((ROOT / 'config' / 'esik_tablosu.json').read_bytes()); h.update(SURUM_IMZASI)
    bilgi = is2_bilgi(yollar)
    for f in sorted(bilgi):
        b, m = bilgi[f]   # kok verilirse yol arşive göre göreli: ağdaki arşivden ya da yerel kopyasından üretilen rapor aynı imzayı taşır
        y = f.relative_to(kok).as_posix() if kok and f.is_relative_to(kok) else f.as_posix()
        h.update(f'{y}|{b}|{m:.0f};'.encode())
    return h.hexdigest()[:20]


_KUCUK = {'ve', 'ile', 'de', 'da'}


def tr_baslik(t):
    """'PRES VE KURUTMALAR BÖLGESİ' → 'Pres ve Kurutmalar Bölgesi' (Türkçe büyük/küçük harf kuralıyla)."""
    low = t.replace('I', 'ı').replace('İ', 'i').lower()
    out = []
    for i, w in enumerate(low.split()):
        if i and w in _KUCUK:
            out.append(w)
        else:
            out.append((w[0].replace('i', 'İ').replace('ı', 'I').upper() if w[0] in 'iı' else w[0].upper()) + w[1:])
    return ' '.join(out)


def alan_adi(sec):
    """Arşiv alan klasörü adı → okunur ad: '7- PRES VE KURUTMALAR BÖLGESİ' → 'Pres ve Kurutmalar Bölgesi'."""
    import re
    t = re.sub(r'^\s*\d+\s*[-.)_]*\s*', '', sec or '').strip() or (sec or '')
    if re.fullmatch(r'[A-ZÇĞİÖŞÜ0-9_-]+', t) and re.search(r'\d', t):   # kod (ör. OCT-TR23, U1-TR14) olduğu gibi kalır
        return t
    return tr_baslik(t) if t.isupper() else t


def dosya_guvenli(t):
    return ''.join('-' if ch in r'<>:"/\|?*' else ch for ch in t).strip(' .')[:150]


def kod_okunur(ad):
    """Arşivde QR kodu içeriğiyle adlandırılmış klasörler ('%7B%22CODE_TYPE…', 'https%3A%2F%2Fdrive…') için okunur ad.
    Kaynak klasör değiştirilmez; yalnız gösterilen ve rapor adında kullanılan ad."""
    ad = str(ad or '')
    if '%' not in ad and not ad.lower().startswith('http'):
        return ad
    import urllib.parse
    t = urllib.parse.unquote_plus(ad).strip()
    try:
        j = json.loads(t)
        no = j.get('EQUNR') or j.get('MAT_M')
        if no:
            return f'Ekipman {no}'
    except (ValueError, AttributeError):
        pass
    if t.lower().startswith('http'):
        return 'QR bağlantısı (' + urllib.parse.urlparse(t).netloc.replace('www.', '') + ')'
    return t[:40]


def konum_adi(items):
    """[(grup, alan, pano)] → raporun konumunu anlatan ad (klasör ve dosya adlarında kullanılır).
    Tek pano: 'Üretim 4 - Pres ve Kurutmalar Bölgesi - OCT-07005'; tek alan: 'Üretim 4 - Pres ve Kurutmalar Bölgesi - 45 pano';
    tek grup birden çok alan: 'Üretim 4 - 3 alan - 60 pano'; birden çok grup: 'Üretim 2 + Üretim 4 - 70 pano'."""
    items = {(g or '?', a or '', kod_okunur(p or '')) for g, a, p in items}
    gs = sorted({g for g, _, _ in items}); ps = {(g, p) for g, _, p in items}
    if len(gs) > 1:
        return dosya_guvenli((' + '.join(gs) if len(gs) <= 3 else f'{len(gs)} grup') + f' - {len(ps)} pano')
    al = sorted({a for _, a, _ in items})
    if len(al) > 1:
        return dosya_guvenli(f'{gs[0]} - {len(al)} alan - {len(ps)} pano')
    base = gs[0] + (f' - {alan_adi(al[0])}' if al[0] and al[0] != '—' and alan_adi(al[0]) != gs[0] and al[0] != gs[0] else '')
    return dosya_guvenli(base + (f' - {next(iter(ps))[1]}' if len(ps) == 1 else f' - {len(ps)} pano'))


def klasor_sec(ad, yollar, kok=None):
    """Rapor klasörü: ciktilar/<konum adı>. Aynı adda ama başka kaynaklardan üretilmiş bir rapor varsa
    ada seçimin kısa özeti eklenir (aynı seçim hep aynı klasöre gider, böylece güncel rapor yeniden kullanılır)."""
    import hashlib
    d = OUT / ad
    try:
        m = json.loads((d / 'rapor.json').read_text(encoding='utf-8'))['meta']
        eski = set(m.get('kaynak_yollar') or [])
    except Exception:  # noqa: BLE001
        return d

    def gore(ys, k):   # arşive göre göreli: ağdaki arşivden ya da yerel kopyasından seçilen aynı klasörler eşit sayılır
        k = pathlib.Path(k) if k else None
        return {pathlib.Path(y).relative_to(k).as_posix() if k and pathlib.Path(y).is_relative_to(k) else str(y) for y in ys}
    if not eski or eski == set(yollar) or (kok and m.get('kok') and gore(eski, m['kok']) == gore(yollar, kok)):   # kaynak yolu kaydı olmayan eski rapor: aynı ad, aynı klasör (üzerine yazılır)
        return d
    return OUT / f"{ad} ({hashlib.sha1('|'.join(sorted(yollar)).encode()).hexdigest()[:6]})"


def rapor_dosya(out, ext):
    """Rapor klasöründeki çıktı dosyası (ext: '.pdf' '.xlsx' '.html'); ad rapor.json'daki dosya_adi, eski raporlarda 'rapor'."""
    out = pathlib.Path(out)
    try:
        ad = json.loads((out / 'rapor.json').read_text(encoding='utf-8'))['meta'].get('dosya_adi')
    except Exception:  # noqa: BLE001
        ad = None
    f = out / f'{ad}{ext}' if ad else None
    return f if f and f.exists() else out / f'rapor{ext}'


def guncel_mi(out, yollar, model_anahtari, excel=True, pdf=True, kok=None):
    """out/rapor.json imzası güncelse True (istenen biçimler, PDF ve/veya Excel, yerinde olmalı)."""
    out = pathlib.Path(out)
    try:
        m = json.loads((out / 'rapor.json').read_text(encoding='utf-8'))['meta']
    except Exception:  # noqa: BLE001
        return False
    return (not pdf or rapor_dosya(out, '.pdf').exists()) and (not excel or rapor_dosya(out, '.xlsx').exists()) \
        and m.get('imza') == imza(yollar, model_anahtari, pathlib.Path(kok) if kok else None)


SCHEMA = """
CREATE TABLE IF NOT EXISTS dosya(yol TEXT PRIMARY KEY, boyut INT, mtime REAL, sha TEXT, grup TEXT, alan TEXT, pano TEXT,
    ad TEXT, tarih TEXT, kimlik TEXT, eslesme TEXT, okuma_notu TEXT);
CREATE INDEX IF NOT EXISTS dosya_sha ON dosya(sha);
CREATE TABLE IF NOT EXISTS analiz(sha TEXT PRIMARY KEY, anahtar TEXT, olusma TEXT, hiza TEXT, supheli INT, tmin REAL, tmax REAL,
    eleman INT, notlar TEXT);
CREATE TABLE IF NOT EXISTS olcum(sha TEXT, no INT, tur TEXT, eleman TEXT, tmax REAL, dt REAL, sev TEXT, aciklama TEXT);
CREATE INDEX IF NOT EXISTS olcum_sha ON olcum(sha);
CREATE INDEX IF NOT EXISTS olcum_ara ON olcum(tur, sev, tmax);
CREATE TABLE IF NOT EXISTS rapor(ad TEXT PRIMARY KEY, kapsam TEXT, olusma TEXT, cekim INT, acil INT, oncelikli INT, izle INT);
CREATE TABLE IF NOT EXISTS rapor_oge(rapor TEXT, sha TEXT);
CREATE INDEX IF NOT EXISTS rapor_oge_sha ON rapor_oge(sha);
CREATE TABLE IF NOT EXISTS notlar(id INTEGER PRIMARY KEY AUTOINCREMENT, sha TEXT, etiket TEXT, metin TEXT, olusma TEXT, durum TEXT DEFAULT 'açık');
CREATE INDEX IF NOT EXISTS notlar_sha ON notlar(sha);
"""


def cache_dir(sha):
    return CACHE / sha[:2] / sha


class Index:
    def __init__(self, path=DB):
        OUT.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), timeout=60, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        for dene in range(120):   # ilk açılışta paralel birimler aynı anda WAL'a geçirip tablo kurar; WAL geçişi zaman aşımını beklemez
            try:
                self.db.execute('PRAGMA journal_mode=WAL')
                self.db.executescript(SCHEMA)
                break
            except sqlite3.OperationalError as ex:
                if 'locked' not in str(ex) and 'busy' not in str(ex) or dene == 119:
                    raise
                time.sleep(0.25 + random.random() * 0.25)

    def q(self, sql, args=()):
        return [dict(r) for r in self.db.execute(sql, args)]

    # -- dosyalar
    def file(self, yol, boyut, mtime):
        r = self.db.execute('SELECT * FROM dosya WHERE yol=? AND boyut=? AND mtime=?', (yol, boyut, mtime)).fetchone()
        return dict(r) if r else None

    def put_file(self, yol, boyut, mtime, info):
        self.db.execute('REPLACE INTO dosya VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                        (yol, boyut, mtime, info['digest'], info['group'], info['section'], info['panel'], info['title'],
                         str(info['date'] or ''), info['asset'], info['match'], info['note']))
        self.db.commit()

    # -- analizler
    def analysis(self, sha, key):
        if key.endswith('|hizli'):   # hızlı tarama ayrı dosyada; tam analizin (İnceleme, arama) yerini almaz
            f = cache_dir(sha) / 'analiz_hizli.json'
            an = json.loads(f.read_text(encoding='utf-8')) if f.exists() else None
            return an if an and an.get('surum') == key.split('|')[0] else None
        r = self.db.execute('SELECT anahtar FROM analiz WHERE sha=?', (sha,)).fetchone()
        f = cache_dir(sha) / 'analiz.json'
        if r and r['anahtar'] == key and f.exists():
            return json.loads(f.read_text(encoding='utf-8'))
        return None

    def load_analysis(self, sha):
        f = cache_dir(sha) / 'analiz.json'
        return json.loads(f.read_text(encoding='utf-8')) if f.exists() else None

    def put_analysis(self, sha, key, an):
        d = cache_dir(sha); d.mkdir(parents=True, exist_ok=True)
        if key.endswith('|hizli'):
            (d / 'analiz_hizli.json').write_text(json.dumps(an, ensure_ascii=False, default=str), encoding='utf-8')
            return
        (d / 'analiz.json').write_text(json.dumps(an, ensure_ascii=False, default=str), encoding='utf-8')
        self.db.execute('REPLACE INTO analiz VALUES(?,?,?,?,?,?,?,?,?)',
                        (sha, key, time.strftime('%Y-%m-%d %H:%M'), an['align'], int(an['suspect']), an['tmin'], an['tmax'],
                         len(an['dets']), ' | '.join(an['notes'])))
        self.db.commit()

    def put_measurements(self, sha, rows):
        self.db.execute('DELETE FROM olcum WHERE sha=?', (sha,))
        self.db.executemany('INSERT INTO olcum VALUES(?,?,?,?,?,?,?,?)', [(sha, *r) for r in rows])
        self.db.commit()

    # -- raporlar
    def put_report(self, ad, kapsam, shas, counts):
        self.db.execute('REPLACE INTO rapor VALUES(?,?,?,?,?,?,?)', (ad, kapsam, time.strftime('%Y-%m-%d %H:%M'), len(shas),
                                                                      counts.get('Acil', 0), counts.get('Öncelikli', 0), counts.get('İzle', 0)))
        self.db.execute('DELETE FROM rapor_oge WHERE rapor=?', (ad,))
        self.db.executemany('INSERT INTO rapor_oge VALUES(?,?)', [(ad, s) for s in shas])
        self.db.commit()

    # -- notlar
    def add_note(self, sha, etiket, metin):
        self.db.execute('INSERT INTO notlar(sha, etiket, metin, olusma) VALUES(?,?,?,?)', (sha, etiket, metin, time.strftime('%Y-%m-%d %H:%M')))
        self.db.commit()

    def set_note(self, nid, durum):
        self.db.execute('UPDATE notlar SET durum=? WHERE id=?', (durum, nid)); self.db.commit()
