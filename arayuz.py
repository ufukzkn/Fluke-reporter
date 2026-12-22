"""ThermalReporter — yerel arayüz (prototip, 05.12.2026).

Tarayıcıda çalışan küçük yerel uygulama (yalnız bu bilgisayar, 127.0.0.1); ek kütüphane gerekmez.
Veri kaynağı rapor_index (SQLite + analiz önbelleği): her çekim bir kez analiz edilir, raporlar/arama/inceleme indeksten gelir.
Sekmeler:
  Durum      — Excel pano listeleri ↔ arşiv ↔ ortak klasördeki toplu raporlar: tam taramada / hızlı taramada / raporlanmadı / çekim yok.
  Arama      — eleman ölçümleri ve bulgular (fabrika, alan, eleman türü, kritiklik, sıcaklık); sonuçlardan birleşik rapor.
  İnceleme   — çekim bazlı hata ayıklama: tüm tespitler + güven, tepe noktaları, kamera ekranı, hizalama bindirmesi,
               ölçütler; sorun işaretleme (not) ve not kuyruğu.
  Rapor üret — fabrika/alan/pano çoklu seçim → tek PDF + Excel (önbellekteki çekimler saniyeler içinde).
  Raporlar   — üretilmiş raporlar; PDF, Excel, HTML, paylaşım paketi (zip).
  Eşikler    — cihaz bazlı eşik tablosu; kaydedince tüm raporlar yeniden sınıflanır (IS2 okunmaz).
Kullanım: Arayuz.cmd  ya da  .venv-ml/Scripts/python.exe -X utf8 arayuz.py [--arsiv "<2026 KAYITLARI>"] [--port 8770]
"""
from __future__ import annotations

import argparse
import io
import json
import os
import pathlib
import platform
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import unicodedata
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import konsolsuz  # noqa: E402,F401  (alt süreçler konsol penceresi açmasın)
import pano_klasorle  # noqa: E402
import pano_secim  # noqa: E402
import ortak_kayit  # noqa: E402
import termal_pilot as tp  # noqa: E402
from toplu_rapor import pid_canli  # noqa: E402
import toplu_rapor as tr  # noqa: E402
import cpu_sinir  # noqa: E402
import depo  # noqa: E402


def _git_yolu_ekle():
    """git komut yolunda değilse bilinen klasörlerde aranır ve bu sürecin yoluna eklenir (Güncelle, teşhis gönderme; alt
    süreçler de görür). Git kurulu ama yola eklenmemiş bilgisayarda (ör. GitHub Desktop'ın kendi git'i) Güncelle çalışsın."""
    if sys.platform != 'win32' or shutil.which('git'):
        return
    import glob
    yerel = os.environ.get('LOCALAPPDATA', '')
    aday = [os.path.join(os.environ.get(k, ''), 'Git', 'cmd') for k in ('ProgramFiles', 'ProgramFiles(x86)')] \
        + [os.path.join(yerel, 'Programs', 'Git', 'cmd')] \
        + sorted(glob.glob(os.path.join(yerel, 'GitHubDesktop', 'app-*', 'resources', 'app', 'git', 'cmd')), reverse=True)
    for d in aday:
        if os.path.isfile(os.path.join(d, 'git.exe')):
            os.environ['PATH'] = os.environ.get('PATH', '') + os.pathsep + d
            return


_git_yolu_ekle()
from rapor_index import AYAR, Index, OUT, kod_okunur, cache_dir, guncel_mi, konum_adi, klasor_sec, rapor_dosya  # noqa: E402
import rapor_index  # noqa: E402
from urllib.parse import quote  # noqa: E402

ESIK_F = ROOT / 'config' / 'esik_tablosu.json'
PY = sys.executable
# olcum'da elemana bağlanamayan sıcak nokta (eleman metni: "S1 · eleman tanınamadı" vb.)
PANO_DISI = "(o.eleman LIKE '%eleman alanı dışında' OR o.aciklama LIKE '%pano dışı%')"   # bulgu notunda pano dışı olabileceği yazan noktalar
BAGLANAMADI = ("(o.eleman LIKE '%eleman tanınamadı' OR o.eleman LIKE '%eleman alanı dışında' OR o.eleman LIKE '%hizalama yok' "
               "OR o.eleman LIKE '%sıcak nokta' OR o.eleman LIKE '%sıcak bölge')")
SEVQ = "CASE sev WHEN 'Acil' THEN 0 WHEN 'Öncelikli' THEN 1 WHEN 'İzle' THEN 2 ELSE 3 END"
# ADP–Kompanzasyon'da alan klasörü yok (panolar doğrudan grubun altında); alt yapı pano kodunda: OCT-TR23ADP1, U1-TR11ADP3 →
# fabrika (ÖÇT, Ü1, Ü2, Ü3) ve trafo (TR23, TR11). Özet ağacı ve Bulgular filtresi bunları alan / alt alan gibi kullanır (21.12.2026).
ALANQ = ("(CASE WHEN d.grup LIKE 'ADP%' THEN (CASE upper(substr(d.pano,1,instr(d.pano,'-')-1)) WHEN 'OCT' THEN 'ÖÇT' WHEN 'U1' THEN 'Ü1' "
         "WHEN 'U2' THEN 'Ü2' WHEN 'U3' THEN 'Ü3' WHEN 'U4' THEN 'Ü4' ELSE '—' END) ELSE COALESCE((SELECT kanon FROM alan_esle WHERE ham=d.alan), d.alan) END)")
ALTQ = ("(CASE WHEN d.grup LIKE 'ADP%' AND instr(upper(d.pano),'ADP')>instr(d.pano,'-')+1 "
        "THEN upper(substr(d.pano,instr(d.pano,'-')+1,instr(upper(d.pano),'ADP')-instr(d.pano,'-')-1)) ELSE '' END)")

# Aynı alanın farklı yazımları tek alan sayılır: "06- PRES ARKASI … BÖLGESİ" = "6- PRES ARKASI …", "10- PAKETLEMELER" =
# "10- PAKETLEME". Koşul: aynı numara (baştaki 0 sayılmaz) VE adın tamamı aynı ("BÖLGESİ" ile çoğul eki sayılmaz; küçük yazım
# farkı kabul). Yalnız ilk kelimeye bakılmaz: "6- PRES ARKASI" ile "6- PRES HATTI" ayrı kalır. Ad: arşivde en çok geçen yazım.
# Eşleme SQLite'ta geçici tabloda (alan_esle) durur. Python'dan SQL fonksiyonu (create_function) KULLANILMAZ: bağlantı iş
# parçacıkları arasında paylaşılıyor; iki istek aynı anda gelince SQLite kilidi ile GIL birbirini bekliyor, program donuyordu (22.12.2026).
_ALAN_RE = re.compile(r'^\s*0*(\d+)\s*[-–.]\s*(.*)$')


def _alan_parca(a):
    m = _ALAN_RE.match(a or '')
    if not m:
        return None, (a or '').strip()
    k = [re.sub(r'(LER|LAR)$', '', x) for x in m.group(2).upper().replace('İ', 'I').split()]
    return m.group(1), ' '.join(x for x in k if x not in ('BÖLGESI', 'BOLGESI'))


def alan_eslesmesi(satirlar):
    """[(alan, dosya sayısı)] → {ham yazım: gösterilen ad}"""
    import difflib
    kume = []   # [numara, ad, [(sayı, ham)]]
    for a, n in sorted(satirlar, key=lambda r: (-r[1], r[0] or '')):
        no, ad = _alan_parca(a)
        k = next((k for k in kume if k[0] == no and (k[1] == ad or (no and difflib.SequenceMatcher(None, k[1], ad).ratio() >= .88))), None)
        if k is None:
            k = [no, ad, []]; kume.append(k)
        k[2].append((n, a))
    return {a: re.sub(r'^\s*0+(\d)', r'\1', L[0][1] or '') for _, _, L in kume for _, a in L}


class _AlanKanon:
    def __init__(self):
        self.imza = None; self.kilit = threading.Lock()

    def tazele(self, db):
        """dosya tablosundaki yazımlar değiştiyse eşleme tablosunu yeniden kurar."""
        with self.kilit:
            with db.kilit:
                satir = [(r[0], r[1]) for r in db.execute('SELECT alan, COUNT(*) FROM dosya WHERE alan IS NOT NULL GROUP BY alan ORDER BY alan').fetchall()]
            if satir == self.imza:
                return
            with db.islem(kip='DEFERRED'):   # yalnız geçici tablo: ana veritabanının yazma kilidi beklenmez
                db.execute('CREATE TEMP TABLE IF NOT EXISTS alan_esle(ham TEXT PRIMARY KEY, kanon TEXT)')
                db.executemany('INSERT OR REPLACE INTO alan_esle VALUES(?,?)', list(alan_eslesmesi(satir).items()))
            self.imza = satir


ALAN_KANON = _AlanKanon()


def _katla(x):
    """SQL ifadesi: Türkçe büyük/küçük harf farkını kaldırır (SQLite'ın lower() ve LIKE'ı yalnız İngilizce harfleri bilir: "fırın"
    yazınca "FIRIN" bulunmuyordu). I, İ, ı ve i aynı sayılır. Python işlevi bilerek yok, nedeni yukarıda (alan_esle notu)."""
    for a, b in zip('İıÜÖŞĞÇ', 'iiüöşğç'):
        x = f"replace({x},'{a}','{b}')"
    return f'lower({x})'


def metin_kosulu(metin, kolonlar):
    """Arama kutusu → (SQL koşulu, değerler); boşsa (None, []). % ve _ joker değil, düz karakterdir."""
    m = ' '.join(unicodedata.normalize('NFC', metin or '').replace('\u200b', '').replace('\ufeff', '').split())   # sekme, satır sonu, bölünmez boşluk da
    if not m:
        return None, []
    return '(' + ' OR '.join(f"instr({_katla(k)}, {_katla('?')})>0" for k in kolonlar) + ')', [m] * len(kolonlar)


SATIR_SINIR = 30000   # Bulgu listesi ve Çekimler en çok bu kadar satır döndürür; arayüz (arayuz.html SINIR) dolunca söyler

ISLER_F = OUT / '_isler.json'
DURUM_ONB = OUT / '_durum_onbellek.json'   # son arşiv taramasının sonucu: açılışta hemen gösterilir
TOPLU_ONB = OUT / '_toplu_onbellek.json'   # son toplu durum (aynı amaçla)
YAVAS_LOG = OUT / '_yavas_istekler.log'   # teşhis: 3 sn'den uzun süren arayüz istekleri ve uzun süren "meşgul" çizgisi


def is_parcaciklari():
    """Teşhis: sunucunun bütün iş parçacıklarının o anda nerede beklediği (takılmada neyin kilitlendiğini gösterir)."""
    import traceback
    ad = {t.ident: t.name for t in threading.enumerate()}
    out = []
    for tid, fr in sys._current_frames().items():
        yig = traceback.extract_stack(fr)[-6:]
        out.append(f'  [{ad.get(tid, tid)}] ' + ' ← '.join(f'{pathlib.Path(x.filename).name}:{x.lineno} {x.name}' for x in reversed(yig)))
    return '\n'.join(out)


_OLCUM_KILIT = threading.Lock()


def elle_uygula(idx, kok, an, sha, L):
    """Elle eklenen elemanları analize katar (elle.py); IS2'nin arşivdeki ilk bulunan kopyası okunur."""
    import elle
    yol = next((pathlib.Path(kok) / r['yol'] for r in idx.q('SELECT yol FROM dosya WHERE sha=? ORDER BY yol', (sha,)) if (pathlib.Path(kok) / r['yol']).exists()), '')
    return elle.uygula(an, sha, L, yol)


def olcum_tazele(zorla=False):
    """Özet ve Bulgular'ın saydığı olcum tablosunu güncel eşik ve sınıflama koduyla yeniden yazar (21.12.2026).
    Tablo yalnız rapor üretilirken yazılıyordu: eşik ya da sınıflama kodu değişince sayılar eski kalıyor, aynı çekim pano
    görünümünde/PDF'te başka, Özet'te başka sayılıyordu (39 çekim). İmza değişmediyse hiçbir şey yapmaz; IS2 okunmaz."""
    import hashlib
    imza = hashlib.sha256(rapor_index.esik_baytlari() + rapor_index.SURUM_IMZASI + b'|olcum2').hexdigest()[:16]
    f = OUT / '_olcum_imza.txt'
    if not _OLCUM_KILIT.acquire(blocking=False):
        return None
    try:
        try:
            if not zorla and f.read_text(encoding='utf-8').strip() == imza:
                return None
        except OSError:
            pass
        t0 = time.time(); fr = _fr(); idx = Index(); n = 0; yeni = []; import elle; E = elle.hepsi(); kok = ayar_oku().get('arsiv') or ''
        for (sha,) in idx.db.execute('SELECT sha FROM analiz').fetchall():
            try:
                an = json.loads((cache_dir(sha) / 'analiz.json').read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            if an.get('align') == 'atlandi':
                continue
            if sha in E:
                elle_uygula(idx, kok, an, sha, E[sha])
            fr.classify(an); yeni.append((sha, fr.measurement_rows(an))); n += 1
        with idx.db.islem():   # hesap bitince tek kısa işlem: eskiden yazma kilidi bütün hesap boyunca tutuluyor, not kaydı bekliyordu
            for sha, rows in yeni:
                idx.db.execute('DELETE FROM olcum WHERE sha=?', (sha,))
                idx.db.executemany('INSERT INTO olcum VALUES(?,?,?,?,?,?,?,?)', [(sha, *r) for r in rows])
        idx.db.close()
        f.write_text(imza, encoding='utf-8')
        yavas_kaydet(f'OLCUM {n} çekim güncel eşiklerle yeniden sınıflandı ({time.time() - t0:.0f} s)')
        return n
    except Exception as e:  # noqa: BLE001
        yavas_kaydet(f'OLCUM yeniden sınıflama yapılamadı: {e}')
        return None
    finally:
        _OLCUM_KILIT.release()


def onbellek_gb(v=None):
    """Yerel önbellek üst sınırı (GB, Ayarlar › Üretim); varsayılan 4, en az 0,5."""
    try:
        v = float(ayar_oku().get('onbellek_gb', 4) if v is None else v)
        return round(min(500.0, max(0.5, v)), 1) if v == v else 4.0
    except (TypeError, ValueError):
        return 4.0


def onbellek_boyut():
    from rapor_index import CACHE
    top = gorsel = 0
    for r, _, _ in os.walk(CACHE):
        try:
            for e in os.scandir(r):
                if e.is_file():
                    b = e.stat().st_size; top += b; gorsel += b if e.name.endswith('.jpg') else 0
        except OSError:
            continue
    return {'gb': top / 1e9, 'gorsel_gb': gorsel / 1e9}


def edge_temizle(neden):
    """Geride kalan görünmez Edge'leri kapatır; yalnız bir şey kapandıysa günlüğe yazar."""
    import edge_temizlik
    d = edge_temizlik.temizle()
    if d['kalmis']:
        yavas_kaydet(f"EDGE temizliği ({neden}): {d['kalmis']} kalmış Edge, {d['kalmis_surec']} süreç kapatıldı, ≈{d['kalmis_mb']} MB; kullanımda {d['kullanimda']}")
    return d


def edge_bekci(ara=600, bitis=90, bak=15):
    """Açılışta, 10 dakikada bir ve her rapor üretiminden `bitis` sn sonra (biten, iptal edilen ya da çöken). Bekleme, Edge'in kendi
    kapanması (15-40 sn) için; art arda biten klasörlerde süre baştan sayılır, temizlik son bitenden sonra bir kez çalışır."""
    import edge_temizlik
    once, is_sonu, tur = set(), None, 0.0
    while True:
        try:
            simdi = edge_temizlik.uretenler(); t = time.monotonic()
            if once - simdi:
                is_sonu = t + bitis
            once = simdi
            if is_sonu and t >= is_sonu:
                edge_temizle('rapor bitti'); is_sonu, tur = None, t + ara
            elif t >= tur:
                edge_temizle('kendiliğinden'); tur = t + ara
        except Exception as ex:  # noqa: BLE001
            yavas_kaydet(f'EDGE temizliği yapılamadı: {type(ex).__name__}: {ex}'); tur = time.monotonic() + ara
        time.sleep(bak)


def onbellek_bakim(guncel, ortak=None, gun=30, sinir=None, zorla=False):
    """Yerel analiz önbelleği temizliği (20.12.2026; günde en çok bir kez). guncel: şu anki arşivdeki çekimlerin sha'ları.
    1) Arşivde olmayan ve `gun` gündür yazılmamış çekimler (ör. yıl değişince geçen yılınkiler): analiz sonucu ortak analiz
       arşivinde (`ortak`) varsa klasörü bütünüyle, yoksa yalnız görüntüleri silinir (JSON küçük; tek kopyası kaybolmasın).
       Görüntüler gerekirse IS2'den yeniden çıkarılır.
    2) Önbellek yine `sinir` baytı aşıyorsa en eski çekimlerin görüntüleri (JSON değil) silinir."""
    from rapor_index import CACHE
    sinir = onbellek_gb() * 1e9 if sinir is None else sinir
    isaret = OUT / '_onbellek_bakim.json'
    try:
        if not zorla and time.time() - json.loads(isaret.read_text(encoding='utf-8')).get('t', 0) < 86400:
            return None
    except (OSError, ValueError):
        pass
    if not CACHE.is_dir() or not guncel:
        return None
    ortakta = {'analiz_hizli.json': set(), 'analiz.json': set()}   # ortak arşivde sonucu olan çekimler, tür başına
    try:   # hızlı ve tam ayrı: yalnız hızlısı ortakta olan çekimin yereldeki tam analizi silinmesin (20.12.2026)
        for k in (os.scandir(ortak) if ortak and pathlib.Path(ortak).is_dir() else []):
            if k.is_dir():
                try:
                    anahtar = (pathlib.Path(k.path) / '_anahtar.txt').read_text(encoding='utf-8').strip()
                except OSError:
                    continue   # anahtarı bilinmeyen klasör sayılmaz (silme yönünde hata yapılmasın)
                tur = 'analiz_hizli.json' if anahtar.endswith('|hizli') else 'analiz.json'
                ortakta[tur] |= {e.name[:-5] for e in os.scandir(k.path) if e.name.endswith('.json') and not e.name.startswith('_')}
    except OSError:
        ortakta = {'analiz_hizli.json': set(), 'analiz.json': set()}
    esik = time.time() - gun * 86400; silinen = 0; gorsel = 0; kalan = []
    for ust in list(CACHE.iterdir()):
        if not ust.is_dir():
            continue
        for d in list(ust.iterdir()):
            if not d.is_dir():
                continue
            try:
                m = d.stat().st_mtime
                if d.name not in guncel and m < esik:
                    if all(d.name in ortakta[t] for t in ortakta if (d / t).exists()) and any((d / t).exists() for t in ortakta):
                        shutil.rmtree(d, ignore_errors=True); silinen += 1; continue
                    for f in d.glob('*.jpg'):
                        f.unlink(missing_ok=True); gorsel += 1
                kalan.append((m, d, [(f, f.stat().st_size) for f in d.iterdir() if f.is_file()]))
            except OSError:
                continue
    toplam = sum(b for _, _, fs in kalan for _, b in fs)
    if toplam > sinir:
        for m, d, fs in sorted(kalan, key=lambda x: (x[1].name in guncel, x[0])):   # önce arşivde olmayanlar, sonra en eski
            for f, b in fs:
                if f.suffix == '.jpg':
                    try:
                        f.unlink(); toplam -= b; gorsel += 1
                    except OSError:
                        pass
            if toplam <= sinir:
                break
    try:
        isaret.write_text(json.dumps({'t': time.time(), 'silinen_klasor': silinen, 'silinen_gorsel': gorsel,
                                      'boyut_mb': round(toplam / 1e6)}), encoding='utf-8')
    except OSError:
        pass
    if silinen or gorsel:
        yavas_kaydet(f'BAKIM önbellek: {silinen} eski çekim klasörü, {gorsel} görüntü silindi; kalan {toplam / 1e6:.0f} MB')
    return {'silinen_klasor': silinen, 'silinen_gorsel': gorsel, 'boyut': toplam}


def yavas_kaydet(satir):
    try:
        if YAVAS_LOG.exists() and YAVAS_LOG.stat().st_size > 2_000_000:
            YAVAS_LOG.replace(YAVAS_LOG.with_suffix('.eski.log'))
        with open(YAVAS_LOG, 'a', encoding='utf-8') as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {satir}\n")
    except OSError:
        pass
SIRA_F = OUT / '_toplu_sira.json'   # toplu iş sırası (kalıcı); ortak klasördeki _sira/<bilgisayar>.json kopyası başkalarına bilgi içindir
TORCH_CUDA_URL = 'https://download.pytorch.org/whl/cu128'   # NVIDIA RTX 20xx ve sonrası (RTX 50xx dahil) için CUDA 12.8 derlemesi
ETIKETLER = ['Yanlış alarm', 'Pano dışı (sıcak nokta / eleman pano dışında)', 'Yansıma (parlak yüzey)', 'Sıcaklık şüpheli', 'Kaçırılan sıcak nokta',
             'Eksik eleman (model görmedi)', 'Yanlış eleman / sınıf', 'Hizalama yanlış', 'Görüntü sorunu (bulanık / karanlık / açı)',
             'Yanlış pano / klasör', 'Diğer']


# ---- Notlar ortak klasörde de tutulur (1.5.0): <rapor kökü>/_sistem/notlar/<bilgisayar>.jsonl
# Her bilgisayar yalnız kendi dosyasına ekler (iki bilgisayar aynı dosyaya yazmaz); okurken hepsi birleştirilir.
# Satır: {"tip":"not","uid",...} ya da {"tip":"durum","uid","durum"}. Yerel veritabanı önbellektir; ağ yoksa not yerelde
# kalır (paylasildi=0) ve ortak klasöre ulaşılınca gönderilir.
class NotOrtak:
    def __init__(self, st):
        self.st = st; self.kilit = threading.Lock(); self.okunan = {}; self.olay = {}; self.son = 0.0
        import uuid
        db = st.idx.db; var = {r['name'] for r in st.idx.q('PRAGMA table_info(notlar)')}
        for ad, tur in (('uid', 'TEXT'), ('pc', 'TEXT'), ('paylasildi', 'INTEGER DEFAULT 0'), ('durum_bekler', 'TEXT')):   # durum_bekler: gönderilememiş durum değişikliğinin zamanı
            if ad not in var:
                db.execute(f'ALTER TABLE notlar ADD COLUMN {ad} {tur}')
        eksik = st.idx.q('SELECT id FROM notlar WHERE uid IS NULL')
        if eksik:
            with db.islem():
                db.executemany('UPDATE notlar SET uid=?, pc=? WHERE id=? AND uid IS NULL', [(uuid.uuid4().hex[:16], self.pc(), r['id']) for r in eksik])

    @staticmethod
    def pc():
        return rapor_index.pc_adi()

    def dizin(self):
        return self.st.cikti_kok() / '_sistem' / 'notlar'

    def dosya(self):
        return self.dizin() / (re.sub(r'[^\w.-]', '_', self.pc()) + '.jsonl')

    def _ekle_satir(self, satirlar):
        if not self.st.cikti_kok().parent.is_dir():   # arşiv / rapor kökü yok (seçilmemiş ya da ağ kopuk): yerelde kalsın
            raise OSError('rapor klasörüne ulaşılamıyor')
        d = self.dizin(); d.mkdir(parents=True, exist_ok=True)
        f = self.dosya()
        with open(f, 'ab+') as h:   # yarım kalmış son satır varsa (yazarken ağ koptu) yeni not ona yapışmasın
            h.seek(0, 2); bas = b''
            if h.tell():
                h.seek(-1, 2); bas = b'' if h.read(1) == b'\n' else b'\n'
            h.write(bas + ''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in satirlar).encode('utf-8'))

    def ekle(self, sha, etiket, metin):
        import uuid
        uid = uuid.uuid4().hex[:16]; db = self.st.idx.db
        with db.islem():
            db.execute('INSERT INTO notlar(sha, etiket, metin, olusma, uid, pc, paylasildi) VALUES(?,?,?,?,?,?,0)',
                       (sha, etiket, metin, time.strftime('%Y-%m-%d %H:%M'), uid, self.pc()))
        self.esitle_bekle(.5)   # ortak klasör hızlıysa hemen; yavaşsa arkada sürer, kayıt beklemez
        return uid

    def durum(self, nid, durum):
        db = self.st.idx.db
        with db.islem():
            db.execute('UPDATE notlar SET durum=?, durum_bekler=? WHERE id=?', (durum, time.strftime('%Y-%m-%d %H:%M:%S'), nid))
        self.esitle_bekle(.5)

    def surekli(self, ara=60):
        """Program açıkken arka planda: bekleyen not varsa dakikada bir gönderir, yoksa 5 dakikada bir diğer bilgisayarların
        notlarını alır. Ağ koptuysa ya da yavaşsa kullanıcının hiçbir şey yapması gerekmez."""
        tur = 0
        while True:
            time.sleep(ara); tur += 1
            try:
                bekler = self.st.idx.q('SELECT 1 FROM notlar WHERE paylasildi=0 OR durum_bekler IS NOT NULL LIMIT 1')
                if bekler or tur % 5 == 0:
                    self.esitle(True)
                if tur % 5 == 0:
                    self.st.ortak_tur()
                self.st.elle_esitle()   # başka bilgisayarda eklenen elemanlar burada da işlensin (değişiklik yoksa hiçbir şey yapmaz)
            except Exception as ex:  # noqa: BLE001
                yavas_kaydet(f'NOT arka plan eşitleme hatası: {type(ex).__name__}: {ex}')

    def esitle_bekle(self, sn, zorla=True):
        """Eşitlemeyi arka planda başlatır, en çok sn saniye bekler: yavaş ya da kopuk ağ sayfayı ve kaydı bekletmesin."""
        t = threading.Thread(target=self.esitle, args=(zorla,), daemon=True); t.start(); t.join(sn)

    def esitle(self, zorla=False):
        """Gönderilmemiş yerel notları ve durum değişikliklerini ortak dosyaya yazar, diğer bilgisayarlarınkini yerel veritabanına
        alır. En çok 20 sn'de bir ağa bakar (zorla: hemen). Ağ yoksa yerelde bekler, sonraki eşitlemede yeniden denenir."""
        if not zorla and time.time() - self.son < 20:
            return
        if not self.kilit.acquire(timeout=30 if zorla else 0):
            return
        try:
            self.son = time.time(); db = self.st.idx.db
            if self.st.cikti_kok().parent.is_dir() and not self.dosya().exists():   # rapor klasörü değişti: bu bilgisayarın notları yenisine de yazılsın
                if self.st.idx.q('SELECT 1 FROM notlar WHERE paylasildi=1 AND pc=? LIMIT 1', (self.pc(),)):
                    with db.islem():
                        db.execute('UPDATE notlar SET paylasildi=0 WHERE pc=?', (self.pc(),))
            gon = self.st.idx.q('SELECT id, uid, sha, etiket, metin, olusma, pc, durum, durum_bekler, paylasildi FROM notlar '
                             'WHERE uid IS NOT NULL AND (paylasildi=0 OR durum_bekler IS NOT NULL)')
            if gon:
                L = [{'tip': 'not', **{k: r[k] for k in ('uid', 'sha', 'etiket', 'metin', 'olusma', 'pc')}} for r in gon if not r['paylasildi']]
                L += [{'tip': 'durum', 'uid': r['uid'], 'durum': r['durum'], 'zaman': r['durum_bekler'] or r['olusma'], 'pc': self.pc()}
                      for r in gon if r['durum_bekler'] or (r['durum'] or 'açık') != 'açık']
                self._ekle_satir(L)
                with db.islem():
                    db.executemany('UPDATE notlar SET paylasildi=1 WHERE id=?', [(r['id'],) for r in gon])
                    db.executemany('UPDATE notlar SET durum_bekler=NULL WHERE id=? AND durum_bekler=?', [(r['id'], r['durum_bekler']) for r in gon if r['durum_bekler']])
            d = self.dizin()
            if not d.is_dir():
                return
            yeni = {}; okundu = {}
            for f in sorted(d.glob('*.jsonl')):
                try:
                    st_ = f.stat(); imza = (st_.st_size, st_.st_mtime)
                    if self.okunan.get(str(f)) == imza:
                        continue
                    satirlar = f.read_text(encoding='utf-8', errors='replace').split('\n')   # splitlines olmaz: nottaki U+2028 / U+0085 satırı bölüyordu
                except OSError:
                    continue
                for sat in satirlar:
                    try:
                        x = json.loads(sat)
                    except ValueError:
                        continue
                    if not isinstance(x, dict) or not x.get('uid'):
                        continue
                    if x.get('tip') == 'not' and x.get('sha'):
                        yeni[x['uid']] = x
                    elif x.get('tip') == 'durum':   # durum, notun kendisinden önce okunmuş olabilir: bellekte tutulur
                        o = (str(x.get('zaman') or ''), str(x.get('durum') or 'çözüldü'))
                        self.olay[x['uid']] = max(o, self.olay.get(x['uid'], o), key=lambda t: t[0])
                okundu[str(f)] = imza
            if not okundu:
                return
            yerel = {r['uid']: r for r in self.st.idx.q('SELECT uid, durum, durum_bekler FROM notlar WHERE uid IS NOT NULL')}
            with db.islem():
                db.executemany('INSERT INTO notlar(sha, etiket, metin, olusma, uid, pc, paylasildi) VALUES(?,?,?,?,?,?,1)',
                               [(x['sha'], x.get('etiket') or 'Diğer', x.get('metin') or '', x.get('olusma') or '', u, x.get('pc') or '') for u, x in yeni.items() if u not in yerel])
                db.executemany('UPDATE notlar SET durum=? WHERE uid=? AND durum_bekler IS NULL', [(dd, u) for u, (_, dd) in self.olay.items()])
            self.okunan.update(okundu)
        except OSError:   # ağ yok / klasöre yazılamıyor: yerelde bekler
            pass
        except Exception as ex:  # noqa: BLE001
            yavas_kaydet(f'{time.strftime("%Y-%m-%d %H:%M:%S")} NOT eşitleme hatası: {type(ex).__name__}: {ex}')
        finally:
            self.kilit.release()


AYAR_F = AYAR   # kullanıcı ayarları (arşiv kökü); ciktilar/ Git dışında


def _ag_yolu_(p):
    from rapor_index import _ag_yolu
    return _ag_yolu(p)


PALET_BG = {
    'mevcut': ('#f6f7f9', '#0f1115'),
    'notr':   ('#e7e8ea', '#202225'),
    'sicak':  ('#f2ede4', '#1d1a16'),
    'orman':  ('#eaf1ea', '#0e1d16'),
    'kum':    ('#e9e3d8', '#2a2520'),
}


_AYAR_KILIT = threading.RLock()


def ayar_oku():
    """Ayarlar. Dosya yoksa {}; bozuksa yedeklenir ve günlüğe yazılır (sessizce boş sayılıp ilk kayıtta silinmesin)."""
    with _AYAR_KILIT:
        try:
            t = AYAR_F.read_text(encoding='utf-8')
        except FileNotFoundError:
            return {}
        except OSError:
            time.sleep(0.2)   # başka bir program anlık kilitlemiş olabilir
            try:
                t = AYAR_F.read_text(encoding='utf-8')
            except OSError:
                return {}
        try:
            return json.loads(t)
        except ValueError:
            try:
                yedek = AYAR_F.with_name(AYAR_F.name + time.strftime('.bozuk_%Y%m%d_%H%M%S'))
                shutil.copy2(AYAR_F, yedek); yavas_kaydet(f'AYAR dosyası bozuk, yedeklendi: {yedek.name}')
            except OSError:
                pass
            return {}


def ayar_yaz(**kw):
    # 20.12.2026: eşzamanlı iki kayıt (ya da yazma sırasında okuma) bütün ayarları silebiliyordu: kilit + geçici dosya + os.replace
    with _AYAR_KILIT:
        d = ayar_oku(); d.update(kw); AYAR_F.parent.mkdir(parents=True, exist_ok=True)
        rapor_index.yaz_atomik(AYAR_F, json.dumps(d, ensure_ascii=False, indent=1), 5)


