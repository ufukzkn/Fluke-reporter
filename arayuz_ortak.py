"""Arayüz modüllerinin ortak parçaları: ayarlar, önbellek bakımı, sorgu parçaları, yavaş istek kaydı, seçim pencereleri."""
from __future__ import annotations
import json
import os
import pathlib
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import konsolsuz  # noqa: E402,F401  (alt süreçler konsol penceresi açmasın)
from toplu_rapor import pid_canli  # noqa: E402
import toplu_rapor as tr  # noqa: E402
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
from rapor_index import AYAR, Index, OUT, cache_dir  # noqa: E402
import rapor_index  # noqa: E402
import elle  # noqa: E402



PY = sys.executable


# olcum'da elemana bağlanamayan sıcak nokta (eleman metni: "S1 · eleman tanınamadı" vb.)
ELLE_DISI = "o.aciklama LIKE 'elle işaretlendi: pano dışı%'"   # elle pano dışı işaretlenen bulgu (elle.karar_yazi)
PANO_DISI = "((o.eleman LIKE '%eleman alanı dışında' OR o.aciklama LIKE '%pano dışı%') AND NOT " + ELLE_DISI + ')'   # bulgu notunda pano dışı olabileceği yazan noktalar


def not_basi(bas, tablo='a'):
    """Analiz notlarından biri (notlar ' | ' ile birleşik) tam bu metinle başlıyorsa: başka notun içinde geçen aynı söz karışmaz."""
    return f"(' | '||{tablo}.notlar) LIKE '% | {bas}%'"


YAKLASIK = 'Yaklaşık konum:'   # fluke_rapor.YAKLASIK_NOT'un başı: hizası yalnız yaklaşık (dördüncü kademe) kabul edilen çekim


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


_DUZ = tuple(zip('İıÜÖŞĞÇüöşğçÂÎÛâîû', 'iiuosgcuosgcaiuaiu'))


def _katla(x):
    """SQL ifadesi: Türkçe harf ve büyük/küçük farkını kaldırır, tarayıcıdaki trDuz gibi: fırın = FIRIN = firin, Ü2 = U2
    (22.12.2026: "öçt" 1.884 yerine 12 bulgu getiriyordu). Python işlevi bilerek yok, nedeni yukarıda (alan_esle notu)."""
    for a, b in _DUZ:
        x = f"replace({x},'{a}','{b}')"
    return f'lower({x})'


def metin_kosulu(metin, kolonlar):
    """Arama kutusu → (SQL koşulu, değerler); boşsa (None, []). % ve _ joker değil, düz karakterdir."""
    m = ' '.join(unicodedata.normalize('NFC', metin or '').replace('\u200b', '').replace('\ufeff', '').split())   # sekme, satır sonu, bölünmez boşluk da
    if not m:
        return None, []
    # sütunlar tek metinde birleşir (dört ayrı katlama 3 kat yavaştı); aranan metinde satır sonu olmadığından sütunlar karışmaz
    return f"instr({_katla('||char(10)||'.join(f"ifnull({k},'')" for k in kolonlar))},?)>0", [m.translate(str.maketrans(dict(_DUZ))).lower()]


def coklu_kosul(deger, kosul):
    """Çoklu seçim kutusu (arayuz.html coklu): "a|b" bunlardan herhangi biri, "!a|b" hiçbiri → (SQL koşulu, değerler). kosul(x) tek değerin koşulu."""
    K = [kosul(x) for x in deger.lstrip('!').split('|') if x]
    if not K:
        return '1=1', []
    s = ' OR '.join(f'COALESCE({k}, 0)' for k, _ in K)
    return ('NOT ' if deger[0] == '!' else '') + f'({s})', [y for _, v in K for y in v]


def tarih_kosulu(a):
    """Çekim tarihi aralığı (yyyy-aa-gg, iki uç dahil): a['bas'], a['bit'] → (koşullar, değerler)."""
    L = [(f'substr(d.tarih,1,10){i}?', a[k]) for k, i in (('bas', '>='), ('bit', '<=')) if a.get(k)]
    return [k for k, _ in L], [x for _, x in L]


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


def cekim_yolu(idx, kok, sha):
    """Çekimin arşivdeki IS2'si (birkaç kopyası varsa ilki); yoksa None. Aynı adla üstüne başka çekim yazılmışsa o dosya bu çekimin değildir:
    derecesi okunursa eski fotoğrafın üstünde yeni çekimin sıcaklığı görünürdü."""
    for r in idx.q('SELECT yol, boyut, mtime FROM dosya WHERE sha=? ORDER BY yol', (sha,)):
        f = pathlib.Path(kok) / r['yol']
        try:
            st = os.stat(f)
        except OSError:
            continue
        if st.st_size == r['boyut'] and abs(st.st_mtime - r['mtime']) <= 2:
            return f
    return None


