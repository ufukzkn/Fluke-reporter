"""Toplu rapor: arşivin klasör yapısını birebir koruyarak alan klasörü başına rapor üretir (otomatik kullanım).

    python toplu_rapor.py                      # tüm arşiv, hızlı tarama
    python toplu_rapor.py "06-ÜRETİM 4" --tam   # yalnız Üretim 4, modelli tam analiz (tek model; --ensemble: 3 model)
    python toplu_rapor.py --tam --max-mb 30
    python toplu_rapor.py --pdfsiz             # yalnız Excel (--excelsiz: yalnız PDF)

Her alan klasörü (ör. 06-ÜRETİM 4/9- FIRINLAR BÖLGESİ) bir rapordur; PDF belirlenen boyutu aşacaksa panolar bölünmeden
"Part 1", "Part 2" … diye parçalanır. Çıktılar:
    <hedef>/Hızlı tarama/<grup>/<alan>/<ad>.pdf  (+ .xlsx)
    <hedef>/Tam tarama/<grup>/<alan>/<ad>.pdf    (+ .xlsx)
Ara dosyalar (görseller, rapor.json) ciktilar/_toplu/ altında kalır; güncel olan rapor yeniden üretilmez, yarıda kesilen
toplu iş yeniden çalıştırılınca kaldığı yerden sürer. Kaynak arşive hiçbir şey yazılmaz (hedef ayrı klasördür).
"""
from __future__ import annotations

import argparse
import zlib
import collections
import concurrent.futures as cf
import errno
import json
import math
import os
import pathlib
import platform
import re
import shutil
import subprocess
import sys
import threading
import time

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import konsolsuz  # noqa: E402,F401  (alt süreçler konsol penceresi açmasın)
import motor_bekcisi  # noqa: E402
from rapor_index import AYAR, OUT, SURUM_IMZASI, esik_baytlari, is2_bilgi, json_oku, kaynak_ozetle, klasor_listesi, program_adi, rapor_dosya, yaz_atomik  # noqa: E402

PY = sys.executable
# PDF'te çekim başına ortalama bayt (14.12.2026: hızlı tarama 2.468 çekim 244 MB ≈ 99 kB); her üretimden sonra güncellenir
ALT_SURECLER = []   # bu çalıştırmanın başlattığı süreçler: İptal'de ağaçlarıyla kapatılır
# Çekim başına PDF boyutu varsayımı (bölme sınırı bundan). Sabit: aynı arşiv her çalıştırmada aynı bölümlere ayrılsın (20.12.2026'ya dek
# iş sürerken güncelleniyordu; paralel işte klasörlerin bitiş sırasına göre rapor sayısı 43/45 oynuyordu). Ölçülen en kötü ≈125 KB/çekim.
BPS0 = {'hizli': 120_000, 'tam': 130_000}


def is2_say(d):
    d = pathlib.Path(d)
    if d.is_file():
        return int(d.suffix.lower() == '.is2')
    return sum(1 for f in d.rglob('*') if f.suffix.lower() == '.is2')   # Windows'ta glob büyük/küçük harfe duyarsız: tek tarama


def birim_ozeti(birim):
    """Klasörün kısa özeti: kilit, kayıt ve çalışma klasörü adlarında. Değeri değişirse eski kayıtlar bulunamaz."""
    import hashlib
    return hashlib.sha1(str(birim).replace('\\', '/').encode('utf-8')).hexdigest()[:12]


def ayna_yolu(root):
    """Arşivin yerel kopyası: ciktilar/_arsiv_kopya/<arşiv adı>_<yol özeti> (farklı arşivler karışmasın)."""
    import hashlib
    return OUT / '_arsiv_kopya' / f"{root.name}_{hashlib.sha1(str(root).lower().encode('utf-8')).hexdigest()[:6]}"


def kopya_ihtiyaci(root, kapsamlar, mod='hizli'):
    """Yerel kopya için: kopyalanacak (yeni/değişen) bayt, toplam IS2 baytı, çekim sayısı, gereken ve boş alan (bayt)."""
    import shutil
    ayna = ayna_yolu(root)
    kaynak = {}
    for k in kapsamlar:
        kaynak.update(is2_bilgi([root / k]))
    var = is2_bilgi([ayna / k for k in kapsamlar]) if ayna.exists() else {}
    eksik = 0
    for f, (b, m) in kaynak.items():
        x = var.get(ayna / f.relative_to(root))
        if not x or x[0] != b or abs(x[1] - m) > 2:
            eksik += b
    toplam = sum(b for b, _ in kaynak.values())
    rapor = len(kaynak) * BPS0.get(mod, 1e5) * 1.5   # ara dosyalar ve PDF için pay
    ayna.parent.mkdir(parents=True, exist_ok=True)
    bos = shutil.disk_usage(ayna.parent).free
    pay = max(2e8, 0.2 * (eksik + rapor))   # güvenlik payı: 200 MB ya da %20 (önceden sabit 1 GB'tı, tek klasörde abartılıydı)
    return {'kopyalanacak': eksik, 'toplam': toplam, 'cekim': len(kaynak), 'gerekli': eksik + rapor + pay, 'bos': bos, 'ayna': str(ayna)}


def agaci_kapat(p):
    """Süreci alt süreçleriyle zorla kapatır, en çok 10 sn bekler (p: psutil.Process). Döner: alt süreç sayısı."""
    import psutil
    cocuk = p.children(recursive=True)
    for x in cocuk + [p]:
        try:
            x.kill()
        except psutil.Error:
            pass
    psutil.wait_procs(cocuk + [p], timeout=10)
    return len(cocuk)