def _git(*a, zaman=90):
    e = dict(os.environ, GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='never')   # depo kapalıysa şifre penceresi açılıp beklemesin
    r = subprocess.run(['git', '-C', str(ROOT), *a], capture_output=True, text=True, encoding='utf-8', errors='replace',
                       timeout=zaman, env=e, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return r.returncode, (r.stdout or '').strip(), (r.stderr or '').strip()


DEPO_KAPALI = ('Açık depo bulunamadı: uygulama final sürümünde. Yeni sürümler ortak klasördeki sürüm paketiyle gelir '
               '(paketin içindeki ThermalReporter_Kurulum.cmd; ayarlar ve önbellek korunur).')


def _depo_kapali(e):   # GitHub deposu private yapıldı / kaldırıldı: oturumsuz erişim bu hatalardan birini verir
    e = e.lower()
    return any(k in e for k in ('repository not found', 'could not read username', 'authentication failed',
                                'terminal prompts disabled', 'error: 403', 'returned error: 401', 'returned error: 403'))


def _git_hata(e):
    if 'dubious ownership' in e:
        return ('Git bu klasöre güvenmiyor (dubious ownership). PowerShell\'de bir kez çalıştırın: '
                f'git config --global --add safe.directory {ROOT.as_posix()}')
    return e.splitlines()[-1] if e else 'bilinmeyen git hatası'


def _kod_imzasi():   # çalışan kodun sürümü: .py dosyalarının değişme zamanları (git olmasa da çalışır)
    return max((f.stat().st_mtime for f in ROOT.glob('*.py')), default=0)


BASLANGIC_KODU = _kod_imzasi()


def surum_no():
    """Kullanıcıya gösterilen sürüm numarası (depo kökündeki SURUM dosyası)."""
    try:
        return (ROOT / 'SURUM').read_text(encoding='utf-8').strip() or '0'
    except OSError:
        return '0'


def _sv(s):   # '1.10.2' → (1, 10, 2): sürümleri sayı olarak karşılaştırmak için
    try:
        return tuple(int(x) for x in str(s).strip().split('.'))
    except ValueError:
        return (0,)


def yenilikler(metin, sonra=None, en_cok=None):
    """YENILIKLER.md → [{'surum', 'tarih', 'maddeler'}], en yeni önce; sonra verilirse yalnız ondan yeni sürümler."""
    import re as _re
    out = []
    for blok in _re.split(r'(?m)^## ', metin or '')[1:]:
        bas, _, govde = blok.partition('\n')
        sv, _, tarih = bas.partition('—')
        sv = sv.strip()
        if sonra is not None and _sv(sv) <= _sv(sonra):
            continue
        out.append({'surum': sv, 'tarih': tarih.strip(), 'maddeler': [x[2:].strip() for x in govde.splitlines() if x.startswith('- ')]})
    out.sort(key=lambda x: _sv(x['surum']), reverse=True)
    return out[:en_cok] if en_cok else out


def program_surumu():
    """Bu kurulumun sürümü: git varsa son commit (kısa kimlik · tarih), yoksa kurulum bilgisinden (sihirbazın yazdığı)."""
    try:
        if shutil.which('git') and (ROOT / '.git').exists():
            k, s, _ = _git('log', '-1', '--format=%h · %cd', '--date=format:%d.%m.%Y %H:%M', zaman=10)
            if k == 0 and s:
                return f'{surum_no()} ({s})'
    except Exception:  # noqa: BLE001
        pass
    try:
        return json.loads((ROOT / 'kurulum_bilgisi.json').read_text(encoding='utf-8')).get('surum', '')
    except Exception:  # noqa: BLE001
        return ''


KURULUM_ACILIS = time.time()


def kisayol_duzelt(masaustu='', programlar='', kayit='HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\FlukeReporter'):
    """Programın adı ThermalReporter oldu (1.5.2). Bu kuruluma ait eski adlı masaüstü / Başlat menüsü kısayolları yeni adla
    yeniden yazılır, Windows Uygulamalar listesindeki ad da değişir. Başka kurulumun kısayoluna dokunulmaz; yeni kısayol
    yazılamazsa eskisi kalır ("Fluke Reporter.cmd" duruyor, çalışmaya devam eder). Bir kez çalışır."""
    if os.name != 'nt' or not (ROOT / 'ThermalReporter.cmd').exists() or \
            (ayar_oku().get('kisayol_ad') == str(ROOT) and not (ROOT / 'Fluke Reporter.lnk').exists()):   # Kur.ps1 hâlâ eski adla koyuyor (o dosya değişince güncelleme paket kurulumu başlatır)
        return
    ps = r"""
$ErrorActionPreference = 'Stop'; $kok = $env:TR_KOK.TrimEnd('\'); $w = New-Object -ComObject WScript.Shell
$m = $(if ($env:TR_MASAUSTU) { $env:TR_MASAUSTU } else { [Environment]::GetFolderPath('Desktop') })
$p = $(if ($env:TR_PROGRAMLAR) { $env:TR_PROGRAMLAR } else { [Environment]::GetFolderPath('Programs') })
foreach ($x in @(@($m, $m), @((Join-Path $p 'Fluke Reporter'), (Join-Path $p 'ThermalReporter')), @($kok, $kok))) {
  $l = Join-Path $x[0] 'Fluke Reporter.lnk'
  if (Test-Path -LiteralPath $l) { $e = $w.CreateShortcut($l)
    if ($e.WorkingDirectory.TrimEnd('\') -ieq $kok) {
      New-Item -ItemType Directory -Force $x[1] | Out-Null; $y = Join-Path $x[1] 'ThermalReporter.lnk'; $s = $w.CreateShortcut($y)
      $s.TargetPath = Join-Path $kok 'ThermalReporter.cmd'; $s.WindowStyle = 7; $s.WorkingDirectory = $kok; $s.IconLocation = $e.IconLocation; $s.Save()
      if (Test-Path -LiteralPath $y) { Remove-Item -LiteralPath $l -Force } } }
  if ($x[0] -ne $x[1] -and (Test-Path -LiteralPath $x[0]) -and -not (Get-ChildItem -LiteralPath $x[0] -Force)) { Remove-Item -LiteralPath $x[0] -Force } }
$rk = $env:TR_KAYIT
if ((Test-Path $rk) -and ("$((Get-ItemProperty $rk).InstallLocation)".TrimEnd('\') -ieq $kok)) {
  Set-ItemProperty $rk DisplayName 'ThermalReporter'; Set-ItemProperty $rk Publisher 'ThermalReporter'
  Set-ItemProperty $rk UninstallString ('"' + (Join-Path $kok 'ThermalReporter_Kaldir.cmd') + '"') }
"""
    try:
        r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps], capture_output=True, timeout=60,
                           env=dict(os.environ, TR_KOK=str(ROOT), TR_MASAUSTU=str(masaustu), TR_PROGRAMLAR=str(programlar), TR_KAYIT=kayit),
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if r.returncode == 0:
            ayar_yaz(kisayol_ad=str(ROOT))
        else:
            yavas_kaydet(f'KISAYOL yeni ada geçirilemedi: {r.stderr.decode("cp850", "replace").strip()[:300]}')
    except (OSError, subprocess.SubprocessError):
        pass


def kurulum_kaydi(st):
    """Ortak kayıt: çıktı klasöründeki _kurulumlar/<bilgisayar>_<kullanıcı>.json. Kim, hangi sürümü, nereden (yerel/ağ)
    çalıştırıyor; program açıkken dakikada bir yenilenir (dosyanın değişme zamanı = 'şu an açık' sinyali). Yalnız
    bilgi içindir: hiçbir işi engellemez, başka bilgisayarın kaydına dokunulmaz."""
    surum = program_surumu()
    from rapor_index import ANALIZ_SURUM, RAPOR_SURUM, _ag_yolu
    while True:
        try:
            if st.secili:
                k = st.cikti_kok()   # eski düzendeki dağınık sistem dosyaları _sistem altına (üretim sürüyorsa sonraki turda)
                for x in [k] + [k / ad for ad in st.TOPLU.values()]:
                    try:
                        tr.sistem_tasi(x)
                    except OSError:
                        pass
                d = tr.sis(k) / '_kurulumlar'
                d.mkdir(parents=True, exist_ok=True)
                kul = os.environ.get('USERNAME', '')
                (d / f'{platform.node()}_{kul}.json').write_text(json.dumps({
                    'pc': platform.node(), 'kullanici': kul, 'program': str(ROOT), 'ag_yolu': _ag_yolu(ROOT),
                    'surum': surum, 'rapor_surum': RAPOR_SURUM, 'analiz_surum': ANALIZ_SURUM,
                    'acilis': time.strftime('%d.%m.%Y %H:%M', time.localtime(KURULUM_ACILIS)),
                    'son': time.strftime('%d.%m.%Y %H:%M')}, ensure_ascii=False, indent=1), encoding='utf-8')
        except Exception:  # noqa: BLE001
            pass   # ağ yoksa / yazılamıyorsa sessizce geç: bilgi kaydı
        time.sleep(60)


def kurulumlar(st):
    """Ortak klasördeki kurulum kayıtları (en yeni önce). acik: son 3 dk içinde yenilenmiş."""
    out = []
    d = tr.sis(st.cikti_kok()) / '_kurulumlar' if st.secili else None
    for f in sorted(d.glob('*.json')) if d and d.is_dir() else []:
        try:
            x = json.loads(f.read_text(encoding='utf-8')); yas = tr.simdi(d) - f.stat().st_mtime
            x['acik'] = yas < 180; x['bu'] = x.get('pc') == platform.node() and x.get('kullanici') == os.environ.get('USERNAME', '')
            x['_yas'] = yas; out.append(x)
        except Exception:  # noqa: BLE001
            pass
    out.sort(key=lambda x: x['_yas'])
    return out


ESKI_DALLAR = {'claude/devir-notu', 'old-main', 'antigravity'}   # eski kurulum/deneme dalları: main'e geçiş önerilir


def guncelleme_durum(getir):
    """Uygulama içi güncelleme: dal, son sürüm, sunucuda bekleyen değişiklikler. getir: önce git fetch."""
    import shutil
    if (ROOT / 'PAKET.txt').exists():   # sürüm paketinden kurulum (GitHub kullanılmaz; eski kurulumdan kalan .git olsa da)
        p = (ROOT / 'PAKET.txt').read_text(encoding='utf-8', errors='replace').strip()
        return {'bilgi': f'Bu kurulum sürüm paketinden yapıldı ({p}). Yeni sürüm çıkınca ortak klasördeki yeni paketin içindeki '
                         '"ThermalReporter_Kurulum.cmd" dosyasını çalıştırın; ayarlar ve önbellek korunur.', 'numara': surum_no()}
    if not shutil.which('git') or not (ROOT / '.git').exists():
        try:
            k = json.loads((ROOT / 'kurulum_bilgisi.json').read_text(encoding='utf-8')).get('kaynak', '')
        except Exception:  # noqa: BLE001
            k = ''
        if k:
            return {'hata': f'Bu kurulum git olmadan yapıldı. Güncellemek için {k} klasöründeki "ThermalReporter_Kurulum.cmd" dosyasını yeniden çalıştırın; ayarlar ve önbellek korunur.'}
        return {'hata': 'Bu bilgisayarda git yok; güncelleme için git kurulmalı. Kurmak için Başlat menüsünde "cmd" açıp şunu yazın '
                         '(yönetici izni gerekmez, yalnız bu kullanıcıya kurar): winget install --id Git.Git -e --source winget --scope user '
                         '— sonra programı kapatıp açın.' if not shutil.which('git') else
                'Program git ile kurulmamış (klonlanmamış); uygulama içinden güncellenemez.'}
    if getir:
        k, _, e = _git('fetch', '-q', 'origin')
        if k and _depo_kapali(e) and (y := depo.origin_duzelt(_git)):   # deponun adı değişmiş: yeni adresten sürer
            yavas_kaydet(f'GUNCELLEME depo adresi değişti: {y}')
            k, _, e = _git('fetch', '-q', 'origin')
        if k:
            return {'bilgi': DEPO_KAPALI, 'numara': surum_no()} if _depo_kapali(e) else {'hata': _git_hata(e)}
    k, dal, e = _git('rev-parse', '--abbrev-ref', 'HEAD')
    if k:
        return {'hata': _git_hata(e)}
    _, surum, _ = _git('log', '-1', '--format=%h · %cd · %s', '--date=format:%d.%m.%Y %H:%M')
    k, ust, _ = _git('rev-parse', '--abbrev-ref', '@{u}')
    # Program bulunduğu dalı izler (şirket kurulumu main, geliştirme kopyası dev). Yalnız sunucuda karşılığı olmayan ya da
    # eski deneme dallarındaki kurulumlara main'e geçiş önerilir.
    izle = k == 0 and ust.startswith('origin/') and dal not in ESKI_DALLAR
    r = {'dal': dal, 'surum': surum, 'ana': dal if izle else 'main', 'numara': surum_no()}
    try:
        r['notlar'] = yenilikler((ROOT / 'YENILIKLER.md').read_text(encoding='utf-8'), en_cok=3)   # kurulu sürümün son notları
    except OSError:
        r['notlar'] = []
    hedef = ust if izle else 'origin/main'
    _, n, _ = _git('rev-list', '--count', f'HEAD..{hedef}')
    _, yeni, _ = _git('log', '-8', '--format=%cd · %s', '--date=format:%d.%m.%Y', f'HEAD..{hedef}')
    _, degisik, _ = _git('status', '--porcelain', '-uno')
    r.update(geride=int(n or 0), yeniler=yeni.splitlines() if yeni else [], yerel_degisiklik=bool(degisik))
    if r['geride']:   # sunucudaki sürüm numarası ve kurulu sürümden sonraki yenilikler
        _, ys, _ = _git('show', f'{hedef}:SURUM')
        _, ym, _ = _git('show', f'{hedef}:YENILIKLER.md')
        r['yeni_numara'] = ys.strip() or None
        r['gelecek'] = yenilikler(ym, sonra=r['numara'])
    return r


def esik_dogrula(body):
    """Eşikler sayfasından gelen tabloyu denetler: (değerler, hata). Boş/geçersiz kutu 0 olarak kaydediliyordu (20.12.2026)."""
    import math
    try:
        V = rapor_index.esik_degerleri(body)
    except (KeyError, TypeError, AttributeError):
        return None, 'Eşik tablosu eksik geldi; sayfayı yenileyip yeniden deneyin.'
    tr = _fr().TR

    def kontrol(ad, ucl):
        if len(ucl) != 3 or not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and 0 < x < 1000 for x in ucl):
            return f'{ad}: üç sınırın hepsi 0 ile 1000 °C arasında bir sayı olmalı (boş bırakılamaz).'
        if not ucl[0] < ucl[1] < ucl[2]:
            return f'{ad}: sınırlar İzle < Öncelikli < Acil sırasında artmalı.'
    for k, v in V['siniflar'].items():
        h = kontrol('Genel' if k == '_genel' else tr.get(k, k), v['mutlak'])
        if h:
            return None, h
    for g, ad in (('ortam', 'Ortam farkı'), ('benzer', 'Benzer/faz farkı')):
        h = kontrol(ad, [V[g][k] for k in rapor_index.ESIK_SEVIYE])
        if h:
            return None, h
    if set(V['siniflar']) != set(rapor_index.esik_degerleri(rapor_index.esik_yukle())['siniflar']):
        return None, 'Eleman türleri değişmiş; sayfayı yenileyip yeniden deneyin.'
    return V, None


def esik_tasi():
    """Eski sürümde Eşikler kaydı varsayılan dosyaya (Git'te izlenen) yazılıyordu; o değişiklik güncellemeyi engeller.
    Değerler farklıysa kullanıcı dosyasına taşınır, varsayılan dosya Git'teki hâline döner. Sonuç: taşındı mı."""
    k, _, _ = _git('diff', '--quiet', '--', 'config/esik_tablosu.json')
    if not k:
        return False
    try:
        yerel = json.loads(rapor_index.ESIK_VARSAYILAN.read_text(encoding='utf-8'))
        k2, bas, _ = _git('show', 'HEAD:config/esik_tablosu.json')
        if k2:
            return False
        fark = rapor_index.esik_degerleri(yerel) != rapor_index.esik_degerleri(json.loads(bas))
        if fark and not rapor_index.ESIK_KULLANICI.exists():
            rapor_index.yaz_atomik(rapor_index.ESIK_KULLANICI, json.dumps(rapor_index.esik_degerleri(yerel), ensure_ascii=False, indent=1), 5)
    except (OSError, ValueError, KeyError):
        return False
    k3, _, _ = _git('checkout', '--', 'config/esik_tablosu.json')
    return not k3


def guncelle():
    """Bulunduğu dalı (eski deneme dalındaysa main'e geçerek) yalnız ileri sarar (--ff-only); yerel değişiklik varsa dokunmaz."""
    if esik_tasi():   # eski sürümün eşik kaydı güncellemeyi engellemesin
        yavas_kaydet('GUNCELLEME eski eşik kaydı config/esik_kullanici.json dosyasına taşındı')
    d = guncelleme_durum(True)
    if d.get('hata') or d.get('bilgi'):   # paket kurulumu / depo kapalı: güncellenecek bir şey yok
        return {'hata': d.get('hata') or d['bilgi']}
    if d['yerel_degisiklik']:
        return {'hata': 'Program dosyalarında yerel değişiklik var; güvenlik için otomatik güncellenmedi.'}
    _, once, _ = _git('rev-parse', 'HEAD')
    if d['dal'] != d['ana']:
        k, _, e = _git('checkout', d['ana'])
        if k:
            return {'hata': _git_hata(e)}
    k, _, e = _git('pull', '--ff-only', '-q')
    if k:
        return {'hata': _git_hata(e)}
    _, degisen, _ = _git('diff', '--name-only', once, 'HEAD')
    dg = degisen.splitlines()
    try:
        yn = yenilikler((ROOT / 'YENILIKLER.md').read_text(encoding='utf-8'), sonra=d['numara'])
    except OSError:
        yn = []
    return {'ok': True, 'degisen': len(dg), 'kur': any(x in ('requirements.txt', 'Kur.ps1') for x in dg), 'numara': surum_no(), 'gelecek': yn,
            'surum': _git('log', '-1', '--format=%h · %cd · %s', '--date=format:%d.%m.%Y %H:%M')[1]}


_YB_KOD = r'''
import ctypes, socket, subprocess, sys, time
pid, port = int(sys.argv[1]), int(sys.argv[2])
try:   # eski süreç gerçekten bitene kadar (en çok 30 sn)
    k = ctypes.windll.kernel32; h = k.OpenProcess(0x00100000, False, pid)   # SYNCHRONIZE
    if h:
        k.WaitForSingleObject(h, 30000); k.CloseHandle(h)
except Exception:
    time.sleep(3)
t0 = time.time()
while time.time() - t0 < 15:   # kapı (port) boşalana kadar: yoksa yeni süreç "zaten çalışıyor" sanıp eskiye bağlanır
    s = socket.socket()
    try:
        s.bind(('127.0.0.1', port)); s.close(); break
    except OSError:
        s.close(); time.sleep(0.5)
time.sleep(2)   # eski pencerenin tarayıcı bileşeni (WebView2) kapanabilsin: aynı profili iki pencere paylaşınca sayfa bozuluyordu
if sys.argv[3] == '--konsol':   # paket listesi değişti: kurulum görünür bir pencerede çalışır (adımları ve süresi görünür)
    subprocess.Popen(sys.argv[4:], creationflags=0x00000010)   # CREATE_NEW_CONSOLE
else:
    subprocess.Popen(sys.argv[3:])
'''