def elle_uygula(idx, kok, an, sha, L):
    """Elle eklenen elemanları analize katar (elle.py); IS2'nin arşivdeki ilk bulunan kopyası okunur."""
    return elle.uygula(an, sha, L, cekim_yolu(idx, kok, sha) or '')


# aynı cihazın öteki çekimdeki tekrarı (ayni_cihaz.tazele yazar): çekimde görünür, sayılara ve listelere girmez
TEKRAR = 'EXISTS(SELECT 1 FROM tekrar t WHERE t.sha=o.sha AND t.no=o.no)'


def olcum_tazele(zorla=False):
    """Özet ve Bulgular'ın saydığı olcum tablosunu güncel eşik ve sınıflama koduyla yeniden yazar (21.12.2026).
    Tablo yalnız rapor üretilirken yazılıyordu: eşik ya da sınıflama kodu değişince sayılar eski kalıyor, aynı çekim pano
    görünümünde/PDF'te başka, Özet'te başka sayılıyordu (39 çekim). İmza değişmediyse hiçbir şey yapmaz; IS2 okunmaz."""
    import hashlib
    imza = hashlib.sha256(rapor_index.esik_baytlari() + rapor_index.SURUM_IMZASI + b'|olcum4').hexdigest()[:16]
    f = OUT / '_olcum_imza.txt'
    if not _OLCUM_KILIT.acquire(blocking=False):
        return None
    try:
        try:
            if not zorla and f.read_text(encoding='utf-8').strip() == imza:
                return None
        except OSError:
            pass
        t0 = time.time(); fr = _fr(); idx = Index(); n = 0; yeni = []; E = elle.hepsi(); kok = ayar_oku().get('arsiv') or ''; isaretli = {}
        for (sha,) in idx.db.execute('SELECT sha FROM analiz').fetchall():
            af = cache_dir(sha) / 'analiz.json'
            try:
                z = os.stat(af).st_mtime_ns; an = json.loads(af.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            if an.get('align') == 'atlandi':
                continue
            if sha in E:
                elle_uygula(idx, kok, an, sha, E[sha])
            fr.classify(an); yeni.append((sha, fr.measurement_rows(an), af, z)); n += 1
            if sha in E:
                isaretli[sha] = an
        elle.yer_sakla(isaretli)
        with idx.db.islem():   # hesap bitince tek kısa işlem: eskiden yazma kilidi bütün hesap boyunca tutuluyor, not kaydı bekliyordu
            E2 = elle.hepsi(); say = lambda D, s: elle.anahtar(D.get(s) or [])  # noqa: E731
            for sha, rows, af, z in yeni:
                if say(E, sha) != say(E2, sha) or not af.exists() or os.stat(af).st_mtime_ns != z:   # hesap sürerken işaretlendi ya da yeniden analiz edildi: o satırlar daha yeni
                    continue
                idx.db.execute('DELETE FROM olcum WHERE sha=?', (sha,))
                idx.db.executemany('INSERT INTO olcum VALUES(?,?,?,?,?,?,?,?)', [(sha, *r) for r in rows])
        import ayni_cihaz
        ayni_cihaz.tazele(idx, kok)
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
    """Geride kalan görünmez Edge'leri kapatır, Alt+Tab'daki eski rapor satırlarını kaldırır; yalnız bir şey kapandıysa günlüğe yazar."""
    import edge_temizlik
    d = edge_temizlik.temizle()
    if d['kalmis'] or d['sekme']:
        yavas_kaydet(f"EDGE temizliği ({neden}): {d['kalmis']} kalmış Edge, {d['kalmis_surec']} süreç kapatıldı, ≈{d['kalmis_mb']} MB; kullanımda {d['kullanimda']}; Alt+Tab'dan {d['sekme']} eski kayıt kaldırıldı")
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
                if anahtar.split('|')[0] != rapor_index.ANALIZ_SURUM:   # ortaktaki eski sürüm, yereldeki güncel analizin yedeği değil
                    continue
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


ETIKETLER = ['Yanlış alarm', 'Pano dışı (sıcak nokta / eleman pano dışında)', 'Sıcaklık şüpheli', 'Kaçırılan sıcak nokta',
             'Eksik eleman (model görmedi)', 'Yanlış eleman / sınıf', 'Hizalama yanlış', 'Görüntü sorunu (bulanık / karanlık / açı)',
             'Yanlış pano / klasör', elle.SEVIYE, 'Diğer']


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


def ayar_oku(kesin=False):
    """Ayarlar. Dosya yoksa {}; bozuksa yedeklenir ve günlüğe yazılır (sessizce boş sayılıp ilk kayıtta silinmesin).
    kesin: dosya var ama okunamıyorsa {} yerine OSError (üzerine yazacak olan öteki ayarları silmesin)."""
    with _AYAR_KILIT:
        try:
            t = AYAR_F.read_text(encoding='utf-8')
        except FileNotFoundError:
            return {}
        except OSError:
            for i in range(15 if kesin else 1):   # başka bir program anlık kilitlemiş olabilir
                time.sleep(0.2)
                try:
                    t = AYAR_F.read_text(encoding='utf-8'); break
                except OSError:
                    pass
            else:
                if kesin:
                    raise OSError('Ayar dosyası başka bir programda açık, kaydedilemedi. Biraz sonra yeniden deneyin.')
                return {}
        try:
            if isinstance(d := json.loads(t), dict):
                return d
            raise ValueError('ayar dosyası beklenen biçimde değil')
        except ValueError:
            try:
                yedek = AYAR_F.with_name(AYAR_F.name + time.strftime('.bozuk_%Y%m%d_%H%M%S'))
                shutil.copy2(AYAR_F, yedek); yavas_kaydet(f'AYAR dosyası bozuk, yedeklendi: {yedek.name}')
            except OSError:
                pass
            return {}


def sira_acik():
    """Ayarlar › Sıkışık sıraları da ara (varsayılan açık)."""
    return ayar_oku().get('sira_modeli', True) is not False


def eski_model():
    """Ayarlar › Önceki tanıma modelini kullan (varsayılan kapalı)."""
    return ayar_oku().get('eski_model') is True


def ekran_karti():
    """Ayarlar › Ekran kartını kullan (varsayılan kapalı: işlemci). Döner: True (NVIDIA) / 'intel' / False."""
    v = ayar_oku().get('ekran_karti')
    return v if v in (True, 'intel') else False


def cihaz_sec(istek):
    """Rapor üreten komuta verilecek cihaz: 'oto' seçiliyse ayardaki."""
    return istek if istek != 'oto' else {True: 'gpu', 'intel': 'intel'}.get(ekran_karti(), 'cpu')


def sira_secenegi():   # model ayarları: rapor üreten komutlara eklenir
    return (['--eski-model'] if eski_model() else []) + ([] if sira_acik() else ['--sirasiz'])


def ayar_yaz(**kw):
    # 20.12.2026: eşzamanlı iki kayıt (ya da yazma sırasında okuma) bütün ayarları silebiliyordu: kilit + geçici dosya + os.replace
    with _AYAR_KILIT:
        d = ayar_oku(kesin=True); d.update(kw); AYAR_F.parent.mkdir(parents=True, exist_ok=True)
        rapor_index.yaz_atomik(AYAR_F, json.dumps(d, ensure_ascii=False, indent=1), 5, kalici=True)


class SonBilinen:
    """Ağı bekleten hesabı arka planda yapar: `bekle` sn'de biterse yeni sonuç, bitmezse son bilinen sonuç döner. VPN kopunca
    tek istek 127 sn sürüyor, tarayıcının bağlantıları dolup düğmeler çalışmaz görünüyordu (22.12.2026 günlüğü)."""
    def __init__(self):
        self._kilit = threading.Lock(); self._is = {}; self._son = {}

    def biliniyor(self, anahtar):
        return anahtar in self._son

    def al(self, anahtar, hesap, bekle):
        """(sonuç ya da None, yaş sn, yeni mi). Hesap hata verirse hata çağırana geçer."""
        with self._kilit:
            k = self._is.get(anahtar)
            if k is None or not k['th'].is_alive():
                k = {'hata': None}

                def calis(k=k):
                    try:
                        r = hesap(); self._son[anahtar] = (r, time.time())
                    except Exception as e:  # noqa: BLE001  — çağırana aktarılır
                        k['hata'] = e
                k['th'] = threading.Thread(target=calis, daemon=True, name='son bilinen'); self._is[anahtar] = k; k['th'].start()
        k['th'].join(bekle)
        yeni = not k['th'].is_alive()
        if yeni and k['hata']:
            raise k['hata']
        r, t = self._son.get(anahtar, (None, None))
        return r, (time.time() - t if t else None), yeni


AG_BEKLEME = SonBilinen()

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


PENCERE_HAZIR = threading.Event()   # ana pencere ekrana geldi (ön yükleme bunu bekler)


def _fr():
    """fluke_rapor modülü (ilk çağrıda yüklenir); eşik tablosu her çağrıda diskten tazelenir."""
    import fluke_rapor as fr
    fr.ESIK = rapor_index.esik_yukle()
    return fr
