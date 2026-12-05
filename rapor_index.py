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
import pathlib
import sqlite3
import time

ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / 'ciktilar'
CACHE = OUT / 'onbellek'
DB = OUT / 'index.sqlite'

def imza(yollar, model_anahtari):
    """Rapor imzası: kaynaklardaki IS2 dosyaları (yol, boyut, zaman) + eşik tablosu + rapor kodu + model.
    Rapor klasöründeki rapor.json aynı imzayı taşıyorsa rapor günceldir, yeniden üretilmez."""
    import hashlib
    h = hashlib.sha256(model_anahtari.encode())
    for f in (ROOT / 'config' / 'esik_tablosu.json', ROOT / 'fluke_rapor.py'):
        h.update(f.read_bytes())
    files = set()
    for y in yollar:
        p = pathlib.Path(y)
        files.update([p] if p.is_file() else (q for q in p.rglob('*') if q.suffix.upper() == '.IS2'))
    for f in sorted(files):
        st = f.stat(); h.update(f'{f.as_posix()}|{st.st_size}|{st.st_mtime:.0f};'.encode())
    return h.hexdigest()[:20]


def guncel_mi(out, yollar, model_anahtari):
    """out/rapor.json imzası güncelse True (PDF ve Excel de yerinde olmalı)."""
    out = pathlib.Path(out)
    try:
        m = json.loads((out / 'rapor.json').read_text(encoding='utf-8'))['meta']
    except Exception:  # noqa: BLE001
        return False
    return (out / 'rapor.pdf').exists() and (out / 'rapor.xlsx').exists() and m.get('imza') == imza(yollar, model_anahtari)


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
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript(SCHEMA)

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