def yeniden_baslat(port=8770, kur=False):
    """Güncellemeden sonra yeniden başlatma. Yeni süreç, eskisi ve onun penceresi tamamen kapanınca açılır (eskiden sabit
    2 sn bekleniyordu: yavaş bilgisayarda yeni pencere eskisinin kapanmakta olan tarayıcı bileşenine takılıp sekmeler
    karışıyordu; kapatıp açınca düzeliyordu)."""
    hedef = (['--konsol', os.environ.get('COMSPEC', 'cmd.exe'), '/c', str(ROOT / 'Kur.cmd')] if kur else
             [sys.executable, '-X', 'utf8', str(ROOT / 'arayuz.py'), *sys.argv[1:]])
    subprocess.Popen([sys.executable, '-c', _YB_KOD, str(os.getpid()), str(port), *hedef],
                     cwd=str(ROOT), creationflags=getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    def _kapat():
        if ANA_PENCERE is not None:
            try:
                ANA_PENCERE.destroy()   # pencere düzgün kapansın (tarayıcı bileşeni de)
            except Exception:  # noqa: BLE001
                pass
        time.sleep(2.5)
        os._exit(0)
    threading.Timer(0.5, _kapat).start()


ANA_PENCERE = None   # pywebview ana penceresi (uygulama kendi penceresinde açıldıysa)


def klasor_penceresi(baslik, baslangic):
    """Klasör seçme penceresi: seçilen yol, vazgeçilirse '', açılamazsa None. Uygulama pywebview penceresindeyse onun
    yerel penceresi anında açılır; değilse (tarayıcı / Edge kipi) tkinter ayrı süreçte (1–2 sn, antivirüsle daha uzun)."""
    if ANA_PENCERE is not None:
        try:
            import webview
            tur = webview.FileDialog.FOLDER if hasattr(webview, 'FileDialog') else webview.FOLDER_DIALOG
            r = ANA_PENCERE.create_file_dialog(tur, directory=str(baslangic))
            return str(r[0] if isinstance(r, (list, tuple)) else r) if r else ''
        except Exception:  # noqa: BLE001
            pass   # yedek: tkinter
    kod = ('import tkinter as t, tkinter.filedialog as f, sys; r = t.Tk(); r.withdraw(); r.attributes("-topmost", 1); '
           'print(f.askdirectory(title=sys.argv[2], initialdir=sys.argv[1]) or "")')
    r = subprocess.run([PY, '-X', 'utf8', '-c', kod, str(baslangic), baslik], capture_output=True, text=True, encoding='utf-8')
    return None if r.returncode else (r.stdout or '').strip()


def is2_penceresi(baslik, baslangic):
    """IS2 dosyası seçme penceresi (birden çok): seçilen yollar, vazgeçilirse [], açılamazsa None."""
    if ANA_PENCERE is not None:
        try:
            import webview
            tur = webview.FileDialog.OPEN if hasattr(webview, 'FileDialog') else webview.OPEN_DIALOG
            r = ANA_PENCERE.create_file_dialog(tur, directory=str(baslangic), allow_multiple=True, file_types=('Fluke IS2 (*.is2)',))
            return [str(x) for x in r or []]
        except Exception:  # noqa: BLE001
            pass   # yedek: tkinter
    kod = ('import tkinter as t, tkinter.filedialog as f, sys; r = t.Tk(); r.withdraw(); r.attributes("-topmost", 1); '
           'print(*f.askopenfilenames(title=sys.argv[2], initialdir=sys.argv[1], filetypes=[("Fluke IS2", "*.is2")]), sep=chr(10))')
    r = subprocess.run([PY, '-X', 'utf8', '-c', kod, str(baslangic), baslik], capture_output=True, text=True, encoding='utf-8')
    return None if r.returncode else [x for x in (r.stdout or '').splitlines() if x.strip()]


def calisanlar(d):   # bu çıktı klasöründe şu an toplu üretim yapan bilgisayarlar (15 dk yenilenmeyen kayıt bayat)
    out = []
    for f in (tr.sis(d) / '_calisanlar').glob('*.json') if (tr.sis(d) / '_calisanlar').is_dir() else []:
        try:
            if tr.simdi(f.parent) - f.stat().st_mtime < 900:   # sunucu saatiyle (bilgisayarın saati yanlış olabilir)
                x = json.loads(f.read_text(encoding='utf-8'))
                if x.get('pc') == platform.node() and x.get('pid') and not pid_canli(x['pid']):
                    continue   # bu bilgisayarda süreci bitmiş ama kaydı silinememiş (o an okunuyordu): çalışmıyor
                if x.get('pc') and tr.terk_yolu(d, x['pc'], x.get('pid')).exists():
                    continue   # İş yönetiminde terk edilmiş sayıldı
                out.append(x)
        except Exception:  # noqa: BLE001
            pass
    return out


def kilit_bilgi(d):   # programın ESKİ sürümünün _kilit.json'u (paylaşımı bilmez: o çalışırken başlatılmaz); sahipsizse silinir
    return tr.eski_kilit(tr.sis(d) / '_kilit.json')


class State:
    def __init__(self, arsiv):
        self.secili = bool(str(arsiv)) and str(arsiv) != '.'   # kullanıcı bir klasör seçti mi (tahmin yok)
        self.root = arsiv if self.secili else ROOT / '__klasor_secilmedi__'; self.idx = Index(); ALAN_KANON.tazele(self.idx.db); self._tg = {}; self.notort = NotOrtak(self); self.lock = threading.Lock(); self._isler_yukle()
        self.toplu_p = {}; self.toplu_t0 = {}; self.kuyruk_hata = ''
        # Açılış: son taramanın sonucu diskten hemen gelir, güncel tarama arka planda (ağ klasörü yavaşken ekran beklemesin)
        self._rth = None; self._tth = None; self._tl = threading.Lock(); self._toplu_son = None
        self.status, self.kaynak, self.t = [], {}, ''; self._ortak_kilit = threading.Lock()
        self._gorsel_kl = {}; self._gorsel_sira = threading.BoundedSemaphore(4)
        try:
            o = json.loads(DURUM_ONB.read_text(encoding='utf-8'))
            if o.get('root') == str(self.root) and o.get('surum') == 3:
                self.status, self.t = o['status'], o['t']
                self.kaynak = {(g, k): v for g, k, v in o['kaynak']}
        except Exception:  # noqa: BLE001   bozuk / eski önbellek: sessizce yeniden hesaplanır
            pass
        try:
            o = json.loads(TOPLU_ONB.read_text(encoding='utf-8'))
            if o.get('arsiv') == (str(self.root) if self.secili else ''):
                self._toplu_son = o
        except Exception:  # noqa: BLE001
            pass
        self.refresh_arka()
        try:   # toplu iş sırası: biri bitince sıradaki başlar; diskte kalıcı (uygulama yeniden açılınca sürer)
            self.kuyruk = [k for k in json.loads(SIRA_F.read_text(encoding='utf-8')) if k.get('mod') in self.TOPLU]
        except Exception:  # noqa: BLE001
            self.kuyruk = []
        threading.Thread(target=self._kuyruk_isle, daemon=True).start()
        self.sistem = {'denetleniyor': True}
        threading.Thread(target=self.sistem_denetle, daemon=True).start()

    def refresh_arka(self):   # arka planda yeniden tara (zaten taranıyorsa yeniden başlatmaz)
        with self._tl:
            if self._rth is None or not self._rth.is_alive():
                self._rth = threading.Thread(target=self.refresh, daemon=True); self._rth.start()

    @property
    def guncelleniyor(self):
        return self._rth is not None and self._rth.is_alive()

    def toplu_durum_api(self):
        """Arayüz için toplu durum: hesap arka planda; 1,5 sn'de bitmezse son bilinen durum döner (ağ yavaşken ekran donmasın)."""
        with self._tl:
            # son hesap 8 sn'den yeniyse yeniden başlatılmaz: ağdaki arşivde hesap uzun sürer, 3 sn'lik yoklama onu hiç
            # bitmeyen bir döngüye sokuyor ve üstteki "güncelleniyor" çubuğu sürekli dönüyordu (16.12.2026)
            if (self._tth is None or not self._tth.is_alive()) and time.time() - getattr(self, '_toplu_son_t', 0) > 8:
                self._tth = threading.Thread(target=self._toplu_hesapla, daemon=True); self._tth.start()
            th = self._tth
        th.join(1.5)
        if self._toplu_son is None:   # hiç önbellek yok: en çok 10 sn beklenir (ağda hesap dakikalar sürebilir; sayfa askıda kalmasın)
            th.join(10)
        if self._toplu_son is None:   # hâlâ yok: boş durum + "hesaplanıyor"; arayüz 3 sn'de bir yeniden sorar
            return {'modlar': [], 'gruplar': [], 'kuyruk': [], 'birimler': [], 'guncelleniyor': self.guncelleniyor,
                    'hesaplaniyor': True, **self.ayar_ozeti()}
        return {**self._toplu_son, 'guncelleniyor': self.guncelleniyor, 'hesaplaniyor': bool(th and th.is_alive())}

    def _toplu_hesapla(self):
        try:
            r = self.toplu_durum(); self._toplu_son = r; self._toplu_son_t = time.time()
            tr.yaz_atomik(TOPLU_ONB, json.dumps(r, ensure_ascii=False))   # "Yeniden başlat" yazarken keserse yarım dosya kalmasın
        except Exception:  # noqa: BLE001
            if self._toplu_son is None:
                self._toplu_son = {'hata_ic': True, 'modlar': [], 'gruplar': [], 'kuyruk': [], 'birimler': []}

    def tarama_koku(self):
        """Arşiv ağdaysa ve kopyası bu bilgisayarda saklanıyorsa tarama kopyadan yapılır (önce eşitlenir; bu bilgisayarda
        toplu üretim sürüyorsa o zaten eşitlemiştir). Yoksa arşivin kendisi."""
        if not (_ag_yolu_(self.root) and ayar_oku().get('kopya_sakla')):
            return self.root
        ayna = tr.ayna_yolu(self.root)
        if not ayna.is_dir():
            return self.root
        if any(p and p.poll() is None for p in getattr(self, 'toplu_p', {}).values()):
            return ayna
        try:
            return tr.ayna_esitle(self.root, [self.cikti_kok()]) or self.root
        except Exception:  # noqa: BLE001
            return self.root

    def tarama_kaydet(self, sn, kaynak):   # son taramanın süresi: ağdan taramada arayüz bunu tahmin olarak gösterir
        try:
            f = OUT / '_tarama_suresi.json'
            d = json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}
            d[f'{self.root}|{kaynak}'] = round(sn, 1); rapor_index.yaz_atomik(f, json.dumps(d, ensure_ascii=False), 5)
        except (OSError, ValueError):
            pass

    def tarama_bilgi(self):
        """Arayüz notu için: arşiv ağda mı, tarama kopyadan mı yapılacak, aynı yoldan son tarama kaç sn sürdü."""
        ag = bool(self.secili) and _ag_yolu_(self.root)
        kopya = ag and bool(ayar_oku().get('kopya_sakla')) and tr.ayna_yolu(self.root).is_dir()
        try:
            d = json.loads((OUT / '_tarama_suresi.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            d = {}
        return {'ag': ag, 'kopya': kopya, 'son_sn': d.get(f"{self.root}|{'kopya' if kopya else 'ag' if ag else 'yerel'}")}

    def refresh(self):
        import rapor_index
        rapor_index.LISTE_OMUR = 120; rapor_index.liste_temizle()   # arşiv yeniden taranıyor: ağ klasör listeleri tazelenir
        if not self.root.is_dir():   # arşiv bulunamadı (başka bir PC'de farklı yol): uygulama açılır, "Toplu rapor" sekmesinden seçilir
            self.status, self.kaynak, self.t = [], {}, time.strftime('%d.%m.%Y %H:%M:%S')
            return
        diag = []
        t_bas = time.time(); tara = self.tarama_koku()
        books = tp.load_catalogues(tara, diag, yedek=OUT / '_pano_listeleri.json')
        strata, _ = tp.inventory(tara, diag, OUT)
        cek = [(c.path.relative_to(tara).as_posix(), g, f.name) for (g, _), F in strata.items() for f, cs in F.items() for c in cs]
        self._ortak_oku(tara, cek, books)
        sha_of = {r['yol']: r['sha'] for r in self.idx.q('SELECT yol, sha FROM dosya')}
        anl = {r['sha'] for r in self.idx.q("SELECT DISTINCT sha FROM analiz")}; secim = pano_secim.etkin()
        rep = {}
        for r in self.idx.q('SELECT sha, rapor FROM rapor_oge'):
            rep.setdefault(r['sha'], set()).add(r['rapor'])
        panels = {}
        for (g, sec), folders in strata.items():
            for folder, caps in folders.items():
                code = tp.short_code(folder.name, g) or kod_okunur(folder.name)
                rel = folder.relative_to(tara).parts
                kume = {}   # çekimlerin panosu uygulamada seçildiyse o pano, değilse klasörün panosu
                for c in caps:
                    y = c.path.relative_to(tara).as_posix(); s = secim.get(sha_of.get(y))
                    kume.setdefault((s['kod'], s.get('ad') or '') if s and tp.token(s['kod']) != tp.token(code) else (code, ''), []).append(y)
                for (kod_, ad_), ys in kume.items():
                    names = [ad_] if ad_ else sorted(books.get(tp.CATALOGUES.get(g, ''), {}).get(tp.token(kod_), ()))
                    p = panels.setdefault((g, tp.token(kod_)), {'grup': tp.GROUPS[g], 'alan': sec, 'kod': kod_, 'ad': ' ya da '.join(names),
                                                                'yollar': [], 'kaynak': [], 'alan_yol': '/'.join(rel[:-1]) if len(rel) >= 2 else (rel[0] if rel else ''),
                                                                'grup_yol': rel[0] if rel else ''})
                    p['yollar'].append('/'.join(rel)); p['kaynak'] += ys
        for g, cat in tp.CATALOGUES.items():   # listede olup hiç ölçülmemiş panolar
            for tok, names in books.get(cat, {}).items():
                if (g, tok) not in panels:
                    panels[(g, tok)] = {'grup': tp.GROUPS[g], 'alan': '—', 'kod': tok, 'ad': sorted(names)[0], 'yollar': [], 'kaynak': [],
                                        'alan_yol': '', 'grup_yol': ''}
        # toplu raporlar (ortak klasör): panonun klasörü hangi alan raporunda. Özet durumu bunlara göre: Raporlar sekmesinde
        # bu bilgisayarda üretilen raporlar ayrıca p['raporlar']'da listelenir ama durumu belirlemez (16.12.2026)
        toplu = {}
        if self.secili:
            for mod, ad in self.TOPLU.items():
                try:
                    dz = tr.dizin_oku(self.cikti_kok() / ad)
                except Exception:  # noqa: BLE001
                    dz = []
                for x in dz:
                    toplu.setdefault(mod, []).append(x)
        out = []; kaynak = {}
        for (g, tok), p in panels.items():   # anahtar: listede olup ölçülmemiş pano 'kod'unu Excel'deki biçimiyle, ölçülmüş olan
            p['anahtar'] = f'{g}|{tok}'       # klasör adıyla taşır (OCT15006 ↔ OCT-15006); arşiv karşılaştırması bununla yapılır
        for p in panels.values():
            kaynak[(p['grup'], p['kod'])] = p['kaynak']
            n = len(p['kaynak']); rs = [rep.get(sha_of.get(k), set()) for k in p['kaynak']]; r = sum(1 for x in rs if x)
            an = sum(1 for k in p['kaynak'] if sha_of.get(k) in anl)
            tp_ = []
            for mod in ('tam', 'hizli'):
                for x in toplu.get(mod, []):
                    b = tr.birim_of(x)
                    if any(y == b or y.startswith(b + '/') for y in p['yollar']):
                        tp_.append({'mod': mod, 'ad': self.TOPLU[mod], 'yol': x['yol'], 'zaman': x.get('zaman', 0),
                                    'parca': f"{x.get('bolum', 1)}/{x.get('bolumler', 1)}" if x.get('bolumler', 1) > 1 else ''})
            p.update(cekim=n, raporlu=r, analizli=an, raporlar=sorted(set().union(*rs)) if rs else [], toplu=tp_,
                     tam=any(t['mod'] == 'tam' for t in tp_), hizli=any(t['mod'] == 'hizli' for t in tp_),
                     durum='Çekim yok' if n == 0 else 'Tam taramada' if any(t['mod'] == 'tam' for t in tp_)
                     else 'Hızlı taramada' if tp_ else 'Raporlanmadı')
            out.append({k: v for k, v in p.items() if k != 'kaynak'})
        self.status, self.kaynak = sorted(out, key=lambda p: (p['grup'], p['alan'], p['kod'])), kaynak; self.t = time.strftime('%d.%m.%Y %H:%M:%S')
        self._tara = tara; threading.Thread(target=self.ortak_al, daemon=True).start()   # öteki bilgisayarların analizleri
        self.tarama_kaydet(time.time() - t_bas, 'kopya' if tara != self.root else 'ag' if _ag_yolu_(self.root) else 'yerel')
        guncel = {sha_of[k] for (g, k_), v in kaynak.items() for k in (v if isinstance(v, (list, tuple, set)) else []) if k in sha_of}
        if guncel and not getattr(self, '_bakim_basladi', False) and not self._is_suruyor():   # günde bir kez, arka planda; iş varken değil
            self._bakim_basladi = True; self._guncel_sha = guncel
            threading.Thread(target=onbellek_bakim, args=(guncel, self.cikti_kok() / '_sistem' / 'analiz_ortak'), daemon=True).start()
        if not self._is_suruyor():   # sayılar güncel eşik/sınıflamayla (imza değişmediyse anında döner)
            threading.Thread(target=olcum_tazele, daemon=True).start()
        try:   # sonraki açılış bunu hemen gösterir
            rapor_index.yaz_atomik(DURUM_ONB, json.dumps({'surum': 3, 'root': str(self.root), 't': self.t, 'status': self.status,
                                       'kaynak': [[g, k, v] for (g, k), v in kaynak.items()]}, ensure_ascii=False), 5)
        except OSError:
            pass

    # -- bilgisayarlar arasında ortak: pano seçimleri, dosya kaydı, analiz sonuçları (22.12.2026)
    def _sis(self):
        return self.cikti_kok() / '_sistem'

    def _ortak_oku(self, tara, cek, books):
        """Tarama sırasında: ortak pano seçimleri ve dosya kaydı alınır, indeksteki pano adları güncel listeyle eşitlenir."""
        try:
            pano_secim.esitle(self._sis())
        except OSError as ex:
            yavas_kaydet(f'PANO SEÇİMİ eşitlenemedi: {ex}')
        try:
            var = {r['yol'] for r in self.idx.q('SELECT yol FROM dosya')}
            kl = {(tara / y).parent for y, _, _ in cek if y not in var}
            self._okunmamis = {f.relative_to(tara).as_posix(): bm for f, bm in rapor_index.is2_bilgi(kl).items()} if kl else {}
            n = ortak_kayit.dosyalari_al(self.idx, self._sis(), NotOrtak.pc(), self._okunmamis) if kl else 0
            if n:
                yavas_kaydet(f'ORTAK KAYIT {n} çekimin kaydı öteki bilgisayarlardan alındı')
        except Exception as ex:  # noqa: BLE001
            yavas_kaydet(f'ORTAK KAYIT okunamadı: {type(ex).__name__}: {ex}')
        try:
            pano_secim.tazele(self.idx, cek, books)
        except Exception as ex:  # noqa: BLE001
            yavas_kaydet(f'PANO ADI tazelenemedi: {type(ex).__name__}: {ex}')
        self._cek, self._books = cek, books

    def ortak_al(self):
        """Arka planda: öteki bilgisayarların tam analizleri envantere, Bulgular'a ve ana sayfaya girer; bu bilgisayarın dosya kaydı
        paylaşılır. Üretim sürerken yapılmaz (üretim zaten ortak analizleri kullanır)."""
        if not self.secili or not self.root.is_dir() or self._is_suruyor() or not self._ortak_kilit.acquire(blocking=False):
            return 0
        try:
            t0 = time.time(); yollar = [c[0] for c in getattr(self, '_cek', [])]; sha = {r['yol']: r['sha'] for r in self.idx.q('SELECT yol, sha FROM dosya')}
            import elle
            E = elle.hepsi(); n = 0

            def isle(s, an):
                fr = _fr()
                if s in E:
                    elle_uygula(self.idx, self.root, an, s, E[s])
                fr.classify(an)
                return fr.measurement_rows(an)
            with _OLCUM_KILIT:
                n = ortak_kayit.analizleri_al(self.idx, self._sis(), rapor_index.ANALIZ_SURUM, {sha[y] for y in yollar if y in sha}, isle, dur=self._is_suruyor)
            ortak_kayit.paylas(self.idx, self._sis(), NotOrtak.pc(), yollar)
            if n:
                yavas_kaydet(f'ORTAK ANALİZ {n} çekim öteki bilgisayarlardan alındı ({time.time() - t0:.0f} s)'); self.tara_sonra()
            return n
        except Exception as ex:  # noqa: BLE001
            yavas_kaydet(f'ORTAK ANALİZ alınamadı: {type(ex).__name__}: {ex}')
            return 0
        finally:
            self._ortak_kilit.release()

    def ortak_tur(self):
        """Program açıkken 5 dakikada bir: yeni pano seçimi, dosya kaydı ya da analiz geldiyse işlenir."""
        if not hasattr(self, '_cek') or self.guncelleniyor or not self.root.is_dir():
            return
        yeni = pano_secim.esitle(self._sis())
        if getattr(self, '_okunmamis', None):
            yeni = ortak_kayit.dosyalari_al(self.idx, self._sis(), NotOrtak.pc(), self._okunmamis) or yeni
        if yeni:
            pano_secim.tazele(self.idx, self._cek, self._books); self.tara_sonra()
        else:
            self.ortak_al()

    def tara_sonra(self):   # süren tarama varsa o bitince yeniden tara (yeni veri ona yetişmemiş olabilir)
        def calis():
            t = self._rth
            if t is not None and t.is_alive() and t is not threading.current_thread():
                t.join()
            self.refresh_arka()
        threading.Thread(target=calis, daemon=True).start()

    # -- pano seçimi: aynı kodu paylaşan panolar ve yanlış okutulan karekodlar
    def _secim_eksik_oku(self, yollar):   # listede gösterilecek ama hiç okunmamış çekimler (yalnız okunur)
        gr = {y: (g, k) for y, g, k in self._cek}
        try:
            for y in yollar:
                p = self.root / y; st_ = p.stat(); parca = pathlib.PurePosixPath(y).parts
                try:
                    info, _ = tp.read_capture(tp.Capture(p, gr[y][0], parca[-3] if len(parca) >= 4 else '—', gr[y][1]), self.root, self._books, {})
                    self.idx.put_file(y, st_.st_size, st_.st_mtime, info)
                except Exception as ex:  # noqa: BLE001
                    self._secim_bozuk.add(y); yavas_kaydet(f'PANO SEÇİMİ okunamadı {y}: {ex!r}')
            pano_secim.tazele(self.idx, self._cek, self._books)
        except OSError as ex:
            yavas_kaydet(f'PANO SEÇİMİ okuma yarıda kaldı: {ex}')

    def secim_liste(self):
        """Pano seçimi sayfası: hangi çekimlerin panosu belirsiz, adaylar, çekim sırasında önceki / sonraki pano ve varsa tahmin."""
        if not hasattr(self, '_cek'):
            return {'hazir': False, 'gruplar': []}
        B = self._books; S = pano_secim.etkin(); R = {r['yol']: r for r in self.idx.q('SELECT yol, sha, tarih, pano, ad, kimlik FROM dosya')}
        adlar = lambda g, t: sorted(B.get(tp.CATALOGUES.get(g, ''), {}).get(t, ()))
        self._secim_bozuk = getattr(self, '_secim_bozuk', set()); hepsi, eksik, gorulen = [], [], set()
        for y, g, kl in self._cek:
            r = R.get(y); kod = tp.short_code(kl, g) or tp.short_code((r or {}).get('kimlik') or '', g); t = tp.token(kod) if kod else ''
            n = adlar(g, t) if t else []; s = S.get(r['sha']) if r else None
            kq = tp.short_code((r or {}).get('kimlik') or '', g); fark = bool(kod and kq and tp.token(kq) != t)   # klasör başka pano, karekod başka pano diyor
            tur = 'qr' if not kod else 'fark' if fark else 'cakisma' if len(n) > 1 else 'elle' if s else ''
            if not r:
                if tur and y not in self._secim_bozuk:
                    eksik.append(y)
                continue
            if r['sha'] in gorulen:   # aynı dosyanın "(2)" kopyası
                continue
            gorulen.add(r['sha'])
            hepsi.append({'yol': y, 'g': g, 'tok': t, 'kod': kod or kod_okunur(kl), 'kq': kq if fark else '', 'adlar': n, 'tur': tur, 'secim': s, **{k: r[k] for k in ('sha', 'tarih', 'pano', 'ad')}})
        th = getattr(self, '_secim_th', None)
        if eksik and not (th and th.is_alive()):
            self._secim_th = threading.Thread(target=self._secim_eksik_oku, args=(eksik,), daemon=True); self._secim_th.start()
        hepsi.sort(key=lambda x: (x['tarih'] or '', x['yol'].rsplit('/', 1)[-1]))
        L = self.liste(); listede = {t: ' / '.join(a) for t, (g, a) in L.kod.items() if g != '02'}
        cekilen = {x['tok'] for x in hepsi if x['tok']} | {tp.token(x['secim']['kod']) for x in hepsi if x['secim']} | {tp.token(p['kod']) for p in self.status if p['cekim']}
        G = {}; i = 0; komsu = lambda x: {'pano': x['pano'], 'ad': x['ad'], 'saat': (x['tarih'] or '')[11:16], 'gun': (x['tarih'] or '')[:10]} if x else None
        while i < len(hepsi):
            j = i; x = hepsi[i]; ayni = lambda a, b: (a['g'], a['kod'], a['kq'], (a['tarih'] or '')[:10]) == (b['g'], b['kod'], b['kq'], (b['tarih'] or '')[:10])
            while j < len(hepsi) and ayni(hepsi[j], x):
                j += 1
            if x['tur']:
                o = hepsi[i - 1] if i else None; s = hepsi[j] if j < len(hepsi) else None
                gun = lambda k: k if k and (k['tarih'] or '')[:10] == (x['tarih'] or '')[:10] else None
                o, s = gun(o), gun(s)
                on = {tp.token(k['kod'])[:2]: k['kod'].split('-')[0] for k in (o, s) if k and '-' in k['kod']}   # arşivdeki yazım: Ü3-… değil U3-…
                yz = lambda t: on.get(t[:2], pano_klasorle.kod_yaz(t).split('-')[0]) + '-' + pano_klasorle.kod_yaz(t).split('-', 1)[1]
                th_ = [{'kod': yz(t), 'ad': listede[t], 'guclu': gu} for t, gu in pano_secim.tahmin(o and o['kod'], s and s['kod'], listede, cekilen)] if x['tur'] == 'qr' else []
                gr = G.setdefault((x['g'], x['kod'], x['kq']), {'tur': x['tur'], 'kod': x['kod'], 'kq': x['kq'], 'grup': tp.GROUPS[x['g']], 'alan': rapor_index.alan_adi(x['yol'].split('/')[1]) if x['yol'].count('/') >= 3 else '',
                                                       'adaylar': [{'kod': x['kod'], 'ad': a} for a in x['adlar']] if x['tur'] == 'cakisma' else
                                                                  [{'kod': k, 'ad': a} for k, tk in ((x['kod'], x['tok']), (x['kq'], tp.token(x['kq']))) for a in L.kod.get(tk, ('', []))[1]] if x['tur'] == 'fark' else [], 'seri': []})
                gr['seri'].append({'once': komsu(o), 'sonra': komsu(s), 'tahmin': th_,
                                   'cekim': [{'sha': c['sha'], 'dosya': c['yol'].rsplit('/', 1)[-1], 'tarih': (c['tarih'] or '')[:16],
                                              'secim': {k: c['secim'].get(k) for k in ('kod', 'ad', 'pc')} if c['secim'] else None} for c in hepsi[i:j]]})
            i = j
        out = sorted(G.values(), key=lambda g: ({'qr': 0, 'fark': 1, 'cakisma': 2, 'elle': 3}[g['tur']], g['grup'], g['kod']))
        return {'hazir': True, 'okunuyor': len(eksik), 'gruplar': out,
                'bekleyen': sum(1 for g in out if g['tur'] != 'elle' and any(not c['secim'] for s in g['seri'] for c in s['cekim']))}

    def secim_yap(self, b):
        shalar = {str(s) for s in b.get('sha') or []}; kod = str(b.get('kod') or '').strip(); ad = str(b.get('ad') or '').strip()
        R = [r for r in self.idx.q('SELECT yol, sha, pano, grup FROM dosya ORDER BY yol')]; cek = {r['sha']: r['yol'] for r in reversed(R) if r['sha'] in shalar}
        if not cek:
            raise ValueError('Önce çekimleri işaretleyin.')
        if kod:
            L = self.liste(); t, yok = L.coz(kod)
            if not t:
                raise ValueError(f'Pano listelerinde bu kod yok: {yok or kod}')
            adl = L.kod[t][1]
            if ad and ad not in adl:
                raise ValueError(f'{pano_klasorle.kod_yaz(t)} kodunun listedeki adlarından birini seçin.')
            if not ad:
                if len(adl) > 1:
                    raise ValueError(f'{pano_klasorle.kod_yaz(t)} kodu listede {len(adl)} panoda geçiyor; adını da seçin.')
                ad = adl[0]
            kod = next((r['pano'] for r in R if tp.token(r['pano']) == t and tp.short_code(r['pano'], '03')), None) or pano_klasorle.kod_yaz(t)   # arşivdeki yazımı (U3-… / Ü3-…)
        pano_secim.ekle(list(cek.items()), kod, ad)
        if hasattr(self, '_cek'):
            pano_secim.tazele(self.idx, self._cek, self._books)

        def gonder():
            try:
                pano_secim.esitle(self._sis())
            except OSError as ex:
                yavas_kaydet(f'PANO SEÇİMİ sonra gönderilecek: {ex}')
        t = threading.Thread(target=gonder, daemon=True); t.start(); t.join(.7); self.tara_sonra()
        return {'ok': True, 'n': len(cek), 'kod': kod, 'ad': ad}

    # -- sorgular
    # Not hangi bulgu satırına ait: hızlı işaret düğmeleri metne satırın adıyla başlar ("S1 · Klemens #5 yanı (128 °C, …", "Kontaktör #3 (…",
    # eleman listesinden "#3 Kontaktör: …")
    NOT_SATIR = ("n.sha=o.sha AND n.durum='açık' AND (instr(n.metin, CASE WHEN o.tur='_nokta' THEN o.eleman ELSE o.eleman||' #'||o.no END || ' (')=1 "
                 "OR (o.no IS NOT NULL AND instr(n.metin, '#'||o.no||' '||o.eleman||':')=1) "
                 "OR (n.etiket LIKE 'Eksik eleman%' AND o.aciklama LIKE '%eleman elle eklendi%' AND instr(n.metin, 'tür: '||o.eleman||' (')>0))")

    def ara(self, a):
        ALAN_KANON.tazele(self.idx.db)   # yeni taranan alan yazımları da eşlensin
        w, v = ['1=1'], []
        for k, col in (('grup', 'd.grup'), ('alan', ALANQ), ('alt', ALTQ), ('eleman', 'o.eleman')):
            if a.get(k):
                w.append(f'{col}=?'); v.append(a[k])
        if a.get('nokta') == '1':
            w.append("o.tur='_nokta'")
        yer = {'eleman': "o.tur!='_nokta'",   # bulgu nerede: elemanın kendisi mi, elemana bağlanan nokta mı, bağlanamayan nokta mı
               'bagli': "o.tur='_nokta' AND (o.eleman LIKE '% içinde' OR o.eleman LIKE '% yanı' OR o.eleman LIKE '% altında' OR o.eleman LIKE '% üstünde')",
               'taninmadi': "o.tur='_nokta' AND o.eleman LIKE '%eleman tanınamadı'",
               'hizasiz': "o.tur='_nokta' AND o.eleman LIKE '%hizalama yok'",
               'hizli': "o.tur='_nokta' AND (o.eleman LIKE '%sıcak nokta' OR o.eleman LIKE '%sıcak bölge')",
               'pano_disi': PANO_DISI}.get(a.get('yer', ''))
        if yer:
            w.append(f'({yer})')
        if a.get('dtmin'):
            w.append('o.dt>=?'); v.append(float(a['dtmin']))
        if a.get('isaret'):   # elle işaretlenen bulgular: 'var' = herhangi biri, yoksa not kategorisi
            w.append(f"EXISTS(SELECT 1 FROM notlar n WHERE {self.NOT_SATIR}" + ('' if a['isaret'] == 'var' else ' AND n.etiket=?') + ')')
            if a['isaret'] != 'var':
                v.append(a['isaret'])
        s = a.get('sev', '')
        if s == 'b':
            w.append("o.sev!='Normal'")
        elif s in ('Acil', 'Öncelikli'):
            w.append(f"({SEVQ.replace('sev', 'o.sev')}) <= ?"); v.append(0 if s == 'Acil' else 1)
        elif s == 'Normal':
            w.append("o.sev='Normal'")
        elif s in ('=Öncelikli', '=İzle'):   # Özet ağacındaki sayılar tam bu seviyeyi sayar
            w.append('o.sev=?'); v.append(s[1:])
        if a.get('tmin'):
            w.append('o.tmax>=?'); v.append(float(a['tmin']))
        k, d = metin_kosulu(a.get('q'), ('d.pano', 'd.ad', 'o.aciklama', 'd.yol'))
        if k:
            w.append(k); v += d
        sql = (f"SELECT o.*, d.yol, d.grup, {ALANQ} alan, d.pano, d.ad, substr(d.tarih,1,10) tarih, "
               f"(SELECT group_concat(DISTINCT n.etiket) FROM notlar n WHERE {self.NOT_SATIR}) isaret FROM olcum o "
               f"JOIN dosya d ON d.yol=(SELECT MIN(yol) FROM dosya WHERE sha=o.sha) WHERE {' AND '.join(w)} "
               f"ORDER BY {SEVQ.replace('sev', 'o.sev')}, o.tmax DESC LIMIT {SATIR_SINIR}")   # envanterdeki toplamlar da eksiksiz listelensin
        return self.idx.q(sql, v)

    def envanter(self, metin=''):
        """Bulgular › Eleman envanteri: pano ve eleman türü başına adet. Sayılar Bulgu listesi'ndeki 'Elemanın kendisi' satırlarıdır
        (aynı koşullar), böylece sayıya tıklayınca aynı sayıda satır gelir."""
        ALAN_KANON.tazele(self.idx.db)
        w, v = "o.tur!='_nokta'", []
        k, d = metin_kosulu(metin, ('d.pano', 'd.ad', 'o.aciklama', 'd.yol'))
        if k:
            w += f' AND {k}'; v = d
        r = self.idx.q(f"SELECT d.grup, {ALANQ} alan, {ALTQ} alt, d.pano, o.eleman, o.tur, COUNT(*) n, SUM(o.sev!='Normal') b FROM olcum o "
                       f"JOIN dosya d ON d.yol=(SELECT MIN(yol) FROM dosya WHERE sha=o.sha) WHERE {w} GROUP BY 1, 2, 3, 4, 5, 6", v)
        a = self.idx.q("SELECT COUNT(*) n, SUM(hiza!='kabul') h FROM analiz WHERE sha IN (SELECT sha FROM dosya)")[0]
        return {'satir': [[x['grup'], x['alan'], x['alt'] or '', x['pano'], x['eleman'], x['n'], x['b']] for x in r], 'tur': {x['eleman']: x['tur'] for x in r}, 'cekim': a['n'], 'hizasiz': a['h'] or 0}

    def cekimler(self, a):
        w, v = ['1=1'], []
        if a.get('hiza'):
            w.append('a.hiza=?'); v.append(a['hiza'])
        if a.get('supheli') == '1':
            w.append('a.supheli=1')
        if a.get('not') == '1':
            w.append("EXISTS(SELECT 1 FROM notlar n WHERE n.sha=a.sha AND n.durum='açık')")
        if a.get('uyari', '').startswith('not:'):
            w.append("EXISTS(SELECT 1 FROM notlar n WHERE n.sha=a.sha AND n.durum='açık' AND n.etiket=?)"); v.append(a['uyari'][4:])
        elif a.get('uyari') == 'pano_disi':   # programın kendi bulduğu: bulgu notunda "pano dışı olabilir" yazar
            w.append("EXISTS(SELECT 1 FROM olcum o WHERE o.sha=a.sha AND o.sev!='Normal' AND " + PANO_DISI + ")")
        elif a.get('uyari') == 'Kimlik':   # rapor üretilirken eklenen not veritabanında yok; eşleşme durumuna bakılır
            w.append("d.eslesme NOT IN ('', 'Excel eşleşti', 'Uygulamada seçildi')")
        elif a.get('uyari'):
            w.append('a.notlar LIKE ?'); v.append(f"%{a['uyari']}%")
        tani = {   # çekim bazında eleman tanıma: bulguların elemana bağlanıp bağlanamadığı (olcum: tur='_nokta' ve eleman metni)
            'yok': "(a.eleman=0 OR a.hiza!='kabul')",
            'hepsi': "EXISTS(SELECT 1 FROM olcum o WHERE o.sha=a.sha AND o.sev!='Normal') AND NOT EXISTS(SELECT 1 FROM olcum o WHERE o.sha=a.sha AND o.sev!='Normal' AND o.tur='_nokta' AND " + BAGLANAMADI + ")",
            'karisik': "a.eleman>0 AND EXISTS(SELECT 1 FROM olcum o WHERE o.sha=a.sha AND o.sev!='Normal' AND o.tur='_nokta' AND " + BAGLANAMADI + ") AND EXISTS(SELECT 1 FROM olcum o WHERE o.sha=a.sha AND o.sev!='Normal' AND NOT (o.tur='_nokta' AND " + BAGLANAMADI + "))",
            'hicbiri': "EXISTS(SELECT 1 FROM olcum o WHERE o.sha=a.sha AND o.sev!='Normal') AND NOT EXISTS(SELECT 1 FROM olcum o WHERE o.sha=a.sha AND o.sev!='Normal' AND NOT (o.tur='_nokta' AND " + BAGLANAMADI + "))",
        }.get(a.get('tani', ''))
        if tani:
            w.append(f'({tani})')
        if a.get('sev') in ('0', '1', '2'):   # en yüksek seviye: 0 Acil, 1 Öncelikli+, 2 İzle+
            w.append(f"(SELECT MIN({SEVQ}) FROM olcum o WHERE o.sha=a.sha)<=?"); v.append(int(a['sev']))
        elif a.get('sev') == 'yok':   # hiç bulgusu (İzle ve üstü) olmayan çekim
            w.append(f"COALESCE((SELECT MIN({SEVQ}) FROM olcum o WHERE o.sha=a.sha),9)>2")
        k, d = metin_kosulu(a.get('q'), ('d.pano', 'd.ad', 'd.yol'))
        if k:
            w.append(k); v += d
        # öne çıkanlar (ör. sunum örnekleri): ciktilar/_one_cikan.txt, satır başına bir sha; listede en üstte, ★ ile
        try:
            one = [x.strip() for x in (OUT / '_one_cikan.txt').read_text(encoding='utf-8').split() if x.strip()]
        except OSError:
            one = []
        onesql = ('(CASE a.sha ' + ' '.join(f'WHEN ? THEN {len(one) - k}' for k in range(len(one))) + ' ELSE 0 END)') if one else '0'   # dosyadaki sırayla
        v = one + v
        sql = (f"SELECT a.*, {onesql} one, d.yol, d.grup, COALESCE((SELECT kanon FROM alan_esle WHERE ham=d.alan), d.alan) alan, d.pano, d.ad, substr(d.tarih,1,10) tarih, "
               f"(SELECT MIN({SEVQ}) FROM olcum o WHERE o.sha=a.sha) en, "
               f"(SELECT COUNT(*) FROM notlar n WHERE n.sha=a.sha AND n.durum='açık') notsay "
               f"FROM analiz a JOIN dosya d ON d.yol=(SELECT MIN(yol) FROM dosya WHERE sha=a.sha) WHERE {' AND '.join(w)} "
               f"ORDER BY one DESC, notsay DESC, en, d.yol LIMIT {SATIR_SINIR}")
        return self.idx.q(sql, v)

    def ozet(self):
        ALAN_KANON.tazele(self.idx.db)   # yeni taranan alan yazımları da eşlensin
        """Durum sayfasının üst şeridi: önem derecelerine göre bulgu/çekim/pano sayıları, en sıcak Acil'ler, fabrika dağılımı."""
        J = "JOIN dosya d ON d.yol=(SELECT MIN(yol) FROM dosya WHERE sha=o.sha)"
        say = {r['sev']: r for r in self.idx.q(
            f"SELECT o.sev, COUNT(*) bulgu, COUNT(DISTINCT o.sha) cekim, COUNT(DISTINCT d.grup||'|'||d.pano) pano FROM olcum o {J} "
            "WHERE o.sev!='Normal' GROUP BY o.sev")}
        fab = self.idx.q(f"SELECT d.grup, SUM(o.sev='Acil') acil, SUM(o.sev='Öncelikli') oncelikli, SUM(o.sev='İzle') izle FROM olcum o {J} "
                         "WHERE o.sev!='Normal' GROUP BY d.grup ORDER BY d.grup")
        # en sıcak Acil'ler: çekim başına bir satır (en sıcak bulgusu)
        top = self.idx.q(f"SELECT o.sha, MAX(o.tmax) tmax, o.eleman, o.aciklama, d.grup, d.pano, d.ad, d.yol, "
                         f"(SELECT COUNT(*) FROM olcum x WHERE x.sha=o.sha AND x.sev='Acil') n FROM olcum o {J} "
                         f"WHERE o.sev='Acil' AND NOT {PANO_DISI} GROUP BY o.sha ORDER BY tmax DESC LIMIT 5")   # pano dışı olabilecekler kartta ayrıca sayılır
        for sv, x in say.items():
            x['disi'] = self.idx.q(f"SELECT COUNT(*) n FROM olcum o {J} WHERE o.sev=? AND {PANO_DISI}", (sv,))[0]['n']
        # grup → alan (ADP: fabrika) → trafo ağacı: her düğümde Acil / Öncelikli / İzle bulgu sayısı ve pano sayısı
        agac = self.idx.q(f"SELECT d.grup, {ALANQ} alan, {ALTQ} alt, SUM(o.sev='Acil') acil, SUM(o.sev='Öncelikli') oncelikli, "
                          f"SUM(o.sev='İzle') izle, COUNT(DISTINCT d.pano) pano FROM olcum o {J} WHERE o.sev!='Normal' GROUP BY 1, 2, 3")
        return {'say': say, 'fabrika': fab, 'en_sicak': top, 'agac': agac,
                'cekim_analiz': self.idx.q("SELECT COUNT(*) n FROM analiz")[0]['n']}

    def analiz_oku(self, sha):
        """Önbellekteki analiz + elle eklenen elemanlar."""
        import elle
        an = self.idx.load_analysis(sha); L = elle.hepsi().get(sha) if an else None
        return elle_uygula(self.idx, self.root, an, sha, L) if L else an

    def elle_isle(self, sha, metin=''):
        """Elle eklenen eleman kaydedildi ya da kaldırıldı: o çekimin bulguları hemen yeniden yazılır (~0,1 sn; model çalışmaz).
        Döner: kullanıcıya gösterilecek kısa sonuç."""
        import elle
        fr = _fr(); an = self.analiz_oku(sha); L = elle.hepsi().get(sha)
        if not an or an.get('align') == 'atlandi':
            return 'çekim henüz analiz edilmemiş; analiz edilince eklenecek' if L else ''
        fr.classify(an); self.idx.put_measurements(sha, fr.measurement_rows(an))
        with self._elle_kilit:
            s = self._elle_oku(); s.pop(sha, None)
            if L:
                s[sha] = elle.anahtar(L)
            rapor_index.yaz_atomik(self._elle_f(), json.dumps(s), 5)
        if not L:
            return ''
        ks = [i for i, d in enumerate(an['dets']) if d.get('elle')]; e = elle.ayikla(metin)
        if metin and e is None:
            return ''   # yalnız not: türü ya da yeri yok
        k = ks[L.index(e)] if e in L and len(ks) == len(L) else ks[-1] if ks else None
        if k is None:
            return 'çekim dosyasına ulaşılamadı; ulaşılınca eklenecek'
        d = an['dets'][k]; ad = f"{d['ad']} #{k + 1} eklendi"
        if 'tmax' not in d:
            return ad + '; bu çekimde fotoğraf termale hizalanamadığı için sıcaklığı okunamadı'
        n = sum(1 for p in an['spots'] if p.get('sev') and k in (p.get('owner'), p.get('near')))
        return f"{ad} · {d['tmax']:.0f} °C · " + (f'{n} sıcak nokta bu elemana bağlandı' if n else 'yakınında eşik üstü sıcak nokta yok')

    _elle_kilit = threading.RLock()

    def _elle_f(self):
        return OUT / '_elle.json'

    def _elle_oku(self):
        try:
            return json.loads(self._elle_f().read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    def elle_esitle(self):
        """Başka bilgisayarda eklenen / kaldırılan elemanlar: yalnız değişen çekimler işlenir."""
        import elle
        E = {s: elle.anahtar(L) for s, L in elle.hepsi().items()}; son = self._elle_oku()
        for sha in [s for s in set(E) | set(son) if E.get(s) != son.get(s)]:
            self.elle_isle(sha)

    def incele(self, sha):
        fr = _fr()
        an = self.analiz_oku(sha); self._gorsel_hazir(sha)
        if not an:
            return None
        fr.classify(an); fr.foto_notu(an, sha)
        for p in an.get('peaks', []):   # sahipsiz tepe: aynı sütundaki eleman (kablo çıkışı/girişi)
            if p.get('owner') is None and p.get('near') is None and p.get('sira') is None and (h := fr.hat(an, p)):
                p['hat'] = list(h)
        try:   # pano içi (görüntü ortası) parlaklığı: kapı/duvar aydınlık, pano içi karanlık olan çekimlerde de otomatik aydınlatma
            from PIL import Image
            g = Image.open(cache_dir(sha) / 'v.jpg').convert('L'); w, h = g.size
            an['bright_merkez'] = round(sum(g.crop((w // 4, h // 4, 3 * w // 4, 3 * h // 4)).getdata()) / (w * h / 4))
        except Exception:  # noqa: BLE001
            pass
        d = self.idx.q('SELECT * FROM dosya WHERE sha=? ORDER BY yol', (sha,))
        self.notort.esitle_bekle(.7, zorla=False)   # başka bilgisayarlarda alınan notlar da görünsün
        return {'an': an, 'dosya': d, 'turler': {k: v for k, v in fr.TR.items() if not k.endswith('_row') and k != 'unknown'}, 'notlar': self.idx.q('SELECT * FROM notlar WHERE sha=? ORDER BY id DESC', (sha,)),
                'raporlar': [r['rapor'] for r in self.idx.q('SELECT DISTINCT rapor FROM rapor_oge WHERE sha=?', (sha,)) if (OUT / r['rapor']).is_dir()],
                'etiketler': ETIKETLER, 'kamera_doymus': fr.kamera_doymus(an, sha)}

    def pano(self, grup, kod):
        """Rapor üretmeden pano görünümü: panonun çekimleri, güncel eşiklerle bulgular (analiz önbellekten)."""
        info = next((p for p in self.status if p['grup'] == grup and p['kod'] == kod), None) \
            or next((p for p in self.status if p['grup'] == grup and tp.token(p['kod']) == tp.token(kod)), None)
        if not info:
            return None
        fr = _fr(); shots, seen = [], set()
        for yol in self.kaynak.get((grup, info['kod']), []):
            d = self.idx.q('SELECT * FROM dosya WHERE yol=?', (yol,))
            sha = d[0]['sha'] if d else None
            if sha and sha in seen:
                continue
            seen.add(sha)
            an = self.analiz_oku(sha) if sha else None
            rec = {'yol': yol, 'dosya': pathlib.Path(yol).name, 'sha': sha, 'tarih': (d[0]['tarih'] or '')[:16] if d else '', 'analiz': bool(an), 'ad': d[0]['ad'] if d else ''}
            if an:
                self._gorsel_hazir(sha)
                fr.classify(an); fr.foto_notu(an, sha)
                rec.update(align=an['align'], amb=an['amb'], tmax=an['tmax'], findings=an['findings'],
                           notes=an['notes'], ekran=fr.ekran_mi(an, sha))
            shots.append(rec)
        shots.sort(key=lambda r: (min((fr.SEV_ORDER[f['sev']] for f in r.get('findings', [])), default=3), r['dosya']))
        return {'pano': info, 'cekimler': shots, 'aksiyon': fr.AKSIYON}

    def analiz_tek(self, yol):
        """Tek çekimi rapor üretmeden analiz et (önbelleğe yazar). Döner: sha ya da hata metni."""
        yol = str(yol)
        if not any(yol in v for v in self.kaynak.values()):
            raise ValueError('bilinmeyen çekim')
        r = subprocess.run([PY, '-X', 'utf8', str(ROOT / 'fluke_rapor.py'), yol, '--kok', str(self.root), '--yalniz-analiz', '--isci', '1'],
                           cwd=self.root, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=300, env=self.alt_env(),
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        sat = next((l for l in r.stdout.splitlines() if l.startswith('ANALIZ ')), '')
        sha = sat.split()[1] if len(sat.split()) > 1 else None
        if not sha:
            raise ValueError('analiz başarısız: ' + (r.stdout + r.stderr).strip().splitlines()[-1][:200] if (r.stdout + r.stderr).strip() else 'analiz başarısız')
        return sha

    def rimg(self, sha, t):
        """Rapor görseli (sade, güncel eşiklerle)."""
        fr = _fr(); an = self.analiz_oku(sha)
        if not an:
            return None
        self._gorsel_hazir(sha); fr.classify(an); v, th, _ = fr.draw_images(an, sha)
        b = io.BytesIO(); (v if t == 'v' else th).save(b, 'JPEG', quality=80); return b.getvalue()

    def tgrid(self, sha):
        """Çekimin sıcaklık matrisi (sensör çözünürlüğü, °C×10, int16, base64): canlı °C okuma ve palet için. Bellekte önbelleklenir."""
        if sha in self._tg:
            return self._tg[sha]
        d = self.idx.q('SELECT yol FROM dosya WHERE sha=? ORDER BY yol LIMIT 1', (sha,))
        if not d or not (self.root / d[0]['yol']).exists():
            return None
        import base64
        import numpy as np
        T, _ = _fr().is2_temp.temperature(str(self.root / d[0]['yol']))
        h, w = T.shape[0] // 2 * 2, T.shape[1] // 2 * 2
        T = T[:h, :w].reshape(h // 2, 2, w // 2, 2).mean((1, 3))
        q = np.clip(np.round(T * 10), -32768, 32767).astype('<i2')
        r = {'w': int(q.shape[1]), 'h': int(q.shape[0]), 'lo': float(np.percentile(T, 1)), 'hi': float(T.max()),
             'd': base64.b64encode(q.tobytes()).decode()}
        if len(self._tg) > 40:
            self._tg.pop(next(iter(self._tg)))
        self._tg[sha] = r
        return r

    def _gorsel_hazir(self, sha):
        """Önbellek bakımı görüntüleri silmiş olabilir (yalnız JSON kalır): eksikse IS2'den (modelsiz, ~0,5 s) yeniden çıkarır."""
        if not sha or all((cache_dir(sha) / f'{t}.jpg').exists() for t in 'vkt'):
            return
        with self._tl:
            kl = self._gorsel_kl.setdefault(sha, threading.Lock())
        with kl, self._gorsel_sira:   # sayfa aynı çekimin iki görselini birlikte ister: ikinci istek yarım dosya okumasın; en çok 4 çekim birden
            try:
                yol = None if all((cache_dir(sha) / f'{t}.jpg').exists() for t in 'vkt') else \
                    next((self.root / x['yol'] for x in self.idx.q('SELECT yol FROM dosya WHERE sha=?', (sha,)) if (self.root / x['yol']).exists()), None)
                if yol:
                    _fr().gorsel_tamamla(sha, yol)
            except Exception as ex:  # noqa: BLE001
                yavas_kaydet(f'GÖRSEL çıkarılamadı {sha[:12]}: {type(ex).__name__}: {ex}')

    def cimg(self, sha, t, ayd=False):
        """Önbellekteki temel görseller (v: fotoğraf, t: termal, k: kamera ekranı); ayd=True: karanlık fotoğraf yalnız gösterim
        için aydınlatılır (CLAHE + gamma). Model tespiti her zaman ham fotoğrafta yapılır."""
        f = cache_dir(sha) / f'{t}.jpg'
        if t in ('v', 't', 'k'):
            self._gorsel_hazir(sha)
        if t not in ('v', 't', 'k') or not f.exists():
            return None
        if not ayd or t != 'v':
            return f.read_bytes()
        import cv2
        import numpy as np
        im = cv2.imdecode(np.fromfile(str(f), np.uint8), cv2.IMREAD_COLOR)
        lab = cv2.cvtColor(im, cv2.COLOR_BGR2LAB)
        lab[..., 0] = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(lab[..., 0])
        im = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
        im = cv2.LUT(im, np.array([255 * (i / 255) ** 0.75 for i in range(256)], np.uint8))
        return cv2.imencode('.jpg', im, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()

    def dimg(self, sha, t):
        fr = _fr(); self._gorsel_hazir(sha)
        an = self.analiz_oku(sha); d = self.idx.q('SELECT yol FROM dosya WHERE sha=? LIMIT 1', (sha,))
        if not an:
            return None
        fr.classify(an)
        ims = fr.debug_images(an, sha, (self.root / d[0]['yol']) if d and t == 'o' else None)
        im = ims.get(t)
        if im is None:
            return None
        b = io.BytesIO(); im.save(b, 'JPEG', quality=85); return b.getvalue()

    # -- işler (diskte kalıcı: ciktilar/_isler.json; uygulama kapanıp açılsa da görünür ve devam ettirilebilir)
    def _isler_yukle(self):
        try:
            self.jobs = {j['id']: j for j in json.loads(ISLER_F.read_text(encoding='utf-8'))}
            for j in self.jobs.values():   # kopyalama sürerken uygulama kapanmıştı: iş yarıda, Devam ile yeniden başlar
                if j.get('durum') == 'kopyalaniyor':
                    j['durum'] = 'yarim'
        except Exception:  # noqa: BLE001
            self.jobs = {}
        self.procs, self.hiz, self.kaldirilan = {}, {}, {}

    _isler_kilit = threading.Lock()

    def _isler_yaz(self):
        sirali = sorted(self.jobs.values(), key=lambda j: j['id'], reverse=True)   # en yeni 60 iş + süren/duraklatılmış olanların hepsi
        keep = sirali[:60] + [j for j in sirali[60:] if j.get('durum') in ('calisiyor', 'duraklatiliyor', 'duraklatildi', 'kopyalaniyor', 'yarim')]
        with self._isler_kilit:   # birden çok iş parçacığı yazar; atomik: çökme ya da kapanış yarım dosya bırakmasın
            tr.yaz_atomik(ISLER_F, json.dumps(keep, ensure_ascii=False, indent=1))

    YEREL_TOPLU = 'Klasör raporları'   # Raporlar sekmesinde "klasörlere göre böl": ciktilar/<bu>/<konum>/<tür>/... (yalnız bu bilgisayar)

    def start_bol(self, yollar, kapsam, ensemble, zorla, cihaz, hizli, pdf, excel, jid=None):
        """Seçimi kaynak klasör yapısını koruyarak alan klasörü başına ayrı raporlara böler (toplu üretim motoru), ama
        çıktı ortak klasöre değil bu bilgisayardaki ciktilar/Klasör raporları altına yazılır. Ağdaki arşivde önce yerel kopya."""
        for y in yollar:
            if not (self.root / y).resolve().is_relative_to(self.root.resolve()) or not (self.root / y).is_dir():
                raise ValueError('geçersiz klasör: ' + y)
        kon = {(p['grup'], p['alan'], p['kod']) for p in self.status for py in p['yollar'] for y in yollar
               if py == y or py.startswith(y.rstrip('/') + '/') or y.startswith(py + '/')}
        tek_k = pathlib.PurePosixPath(str(yollar[0]).replace('\\', '/').strip('/')).name if len(yollar) == 1 else ''   # tek klasör seçildiyse onun adı (ör. 02-ADP-KOMPANZASYON)
        ad = (kapsam or tek_k or (konum_adi(kon) if kon else 'Seçim')).replace('/', '-').replace('\\', '-').strip() or 'Seçim'
        mod = 'hizli' if hizli else 'tam'
        ilk = (self.jobs.get(jid) or {}).get('basla_ilk') or (self.jobs.get(jid) or {}).get('basla') if jid else None   # Devam et
        jid = jid or str(int(time.time() * 1000))
        kok_h = self.tek_kok() / self.YEREL_TOPLU / ad; out = OUT / '_bol' / jid; out.mkdir(parents=True, exist_ok=True)
        cmd = [PY, '-X', 'utf8', str(ROOT / 'toplu_rapor.py'), *yollar, '--arsiv', str(self.root), '--hedef', str(kok_h),
               '--cihaz', cihaz, '--is-adi', 'bol_' + jid, '--liste-adi', ad] + ([] if hizli else ['--tam'] + (['--ensemble'] if ensemble else [])) \
            + (['--zorla'] + (['--en-erken', str(ilk)] if ilk else []) if zorla else []) + ([] if pdf else ['--pdfsiz']) + ([] if excel else ['--excelsiz']) \
            + (['--yerel-kopya'] if self.yerel_kopya_acik() else []) + ['--max-mb', str(self.bicim_ayar()['max_mb'])]
        j = {'id': jid, 'tur': 'bol', 'basla_ilk': ilk or time.time(), 'rapor': f'{self.YEREL_TOPLU}/{ad}/{self.TOPLU[mod]}', 'hedef': str(kok_h / self.TOPLU[mod]),
             'kapsam': (kapsam or ad) + ' · klasörlere bölünmüş', 'yollar': yollar, 'ensemble': ensemble, 'hizli': hizli, 'analiz': False,
             'zorla': zorla, 'cihaz': cihaz, 'pdf': pdf, 'excel': excel, 'bol': True, 'basla': time.time(), 'log': str(out / 'uretim.log')}
        self._surec_baslat(jid, j, cmd, out, 'w')
        return jid

    def start(self, yollar, kapsam, ensemble, zorla=False, cihaz='oto', jid=None, hizli=False, analiz=False, pdf=True, excel=True, parca=False, ad=''):
        if not (pdf or excel):
            raise ValueError('PDF ve Excel ikisi birden kapatılamaz; en az birini seçin.')
        for y in yollar:
            if not (self.root / y).resolve().is_relative_to(self.root.resolve()) or not (self.root / y).exists():
                raise ValueError('geçersiz yol: ' + y)
        if not self.status and self.guncelleniyor:   # ilk açılış, önbellek yok: rapor adı için taramanın bitmesi beklenir
            self._rth.join()
        # klasör adı konumdan: seçilen yolların kapsadığı panolar (grup, alan, kod)
        kon = {(p['grup'], p['alan'], p['kod']) for p in self.status for py in p['yollar'] for y in yollar
               if py == y or py.startswith(y.rstrip('/') + '/') or y.startswith(py + '/')}
        abs_y = [str((self.root / y).resolve()) for y in yollar]
        jid = jid or str(int(time.time() * 1000))
        ek = ''
        if analiz:   # yalnız analiz: rapor klasörü açılmaz, iş günlüğü ciktilar/_analiz altında
            out = OUT / '_analiz' / jid; name = '_analiz/' + jid; hizli = False
        else:
            ad = ' '.join(''.join('-' if c in '\\/:*?"<>|' else ' ' if ord(c) < 32 else c for c in (ad or '')).split())[:80].strip(' .')   # önce kes, sonra kırp (Windows sondaki boşluğu/noktayı atar)
            if ad.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}:
                ad += ' raporu'   # Windows'ta klasör adı olamaz
            kok_ad = (ad or (konum_adi(kon) if kon else 'Seçim')) + (' - hızlı tarama' if hizli else '')
            mesgul = {x['rapor'] for x in self.jobs.values() if x.get('durum') in ('calisiyor', 'duraklatiliyor', 'kopyalaniyor', 'duraklatildi', 'yarim')
                      and set(x.get('yollar') or []) != set(yollar)}   # aynı adlı klasörü başka seçimin süren/yarım işi tutuyor
            out = klasor_sec(kok_ad, abs_y, self.root, mesgul); name = out.name
            ek = name[len(kok_ad):]   # aynı adla başka seçim varsa klasöre eklenen " (abc123)": dosya adına da (PDF'ler tek yerde toplanınca çakışmasın)
        mkey = 'hizli' if hizli else ('A_v12_tum+A_v13L+A_v15' if ensemble else 'A_v12_tum')
        j = {'id': jid, 'rapor': name, 'kapsam': kapsam or name, 'yollar': yollar, 'ensemble': ensemble, 'hizli': hizli, 'analiz': analiz,
             'zorla': zorla, 'cihaz': cihaz, 'pdf': pdf, 'excel': excel, 'parca': parca, 'ad': ad, 'basla': time.time(), 'log': str(out / 'uretim.log')}
        mmb = self.bicim_ayar()['max_mb'] if parca and pdf and not analiz else 0
        if not zorla and not analiz and guncel_mi(out, abs_y, mkey, excel, pdf, self.root) and not rapor_index.parca_eksik(out, mmb):
            j.update(durum='guncel', bitis=time.time())
            self.jobs[jid] = j; self._isler_yaz()
            threading.Thread(target=self.teslim, args=(j,), daemon=True).start()   # klasör sonradan değiştiyse oraya da kopyalanır
            return jid
        out.mkdir(parents=True, exist_ok=True)
        (out / 'kaynaklar.txt').write_text('\n'.join(yollar), encoding='utf-8')
        (out / '_duraklat').unlink(missing_ok=True)
        cmd = [PY, '-X', 'utf8', str(ROOT / 'fluke_rapor.py'), '--liste', str(out / 'kaynaklar.txt'), '--cikti', str(out),
               '--kok', str(self.root), '--kapsam', kapsam or (yollar[0] if len(yollar) == 1 else f'{len(yollar)} seçim'), '--cihaz', cihaz] \
            + (['--hizli'] if hizli else ['--ensemble'] if ensemble else []) + (['--zorla'] if zorla else []) + (['--yalniz-analiz'] if analiz else []) \
            + ([] if pdf else ['--pdfsiz']) + ([] if excel else ['--excelsiz']) + (['--max-mb', str(mmb)] if mmb else []) + (['--ad', ad] if ad and not analiz else []) \
            + (['--ad-ek', ek] if not analiz and ek else [])
        if self.yerel_kopya_acik():   # ağdaki arşiv: seçilen çekimler önce bu bilgisayara kopyalanır (toplu üretimdeki gibi)
            (out / 'uretim.log').write_text('', encoding='utf-8')
            j.update(durum='kopyalaniyor', bitis=None); self.jobs[jid] = j; self._isler_yaz(); self._temiz = False
            threading.Thread(target=self._kopyala_baslat, args=(jid, yollar, cmd, out), daemon=True).start()
            return jid
        self._surec_baslat(jid, j, cmd, out, 'w')
        return jid

    def _surec_baslat(self, jid, j, cmd, out, kip, kok=None):
        with open(out / 'uretim.log', kip, encoding='utf-8') as lf:   # alt süreç kendi kopyasını tutar; buradaki tanıtıcı kapanır
            y = self.cpu_yuzde()
            proc = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, cwd=kok or self.root,   # göreli kaynak yolları buna göre
                                    env=self.alt_env(), creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0) | cpu_sinir.oncelik(y))
        cpu_sinir.bagla(proc, y)
        j.update(durum='calisiyor', pid=proc.pid, pid_ts=time.time(), bitis=None)
        self.jobs[jid] = j; self.procs[jid] = proc; self.hiz.pop(jid, None); self._isler_yaz()

    def _kopyala_baslat(self, jid, yollar, cmd, out):
        j = self.jobs[jid]; log = out / 'uretim.log'; j['kopyali'] = True   # iş kartı iki adımlı: kopyalama → üretim

        def yaz(m):
            with open(log, 'a', encoding='utf-8') as f:
                f.write(m + '\n')
        try:
            ih = tr.kopya_ihtiyaci(self.root, yollar)
            yaz(f"KOPYA {ih['cekim']} çekim, {ih['toplam'] / 1e6:.0f} MB bu bilgisayara kopyalanıyor (ağdan tek tek okumak çok yavaş)")
            if ih['bos'] < ih['gerekli']:
                yaz(f"HATA yerel kopya için yer yetmiyor: ≈{ih['gerekli'] / 1e9:.1f} GB gerekli, {ih['bos'] / 1e9:.1f} GB boş.")
                ayna = None
            else:
                ayna = tr.ayna_kapsam(self.root, yollar, yaz)
        except Exception as e:  # noqa: BLE001
            yaz(f'HATA yerel kopya: {e}'); ayna = None
        if ayna is None:
            j.update(durum='hata', bitis=time.time()); self._isler_yaz(); return
        if j.get('iptal'):   # kopyalama sürerken İptal et'e basıldı: üretim hiç başlamaz
            yaz('IPTAL kopyalama bitti, üretim başlatılmadı (kullanıcı iptal etti)')
            j.update(durum='iptal', bitis=time.time()); self._isler_yaz(); return
        cmd = list(cmd); cmd[cmd.index('--kok') + 1] = str(ayna)
        self._surec_baslat(jid, j, cmd, out, 'a', ayna)
        if j.get('iptal'):   # İptal, bayrak denetimiyle üretimin başlaması arasındaki anda basıldıysa
            self.iptal(jid)

    def duraklat(self, jid):
        j = self.jobs[jid]
        if j.get('durum') == 'calisiyor' and j.get('tur') == 'bol':
            d = tr.durdur_yolu(pathlib.Path(j['hedef']), platform.node()); d.parent.mkdir(parents=True, exist_ok=True); d.touch()
            j['durum'] = 'duraklatiliyor'; self._isler_yaz(); return
        if j.get('durum') == 'calisiyor':
            (pathlib.Path(j['log']).parent / '_duraklat').write_text('1', encoding='utf-8')
            j['durum'] = 'duraklatiliyor'; self._isler_yaz()

    def uret_tahmin(self, yollar, hizli=False, analiz=False, cihaz='oto', ensemble=False):
        """Rapor üret başlamadan (21.12.2026): kaç çekim, kaçının analizi hazır (bu bilgisayarda ya da ortak depoda), tahmini
        süre aralığı ve gereken disk yeri. Yer yetmezse 'yetmez' döner ve iş başlatılmaz. Süreler yaklaşık: hazır çekimde rapor
        yazımı ~0,5-1 sn; yeni analiz ekran kartıyla ~1 sn, işlemciyle ~4-8 sn (hızlı taramada model yok, ~0,3-1 sn)."""
        from rapor_index import ANALIZ_SURUM, cache_dir
        on = [str(y).replace('\\', '/').strip('/') for y in yollar]
        sat = [r for r in self.idx.q('SELECT yol, sha FROM dosya') if r['sha'] and any(r['yol'] == p or r['yol'].startswith(p + '/') for p in on)]
        shas = {r['sha'] for r in sat}; n = len(shas)   # aynı içerikli "(2)" kopyaları raporda bir kez
        hizli = hizli and not analiz; ensemble = ensemble and not hizli
        # analiz anahtarı fluke_rapor'daki gibi (22.12.2026): dosyanın varlığı yetmez, aynı model ve sürümle yapılmış olmalı
        anahtar = ANALIZ_SURUM + '|' + ('hizli' if hizli else 'A_v12_tum+A_v13L+A_v15' if ensemble else 'A_v12_tum') \
            + ('|hassas' if not hizli and ayar_oku().get('hizalama') == 'hassas' else '')
        if hizli:
            hazir = {s for s in shas if (cache_dir(s) / 'analiz_hizli.json').exists()}
        else:
            ak = {r['sha']: r['anahtar'] for r in self.idx.q('SELECT sha, anahtar FROM analiz')}
            hazir = {s for s in shas if ak.get(s) == anahtar and (cache_dir(s) / 'analiz.json').exists()}
        kok = self.cikti_kok() / '_sistem' / 'analiz_ortak'
        try:
            for d in (kok.iterdir() if kok.is_dir() else []):
                try:
                    if (d / '_anahtar.txt').read_text(encoding='utf-8').strip() == anahtar:
                        hazir |= shas & {e.name[:-5] for e in os.scandir(d) if e.name.endswith('.json')}
                except OSError:
                    pass
        except OSError:
            pass
        yeni = len(shas - hazir)
        gpu = cihaz != 'cpu' and bool(getattr(self, 'sistem', {}).get('cuda'))   # seçilen cihaz; GPU seçilip yoksa işlemci
        a_alt, a_ust = (0.3, 1.0) if hizli else (0.8, 1.5) if gpu else (4.0, 8.0)
        if ensemble:   # 3 model: model aşaması ≈3 kat
            a_alt, a_ust = a_alt * 2.5, a_ust * 3
        r_alt, r_ust = (0, 0) if analiz else (0.5, 1.0)
        kopya = 0; bos_kopya = None
        if self.yerel_kopya_acik():
            try:
                k = tr.kopya_ihtiyaci(self.root, on); kopya = k['kopyalanacak']; bos_kopya = k['bos']
            except Exception:  # noqa: BLE001
                pass
        sn = (n * r_alt + yeni * a_alt + kopya / 20e6, n * r_ust + yeni * a_ust + kopya / 5e6)
        cikti = 0 if analiz else n * 0.4e6   # PDF + HTML + Excel + ara görüntüler (ölçülen ~0,35 MB/çekim)
        onbellek = yeni * 0.3e6
        bos = shutil.disk_usage(OUT).free
        hedef_bos = bos
        try:
            hedef_bos = shutil.disk_usage(self.tek_kok()).free
        except OSError:
            pass
        pay = 2e8
        yetmez = []
        if bos < onbellek + (cikti if hedef_bos == bos else 0) + pay:
            yetmez.append(f'bu bilgisayarda {(onbellek + cikti + pay) / 1e9:.1f} GB gerekli, {bos / 1e9:.1f} GB boş')
        elif hedef_bos != bos and hedef_bos < cikti + pay:
            yetmez.append(f'rapor klasöründe {(cikti + pay) / 1e9:.1f} GB gerekli, {hedef_bos / 1e9:.1f} GB boş')
        if bos_kopya is not None and bos_kopya < kopya + pay:
            yetmez.append(f'çekimlerin yerel kopyası için {(kopya + pay) / 1e9:.1f} GB gerekli, {bos_kopya / 1e9:.1f} GB boş')
        return {'cekim': n, 'hazir': n - yeni, 'yeni': yeni, 'gpu': gpu,
                'sn_alt': round(sn[0]), 'sn_ust': round(sn[1]), 'mb': round((cikti + onbellek + kopya) / 1e6),
                'kopya_mb': round(kopya / 1e6), 'bos_gb': round(bos / 1e9, 1), 'yetmez': '; '.join(yetmez)}

    def iptal(self, jid):
        """Rapor üret › İptal et (21.12.2026): hemen durdurur (Duraklat çekim sınırında durur, kopyalama sırasında yoktu).
        Klasörlere bölünmüş iş toplu üretimin kendi iptaliyle (yarım klasör yazılmaz, kilitler temizlenir); tek rapor süreç
        ağacı kapatılarak. İş kapanır (Devam et yok); biten analizler önbellekte kalır, aynı seçim yeniden başlatılınca kullanılır."""
        j = self.jobs.get(jid)
        if not j:
            return
        if j.get('durum') == 'kopyalaniyor':
            j['iptal'] = True; j['asama_not'] = 'iptal ediliyor (kopyalama bitince)'; self._isler_yaz(); return
        if j.get('durum') in ('duraklatildi', 'yarim', 'hata'):   # süreç zaten durmuş: yalnız iş kapanır (Devam et kalkar)
            j.update(durum='iptal'); self._isler_yaz(); return
        if j.get('durum') not in ('calisiyor', 'duraklatiliyor'):
            return
        def oldur():
            if self._canli(jid)[0]:   # süreç bu işin süreci olarak doğrulandıysa (başka programı kapatmamak için)
                p = self.procs.get(jid); pid = p.pid if p else j.get('pid')
                subprocess.run(['taskkill', '/T', '/F', '/PID', str(pid)], capture_output=True,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

        if j.get('tur') == 'bol':   # toplu motor kendi iptaliyle durur (kilitleri bırakır); durmazsa 20 sn sonra süreç ağacı kapatılır
            f = OUT / '_toplu' / ('bol_' + jid) / '_iptal'; f.parent.mkdir(parents=True, exist_ok=True); f.touch()
            threading.Thread(target=lambda: (time.sleep(20), oldur()), daemon=True).start()
        else:
            oldur()
        j.update(durum='iptal', bitis=time.time()); self._isler_yaz()
        yavas_kaydet(f"İŞ iptal edildi: {j.get('kapsam')}")

    def devam(self, jid):
        j = self.jobs[jid]
        if j.get('durum') in ('calisiyor', 'duraklatiliyor', 'kopyalaniyor'):
            return jid
        if j.get('tur') == 'bol':
            return self.start_bol(j['yollar'], j['kapsam'].replace(' · klasörlere bölünmüş', ''), j['ensemble'], j.get('zorla', False), j.get('cihaz', 'oto'),
                                  j.get('hizli', False), j.get('pdf', True), j.get('excel', True), jid)
        return self.start(j['yollar'], j['kapsam'], j['ensemble'], j.get('zorla', False), j.get('cihaz', 'oto'), jid, j.get('hizli', False), j.get('analiz', False),
                          j.get('pdf', True), j.get('excel', True), j.get('parca', False), j.get('ad', ''))

    def kaldir(self, jid):
        j = self.jobs.get(jid)
        if j and j.get('durum') not in ('calisiyor', 'duraklatiliyor', 'kopyalaniyor'):
            self.kaldirilan[jid] = self.jobs.pop(jid); self.procs.pop(jid, None); self.hiz.pop(jid, None); self._isler_yaz()

    def geri(self, jid):   # "Kaldır"ı geri al (yalnız bu oturumda kaldırılanlar)
        if jid in self.kaldirilan:
            self.jobs[jid] = self.kaldirilan.pop(jid); self._isler_yaz()

    def calisanlar(self):
        """Şu an çalışan işler (durumları süreçten güncellenir)."""
        out = []
        for jid in list(self.jobs):
            if self.jobs[jid].get('durum') in ('calisiyor', 'duraklatiliyor'):
                try:
                    if self.job(jid)['durum'] in ('calisiyor', 'duraklatiliyor'):
                        out.append(self.jobs[jid])
                except Exception:  # noqa: BLE001
                    pass
        return out

    def cakisan(self, yollar):
        """Verilen yollarla aynı panoları kapsayan, çalışan işlerin adları."""
        def ort(a, b):
            a, b = a.rstrip('/'), b.rstrip('/')
            return a == b or a.startswith(b + '/') or b.startswith(a + '/')
        return [j['kapsam'] for j in self.calisanlar() if any(ort(y, x) for y in yollar for x in j.get('yollar', []))]

    def _canli(self, jid):
        """Süreç hâlâ çalışıyor mu? (uygulama yeniden açıldıysa Popen yok; PID'ye bakılır)"""
        p = self.procs.get(jid)
        if p is not None:
            return p.poll() is None, p.poll()
        pid = self.jobs[jid].get('pid')
        if not pid:
            return False, None
        # 22.12.2026: yalnız numaraya bakılmaz; bilgisayar yeniden başladıysa numara başka programa geçmiş olabilir. Komut satırında
        # fluke_rapor/toplu_rapor geçmeli ve süreç kayıttaki başlangıç anında başlamış olmalı (eski kayıtlarda pid_ts yok: yalnız komut).
        import is_yonetimi
        return is_yonetimi.surec_dogrula(pid, self.jobs[jid].get('pid_ts')) is not None, None

    def job(self, jid):
        j = self.jobs[jid]; log = pathlib.Path(j['log'])
        lines = log.read_text(encoding='utf-8', errors='replace').splitlines() if log.exists() and j['durum'] != 'guncel' else []
        r = {k: j.get(k) for k in ('id', 'rapor', 'kapsam', 'ensemble', 'cihaz', 'hizli', 'analiz', 'kopyali')}
        r.update(basla=time.strftime('%d.%m %H:%M', time.localtime(j['basla'])), toplam=0, yapilan=0, yeni=0, onbellek=0,
                 hiza={'kabul': 0, 'belirsiz': 0, 'uyumsuz': 0}, simdiki='', asama='Arşiv okunuyor', cihaz_ad='', uyari='', hata='')
        bol = j.get('tur') == 'bol'
        for l in (lines if bol else []):   # toplu üretim motorunun günlüğü: "<tarih> <saat> SÖZCÜK ..."
            w = l.split(' ')[2:] or ['']
            if w[0] == 'BASLA':
                kv = dict(x.split('=', 1) for x in w if '=' in x); r['toplam'] = int(kv.get('birim', 0) or 0); r['asama'] = 'Klasör raporları üretiliyor'
            elif w[0] == 'KOPYA':
                r['asama'] = 'Çekimler bu bilgisayara kopyalanıyor'
            elif w[0] == 'TAMAM':
                r['yapilan'] += 1; r['simdiki'] = ' '.join(w[2:])[:160]
            elif w[0] == 'HATA':
                r['hata'] = ' '.join(w[1:])[:300]
            elif w[0] == 'CIHAZ':
                r['cihaz_ad'] = ' '.join(w[1:])
        for l in ([] if bol else lines):
            w = l.split(' ')
            if w[0] == 'TOPLAM':
                r['toplam'] = int(w[1]); r['asama'] = 'Çekimler analiz ediliyor'
            elif w[0] == 'CIHAZ':
                r['cihaz_ad'] = l[6:]
            elif w[0] == 'UYARI':
                r['uyari'] = l[6:]
            elif w[0] == 'ASAMA':
                r['asama'] = 'Rapor yazılıyor: ' + l[6:]
            elif '/' in w[0] and w[0].replace('/', '').isdigit() and len(w) >= 3:
                r['yapilan'] = int(w[0].split('/')[0]); kv = dict(x.split('=', 1) for x in w if '=' in x)
                r['simdiki'] = w[1] + ' · ' + ' '.join(x for x in w[2:] if '=' not in x)
                r['hiza'][kv.get('hiza', '')] = r['hiza'].get(kv.get('hiza', ''), 0) + 1
                r['yeni' if kv.get('kaynak') == 'yeni' else 'onbellek'] += 1
            elif w[0] == 'HATA':
                r['hata'] = l[5:]
            elif l.startswith('Traceback') or 'Error' in w[0]:
                r['hata'] = l
        if r['hata'] and lines and not bol:
            r['hata'] = lines[-1][:300]
        durum = j['durum']
        if durum == 'kopyalaniyor':
            k = next((l for l in lines if l.startswith('KOPYA ') and 'tamam' not in l), '')
            r['asama'] = 'Çekimler bu bilgisayara kopyalanıyor' + (' · ' + k[6:].split(' bu bilgisayara')[0] if k else '')
            r['hata'] = ''
        if durum in ('calisiyor', 'duraklatiliyor'):
            canli, kod = self._canli(jid)
            if not canli:
                son = lines[-1] if lines else ''
                durum = (('bitti' if any(' BITTI ' in l for l in lines[-3:]) else 'duraklatildi' if any(' DURDURULDU' in l for l in lines[-3:])
                          else 'hata') if bol else
                         'duraklatildi' if any(l.startswith('DURAKLATILDI') for l in lines[-3:]) else
                         'hata' if kod not in (None, 0) else
                         'bitti' if any(' çekim (' in l or l.startswith('Rapor güncel') or (j.get('analiz') and 'çekim analiz edildi' in l) for l in lines[-5:]) else
                         'hata' if r['hata'] or any('rapor üretilmedi' in l for l in lines[-3:]) else 'yarim')
                j['durum'] = durum; j['bitis'] = time.time(); self._isler_yaz()
                if durum == 'bitti':
                    self.refresh_arka()
                    if not bol and not j.get('analiz') and ayar_oku().get('tek_cikti'):   # kopyalama dakikalar sürebilir (ağ, açık dosya): arka planda
                        j['teslim_suruyor'] = True; threading.Thread(target=self.teslim, args=(j,), daemon=True).start()
                    if not j.get('analiz'):
                        threading.Thread(target=self.ana_liste_yaz, daemon=True).start()
        if durum == 'hata' and not r['hata'] and lines and not bol:   # ör. "Okunabilir IS2 çekimi yok …; rapor üretilmedi."
            r['hata'] = next((l for l in reversed(lines) if l.strip()), '')[:300]
        r['teslim_hata'] = j.get('teslim_hata'); r['teslim_suruyor'] = bool(j.get('teslim_suruyor'))   # teslim yukarıda başlamış olabilir
        bit = j.get('bitis') or time.time(); r['sure'] = int(bit - j['basla'])
        # hız: son ~2 dakikadaki ilerlemeden (önbellekten gelenler hızlı, yeniler yavaş; ikisi birlikte)
        h = self.hiz.setdefault(jid, []); now = time.time()
        if durum == 'calisiyor' and r['toplam']:
            h.append((now, r['yapilan'])); h[:] = [x for x in h if now - x[0] < 120]
            if len(h) > 1 and h[-1][1] > h[0][1]:
                r['kalan'] = int((r['toplam'] - r['yapilan']) * (h[-1][0] - h[0][0]) / (h[-1][1] - h[0][1]))
        r['durum'] = durum; r['devam_edebilir'] = durum in ('duraklatildi', 'yarim', 'hata')   # İptal: iş kapanır, Devam et yok
        r['dosya'] = {b: rapor_dosya(OUT / j['rapor'], '.' + b).exists() for b in ('pdf', 'xlsx')} if durum in ('bitti', 'guncel') and not bol else {}
        r['hazir'] = any(r['dosya'].values())
        r['bol'] = bol
        if bol:
            r['liste'] = durum == 'bitti' and tr.dizin_dosyasi(j['hedef']).exists()
        return r

    # -- sistem: GPU denetimi ve (istenirse) CUDA'lı torch kurulumu
    def sistem_denetle(self):
        kod = ('import json,torch;c=torch.cuda.is_available();print(json.dumps({"torch":torch.__version__,"cuda":c,'
               '"cuda_surum":torch.version.cuda,"gpu":torch.cuda.get_device_name(0) if c else None}))')
        d = {'torch': None, 'cuda': False, 'gpu': None, 'nvidia': None}
        try:
            r = subprocess.run([PY, '-X', 'utf8', '-c', kod], capture_output=True, text=True, timeout=120, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            d.update(json.loads(r.stdout.strip().splitlines()[-1]))
        except Exception as ex:  # noqa: BLE001
            d['hata'] = 'torch denetlenemedi: ' + str(ex)[:200]
        try:
            r = subprocess.run(['nvidia-smi', '--query-gpu=name', '--format=csv,noheader'], capture_output=True, text=True, timeout=20,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            d['nvidia'] = r.stdout.strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else None
        except Exception:  # noqa: BLE001
            pass
        d['kurulum'] = self.sistem.get('kurulum') if hasattr(self, 'sistem') else None
        self.sistem = d

    def gpu_kur(self):
        if self.sistem.get('kurulum') == 'calisiyor':
            return
        log = OUT / '_gpu_kurulum.log'
        self.sistem['kurulum'] = 'calisiyor'

        def isle():
            with open(log, 'w', encoding='utf-8') as f:
                r = subprocess.run([PY, '-m', 'pip', 'install', '--upgrade', 'torch', 'torchvision', '--index-url', TORCH_CUDA_URL],
                                   stdout=f, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            self.sistem_denetle(); self.sistem['kurulum'] = 'bitti' if r.returncode == 0 else 'hata'
        threading.Thread(target=isle, daemon=True).start()

    # ---- Klasör başına toplu raporlar (toplu_rapor.py) ----
    TOPLU = {'hizli': 'Hızlı tarama', 'tam': 'Tam tarama'}

    def toplu_durum(self):
        modlar = []
        for mod, ad in self.TOPLU.items():
            d = self.cikti_kok() / ad
            if mod == 'tam' and not d.exists() and (d.parent / 'Tam analiz').is_dir():   # eski ad → yeni ad (raporlar korunur)
                try:
                    (d.parent / 'Tam analiz').rename(d)
                except OSError:
                    pass
            r = {'mod': mod, 'ad': ad, 'var': d.is_dir()}
            if d.is_dir():   # Dizin.html ortak dizinden eskiyse ya da eski biçimdeyse yeniden yazılır (arşiv tarama / sekme açılışı)
                tr.dizin_tazele(d, mod)
            try:
                r['son_kapsam'] = json.loads((OUT / f'_toplu_{mod}_kapsam.json').read_text(encoding='utf-8'))
            except Exception:  # noqa: BLE001
                r['son_kapsam'] = []
            try:   # sayılar her zaman diskteki ortak dizinden (bütün raporlar); ağda o an okunamazsa son okunan kullanılır
                try:
                    dz = tr.dizin_oku(d); self._dz_son = {**getattr(self, '_dz_son', {}), mod: (str(d), dz)}
                except OSError:
                    o = getattr(self, '_dz_son', {}).get(mod)
                    if not o or o[0] != str(d):
                        raise
                    dz = o[1]; r['dizin_eski'] = True
                if not dz and not (tr.sis(d) / '_dizin.json').exists():
                    raise FileNotFoundError
                r['sonlar'] = [{'yol': x['yol'], 'ad': x['yol'].rsplit('/', 1)[-1], 'birim': x.get('birim', '')}
                               for x in sorted(dz, key=lambda x: -x.get('zaman', 0))[:5] if x.get('zaman')]
                r.update(rapor=len(dz), pano=sum(x['pano'] for x in dz), cekim=sum(x['cekim'] for x in dz),
                         acil=sum(x['Acil'] for x in dz), oncelikli=sum(x.get('Öncelikli', 0) for x in dz), izle=sum(x.get('İzle', 0) for x in dz), tarih=time.strftime('%d.%m.%Y %H:%M', time.localtime((tr.sis(d) / '_dizin.json').stat().st_mtime)))
            except Exception:  # noqa: BLE001
                pass
            pr = self.toplu_p.get(mod)
            benim = pr is not None and pr.poll() is None
            try:
                g = tr.sis(d) / '_uretim_gunlugu.txt'
                sat = g.read_text(encoding='utf-8').strip().splitlines()
                bas = max((i for i, x in enumerate(sat) if ' BASLA ' in x), default=None)
                # yerel kopya BASLA'dan önce yazılır: son çalıştırma kopyanın ilk satırından başlar (kopyada kaldıysa BASLA hiç yoktur)
                kb = max((i for i, x in enumerate(sat) if ' KOPYA ' in x and ' çekim, ' in x), default=None)
                if kb is not None and (bas is None or kb > bas or all(' KOPYA ' in x or 'yerel kopya' in x for x in sat[kb:bas])):
                    bas = kb
                son = sat[bas:] if bas is not None else []
                bitti = bool(son) and any(k in son[-1] for k in (' BITTI ', ' DURDURULDU ', ' IPTAL ', ' HATA yerel kopya'))
                cl = calisanlar(d); ben = platform.node()
                r['calisiyor'] = benim or any(x.get('pc') == ben for x in cl)   # bu bilgisayarın üretimi (uygulama yeniden açılmış olabilir)
                kendi = [x for x in cl if x.get('pc') == ben and x.get('ilerleme')]
                if r['calisiyor'] and kendi:   # bu çalıştırmanın canlı sayaçları (klasör bitince güncellenir)
                    r['ilerleme'] = max(kendi, key=lambda x: x.get('basla_ts', 0))['ilerleme']
                kk = [x for x in cl if x.get('pc') == ben and x.get('kopya')]
                if r['calisiyor'] and kk:   # yerel kopya aşaması (rapor üretimi başlamadan): çubukta gösterilir
                    r['kopya'] = max(kk, key=lambda x: x.get('basla_ts', 0))['kopya']
                r['durduruluyor'] = r['calisiyor'] and tr.durdur_yolu(d, platform.node()).exists()
                diger = [x for x in cl if x.get('pc') != ben]
                kl = kilit_bilgi(d)
                if kl and not kl.get('bende'):
                    diger.append(kl); r['eski_surum'] = True
                elif kl:   # bu bilgisayarda eski sürümle başlatılmış üretim hâlâ sürüyor: arayüzden durdurulabilir
                    r['eski_bende'] = {'pid': kl.get('pid'), 'basla': kl.get('basla')}
                if diger:   # ortak klasörde başka bilgisayar da üretiyor: klasörler paylaşılır, aynı rapor iki kez üretilmez
                    r['baska_pc'] = ', '.join(f"{x.get('pc')} ({x.get('kullanici', '')})" for x in diger)
                r['son'] = [x[11:] for x in son[-6:]]
                r['cihaz_ad'] = next((x.split(' CIHAZ ', 1)[1] for x in reversed(son) if ' CIHAZ ' in x), '')   # modelin çalıştığı cihaz
                if son:
                    import re as _re
                    mm = next((m for m in (_re.search(r'birim=(\d+)', x) for x in son if ' BASLA ' in x) if m), None); r['birim'] = int(mm.group(1)) if mm else None
                    r['biten'] = len({x.split('[', 1)[1].split('/', 1)[0] for x in son if ' TAMAM [' in x})
                    duz = {x.split(' DUZELDI ', 1)[1].strip().replace('\\', '/') for x in son if ' DUZELDI ' in x}   # kendiliğinden yeniden denemede düzelenler
                    r['hata'] = sum(1 for x in son if ' HATA ' in x and 'yerel kopya' not in x
                                    and not ((mm := _re.search(r' HATA (.+?)(?: bölüm \d+)?: ', x)) and mm.group(1).replace('\\', '/') in duz))
                    kt = next((x for x in son if ' KOPYA tamam' in x), None)   # bu çalıştırmada yerel kopya yapıldı mı, kaç sn
                    mm = _re.search(r'· (\d+) sn', kt or ''); r['kopya_sn'] = int(mm.group(1)) if mm else None
                    hat = {}
                    for x in son:   # bu çalıştırmanın hataları, klasör bazında (yeniden denemek için)
                        mm = _re.search(r' HATA (.+?)(?: bölüm \d+)?: (.*)$', x)
                        if mm and (self.root / mm.group(1)).is_dir():
                            hat[mm.group(1).replace('\\', '/')] = mm.group(2)[:220]
                    r['hatalar'] = [{'birim': k, 'mesaj': v} for k, v in hat.items() if k not in duz]
                    r['durduruldu'] = ' DURDURULDU ' in son[-1] and not r['calisiyor'] and son[-1] != self.iptal_isareti(mod)
                    t0 = time.mktime(time.strptime(son[0][:19], '%d.%m.%Y %H:%M:%S'))
                    r['basla'] = son[0][:16]
                # tüm arşiv süresi: en çok klasörlü, BITTI ile biten son çalıştırma (sonraki kısmi düzeltmeler sayılmaz)
                tum = None
                for i, x in enumerate(sat):
                    if ' BASLA ' not in x:
                        continue
                    mb = _re.search(r'birim=(\d+)', x); n = int(mb.group(1)) if mb else 0
                    bit = next((y for y in sat[i + 1:] if ' BASLA ' in y or ' BITTI ' in y or ' DURDURULDU ' in y or ' IPTAL ' in y), None)
                    j = sat.index(bit, i + 1) if bit else i
                    uretti = any(' TAMAM ' in y and 'güncel' not in y for y in sat[i + 1:j])
                    if bit and ' BITTI ' in bit and uretti and (tum is None or n >= tum[0]):
                        tum = (n, x[:16], round((time.mktime(time.strptime(bit[:19], '%d.%m.%Y %H:%M:%S'))
                                                 - time.mktime(time.strptime(x[:19], '%d.%m.%Y %H:%M:%S'))) / 60))
                if tum:
                    r['tum'] = {'birim': tum[0], 'basla': tum[1], 'dk': tum[2]}
                # hız (tahmini süre için): üretim yapan son çalıştırmanın süresi / ürettiği çekim (güncel diye atlananlar sayılmaz)
                olculen = 0   # az çekimli çalıştırmada modelin yüklenmesi baskın: 100 çekimi geçen son çalıştırma, yoksa en büyüğü
                for i in reversed([i for i, x in enumerate(sat) if ' BASLA ' in x]):
                    bit = next((y for y in sat[i + 1:] if ' BASLA ' in y or ' BITTI ' in y or ' DURDURULDU ' in y or ' IPTAL ' in y), None)
                    if not bit or ' BASLA ' in bit:
                        continue
                    j = sat.index(bit, i + 1)
                    ur = [y for y in sat[i + 1:j] if ' TAMAM ' in y and 'güncel' not in y]
                    n = sum(int(m_.group(1)) for y in ur for m_ in [_re.search(r' · (\d+) çekim · ', y)] if m_)
                    ya = sum(int(m_.group(1)) for y in ur for m_ in [_re.search(r' · (\d+) yeni analiz', y)] if m_)
                    if n >= 10 and n > olculen:
                        olculen = n
                        sn = time.mktime(time.strptime(bit[:19], '%d.%m.%Y %H:%M:%S')) - time.mktime(time.strptime(sat[i][:19], '%d.%m.%Y %H:%M:%S'))
                        r['hiz'] = round(max(sn, 1) / n, 2)
                        r['hiz_yeni'] = ya / n if any(' yeni analiz' in y for y in ur) else None   # ölçülen çalıştırmada yeni analiz oranı
                        if n >= 100:
                            break
                rt0 = max([self.toplu_t0.get(mod, 0)] + [x.get('basla_ts', 0) for x in cl if x.get('pc') == ben]) if r['calisiyor'] else 0
                if rt0 and (not son or t0 < rt0 - 120):   # yeni çalıştırma henüz günlüğe yazmadı: sabahki eski çalıştırmanın süresi/sayaçları gösterilmez
                    son = []; r.update(son=[], biten=0, birim=None, hata=0, hatalar=[], kopya_sn=None, basla=time.strftime('%d.%m.%Y %H:%M', time.localtime(rt0)),
                                       sure_dk=round((time.time() - rt0) / 60, 1))
                if son:   # geçen süre: BASLA'dan şimdiye (çalışırken canlı), bitmişse son satıra dek (15.12: tum yoksa hiç hesaplanmıyordu, "0 dk")
                    r['sure_dk'] = round(((time.time() if r['calisiyor'] else time.mktime(time.strptime(son[-1][:19], '%d.%m.%Y %H:%M:%S'))) - t0) / 60, 1)
                    mb_ = _re.search(r' (?:BITTI|DURDURULDU)\b.* · (\d+) dk', son[-1]) if bitti else None
                    if mb_:   # bitmiş işin kendi ölçtüğü süre (işin başından: yerel kopya ve hazırlık dahil)
                        r['sure_dk'] = max(r['sure_dk'], float(mb_.group(1)))
            except Exception:  # noqa: BLE001
                pass
            modlar.append(r)
        gruplar = sorted({p['grup_yol'] for p in self.status if p.get('grup_yol')})   # IS2 içeren en üst klasörler (taramadan)
        return {**self.ayar_ozeti(), 'gruplar': gruplar, 'modlar': modlar,
                'kuyruk': [{**k, 'kapsam_ad': ', '.join(k['kapsam']) or 'Tüm arşiv'} for k in self.kuyruk], 'kuyruk_hata': self.kuyruk_hata,
                'diger_sira': self.diger_siralar(),
                'birimler': self.toplu_birimler()}

    def ayar_ozeti(self):   # Ayarlar sayfasının ihtiyacı: hızlı (rapor klasörleri taranmaz); toplu durumunun da parçası
        a = ayar_oku()
        return {'arsiv': str(self.root) if self.secili else '', 'arsiv_var': self.secili and self.root.is_dir(), 'arsiv_secili': self.secili,
                'yeniden_baslat': _kod_imzasi() > BASLANGIC_KODU + 1,
                'ensemble_var': all((ROOT / w).exists() for w in ('models/runs/A_v13L/weights/best.pt', 'models/runs/A_v15/weights/best.pt')),   # program dosyaları güncellendi, süreç eski
                'cikti': str(self.cikti_kok()) if (self.secili or a.get('cikti')) else '', 'cikti_ozel': bool(a.get('cikti')),
                'tek_cikti': str(self.tek_kok()), 'tek_ozel': bool(a.get('tek_cikti')), 'yapi': a.get('yapi', 'agac'),
                'excel': bool(a.get('excel')), 'pdf': a.get('pdf', True) is not False, 'max_mb': a.get('max_mb', 15),
                'hizalama': 'hassas' if a.get('hizalama') == 'hassas' else 'hizli',
                'palet': a.get('palet') if a.get('palet') in PALET_BG else 'mevcut',
                'kopya_sakla': bool(a.get('kopya_sakla')), 'oto_onay': a.get('oto_onay', True) is not False, 'cpu_sinir': self.cpu_yuzde(), 'onbellek_gb': onbellek_gb(), 'oto_toparla': a.get('oto_toparla', True) is not False, 'calisma_sakla': bool(a.get('calisma_sakla')), 'arsiv_agda': bool(self.secili and _ag_yolu_(self.root)), 'kopya_gb': self.kopya_boyutu() / 1e9}

    def toplu_eksik(self, mod, bekle=3):
        """Hesap arka planda, tür başına tek iş parçacığında: istek en çok `bekle` sn bekler, sonra son bilinen sonucu
        (yoksa boş + hesaplaniyor) döner. Eskiden her sekme açılışı yeni bir hesap başlatıyordu; ağda biri 15-20 dk
        sürüyor, üst üste 6'sı birikince pencerenin bütün bağlantıları doluyor, Ayarlar dahil hiçbir sayfa açılmıyordu
        (20.12.2026 şirket PC günlüğü)."""
        if mod not in self.TOPLU:
            return {'birimler': []}
        self._eks_th = getattr(self, '_eks_th', {}); self._eks_son = getattr(self, '_eks_son', {})
        th = self._eks_th.get(mod)
        if mod in self._eks_son and th is not None and not th.is_alive() and self._mod_calisiyor(mod):
            # o tür üretilirken her klasör bitince dizin değişir ve hesap baştan başlardı: üretim boyunca ağ sürekli taranıyordu
            # (20.12.2026 günlüğü: her istek 3 sn bekliyordu). Üretim sürerken son sonuç; bitince bir kez yeniden hesaplanır.
            return {**self._eks_son[mod], 'hesaplaniyor': False}
        if th is None or not th.is_alive():
            def is_():
                try:
                    self._eks_son[mod] = self._toplu_eksik_hesap(mod)
                except Exception as e:  # noqa: BLE001
                    yavas_kaydet(f'HATA eksik hesabı {mod}: {e}')
            th = threading.Thread(target=is_, daemon=True, name=f'eksik_{mod}'); th.start(); self._eks_th[mod] = th
        th.join(bekle)
        son = self._eks_son.get(mod)
        if son is None:
            return {'birimler': [], 'hesaplaniyor': True}
        return {**son, 'hesaplaniyor': th.is_alive()}

    def _mod_calisiyor(self, mod):
        T = self._toplu_son if self._toplu_son and 'modlar' in self._toplu_son else None
        return bool(T and any(x.get('mod') == mod and x.get('calisiyor') for x in T['modlar']))

    def _toplu_eksik_hesap(self, mod):
        """Toplu raporu güncel olmayan klasörler ve nedeni: yeni (hiç üretilmemiş), degisti (yeni / değişen çekim),
        bicim (istenen PDF/Excel eksik), surum (yalnız program ya da eşikler değişti). Toplu üretimle aynı imzalar kullanılır."""
        if mod not in self.TOPLU or not self.root.is_dir():
            return {'birimler': []}
        hedef = self.cikti_kok() / self.TOPLU[mod]; df = tr.sis(hedef) / '_dizin.json'
        a = ayar_oku(); bicim = [b for b, on in (('.pdf', a.get('pdf', True) is not False), ('.xlsx', bool(a.get('excel')))) if on]
        anahtar = (self.t, df.stat().st_mtime if df.exists() else 0, tuple(bicim), a.get('max_mb', 15), len(a.get('gizli_uyari', [])), str(self.root), str(hedef), _kod_imzasi(),
                   pano_secim.YEREL.stat().st_mtime if pano_secim.YEREL.exists() else 0)
        self._eks = getattr(self, '_eks', {})
        if self._eks.get(mod, (None,))[0] == anahtar:
            return self._eks[mod][1]
        try:
            dz = json.loads(df.read_text(encoding='utf-8'))
        except Exception:  # noqa: BLE001
            dz = []
        by = {}
        for x in dz:
            by.setdefault(tr.birim_of(x), []).append(x)
        out, sha_of, tum = [], None, {}
        try:
            dokum = {f.name for f in (tr.sis(hedef) / '_kaynak').iterdir()}
        except OSError:
            dokum = set()
        for b, uy in tr.birimler(self.root, [''], haric=[hedef.parent, hedef]):
            rel = b.relative_to(self.root).as_posix(); es = by.get(rel); ki, n = tr.kaynak_imza(self.root, uy); tum[rel] = n
            if not es:
                out.append({'birim': rel, 'neden': 'yeni', 'cekim': n, 'yeni': n, 'ne': ['hiç üretilmemiş']}); continue
            im = tr.parca_imza(self.root, uy); ad = sorted({k for x in es for k in tr.ad_degisen(x, im)})
            if es[0].get('ki') == ki and tr.dokum_yolu(hedef, rel).name not in dokum:   # eski raporların çekim listesi: sonraki değişiklikte hangi dosya olduğu bilinsin
                tr.dokum_yaz(hedef, rel, ki, tr.kaynak_dokum(self.root, uy))
            oi_ok = any(tr.ortak_imza(self.root, uy, k) == es[0].get('oi') for k in ((mod,) if mod == 'hizli' else ('tam', 'tam+ens')))
            eksik = [x for x in bicim if not all((hedef / e['yol']).with_suffix(x).exists() for e in es)]
            buyuk = '.pdf' in bicim and tr.sinir_asan(es, float(a.get('max_mb', 15))) \
                and f"{mod}|{rel}|buyuk|{a.get('max_mb', 15)}" not in set(a.get('gizli_uyari', []))   # kullanıcı kapattıysa gösterilmez
            if oi_ok and not ad and not eksik and not buyuk and len(es) == es[0].get('bolumler', 1):
                continue
            if es[0].get('ki'):   # kaynak imzası olan kayıt: çekimler değişti mi kesin bilinir
                degisti = es[0]['ki'] != ki; yeni = max(0, n - es[0].get('n_is2', n)) if degisti else 0
            else:   # eski kayıt (kaynak imzası yok): benzersiz çekim sayısından ("(2)" kopyaları aynı çekimdir; önbellekteki sha ile)
                if sha_of is None:
                    sha_of = {r['yol']: r['sha'] for r in self.idx.q('SELECT yol, sha FROM dosya')}
                fl = {f.relative_to(self.root).as_posix() for d in uy for f in pathlib.Path(d).rglob('*') if f.suffix.lower() == '.is2'}
                once = sum(e['cekim'] for e in es); simdi = len({sha_of.get(f, f) for f in fl})
                degisti = simdi > once; yeni = max(0, simdi - once)
            fark = tr.dokum_fark(hedef, rel, es[0].get('ki'), tr.kaynak_dokum(self.root, uy)) if degisti and es[0].get('ki') else None
            ne = (tr.fark_yazi(fark) if fark else [f'{yeni} yeni çekim' if yeni else 'çekimler değişti']) if degisti else []
            e_im = es[0].get('im') or {}
            ne += [{'liste': 'pano listesi (Excel) değişti', 'secim': 'çekimlerin panosu seçildi'}[k] for k in ad if k == 'secim' or not degisti]
            if e_im:
                ne += [t for k, t in (('esik', 'eşikler değişti'), ('surum', 'program sürümü değişti')) if e_im.get(k) != im[k]]
            elif not oi_ok and not degisti:
                ne.append('eşikler ya da program sürümü değişti')
            ne += (['PDF/Excel eksik'] if eksik else []) + (['bölümü MB sınırını aşıyor'] if buyuk else [])
            if fark:
                yeni = len(fark['yeni'])
            out.append({'ne': ne, 'fark': {k: [y[len(rel) + 1:] if y.startswith(rel + '/') else y for y in v[:40]] for k, v in fark.items() if v} if fark else None,
                        'birim': rel, 'neden': 'degisti' if degisti else 'ad' if ad else 'surum' if not oi_ok else 'bicim' if eksik else 'buyuk' if buyuk else 'bicim',
                        'cekim': n, 'yeni': yeni, 'anahtar': f"{mod}|{rel}|buyuk|{a.get('max_mb', 15)}"})
        r = {'birimler': out, 'toplam': len(by), 'tum': tum}   # tum: bütün klasörlerin çekim sayısı (tahmini süre için)
        self._eks[mod] = (anahtar, r)
        return r

    def toparla_plan(self, mod):
        """"Toparla": üretim kararı gerektirmeyen bozuklukları toplar (yeni çekim / sürüm değişikliği dahil değil):
        sınırı aşan bölüm, eksik PDF/Excel, hata veren klasör, dizinde olmayan artık rapor dosyası, bu bilgisayarın sahipsiz
        kayıtları, eskimiş Dizin.html. Hiçbir şey silinmez: artık dosyalar _eski/, kayıtlar _kapanan/ altına taşınır."""
        import is_yonetimi
        if mod not in self.TOPLU or not self.root.is_dir():
            return {'yeniden': [], 'artik': [], 'kayit': [], 'dizin': False}
        hedef = self.cikti_kok() / self.TOPLU[mod]
        E = self.toplu_eksik(mod)['birimler']
        yeniden = {b['birim']: b['neden'] for b in E if b['neden'] in ('buyuk', 'bicim')}
        # son bilinen toplu durum yeter (yalnız hata listesi okunur); her seferinde baştan hesap ağda dakikalar sürüyordu (19.12.2026)
        m = next((x for x in (self._toplu_son if self._toplu_son and 'modlar' in self._toplu_son else self.toplu_durum())['modlar']
                  if x['mod'] == mod), {})
        if mod == 'tam':   # elle eleman eklenen çekimin klasörü: rapor bir kez yenilensin
            try:
                for b in tr.elle_eskiyen(tr.dizin_oku(hedef)):
                    yeniden.setdefault(b, 'elle')
            except OSError:
                pass
        for h in m.get('hatalar') or []:   # okunabilir çekimi olmayan klasör yeniden üretilerek düzelmez (veri sorunu): Toparla'ya girmez
            if 'Okunabilir IS2' not in h.get('mesaj', ''):
                yeniden.setdefault(h['birim'].replace('\\', '/'), 'hata')
        artik = []
        try:
            dz = tr.dizin_oku(hedef)
        except OSError:
            dz = None
        if dz is not None:   # dizindeki her klasörde, dizinde adı geçmeyen rapor dosyaları (yarım kalmış / eski bölümler)
            beklenen = {}
            for x in dz:
                beklenen.setdefault(tr.birim_of(x), set()).add(x['yol'].rsplit('/', 1)[-1].rsplit('.', 1)[0])
            for b, adlar in beklenen.items():
                d = hedef / b
                for f in d.iterdir() if d.is_dir() else []:
                    if f.is_file() and f.suffix.lower() in ('.pdf', '.xlsx') and f.stem not in adlar and not f.name.startswith('_'):
                        artik.append((hedef / b / f.name).relative_to(hedef).as_posix())
        kayit = [j for j in is_yonetimi.listele(self.cikti_kok(), self.TOPLU)['isler'] if j['mod'] == mod and j['bende'] and j['durum'] == 'sahipsiz']
        dizin = (tr.sis(hedef) / '_dizin.json').exists() and (not (hedef / 'Dizin.html').exists()
                                                       or (hedef / 'Dizin.html').stat().st_mtime < (tr.sis(hedef) / '_dizin.json').stat().st_mtime)
        return {'yeniden': [{'birim': k, 'neden': v} for k, v in sorted(yeniden.items())], 'artik': artik,
                'kayit': [{'pid': j['pid'], 'pc': j['pc']} for j in kayit], 'dizin': dizin, 'calisiyor': bool(m.get('calisiyor'))}

    def toparla(self, mod, cihaz='oto', ensemble=False):
        import is_yonetimi
        P = self.toparla_plan(mod); hedef = self.cikti_kok() / self.TOPLU[mod]; yap = []
        if P['artik']:   # silinmez: <tür>/_eski/<zaman>/<aynı yol>
            ek = hedef / '_eski' / time.strftime('%Y%m%d-%H%M%S')
            for r in P['artik']:
                try:
                    (ek / r).parent.mkdir(parents=True, exist_ok=True); os.replace(hedef / r, ek / r)
                except OSError:
                    pass
            yap.append(f"{len(P['artik'])} artık dosya _eski klasörüne taşındı")
        for k in P['kayit']:
            if not is_yonetimi.eylem(self.cikti_kok(), self.TOPLU, 'kapat', mod, k['pc'], k['pid']).get('hata'):
                yap.append(f"sahipsiz kayıt kapatıldı (pid {k['pid']})")
        tr.dizin_tazele(hedef, mod, zorla=True)
        if P['yeniden']:
            if P['calisiyor']:
                yap.append(f"{len(P['yeniden'])} klasör çalışan iş bitince yeniden üretilmek üzere sıraya eklendi")
                self.toplu_sira(mod, [b['birim'] for b in P['yeniden']], False, cihaz, ensemble)
            else:
                x = self.toplu_baslat(mod, [b['birim'] for b in P['yeniden']], False, cihaz, ensemble)
                yap.append(x['hata'] if x.get('hata') else f"{len(P['yeniden'])} klasör yeniden üretiliyor")
        is_yonetimi._gunluk(self.cikti_kok(), {'eylem': 'toparla', 'mod': mod, 'ayrinti': yap})
        yavas_kaydet(f"TOPARLA uygulandı {mod}: yeniden={[(x['birim'], x['neden']) for x in P['yeniden']]} artik={P['artik']} "
                     f"kayit={P['kayit']} → {' · '.join(yap) or 'yalnız rapor listesi yenilendi'}"[:2000])   # teşhis
        return {'ok': True, 'yapilan': yap}

    def gunluk_paketi(self):
        """Teşhis için tek metin dosyası: toplu üretim günlükleri, hata veren klasörlerin günlükleri, yavaş istekler.
        Rapor ya da IS2 içeriği girmez; yalnız günlük satırları (klasör adları, süreler, hata mesajları)."""
        def kuyruk(f, n):
            try:
                return '\n'.join(pathlib.Path(f).read_text(encoding='utf-8', errors='replace').splitlines()[-n:])
            except OSError as e:
                return f'(okunamadı: {e})'
        bol = [f'ThermalReporter günlük paketi · {time.strftime("%d.%m.%Y %H:%M:%S")} · sürüm {surum_no()}',
               f'arşiv ağda: {_ag_yolu_(self.root)} · çıktı ayrı klasör: {self.cikti_kok() != self.root / "RAPORLAR"}']
        T = self._toplu_son or {}
        for mod, ad in self.TOPLU.items():
            m = next((x for x in T.get('modlar') or [] if x.get('mod') == mod), {})
            bol.append(f'\n===== {ad}: rapor {m.get("rapor")} · hata {m.get("hata")} · çalışıyor {m.get("calisiyor")} =====')
            for h in m.get('hatalar') or []:
                bol.append(f'--- HATA {h["birim"]}: {h["mesaj"]}')
                g = self.toplu_gunluk(mod, h['birim'])
                for x in g.get('gunlukler') or []:
                    bol.append(f'[bölüm {x["bolum"]} · {x["zaman"]}]\n{x["metin"]}')
                if g.get('hata'):
                    bol.append(g['hata'])
            bol.append(f'--- üretim günlüğü (ortak, son 300 satır)\n' + kuyruk(tr.sis(self.cikti_kok() / ad) / '_uretim_gunlugu.txt', 300))
            bol.append(f'--- bu bilgisayardaki çalıştırma çıktısı (son 200 satır)\n' + kuyruk(OUT / f'_toplu_{mod}.log', 200))
        bol.append('\n===== yavaş istekler (son 400 satır) =====\n' + kuyruk(YAVAS_LOG, 400))
        bol.append('\n===== şu anki iş parçacıkları =====\n' + is_parcaciklari())
        d = OUT / '_teshis'; d.mkdir(parents=True, exist_ok=True)
        f = d / f'gunluk_{time.strftime("%Y%m%d_%H%M%S")}.txt'
        f.write_text(self.maskele('\n'.join(bol)), encoding='utf-8')
        return f

    def maskele(self, metin):
        """Paket herkese açık depoya gider: arşiv/çıktı yolları, sunucu adı/IP, bilgisayar ve kullanıcı adları gizlenir.
        Klasör (alan/pano) adları, süreler ve hata mesajları kalır."""
        import re
        for yol, ad in ((self.cikti_kok(), '<ÇIKTI>'), (self.root, '<ARŞİV>'), (OUT, '<YEREL>'), (ROOT, '<PROGRAM>'), (pathlib.Path.home(), '<EV>')):
            for v in {str(yol), str(yol).replace('\\', '/'), pathlib.Path(yol).as_posix()}:
                if len(v) > 3:
                    metin = re.sub(re.escape(v), lambda _m, a=ad: a, metin, flags=re.I)
        for k in {platform.node(), os.environ.get('USERNAME', ''), os.environ.get('COMPUTERNAME', ''), pathlib.Path.home().name}:
            if len(k) > 2:
                metin = re.sub(re.escape(k), '<GİZLİ>', metin, flags=re.I)
        metin = re.sub(r'(\\\\|//)[^\\/\s]+', r'\1<SUNUCU>', metin)   # UNC sunucu adı
        metin = re.sub(r'\b\d{1,3}(\.\d{1,3}){3}\b', '<IP>', metin)
        metin = re.sub(r'([A-Za-z]:[\\/]Users[\\/])[^\\/\s]+', r'\1<KULLANICI>', metin, flags=re.I)
        metin = re.sub(r'\S+ \([^)]*\) bilgisayarında', '<PC> (<KULLANICI>) bilgisayarında', metin)
        return metin

    def _bende_is_var(self):   # bu bilgisayarda süren üretim (başka bilgisayarınki güncellemeyi engellemez)
        try:
            if any(p and p.poll() is None for p in self.toplu_p.values()):
                return True
            if any(self.job(k).get('durum') in ('calisiyor', 'duraklatiliyor') for k in list(self.jobs)):
                return True
            return any(x.get('pc') == platform.node() and x.get('pid') and pid_canli(x['pid'])
                       for m in self.TOPLU for x in calisanlar(self.cikti_kok() / self.TOPLU[m]))
        except Exception:  # noqa: BLE001
            return False

    def _is_suruyor(self):   # toplu üretim, sırada iş ya da çalışan tek rapor işi var mı (önbelleğe dokunan bakım için)
        try:
            return (any(m.get('calisiyor') for m in self.toplu_durum()['modlar']) or bool(self.kuyruk)
                    or any(self.job(k).get('durum') in ('calisiyor', 'duraklatiliyor') for k in list(self.jobs)))
        except Exception:  # noqa: BLE001
            return True

    def yeniden_analiz(self, mod, kapsam, cihaz='oto'):
        """Ayarlar › Bakım ve teşhis (21.12.2026): seçilen kısmın (tüm arşiv, fabrika ya da alan klasörü) bu türdeki analizlerini
        bu bilgisayarın önbelleğinden VE ortak analiz deposundan siler, sonra o kısmı "güncel olsa da yeniden üret" ile başlatır.
        Ortak depodan da silinmezse sonuçlar oradan geri gelirdi (eski "önbelleği temizle" bu yüzden baştan analiz ettirmiyordu).
        Görüntü kesitleri, raporlar, arşiv ve ayarlar değişmez."""
        from rapor_index import cache_dir
        if mod not in self.TOPLU:
            return {'hata': 'bilinmeyen tür'}
        if any(m.get('calisiyor') for m in self.toplu_durum()['modlar']) or self.kuyruk:
            return {'hata': 'Toplu üretim çalışıyor ya da sırada iş var; bitince yeniden deneyin.'}
        if any(self.job(k).get('durum') in ('calisiyor', 'duraklatiliyor') for k in list(self.jobs)):
            return {'hata': 'Çalışan bir rapor işi var; bitince yeniden deneyin.'}
        for k in kapsam:
            if not (self.root / k).resolve().is_relative_to(self.root) or not (self.root / k).is_dir():
                return {'hata': f'klasör bulunamadı: {k}'}
        on = [k.replace('\\', '/').strip('/') + '/' for k in kapsam]
        shas = {r['sha'] for r in self.idx.q('SELECT yol, sha FROM dosya') if r['sha'] and (not on or any(r['yol'].startswith(p) for p in on))}
        if not shas:
            return {'hata': 'Bu kısımda henüz okunmuş çekim yok; "Arşivi yeniden tara" ile tarayıp yeniden deneyin.'}
        hizli = mod == 'hizli'; ad = 'analiz_hizli.json' if hizli else 'analiz.json'
        yerel = ortak = 0
        for s in shas:
            try:
                (cache_dir(s) / ad).unlink(); yerel += 1
            except FileNotFoundError:
                pass
            except OSError as e:
                return {'hata': f'Önbellekteki bir dosya silinemedi (açık olabilir): {e}'}
        kok = self.cikti_kok() / '_sistem' / 'analiz_ortak'
        try:
            dizinler = [d for d in kok.iterdir() if d.is_dir()] if kok.is_dir() else []
        except OSError as e:
            return {'hata': f'Ortak analiz deposuna ulaşılamadı: {e}'}
        for d in dizinler:   # anahtar klasörleri: yalnız bu türünkiler (tam ↔ hızlı ayrı)
            try:
                if (d / '_anahtar.txt').read_text(encoding='utf-8').strip().endswith('|hizli') != hizli:
                    continue
                adlar = {e.name[:-5] for e in os.scandir(d) if e.name.endswith('.json')}
            except OSError:
                continue
            for s in shas & adlar:
                try:
                    (d / f'{s}.json').unlink(); ortak += 1
                except OSError:
                    pass
        yavas_kaydet(f'BAKIM yeniden analiz ({mod}) kapsam={kapsam or "tüm arşiv"}: {len(shas)} çekim · yerel {yerel} · ortak {ortak} silindi')
        x = self.toplu_baslat(mod, kapsam, True, cihaz)
        if x.get('hata'):
            return {'hata': f'Analizler silindi ({len(shas)} çekim) ama üretim başlatılamadı: {x["hata"]} Arşiv raporu sekmesinden başlatın.'}
        return {'ok': True, 'mesaj': f'{len(shas)} çekim yeniden analiz edilecek; {self.TOPLU[mod]} başladı (Arşiv raporu sekmesinde izleyebilirsiniz).'}

    def gunluk_gonder(self):
        import teshis_gonder
        try:
            f = self.gunluk_paketi()
        except Exception as e:  # noqa: BLE001
            return {'hata': f'Günlük toplanamadı: {e}'}
        ok, msg = teshis_gonder.gonder(f, 'gunluk') if not (ROOT / 'PAKET.txt').exists() else (False, 'sürüm paketi kurulumu')
        if ok:
            return {'ok': True, 'yer': msg, 'dosya': str(f)}
        try:   # GitHub kullanılamıyor (depo kapalı / paket kurulumu): ortak klasöre bırakılır, geliştirici oradan alır
            d = self.cikti_kok() / '_sistem' / 'teshis'; d.mkdir(parents=True, exist_ok=True)
            hedef = d / f'{platform.node()}_{f.name}'; shutil.copy2(f, hedef)
            return {'ok': True, 'yer': f'ortak klasör: {hedef}', 'dosya': str(f)}
        except OSError as e:
            return {'hata': f'Gönderilemedi: {msg}; ortak klasöre de yazılamadı: {e}', 'dosya': str(f)}

    def toplu_gunluk(self, mod, birim):   # toplu_rapor'un ara klasöründeki (bölüm başına) uretim.log'lar, son 150 satır
        import hashlib
        if mod not in self.TOPLU:
            return {'hata': 'bilinmeyen tür'}
        d = OUT / '_toplu' / mod / tr.birim_ozeti(birim)
        out = []
        for f in sorted(d.glob('*/uretim.log')) if d.is_dir() else []:
            sat = f.read_text(encoding='utf-8', errors='replace').splitlines()
            out.append({'bolum': f.parent.name.lstrip('b').replace('_', ''), 'metin': '\n'.join(sat[-150:]),
                        'zaman': time.strftime('%d.%m %H:%M', time.localtime(f.stat().st_mtime))})
        return {'birim': birim, 'gunlukler': out} if out else {'hata': 'Bu klasörün günlüğü bu bilgisayarda yok (başka bilgisayarda üretilmiş olabilir).'}

    def toplu_birimler(self):   # kapsam seçimi için rapor birimleri (alan klasörleri), arşiv taramasından
        return sorted({p['alan_yol'] for p in self.status if p.get('alan_yol') and '/' in p['alan_yol']})

    def paket_eksik(self):   # üretimden önce: eksik Python paketi varsa açık mesaj (yoksa iş başlar, alt süreçte çöker)
        if getattr(self, '_paket_tamam', False):
            return None
        r = subprocess.run([PY, '-X', 'utf8', '-c',
                            'import importlib.util as u;print(",".join(m for m in ("PIL","openpyxl","reportlab","numpy","cv2","yaml","ultralytics","torch") if u.find_spec(m) is None))'],
                           capture_output=True, text=True, encoding='utf-8', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        eksik = (r.stdout or '').strip()
        if r.returncode == 0 and not eksik:
            self._paket_tamam = True; return None
        return (f'Eksik Python paketi: {eksik}. ' if eksik else 'Paket denetimi yapılamadı. ') + \
            'Uygulamayı kapatıp program klasöründeki Kur.cmd\'yi çalıştırın (eksikleri kurar), sonra Temiz_Baslat.cmd.'

    _baslat_kilit = threading.Lock()

    def toplu_baslat(self, *a, **k):
        """Aynı anda gelen iki başlatma isteği (iki pencere, hızlı ikinci tık) denetimi birlikte geçemesin."""
        if not self._baslat_kilit.acquire(timeout=30):
            return {'hata': 'Başka bir başlatma isteği sürüyor; birkaç saniye sonra yeniden deneyin.'}
        try:
            return self._toplu_baslat(*a, **k)
        finally:
            self._baslat_kilit.release()

    def _toplu_baslat(self, mod, kapsam, zorla, cihaz, ensemble=False, bicim=None):
        if mod not in self.TOPLU:
            return {'hata': 'bilinmeyen tür'}
        e = self.paket_eksik()
        if e:
            return {'hata': e}
        kl = kilit_bilgi(self.cikti_kok() / self.TOPLU[mod])
        if kl and kl.get('bende'):
            return {'hata': f"Bu bilgisayarda programın eski sürümüyle başlatılmış bir üretim sürüyor ({kl.get('basla')} başladı). "
                            "Bitmesini bekleyin ya da kartındaki “Eski işi durdur” ile durdurun.", 'eski_bende': True}
        if kl:
            return {'hata': f"{kl.get('pc')} bilgisayarında {kl.get('kullanici', '')} programın eski sürümüyle üretiyor ({kl.get('basla')} başladı); "
                            "o bitince ya da o bilgisayar güncellenince başlatın."}
        if any(m.get('calisiyor') for m in self.toplu_durum()['modlar'] if m['mod'] == mod):
            return {'hata': 'bu tür zaten çalışıyor'}
        for k in kapsam:
            if not (self.root / k).resolve().is_relative_to(self.root) or not (self.root / k).is_dir():
                return {'hata': f'klasör bulunamadı: {k}'}
        b = bicim or self.bicim_ayar()
        cmd = [PY, '-X', 'utf8', str(ROOT / 'toplu_rapor.py'), *kapsam, '--arsiv', str(self.root), '--cihaz', cihaz,
               '--hedef', str(self.cikti_kok())] \
            + (['--tam'] if mod == 'tam' else []) + (['--ensemble'] if mod == 'tam' and ensemble else []) + (['--zorla'] if zorla else []) \
            + ([] if b['excel'] else ['--excelsiz']) + ([] if b['pdf'] else ['--pdfsiz']) + ['--max-mb', str(b['max_mb'])] \
            + (['--yerel-kopya'] if self.yerel_kopya_acik() else [])
        if '--excelsiz' in cmd and '--pdfsiz' in cmd:
            return {'hata': 'PDF ve Excel ikisi birden kapalı; Çıktılar\'dan en az birini seçin.'}
        rapor_index.yaz_atomik(OUT / f'_toplu_{mod}_kapsam.json', json.dumps(kapsam, ensure_ascii=False), 5)   # Sürdür için
        lf = open(OUT / f'_toplu_{mod}.log', 'w', encoding='utf-8')
        self.toplu_t0[mod] = time.time()   # bu çalıştırmanın başlangıcı: günlükte henüz kendi satırı yokken eskisi gösterilmesin
        y = self.cpu_yuzde()
        self.toplu_p[mod] = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, cwd=str(ROOT), env=self.alt_env(),
                                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0) | cpu_sinir.oncelik(y))
        cpu_sinir.bagla(self.toplu_p[mod], y)
        return {'ok': True}

    def alt_env(self):
        """Rapor üreten alt süreçlerin ortamı: ortak analiz deposu (bilgisayarlar arası, 20.12.2026). Toplu üretim bunu kendi
        kuruyordu; Rapor üret ve tek çekim analizi kullanmıyor, önbelleği boş bilgisayarda her çekimi baştan analiz ediyordu."""
        e = dict(os.environ); e['FLUKE_ORTAK_ANALIZ'] = str(self.cikti_kok() / '_sistem' / 'analiz_ortak')
        return e

    def onbellek_temizle(self):
        """Sınır değişti: aşan görüntüler arka planda hemen silinsin. Arşiv henüz taranmadıysa ya da iş sürüyorsa günlük bakıma kalır."""
        g = getattr(self, '_guncel_sha', None)
        if g and not self._is_suruyor():
            threading.Thread(target=onbellek_bakim, args=(g, self.cikti_kok() / '_sistem' / 'analiz_ortak'), kwargs={'zorla': True}, daemon=True).start()

    @staticmethod
    def cpu_yuzde():
        return cpu_sinir.gecerli(ayar_oku().get('cpu_sinir', 0))

    def yerel_kopya_acik(self):
        """Çekimler üretimden önce bu bilgisayara kopyalanır mı: arşiv ağdaysa her zaman (ağdan tek tek okumak saatler sürer);
        arşiv bu bilgisayardaysa hiç. Kopyanın iş bitince saklanıp saklanmayacağı ayrı ayar (kopya_sakla, varsayılan: silinir)."""
        from rapor_index import _ag_yolu
        return bool(self.secili) and _ag_yolu(self.root)

    @staticmethod
    def kopya_boyutu():
        k = OUT / '_arsiv_kopya'
        try:
            return sum(f.stat().st_size for f in k.rglob('*') if f.is_file()) if k.is_dir() else 0
        except OSError:
            return 0

    def kopya_temizle(self):
        """Bu bilgisayarda üretim sürmüyor ve sırada iş yoksa: arşivin yerel kopyası (saklama kapalıysa) ve toplu üretimin
        yerel çalışma kopyaları (PDF/Excel/HTML ve görseller; ortak klasöre yazıldılar, saklama kapalıysa) silinir.
        Günlükler (uretim.log) ve küçük kayıtlar kalır: İş yönetimi ve hata ayrıntısı onları okur."""
        a = ayar_oku(); k = OUT / '_arsiv_kopya'
        ayna = k.is_dir() and not a.get('kopya_sakla')
        calisma = not a.get('calisma_sakla') and (OUT / '_toplu').is_dir()
        if not (ayna or calisma):
            return True
        if self.kuyruk or any(p.poll() is None for p in self.toplu_p.values() if p) \
                or any(j.get('durum') == 'kopyalaniyor' or (j.get('durum') in ('calisiyor', 'duraklatiliyor') and self._canli(i)[0])
                       for i, j in list(getattr(self, 'jobs', {}).items())) \
                or any(m.get('calisiyor') for m in self.toplu_durum()['modlar']):
            return 'mesgul'   # üretim sürüyor / sırada iş var: sonra yeniden denenir
        if ayna:
            shutil.rmtree(k, ignore_errors=True)
        if calisma:
            for d in sorted((OUT / '_toplu').rglob('*'), key=lambda x: -len(x.parts)):
                try:
                    if d.is_dir() and d.name == 'img':
                        shutil.rmtree(d, ignore_errors=True)
                    elif d.is_file() and d.suffix.lower() in ('.pdf', '.xlsx', '.html'):
                        d.unlink()
                except OSError:
                    pass
        return True

    def kopya_kontrol_ikisi(self, zorla=False, ensemble=False):
        """Hızlı + tam tuşu için tek kontrol: arşiv bir kez taranır, iki taramanın üreteceği klasörlerin birleşimi bir kez
        hesaplanır; iki tarama da aynı yerel kopyayı kullandığı için kopyalanacak miktar da tek."""
        if not self.yerel_kopya_acik():
            return {'kopya': False}
        import rapor_index
        rapor_index.liste_temizle()   # karar taze listeyle verilir (yeni çekim atlanmasın); kontrol içinde arşiv yine bir kez gezilir
        try:
            b = self.bicim_ayar(); bic = [x for x, ac in (('.pdf', b['pdf']), ('.xlsx', b['excel'])) if ac]
            hedefler = {m: self.cikti_kok() / self.TOPLU[m] for m in ('hizli', 'tam')}
            bl = tr.birimler(self.root, [''], haric=[h for x in hedefler.values() for h in (x.parent, x)])
            gerek = {m: tr.uretilecekler(self.root, bl, hedefler[m], m + ('+ens' if m == 'tam' and ensemble else ''), bic, b['max_mb'], zorla)
                     for m in ('hizli', 'tam')}
            birlesik = list({str(x[0]): x for m in gerek for x in gerek[m]}.values())
            if not birlesik:
                return {'kopya': False, 'guncel': True, 'birim': len(bl)}
            k = tr.kopya_ihtiyaci(self.root, tr.kopya_kapsami(self.root, [], birlesik), 'tam')
            k['birim_hizli'], k['birim_tam'], k['birim_top'] = len(gerek['hizli']), len(gerek['tam']), len(bl)
        except Exception as e:  # noqa: BLE001
            import traceback; yavas_kaydet('BAŞLATMA kontrolü HATA ' + traceback.format_exc()[-1500:])   # teşhis
            return {'kopya': False, 'uyari': f'{type(e).__name__}: {e}'}
        return {**k, 'kopya': True, 'yetmez': k['bos'] < k['gerekli'], 'sure_dk': round(k['kopyalanacak'] / 10e6 / 60)}

    def kopya_kontrol(self, mod, kapsam, zorla=False, ensemble=False):
        """Başlatmadan önce: kopyalanacak yalnız üretilecek klasörler (ortak klasörde güncel olanlar kopyalanmaz)."""
        if not self.yerel_kopya_acik():
            return {'kopya': False}
        import rapor_index
        rapor_index.liste_temizle()   # karar taze listeyle verilir (yeni çekim atlanmasın); kontrol içinde arşiv yine bir kez gezilir
        mod = mod if mod in ('hizli', 'tam') else 'hizli'
        try:
            hedef = self.cikti_kok() / self.TOPLU[mod]; b = self.bicim_ayar()
            bl = tr.birimler(self.root, kapsam or [''], haric=[hedef.parent, hedef])
            bic = [x for x, ac in (('.pdf', b['pdf']), ('.xlsx', b['excel'])) if ac]
            gerek = tr.uretilecekler(self.root, bl, hedef, mod + ('+ens' if mod == 'tam' and ensemble else ''), bic, b['max_mb'], zorla)
            if not gerek:
                return {'kopya': False, 'guncel': True, 'birim': len(bl)}
            k = tr.kopya_ihtiyaci(self.root, tr.kopya_kapsami(self.root, kapsam, gerek), mod)
            k['birim'], k['birim_top'] = len(gerek), len(bl)
        except Exception as e:  # noqa: BLE001
            import traceback; yavas_kaydet('BAŞLATMA kontrolü HATA ' + traceback.format_exc()[-1500:])   # teşhis
            return {'kopya': False, 'uyari': f'{type(e).__name__}: {e}'}
        return {**k, 'kopya': True, 'sakla': bool(ayar_oku().get('kopya_sakla')), 'yetmez': k['bos'] < k['gerekli'], 'sure_dk': round(k['kopyalanacak'] / 10e6 / 60)}

    @staticmethod
    def bicim_ayar():   # toplu üretimin şu anki çıktı ayarları (sıraya eklenen iş bunları eklendiği andaki haliyle taşır)
        a = ayar_oku()
        return {'pdf': a.get('pdf', True) is not False, 'excel': bool(a.get('excel')), 'max_mb': a.get('max_mb', 15)}

    def sira_yaz(self):
        """Sırayı diske yazar: yerelde (kalıcı) ve ortak çıktı klasöründe _sira/<bilgisayar>.json (başka bilgisayarlar salt okunur
        görür; her bilgisayar yalnız kendi dosyasını yazar, kilit gerekmez). Sıra boşsa ortak dosya silinir."""
        try:
            rapor_index.yaz_atomik(SIRA_F, json.dumps(self.kuyruk, ensure_ascii=False, indent=1), 5)
        except OSError:
            pass
        try:
            f = tr.sis(self.cikti_kok()) / '_sira' / f'{platform.node()}.json'
            if self.kuyruk:
                f.parent.mkdir(parents=True, exist_ok=True)
                tr.yaz_atomik(f, json.dumps({'pc': platform.node(), 'kullanici': os.environ.get('USERNAME', ''), 'zaman': time.time(),
                                           'sira': [{k: x.get(k) for k in ('ad', 'kapsam', 'zorla', 'cihaz', 'ensemble', 'bicim', 'eklendi')} for x in self.kuyruk]}, ensure_ascii=False), 5)
            else:
                f.unlink(missing_ok=True)
        except OSError:   # ortak klasöre ulaşılamıyor: sıra yerelde yine de kalıcı
            pass

    def diger_siralar(self):   # ortak çıktı klasöründe başka bilgisayarların sırası (salt okunur)
        out = []
        d = tr.sis(self.cikti_kok()) / '_sira'
        for f in d.glob('*.json') if d.is_dir() else []:
            try:
                x = json.loads(f.read_text(encoding='utf-8'))
                if x.get('pc') != platform.node() and x.get('sira'):
                    x['bayat'] = tr.simdi(d) - f.stat().st_mtime > 900   # 15 dk yenilenmemiş: o bilgisayarda uygulama kapalı, sıra bekliyor
                    out.append(x)
            except Exception:  # noqa: BLE001
                pass
        return out

    def _kuyruk_isle(self):
        son_nabiz = 0
        while True:
            time.sleep(4)
            try:
                if self.kuyruk and time.time() - son_nabiz > 300:   # ortak sıra dosyası canlı kalsın
                    self.sira_yaz(); son_nabiz = time.time()
                if self.kuyruk and not any(m.get('calisiyor') for m in self.toplu_durum()['modlar']):
                    k = self.kuyruk[0]
                    try:
                        x = self.toplu_baslat(k['mod'], k['kapsam'], k['zorla'], k['cihaz'], k.get('ensemble', False), k.get('bicim'))
                    except Exception as e:  # noqa: BLE001  — iş sessizce kaybolmasın: sırada kalır, hata gösterilir, sonra yeniden denenir
                        self.kuyruk_hata = f"{self.TOPLU[k['mod']]}: başlatılamadı ({e}); sırada bekliyor, yeniden denenecek"
                        yavas_kaydet(f'SIRA başlatılamadı: {e}'); time.sleep(26)
                        continue
                    if self.kuyruk and self.kuyruk[0] is k:
                        self.kuyruk.pop(0)
                    self.sira_yaz()
                    self.kuyruk_hata = f"{self.TOPLU[k['mod']]}: {x['hata']}" if x.get('hata') else ''
                # iş bitince (ve açılışta bir kez) yerel kopyalar temizlenir; üretim sürerken bayrak sıfırlanır
                if any(p and p.poll() is None for p in self.toplu_p.values()):
                    self._temiz = False
                elif not getattr(self, '_temiz', False) and time.time() - getattr(self, '_kt_son', 0) > 30:
                    self._kt_son = time.time(); self._temiz = self.kopya_temizle() != 'mesgul'
            except Exception:  # noqa: BLE001
                pass

    def toplu_sira(self, mod, kapsam, zorla, cihaz, ensemble=False):
        if mod not in self.TOPLU:
            return {'hata': 'bilinmeyen tür'}
        e = self.paket_eksik()
        if e:
            return {'hata': e}
        ks = sorted(kapsam); ad = self.TOPLU[mod] + ' · ' + (', '.join(kapsam) or 'tüm arşiv')
        if any(k['mod'] == mod and sorted(k['kapsam']) == ks for k in self.kuyruk):
            return {'hata': f'{ad} zaten sırada.'}
        durum = {m['mod']: m for m in self.toplu_durum()['modlar']}
        if durum[mod].get('calisiyor') and sorted(durum[mod].get('son_kapsam') or []) == ks:
            return {'hata': f'{ad} şu an çalışıyor; sıraya ikinci kez eklenmedi.'}
        self.kuyruk.append({'id': str(int(time.time() * 1000)), 'mod': mod, 'ad': self.TOPLU[mod], 'kapsam': kapsam, 'zorla': zorla,
                            'cihaz': cihaz, 'ensemble': ensemble, 'bicim': self.bicim_ayar(), 'eklendi': time.strftime('%d.%m %H:%M')})
        self.sira_yaz()
        return {'ok': True, 'sira': len(self.kuyruk)}

    def sira_duzenle(self, sil=None, tasi=None, yon=0):   # sıradan çıkar ya da bir yukarı / aşağı taşı (id ile)
        i = next((n for n, k in enumerate(self.kuyruk) if k.get('id') in (sil, tasi)), None)
        if i is None:
            return {'hata': 'sırada böyle bir iş yok (başlamış olabilir)'}
        if sil:
            self.kuyruk.pop(i)
        elif 0 <= i + yon < len(self.kuyruk):
            self.kuyruk[i], self.kuyruk[i + yon] = self.kuyruk[i + yon], self.kuyruk[i]
        self.sira_yaz()
        return {'ok': True}

    @staticmethod
    def iptal_isareti(mod):   # duraklatılmış üretimi "iptal et": o duraklatma satırı artık Sürdür göstermez
        try:
            return (OUT / f'_toplu_{mod}_iptal.txt').read_text(encoding='utf-8')
        except OSError:
            return None

    def toplu_iptal(self, mod):
        """Çalışıyorsa hemen durdurur (toplu_rapor yarım klasörleri ortak klasöre yazmadan çıkar); duraklatılmışsa Sürdür'ü kaldırır."""
        if mod not in self.TOPLU:
            return {'hata': 'bilinmeyen tür'}
        p = self.toplu_p.get(mod)
        if p and p.poll() is None:
            f = OUT / '_toplu' / mod / '_iptal'; f.parent.mkdir(parents=True, exist_ok=True); f.touch()
            return {'ok': True, 'calisiyor': True}
        m = next((x for x in self.toplu_durum()['modlar'] if x['mod'] == mod), {})
        if m.get('calisiyor') and any(x.get('pc') == platform.node() and x.get('mod') == mod and x.get('pid') and pid_canli(x['pid'])
                                      for x in calisanlar(self.cikti_kok() / self.TOPLU[mod])):
            # program kapatılıp açılınca süreç bu pencereye ait değil ama bu bilgisayarda: iptal dosyasını o süreç izliyor
            f = OUT / '_toplu' / mod / '_iptal'; f.parent.mkdir(parents=True, exist_ok=True); f.touch()
            return {'ok': True, 'calisiyor': True}
        if m.get('calisiyor'):
            return {'hata': 'Bu üretim başka bir pencereden ya da bilgisayardan başlatılmış; buradan iptal edilemez, Duraklat\'ı kullanın.'}
        d = tr.sis(self.cikti_kok() / self.TOPLU[mod]) / '_uretim_gunlugu.txt'
        try:
            son = [x.rstrip('\n') for x in d.read_text(encoding='utf-8').splitlines() if x.strip()][-1]
            (OUT / f'_toplu_{mod}_iptal.txt').write_text(son, encoding='utf-8')
        except (OSError, IndexError):
            pass
        return {'ok': True}

    def toplu_durdur(self, mod):
        if mod not in self.TOPLU:
            return {'hata': 'bilinmeyen tür'}
        d = self.cikti_kok() / self.TOPLU[mod]
        if d.is_dir():
            tr.durdur_yolu(d, platform.node()).parent.mkdir(parents=True, exist_ok=True); tr.durdur_yolu(d, platform.node()).touch()   # yalnız bu bilgisayarın üretimi duraklar
        return {'ok': True}

    def tek_kok(self):   # Raporlar sekmesindeki (toplu olmayan) raporların kökü: ayarda seçilmişse o, yoksa bu bilgisayardaki ciktilar
        c = ayar_oku().get('tek_cikti')
        return pathlib.Path(c) if c else OUT

    ANA_LISTE = 'Raporlar - ana liste.html'

    def ana_liste_yaz(self):
        """Raporlar sekmesi çıktılarının ana sayfası (21.12.2026): Tek raporlar klasöründeki tekil raporlar ve "Klasör raporları"
        altındaki her işin rapor listesi tek sayfada, göreli bağlantılarla. Klasör bütün olarak taşınırsa bağlantılar çalışır;
        tek başına taşınması gerekmez. Her iş bitince ve Raporlar sekmesi açılınca yazılır (içerik değişmediyse dokunulmaz)."""
        import html as _h
        e = _h.escape; kok = self.tek_kok(); q = lambda p: quote(p.as_posix())
        try:
            idx = {r['ad']: r for r in self.idx.q('SELECT * FROM rapor')}
        except Exception:  # noqa: BLE001
            idx = {}
        tek, bol = [], []
        try:
            dirs = sorted((d for d in kok.iterdir() if d.is_dir() and not d.name.startswith(('_', '.')) and d.name != self.YEREL_TOPLU),
                          key=lambda d: d.stat().st_mtime, reverse=True)
        except OSError:
            dirs = []
        for d in dirs:
            pdf = rapor_dosya(OUT / d.name, '.pdf').name; xl = rapor_dosya(OUT / d.name, '.xlsx').name
            pdf = d / pdf if (d / pdf).is_file() else None; xl = d / xl if (d / xl).is_file() else None
            if not pdf and not xl:
                continue
            r = idx.get(d.name, {}); f = pdf or xl
            tek.append((d.name, r, time.strftime('%d.%m.%Y %H:%M', time.localtime(f.stat().st_mtime)), pdf, xl))
        bk = kok / self.YEREL_TOPLU
        try:
            isler = sorted((d for d in bk.iterdir() if d.is_dir() and not d.name.startswith('_')), key=lambda d: d.name.lower()) if bk.is_dir() else []
        except OSError:
            isler = []
        for d in isler:
            for tur in ('Tam tarama', 'Hızlı tarama'):
                h = d / tur; lf = tr.dizin_dosyasi(h)
                if not lf.is_file():
                    continue
                try:
                    dz = tr.dizin_oku(h)
                except OSError:
                    dz = []
                s = {k: sum(x.get(k, 0) or 0 for x in dz) for k in ('pano', 'cekim', *tr.SEV)}
                bol.append((d.name, tur, len(dz), s, time.strftime('%d.%m.%Y %H:%M', time.localtime(lf.stat().st_mtime)), lf))
        def dosya_bag(pdf, xl):
            return ' · '.join(f'<a href="{q(p.relative_to(kok))}">{t}</a>' for p, t in ((pdf, 'PDF'), (xl, 'Excel')) if p)
        sv = lambda n, k: f'<td class="c" style="{"color:" + {"Acil": "#c62828", "Öncelikli": "#ef6c00", "İzle": "#8a6100"}[k] + ";font-weight:700" if n else "color:#bbb"}">{n or "·"}</td>'
        sat_b = ''.join(f'<tr><td><a href="{q(lf.relative_to(kok))}">{e(ad)}</a></td><td>{e(tur)}</td><td class="c">{n}</td><td class="c">{s["pano"]}</td>'
                        f'<td class="c">{s["cekim"]}</td>' + ''.join(sv(s[k], k) for k in tr.SEV) + f'<td>{zm}</td></tr>' for ad, tur, n, s, zm, lf in bol)
        sat_t = ''.join(f'<tr><td>{e(ad)}</td><td class="c">{r.get("cekim", "") or ""}</td>'
                        + ''.join(sv(r.get({"Acil": "acil", "Öncelikli": "oncelikli", "İzle": "izle"}[k]) or 0, k) for k in tr.SEV)
                        + f'<td>{zm}</td><td>{dosya_bag(pdf, xl)}</td></tr>'
                        for ad, r, zm, pdf, xl in tek)
        th = lambda *a: '<tr>' + ''.join(f'<th>{x}</th>' for x in a) + '</tr>'
        govde = ((f'<h2>Klasörlere bölünmüş raporlar</h2><p class="s">Her satır bir işin rapor listesini açar.</p><table>{th("İş", "Tür", "Rapor", "Pano", "Çekim", *tr.SEV, "Güncelleme")}{sat_b}</table>' if bol else '')
                 + (f'<h2>Tek raporlar</h2><table>{th("Rapor", "Çekim", *tr.SEV, "Tarih", "Dosya")}{sat_t}</table>' if tek else '')
                 or '<p class="s">Henüz rapor yok.</p>')
        metin = ('<!doctype html><html lang="tr"><head><meta charset="utf-8"><title>Termal raporlar — ana liste</title><style>'
                 'body{font:14px/1.45 system-ui,Segoe UI,Arial,sans-serif;color:#1b1e24;margin:24px auto;max-width:1000px;padding:0 16px}'
                 'h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:26px 0 4px}.s{color:#626a77;margin:0 0 10px}'
                 'table{border-collapse:collapse;width:100%}th,td{border:1px solid #d5d9e0;padding:5px 8px}th{background:#f5f6f8;text-align:left}'
                 '.c{text-align:center;font-variant-numeric:tabular-nums}a{color:#1a5fb4;text-decoration:none}a:hover{text-decoration:underline}'
                 '</style></head><body><h1>Termal raporlar — ana liste</h1><p class="s">ThermalReporter › Raporlar sekmesinde üretilen raporlar. '
                 'Bu sayfa her rapor üretilince kendiliğinden güncellenir; klasörle birlikte taşınırsa bağlantılar çalışmaya devam eder.</p>'
                 + govde + '</body></html>')
        f = kok / self.ANA_LISTE
        try:
            if not (f.is_file() and f.read_text(encoding='utf-8') == metin):
                tr.yaz_atomik(f, metin)
        except OSError:
            pass

    def teslim(self, j):
        """Tek rapor ayarda seçilen klasöre de kopyalanır (çalışma kopyası ciktilar'da kalır: arayüz oradan gösterir).
        Yalnız PDF/Excel/HTML; aynı adlı eski dosyanın üstüne yazılır."""
        if not ayar_oku().get('tek_cikti'):
            return None
        j['teslim_suruyor'] = True
        src = OUT / j['rapor']; hedef = self.tek_kok() / j['rapor']
        try:
            hedef.mkdir(parents=True, exist_ok=True)
            var = set()
            for f in src.iterdir():
                if f.is_file() and f.suffix.lower() in ('.pdf', '.xlsx', '.html'):
                    if not tr.kopyala_atomik(f, hedef / f.name):   # dosya açık ya da ağ yok: başarı sayılmasın
                        raise OSError(f'{f.name}: ' + getattr(tr.KOPYA_NEDEN, 'metin', 'kopyalanamadı').replace('ortak klasöre', 'seçtiğiniz klasöre').replace('kapatıp yeniden üretin', "kapatıp 'Yeniden kopyala'ya basın"))
                    var.add(f.name)
            for f in hedef.glob('* - Part *.pdf'):   # önceki üretimin parçaları (rapor daha az parçaya bölündüyse ya da bölünmediyse)
                if f.name not in var:
                    f.unlink(missing_ok=True)
            j['teslim'] = str(hedef); j.pop('teslim_hata', None); self._isler_yaz(); return hedef
        except Exception as e:  # noqa: BLE001  (ağ kesintisi vb.: rapor ciktilar'da duruyor)
            j['teslim_hata'] = str(e); self._isler_yaz(); return None
        finally:
            j.pop('teslim_suruyor', None)

    def tek_degis(self, yol, sec, varsayilan):
        if varsayilan:
            ayar_yaz(tek_cikti=None); return {'ok': True}
        if sec:
            yol = klasor_penceresi('Raporlar sekmesindeki raporların yazılacağı klasörü seçin', self.tek_kok())
            if yol is None:
                return {'hata': 'Klasör seçme penceresi açılamadı.'}
            if not yol:
                return {'iptal': True}
        p = pathlib.Path(str(yol or '')).expanduser()
        if not p.is_dir():
            return {'hata': 'klasör bulunamadı'}
        p = p.resolve()
        if self.root.is_dir() and (p == self.root or p.is_relative_to(self.root)):
            return {'hata': 'Arşivin içi seçilemez; arşiv dışında bir klasör seçin.'}
        ayar_yaz(tek_cikti=None if p == OUT.resolve() else str(p))
        return {'ok': True, 'cikti': str(p)}

    def cikti_kok(self):   # toplu raporların kökü: ayarda seçilmişse o, yoksa arşivin içindeki RAPORLAR
        c = ayar_oku().get('cikti')
        return pathlib.Path(c) if c else self.root / 'RAPORLAR'

    def cikti_degis(self, yol, sec, varsayilan, yapi):
        if varsayilan:
            ayar_yaz(cikti=None); return {'ok': True}
        if sec:
            yol = klasor_penceresi('Raporların yazılacağı klasörü seçin', self.cikti_kok().parent)
            if yol is None:
                return {'hata': 'Klasör seçme penceresi açılamadı; klasör yolunu yazarak seçin.'}
            if not yol:
                return {'iptal': True}
        p = pathlib.Path(str(yol or '')).expanduser()
        if not p.is_dir():
            return {'hata': 'klasör bulunamadı'}
        p = p.resolve()
        if self.root.is_dir() and p != self.root / 'RAPORLAR' and (p == self.root or (p.is_relative_to(self.root) and not p.is_relative_to(self.root / 'RAPORLAR'))):
            return {'hata': 'Çıktı, kaynak çekim klasörlerinin içine yazılamaz; arşivin RAPORLAR klasörünü ya da arşiv dışında bir klasör seçin.'}
        ayar_yaz(cikti=None if p == self.root / 'RAPORLAR' else str(p))
        return {'ok': True, 'cikti': str(p)}

    # -- pano listeleri ve klasörleme
    def klas(self):
        with self.lock:
            if not hasattr(self, '_klas'):
                self._klas = pano_klasorle.Is(); self._klas.hedef = ayar_oku().get('klasorle_hedef') or ''
        if not self._klas.mesgul():
            self._klas.liste_kok = str(self.root)
        return self._klas

    def panolar(self):
        if not self.root.is_dir():
            return {'satir': [], 'hata': 'Arşiv klasörü seçilmedi ya da ulaşılamıyor.'}
        L = pano_klasorle.Listeler(self.root, OUT / '_pano_listeleri_ekran.json')
        dur = {p.get('anahtar'): p for p in self.status}; out = []
        for t, (g, adlar) in L.kod.items():
            p = dur.get(f'{g}|{t}') or {}; b = L.bolge(t)
            out.append({'kod': pano_klasorle.kod_yaz(t), 'ad': adlar, 'g': g, 'grup': tp.GROUPS[g], 'bolge': b,
                        'bolge_ad': f'{b} · {rapor_index.tr_baslik(pano_klasorle.BOLGE[b])}' if b else '',
                        'cekim': p.get('cekim', 0), 'pano': p.get('kod') if p.get('cekim') else ''})
        return {'satir': out, 'sorun': L.sorun, 'excel': [f.name for f in self.liste_excel()]}

    def liste_excel(self):
        """Arşivdeki pano listesi Excel'leri (programın okudukları)."""
        try:
            return [f for f in tp.liste_dosyalari(self.root) if tp.token(f.stem) in tp.CATALOGUES.values()]
        except OSError:
            return []

    def liste_sayfa(self, g):
        """Bir pano listesi Excel'i, sayfa görünümü için: Excel sırasıyla satırlar ve karekod resimleri. Değişmeyen dosya bellekten."""
        import base64
        import pano_liste
        ad = tp.CATALOGUES.get(g); f = next((x for x in self.liste_excel() if tp.token(x.stem) == ad), None)
        if not f:
            return {'hata': 'Bu listenin Excel dosyası bulunamadı ya da arşive ulaşılamıyor.'}
        try:
            z = f.stat(); k = (str(f), z.st_size, z.st_mtime); B = self.__dict__.setdefault('_liste_bellek', {})
            if B.get(g, (None,))[0] != k:
                R, diger = pano_liste.oku(f)
                for r in R:
                    r['t'] = pano_klasorle.kod_yaz(tp.token(r['kod'])) if r['kod'] else ''
                    r['qr_farkli'] = bool(r['qr'] and r['qr_kod'] and tp.token(r['qr_kod']) != tp.token(r['kod']))
                    r['qr'] = base64.b64encode(r['qr']).decode() if r['qr'] else ''
                B[g] = (k, {'dosya': f.name, 'satir': R, 'diger': diger, 'tarih': time.strftime('%d.%m.%Y %H:%M', time.localtime(z.st_mtime))})
            return B[g][1]
        except Exception as e:  # noqa: BLE001  — açık/bozuk Excel: sayfa, programın bildiği listeyi karekodsuz gösterir
            yavas_kaydet(f'LİSTE okunamadı {f.name}: {type(e).__name__}: {e}')
            return {'hata': f'{f.name} şu an okunamadı (başka yerde açık olabilir); karekodsuz gösteriliyor.'}

    def liste_ac(self, b):
        """Pano listesi Excel'ini Excel'de ya da bulunduğu klasörde açar (program yazmaz). Yalnız listedeki dosyalar açılır."""
        L = self.liste_excel()
        if not L:
            return {'hata': 'Pano listesi Excel dosyaları bulunamadı ya da arşive ulaşılamıyor.'}
        if b.get('ad'):
            f = next((x for x in L if x.name == b['ad']), None)
            if not f:
                return {'hata': 'Bu Excel artık yok; sayfayı yenileyin.'}
            os.startfile(str(f))
        else:
            os.startfile(str(L[0].parent))
        return {'ok': True}

    def klasorle(self, b):
        """Klasörleme sayfasının işlemleri; kaynak dosyalar yalnız okunur."""
        k = self.klas(); a = b.get('islem'); bas = self.root if self.root.is_dir() else pathlib.Path.home()
        plan = {'arsiv': self.root if self.root.is_dir() else None, 'onbellek': OUT / '_pano_listeleri_ekran.json'}
        if a in ('klasor', 'dosya', 'hedef'):
            if k.mesgul():
                raise ValueError('Klasörleme sürüyor; önce durdurun.')
            if b.get('yol'):
                y = [str(b['yol']).strip().strip('"')]
            elif a == 'dosya':
                y = is2_penceresi('Klasörlenecek IS2 dosyalarını seçin (Ctrl ile birden çok)', bas)
            else:
                y = klasor_penceresi('Çıktı klasörünü seçin' if a == 'hedef' else 'IS2 dosyalarının bulunduğu klasörü seçin',
                                     k.hedef if a == 'hedef' and k.hedef and pathlib.Path(k.hedef).is_dir() else bas)
                y = None if y is None else [y] if y else []
            if y is None:
                return {'hata': 'Seçme penceresi açılamadı; "Yolu yaz…" ile yapıştırın.'}
            if not y:
                return {'iptal': True}
            y = [os.path.abspath(x) for x in y]
            if a == 'hedef':
                if not pathlib.Path(y[0]).is_dir():
                    return {'hata': 'Klasör bulunamadı: ' + y[0]}
                k.degis(hedef=y[0]); ayar_yaz(klasorle_hedef=y[0])
            else:
                yok = [x for x in y if not (pathlib.Path(x).is_dir() or (pathlib.Path(x).is_file() and x.lower().endswith('.is2')))]
                if yok:
                    return {'hata': 'Klasör ya da IS2 dosyası bulunamadı: ' + yok[0]}
                k.degis(kaynak=list(dict.fromkeys(k.kaynak + y)))
        elif a == 'cikar':
            k.degis(kaynak=[x for x in k.kaynak if x != b['yol']] if b.get('yol') else [])
        elif a == 'alt':
            k.degis(alt=bool(b.get('alt')))
        elif a == 'onizle':
            k.onizle(**plan)
        elif a == 'elle':
            if not str(b.get('kod', '')).strip():
                return {'hata': 'Pano kodunu yazın.'}
            k.elle_yaz([int(n) for n in b.get('no') or []], str(b['kod']).strip()[:60], **plan)
        elif a in ('yerlestir', 'geri'):   # kopyalandıktan sonra karar verilemeyenler klasöründe duranlar
            if k.mesgul():
                raise ValueError('Klasörleme sürüyor; önce bitmesini bekleyin.')
            if a == 'geri':
                n = pano_klasorle.geri_al(k.son); yavas_kaydet(f'KARARSIZ geri alındı: {n} dosya'); k.son = []; r = {'ok': True, 'n': n}
            else:
                if not str(b.get('kod', '')).strip():
                    return {'hata': 'Pano kodunu yazın.'}
                sec = set(b.get('yol') or []); og = [o for o in k.bek if o['yol'] in sec and not o['bozuk']]
                if not og:
                    return {'hata': 'Seçili çekim yok.'}
                r = pano_klasorle.yerlestir(og, str(b['kod']).strip()[:60], self.liste(), plan['arsiv']); k.son = r['tasinan']
                yavas_kaydet(f"KARARSIZ yerleştirildi: {len(r['tasinan'])} dosya → {r['yer']}" + (f" · {len(r['hata'])} hata" if r['hata'] else ''))
            if self.root.is_dir() and any(pathlib.Path(o['kok']) == self.root for o in k.bek):
                threading.Thread(target=self.refresh, daemon=True).start()
            return r
        elif a == 'kopyala':
            def bitince(s):
                yavas_kaydet(f"KLASÖRLEME bitti: {s['kopya']} dosya kopyalandı, {len(s['hata'])} hata → {k.hedef}")
                h = pathlib.Path(k.hedef)
                if s['kopya'] and self.root.is_dir() and (h == self.root or h.is_relative_to(self.root) or self.root.is_relative_to(h)):
                    self.refresh()   # açık arşive eklendi: ekran güncellensin
            k.kopyala(bitince)
        elif a == 'durdur':
            k.durdur()
        elif a == 'ac':
            h = pathlib.Path(k.hedef) / (pano_klasorle.KARAR if b.get('karar') else '')
            if b.get('karar') and k.bek and not h.is_dir():
                h = pathlib.Path(k.bek[0]['kok']) / pano_klasorle.KARAR
            if not k.hedef and not b.get('karar') or not h.is_dir():
                return {'hata': 'Klasör bulunamadı.'}
            os.startfile(str(h))
        else:
            return {'hata': 'bilinmeyen işlem'}
        return {'ok': True}

    def klasor_deneme(self):
        """Ayarlar › Bakım ve teşhis › Klasör denemesi: açık arşivden kendi seçtiği 5 çekimle okuma, yazma, silme gerçekten çalışıyor mu.
        Raporların yazıldığı klasörde geçici bir alt klasör açar ve geri siler; IS2'lere dokunmaz."""
        if not self.secili or not self.root.is_dir():
            return {'hata': 'Arşiv klasörüne ulaşılamıyor: ' + str(self.root)}
        t = time.time(); yol = [c[0] for c in getattr(self, '_cek', [])]
        if not yol:
            return {'hata': 'Arşiv henüz taranmadı; tarama bitince yeniden deneyin.'}
        yer = self.cikti_kok(); yeni = not yer.exists()   # raporların gerçekten yazıldığı klasör
        try:
            yer.mkdir(exist_ok=True)
        except OSError as e:
            return {'hata': f'Rapor klasörü açılamadı ({yer}): {e.strerror or e}'}
        r = pano_klasorle.deneme(yer, [str(self.root / yol[i * (len(yol) - 1) // 4]) for i in range(5)] if len(yol) > 4 else [str(self.root / y) for y in yol])
        if yeni:
            try:
                yer.rmdir()
            except OSError:
                pass
        iyi = not any('HATA' in x or 'silinemedi' in x for x in r)
        r.insert(0, f'Sonuç: {"sorun yok, okuma ve yazma çalışıyor" if iyi else "HATA var, kırmızı satıra bakın"} ({time.time() - t:.0f} sn)')
        for x in r:
            yavas_kaydet('KLASÖR DENEMESİ ' + x)
        return {'satir': r}

    def onbellek_sil(self):
        """Ayarlar › Bakım › Önbelleği sil: bu bilgisayardaki bütün görüntüler. Analiz sonuçları kalır (yeniden analiz ayrı düğme)."""
        if self._is_suruyor():
            return {'hata': 'Rapor üretimi sürüyor; bitince yeniden deneyin.'}
        if not self.secili or not self.root.is_dir():
            return {'hata': 'Arşive ulaşılamıyor. Görüntüler arşivdeki çekimlerden yeniden çıkarıldığı için şimdi silinmedi; bağlantı gelince deneyin.'}
        from rapor_index import CACHE
        n = b = 0
        for f in CACHE.glob('*/*/*.jpg'):
            try:
                k = f.stat().st_size; f.unlink(); n += 1; b += k
            except OSError:   # o an açık olan görüntü kalır
                continue
        yavas_kaydet(f'BAKIM önbellek elle silindi: {n} görüntü, {b / 1e6:.0f} MB')
        return {'ok': True, 'n': n, 'gb': b / 1e9}

    def liste(self):
        return pano_klasorle.Listeler(self.root, OUT / '_pano_listeleri_ekran.json')

    def bekleyenler(self):
        """Karar verilemeyenler klasöründe duran çekimler: çıktı klasöründe ve açık arşivde."""
        k = self.klas()
        kok = {os.path.normcase(str(x)): str(x) for x in (k.hedef, self.root) if x and (pathlib.Path(x) / pano_klasorle.KARAR).is_dir()}
        k.bek = pano_klasorle.bekleyen(kok.values(), self.liste()) if kok else []
        return {'oge': k.bek, 'geri': len(k.son)}

    def klasorle_foto(self, i, bek=False):   # karar verilemeyen çekimin görünür fotoğrafı (yoksa termal önizleme)
        k = self.klas(); L = k.bek if bek else (k.plan or {}).get('oge') or []
        if not 0 <= i < len(L):
            return None
        try:
            with zipfile.ZipFile(L[i]['yol']) as z:
                n = [x for x in z.namelist() if x.lower().endswith(('.jpg', '.jpeg'))]
                n = [x for x in n if x.lower().startswith('images/main/')] or n
                return tp.read_image(z, max(n, key=lambda x: z.getinfo(x).file_size))[0] if n else None
        except Exception:  # noqa: BLE001
            return None

    def arsiv_degis(self, yol, sec):
        if sec:
            yol = klasor_penceresi('Termal görüntülerin (IS2) bulunduğu klasörü seçin', self.root if self.root.is_dir() else pathlib.Path.home())
            if yol is None:
                return {'hata': 'Klasör seçme penceresi açılamadı; "Yolu yaz…" ile klasör yolunu yapıştırın.'}
            if not yol:
                return {'iptal': True}
        p = pathlib.Path(str(yol or '')).expanduser()
        if not p.is_dir():
            return {'hata': 'klasör bulunamadı'}
        p = p.resolve()
        # Her klasör seçilebilir: altındaki IS2'ler taranır, başka dosyalar yok sayılır. Pano listeleri (01-PANO…) yoksa
        # panolar klasör adıyla anılır.
        if not any(f.suffix.lower() == '.is2' for f in p.rglob('*.[iI][sS]2')):
            return {'hata': 'Bu klasörde ve alt klasörlerinde IS2 dosyası yok.'}
        ayar_yaz(arsiv=str(p))
        self.root = p; self.secili = True; self._toplu_son = None; self.refresh()
        uyari = '' if any(x.is_dir() and x.name.startswith('01') and 'PANO' in x.name.upper() for x in p.iterdir()) \
            else 'Pano listesi (01-PANO LİSTELERİ) yok: panolar klasör adıyla anılacak.'
        return {'ok': True, 'arsiv': str(p), 'uyari': uyari}

    def zip(self, rapor):
        d = (OUT / rapor).resolve()
        if not d.is_relative_to(OUT.resolve()) or not (d / 'rapor.json').exists():
            return None
        b = io.BytesIO()
        with zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED) as z:
            for ext in ('.pdf', '.xlsx', '.html'):
                f = rapor_dosya(d, ext)
                if f.exists():
                    z.write(f, f'{rapor}/{f.name}')
        return b.getvalue()


PENCERE_HAZIR = threading.Event()   # ana pencere ekrana geldi (ön yükleme bunu bekler)


def _fr():
    """fluke_rapor modülü (ilk çağrıda yüklenir); eşik tablosu her çağrıda diskten tazelenir."""
    import fluke_rapor as fr
    fr.ESIK = rapor_index.esik_yukle()
    return fr


def make_handler(st):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, ctype='application/json; charset=utf-8', extra=None):
            b = body if isinstance(body, bytes) else body.encode('utf-8')
            self._yanitlandi = True
            self.send_response(code); self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(b)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers(); self.wfile.write(b)

        def js(self, o):
            self.send(200, json.dumps(o, ensure_ascii=False, default=str))

        def do_GET(self):
            self._zamanla(self._do_GET)

        def do_POST(self):
            self._zamanla(self._do_POST)

        def _zamanla(self, f):
            t = time.time(); self._yanitlandi = False
            try:
                f()
            except Exception as ex:  # noqa: BLE001
                # Yanıtsız kapanan bağlantı arayüzde "Bağlantı kesildi" gibi görünüyor, basılan düğme hiçbir şey yapmıyordu:
                # hata günlüğe yazılır ve arayüze {hata} döner (J bunu bildirim olarak gösterir).
                import traceback
                yavas_kaydet(f"HATA {self.command} {self.path[:120]}: {ex!r}\n{traceback.format_exc()}")
                if self._yanitlandi:
                    raise
                self.send(500, json.dumps({'hata': f'Beklenmeyen hata ({type(ex).__name__}: {ex})'}, ensure_ascii=False))
            finally:
                sn = time.time() - t
                if sn > 3 and not self.path.startswith('/api/yavas'):
                    yavas_kaydet(f"SUNUCU {self.command} {self.path[:120]} {sn:.1f} sn · iş parçacığı {threading.active_count()}"
                                 f" · arka tarama {'var' if st.guncelleniyor else 'yok'}")

        def _do_GET(self):
            u = urlparse(self.path); p = unquote(u.path); a = {k: v[0] for k, v in parse_qs(u.query).items()}
            if p in ('/', '/incele'):
                return self.send(200, (ROOT / 'arayuz.html').read_text(encoding='utf-8'), 'text/html; charset=utf-8', {'Cache-Control': 'no-cache'})   # güncellemeden sonra eski sayfa kalmasın
            if p == '/api/kurulumlar':   # ortak kayıt: hangi bilgisayar hangi sürümle, şu an açık mı
                return self.js({'kurulumlar': kurulumlar(st)})
            if p == '/api/guncelleme':   # ?getir=1 → git fetch
                return self.js(guncelleme_durum(a.get('getir') == '1'))
            if p == '/api/durum':
                return self.js({'t': st.t, 'durum': st.status, 'guncelleniyor': st.guncelleniyor, 'tarama': st.tarama_bilgi()})
            if p == '/api/ara':
                return self.js(st.ara(a))
            if p == '/api/esik/ortak':   # öteki bilgisayarın kaydettiği eşikler farklı mı
                import ortak_esik
                try:
                    return self.js({**ortak_esik.durum(st._sis()), '_tr': _fr().TR})
                except (OSError, ValueError) as ex:
                    return self.js({'fark': [], 'sorun': str(ex)})
            if p == '/api/liste':
                return self.js(st.liste_sayfa(a.get('g', '')))
            if p == '/api/panolar':
                return self.js(st.panolar())
            if p == '/api/secim':
                return self.js(st.secim_liste())
            if p == '/api/klasorle':
                return self.js(st.klas().durum())
            if p == '/api/klasorle/bekleyen':
                return self.js(st.bekleyenler())
            if p == '/api/klasorle/foto':
                b = st.klasorle_foto(int(a.get('i', -1)), a.get('b') == '1')
                return self.send(200, b, 'image/jpeg', {'Cache-Control': 'no-store'}) if b else self.send(404, '{"hata":"yok"}')
            if p == '/api/envanter':
                return self.js(st.envanter(a.get('q', '')))
            if p == '/api/secenek':
                ALAN_KANON.tazele(st.idx.db)
                q = st.idx.q
                return self.js({'grup': [r['grup'] for r in q('SELECT DISTINCT grup FROM dosya ORDER BY 1')],
                                'alan': [r['alan'] for r in q(f'SELECT DISTINCT {ALANQ} alan FROM dosya d ORDER BY 1')],
                                'alanlar': [[r['grup'], r['alan'], r['alt']] for r in q(f'SELECT DISTINCT d.grup, {ALANQ} alan, {ALTQ} alt FROM dosya d')],
                                'eleman': [r['eleman'] for r in q("SELECT DISTINCT eleman FROM olcum WHERE tur!='_nokta' ORDER BY 1")],
                                'etiketler': ETIKETLER})
            if p == '/api/ozet':
                return self.js(st.ozet())
            if p == '/api/cekimler':
                return self.js(st.cekimler(a))
            if p == '/api/incele':
                r = st.incele(a.get('sha', ''))
                return self.js(r) if r else self.send(404, '{"hata":"yok"}')
            if p == '/api/pano':
                r = st.pano(a.get('grup', ''), a.get('kod', ''))
                return self.js(r) if r else self.send(404, '{"hata":"yok"}')
            if p == '/api/rimg':
                b = st.rimg(a.get('sha', ''), a.get('t', 'v'))
                return self.send(200, b, 'image/jpeg', {'Cache-Control': 'max-age=300'}) if b else self.send(404, '{"hata":"yok"}')
            if p == '/api/tgrid':
                r = st.tgrid(a.get('sha', ''))
                return self.js(r) if r else self.send(404, '{"hata":"yok"}')
            if p == '/api/cimg':
                b = st.cimg(a.get('sha', ''), a.get('t', 'v'), a.get('ayd') == '1')
                return self.send(200, b, 'image/jpeg', {'Cache-Control': 'max-age=600'}) if b else self.send(404, '{"hata":"yok"}')
            if p == '/api/ornek':   # eleman envanteri kartlarının örnek fotoğrafları
                import ornek_foto
                return self.js(ornek_foto.durum(st.idx, lambda s: st.cimg(s, 'v'), st.root))
            if p == '/api/ornek/foto':
                import ornek_foto
                f = ornek_foto.D / f"{re.sub('[^a-z_]', '', a.get('tur', ''))}_{int(a.get('i', 0))}.jpg"
                return self.send(200, f.read_bytes(), 'image/jpeg') if f.is_file() else self.send(404, '{"hata":"yok"}')
            if p == '/api/dimg':
                b = st.dimg(a.get('sha', ''), a.get('t', 'v'))
                return self.send(200, b, 'image/jpeg') if b else self.send(404, '{"hata":"yok"}')
            if p == '/api/notlar':
                st.notort.esitle_bekle(1)
                return self.js(st.idx.q("SELECT n.*, d.pano, d.yol FROM notlar n LEFT JOIN dosya d ON d.yol=(SELECT MIN(yol) FROM dosya WHERE sha=n.sha) ORDER BY n.id DESC"))
            if p == '/api/raporlar':
                threading.Thread(target=st.ana_liste_yaz, daemon=True).start()   # ana liste eksikse / eskiyse tazelenir
                rs = [r for r in st.idx.q('SELECT * FROM rapor ORDER BY olusma DESC') if (OUT / r['ad']).is_dir()]   # silinmiş klasörler listelenmez
                for r in rs:
                    r['pdf'] = rapor_dosya(OUT / r['ad'], '.pdf').exists(); r['xlsx'] = rapor_dosya(OUT / r['ad'], '.xlsx').exists()
                return self.js(rs)
            if p == '/api/edge':
                import edge_temizlik
                return self.js(edge_temizlik.durum())
            if p == '/api/onbellek':   # Ayarlar: yerel önbelleğin şu anki boyutu
                return self.js(onbellek_boyut())
            if p == '/api/ayar_ozet':   # Ayarlar sayfası: toplu durum hesabını beklemez
                return self.js(st.ayar_ozeti())
            if p == '/api/toplu':   # klasör başına raporlar (toplu_rapor.py → <arşiv>/RAPORLAR/<mod>)
                return self.js(st.toplu_durum_api())
            if p == '/api/isyon':   # İş yönetimi: çalışan / takılı / sahipsiz işler, süreçler, sıra, son eylemler
                import is_yonetimi
                return self.js(is_yonetimi.listele(st.cikti_kok(), st.TOPLU))
            if p == '/api/toplu/gunluk':   # ?mod=&birim= → o klasörün motor günlüğü (hatayı görmek için)
                return self.js(st.toplu_gunluk(a.get('mod', ''), a.get('birim', '')))
            if p == '/api/toplu/eksik':   # ?mod=hizli|tam → güncel olmayan klasörler ve nedeni
                return self.js(st.toplu_eksik(a.get('mod', '')))
            if p == '/api/isler':
                return self.js([st.job(k) for k in sorted(st.jobs, reverse=True)])
            if p == '/api/sistem':
                return self.js(st.sistem)
            if p == '/api/esik':   # + gösterim için Türkçe sınıf adları (kayıtta geri yazılmaz)
                return self.js({**rapor_index.esik_yukle(), '_tr': _fr().TR})
            if p.startswith('/zip/'):
                b = st.zip(p[5:])
                return self.send(200, b, 'application/zip', {'Content-Disposition': f"attachment; filename*=UTF-8''{quote(p[5:] + '.zip')}"}) if b else self.dosya_yok()
            if p.startswith('/rapor/'):
                f = (OUT / p[len('/rapor/'):]).resolve()
                if f.name in ('rapor.pdf', 'rapor.xlsx', 'rapor.html'):   # kalıcı bağlantı → raporun konum adlı dosyası
                    f = rapor_dosya(f.parent, f.suffix).resolve()
                if f.is_relative_to(OUT.resolve()) and f.is_file() and f.suffix in ('.html', '.pdf', '.xlsx', '.jpg', '.png'):
                    ct = {'.html': 'text/html; charset=utf-8', '.pdf': 'application/pdf', '.jpg': 'image/jpeg', '.png': 'image/png',
                          '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}[f.suffix]
                    disp = 'attachment' if f.suffix == '.xlsx' else 'inline'
                    return self.send(200, f.read_bytes(), ct, {'Content-Disposition': f"{disp}; filename*=UTF-8''{quote(f.name)}"})
                return self.dosya_yok()
            self.send(404, '{"hata":"yok"}')

        def dosya_yok(self):
            # Raporlar'daki Excel/zip bağlantısı silinmiş rapora gidince pencere "{}" sayfasında kalıyordu (geri düğmesi yok)
            return self.send(404, '<!doctype html><meta charset="utf-8"><body style="font:15px system-ui;padding:40px">'
                             '<h2>Dosya bulunamadı</h2><p>Rapor silinmiş, taşınmış ya da başka bir programda açık olabilir.</p>'
                             '<p><a href="/#raporlar">← Raporlara dön</a></p>', 'text/html; charset=utf-8')

        def _do_POST(self):
            if self.headers.get('Host', '').split(':')[0] not in ('127.0.0.1', 'localhost'):
                return self.send(403, '{"hata":"yalnız yerel"}')
            o = self.headers.get('Origin', '')
            if o and urlparse(o).hostname not in ('127.0.0.1', 'localhost'):
                # başka bir web sitesi tarayıcı üzerinden bu yerel sunucuya istek atamasın (üretim, arşiv, eşik, güncelleme)
                return self.send(403, '{"hata":"yalnız program penceresinden"}')
            body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
            if self.path == '/api/uret/tahmin':
                try:
                    return self.js(st.uret_tahmin([str(x) for x in body.get('yollar') or []], bool(body.get('hizli')), bool(body.get('analiz')),
                                                  str(body.get('cihaz') or 'oto'), bool(body.get('ensemble'))))
                except Exception as ex:  # noqa: BLE001
                    return self.js({'hata': str(ex)})
            if self.path == '/api/uret':
                try:
                    if not body.get('yer_tamam') and (t := st.uret_tahmin([str(x) for x in body.get('yollar') or []], bool(body.get('hizli')),
                                                                           bool(body.get('analiz')), str(body.get('cihaz') or 'oto'),
                                                                           bool(body.get('ensemble'))))['yetmez']:
                        return self.js({'hata': 'Diskte yer yetmiyor: ' + t['yetmez'] + '. Yer açıp yeniden deneyin ya da seçimi küçültün.'})
                    if not body.get('cakisma_tamam') and (c := st.cakisan(body.get('yollar', []))):
                        return self.js({'cakisma': c})
                    if body.get('bol') and not body.get('analiz'):
                        jid = st.start_bol([str(x) for x in body['yollar']], body.get('kapsam', ''), bool(body.get('ensemble')), bool(body.get('zorla')),
                                           body.get('cihaz') if body.get('cihaz') in ('oto', 'gpu', 'cpu') else 'oto', bool(body.get('hizli')),
                                           body.get('pdf', True) is not False, body.get('excel', True) is not False)
                        return self.js({'is': jid, **st.job(jid)})
                    jid = st.start(body['yollar'], body.get('kapsam', ''), bool(body.get('ensemble')), bool(body.get('zorla')),
                                   body.get('cihaz') if body.get('cihaz') in ('oto', 'gpu', 'cpu') else 'oto', hizli=bool(body.get('hizli')),
                                   analiz=bool(body.get('analiz')), pdf=body.get('pdf', True) is not False, excel=body.get('excel', True) is not False,
                                   parca=bool(body.get('parca')), ad=str(body.get('ad') or ''))
                    return self.js({'is': jid, **st.job(jid)})
                except (ValueError, KeyError, IndexError) as ex:
                    return self.js({'hata': str(ex)})
            if self.path.startswith('/api/toplu/') and self.path != '/api/toplu/kopya-kontrol':
                st._toplu_son_t = 0   # başlat / duraklat / iptal / sıra: kart bir sonraki yoklamada yeni durumu göstersin
            if self.path == '/api/toplu/kopya-kontrol' and body.get('mod') == 'ikisi':   # hızlı + tam: tek tarama, tek kopya
                t0 = time.time(); k = st.kopya_kontrol_ikisi(bool(body.get('zorla')), bool(body.get('ensemble')))
                yavas_kaydet(f"BAŞLATMA kontrolü hızlı+tam yeniden_uret={bool(body.get('zorla'))} → kopya={k.get('kopya')} güncel={k.get('guncel')} "
                             f"birim hızlı/tam={k.get('birim_hizli')}/{k.get('birim_tam')} uyarı={k.get('uyari', '')} · {time.time() - t0:.0f} sn")   # teşhis
                return self.js(k)
            if self.path == '/api/toplu/kopya-kontrol':   # başlatmadan önce: yerel kopya gerekli mi, ne kadar yer
                k = st.kopya_kontrol(str(body.get('mod', '')), [str(x) for x in body.get('kapsam') or []],
                                     bool(body.get('zorla')), bool(body.get('ensemble')))
                yavas_kaydet(f"BAŞLATMA kontrolü {body.get('mod')} yeniden_uret={bool(body.get('zorla'))} kapsam={len(body.get('kapsam') or [])} → "
                             f"kopya={k.get('kopya')} güncel={k.get('guncel')} birim={k.get('birim')} uyarı={k.get('uyari', '')}")   # teşhis
                return self.js(k)
            if self.path == '/api/toplu/baslat':
                return self.js(st.toplu_baslat(str(body.get('mod', '')), [str(x) for x in body.get('kapsam') or []],
                                               bool(body.get('zorla')), body.get('cihaz') if body.get('cihaz') in ('oto', 'gpu', 'cpu') else 'oto',
                                               bool(body.get('ensemble'))))
            if self.path == '/api/toplu/sira':   # sıraya ekle; {sil: i} sıradan çıkarır
                yavas_kaydet(f"SIRA isteği {json.dumps(body, ensure_ascii=False)[:300]}")   # teşhis
                if body.get('sil') or body.get('tasi'):
                    return self.js(st.sira_duzenle(body.get('sil'), body.get('tasi'), int(body.get('yon') or 0)))
                return self.js(st.toplu_sira(str(body.get('mod', '')), [str(x) for x in body.get('kapsam') or []],
                                             bool(body.get('zorla')), body.get('cihaz') if body.get('cihaz') in ('oto', 'gpu', 'cpu') else 'oto',
                                             bool(body.get('ensemble'))))
            if self.path == '/api/isyon/eylem':   # {tur: durdur|zorla|kapat|terk, mod, pc, pid}; arayüz onay aldıktan sonra
                import is_yonetimi
                return self.js(is_yonetimi.eylem(st.cikti_kok(), st.TOPLU, str(body.get('tur', '')), body.get('mod'), body.get('pc'),
                                                 body.get('pid'), str(body.get('neden', ''))))
            if self.path == '/api/toplu/eski-durdur':   # bu bilgisayardaki eski sürüm üretimini durdur (arayüz onay aldıktan sonra)
                ad = st.TOPLU.get(str(body.get('mod', '')))
                return self.js(tr.eski_durdur(tr.sis(st.cikti_kok() / ad) / '_kilit.json') if ad else {'hata': 'bilinmeyen tür'})
            if self.path == '/api/toplu/iptal':
                return self.js(st.toplu_iptal(str(body.get('mod', ''))))
            if self.path == '/api/toplu/durdur':
                return self.js(st.toplu_durdur(str(body.get('mod', ''))))
            if self.path == '/api/guncelle':
                if st._bende_is_var():   # süren üretim eski kodla başladı; yarıda dosyaları değişirse motorlar yeni kodu yükler
                    return self.js({'hata': 'Rapor üretimi sürüyor; bitince (ya da duraklatınca) güncelleyin.'})
                return self.js(guncelle())
            if self.path == '/api/yeniden-baslat':
                yeniden_baslat(self.server.server_address[1], kur=bool(body.get('kur'))); return self.js({'ok': True})
            if self.path == '/api/edge':   # geride kalan görünmez Edge'leri kapat (süren işinkiler ve kullanıcınınkiler hariç)
                return self.js(edge_temizle('elle'))
            if self.path == '/api/cikti':   # toplu rapor çıktı kökü / yapısı: {sec} | {yol} | {varsayilan} | {yapi}
                if 'calisma_sakla' in body:   # toplu üretimin yerel çalışma kopyaları iş bitince saklansın mı (varsayılan: silinir)
                    ayar_yaz(calisma_sakla=bool(body['calisma_sakla'])); st._temiz = False; return self.js({'ok': True})
                if 'oto_toparla' in body:   # üretim bitince Toparla'yı önersin (10 sn sonra kendiliğinden) mi (varsayılan: evet)
                    ayar_yaz(oto_toparla=bool(body['oto_toparla'])); st._temiz = False; return self.js({'ok': True})
                if 'cpu_sinir' in body:   # işlemci kullanım sınırı (%): çalışan işlere de hemen uygulanır
                    y = cpu_sinir.gecerli(body['cpu_sinir'])
                    ayar_yaz(cpu_sinir=y); n = cpu_sinir.guncelle(y)
                    yavas_kaydet(f'AYAR işlemci sınırı %{y or "yok"} · çalışan {n} işe uygulandı'); return self.js({'ok': True, 'uygulanan': n, 'cpu_sinir': y})
                if 'onbellek_gb' in body:   # yerel analiz önbelleğinin üst sınırı; aşan kısım hemen (arka planda) temizlenir
                    ayar_yaz(onbellek_gb=onbellek_gb(body['onbellek_gb'])); st.onbellek_temizle(); return self.js({'ok': True, 'onbellek_gb': onbellek_gb()})
                if 'oto_onay' in body:   # başlatma onayı dokunulmazsa 10 sn sonra kendiliğinden onaylansın mı (varsayılan: evet)
                    ayar_yaz(oto_onay=bool(body['oto_onay'])); st._temiz = False; return self.js({'ok': True})
                if 'kopya_sakla' in body:   # ağdaki arşivin yerel kopyası iş bitince saklansın mı (varsayılan: silinir)
                    ayar_yaz(kopya_sakla=bool(body['kopya_sakla'])); st._temiz = False; return self.js({'ok': True})
                if 'hizalama' in body:   # tam taramada fotoğraf–termal hizalaması: hizli (varsayılan) | hassas (fluke_rapor ayardan okur)
                    ayar_yaz(hizalama='hassas' if body['hizalama'] == 'hassas' else 'hizli'); return self.js({'ok': True})
                if 'palet' in body:   # arayüz renk paleti: mevcut (varsayılan) | notr | sicak | orman | kum
                    ayar_yaz(palet=body['palet'] if body['palet'] in PALET_BG else 'mevcut'); return self.js({'ok': True})
                if 'excel' in body or 'pdf' in body or 'max_mb' in body:   # toplu üretimin biçimleri ve PDF parça sınırı
                    a = ayar_oku(); y = {k: bool(body[k]) for k in ('excel', 'pdf') if k in body}
                    if not y.get('excel', bool(a.get('excel'))) and not y.get('pdf', a.get('pdf', True) is not False):
                        return self.js({'hata': 'En az bir biçim (PDF ya da Excel) seçili kalmalı.'})
                    if 'max_mb' in body:
                        y['max_mb'] = max(5, min(100, float(body['max_mb'])))
                    ayar_yaz(**y); return self.js({'ok': True})
                if body.get('tek'):   # Raporlar sekmesinin (toplu olmayan) çıktı klasörü
                    return self.js(st.tek_degis(body.get('yol'), bool(body.get('sec')), bool(body.get('varsayilan'))))
                return self.js(st.cikti_degis(body.get('yol'), bool(body.get('sec')), bool(body.get('varsayilan')), body.get('yapi')))
            if self.path == '/api/klasor-deneme':
                return self.js(st.klasor_deneme())
            if self.path == '/api/liste-ac':
                return self.js(st.liste_ac(body))
            if self.path == '/api/onbellek-sil':
                return self.js(st.onbellek_sil())
            if self.path in ('/api/klasorle', '/api/secim'):
                try:
                    return self.js(st.klasorle(body) if self.path == '/api/klasorle' else st.secim_yap(body))
                except ValueError as ex:
                    return self.js({'hata': str(ex)})
            if self.path == '/api/arsiv':   # arşiv kökünü değiştir: {yol} ya da {sec: true} (klasör seçme penceresi)
                return self.js(st.arsiv_degis(body.get('yol'), bool(body.get('sec'))))
            if self.path == '/api/toplu/toparla':   # {mod, plan:true} → yapılacaklar; {mod} → uygula (arayüz onay aldıktan sonra)
                m = str(body.get('mod', ''))
                if body.get('plan'):
                    P = st.toparla_plan(m)
                    oz = (f"yeniden={[(x['birim'], x['neden']) for x in P.get('yeniden', [])]} artik={P.get('artik', [])} "
                          f"kayit={P.get('kayit', [])} dizin={P.get('dizin')}")
                    if getattr(st, '_tp_son', {}).get(m) != oz:   # teşhis: Toparla neyi sayıyor (yalnız değişince yazılır)
                        st._tp_son = {**getattr(st, '_tp_son', {}), m: oz}; yavas_kaydet(f'TOPARLA planı {m}: {oz}'[:1500])
                    return self.js(P)
                return self.js(st.toparla(m, body.get('cihaz') if body.get('cihaz') in ('oto', 'gpu', 'cpu') else 'oto', bool(body.get('ensemble'))))
            if self.path == '/api/toplu/uyari-gizle':   # bir uyarıyı kalıcı kapat (aynı durum için bir daha gösterilmez)
                g = ayar_oku().get('gizli_uyari', []); k = str(body.get('anahtar', ''))[:400]
                if k and k not in g:
                    ayar_yaz(gizli_uyari=(g + [k])[-500:])
                return self.js({'ok': True})
            if self.path == '/api/toplu/dizin-yenile':   # Dizin.html'i ortak dizinden hemen yeniden yaz
                ad = st.TOPLU.get(str(body.get('mod', '')))
                return self.js({'ok': tr.dizin_tazele(st.cikti_kok() / ad, body['mod'], zorla=True)} if ad else {'hata': 'bilinmeyen tür'})
            if self.path == '/api/toplu/ac':
                ad = str(body.get('ad', ''))
                ad = next((v for v in st.TOPLU.values() if ad.startswith(v)), ad)   # kartta "Tam tarama (modelli)" yazar
                if ad not in st.TOPLU.values():
                    return self.js({'hata': 'bilinmeyen tür'})
                d = st.cikti_kok() / ad
                if body.get('yol'):   # tek rapor: PDF'i aç ya da klasöründe göster
                    f = (d / str(body['yol'])).resolve()
                    if not f.is_relative_to(d.resolve()) or not f.is_file():
                        return self.js({'hata': 'Rapor dosyası bulunamadı (taşınmış ya da silinmiş olabilir)'})
                    if body.get('goster'):
                        subprocess.Popen(['explorer', '/select,', str(f)])
                    else:
                        os.startfile(str(f))
                    return self.js({'ok': True})
                if body.get('dizin') and (tr.sis(d) / '_dizin.json').exists():
                    try:   # Dizin.html yalnız üretim sonunda yazılıyordu: program güncellenince görünüm eski kalırdı
                        dz = tr.dizin_oku(d)
                        if dz:
                            tr.dizin_html(d, dz, 'tam' if ad == 'Tam tarama' else 'hizli')
                    except Exception:  # noqa: BLE001  (ağ kesintisi vb.: eldeki Dizin.html açılır)
                        pass
                    if (d / 'Dizin.html').exists():
                        os.startfile(str(d / 'Dizin.html'))
                elif d.is_dir():
                    subprocess.Popen(['explorer', str(d)])
                else:
                    return self.js({'hata': 'henüz üretilmedi'})
                return self.js({'ok': True})
            if self.path == '/api/klasor':   # raporun PDF'ini Gezgin'de seçili göster
                d = (OUT / str(body.get('rapor', ''))).resolve()
                if not d.is_dir() or OUT.resolve() not in d.parents:
                    return self.js({'hata': 'rapor klasörü bulunamadı'})
                f = rapor_dosya(d, '.pdf')
                j = next((x for x in st.jobs.values() if x.get('rapor') == str(body.get('rapor', '')) and x.get('teslim')), None)
                if j and (pathlib.Path(j['teslim']) / f.name).exists():   # seçilen klasöre kopyalanmışsa orada göster
                    f = pathlib.Path(j['teslim']) / f.name
                subprocess.Popen(['explorer', '/select,', str(f)] if f.exists() else ['explorer', str(d)])
                return self.js({'ok': True})
            if self.path == '/api/is/geri':
                st.geri(str(body.get('is', ''))); return self.js({'ok': True})
            if self.path == '/api/is/teslim':   # Tek raporlar klasörüne kopyalanamayan raporu yeniden kopyala
                j = st.jobs.get(str(body.get('is', '')))
                if not j:
                    return self.js({'hata': 'iş bulunamadı'})
                return self.js({'ok': True} if st.teslim(j) else {'hata': j.get('teslim_hata') or 'kopyalanamadı'})
            if self.path in ('/api/is/duraklat', '/api/is/devam', '/api/is/kaldir', '/api/is/iptal'):
                jid = str(body.get('is', ''))
                if jid not in st.jobs:
                    return self.js({'hata': 'iş bulunamadı'})
                try:
                    {'/api/is/duraklat': st.duraklat, '/api/is/devam': st.devam, '/api/is/kaldir': st.kaldir, '/api/is/iptal': st.iptal}[self.path](jid)
                except ValueError as ex:
                    return self.js({'hata': str(ex)})
                return self.js({'ok': True})
            if self.path == '/api/bol/ac':   # Raporlar sekmesindeki klasöre bölünmüş iş: rapor listesi ya da klasör
                j = st.jobs.get(str(body.get('is', '')))
                if not j or j.get('tur') != 'bol':
                    return self.js({'hata': 'İş bulunamadı'})
                h = pathlib.Path(j['hedef'])
                if body.get('klasor'):
                    os.startfile(str(h if h.is_dir() else h.parent))
                elif tr.dizin_dosyasi(h).exists():
                    os.startfile(str(tr.dizin_dosyasi(h)))
                else:
                    return self.js({'hata': 'Rapor listesi henüz yok'})
                return self.js({'ok': True})
            if self.path == '/api/analiz':
                try:
                    return self.js({'sha': st.analiz_tek(body.get('yol', ''))})
                except (ValueError, subprocess.TimeoutExpired) as ex:
                    return self.js({'hata': str(ex)})
            if self.path == '/api/sistem/kur':
                st.gpu_kur(); return self.js({'ok': True})
            if self.path == '/api/sistem/denetle':
                st.sistem_denetle(); return self.js(st.sistem)
            if self.path == '/api/not':
                if body.get('id'):
                    n = st.idx.q('SELECT sha, etiket FROM notlar WHERE id=?', (int(body['id']),))
                    st.notort.durum(int(body['id']), body.get('durum', 'çözüldü'))
                    sha, etiket = (n[0]['sha'], n[0]['etiket']) if n else ('', '')
                else:
                    sha, etiket = body['sha'], body.get('etiket', 'Diğer')
                    st.notort.ekle(sha, etiket, body.get('metin', ''))
                sonuc = ''
                if sha and etiket.startswith('Eksik eleman'):
                    try:
                        sonuc = st.elle_isle(sha, body.get('metin', ''))
                    except Exception as ex:  # noqa: BLE001   not kaydedildi; bağlama arka planda yeniden denenir
                        yavas_kaydet(f'ELLE işlenemedi {sha[:12]}: {type(ex).__name__}: {ex}')
                return self.js({'ok': True, 'sonuc': sonuc})
            if self.path == '/api/yenile':   # arka planda tarama sürüyorsa ikincisi başlatılmaz, o beklenir (ağda iki tarama üst üste biniyordu)
                st.refresh_arka(); th = st._rth
                if th:
                    th.join()
                return self.js({'ok': True, 't': st.t})
            if self.path == '/api/yeniden-analiz':   # Ayarlar › Bakım ve teşhis: onaydan sonra
                if body.get('onay') != 'evet':
                    return self.send(403, '{"hata":"onaylanmadı"}')
                return self.js(st.yeniden_analiz(str(body.get('mod', '')), [str(x) for x in body.get('kapsam') or []]))
            if self.path == '/api/gunluk_gonder':   # teşhis: günlükleri GitHub'daki ayrı 'teshis' dalına gönder
                o = self.headers.get('Origin', '')
                if o and urlparse(o).hostname not in ('127.0.0.1', 'localhost'):   # başka siteden tetiklenemesin
                    return self.send(403, '{"hata":"yalnız program penceresinden"}')
                return self.js(st.gunluk_gonder())
            if self.path == '/api/olay':   # teşhis: arayüzdeki önemli kullanıcı olayları (başlatma onayı elle / kendiliğinden)
                yavas_kaydet('ARAYÜZ ' + str(body.get('olay', ''))[:300]); return self.js({'ok': True})
            if self.path == '/api/yavas':   # arayüz: meşgul çizgisi uzun sürdü, bekleyen istekler
                yavas_kaydet(f"ARAYÜZ meşgul {body.get('sn')} sn · bekleyen: {body.get('bekleyen')}\n" + is_parcaciklari())
                return self.js({'ok': True})
            if self.path == '/api/esik':
                yeni, hata = esik_dogrula(body)
                if hata:
                    return self.js({'hata': hata})
                import ortak_esik
                eski = ortak_esik.yerel(); sis = st._sis(); o = None; ulasilamadi = False
                try:   # öteki bilgisayarın değişikliği görülmeden üstüne yazılmasın
                    o = ortak_esik.oku(sis)
                    if o and ortak_esik.farklar(eski, o['degerler']) and body.get('_ortak') != ortak_esik.imza(o['degerler']):
                        return self.js({'hata': 'Ortak klasördeki eşikler bu bilgisayardakinden farklı. Önce sayfanın başındaki “Karşılaştır” düğmesiyle hangisinin geçerli olacağını seçin.', 'ortak_farkli': True})
                except (OSError, ValueError) as ex:
                    ulasilamadi = isinstance(ex, OSError); yavas_kaydet(f'EŞİK ortak kayıt okunamadı: {ex}')

                def paylas():
                    if o and o['degerler'] == yeni or not o and yeni == eski:
                        return ''
                    try:
                        if ulasilamadi:   # ortaktaki değişiklik görülmeden üstüne yazılmaz
                            raise OSError('ortak kayıt okunamamıştı')
                        ortak_esik.yaz(sis, yeni); return ''
                    except OSError as ex:
                        yavas_kaydet(f'EŞİK paylaşılamadı: {ex}')
                        return ' Ortak klasöre yazılamadı: öteki bilgisayarlar bu değişikliği görmez. Bağlantı gelince program ikisini karşılaştırıp size sorar.'
                if yeni == eski:   # değer değişmediyse dosyaya yazılmaz, raporlar yeniden üretilmez
                    return self.js({'mesaj': 'Bu bilgisayardaki değerler değişmedi; raporlar yeniden üretilmedi.' + paylas()})
                varsay = rapor_index.esik_degerleri(json.loads(rapor_index.ESIK_VARSAYILAN.read_text(encoding='utf-8')))
                if yeni == varsay:
                    rapor_index.ESIK_KULLANICI.unlink(missing_ok=True)
                else:
                    rapor_index.yaz_atomik(rapor_index.ESIK_KULLANICI, json.dumps(yeni, ensure_ascii=False, indent=1), 5)
                paylasim = paylas()
                n = kalan = 0
                for r in st.idx.q('SELECT ad FROM rapor'):
                    if (OUT / r['ad'] / 'rapor.json').exists():
                        p = subprocess.run([PY, '-X', 'utf8', str(ROOT / 'fluke_rapor.py'), '--yeniden', str(OUT / r['ad'])], cwd=ROOT, capture_output=True)
                        if p.returncode:
                            kalan += 1; yavas_kaydet(f"EŞİK rapor yenilenemedi {r['ad']}: " + p.stderr.decode('utf-8', 'replace').strip()[-300:])
                        else:
                            n += 1
                olcum_tazele(zorla=True)   # Özet/Bulgular sayıları da yeni eşiklerle (yalnız raporlardaki çekimler değil)
                st.refresh()
                return self.js({'mesaj': f'Kaydedildi; {n} rapor yeni eşiklerle yeniden üretildi (PDF/Excel/HTML, IS2 okunmadan).' + (f' {kalan} rapor yenilenemedi, eski eşiklerle duruyor; Raporlar sayfasından yeniden üretin.' if kalan else '') + paylasim})
            self.send(404, '{"hata":"yok"}')
    return H


def pencere(url):
    """Uygulama penceresi: Edge 'uygulama' kipi (adres çubuğu, sekme yok; kendi görev çubuğu simgesi).
    Ayrı profil sayesinde pencere kendi sürecidir; kapanınca döner. Edge yoksa varsayılan tarayıcı."""
    from edge_pdf import EDGE
    edge = next((e for e in EDGE if e.exists()), None)
    if not edge:
        webbrowser.open(url); return None
    prof = OUT / '_uygulama_profil'
    return subprocess.Popen([str(edge), f'--app={url}', '--window-size=1440,920', f'--user-data-dir={prof}',
                             '--no-first-run', '--no-proxy-server', '--no-default-browser-check', '--disable-features=Translate',
                             # profil şişmesin (10.12.2026: eklenti/bileşen indirmeleriyle 907 MB olmuştu): yalnız bu sayfa için gerekenler
                             '--disable-extensions', '--disable-component-extensions-with-background-pages', '--disable-component-update',
                             '--disable-sync', '--disable-background-networking', '--disk-cache-size=52428800'])


def webview_pencere(url, ikon=None, st=None):
    """Yerel pencere (pywebview + Windows'un hazır Edge WebView2 motoru; ayrı tarayıcı profili yok). Pencere kapanana dek
    bekler. pywebview kurulu değilse False döner (Edge 'uygulama' penceresine düşülür)."""
    # WebView2 her açılışta Windows'un otomatik proxy aramasını (WPAD) yapıyor; bazı ağlarda ~45 sn sürüp pencere o süre
    # boş/siyah kalıyordu. Uygulama yalnız yerel sunucuya (127.0.0.1) bağlanır; dış bağlantılar varsayılan tarayıcıda açılır.
    os.environ.setdefault('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS', '--no-proxy-server')
    try:
        import webview
    except ImportError:
        return False
    webview.settings['ALLOW_DOWNLOADS'] = True                 # Excel / zip indirmeleri
    webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER'] = True  # yeni sekmede açılan PDF/HTML varsayılan tarayıcıda
    if ikon is None and (ROOT / 'assets' / 'fluke_reporter.ico').exists():
        ikon = str(ROOT / 'assets' / 'fluke_reporter.ico')
    if os.name == 'nt':   # görev çubuğunda Python değil kendi simgesi ve ayrı grup
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('FlukeReporter.Uygulama')
        except Exception:
            pass
    kok = url.split('#')[0].rstrip('/')

    class Api:   # arayüzdeki "yeni sekmede aç" bağlantıları (PDF/HTML rapor) uygulamanın kendi penceresinde açılır
        def ac(self, adres, baslik=''):
            if not str(adres).startswith(kok):   # dış bağlantı: varsayılan tarayıcı
                import webbrowser
                webbrowser.open(adres); return
            webview.create_window(baslik or 'ThermalReporter', adres, width=1200, height=900, text_select=True, zoomable=True)
    # açılış: pencere sayfa çizilene dek gizli kalır (WebView2'nin ilk boş/siyah karesi görünmesin); 8 sn içinde
    # yüklenmezse yine de gösterilir. Arka plan Windows uygulama temasına göre (açık/koyu).
    acik = True
    if os.name == 'nt':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as k:
                acik = bool(winreg.QueryValueEx(k, 'AppsUseLightTheme')[0])
        except OSError:
            pass
    pbg = PALET_BG.get(ayar_oku().get('palet'), PALET_BG['mevcut'])
    w = webview.create_window('ThermalReporter', url, width=1440, height=920, min_size=(900, 600), text_select=True, zoomable=True,
                              js_api=Api(), background_color=pbg[0] if acik else pbg[1], hidden=True)
    global ANA_PENCERE
    ANA_PENCERE = w   # klasör seçme penceresi bunu kullanır (tkinter'den hızlı)
    gosterildi = threading.Event()

    def goster():
        if not gosterildi.is_set():
            gosterildi.set(); w.show()
            PENCERE_HAZIR.set()   # ağır ön yükleme (torch) ancak şimdi başlar
    w.events.loaded += goster
    threading.Timer(8, goster).start()

    def hwnd():
        try:
            return int(w.native.Handle.ToInt64())
        except Exception:  # noqa: BLE001
            import ctypes
            return ctypes.windll.user32.FindWindowW(None, 'ThermalReporter')

    def kapaniyor():   # iş sürerken kapatma: sor (iş arka planda sürer ama bitişi görülmez)
        if st is None or os.name != 'nt':
            return True
        c = st.calisanlar()
        if not c:
            return True
        import ctypes
        ad = '\n'.join('• ' + kod_okunur(str(j.get('kapsam', ''))) for j in c[:5])
        m = (f'{len(c)} iş çalışıyor:\n{ad}\n\nPencereyi kapatırsanız iş arka planda sürer, ama bittiğinde bildirim gelmez. '
             'Bilgisayar kapanırsa iş yarım kalır (sonra "Devam et" ile sürdürülür).\n\nYine de kapatılsın mı?')
        return ctypes.windll.user32.MessageBoxW(hwnd(), m, 'ThermalReporter', 0x4 | 0x30 | 0x100) == 6   # Evet/Hayır, uyarı, varsayılan Hayır
    w.events.closing += kapaniyor

    def izle():   # iş bitince pencere önde değilse görev çubuğu simgesi yanıp söner
        import ctypes
        onceki = set()
        while True:
            time.sleep(3)
            try:
                simdi = {j['id'] for j in st.calisanlar()} | {'toplu_' + k for k, p in st.toplu_p.items() if p.poll() is None}
                h = hwnd()
                if onceki - simdi and h and ctypes.windll.user32.GetForegroundWindow() != h:
                    class FW(ctypes.Structure):
                        _fields_ = [('cbSize', ctypes.c_uint), ('hwnd', ctypes.c_void_p), ('dwFlags', ctypes.c_uint),
                                    ('uCount', ctypes.c_uint), ('dwTimeout', ctypes.c_uint)]
                    f = FW(ctypes.sizeof(FW), h, 0x3 | 0xC, 0, 0)   # başlık + simge, pencere öne gelene dek
                    ctypes.windll.user32.FlashWindowEx(ctypes.byref(f))
                onceki = simdi
            except Exception:  # noqa: BLE001
                pass
    if st is not None and os.name == 'nt':
        threading.Thread(target=izle, daemon=True).start()
    webview.start(private_mode=False, storage_path=str(OUT / '_webview'), icon=ikon)   # tema tercihi (localStorage) kalsın
    return True


class Sunucu(ThreadingHTTPServer):
    """Kapıyı (port) tek başına tutar. Windows'ta SO_REUSEADDR aynı kapıya ikinci sunucunun bağlanmasına izin veriyordu: program
    ikinci kez açılınca iki kopya çalışıyor, iş listesini birbirinin üstüne yazıyordu (22.12.2026)."""
    allow_reuse_address = os.name != 'nt'

    def server_bind(self):
        if os.name == 'nt':
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def sunucu_ac(port, bekle=10):
    """Sunucu; program zaten çalışıyorsa None. Kapı dolu ama yanıt veren yoksa (yeni kapanan kopyanın bağlantıları) biraz bekler."""
    son = time.time() + bekle
    while True:
        try:
            return Sunucu(('127.0.0.1', port), None)
        except OSError:
            try:
                socket.create_connection(('127.0.0.1', port), timeout=2).close()
                return None
            except OSError:
                if time.time() > son:
                    raise
            time.sleep(.3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--arsiv', default=ayar_oku().get('arsiv') or '', help='termal görüntü klasörü (verilmezse Ayarlar\'da seçilen; tahmin edilmez)')
    ap.add_argument('--port', type=int, default=8770)
    ap.add_argument('--tarayici-acma', action='store_true', help='pencere açma (yalnız sunucu)')
    ap.add_argument('--tarayici', action='store_true', help='uygulama penceresi yerine varsayılan tarayıcıda aç')
    ap.add_argument('--edge', action='store_true', help='yerel pencere (pywebview) yerine Edge uygulama penceresi')
    a = ap.parse_args()
    url = f'http://127.0.0.1:{a.port}/'
    srv = sunucu_ac(a.port)
    if srv is None:   # zaten çalışıyor: yalnız pencereyi aç
        if not a.tarayici_acma:
            if a.tarayici:
                webbrowser.open(url)
            elif a.edge or not webview_pencere(url):
                pencere(url)
        return
    st = State(pathlib.Path(a.arsiv).resolve() if a.arsiv else '')
    srv.RequestHandlerClass = make_handler(st)
    # analiz modülünü (torch vb.) önceden yükle: ilk inceleme/analiz beklemesin. Ama pencere ekrana gelince: program ağ
    # klasöründeyken torch'un yüklenmesi dakikalar sürüyor ve pencereyi o süre boyunca göstermiyordu (15.12.2026 teşhis:
    # torch 189 s, ultralytics 175 s; sayfa 26 s'de hazırken pencere açılmadı).
    def _on_yukle():
        PENCERE_HAZIR.wait(90)
        time.sleep(3)
        _fr()
    if a.tarayici_acma or a.tarayici or a.edge:
        PENCERE_HAZIR.set()
    threading.Thread(target=_on_yukle, daemon=True).start()
    threading.Thread(target=kurulum_kaydi, args=(st,), daemon=True).start()
    if not a.tarayici_acma:   # yalnız sunucu kipi (deneme) kullanıcının kısayollarına dokunmaz
        threading.Thread(target=kisayol_duzelt, daemon=True).start()
    threading.Thread(target=st.notort.surekli, daemon=True, name='notlar').start()
    threading.Thread(target=edge_bekci, daemon=True, name='edge').start()
    print('ThermalReporter arayüzü:', url, flush=True)
    if a.tarayici_acma:
        srv.serve_forever(); return
    if a.tarayici:
        webbrowser.open(url); srv.serve_forever(); return
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    if not a.edge and webview_pencere(url, st=st):   # pencere kapanınca uygulama da kapanır
        srv.shutdown(); return
    w = pencere(url)
    if w is None:
        threading.Event().wait()
    w.wait()   # pencere kapanınca uygulama da kapanır
    srv.shutdown()


if __name__ == '__main__':
    main()