def _robocopy(kay, hed, desen, ek, kayit=None, dene=3, ara=5):
    """Klasörü robocopy ile eşitler; dönüş kodu 8 ve üstü hatadır. kayit: süreç bu listeye eklenir (durdurunca kapatılır)."""
    r = subprocess.Popen(['robocopy', str(kay), str(hed), *desen, *ek, '/COPY:DAT', '/DCOPY:T', '/MT:8', f'/R:{dene}', f'/W:{ara}',
                          '/NP', '/NFL', '/NDL', '/NJH', '/NJS'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if kayit is not None:
        kayit.append(r)
    return r.wait()


def _liste_isleri(lk, root, ayna):
    """Pano listesi klasörlerinin (01-PANO LİSTELERİ) yerel kopyaya eşitleme işleri."""
    from termal_pilot import liste_klasoru_mu
    return [(d, ayna / d.relative_to(root), ['*.xlsx', '*.xls'], ['/MIR']) for d in lk.iterdir()
            if d.is_dir() and liste_klasoru_mu(d.name)]


def _kopya_farki(root, ayna, kapsamlar):
    """Kaynak ve yerel kopyadaki IS2'ler ile yerelde eksik ya da boyutu/zamanı (2 sn'den çok) farklı olanlar."""
    kaynak = is2_bilgi([root / k for k in kapsamlar])
    from rapor_index import OKUNAMAYAN
    for d in [d for d in list(OKUNAMAYAN) if any(pathlib.Path(d).is_relative_to(root / k) for k in kapsamlar)]:
        klasor_listesi(d)
        if d in OKUNAMAYAN:   # okunamayan klasör yokmuş gibi doğrulanmış sayılmasın
            raise OSError(f'{d} okunamadı: {OKUNAMAYAN[d]}')
    yer = is2_bilgi([ayna / k for k in kapsamlar])
    farkli = [f for f, (b, m) in kaynak.items() if (x := yer.get(ayna / f.relative_to(root))) is None or x[0] != b or abs(x[1] - m) > 2]
    return kaynak, yer, farkli


def ayna_kapsam(root, kapsamlar, yaz=print, deneme_sayisi=3):
    """Raporlar sekmesindeki tek rapor işleri için: yalnız seçilen klasörlerin (ya da tek IS2 dosyalarının) çekimlerini ve
    pano listelerini yerel kopyaya eşitler, boyut ve zamanla doğrular. Döner: kopyanın kökü; olmazsa None (ağdan okunmaz)."""
    from termal_pilot import liste_koku
    ayna = ayna_yolu(root); lk = liste_koku(root)
    isler = []
    for k in kapsamlar:
        s = root / k
        if s.is_file():
            isler.append((s.parent, ayna / pathlib.Path(k).parent, [s.name], []))
        else:
            isler.append((s, ayna / k, ['*.is2', '*.IS2'], ['/MIR', '/XD', 'RAPORLAR', '_*', '.*']))
    if lk == root or lk.is_relative_to(root):
        isler += _liste_isleri(lk, root, ayna)
    t = time.time()
    for deneme in range(1, deneme_sayisi + 1):
        hata = ''
        for kay, hed, desen, ek in isler:
            hed.mkdir(parents=True, exist_ok=True)
            if (r := _robocopy(kay, hed, desen, ek)) >= 8:
                hata = f'{kay} kopyalanamadı (robocopy {r})'; break
        if not hata:
            try:
                kaynak, _, farkli = _kopya_farki(root, ayna, kapsamlar)
            except OSError as ex:
                kaynak, farkli, hata = {}, [], str(ex)
            if not farkli and not hata:
                yaz(f'KOPYA tamam: {len(kaynak)} çekim yerelde, doğrulandı · {time.time() - t:.0f} sn'); return ayna
            hata = hata or f'kopya doğrulanamadı ({len(farkli)} farklı dosya)'
        if deneme < deneme_sayisi:
            yaz(f'UYARI yerel kopya: {hata}; yeniden deneniyor'); time.sleep(10)
    yaz(f'HATA yerel kopya tamamlanamadı: {hata}. Ağ bağlantısını (VPN) denetleyip yeniden deneyin.')
    return None


def ayna_esitle(root, haric=()):
    """Arşiv taraması için: saklanan yerel kopyayı (varsa) ağdaki arşivle eşitler (yalnız IS2 ve pano listeleri; robocopy
    klasör listesini toplu alır, dosya başına ağ isteği yok). Döner: kopyanın kökü; kopya yoksa ya da eşitlenemezse None."""
    from termal_pilot import liste_koku
    ayna = ayna_yolu(root)
    if not ayna.is_dir():
        return None
    lk = liste_koku(root)
    if not (lk == root or lk.is_relative_to(root)):
        return None
    isler = [(root, ayna, ['*.is2', '*.IS2'], ['/MIR', '/XD', 'RAPORLAR', *map(str, haric), '_*', '.*'])]
    isler += _liste_isleri(lk, root, ayna)
    if any(_robocopy(*x, dene=2, ara=2) >= 8 for x in isler):
        return None
    return ayna


def yerel_kopyala(root, kapsamlar, bl, hedef, yaz, durum_k, kayit_yaz, mod):
    """Kapsamdaki IS2'leri (ve pano listelerini) yerel kopyaya eşitler (robocopy /MIR, yalnız IS2), boyut ve zamanla doğrular.
    Döner: kopyanın kökü; yer yetmez ya da üç denemede kopyalanamazsa None (üretim başlatılmaz; ağdan okumaya düşülmez)."""
    from termal_pilot import liste_koku
    ayna = ayna_yolu(root)
    lk = liste_koku(root)
    if not (lk == root or lk.is_relative_to(root)):
        yaz('UYARI yerel kopya: pano listesi arşivin dışında; çekimler ağdan okunacak'); return root
    ih = kopya_ihtiyaci(root, kapsamlar, mod)
    yaz(f"KOPYA {ih['cekim']} çekim, {ih['toplam'] / 1e6:.0f} MB; kopyalanacak (yeni/değişen) {ih['kopyalanacak'] / 1e6:.0f} MB; "
        f"gereken boş alan ≈{ih['gerekli'] / 1e9:.1f} GB, boş {ih['bos'] / 1e9:.1f} GB · {ayna}")
    if ih['bos'] < ih['gerekli']:
        yaz(f"HATA yerel kopya için yer yetmiyor: ≈{ih['gerekli'] / 1e9:.1f} GB gerekli, {ih['bos'] / 1e9:.1f} GB boş. "
            "Diskte yer açın; üretim başlatılmadı."); return None
    t = time.time()
    islerler = []
    for k in kapsamlar:
        islerler.append((root / k, ayna / k, ['*.is2', '*.IS2'], ['/MIR', '/XD', 'RAPORLAR', str(hedef.parent), '_*', '.*']))
    islerler += _liste_isleri(lk, root, ayna)   # adlandırma için
    bitti = threading.Event(); sira = threading.Lock()   # sira: kopya bittikten sonra izleyicinin geç kalan son sayımı kayda yazılmasın

    def izle():   # ilerleme: arayüzdeki çubuk için kayıt dosyasına 3 sn'de bir, günlüğe 15 sn'de bir
        son_yaz = 0
        with sira:
            if bitti.is_set():
                return
            durum_k.update(kopya={'n': 0, 'top': ih['cekim'], 'mb': 0, 'top_mb': round(ih['toplam'] / 1e6), 'sn': 0}); kayit_yaz()
        while not bitti.wait(3):
            try:
                b = is2_bilgi([ayna / k for k in kapsamlar if (ayna / k).is_dir()])
                n, mb, sn = len(b), round(sum(x[0] for x in b.values()) / 1e6), round(time.time() - t)
                with sira:
                    if bitti.is_set():   # sayım sürerken kopya bitti: yazılsaydı ekran üretim boyunca "kopyalanıyor" derdi (29.12.2026)
                        return
                    durum_k.update(kopya={'n': n, 'top': ih['cekim'], 'mb': mb, 'top_mb': round(ih['toplam'] / 1e6), 'sn': sn}); kayit_yaz()
                if time.time() - son_yaz >= 15:
                    son_yaz = time.time(); yaz(f"KOPYA sürüyor: {n}/{ih['cekim']} çekim, {mb}/{round(ih['toplam'] / 1e6)} MB yerelde · {sn} sn")
            except OSError:
                pass
    threading.Thread(target=izle, daemon=True).start()

    def kopyala():
        for kay, hed, desen, ek in islerler:
            hed.mkdir(parents=True, exist_ok=True)
            if (r := _robocopy(kay, hed, desen, ek, ALT_SURECLER)) >= 8:
                return False, f'{kay} kopyalanamadı (robocopy {r})'
        # doğrulama: her IS2 yerelde aynı boyut ve zamanla var mı (kopyalama sırasında arşive eklenen/değişen dosya da yakalanır)
        try:
            kaynak, yer, farkli = _kopya_farki(root, ayna, kapsamlar)
        except OSError as ex:
            return False, str(ex)
        if farkli or len(yer) != len(kaynak):
            return False, f'kopya doğrulanamadı ({len(farkli)} farklı dosya, yerel {len(yer)} / ağ {len(kaynak)})'
        return True, f'{len(yer)} çekim'

    # Ağdan okumaya düşülmez (saatler sürer): kopya eksik/hatalıysa iki kez daha eşitlenir (yalnız eksik ve farklı
    # dosyalar yeniden kopyalanır); yine olmazsa üretim başlatılmaz, kullanıcı ağ bağlantısını düzeltip yeniden başlatır.
    try:
        for deneme in range(1, 4):
            ok, sonuc = kopyala()
            if ok:
                yaz(f"KOPYA tamam: {sonuc} yerelde, doğrulandı (boyut ve zaman) · {time.time() - t:.0f} sn"); break
            if deneme < 3:
                yaz(f'UYARI yerel kopya: {sonuc}; yeniden eşitleniyor ({deneme + 1}. deneme)'); time.sleep(10)
        else:
            yaz(f'HATA yerel kopya tamamlanamadı: {sonuc}. Ağ bağlantısını (VPN) denetleyip yeniden başlatın; '
                'üretim başlatılmadı (ağdan tek tek okumak saatler sürer).')
            return None
    finally:
        with sira:
            bitti.set(); durum_k.pop('kopya', None); kayit_yaz()
    return ayna


def birimler(root, kapsamlar, haric=()):
    """Rapor birimleri [(birim klasörü, [pano klasörleri])], klasör adlarına bakmadan, ağacı tarayarak:
    içinde doğrudan IS2 olan her klasör bir pano klasörüdür; pano klasörünün üst klasörü rapor birimidir
    (üst klasör arşiv kökünün kendisiyse pano klasörü kendi biriminde). Çıktı ağacı bu birimlerin yollarını aynen izler.
    IS2 dışındaki dosyalar ve IS2'siz klasörler yok sayılır; haric (ör. çıktı klasörü) taranmaz."""
    nc = lambda x: os.path.normcase(os.path.abspath(x))   # dosya sistemine sormaz: ağda klasör başına resolve() çok yavaştı
    haric = {nc(pathlib.Path(h).resolve()) for h in haric}
    panolar = []

    def gez(cur):   # os.walk yerine: klasör listesi arayüzde ağ yollarında kısa süre bellekte tutulur (rapor_index.klasor_listesi)
        dosya, alt = klasor_listesi(cur)
        if dosya:
            panolar.append(pathlib.Path(cur))
        for d in sorted(alt, key=lambda x: os.path.basename(x)):
            ad = os.path.basename(d)
            if nc(d) not in haric and not ad.startswith(('.', '_')):
                gez(d)
    for k in kapsamlar:
        gez(str((root / k).resolve()))
    out = {}; ust = {q for p in panolar for q in p.parents}
    for p in dict.fromkeys(panolar):
        b = p.parent if p != root and p.parent != root else p
        out.setdefault(b, []).extend(_yalniz_kendi(p, ust))
    return sorted(out.items())


def _yalniz_kendi(p, ust):
    """Pano klasörü kaynak olarak bütün altıyla okunur. Altında başka pano klasörü varsa (ust) onun çekimleri iki raporda birden sayılmasın diye,
    adı boşluk ya da noktayla bitiyorsa Windows klasörü açamadığı için, klasör yerine içindeki IS2 dosyaları verilir."""
    return [pathlib.Path(y) for y, _, _ in sorted(klasor_listesi(p)[0])] if p in ust or p.name != p.name.rstrip(' .') else [p]


def okunamayanlar(root, bl, dene=3):
    """Taramada açılamayan klasörler (izin yok, ağ koptu): (üretilebilecek birimler, {birim ya da klasör: neden}). İçinde okunamayan
    klasör olan birim üretilmez; eski raporu olduğu gibi kalır."""
    from rapor_index import OKUNAMAYAN
    ic = lambda u, d: u == d or u.is_relative_to(d)  # noqa: E731
    for i in range(dene):   # bir anlık kopma: yeniden denenir
        U = [pathlib.Path(d) for d in list(OKUNAMAYAN) if ic(pathlib.Path(d), root)]
        if not U:
            return (bl if not i else None), {}   # None: şimdi okunuyor, birimler yeniden çıkarılsın
        if i:
            time.sleep(2)
        for d in U:
            klasor_listesi(d)
    U = {pathlib.Path(d): n for d, n in list(OKUNAMAYAN.items()) if ic(pathlib.Path(d), root)}
    if not U:
        return None, {}
    kalan, kapali = [], {}
    for b, uy in bl:
        n = next((n for u, n in U.items() if u == b or u.parent == b or ic(b, u) or any(ic(u, p) for p in uy)), None)
        if n is None:
            kalan.append((b, uy))
        else:
            kapali[b] = n
    for u, n in U.items():   # hiç birimi görünmeyen alan
        if not any(ic(u, b) for b in kapali):
            kapali[u] = n
    return kalan, kapali


KILIT_OMUR = 900   # sn: bu süredir yenilenmeyen kilit sahipsiz sayılır (çöken/kapanan bilgisayar)
_SAAT = {}   # klasör → (yerel ölçüm zamanı, sunucu−yerel saat farkı)


def simdi(d):
    """Klasörün bulunduğu sunucunun saatiyle "şimdi" (20.12.2026). Dosya zamanlarını sunucu yazar; bilgisayarın saati 15 dk
    ileri olunca başkasının taze kilidi bayat sayılıp aynı klasör iki bilgisayarda üretiliyordu. Fark 5 dk bellekte tutulur."""
    k = os.path.normcase(str(d)); v = _SAAT.get(k); t = time.time()
    if v and t - v[0] < 300:
        return t + v[1]
    f = pathlib.Path(d) / f'_saat_{platform.node()}_{os.getpid()}.tmp'
    try:
        f.write_text('1', encoding='utf-8'); fark = f.stat().st_mtime - time.time(); f.unlink(missing_ok=True)
    except OSError:
        return t + (v[1] if v else 0)
    _SAAT[k] = (t, fark)
    return t + fark


def olu_mu(k):
    """Kilidin sahibi bu bilgisayarda artık çalışmayan bir süreç mi (çöktü, zorla kapatıldı): 15 dk beklenmez. Emin olunamazsa False."""
    try:
        import psutil
        return k.get('pc') == platform.node() and int(k.get('pid') or 0) > 0 and not psutil.pid_exists(int(k['pid']))
    except Exception:  # noqa: BLE001
        return False


def kilit_oku(kf, olu=True):
    """Toplu üretim kilidi: {pc, kullanici, pid, basla}; yoksa ya da bayatsa None. Taze ama okunamayan kilit (sahibi o an yazıyor, ağ
    bir an koptu) sahipsiz sayılmaz: pc '?' döner. Sayılınca iki bilgisayar aynı kilidi alıyor, listeden rapor düşüyordu (28.12.2026)."""
    for i in range(5):
        try:
            if simdi(kf.parent) - kf.stat().st_mtime > KILIT_OMUR:
                return None
            k = json.loads(kf.read_text(encoding='utf-8'))
            if isinstance(k, dict):
                return None if olu and olu_mu(k) else k
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            pass
        time.sleep(0.1)
    return {'pc': '?', 'kullanici': '', 'pid': None, 'basla': '?'}


def program_surumu():   # bu programın sürümü (git kısa kimliği; git yoksa boş) + rapor sürümü
    from rapor_index import RAPOR_SURUM
    try:
        g = ROOT / '.git'; h = (g / 'HEAD').read_text().strip()
        if h.startswith('ref: '):
            r = g / h[5:]
            h = r.read_text().strip() if r.exists() else next((x.split()[0] for x in (g / 'packed-refs').read_text().splitlines()
                                                                 if x.endswith(' ' + h[5:])), '')
        try:
            no = (ROOT / 'SURUM').read_text(encoding='utf-8').strip()
        except OSError:
            no = ''
        return ' · '.join(x for x in (no, h[:7], RAPOR_SURUM) if x)
    except Exception:  # noqa: BLE001
        return RAPOR_SURUM


SISTEM = '_sistem'   # rapor klasörlerinde programın kendi dosyaları (dizin, günlük, kilitler, sıra…) bu alt klasörde durur
SISTEM_ADLARI = ('_calisanlar', '_kilit', '_terk', '_kapanan', '_dizin.json', '_dizin.kilit', '_kilit.json', '_uretim_gunlugu.txt',
                 '_sira', '_kurulumlar', '_islem_gunlugu.jsonl')


def sis(d):
    """Rapor klasörünün (RAPORLAR ya da RAPORLAR/<tür>) sistem alt klasörü. Oluşturmaz: yazan yer kendisi oluşturur."""
    return pathlib.Path(d) / SISTEM


def analiz_ozeti(satir):
    """fluke_rapor son satırından birim satırına analiz bilgisi: yapıldıysa sayısı ve süresi, yapılmadıysa neden atlandığı."""
    import re
    m = re.search(r'\((\d+) yeni analiz(?:, (\d+) önbellekten, (\d+) ortak arşivden; analiz (\d+) s)?', satir)
    if not m:
        return ''
    yeni, onb, ortak, sn = m.group(1), m.group(2), m.group(3), m.group(4)
    if sn is None:
        return f' · {yeni} yeni analiz'
    kaynak = ', '.join(x for x in ((f'{onb} önbellekten' if onb != '0' else ''), (f'{ortak} ortak arşivden' if ortak != '0' else '')) if x)
    if yeni == '0':
        return f' · analiz zaten vardı, atlandı ({kaynak})' if kaynak else ''
    return f' · {yeni} yeni analiz ({sn} s)' + (f', kalanı {kaynak}' if kaynak else '')


def sistem_tasi(d):
    """16.12.2026 öncesi düzen: sistem dosyaları rapor klasörlerinin içinde dağınıktı. Varsa _sistem altına taşır.
    O klasörde şu an üretim yapan biri varsa (kilitler kullanımda) dokunulmaz; sonraki açılışta yeniden denenir.
    Taşınan adların listesini döner. Rapor dosyalarına (PDF/Excel/HTML) dokunulmaz."""
    d = pathlib.Path(d); eski = [d / n for n in SISTEM_ADLARI if (d / n).exists()] + list(d.glob('_durdur_*'))
    if not eski:
        return []
    for c in [d / '_calisanlar', sis(d) / '_calisanlar']:
        if c.is_dir() and any(simdi(c) - f.stat().st_mtime < 900 for f in c.glob('*.json')):
            return []   # üretim sürüyor
    hedef = sis(d); hedef.mkdir(exist_ok=True); tasinan = []

    def tasi(a, b):
        if a.is_dir():
            b.mkdir(exist_ok=True)
            for x in list(a.iterdir()):
                tasi(x, b / x.name)
            try:
                a.rmdir()
            except OSError:
                pass
        elif not b.exists():
            os.replace(a, b)
        elif a.name.endswith(('.txt', '.jsonl')):   # günlük ikisinde de varsa: eskisi başa eklenir
            b.write_text(a.read_text(encoding='utf-8', errors='replace') + b.read_text(encoding='utf-8', errors='replace'), encoding='utf-8')
            a.unlink()
        elif a.stat().st_mtime > b.stat().st_mtime:
            os.replace(a, b)
        else:
            a.unlink()
    for a in eski:
        try:
            tasi(a, hedef / a.name); tasinan.append(a.name)
        except OSError:
            pass
    return tasinan


def kenara_al(kf):   # sahipsiz kaydı silmeden <tür klasörü>/_kapanan altına taşır (iş yönetimi kuralı: hiçbir şey silinmez)
    try:
        d = kf.parent.parent / '_kapanan' if kf.parent.name.startswith('_') else kf.parent / '_kapanan'
        d.mkdir(exist_ok=True); os.replace(kf, d / f"{time.strftime('%Y%m%d-%H%M%S')}_{kf.parent.name.strip('_')}_{kf.name}")
    except FileNotFoundError:
        pass
    except OSError:
        try:
            kf.unlink(missing_ok=True)
        except OSError:   # o an açık: sonraki denemede
            pass


def terk_yolu(hedef, pc, pid):   # İş yönetiminde "terk edilmiş say" işareti (silme yok; bu dosya varken o işin sahiplenmeleri yok sayılır)
    return sis(hedef) / '_terk' / f'{pc}_{pid}.json'


def kilit_al(kf, ek=None):
    """Aynı çıktı klasöründe aynı anda tek toplu üretim (ortak klasörde başka bilgisayar da olabilir)."""
    import platform
    hedef = next((p.parent for p in kf.parents if p.name == SISTEM), kf.parent.parent)   # kilit _sistem'de ya da _sistem/_kilit'te
    ben = {'pc': platform.node(), 'kullanici': os.environ.get('USERNAME', ''), 'pid': os.getpid(),
           'basla': time.strftime('%d.%m.%Y %H:%M'), 'basla_ts': time.time(), **(ek or {})}
    for i in range(6):
        try:
            fd = os.open(kf, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            k = kilit_oku(kf)
            if k is None or (k.get('pc') and os.path.exists(terk_yolu(hedef, k['pc'], k.get('pid')))):   # bayat ya da terk edilmiş sayılmış
                kenara_al(kf); continue
            return k
        except PermissionError:   # eski kilit tam o an siliniyor (Windows); yazma izni gerçekten yoksa hata çıkar
            if i == 5:
                raise
            time.sleep(0.2); continue
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(ben, f, ensure_ascii=False)
        except OSError:   # ağ koptu: boş kilit 15 dk kimseyi bekletmesin
            sil(kf); raise
        return None
    return kilit_oku(kf) or {'pc': '?', 'basla': '?'}


def pid_canli(pid):   # bu bilgisayarda bu numaralı süreç çalışıyor mu (Windows)
    try:
        import ctypes
        k = ctypes.windll.kernel32; h = k.OpenProcess(0x1000, False, int(pid))   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong(); k.GetExitCodeProcess(h, ctypes.byref(code)); k.CloseHandle(h)
        return code.value == 259   # STILL_ACTIVE
    except Exception:  # noqa: BLE001
        return True


def eski_kilit(kf):
    """Programın ESKİ sürümünün _kilit.json'u: {pc, kullanici, pid, basla, bende}; yoksa / bayatsa None. Kilit bu bilgisayarınsa
    ve o süreç artık çalışmıyorsa (ya da o numara artık toplu üretim değilse) kilit sahipsizdir: silinir (15.12.2026: eski
    sürümle başlatılıp program güncellenince yeni sürüm "eski sürüm çalışıyor" deyip başlatmıyordu)."""
    import platform
    k = kilit_oku(kf, olu=False)
    if not k:
        return None
    k['bende'] = k.get('pc') == platform.node()
    if k['bende'] and eski_surec(k.get('pid'), k.get('basla_ts')) is None:
        sil(kf); return None
    return k


def eski_surec(pid, basla_ts=None):   # bu bilgisayarda çalışan, verilen numaralı toplu üretim süreci (psutil.Process) ya da None
    try:
        import psutil
        p = psutil.Process(int(pid))
        if basla_ts and abs(p.create_time() - float(basla_ts)) > 120:
            return None   # numara başka (yeni) bir sürece geçmiş: o süreç durdurulmasın
        return p if p.is_running() and 'toplu_rapor.py' in ' '.join(p.cmdline()) else None
    except Exception:  # noqa: BLE001   süreç yok, erişilemiyor ya da psutil yok
        return None if not pid_canli(pid or 0) else _Sahte(int(pid))


class _Sahte:   # psutil yoksa: canlı ama ayrıntısı okunamayan süreç
    def __init__(self, pid):
        self.pid = pid


def eski_durdur(kf):
    """Bu bilgisayardaki eski sürüm toplu üretimini (ve alt süreçlerini: motor, Edge) durdurur, kilidi siler."""
    k = kilit_oku(kf)
    import platform
    if not k or k.get('pc') != platform.node():
        return {'hata': 'Durdurulacak eski iş bu bilgisayarda değil.'}
    p = eski_surec(k.get('pid'), k.get('basla_ts'))
    if p is not None:
        import psutil
        try:
            agaci_kapat(psutil.Process(p.pid))
        except psutil.Error:
            pass
    sil(kf)
    return {'ok': True}


def surec_dogumu(t_bas):
    """Sürecin doğduğu an (Python'un açılışı t_bas'tan 1-2 sn önce; o arada basılan İptal ve Duraklat da korunur)."""
    try:
        import psutil
        return psutil.Process().create_time()
    except Exception:  # noqa: BLE001
        return t_bas - 5


def durdur_yolu(hedef, pc):
    return sis(hedef) / f'_durdur_{pc}'


def durdur_yerel(durdur):
    """Duraklat isteğinin bu bilgisayardaki eşi: ortak klasöre o an ulaşılamasa da istek kaybolmaz, üretim onu görür (29.12.2026'da
    basılan Duraklat, bayrak yalnız ağda durduğu için sabaha kadar görülmedi)."""
    return OUT / f'_durdur_{zlib.crc32(os.path.abspath(durdur).lower().encode()):08x}'


def durdur_koy(durdur):   # önce yerel: ağ takılsa bile istek o an yazılmış olur
    y = durdur_yerel(durdur); y.parent.mkdir(parents=True, exist_ok=True); y.touch()
    try:
        durdur.parent.mkdir(parents=True, exist_ok=True); durdur.touch()
    except OSError:
        pass


def durdur_var(durdur):
    return os.path.exists(durdur_yerel(durdur)) or os.path.exists(durdur)


def durdur_kaldir(durdur):
    for f in (durdur_yerel(durdur), durdur):
        try:
            f.unlink(missing_ok=True)
        except OSError:
            pass


def sil(f):   # kayıt / kilit dosyası: o an başka süreç (arayüz, başka bilgisayar) okuyorsa Windows silmeyi reddeder; kısa aralıkla yeniden dener
    for _ in range(25):
        try:
            pathlib.Path(f).unlink(missing_ok=True); return True
        except PermissionError:
            time.sleep(0.2)
        except OSError:   # ağ yok
            return False
    return False


def kilit_birak(kf):   # yalnız bu sürecin kilidi silinir: uzun uykudan dönüldüyse klasörü başka bilgisayar devralmış olabilir
    k = kilit_oku(kf)
    if not k or (k.get('pc'), k.get('pid')) == (platform.node(), os.getpid()):
        sil(kf)


def uzun(p):   # Windows: 260 karakteri aşan yollar için \\?\ öneki (derin klasör ağaçları)
    try:
        s = str(pathlib.Path(p).resolve())
    except OSError:   # ağdaki 260 karakterden uzun yolu Windows çözemiyor (WinError 58)
        s = os.path.abspath(p)
    if os.name != 'nt' or len(s) <= 240 or s.startswith('\\\\?\\'):
        return s
    return '\\\\?\\UNC\\' + s[2:] if s.startswith('\\\\') else '\\\\?\\' + s   # ağ yolu \\sunucu\pay → \\?\UNC\sunucu\pay


KOPYA_NEDEN = threading.local()


def yazma_nedeni(e, yer='ortak klasöre'):
    """Yazma hatası kullanıcıya: disk mi dolu, izin mi yok, ağ mı kopuk. Hepsine "ağı denetleyin" denince yanlış yerde aranıyordu."""
    if disk_dolu(e):
        return f'{yer} yazılamadı: diskte yer kalmamış; yer açıp yeniden deneyin'
    if isinstance(e, PermissionError):
        return f'{yer} yazılamadı: bu klasöre yazma izniniz yok'
    return f'{yer} yazılamadı ({e.strerror or e}); ağ bağlantısını (VPN) denetleyin'


def disk_dolu(e):
    return e.errno == errno.ENOSPC or getattr(e, 'winerror', None) in (39, 112)


def yazma_engeli(d, en_az=200e6):
    """Klasöre rapor yazılabilir mi? Yazılamıyorsa nedeni, yazılabiliyorsa ''. Üretim başlamadan sorulur: salt okunur klasörde iş hiçbir şey göstermeden
    kapanıyordu. Henüz oluşmamış klasörde var olan en yakın üst klasöre bakılır."""
    d = pathlib.Path(d); d = next((x for x in (d, *d.parents) if os.path.isdir(x)), d); f = d / f'_yazma_{platform.node()}_{os.getpid()}.tmp'
    try:
        f.write_text('1', encoding='utf-8'); f.unlink(missing_ok=True); bos = shutil.disk_usage(d).free
    except OSError as e:
        return yazma_nedeni(e, 'rapor klasörüne')
    return f'diskte yalnız {bos / 1e6:.0f} MB boş ({d}); yer açıp yeniden deneyin' if bos < en_az else ''


def kopyala_atomik(kaynak, hedef_dosya, ustune=True, deneme=12):
    """Ortak klasöre önce geçici adla kopyalar, sonra yerine koyar. Ağ kısa süre koparsa (VPN) ≈2 dk boyunca yeniden dener.
    Başarısızsa False; nedeni KOPYA_NEDEN.metin. ustune=False: hedefte aynı adlı dosya varsa dokunmaz, False döner."""
    tmp = uzun(hedef_dosya.with_name(hedef_dosya.name + (f'.{platform.node()}-{os.getpid()}' if ustune else '') + '.yaziliyor'))   # iki bilgisayar aynı geçici dosyaya yazmasın
    if not ustune:   # IS2 klasörleme: tek deneme; ağ kopmasını çağıran bekler (binlerce dosyada her biri 2 dk beklemesin)
        try:
            shutil.copy2(uzun(kaynak), tmp)
            if os.path.getsize(tmp) != os.path.getsize(uzun(kaynak)):
                raise OSError('kopya eksik')
            os.rename(tmp, uzun(hedef_dosya)); return True   # Windows'ta hedef varsa hata verir
        except OSError as e:
            KOPYA_NEDEN.metin = 'hedefte bu adla yeni bir dosya var; yeniden önizleyin' if isinstance(e, FileExistsError) else e.strerror or str(e)
            try:
                os.unlink(tmp)
            except OSError:
                pass
            return False
    for i in range(deneme):
        try:
            shutil.copy2(kaynak, tmp); break
        except OSError as e:
            KOPYA_NEDEN.metin = yazma_nedeni(e)
            try:   # yarım kopya dolu diskte yer tutmasın
                os.unlink(tmp)
            except OSError:
                pass
            if disk_dolu(e):   # beklemek yer açmaz
                return False
            time.sleep(10)
    else:
        return False
    for i in range(5):
        try:
            os.replace(tmp, uzun(hedef_dosya)); return True
        except PermissionError:   # dosya birinde açık
            KOPYA_NEDEN.metin = 'dosya birinde açık olduğu için güncellenemedi (kapatıp yeniden üretin)'
            time.sleep(2)
        except OSError as e:
            KOPYA_NEDEN.metin = yazma_nedeni(e)
            time.sleep(10)
    try:
        pathlib.Path(tmp).unlink(missing_ok=True)
    except OSError:
        pass
    return False


def kabul_anahtarlari(anahtar):
    """Hazır sayılan rapor türleri: tam taramada tek modelle de 3 modelle de üretilmiş rapor günceldir (ekran ve Güncelle aynı ölçütle
    karar verir). Modeli değiştirip baştan üretmek için "yeniden üret" işaretlenir."""
    return ('hizli',) if anahtar == 'hizli' else ('tam', 'tam+ens')


def ortak_imzalar(root, uyeler, anahtarlar):
    """Bilgisayardan bağımsız imza (anahtar başına bir tane; arşiv bir kez gezilir): arşive göre göreli IS2 yolları + boyut + zaman, eşikler, analiz/rapor sürümü, mod.
    Ortak çıktı klasöründeki rapor bu imzayı taşıyorsa başka bilgisayar onu yeniden üretmez."""
    import hashlib
    H = [hashlib.sha256(k.encode()) for k in anahtarlar]

    class Hepsi:
        @staticmethod
        def update(b):
            for h in H:
                h.update(b)
    Hepsi.update(esik_baytlari()); Hepsi.update(SURUM_IMZASI)   # kod değil sürüm (rapor_index.py)
    kaynak_ozetle(Hepsi, uyeler, root)
    return [h.hexdigest()[:20] for h in H]


def ortak_imza(root, uyeler, anahtar):
    return ortak_imzalar(root, uyeler, (anahtar,))[0]


def kaynak_imza(root, uyeler):
    """Yalnız kaynak dosyalara bağlı imza ve IS2 sayısı (program/eşik değişikliğinden bağımsız): arayüz "yeni çekim gelen
    klasör" ile "yalnız program güncellendiği için eskiyen klasörü" bununla ayırır."""
    import hashlib
    h = hashlib.sha256()
    n = kaynak_ozetle(h, uyeler, root)
    return h.hexdigest()[:20], n


SINIR_PAYI = 1.15   # bölüm boyutu önceden tahminle bölünür, ≈%7 fazla çıkabiliyor: sınırın %15'ine kadar aşım yok sayılır


def sinir_asan(es, max_mb):
    """Yeniden bölünmesi gereken bölüm var mı: parça sınırını %15'ten fazla aşan, birden çok panolu (tek pano bölünemez) ve daha
    büyük bir sınırla üretilmiş (aynı sınırla zaten bölünmüşse yeniden üretmek bir şey değiştirmez, sonsuz döngü olmasın) bölüm."""
    return any(x.get('mb', 0) > max_mb * SINIR_PAYI and x.get('pano', 1) > 1 and x.get('max_mb', float('inf')) > max_mb for x in es)


class DizinHatasi(OSError):
    """Ortak rapor listesi okunamadı; metni kullanıcıya gösterilir."""


def hata_kodu(ex):
    if isinstance(ex, ValueError):
        return 'dosya bozuk'
    return f'Windows hata kodu {ex.winerror}' if getattr(ex, 'winerror', None) else f'hata kodu {ex.errno}' if ex.errno else str(ex)


DIZIN_YEDEK = '_dizin.yedek.json'   # her birleştirmede asıl listeden önce yazılır: liste yarım kalırsa kayıtlar kaybolmadan onarılır


def yok_mu(ex):   # dosya gerçekten yok; Python kopuk ağı da (Windows 53, 67) "dosya yok" sayıyor
    return isinstance(ex, FileNotFoundError) and getattr(ex, 'winerror', None) in (None, 2, 3)


def _dizin_coz(metin):
    """Rapor listesinin içeriği; liste değilse ya da hiçbir kaydı tanınmıyorsa ValueError (bozuk dosya sayılır)."""
    L = json.loads(metin); iyi = [x for x in L if isinstance(x, dict) and isinstance(x.get('yol'), str)] if isinstance(L, list) else None
    if iyi is None or L and not iyi:
        raise ValueError('rapor listesi beklenen biçimde değil')
    return iyi


def dizin_oku(hedef):
    """Ortak _dizin.json. Yoksa []. Okunamazsa (ağ kesintisi, başka bilgisayar o an yazıyor) birkaç kez dener, olmazsa OSError:
    okunamayan dizin "boş" sayılırsa birleştirmede bütün eski kayıtlar silinir (15.12.2026: ağda 45 rapor → 1 rapor)."""
    f = sis(hedef) / '_dizin.json'
    for i in range(12):
        try:
            return _dizin_coz(f.read_text(encoding='utf-8'))
        except (OSError, ValueError) as ex:
            if yok_mu(ex):
                return []
            son = ex; time.sleep(0.5)
    if isinstance(son, ValueError) and isinstance(y := json_oku(sis(hedef) / DIZIN_YEDEK), list):   # dosya bozuk, ağ değil: son sağlam kopya; ilk birleştirme asıl dosyayı da onarır
        return y
    raise DizinHatasi(f'Rapor listesi okunamadı ({hata_kodu(son)}): {f}')


def var_mi(f):   # dosya gerçekten yok mu? (ağ hatasında "yok" denmez: kayıt silinmesin)
    try:
        os.stat(uzun(f)); return True
    except OSError as ex:
        return not yok_mu(ex)


def parca_imza(root, uyeler):
    """Raporun bağlı olduğu, 'oi'ye girmeyen ya da ayrı gösterilen parçalar: pano adları (Excel), pano seçimleri, eşikler, sürüm.
    Kayda ayrı ayrı yazılır; arayüz "tam olarak ne değişti" sorusunu bunlarla yanıtlar."""
    import hashlib
    import pano_secim
    oz = lambda b: hashlib.sha1(b).hexdigest()[:12]
    return {**pano_secim.imzalar(root, uyeler), 'esik': oz(esik_baytlari()), 'surum': oz(SURUM_IMZASI)}


def ad_degisen(x, im):
    """Kayıttaki rapora göre değişen ad parçaları: 'liste' (pano listesi) ve/veya 'secim' (uygulamada seçilen pano)."""
    e = x.get('im') or {}; out = []
    if 'liste' in e and im['liste'] and e['liste'] != im['liste']:   # eski kayıtta yok ya da liste şimdi okunamıyor: değişmiş sayılmaz; kayıtta boş: üretilirken okunamamıştı
        out.append('liste')
    if e.get('secim', '') != im['secim']:
        out.append('secim')
    return out


def kaynak_dokum(root, uyeler):   # {göreli yol: [boyut, zaman]}: rapora giren çekimlerin listesi
    return {f.relative_to(root).as_posix(): [b, round(m)] for f, (b, m) in is2_bilgi(uyeler).items()}


def dokum_yolu(hedef, birim):
    return sis(hedef) / '_kaynak' / (birim_ozeti(birim) + '.json')


def dokum_yaz(hedef, birim, ki, d, oteki=()):   # oteki: ortak rapor klasöründe bu birimi kullanan öteki arşivin rapor adları (uzantısız)
    try:
        f = dokum_yolu(hedef, birim); f.parent.mkdir(parents=True, exist_ok=True)
        yaz_atomik(f, json.dumps({'birim': birim, 'ki': ki, 'd': d, **({'oteki': sorted(oteki)} if oteki else {})}, ensure_ascii=False))
    except OSError:
        pass


def oteki_raporlar(hedef, birim):
    """Öteki arşivin bu klasördeki rapor adları (uzantısız): üretim silmez, Toparla taşımaz. Okunamazsa OSError."""
    return set((json_oku(dokum_yolu(hedef, birim)) or {}).get('oteki') or ())


def eski_dosyalar(hedef, birim, kayitlar, simdiki):
    """Ayrı rapor klasörü birden çok arşivle kullanılabilir: klasörün önceki kaydı bu arşivdense o kaydın rapor adları (uzantısız), başka
    arşivdense ya da bilinmiyorsa boş küme (dosyası silinmez). Aynı arşiv: çekim listelerinde aynı yol, boyut ve zamanla en az bir ortak çekim."""
    try:
        d = (json_oku(dokum_yolu(hedef, birim)) or {}).get('d') or {}
    except OSError:   # ağ kesik: bilinmiyor
        return set()
    return {pathlib.PurePosixPath(x['yol']).stem for x in kayitlar} if any(list(d.get(y) or ()) == list(v) for y, v in simdiki.items()) else set()


def dokum_fark(hedef, birim, ki, simdiki):
    """{'yeni': [...], 'degisen': [...], 'silinen': [...]} ya da None (rapora giren çekimlerin listesi yok)."""
    try:
        o = json.loads(dokum_yolu(hedef, birim).read_text(encoding='utf-8'))
        if o['ki'] != ki:
            return None
        e = o['d']
    except (OSError, ValueError, KeyError):
        return None
    return {'yeni': sorted(set(simdiki) - set(e)), 'silinen': sorted(set(e) - set(simdiki)),
            'degisen': sorted(y for y in set(e) & set(simdiki) if list(e[y]) != list(simdiki[y]))}


def yazilamayan_dosyalar(hedef, es):
    """Kayıtlardaki rapor dosyalarından şu an üzerine yazılamayanlar (birinde açık). İçeriğe ve zamana dokunmaz."""
    out = []
    for x in es:
        for b in ('.pdf', '.xlsx'):
            f = (hedef / x['yol']).with_suffix(b)
            try:
                os.rename(uzun(f), uzun(f))   # kendi adına taşıma: dosya bir programda açıksa Windows izin vermez, değilse hiçbir şey değişmez
            except PermissionError:
                out.append(f.name)
            except OSError:   # dosya yok ya da ağ kesik: açık olduğu söylenemez
                pass
    return out


def eski_adli(root, hedef, by, bl):
    """Raporu duran ama arşivde artık o adla bulunmayan klasörler [{birim, yeni, rapor}]. Raporun çekim listesindeki dosyalar (ad, boyut,
    zaman) şimdi arşivin başka bir klasöründeyse klasör yeniden adlandırılmış ya da taşınmıştır. Eşleşmeyen: raporlar arşivin kendi RAPORLAR klasöründeyse
    klasör silinmiştir (yeni: ''), başka yerdeyse sayılmaz, başka arşivin raporu olabilir."""
    simdi = {b.relative_to(root).as_posix(): uy for b, uy in bl}; aday = {}
    for b in by:
        if b not in simdi:
            try:
                d = (json_oku(dokum_yolu(hedef, b)) or {}).get('d') or {}
            except OSError:
                continue
            if d and not any(var_mi(root / y) for y in list(d)[:3]):
                aday[b] = {(y.rsplit('/', 1)[-1], *v) for y, v in d.items()}
    if not aday:
        return []
    yer = {}
    for rel, uy in simdi.items():
        for y, v in kaynak_dokum(root, uy).items():
            yer.setdefault((y.rsplit('/', 1)[-1], *v), set()).add(rel)
    out = []
    for b, D in sorted(aday.items()):
        say = collections.Counter(r for k in D for r in yer.get(k, ()))
        if say and say.most_common(1)[0][1] * 2 >= len(D):   # çekimlerin en az yarısı
            out.append({'birim': b, 'yeni': say.most_common(1)[0][0], 'rapor': len(by[b])})
        elif not say and pathlib.Path(hedef).parent == pathlib.Path(root) / 'RAPORLAR' and not any(var_mi(root / y) for y in (json_oku(dokum_yolu(hedef, b)) or {}).get('d') or {}):
            out.append({'birim': b, 'yeni': '', 'rapor': len(by[b])})
    return out


def eski_adliyi_kaldir(hedef, birim):
    """Klasörün eski adıyla duran raporunu listeden çıkarır, dosyalarını _eski/<zaman>/ altına taşır (silinmez). Döner: taşınan dosya sayısı."""
    es = [x for x in dizin_oku(hedef) if birim_of(x) == birim]; ek = hedef / '_eski' / time.strftime('%Y%m%d-%H%M%S'); n = 0
    F = [f for x in es for b in ('.pdf', '.xlsx') if (f := (hedef / x['yol']).with_suffix(b)).exists()]
    if acik := yazilamayan_dosyalar(hedef, es):
        raise PermissionError(f"{acik[0]} birinde açık; kapatıp yeniden deneyin")
    for f in F:   # önce dosyalar: biri taşınamazsa kayıt durur ve yeniden denenir; kaydı silinmiş klasöre Toparla bir daha bakmaz
        y = ek / f.relative_to(hedef); y.parent.mkdir(parents=True, exist_ok=True); os.replace(f, y); n += 1
    if dizin_birlestir(hedef, [], cikar={birim}) is None:
        raise DizinHatasi('Dosyalar kenara alındı ama rapor listesi yazılamadı; birazdan yeniden deneyin')
    return n


def fark_yazi(f):
    return [t for n, t in ((len(f['yeni']), 'yeni çekim'), (len(f['degisen']), 'çekim dosyası değişti'), (len(f['silinen']), 'çekim kaldırıldı')) if n
            for t in [f'{n} {t}']]


def bicim_eksik(hedef, es, bicimler):
    """İstenen biçimlerden (.pdf / .xlsx) dosyası olmayan ya da raporun son üretiminde yazılmamış (eski kalmış) olanlar."""
    def eski(x, b):
        f = (hedef / x['yol']).with_suffix(b)
        if 'bicim' in x:
            return b not in x['bicim'] or not f.exists()
        z = {}   # 1.23.1 öncesi kayıt: hangi biçimin yazıldığı bilinmiyor; öteki biçim belirgin yeniyse bu eski kalmıştır
        for s in ('.pdf', '.xlsx'):
            try:
                z[s] = f.with_suffix(s).stat().st_mtime
            except OSError:
                pass
        return b not in z or max(z.values()) - z[b] > 3600
    return [b for b in bicimler if any(eski(x, b) for x in es)]


def paylasilan_hazir(hedef, birim, oi, bicimler, en_erken=0, max_mb=None, dz=None, im=None):
    """oi: kabul edilen imza(lar). Birimin bütün bölümleri aynı imzayı taşımalı."""
    oi = (oi,) if isinstance(oi, str) else oi
    try:
        es = [x for x in (dizin_oku(hedef) if dz is None else dz) if birim_of(x) == birim]
    except Exception:  # noqa: BLE001
        return None
    if not es or es[0].get('oi') not in oi or any(x.get('oi') != es[0]['oi'] or x.get('zaman', 0) < en_erken for x in es) or len(es) != es[0].get('bolumler', 1):
        return None
    if bicim_eksik(hedef, es, bicimler):
        return None
    if max_mb and '.pdf' in bicimler and sinir_asan(es, max_mb):
        return None
    if im and any(ad_degisen(x, im) for x in es):
        return None
    return es


KISA_KILITLER = set()   # şu an tutulan kısa kilitler (dizin yazımı): İptal'de bunlar da silinir, sonraki üretim 15 dk beklemesin


def dizin_birlestir(hedef, kayitlar, cikar=()):
    """Ortak _dizin.json'a bu kayıtların birimlerini işler (başka bilgisayar da yazıyor olabilir: kısa kilit, tazeden oku).
    Diğer birimlerin kayıtları korunur; dosyası gerçekten silinmiş kayıtlar atılır. Birleşmiş dizini döndürür; ortak dizin
    okunamazsa ya da yazılamazsa (disk dolu, izin yok) None döndürür (sonraki birleştirmede yeniden denenir). cikar: listeden kaldırılacak birimler."""
    dk = sis(hedef) / '_dizin.kilit'; aldim = False
    for _ in range(120):
        if kilit_al(dk) is None:
            aldim = True; KISA_KILITLER.add(dk); break
        time.sleep(0.5)
    try:
        try:
            eski = dizin_oku(hedef)
        except OSError:
            return None
        islenen = {birim_of(x) for x in kayitlar} | set(cikar)
        yeni = [x for x in eski if birim_of(x) not in islenen and var_mi(hedef / x['yol'])] + list(kayitlar)
        try:
            for ad in (DIZIN_YEDEK, '_dizin.json'):
                yaz_atomik(sis(hedef) / ad, json.dumps(yeni, ensure_ascii=False, indent=1))
        except OSError:
            return None
        return yeni
    finally:
        if aldim:   # yalnız kendi aldığı kilidi siler (60 sn bekleyip alamadıysa başkasınınkine dokunmaz)
            sil(dk); KISA_KILITLER.discard(dk)


def uretilecekler(root, bl, hedef, anahtar, bicimler, max_mb, zorla=False, en_erken=0):
    """bl içinden ortak klasörde hazır olmayan (üretilmesi gereken) birimler. Yerel kopyadan önce: yalnız bunlar kopyalanır,
    hiçbiri yoksa kopyalama hiç yapılmaz. Ortak dizin okunamazsa hepsi (güvenli taraf). zorla + en_erken: sürdürülen
    yeniden üretim; o andan beri üretilenler hazır sayılır."""
    if zorla and not en_erken:
        return list(bl)
    try:
        dz = dizin_oku(hedef)
    except Exception:  # noqa: BLE001
        return list(bl)
    elle_e = elle_eskiyen(dz, anahtar == 'hizli')
    return [(b, u) for b, u in bl
            if b.relative_to(root).as_posix() in elle_e
            or not paylasilan_hazir(hedef, b.relative_to(root).as_posix(), ortak_imzalar(root, u, kabul_anahtarlari(anahtar)), bicimler, en_erken if zorla else 0, max_mb, dz, parca_imza(root, u))]


SEV = ('Acil', 'Öncelikli', 'İzle')


def degisim_isle(yeni, eski, zorla=False, cekim_fark=None):
    """Klasörün yeni dizin kayıtlarına "bu üretimde ne değişti" bilgisini ekler (Dizin'de rozetin altında açılır).
    Hiçbir şey değişmediyse (aynı kaynak, aynı sürüm/eşik, aynı bulgular) eski zaman korunur: rapor "yeni" görünmez."""
    if not yeni:
        return
    top = lambda ks, k: sum(x.get(k, 0) for x in ks)
    if not eski:
        d = {'tur': 'ilk', 'neden': 'İlk kez üretildi'}
    else:
        o = max(eski, key=lambda x: x.get('zaman', 0)); y = yeni[0]
        nedenler = []
        if o.get('ki') and o.get('ki') != y.get('ki'):
            fark = (y.get('n_is2') or 0) - (o.get('n_is2') or 0)
            nedenler += (fark_yazi(cekim_fark) if cekim_fark else []) or [f'{fark} yeni çekim eklendi' if fark > 0 else f'{-fark} çekim kaldırıldı' if fark < 0
                                                                          else 'bazı çekim dosyaları değişti']
        a_, b_ = o.get('im') or {}, y.get('im') or {}
        if a_ and b_:
            nedenler += [t for k, t in (('esik', 'eşikler değişti'), ('surum', 'program sürümü değişti')) if a_.get(k) != b_.get(k)]
        elif o.get('oi') != y.get('oi') and not nedenler:
            nedenler.append('eşikler, ayarlar ya da program sürümü değişti')
        if b_:
            nedenler += [{'liste': 'pano listesi (Excel) değişti', 'secim': 'çekimlerin panosu uygulamada seçildi'}[k]
                         for k in ad_degisen(o, b_) if k == 'secim' or o.get('ki') == y.get('ki')]   # klasör eklenince de liste imzası değişir: Excel değişti denmesin
        if not nedenler:
            nedenler.append('yeniden üretimi zorlandı' if zorla else 'eksik ya da hatalı dosya tamamlandı (Toparla)')
        once = {k: top(eski, k) for k in SEV + ('cekim', 'pano')}
        simdi = {k: top(yeni, k) for k in SEV + ('cekim', 'pano')}
        if once == simdi and o.get('ki') == y.get('ki') and o.get('oi') == y.get('oi') and not zorla and not (b_ and ad_degisen(o, b_)):
            for x in yeni:   # içerik aynı: rapor yeni sayılmaz
                x['zaman'] = o.get('zaman', x['zaman'])
                for k in ('pc', 'kullanici'):   # zaman kimin üretimiyse ad da onun (eski kayıtta yoksa boş kalır)
                    x[k] = o.get(k, '')
                if o.get('degisim'):
                    x['degisim'] = o['degisim']
            return
        d = {'tur': 'guncel', 'neden': '; '.join(nedenler), 'once': once, 'once_zaman': o.get('zaman')}
    for x in yeni:
        x['degisim'] = d


def kopya_kapsami(root, kapsamlar, gerek):
    """Yerel kopyaya alınacak klasörler (arşive göre göreli). Kapsam birimi (ya da üstünü) içeriyorsa birimin kendisi, yalnız
    bazı panoları seçildiyse o panolar: kopyadan yeniden kurulan birimler seçimle birebir aynı kalır."""
    ks = [(root / k).resolve() for k in (kapsamlar or [''])]
    out = []
    for b, uy in gerek:
        if any(b.resolve() == k or b.resolve().is_relative_to(k) for k in ks):
            out.append(b.relative_to(root).as_posix())
        else:
            out += [p.relative_to(root).as_posix() for p in uy]
    return list(dict.fromkeys(out))


def elle_eskiyen(dz, hizli=False):
    """Elle işaret konduğu (ya da geri alındığı) için raporu eskiyen birimler."""
    return set(elle_fark(dz, hizli))


def elle_fark(dz, hizli=False):
    """{birim: {sha, …}} — işareti rapora girenden farklı olan çekimler. Kayıttaki 'elle' = rapora giren hâli."""
    import elle
    E = elle.hepsi(hizli); kayit = {}
    for x in dz:
        kayit.setdefault(birim_of(x), {}).update(x.get('elle') or {})
    if not E and not any(kayit.values()):
        return {}
    out = {}
    for b, k in kayit.items():
        if F := {s for s, a in k.items() if s not in E or elle.anahtar(E[s]) != a}:
            out[b] = F
    for s, Y in elle.yollar(hizli).items():
        for y in Y:
            b = max((b for b in kayit if b == '.' or y.startswith(b + '/')), key=len, default=None)
            if b is not None and kayit[b].get(s) != elle.anahtar(E.get(s, [])):
                out.setdefault(b, set()).add(s)
    return out


def birim_of(x):   # dizin kaydının birimi (eski kayıtlarda 'birim' yok: ağaç yapısında yolun klasörü)
    return x.get('birim') or x['yol'].rsplit('/', 1)[0]


def bolum_klasorleri(x, mod):
    """Bölünmüş raporun bu dosyasındaki pano klasörleri (arşive göre); bilinmiyorsa None. 1.8.2 öncesi kayıtlarda alan yok:
    raporu bu bilgisayar ürettiyse ara klasördeki listeden okunur (liste raporla aynı üretimdense)."""
    if x.get('klasorler') is not None:
        return x['klasorler']
    if x.get('pc') not in (None, platform.node()):
        return None
    f = OUT / '_toplu' / mod / birim_ozeti(birim_of(x)) / f"b{x.get('bolum', 1)}" / 'kaynaklar.txt'
    try:
        return f.read_text(encoding='utf-8').splitlines() if 0 <= x.get('zaman', 0) - f.stat().st_mtime < 7200 else None
    except OSError:
        return None


def panonun_raporlari(L, yollar):
    """L: [(dizin kaydı, bölüm klasörleri ya da None)]. Pano klasörlerini içeren raporlar; bölünmüş raporda yalnız panonun
    bulunduğu dosyalar: [(kayıt, True)]. Bir bölümün içeriği bilinmiyorsa ya da pano hiçbirinde bulunamazsa o raporun bütün
    dosyaları (False) döner."""
    yollar = set(yollar); birimler = {}
    for x, k in L:
        birimler.setdefault(birim_of(x), []).append((x, k))
    # klasör iç içeyse en alttaki: fabrikanın kök raporu yalnız kökteki panoları içerir, alan klasörlerindekileri değil
    en_alt = {max((b for b in birimler if y == b or y.startswith(b + '/')), key=len, default=None) for y in yollar}
    out = []
    for G in (birimler[b] for b in birimler if b in en_alt):
        bu = [(x, k) for x, k in G if k is not None and yollar.intersection(k)]
        out += [(x, True) for x, _ in bu] if bu and all(k is not None for _, k in G) else [(x, False) for x, _ in G]
    return out


def ureten(x):   # raporu hangi bilgisayar (kullanıcı) üretti; 1.7.16 öncesi kayıtlarda bilinmez: ''
    return (x.get('pc') or '') + (f" ({x['kullanici']})" if x.get('pc') and x.get('kullanici') else '')


def bolum_siniri(mod, max_mb):
    """Bir PDF bölümüne en çok kaç çekim konur (dosya max_mb'ı aşmasın)."""
    return max(40, int(max_mb * 1e6 * 0.9 / BPS0[mod]))


def rapor_tahmini(gerek, root, dz, mod, max_mb):
    """Başlatmadan önce gösterilir: üretilecek dosya sayısı (üretimin kendi bölme kuralıyla) ve PDF'lerin toplam MB'ı.
    Boyut, klasörün önceki PDF'inin çekim başına MB'ından; ilk kez üretilecekse öteki klasörlerin ortancasından."""
    import statistics
    say = lambda d: len(klasor_listesi(d)[0])  # noqa: E731  ağda yeniden taranmaz: birimler'in az önce okuduğu liste
    mb, n = {}, {}
    for x in dz:
        if x.get('n_is2') and x['yol'].lower().endswith('.pdf'):
            k = birim_of(x); mb[k] = mb.get(k, 0) + x.get('mb', 0); n[k] = x['n_is2']
    oran = {k: mb[k] / n[k] for k in mb}
    orta = statistics.median(oran.values()) if oran else 0.11   # 0,11: 2026 arşivinde ölçülen ortanca (iki taramada da)
    B = [(b.relative_to(root).as_posix(), parcala(u, bolum_siniri(mod, max_mb), say)) for b, u in gerek]
    return {'dosya': sum(len(p) for _, p in B), 'mb': round(sum(c * oran.get(k, orta) for k, p in B for parca in p for _, c in parca))}


def parcala(uyeler, sinir, say=is2_say):
    """Üyeleri (pano klasörleri) bölmeden en çok ~`sinir` çekimlik eşit parçalara ayırır: [[(yol, çekim sayısı)]]."""
    ogeler = [(d, say(d)) for d in uyeler]
    ogeler = [(d, n) for d, n in ogeler if n]
    toplam = sum(n for _, n in ogeler)
    k = max(1, math.ceil(toplam / max(1, sinir)))
    hedef = toplam / k   # parçalar eşit büyüklükte olsun (son parça küçük kalmasın)
    parcalar, cur, top = [], [], 0
    for d, n in ogeler:
        if cur and top + n > hedef * 1.15 and len(parcalar) < k - 1:
            parcalar.append(cur); cur, top = [], 0
        cur.append((d, n)); top += n
    if cur:
        parcalar.append(cur)
    return parcalar


def main():
    t_bas = time.time()   # işin başı (yerel kopya ve hazırlık dahil): bitiş süresi bundan
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('kapsam', nargs='*', help='arşive göre grup ya da alan klasörü (boş: tüm arşiv)')
    try:   # arayüzde seçilen görüntü klasörü (ciktilar/_ayarlar.json); tahmin edilmez
        varsayilan = json.loads((AYAR).read_text(encoding='utf-8')).get('arsiv')
    except Exception:  # noqa: BLE001
        varsayilan = None
    ap.add_argument('--arsiv', default=varsayilan, help='termal görüntü klasörü (varsayılan: arayüzde seçilen)')
    ap.add_argument('--hedef', default='', help='rapor kökü (varsayılan: arşiv kökünde RAPORLAR; kaynak klasörlere dokunulmaz)')
    ap.add_argument('--tam', action='store_true', help='modelli tam analiz (varsayılan: hızlı tarama)')
    ap.add_argument('--ensemble', action='store_true', help='tam analizde tek model yerine 3 model birleşik (≈3 kat yavaş)')
    ap.add_argument('--eski-model', action='store_true', help='tam analizde önceki ana model')
    ap.add_argument('--sirasiz', action='store_true', help='tam analizde küçük sıra modelini çalıştırma')
    ap.add_argument('--max-mb', type=float, default=15, help='bir PDF en çok bu kadar olsun (MB); aşacaksa pano sınırından bölümlenir. 15: Gmail (25 MB, kodlama payıyla ≈18), Outlook.com (20) ve Exchange Online ekine sığar')
    ap.add_argument('--cihaz', default='oto', choices=('oto', 'gpu', 'intel', 'cpu'))
    ap.add_argument('--zorla', action='store_true', help='güncel olsa da yeniden üret')
    ap.add_argument('--excelsiz', action='store_true', help='Excel üretme, yalnız PDF')
    ap.add_argument('--pdfsiz', action='store_true', help='PDF üretme, yalnız Excel')
    ap.add_argument('--paralel', type=int, default=0, help='aynı anda işlenecek birim sayısı (0: çekirdek sayısına göre)')
    ap.add_argument('--yerel-kopya', action='store_true', help='çekimleri önce bu bilgisayara kopyala (ağdaki arşivde çok daha hızlı); '
                    'kopya ciktilar/_arsiv_kopya altında; saklanırsa sonraki üretimde yalnız değişenler kopyalanır (arayüz iş bitince siler)')
    ap.add_argument('--en-erken', type=float, default=0, help='--zorla ile: bu andan (Unix zamanı) sonra üretilmiş klasörler hazır '
                    'sayılır (Raporlar sekmesinde duraklatılan yeniden üretim işi Devam et ile sürerken biten klasörler baştan üretilmesin)')
    ap.add_argument('--liste-adi', default='', help='rapor listesinin adı: "Rapor listesi - <ad>.html" (boşsa Dizin.html)')
    ap.add_argument('--is-adi', default='', help='yerel çalışma klasörünün adı (Raporlar sekmesindeki işler ortak toplu üretimle karışmasın)')
    a = ap.parse_args()
    if not a.arsiv:
        raise SystemExit('Termal görüntü klasörü seçilmedi: uygulamada Ayarlar\'dan seçin ya da --arsiv verin.')
    if a.excelsiz and a.pdfsiz:
        raise SystemExit('PDF ve Excel ikisi birden kapatılamaz; en az biri seçilmeli.')
    bicim = [b for b, kapali in (('.pdf', a.pdfsiz), ('.xlsx', a.excelsiz)) if not kapali]   # ilki dizinde raporun ana dosyası
    root = pathlib.Path(a.arsiv).resolve()
    mod = 'tam' if a.tam else 'hizli'; anahtar = mod + ('+ens' if a.tam and a.ensemble else '')
    kok_r = pathlib.Path(a.hedef) if a.hedef else root / 'RAPORLAR'
    hedef = kok_r / ('Tam tarama' if a.tam else 'Hızlı tarama'); arsivin = kok_r.resolve() == root / 'RAPORLAR'   # yalnız bu arşivin raporları mı var
    if a.tam and not hedef.exists() and (kok_r / 'Tam analiz').is_dir():   # eski ad: hazır raporlar korunur, yeniden üretilmez
        try:
            (kok_r / 'Tam analiz').rename(hedef)
        except OSError:
            pass
    is_kok = OUT / '_toplu' / (a.is_adi or mod)
    # ortak analiz arşivi (bilgisayarlar arası; yalnız JSON): işçi süreçler ortam değişkeniyle alır (rapor_index.ortak_analiz)
    os.environ.setdefault('FLUKE_ORTAK_ANALIZ', str(sis(kok_r) / 'analiz_ortak'))   # arayüz verdiyse o (Rapor üret › klasörlere böl: çıktı yerel, depo ortak)
    try:   # öteki bilgisayarda yapılan pano seçimleri bu üretime de girsin (ortak klasör: analiz arşivinin yanı)
        import pano_secim
        pano_secim.esitle(pathlib.Path(os.environ['FLUKE_ORTAK_ANALIZ']).parent)
    except OSError:
        pass
    hedef.mkdir(parents=True, exist_ok=True)
    if a.liste_adi:   # listenin adı hedefte saklanır: sonradan yeniden yazılınca (dizin_tazele) da aynı ad
        la = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '-', a.liste_adi).strip(' .') or 'Seçim'
        sis(hedef).mkdir(exist_ok=True); (sis(hedef) / '_liste_adi.txt').write_text(la, encoding='utf-8')
    for d_ in (hedef, hedef.parent):   # eski düzendeki dağınık sistem dosyaları _sistem altına
        try:
            sistem_tasi(d_)
        except OSError:
            pass
    eski_k = eski_kilit(sis(hedef) / '_kilit.json')   # programın eski sürümü (klasör paylaşımını bilmez) çalışıyorsa beklenir
    if eski_k:
        print(f"KILITLI {eski_k.get('pc')} bilgisayarında {eski_k.get('kullanici', '')} programın eski sürümüyle çalıştırıyor "
              f"({eski_k.get('basla')} başladı); o bitince ya da o bilgisayar güncellenince başlatın.", flush=True)
        sys.exit(4)
    import atexit
    import platform
    (sis(hedef) / '_calisanlar').mkdir(parents=True, exist_ok=True); (sis(hedef) / '_kilit').mkdir(exist_ok=True)
    kf = sis(hedef) / '_calisanlar' / f'{platform.node()}_{os.getpid()}.json'   # bilgi: kim çalışıyor (engellemez; klasörler paylaşılır)
    kayit = {'pc': platform.node(), 'kullanici': os.environ.get('USERNAME', ''), 'pid': os.getpid(),
             'basla': time.strftime('%d.%m.%Y %H:%M'), 'basla_ts': time.time(), 'surum': program_surumu(),
             'mod': mod, 'kapsam': list(a.kapsam), 'zorla': a.zorla}
    kf.write_text(json.dumps(kayit, ensure_ascii=False), encoding='utf-8')
    tutulan = set()   # bu çalıştırmanın sahiplendiği klasör kilitleri
    atexit.register(lambda: [sil(f) for f in [kf, *tutulan]])
    nabiz_dur = threading.Event()
    terk = threading.Event()   # İş yönetiminde başka bilgisayar bu işi "terk edilmiş" saydı: ortak klasöre yazmadan durulur
    terk_f = terk_yolu(hedef, platform.node(), os.getpid())
    surenler = set()   # şu an işlenen klasörler (İş yönetiminde görünür)
    durum_k = {}

    def kayit_yaz():   # yaşam sinyali: içerik yeniden yazılır (değişiklik zamanını sunucu koyar; bilgisayar saat farkına dayanıklı)
        try:
            yaz_atomik(kf, json.dumps({**kayit, **durum_k, 'suren': sorted(surenler), 'nabiz': time.time()}, ensure_ascii=False))
        except OSError:
            pass

    def nabiz():   # kayıt ve klasör kilitleri canlı kalsın (başka bilgisayar bayat sanmasın). os.path.exists: Path.exists kopuk ağda hata verip bu döngüyü bitiriyordu
        while not nabiz_dur.wait(60):
            if os.path.exists(terk_f) and not terk.is_set():
                terk.set()
                durdur_koy(durdur)
                yaz('DEVRALINDI bu iş başka bilgisayarda "terk edilmiş" sayıldı; ortak klasöre yazmadan duruyor (biten klasörler yerinde)')
            kayit_yaz()
            for f in list(tutulan):
                try:   # klasör sahiplenmesi: içerik yeniden yazılır (sunucu saati)
                    yaz_atomik(f, f.read_text(encoding='utf-8'))
                except OSError:
                    pass
    threading.Thread(target=nabiz, daemon=True).start()
    try:
        eski_dizin = dizin_oku(hedef)
    except Exception:  # noqa: BLE001
        eski_dizin = []
    # arayüzün "Duraklat" isteği: yeni birim başlamaz, sürenler önbelleğe yazıp çıkar. Bilgisayara özel: ortak klasörde
    # başka bilgisayarın üretimini durdurmaz (15.12.2026'ya dek tek _durdur dosyası herkesi durduruyordu).
    durdur = durdur_yolu(hedef, platform.node())
    try:
        if durdur_yerel(durdur).stat().st_mtime < surec_dogumu(t_bas):
            durdur_yerel(durdur).unlink(missing_ok=True)
    except OSError:
        pass
    try:   # önceki çalıştırmadan kalan istek silinir; bu süreç açılırken basılan Duraklat kalır (dosya zamanı sunucunun saatidir)
        if durdur.stat().st_mtime - (simdi(sis(hedef)) - time.time()) < surec_dogumu(t_bas):
            durdur.unlink(missing_ok=True)
    except OSError:
        pass
    gun = [open(sis(hedef) / '_uretim_gunlugu.txt', 'a', encoding='utf-8')]
    kilit = threading.Lock()

    iptal_oldu = threading.Event()

    def yaz(m):
        if iptal_oldu.is_set() and not m.startswith('IPTAL'):   # iptalden sonra kapanan motorların hataları yazılmaz
            return
        line = time.strftime('%d.%m.%Y %H:%M:%S ') + m
        with kilit:
            print(line, flush=True)
            for _ in range(2):   # ortak klasördeki günlük: ağ koptuysa üretim durmasın (yerel günlük print ile tutuluyor); bağlantı gelince yeniden açılır
                try:
                    if gun[0] is None:
                        gun[0] = open(sis(hedef) / '_uretim_gunlugu.txt', 'a', encoding='utf-8')
                    gun[0].write(line + '\n'); gun[0].flush(); break
                except (OSError, ValueError):
                    g, gun[0] = gun[0], None
                    try:
                        g and g.close()
                    except (OSError, ValueError):
                        pass

    if os.name == 'nt':   # üretim sürerken bilgisayar uyku moduna geçmesin (ekran kapanabilir); süreç bitince kendiliğinden kalkar
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)   # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
        except Exception:  # noqa: BLE001
            pass
    iptal_f = is_kok / '_iptal'   # arayüzün "İptal et" isteği: hemen durulur, yarım klasörler ortak klasöre yazılmaz
    try:   # eski (önceki çalıştırmadan kalan) iptal isteği silinir; bu süreç başladıktan sonra basılan İptal kaybolmasın (22.12.2026)
        if iptal_f.stat().st_mtime < surec_dogumu(t_bas):
            iptal_f.unlink(missing_ok=True)
    except OSError:
        pass

    def iptal_izle():
        while not iptal_f.exists():
            time.sleep(1)
        iptal_oldu.set(); durdur_koy(durdur)
        try:
            n = len(dizin)
        except NameError:   # henüz kopyalama/hazırlık aşamasında
            n = 0
        yaz(f'IPTAL kullanıcı iptal etti; yarıda kalan klasörler ortak klasöre yazılmadı · {n} rapor hazır')
        for q in list(ALT_SURECLER):   # bu çalıştırmanın başlattığı süreçler (motorlar, kopyalama) ve onların alt süreçleri
            try:
                subprocess.run(['taskkill', '/T', '/F', '/PID', str(q.pid)], capture_output=True,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            except OSError:
                pass
        for f in [kf, *tutulan, *list(KISA_KILITLER), durdur, durdur_yerel(durdur), iptal_f]:
            sil(f)
        try:
            gun[0] and gun[0].close()
        except (OSError, ValueError):
            pass
        os._exit(6)
    threading.Thread(target=iptal_izle, daemon=True).start()
    bl = birimler(root, a.kapsam or [''], haric=[hedef.parent, hedef])
    y, kapali = okunamayanlar(root, bl)
    bl = birimler(root, a.kapsam or [''], haric=[hedef.parent, hedef]) if y is None else y
    kapali = {b.relative_to(root): n for b, n in kapali.items()}
    if a.yerel_kopya and bl:
        # yalnız üretilecek klasörler kopyalanır; hepsi ortak klasörde güncelse kopyalama yapılmaz
        gerek = uretilecekler(root, bl, hedef, anahtar, bicim, a.max_mb, a.zorla, a.en_erken)
        if not gerek:
            yaz(f'KOPYA gerekmedi: {len(bl)} klasörün hepsi ortak klasörde güncel')
        else:
            kk = kopya_kapsami(root, a.kapsam, gerek)
            if len(gerek) < len(bl):
                yaz(f'KOPYA yalnız üretilecek {len(gerek)} klasör (güncel olan {len(bl) - len(gerek)} klasör kopyalanmaz)')
            ayna = yerel_kopyala(root, kk, gerek, hedef, yaz, durum_k, kayit_yaz, mod)
            if ayna is None:
                sys.exit(5)
            if ayna != root:   # bundan sonra her şey yerel kopyadan okunur; göreli yollar, imzalar ve raporlar aynı kalır
                root = ayna
                bl = birimler(root, kk)
    # Birim başına iş büyük ölçüde tek çekirdekte (hizalama sonrası görsel çizimi, Edge ile PDF, Excel) yürüdüğünden
    # birimler paralel işlenir. 16 iş parçacığında 4, 8'de (ThinkPad T490s) 2 birim; her birime düşen hizalama işçisi de bölünür.
    cek = os.cpu_count() or 2
    par = max(1, min(a.paralel or max(1, min(4, cek // 4)), len(bl)))
    isci = max(1, min(6, cek // 2 // par))
    durum = {}
    try:   # bellek denetimi: yetmeyecekse uyarır (zayıf makinede yavaşlar, Windows sayfa dosyasına taşar); tam taramada bekci de düzeni ayarlar
        import psutil
        bos = psutil.virtual_memory().available / 1e9
        gerek = motor_bekcisi.gereken_gb(par, a.tam, isci)
        if bos < gerek:
            yaz(f'UYARI bellek az: boş {bos:.1f} GB, bu iş için ≈{gerek:.1f} GB önerilir (paralel={par}). Diğer programları kapatın; '
                'yine de çalışır ama yavaşlayabilir.')
    except Exception:  # noqa: BLE001
        pass
    yaz(f'BASLA mod={mod} birim={len(bl)} çekim={sum(is2_say(x) for _, uy in bl for x in uy)} paralel={par} yeniden_uret={"evet" if a.zorla else "hayır"} hedef={hedef}')
    for b, n in kapali.items():
        yaz(f'HATA {b}: klasörün bir bölümü okunamadı ({n}); raporu yenilenmedi, varsa eskisi duruyor')
    dizin, t0 = [], time.time()
    calisan = set()

    yerel = threading.local()   # her paralel kanalın kalıcı motoru (model bir kez yüklenir)
    isciler = []

    def motor_kapat(p):   # donan motor alt süreçleriyle (yardımcılar, Edge) kapatılır; okuyan kanal bunu motorun kapanması olarak görür
        import psutil
        try:
            agaci_kapat(psutil.Process(p.pid))
        except psutil.Error:
            pass

    def motor_bosalt():   # sıra bekleyen kanalın boş motoru: belleği geri verir, sonraki iş yeni motorla başlar
        p = getattr(yerel, 'p', None); yerel.p = None
        if p is not None:
            try:
                p.stdin.close(); p.wait(15)
            except Exception:  # noqa: BLE001
                p.kill()
    bekci = motor_bekcisi.Bekci(yaz, motor_kapat, par, bellek=a.tam and not a.paralel)   # --paralel elle verildiyse düzene dokunulmaz

    def isci_calistir(argv, log, ad):
        if not bekci.sira(lambda: durdur_var(durdur), motor_bosalt):
            return subprocess.CompletedProcess(argv, 3)
        p = getattr(yerel, 'p', None)
        if p is None or p.poll() is not None:
            p = yerel.p = subprocess.Popen([PY, '-X', 'utf8', str(ROOT / 'fluke_rapor.py'), '--isci-modu'], cwd=root,
                                           stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                           text=True, encoding='utf-8', errors='replace',
                                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            with kilit:
                isciler.append(p); ALT_SURECLER.append(p)
        dondu = False; bekci.gir(p, log, ad)
        try:
            p.stdin.write(json.dumps({'argv': argv, 'log': str(log)}, ensure_ascii=False) + '\n'); p.stdin.flush()
            for satir in p.stdout:   # kütüphanelerin doğrudan yazdıkları atlanır; yalnız SONUC satırı beklenir
                if satir.startswith('SONUC '):
                    return subprocess.CompletedProcess(argv, int(satir.split()[1]))
        except (OSError, ValueError):
            pass
        finally:
            dondu = bekci.cik()
        p.kill(); yerel.p = None   # motor çöktü ya da donduğu için kapatıldı: bu iş hata, sonraki iş yeni motorla
        with open(log, 'a', encoding='utf-8') as lf:
            lf.write('\nMotor donduğu için kapatıldı.\n' if dondu else '\nMotor beklenmedik biçimde kapandı (bellek yetmemiş olabilir).\n')
        return subprocess.CompletedProcess(argv, -1)

    ertelenen = []
    birlesmeyen = set()   # ortak dizine henüz yazılamamış klasörler: iş sonunda yeniden denenir
    hatali = set()   # bu çalıştırmada hata veren klasörler: iş sonunda kendiliğinden bir kez daha denenir

    def birim_kilidi(b):
        return sis(hedef) / '_kilit' / (birim_ozeti(b.relative_to(root).as_posix()) + '.json')

    def birim_isle(bi, b, uyeler):
        if durdur_var(durdur):
            return
        rel = b.relative_to(root)
        oi = ortak_imza(root, uyeler, anahtar); kabul = oi if a.zorla else ortak_imzalar(root, uyeler, kabul_anahtarlari(anahtar)); im = parca_imza(root, uyeler)

        def hazir_mi():
            en_erken = 0
            if a.zorla:   # yeniden üretimde: yalnız bu (ya da şu an süren ortak) çalıştırmada üretilenler kabul
                en_erken = min(t0, a.en_erken) if a.en_erken else t0
                for f in (sis(hedef) / '_calisanlar').glob('*.json'):
                    try:
                        x = json.loads(f.read_text(encoding='utf-8')) if simdi(f.parent) - f.stat().st_mtime < KILIT_OMUR else {}
                        if x and not (x.get('pc') == platform.node() and not pid_canli(x.get('pid', 0))):   # bitmiş süreç kaydı sayılmaz
                            en_erken = min(en_erken, x.get('basla_ts', t0))
                    except Exception:  # noqa: BLE001
                        pass
            hazir = paylasilan_hazir(hedef, rel.as_posix(), kabul, bicim, en_erken, a.max_mb, im=im)
            if hazir and rel.as_posix() in elle_eskiyen(hazir, mod == 'hizli'):
                hazir = None
            if hazir and a.zorla:   # teşhis: yeniden üretimde "hazır" sayıldıysa neden (hangi çalıştırmanın başlangıcı)
                yaz(f'NOT {rel}: yeniden üretimde hazır sayıldı (en_erken {time.strftime("%H:%M:%S", time.localtime(en_erken))}, bu iş {time.strftime("%H:%M:%S", time.localtime(t0))})')
            if hazir:   # başka bilgisayarda (ya da önceki çalıştırmada) üretilmiş, kaynaklar değişmemiş
                with kilit:
                    dizin.extend(hazir)
                yaz(f'TAMAM [{bi}/{len(bl)}] {rel} · güncel, ortak klasörde hazır (yeniden üretilmedi)')
            return bool(hazir)
        if hazir_mi():
            return ilerleme()
        kb = birim_kilidi(b)
        sahip = kilit_al(kb, {'birim': rel.as_posix(), 'mod': mod})
        if sahip:
            with kilit:
                ertelenen.append((bi, b, uyeler))
            yaz(f"BEKLE {rel}: {sahip.get('pc')} ({sahip.get('kullanici', '')}) bilgisayarında üretiliyor; bitince bakılacak"); return
        tutulan.add(kb); surenler.add(rel.as_posix())
        try:
            if hazir_mi():   # kilidi alana dek öteki bitirmiş olabilir
                return ilerleme()
            birim_uret(bi, b, uyeler, rel, oi, im)
            ilerleme()
            with kilit:
                benimki = [x for x in dizin if birim_of(x) == rel.as_posix()]
            if benimki and (terk.is_set() or os.path.exists(terk_f)):
                terk.set(); benimki = []
            if benimki:   # kilit kalkmadan ortak dizine: başka bilgisayar hemen "hazır" görsün
                birlesmeyen.add(rel.as_posix())
                if dizin_birlestir(hedef, benimki) is None:
                    yaz(f'UYARI {rel}: ortak rapor listesi okunamadı ya da yazılamadı; kayıt iş sonunda yeniden denenecek')
                else:
                    birlesmeyen.discard(rel.as_posix())
        finally:
            bekci.birak(); tutulan.discard(kb); surenler.discard(rel.as_posix())
            kilit_birak(kb)

    def ilerleme():   # bu çalıştırmanın canlı sayaçları (arayüz çalışırken gösterir): kendi kayıt dosyasına
        with kilit:
            c = {k: sum(x.get(k, 0) for x in dizin) for k in ('pano', 'cekim', 'Acil', 'Öncelikli', 'İzle')}
            c['rapor'] = len(dizin); c['uretilen'] = sum(1 for x in dizin if x.get('zaman', 0) >= t0)
            try:
                durum_k.update(ilerleme=c, cihaz=durum.get('cihaz', '')); kayit_yaz()
            except OSError:
                pass

    def birim_uret(bi, b, uyeler, rel, oi, im):
        kaynaklar = kaynak_dokum(root, uyeler)
        parcalar = parcala(uyeler, bolum_siniri(mod, a.max_mb))
        hd = hedef / rel; os.makedirs(uzun(hd), exist_ok=True)
        uretilen, eksik, kopya, bekleyen = [], False, [], []   # bölümler klasör bütün bitince birlikte ortak klasöre yazılır
        for pi, parca in enumerate(parcalar, 1):
            if durdur_var(durdur):
                return
            # ara klasör kısa ve sabit ad: derin klasör ağaçlarında Windows'un 260 karakter yol sınırına takılmasın
            wd = is_kok / birim_ozeti(rel.as_posix()) / (f'b{pi}' if len(parcalar) > 1 else '_')
            wd.mkdir(parents=True, exist_ok=True)
            (wd / '_duraklat').unlink(missing_ok=True)
            (wd / 'kaynaklar.txt').write_text('\n'.join(d.relative_to(root).as_posix() for d, _ in parca), encoding='utf-8')
            cmd = ['--liste', str(wd / 'kaynaklar.txt'), '--cikti', str(wd),
                   '--kok', str(root), '--kapsam', rel.as_posix(), '--cihaz', a.cihaz, '--isci', str(isci)] \
                + (['--parca', f'{pi}/{len(parcalar)}'] if len(parcalar) > 1 else []) \
                + (['--ensemble'] if a.tam and a.ensemble else [*(['--eski-model'] if a.eski_model else []), *(['--sirasiz'] if a.sirasiz else [])] if a.tam else ['--hizli']) + (['--zorla'] if a.zorla else []) \
                + (['--excelsiz'] if a.excelsiz else []) + (['--pdfsiz'] if a.pdfsiz else [])
            ts = time.time()
            with kilit:
                calisan.add(wd)
            r = isci_calistir(cmd, wd / 'uretim.log', str(rel) + (f' bölüm {pi}' if len(parcalar) > 1 else ''))
            with kilit:
                calisan.discard(wd)
            satirlar = (wd / 'uretim.log').read_text(encoding='utf-8', errors='replace').strip().splitlines()
            son = satirlar[-1:] or ['']
            ch = next((x[6:].replace(' (model zaten yüklü)', '') for x in satirlar if x.startswith('CIHAZ ')), None)
            if ch and not durum.get('cihaz'):   # modelin çalıştığı cihaz (ilk yeni analizde belli olur)
                durum['cihaz'] = ch; yaz('CIHAZ ' + ch)
            pdf = rapor_dosya(wd, bicim[0])   # ana dosya: PDF, PDF kapalıysa Excel
            if r.returncode == 3:
                yaz(f'DURDU {rel} bölüm {pi} (analizler önbellekte; yeniden başlatınca sürer)'); return
            if r.returncode != 0 or not pdf.exists():
                yaz(f'HATA {rel} bölüm {pi}: ' + ('bu bilgisayarın diskinde yer kalmamış; yer açıp yeniden deneyin' if '[Errno 28]' in son[0] else f'çıkış {r.returncode} · {son[0][:200]}')); eksik = True; hatali.add(rel); continue
            rm = (json_oku(wd / 'rapor.json') or {}).get('meta') or {}
            if rm.get('imza') == '':   # rapor eksik (çekim açılamadı) ya da PDF yazılamadı, duran önceki üretimin PDF'i: güncel diye yayımlanmasın
                yaz(f'HATA {rel} bölüm {pi}: ' + (f"{rm['eksik']} çekim açılamadı ya da analiz edilemedi (dosya başka programda açık, ağ koptu ya da ekran kartı hata verdi)" if rm.get('eksik') else 'PDF yazılamadı (dosya açık ya da Edge yanıt vermedi)'))
                eksik = True; hatali.add(rel); continue
            kopya.append([rapor_dosya(wd, ext) for ext in bicim if rapor_dosya(wd, ext).exists()])
            n = sum(x for _, x in parca); mb = pdf.stat().st_size / 1e6
            yaz(f'TAMAM [{bi}/{len(bl)}] {rel}' + (f' bölüm {pi}/{len(parcalar)}' if len(parcalar) > 1 else '')
                + f' · {n} çekim · {mb:.1f} MB · {time.time() - ts:.0f} s' + (' · güncel, yeniden üretilmedi' if 'güncel' in son[0] else '')
                + analiz_ozeti(son[0]) + next((f' · {x.split()[1]} bozuk çekim rapora girmedi' for x in satirlar if x.startswith('UYARI ') and 'rapora girmedi' in x), ''))
            try:
                m = json.loads((wd / 'rapor.json').read_text(encoding='utf-8'))
                c = {'Acil': 0, 'Öncelikli': 0, 'İzle': 0}
                for s_ in m['shots']:
                    for f in s_['findings']:
                        if not f.get('tekrar'):   # aynı cihazın öteki çekimdeki tekrarı sayılmaz
                            c[f['sev']] = c.get(f['sev'], 0) + 1
                bekleyen.append({'bicim': [f.suffix for f in kopya[-1]], 'bolum_dosyalari': [f.name for f in kopya[-1]], 'yol': (hd.relative_to(hedef) / pdf.name).as_posix(), 'birim': rel.as_posix(), 'grup': (rel.parts or (root.name,))[0], 'alan': (rel.parts or (root.name,))[-1], 'bolum': pi,
                                  'bolumler': len(parcalar), **({'klasorler': [d.relative_to(root).as_posix() for d, _ in parca]} if len(parcalar) > 1 else {}), 'pano': len({s_['panel'] for s_ in m['shots']}), 'cekim': len(m['shots']),
                                  'mb': round(mb, 1), 'max_mb': a.max_mb, 'oi': oi, 'im': im, 'elle': m['meta'].get('elle') or {}, 'zaman': time.time(), 'pc': kayit['pc'], 'kullanici': kayit['kullanici'], **dict(zip(('ki', 'n_is2'), kaynak_imza(root, uyeler))), **c})
            except Exception:  # noqa: BLE001
                pass
        # klasörün bütün bölümleri bitti: başkası devralmadıysa hepsi birlikte ortak klasöre (yarım klasör karışık kalmasın)
        if terk.is_set() or os.path.exists(terk_f):
            terk.set(); yaz(f'DEVRALINDI {rel}: başka bilgisayar devraldı, ortak klasöre yazılmadı'); return
        kb = birim_kilidi(b); k = kilit_oku(kb)   # uzun uyku ya da ağ kopması: kilit bayatlayıp başkasına geçmiş olabilir
        if (kilit_al(kb, {'birim': rel.as_posix(), 'mod': mod}) if k is None else k.get('pc') != '?' and (k.get('pc'), k.get('pid')) != (platform.node(), os.getpid())):
            yaz(f'BEKLE {rel}: bu arada başka bilgisayar üretmeye başlamış, ortak klasöre yazılmadı; bitince onun sonucu kullanılacak')
            with kilit:
                ertelenen.append((bi, b, uyeler))
            return
        for fs in kopya:
            for f in fs:
                if kopyala_atomik(f, hd / f.name):
                    uretilen.append(f.name)
                else:
                    yaz(f"HATA {rel}: {f.name} {getattr(KOPYA_NEDEN, 'metin', 'yazılamadı')}"); eksik = True; hatali.add(rel)
        yeni_k = [{k: v for k, v in x.items() if k != 'bolum_dosyalari'} for x in bekleyen
                  if all(n in uretilen for n in x['bolum_dosyalari'])]
        eski_k = [x for x in eski_dizin if birim_of(x) == rel.as_posix()]
        if eksik and uretilen and eski_k and not yeni_k:   # dosyaların bir bölümü yenilendi (ör. Excel açıktı): eski kayıt artık onları anlatmıyor, eşik geri alınınca güncel görünmesin
            dizin_birlestir(hedef, [{**x, 'oi': ''} for x in eski_k])
        yazilamayan = []   # bir bölüm yazılamadıysa (ör. birinde açık) eski dosyası ve kaydı durur, bulguları sayılardan düşmez; imzasız olduğu için sonraki üretimde yenilenir
        if eksik and yeni_k and eski_k:
            if {x.get('bolumler', 1) for x in eski_k} == {len(parcalar)}:
                yazilamayan = [{**x, 'oi': ''} for x in eski_k if x.get('bolum', 1) not in {y['bolum'] for y in yeni_k}]
            else:   # bölünme değişti: yarım yeni liste yerine eskisi kalır
                yazilamayan, yeni_k = [{**x, 'oi': ''} for x in eski_k], []
        eski_ad = set() if arsivin else eski_dosyalar(hedef, rel.as_posix(), eski_k, kaynaklar)
        degisim_isle(yeni_k, eski_k, a.zorla, dokum_fark(hedef, rel.as_posix(), max(eski_k, key=lambda x: x.get('zaman', 0)).get('ki'), kaynaklar) if eski_k else None)
        if yeni_k:
            try:
                oteki = set() if arsivin else oteki_raporlar(hedef, rel.as_posix()) | ({pathlib.PurePosixPath(x['yol']).stem for x in eski_k} - eski_ad)
            except OSError:
                oteki = {pathlib.PurePosixPath(x['yol']).stem for x in eski_k} - eski_ad
            dokum_yaz(hedef, rel.as_posix(), yeni_k[0].get('ki'), kaynaklar, oteki - {pathlib.PurePath(n).stem for n in uretilen})
        with kilit:
            dizin.extend(yazilamayan + yeni_k)
        if not uretilen or eksik:   # bir bölüm üretilemediyse eski dosyalar silinmez (eski bölüm, yenisi gelene dek kalsın)
            return
        for f in hd.iterdir():   # bu birimin eski (artık üretilmeyen) çıktıları: bölüm sayısı değiştiyse vb.
            if f.is_file() and f.suffix in bicim and f.name not in uretilen and (program_adi(f.stem) if arsivin else f.stem in eski_ad):   # kapalı biçimin, ortak klasörde öteki arşivin ve kullanıcının kendi dosyalarına dokunulmaz
                try:
                    f.unlink()
                except OSError:   # birinde açık: yeni raporlar yine listeye girer, kalan dosyayı Toparla kaldırır
                    yaz(f'UYARI {rel}: eski {f.name} silinemedi (birinde açık olabilir); yeni raporlar yazıldı')

    def gozcu():   # durdurma istenince çalışan fluke_rapor süreçlerine duraklatma bayrağı bırakır
        goruldu = False
        while not biten.is_set():
            if durdur_var(durdur):
                if not goruldu:
                    goruldu = True; yaz('DURAKLAT isteği alındı; süren çekimler bitince durulur')
                with kilit:
                    for wd in calisan:
                        (wd / '_duraklat').touch()
            if a.tam and not durum.get('cihaz'):   # model yüklenince cihaz hemen görünsün (klasörün bitmesi beklenmez)
                with kilit:
                    sur = list(calisan)
                for wd in sur:
                    try:
                        ch = next((x[6:].replace(' (model zaten yüklü)', '').strip() for x in (wd / 'uretim.log').read_text(encoding='utf-8', errors='replace').splitlines()
                                   if x.startswith('CIHAZ ')), None)
                    except OSError:
                        ch = None
                    if ch and not durum.get('cihaz'):
                        durum['cihaz'] = ch; yaz('CIHAZ ' + ch); break
            biten.wait(2)
    biten = threading.Event()
    threading.Thread(target=gozcu, daemon=True).start(); bekci.basla()
    with cf.ThreadPoolExecutor(par) as ex:
        for bk, fu in [(b, ex.submit(birim_isle, bi, b, uy)) for bi, (b, uy) in enumerate(bl, 1)]:
            try:
                fu.result()
            except Exception as e:  # noqa: BLE001  (klasör adıyla: arayüz hatalı klasörü gösterip yeniden deneyebilsin)
                yaz(f'HATA {bk.relative_to(root)}: {e!r}'[:300]); hatali.add(bk.relative_to(root))
        while ertelenen and not durdur_var(durdur):   # başka bilgisayarın üretmekte olduğu klasörler: bitince ortak sonuç kullanılır
            sira, ertelenen[:] = list(ertelenen), []
            bos = [x for x in sira if kilit_oku(birim_kilidi(x[1])) is None]
            for x in sira:
                if x not in bos:
                    ertelenen.append(x)
            for x in bos:
                try:
                    birim_isle(*x)
                except Exception as e:  # noqa: BLE001
                    yaz(f'HATA {x[1].relative_to(root)}: {e!r}'[:300]); hatali.add(x[1].relative_to(root))
            if ertelenen and len(ertelenen) == len(sira):
                time.sleep(15)
        # Kendiliğinden toparlama: hata veren klasörler (çoğu geçici: dosya o an açık, ağ kısa koptu, motor çöktü)
        # sırayla bir kez daha denenir; kullanıcının ayrıca Toparla'ya basması gerekmesin. Düzelen "DUZELDI" ile yazılır.
        if hatali and not durdur_var(durdur) and not iptal_oldu.is_set():
            tekrar = [(bi, b, uy) for bi, (b, uy) in enumerate(bl, 1) if b.relative_to(root) in hatali]
            hatali.clear()
            yaz(f'YENIDEN {len(tekrar)} hatalı klasör kendiliğinden bir kez daha deneniyor')
            time.sleep(5)
            for bi, b, uy in tekrar:
                if durdur_var(durdur):
                    break
                with kilit:   # ilk denemeden kalan (ortak dizine yazılamamış) kayıtlar çift sayılmasın
                    dizin[:] = [x for x in dizin if birim_of(x) != b.relative_to(root).as_posix()]
                try:
                    birim_isle(bi, b, uy)
                except Exception as e:  # noqa: BLE001
                    yaz(f'HATA {b.relative_to(root)}: {e!r}'[:300]); hatali.add(b.relative_to(root))
                if b.relative_to(root) not in hatali:
                    yaz(f'DUZELDI {b.relative_to(root)}')
    biten.set(); bekci.dur()
    for p in isciler:   # kalıcı motorlar: stdin kapanınca kendiliğinden biter
        try:
            p.stdin.close(); p.wait(15)
        except Exception:  # noqa: BLE001
            p.kill()
    durduruldu = durdur_var(durdur)
    durdur_kaldir(durdur)
    if terk.is_set() or os.path.exists(terk_f):
        yaz(f'DURDURULDU (başka bilgisayar devraldı) {len(dizin)} rapor · {(time.time() - t_bas) / 60:.0f} dk'); return
    # yalnız yazılamamış olanlar: hepsi yeniden yazılınca, bu arada başka bilgisayarda yenilenen raporun kaydı eskisine dönüyordu (28.12.2026)
    tum = dizin_birlestir(hedef, [x for x in dizin if birim_of(x) in birlesmeyen])
    if tum is None:   # ağ: ortak dizin okunamadı; eksik bir dizinle eskisinin üstüne yazılmaz
        yaz('UYARI ortak rapor listesi okunamadı ya da yazılamadı (ağ, izin ya da dolu disk); Dizin.html bu kez güncellenmedi (raporlar yerinde, sonraki çalıştırmada düzelir)')
    else:
        dizin = tum; dizin_html(hedef, dizin, mod, (time.time() - t_bas) / 60, len(bl), par)
    try:   # yarıda kesilen kopyalamaların artıkları (<ad>.yaziliyor): 1 saatten eskiyse silinir (yalnız çöp, rapor sayılmaz)
        esik_t = simdi(hedef) - 3600
        for f in hedef.rglob('*.yaziliyor'):
            if f.stat().st_mtime < esik_t:
                f.unlink(missing_ok=True)
    except OSError:
        pass
    yaz(('DURDURULDU' if durduruldu else 'BITTI') + f' {len(dizin)} rapor · {(time.time() - t_bas) / 60:.0f} dk'
        + (f' (kopyalama dahil; üretim {(time.time() - t0) / 60:.0f} dk)' if t0 - t_bas > 60 else ''))


# Dizin.html: başlığa tıklayınca sıralar (ilk tık: metin artan, sayı azalan; ikinci tık ters). Görünüm aynı kalır.
SIRALA_JS = ('<script>(()=>{const t=document.getElementById("dz"),H=[...t.rows[0].cells],C=new Intl.Collator("tr",{numeric:true});'
             'H.forEach((h,i)=>{h.insertAdjacentHTML("beforeend","<span class=ok>\u25B2\u25BC</span>");h.title="Sırala";h.onclick=()=>{'
             'const R=[...t.rows].slice(1),v=r=>r.cells[i].dataset.s||r.cells[i].textContent.trim(),say=R.every(r=>/^[\\d.,·]*$/.test(v(r))),'
             'n=r=>parseFloat(v(r).replace(",","."))||0,y=h.getAttribute("aria-sort")?(h.getAttribute("aria-sort")==="ascending"?-1:1):(say?-1:1);'
             'R.sort((a,b)=>y*(say?n(a)-n(b):C.compare(v(a),v(b))));R.forEach(r=>t.tBodies[0].appendChild(r));'
             'H.forEach(x=>{x.removeAttribute("aria-sort");x.querySelector(".ok").textContent="\u25B2\u25BC"});'
             'h.setAttribute("aria-sort",y>0?"ascending":"descending");h.querySelector(".ok").textContent=y>0?"\u25B2":"\u25BC"}})})()</script>')


# "Gördüm": rozetler bu bilgisayarda (tarayıcı belleği) soluklaşır; rapor dosyalarına dokunulmaz
GORDUM_JS = ('<script>(()=>{const K="dz_gordum_MOD";let G={};try{G=JSON.parse(localStorage.getItem(K)||"{}")}catch(e){}'
             'const kaydet=()=>{try{localStorage.setItem(K,JSON.stringify(G))}catch(e){}};'
             'const uygula=()=>document.querySelectorAll("tr.y").forEach(r=>r.classList.toggle("gor",!!G[r.dataset.k]));'
             'document.querySelectorAll("tr.y .gr").forEach(b=>b.onclick=()=>{const r=b.closest("tr");G[r.dataset.k]=1;kaydet();'
             'r.querySelector("details").open=false;uygula()});'
             'const h=document.getElementById("grh");if(h)h.onclick=()=>{document.querySelectorAll("tr.y").forEach(r=>G[r.dataset.k]=1);kaydet();uygula()};'
             'uygula()})()</script>')
DIZIN_SURUM = 'd7'   # Dizin.html biçimi; değişince arayüz eski dizin sayfalarını kendiliğinden yeniden yazar


def son_uretim_basi(hedef, dizin):
    """Son üretimin başladığı an: en yeni raporun zamanından önceki son BASLA (ortak günlükten). Bulunamazsa en yeni raporun
    zamanından 1 sn önce. Bu andan sonra üretilen raporlar Dizin'de "yeni" diye işaretlenir."""
    son = max((x.get('zaman', 0) for x in dizin), default=0)
    if not son:
        return None
    bas = None
    try:
        for x in (sis(hedef) / '_uretim_gunlugu.txt').read_text(encoding='utf-8', errors='replace').splitlines():
            if ' BASLA ' in x:
                t = time.mktime(time.strptime(x[:19], '%d.%m.%Y %H:%M:%S'))
                if t <= son:
                    bas = t
    except (OSError, ValueError):
        pass
    return bas if bas is not None else son - 1


def dizin_dosyasi(hedef):
    """Rapor listesinin dosyası. Toplu üretimde 'Dizin.html'. Rapor üret › klasörlere böl işlerinde (21.12.2026) işin adıyla
    'Rapor listesi - <ad>.html': birkaç işin çıktısı elle tek yerde toplanınca listeler birbirinin üstüne yazılmasın."""
    try:
        ad = (sis(hedef) / '_liste_adi.txt').read_text(encoding='utf-8').strip()
    except OSError:
        ad = ''
    return pathlib.Path(hedef) / (f'Rapor listesi - {ad}.html' if ad else 'Dizin.html')


def dizin_tazele(hedef, mod, zorla=False):
    """Dizin.html ortak dizinden eskiyse (ya da eski biçimdeyse) yeniden yazar; arşiv taranınca / sekme açılınca çağrılır."""
    df, hf = sis(hedef) / '_dizin.json', dizin_dosyasi(hedef)
    try:
        if not df.exists():
            return False
        if not zorla and hf.exists() and hf.stat().st_mtime >= df.stat().st_mtime:
            with open(hf, encoding='utf-8', errors='replace') as f:
                if f'content="{DIZIN_SURUM}"' in f.read(600):
                    return False
        dizin_html(hedef, dizin_oku(hedef), mod)
        return True
    except OSError:
        return False


def dizin_html(hedef, dizin, mod, sure_dk=None, birim=None, par=None):
    """RAPORLAR/<mod>/Dizin.html: tüm raporların tek sayfalık listesi (bağlantılı, seviye sayılarıyla)."""
    import html
    e = html.escape
    bas = son_uretim_basi(hedef, dizin)
    son_k = [d for d in dizin if bas and d.get('zaman', 0) >= bas and d.get('degisim')]   # eski kayıtlarda bilgi yok: işaretlenmez
    if son_k and all(d['degisim'].get('tur') == 'ilk' for d in son_k) and len(son_k) == len(dizin):
        son_k = []   # dizin baştan kuruldu (ilk üretim): her satırı "yeni" diye işaretlemek göz yorar
    isaret = {id(d) for d in son_k}
    yeni = len(son_k)
    renk = {'Acil': '#c62828', 'Öncelikli': '#ef6c00', 'İzle': '#f9a825'}
    rows = []
    for d in sorted(dizin, key=lambda x: (x['grup'], x['alan'], x['bolum'])):
        cells = ''
        for k in ('Acil', 'Öncelikli', 'İzle'):
            yazi = '#8a6100' if k == 'İzle' else renk[k]
            st = f'background:{renk[k]}22;color:{yazi};font-weight:700' if d[k] else 'color:#bbb'
            cells += f'<td class="c" style="{st}">{d[k] or "·"}</td>'
        ad = e(d['alan']) + (f' · part {d["bolum"]}/{d["bolumler"]}' if d['bolumler'] > 1 else '')
        y = id(d) in isaret   # son üretimde güncellendi / ilk kez üretildi
        rozet = ''
        if y:
            dg = d['degisim']; ilk = dg.get('tur') == 'ilk'
            ic = f'<div>{e(dg.get("neden", ""))}</div>'
            if not ilk and dg.get('once'):
                o = dg['once']; oz = time.strftime('%d.%m.%Y %H:%M', time.localtime(dg['once_zaman'])) if dg.get('once_zaman') else 'önceki'
                ic += (f'<div class="dgk">Önceki rapor ({oz}) → bu rapor: '
                       + ' · '.join(f'{k} {o.get(k, 0)}→{d.get(k, 0)}' for k in SEV if o.get(k, 0) or d.get(k, 0))
                       + f' · çekim {o.get("cekim", 0)}→{d.get("cekim", 0)}</div>')
            ic += '<button type="button" class="gr">Gördüm</button>'
            rozet = (f'<details class="dg"><summary class="yn{" ilk" if ilk else ""}" title="{"İlk kez üretildi" if ilk else "Son üretimde güncellendi"}'
                     f' · ne değiştiğini görmek için tıklayın">●</summary>{ic}</details>')
        rows.append(f'<tr{" class=y" if y else ""} data-k="{e(d["yol"])}|{d.get("zaman", 0):.0f}"><td>{e(d["grup"])}</td><td><a href="{e(d["yol"])}">{ad}</a>{rozet}</td><td class="c">{d["pano"]}</td>'
                    f'<td class="c">{d["cekim"]}</td>{cells}<td class="c">{d["mb"]}</td>'
                    f'<td data-s="{d.get("zaman", 0):.0f}" style="white-space:nowrap">{time.strftime("%d.%m.%Y %H:%M", time.localtime(d["zaman"])) if d.get("zaman") else ""}'
                    + (f'<div style="color:#626a77;font-size:12px">{e(ureten(d))}</div>' if ureten(d) else '') + '</td></tr>')
    baslik = 'Tam tarama (modelli)' if mod == 'tam' else 'Hızlı tarama'
    hf = dizin_dosyasi(hedef)
    if hf.name != 'Dizin.html' and (hedef / 'Dizin.html').is_file():   # aynı işin eski adlı listesi (bu sürümden önce yazılmış)
        try:
            (hedef / 'Dizin.html').unlink()
        except OSError:
            pass
    yaz_atomik(hf,
        f'<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="dizin-surum" content="{DIZIN_SURUM}"><title>Termal raporlar — ' + baslik + '</title><style>'
        'body{font:14px/1.45 system-ui,Segoe UI,Arial,sans-serif;color:#1b1e24;margin:24px auto;max-width:1000px;padding:0 16px}'
        'table{border-collapse:collapse;width:100%}th,td{border:1px solid #d5d9e0;padding:5px 8px}th{background:#f5f6f8}'
        '.c{text-align:center;font-variant-numeric:tabular-nums}a{color:#1a5fb4;text-decoration:none}'
        'th{cursor:pointer;user-select:none;white-space:nowrap}th .ok{display:inline-block;width:12px;margin-left:3px;font-size:10px;opacity:.35}'
        'th[aria-sort] .ok{opacity:1}'
        'table.top{table-layout:fixed;width:100%;max-width:720px;margin:0 0 18px;border-radius:10px;overflow:hidden}'
        'table.top th{cursor:default;text-align:center;font-weight:600;padding:6px 4px}'
        'table.top td{text-align:center;font-size:24px;font-weight:700;padding:10px 4px;font-variant-numeric:tabular-nums}'
        '.yn{display:inline-block;margin-left:6px;color:#1a5fb4;font-size:11px;line-height:1;vertical-align:1px;cursor:pointer}.yn.ilk{color:#2e7d32}'
        '.dg{display:inline}.dg summary{list-style:none}.dg summary::-webkit-details-marker{display:none}'
        '.ust{display:flex;flex-wrap:wrap;gap:6px 18px;align-items:center;margin:0 0 18px}.ust table.top{margin:0;flex:1 1 480px}'
        '.lej{font-size:12px;color:#626a77;line-height:1.7}.lej b{font-weight:400}'
        '.dg[open]>div,.dg[open]>button{display:block;margin:4px 0 2px;color:#3d4450;font-size:13px}.dgk{color:#626a77}'
        '.gr,.grh{border:1px solid #c5ccd6;background:#fff;border-radius:6px;padding:1px 8px;font:inherit;font-size:12px;cursor:pointer;color:#1b1e24}'
        'tr.y.gor .yn{color:#c5ccd6}tr.y.gor .gr{display:none!important}'
        'body.sd #dz tr:not(.y):not(:first-child){display:none}.sd-l{display:inline-flex;gap:6px;align-items:center;margin-left:10px;cursor:pointer;color:#1b1e24}'
        '</style></head><body>'
        f'<div style="color:#626a77">Termal raporlar · {baslik}</div><h1 style="margin:2px 0 4px">Rapor listesi</h1>'
        f'<div style="color:#626a77;margin-bottom:14px">Güncelleme {time.strftime("%d.%m.%Y %H:%M")}'
        + (f' · son çalıştırma {sure_dk:.0f} dk ({birim} klasör, {par} paralel)' if sure_dk is not None else '') + '</div>'
        + (f'<div style="margin:-6px 0 14px;color:#626a77">Son üretimde ({time.strftime("%d.%m.%Y %H:%M", time.localtime(bas))}) '
           f'<b style="color:#1a5fb4">{yeni}</b> rapor güncellendi'
           + ('<label class="sd-l"><input type="checkbox" onchange="document.body.classList.toggle(\'sd\',this.checked)"> Yalnız değişenler</label>'
              ' <button type="button" class="grh" id="grh">Hepsini gördüm</button>' if yeni else '')
           + '</div>' if bas else '')
        # toplamlar: tek satırlık tablo, eşit sütunlar, sayılar ortalı (seviyeler kendi renginde)
        + '<div class="ust"><table class="top"><tr>'
        + ''.join(f'<th style="{st}">{ad}</th>' for ad, st in (('Rapor', ''), ('Pano', ''), ('Çekim', ''),
                  ('Acil', f'background:{renk["Acil"]};color:#fff'), ('Öncelikli', f'background:{renk["Öncelikli"]};color:#fff'),
                  ('İzle', f'background:{renk["İzle"]};color:#fff')))
        + '</tr><tr>' + ''.join(f'<td style="color:{rk if v else "#bbb"}">{v:,}</td>'.replace(',', '.') for v, rk in (
            (len(dizin), '#1b1e24'), (sum(d['pano'] for d in dizin), '#1b1e24'), (sum(d['cekim'] for d in dizin), '#1b1e24'),
            (sum(d.get('Acil', 0) for d in dizin), renk['Acil']), (sum(d.get('Öncelikli', 0) for d in dizin), renk['Öncelikli']),
            (sum(d.get('İzle', 0) for d in dizin), '#8a6100'))) + '</tr></table>'
        + ('<div class="lej"><b style="color:#1a5fb4">●</b> son üretimde güncellendi<br><b style="color:#2e7d32">●</b> ilk kez üretildi<br>'
           '<b style="color:#c5ccd6">●</b> görüldü<br>Noktaya tıklayınca ne değiştiği görünür.</div>' if yeni else '') + '</div>'
        '<table id="dz"><tr><th>Grup</th><th>Alan</th><th>Pano</th><th>Çekim</th>'
        + ''.join(f'<th style="background:{renk[k]};color:#fff">{k}</th>' for k in ('Acil', 'Öncelikli', 'İzle'))
        + '<th>Boyut (MB)</th><th>Üretildi</th></tr>' + ''.join(rows) + '</table>' + SIRALA_JS + GORDUM_JS.replace('MOD', mod) + '</body></html>')


if __name__ == '__main__':
    main()
