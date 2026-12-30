"""ThermalReporter — analiz önbelleği ve SQLite indeksi (05.12.2026).

Kurgu ("bir kez analiz et, çok kez raporla"):
  - dosya   : arşivdeki her IS2 → (boyut, değişme zamanı) ile tanınır; SHA-256, pano kimliği/adı, tarih.
              Boyut ve zaman değişmediyse dosya yeniden okunmaz (artımlı tarama). Yalnız seçili arşiv; ötekiler dosya_diger'de.
  - analiz  : SHA başına bir analiz (model + analiz sürümüyle). Ayrıntılar ve temel görseller önbellek klasöründe:
              ciktilar/onbellek/<sha[:2]>/<sha>/{analiz.json, v.jpg (görünür), k.jpg (kamera ekranı), t.jpg (termal)}.
              Aynı bayttaki "(2)" kopyalar aynı SHA'yı paylaşır, bir kez analiz edilir.
  - olcum   : eleman ölçümleri ve bulgular (arama için düz tablo; eşik değişince yeniden yazılır).
  - rapor / rapor_oge : üretilen raporlar ve içerdikleri çekimler (durum ekranı: raporlandı mı?).
  - notlar  : inceleme modunda kullanıcının işaretlediği sorunlar (hizalama yanlış, eksik eleman …).
Kritiklik analizde değil rapor anında hesaplanır; eşik tablosu değişince IS2 dosyalarına tekrar dokunulmaz.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import pathlib
import threading
import platform
import random
import re
import sqlite3
import time
import unicodedata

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
# Tam taramada kullanılan modeller: adları yalnız burada yazar. Dosyaları depoda gelir.
ANA_MODEL = 'T_final'          # fotoğrafta her cihazı tek tek bulur
ESKI_MODEL = 'T_tam'           # 1.18'e kadarki ana model: Ayarlar › Önceki tanıma modelini kullan (--eski-model)
SIRA_MODELI = 'S_tam_n640'     # ana modelin boş bıraktığı yerdeki sıkışık sıralar (Ayarlar › Sıkışık sıraları da ara)
EKRAN_SINIR = {'vfd': .5, 'busbar': .5, 'socket': .5}   # kamera ekranında türün en düşük güveni: altındaki sürücü ve baraların çoğu kablo, kenar ya da yazı, prizlerin çoğu düğme ya da şalterdi (29.12.2026, gözle)
EKRAN_MODELI = 'X_duz_n'       # yalnız fotoğraf termale oturmadığında: cihazları kameranın kendi ekranında bulur
UCLU = ('A_v12_tum', 'A_v13L', 'A_v15')   # "3 model birleşik": 1.8.15'e kadarki model ve yalnız eğitim makinesindeki iki model


def model_yolu(ad):
    return f'models/runs/{ad}/weights/' + ('best.pt' if ad in UCLU else 'last.pt')


MODEL_DOSYALARI = [*map(model_yolu, (ANA_MODEL, ESKI_MODEL, SIRA_MODELI, EKRAN_MODELI)), 'models/sira_sayac.pt']   # programla birlikte gelenler (.pt: ekran kartıyla çalışırken)
MODEL_DOSYALARI += [str(m)[:-3] + '.onnx' for m in MODEL_DOSYALARI]   # işlemcide kullanılanlar; model değişince tools/onnx_cevir.py üretir


def model_anahtari(hizli=False, ensemble=False, sira=True, eski=False):
    """Rapor ve analiz anahtarındaki model bölümü (fluke_rapor.main ve arayüz aynı metni kullanır)."""
    return 'hizli' if hizli else '+'.join(UCLU) if ensemble else (ESKI_MODEL if eski else ANA_MODEL) + ('+sira' if sira else '')


# ANALIZ_SURUM: çekim analizini (hizalama, tespit, sıcak nokta) değiştiren her değişiklikte artırılır → önbellek yeniden.
# RAPOR_SURUM: rapordaki içeriği ya da görünümü (PDF/Excel/HTML düzeni, sınıflama, bulgu metinleri) değiştiren her
# değişiklikte artırılır → raporlar yeniden üretilir. Yalnız arayüz / hız / toplu üretim değişikliklerinde artırılmaz.
ONCEKI_ANALIZLER = ('a16-2026-12-29', 'a15-2026-12-29', 'a14-2026-12-29', 'a13-2026-12-29')   # bu sürümde aynı çıkacak sonuçları (Index._ayni) yeniden hesaplanmadan taşınır
TAM_TASINIR = True   # tam taramanın değişmeyen çekimleri de taşınır mı (Index.tasi)
ANALIZ_SURUM = 'a17-2026-12-30'   # a17: ısıya oturmuş ama kaymış fotoğraf kamera ekranı üzerinden düzeltilir; a16: bara ve priz de; a15: kamera ekranında güveni düşük sürücü kutusu alınmaz; a14: sıcak nokta listesi 30'da kesilmez; a13: oturmayan fotoğraf dik çevrilip onda da cihaz aranır, aranan alanın kenarına oturan fotoğrafın yeri denetlenir; a12: kaymış fotoğraf kamera ekranı üzerinden düzeltilir ya da yeri geri alınır, sıra kutusu cihazlar arasındaki boş yere bölünür; a11: fotoğraf oturmayınca kamera ekranındaki yer dosyadaki bilgiyle de bulunur; a10: kameranın bilinen bozuk pikseli onarılır (1.14.0'da kaldırıldı: yalnız birkaç İzle satırı etkileniyor, sürüm bilerek artırılmadı; eskiler yeni modelle yenilenir); a9: yeni ana model (her cihaz tek tek), sıra modeli, kamera ekranı modeli; a8: üçüncü deneme (hiza_ek: epipolar/karanlık/bulanık/düz termal); a7: ikinci denemede iç bölge kapısı (M4_CORE); a6: hizalamada tanıklı ikinci deneme + bozuk sensör satırı onarımı; a3: tepe ↔ eleman sıcak bölge; a4: sahipsiz tepe sıra kutusuna; a5: hizalama varyant D (yeniden analiz gerekir)
RAPOR_SURUM = 'r29-2026-12-30'   # r29: peş peşe iki çekimde de uyarı veren cihaz bir kez sayılır; r28: çekimin bütün notları yazılır, sayfadan taşan satır kesilmez; r27: sıcak nokta içinde durduğu cihaza yazılır; sırada elle seviye verilen nokta öteki sıcak noktayı gizlemez; önemli notlar PDF'te kesilmez; r26: elemana bağlanamayan sıcak nokta (S1 …) fotoğrafta da halkalı; hiç eşleşmeyen çekimde kamera ekranı değil fotoğraf gösterilir; r25: "elemanlar eşleştirilemedi" yazısı; r24: sıra satırı kısaldı, kamera ekranının nedeni yazılır; r23: ısıya oturmayan fotoğrafın yerine kamera ekranı gösterilir; r21: cihazdan sıcak kablonun derecesi Tmax'ın altında da yazar; r20: o satırda "(elle işaretlendi)"; r19: elle pano dışı işaretlenen yerler tek kısa satırda; r18: konumu kesin olmayan çekimin bulgularında uyarı, zayıf kanıtlı hizalamada 'Hizalama şüpheli' notu; r17: yan yana ısınan aynı tür cihazlar PDF'te tek satır, sırada yaklaşık cihaz sayısı; r16: aynı yöndeki kablo notları tek notta; r15: elemanın kendi ağır sonucu kutusundaki daha serin nokta yüzünden düşmez (ısı komşudan taşıyorsa komşunun satırı yeter); r14: bağlantı ucunun derecesi önce, gövdeninki parantezde; r13: kondansatörün üst bağlantı ucundaki sıcak nokta kondansatöre sayılır; r12: yazılmayan not satırına yer ayrılmaz, İzle'ye daha çok yer kalır; r11: PDF'te İzle bulguları sayfayı uzatmaz, kalan yere yazılır; r10: Acil ve Öncelikli sıcak noktaların hepsi, toplam sınır 8 yerine 24; r9: pano dışı şüphesi yalnız not, seviye hiç inmez; elle eklenen elemanlar; r8: pano dışı olabilecek noktalar ayrı başlıkta; r7: şüpheli çekim/pano 'Doğrulanamadı', hızlı taramada kenar notu; r6: düşük sıcaklıkta göreli fark en çok İzle, alt kenar pano dışı, doğrulanmamış sıcaklıkta Acil yok; r5: görünür fotoğraf bulanıksa not (fluke_rapor.foto_notu); r4: ADP'de trafo öneki alan sayılmaz (adlarda "2 alan" yok); r3: bölüm adı 'Part N', ilk sayfa özeti açıklayıcı; r2: PDF'te bütün bulgular (kesme yok), sayfalar bulgu sayısına göre
SURUM_IMZASI = f'{ANALIZ_SURUM}|{RAPOR_SURUM}'.encode()
CACHE = OUT / 'onbellek'
DB = OUT / 'index.sqlite'


# Ağdaki arşivin klasör listeleri için kısa ömürlü bellek (20.12.2026). Arayüz bir hesapta aynı klasörleri 3-4 kez
# listeliyordu (birimler + kaynak imzası + hızlı/tam imzaları); şirket ağında klasör başına ~50-100 ms → başlatma kontrolü
# 9 dk. Yalnız arayüz açar (LISTE_OMUR > 0) ve yalnız ağ yollarında kullanılır; arşiv yeniden taranınca liste_temizle().
# Toplu üretim süreci açmaz: orada liste her zaman tazedir (kopyalama sonrası yanlış boş liste riski yok).
LISTE_OMUR = 0
_LISTE = {}


def liste_temizle():
    _LISTE.clear()


def _ag_mi(p, _bilinen={}):
    s = str(p); k = s[:2] if s.startswith('\\\\') else s[:3].lower()
    if k not in _bilinen:
        _bilinen[k] = _ag_yolu(s)
    return _bilinen[k]


OKUNAMAYAN = {}   # okunamayan klasör → neden; okununca düşer. Silinmiş klasör buraya girmez


def klasor_listesi(d):
    """Tek klasörün doğrudan içeriği: ([(IS2 yolu, boyut, zaman)], [alt klasör yolları]). Okunamazsa ([], []) ve klasör
    OKUNAMAYAN'a yazılır: üretim o klasörü "boş" sanıp eksiksiz eski raporu eksiğiyle değiştirmesin (28.12.2026)."""
    import os
    d = str(d)
    if LISTE_OMUR > 0 and _ag_mi(d):
        k = os.path.normcase(d); v = _LISTE.get(k)
        if v and time.time() - v[0] < LISTE_OMUR:
            return v[1]
    else:
        k = None
    dosya, alt = [], []
    try:
        with os.scandir(d) as it:
            for e in it:
                try:
                    if e.is_dir(follow_symlinks=False):
                        alt.append(e.path)
                    elif pathlib.PurePath(e.name).suffix.lower() == '.is2':
                        st = e.stat(); dosya.append((e.path, st.st_size, st.st_mtime))
                except FileNotFoundError:   # o arada silindi
                    pass
    except OSError as ex:
        if not isinstance(ex, FileNotFoundError) or getattr(ex, 'winerror', None) not in (None, 2, 3):   # Python kopuk ağı da "yok" sayar
            OKUNAMAYAN[d] = ex.strerror or str(ex)
        else:
            OKUNAMAYAN.pop(d, None)
        return [], []
    OKUNAMAYAN.pop(d, None)
    if k is not None:
        _LISTE[k] = (time.time(), (dosya, alt))
    return dosya, alt


def is2_bilgi(yollar):
    """{yol: (boyut, değişme zamanı)}: verilen klasörlerin altındaki (ya da verilen) IS2 dosyaları.
    Boyut/zaman klasör listesinin kendisinden gelir (os.scandir; Windows'ta dosya başına ayrı istek yok). Ağdaki arşivde
    dosya başına stat() 2.948 çekimde dakikalar sürüyordu (16.12.2026: ortak klasörde ~55 ms/dosya)."""
    out = {}

    def gez(d):
        dosya, alt = klasor_listesi(d)
        for y, b, m in dosya:
            out[pathlib.Path(y)] = (b, m)
        for a in alt:
            gez(a)
    for y in yollar:
        p = pathlib.Path(y)
        if p.is_file():
            if p.suffix.lower() == '.is2':
                st = p.stat(); out[p] = (st.st_size, st.st_mtime)
        else:
            gez(str(p))
    return out


# Eşikler (20.12.2026): varsayılan tablo programla gelir (Git'te); kullanıcının "Eşikler" sayfasında kaydettiği değerler ayrı
# dosyada (Git dışı). Önceden kayıt doğrudan varsayılan dosyaya yazılıyordu: program "yerel değişiklik var" diye güncellenmiyordu.
ESIK_VARSAYILAN = ROOT / 'config' / 'esik_tablosu.json'
ESIK_KULLANICI = ROOT / 'config' / 'esik_kullanici.json'
ESIK_TABLOLAR = ROOT / 'config' / 'esik_tablolari.json'   # kullanıcının adlandırıp sakladığı tablolar (yalnız bu bilgisayar)
ESIK_SEVIYE = ('izle', 'oncelikli', 'acil')


def esik_yukle():
    """Varsayılan tablo + kullanıcı değerleri (yalnız sayılar/anahtarlar; açıklamalar ve yeni türler varsayılandan)."""
    import json
    E = json.loads(ESIK_VARSAYILAN.read_text(encoding='utf-8'))
    try:
        U = json.loads(ESIK_KULLANICI.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return E
    for g in ('ortam', 'benzer'):
        for k in ESIK_SEVIYE:
            if k in (U.get(g) or {}):
                E[g][k] = U[g][k]
    if 'fark_dusur' in U:
        E['fark_dusur'] = U['fark_dusur']
    for k, v in (U.get('siniflar') or {}).items():
        if k in E['siniflar']:
            E['siniflar'][k].update({x: v[x] for x in ('mutlak', 'ortam') if x in v})
    uc_tamamla(E['siniflar'], U.get('siniflar') or {})
    return E


def uc_tamamla(hedef, kayit):
    """1.8.5'ten önceki eşik kaydında kondansatör ucunun satırı yok; uç, gövdenin sınırıyla değerlendiriliyordu."""
    if 'capacitor' in kayit and 'capacitor_ucu' in hedef and 'capacitor_ucu' not in kayit:
        hedef['capacitor_ucu'] = {**hedef['capacitor_ucu'], **{x: kayit['capacitor'][x] for x in ('mutlak', 'ortam') if x in kayit['capacitor']}}


def esik_saglam():
    """Kullanıcının eşik dosyası yok ya da okunabiliyor. Bozuksa esik_yukle varsayılanları verir."""
    try:
        json.loads(ESIK_KULLANICI.read_text(encoding='utf-8')); return True
    except FileNotFoundError:
        return True
    except (OSError, ValueError):
        return False


def esik_denetle():
    """Kaydedilmiş eşikler okunamıyorsa rapor üretilmez: varsayılan eşiklerle çıkıp güncel sayılırdı (23.12.2026)."""
    if not esik_saglam():
        raise SystemExit('Kaydettiğiniz eşikler okunamadı (dosya bozulmuş). Eşikler sayfasında değerleri denetleyip Kaydet\'e basın, sonra yeniden üretin; rapor değiştirilmedi.')


def esik_degerleri(E):
    """Eşik tablosunun yalnız davranışı belirleyen kısmı (karşılaştırma ve kullanıcı dosyası için)."""
    return {'siniflar': {k: {'mutlak': list(v['mutlak']), 'ortam': bool(v.get('ortam'))} for k, v in E['siniflar'].items()},
            **{g: {k: E[g][k] for k in ESIK_SEVIYE} for g in ('ortam', 'benzer')}, 'fark_dusur': E.get('fark_dusur') is not False}


def esik_baytlari():
    """Rapor imzasına giren eşikler. Kullanıcı dosyası yoksa eskisiyle aynı (mevcut raporlar güncel kalır). Dosyanın yazılışı değil değerler
    girer: satır sonu ya da eksik satır yüzünden aynı eşikli iki bilgisayar birbirinin raporunu eski saymasın (30.12.2026)."""
    b = ESIK_VARSAYILAN.read_bytes().replace(b'\r\n', b'\n')
    if not ESIK_KULLANICI.exists():
        return b
    if not esik_saglam():
        return b + ESIK_KULLANICI.read_bytes()
    E = esik_degerleri(esik_yukle())
    return b if E == esik_degerleri(json.loads(b)) else b + esik_ozeti(E).encode()


def esik_ozeti(E=None):
    """Eşik değerlerinin kısa imzası (verilmezse şu an geçerli olanlar)."""
    return hashlib.sha1(json.dumps(esik_degerleri(E or esik_yukle()), sort_keys=True).encode()).hexdigest()[:16]


def kaynak_ozetle(h, yollar, kok=None):
    """IS2 dosyalarını (yol, boyut, zaman) özete ekler; dosya sayısını döndürür. kok verilirse yol arşive göre göreli: ağdaki
    arşivden ya da yerel kopyasından üretilen rapor aynı imzayı taşır. Biçim değişirse bütün raporlar eski sayılır."""
    bilgi = is2_bilgi(yollar)
    for f in sorted(bilgi):
        b, m = bilgi[f]
        y = f.relative_to(kok).as_posix() if kok and f.is_relative_to(kok) else f.as_posix()
        h.update(f'{y}|{b}|{m:.0f};'.encode())
    return len(bilgi)


def imza(yollar, model_anahtari, kok=None, esik=None):
    """Rapor imzası: kaynaklardaki IS2 dosyaları (yol, boyut, zaman) + eşik tablosu + analiz/rapor sürümü + model.
    Rapor klasöründeki rapor.json aynı imzayı taşıyorsa rapor günceldir, yeniden üretilmez.
    esik: üretimin başında okunan eşik baytları (üretim sürerken eşik değişirse rapor eski sayılsın)."""
    import hashlib
    h = hashlib.sha256(model_anahtari.encode())
    h.update(esik_baytlari() if esik is None else esik); h.update(SURUM_IMZASI)
    kaynak_ozetle(h, yollar, kok)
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


def dosya_adi_temizle(ad):
    """Kullanıcının yazdığı ad → Windows'ta klasör adı olabilecek hâli (yasak karakterler, sondaki nokta, CON/NUL gibi adlar)."""
    ad = ' '.join(''.join('-' if c in '\\/:*?"<>|' else ' ' if ord(c) < 32 else c for c in (ad or '')).split())[:80].strip(' .')   # önce kes, sonra kırp
    if ad.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}:
        ad += ' raporu'
    return ad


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


def bozuk_not(n):
    return (f'Kamera kaydında bozuk sensör verisi var: görüntünün {n} satırına sıcaklık yerine anlamsız sayı yazılmış. Kamera ekranında bu satır '
            '-30 ya da 155 °C görünebilir; bu gerçek bir sıcaklık değil, kameranın gösterebildiği en düşük ve en yüksek değerdir. Program o satırı '
            'yanındaki satırın değerleriyle doldurdu: burada imleçle gezince 155 °C görmezsiniz. Görüntünün geri kalanı sağlam.')


def bozuk_yenile(notlar):
    """Eski analiz kaydındaki "imkânsız 155 °C" sözü yanıltıyordu: not, analiz tekrarlanmadan güncel metniyle gösterilir."""
    return [bozuk_not((re.search(r'(\d+) satır', n) or [0, 1])[1]) if n.startswith('Kamera kaydında bozuk sensör verisi') else n for n in notlar]


def _ayni_arsiv(r, kok):
    """rapor.json bu arşivden mi üretilmiş? Yol ve ad yetmez: aynı arşiv C:\\ ile de \\\\sunucu ile de açılır, başka arşivde de aynı
    klasör ve dosya adları vardır. Yol farklıysa rapordaki çekimlerin içeriğine bakılır; tutan ilk çekimde durur, en çok 3 dosya okur."""
    import hashlib
    if os.path.normcase(str(r['meta']['kok'])) == os.path.normcase(str(kok)):
        return True
    okunan, baska = 0, False
    for s in r.get('shots') or []:
        if not s.get('sha') or not s.get('source'):
            continue
        try:
            if hashlib.sha256((pathlib.Path(kok) / s['source']).read_bytes()).hexdigest() == s['sha']:
                return True
        except FileNotFoundError:
            baska = True; continue
        except OSError:   # okunamadı: karar verilemez, eski davranış
            return True
        okunan += 1; baska = True
        if okunan == 3:
            break
    return not baska   # çekim kaydı olmayan rapor: eski davranış


def klasor_sec(ad, yollar, kok=None, mesgul=()):
    """Rapor klasörü: ciktilar/<konum adı>. Aynı adda ama başka kaynaklardan ya da başka arşivden üretilmiş bir rapor varsa
    ada seçimin kısa özeti eklenir (aynı seçim hep aynı klasöre gider, böylece güncel rapor yeniden kullanılır)."""
    import glob
    import hashlib
    d = OUT / ad
    ozet = OUT / f"{ad} ({hashlib.sha1('|'.join(sorted(yollar)).encode()).hexdigest()[:6]})"
    if ad in mesgul:   # bu adı başka seçimin süren ya da yarım işi kullanıyor (rapor.json henüz/artık yok)
        return ozet

    def gore(ys, k):   # arşive göre göreli: ağdaki arşivden ya da yerel kopyasından seçilen aynı klasörler eşit sayılır
        k = pathlib.Path(k) if k else None
        return {pathlib.Path(y).relative_to(k).as_posix() if k and pathlib.Path(y).is_relative_to(k) else str(y) for y in ys}

    def ayni(r):
        m = r['meta']; eski = set(m.get('kaynak_yollar') or [])
        return eski == set(yollar) or bool(kok and m.get('kok') and gore(eski, m['kok']) == gore(yollar, kok) and _ayni_arsiv(r, kok))
    try:
        r = json.loads((d / 'rapor.json').read_text(encoding='utf-8')); eski = r['meta'].get('kaynak_yollar')
    except Exception:  # noqa: BLE001
        try:   # rapor.json yok (üretim sürüyor, yarıda kaldı ya da iptal edildi): klasörün seçimi kaynaklar.txt'de (arşive göre göreli)
            ky = [x for x in (d / 'kaynaklar.txt').read_text(encoding='utf-8').splitlines() if x.strip()]
        except OSError:
            return d
        if not kok or {str((pathlib.Path(kok) / x).resolve()) for x in ky} == {str(pathlib.Path(y).resolve()) for y in yollar}:
            return d
        return ozet
    if not eski or ayni(r):   # kaynak yolu kaydı olmayan eski rapor: aynı ad, aynı klasör (üzerine yazılır)
        return d
    if not ozet.exists():   # özet tam yoldan: aynı arşiv başka yoldan açıldıysa ekli rapor başka özetle duruyor olabilir
        for x in sorted(OUT.glob(glob.escape(ad) + ' (??????)')):
            with contextlib.suppress(OSError, ValueError, KeyError, TypeError, AttributeError):
                if x.name not in mesgul and ayni(json.loads((x / 'rapor.json').read_text(encoding='utf-8'))):
                    return x
    return ozet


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
        and m.get('imza') == imza(yollar, model_anahtari, pathlib.Path(kok) if kok else None) \
        and (m.get('elle') or {}) == _elle_kapsam(kok, yollar, model_anahtari.startswith('hizli')) \
        and _adlar_ayni(m.get('adlar'), kok, yollar)


def _adlar_ayni(eski, kok, yollar):
    """Pano listesi (Excel) ve pano seçimleri rapordakiyle aynı mı. Eski raporda kayıt yoksa yalnız seçim varsa eski sayılır."""
    if not kok:
        return True
    import pano_secim
    y = pano_secim.kapsam(kok, yollar); e = eski or {}
    return e.get('secim', '') == y['secim'] and ('liste' not in e or not y['liste'] or e['liste'] == y['liste'])   # boş: üretilirken liste okunamamıştı, adlar eksik olabilir


def _elle_kapsam(kok, yollar, hizli=False):
    import elle   # elle, bu modülü içe aktarır (döngü olmasın diye burada)
    return elle.kapsam(kok, yollar, hizli)


SCHEMA = """
CREATE TABLE IF NOT EXISTS dosya(yol TEXT PRIMARY KEY, boyut INT, mtime REAL, sha TEXT, grup TEXT, alan TEXT, pano TEXT,
    ad TEXT, tarih TEXT, kimlik TEXT, eslesme TEXT, okuma_notu TEXT);
CREATE INDEX IF NOT EXISTS dosya_sha ON dosya(sha);
CREATE TABLE IF NOT EXISTS dosya_diger(yol TEXT, boyut INT, mtime REAL, sha TEXT, grup TEXT, alan TEXT, pano TEXT,
    ad TEXT, tarih TEXT, kimlik TEXT, eslesme TEXT, okuma_notu TEXT, PRIMARY KEY(yol, boyut, mtime));
CREATE TABLE IF NOT EXISTS analiz(sha TEXT PRIMARY KEY, anahtar TEXT, olusma TEXT, hiza TEXT, supheli INT, tmin REAL, tmax REAL,
    eleman INT, notlar TEXT);
CREATE TABLE IF NOT EXISTS olcum(sha TEXT, no INT, tur TEXT, eleman TEXT, tmax REAL, dt REAL, sev TEXT, aciklama TEXT);
CREATE INDEX IF NOT EXISTS olcum_sha ON olcum(sha);
CREATE INDEX IF NOT EXISTS olcum_ara ON olcum(tur, sev, tmax);
CREATE TABLE IF NOT EXISTS tekrar(sha TEXT, no INT, ana_sha TEXT, ana_no INT, PRIMARY KEY(sha, no));
CREATE INDEX IF NOT EXISTS tekrar_ana ON tekrar(ana_sha, ana_no);
CREATE TABLE IF NOT EXISTS rapor(ad TEXT PRIMARY KEY, kapsam TEXT, olusma TEXT, cekim INT, acil INT, oncelikli INT, izle INT);
CREATE TABLE IF NOT EXISTS rapor_oge(rapor TEXT, sha TEXT);
CREATE INDEX IF NOT EXISTS rapor_oge_sha ON rapor_oge(sha);
CREATE TABLE IF NOT EXISTS notlar(id INTEGER PRIMARY KEY AUTOINCREMENT, sha TEXT, etiket TEXT, metin TEXT, olusma TEXT, durum TEXT DEFAULT 'açık');
CREATE INDEX IF NOT EXISTS notlar_sha ON notlar(sha);
"""


def cache_dir(sha):
    return CACHE / sha[:2] / sha


def pc_adi():
    return (os.environ.get('COMPUTERNAME') or platform.node() or 'pc').strip() or 'pc'


PROGRAM_ADI = re.compile(r'^(rapor|.* - Part \d+|.* - Termal (rapor|hızlı tarama) \d{4}-\d\d-\d\d)$')


def program_adi(kok_ad):
    """Dosya adını (uzantısız) bu program mı vermiş? Eski raporlar temizlenirken aynı klasöre konmuş başka dosyalar silinmesin."""
    return bool(PROGRAM_ADI.match(unicodedata.normalize('NFC', kok_ad)))


def yaz_atomik(yol, veri, deneme=40, kalici=False):
    """Dosyayı önce geçici adla yazar, sonra tek hamlede yerine koyar: okuyan yarım dosya görmez, yazma yarıda kesilirse eskisi kalır.
    Dosya o an başkasında açıksa (Windows reddeder) aralıklarla yeniden dener. Yerel dosyada deneme=5 yeter (≈1 sn).
    kalici: diske inmeden dönmez; elektrik kesilirse sıfır dolu dosya kalmasın (yeniden hesaplanamayan ayarlar için)."""
    yol = pathlib.Path(yol); tmp = yol.with_name(f'{yol.name}.{os.getpid()}-{threading.get_ident()}.yaziliyor')
    try:
        with open(tmp, 'wb') as f:
            f.write(veri if isinstance(veri, bytes) else veri.encode('utf-8'))
            if kalici:
                f.flush(); os.fsync(f.fileno())
        for i in range(deneme):
            try:
                os.replace(tmp, yol); return
            except PermissionError:
                if i == deneme - 1:
                    raise
                time.sleep(.2 if deneme <= 5 else 0.25 + 0.05 * i)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def json_oku(f):
    """Dosya yoksa ya da bozuksa (yazarken kesilmiş) None: çağıran yeniden hesaplar. Dosya o an yenisiyle değiştiriliyorsa (Windows
    okumayı kısa süre reddeder) biraz beklenir; yine açılamıyorsa hata çağırana gider."""
    for i in range(6):
        try:
            return json.loads(pathlib.Path(f).read_text(encoding='utf-8'))
        except (FileNotFoundError, ValueError):
            return None
        except PermissionError:
            if i == 5:
                raise
            time.sleep(.05)


KAYITTAN = 'güncel sayılmayacak'   # eşik yenilemesi arşive bakamadıysa çıktısında geçer; Eşikler sayfası bunu sayar
PARCA_ISARET = '_parcalar.json'   # parçalama bitince: {"max_mb", "dosyalar"}; yarıda kalan ya da sınırı değişen parçalama tanınsın


def pdf_parcalari(out):
    """Raporun PDF parçaları: (tamamlanmış parçalama, yarıda kalmış). Kullanıcıya yalnız ilki verilir (zip, seçilen klasöre kopya)."""
    out = pathlib.Path(out); ad = set((json_oku(out / PARCA_ISARET) or {}).get('dosyalar') or []); on = rapor_dosya(out, '.pdf').stem + ' - Part '
    hep = sorted(f for f in out.iterdir() if f.suffix.lower() == '.pdf' and f.name.startswith(on))
    return [f for f in hep if f.name in ad], [f for f in hep if f.name not in ad]


def parca_eksik(out, max_mb):
    """Parçalama istendi, tam PDF sınırı aşıyor ama parçalar tamam değil (hiç yok, yarıda kaldı ya da sınır değişti): rapor güncel
    olsa da yeniden yazılır. Tamamlık işaret dosyasından: aynı sınırla bitmiş ve listedeki bütün parçalar yerinde (22.12.2026)."""
    if not (max_mb and out):
        return False
    pdf = rapor_dosya(out, '.pdf')
    if not pdf.exists() or pdf.stat().st_size <= max_mb * 1e6:
        return False
    try:
        x = json.loads((out / PARCA_ISARET).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return True
    if x.get('bolunemez') and x.get('max_mb') == max_mb:
        return False
    return x.get('max_mb') != max_mb or not x.get('dosyalar') or not all((out / f).exists() for f in x['dosyalar'])


def _kayit(satir):   # teşhis: arayüzün takılma günlüğüne (Ayarlar › Bakım ve teşhis › günlük paketi)
    try:
        with open(OUT / '_yavas_istekler.log', 'a', encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S') + ' ' + satir + '\n')
    except OSError:
        pass


class OrtakAnaliz:
    """Bilgisayarlar arasında paylaşılan analiz sonuçları (20.12.2026). Ortak rapor klasöründe yalnız JSON tutulur
    (çekim başına ~6 KB; görüntüler her bilgisayarda IS2'den yeniden çıkarılır). Yol: <kök>/<anahtar özeti>/<çekim sha>.json.
    Ad içerikten (çekimin sha'sı + analiz anahtarı: model, analiz sürümü, mod) türediği için aynı ad hep aynı girdiyi gösterir;
    ilk yazılan kalır (üzerine yazılmaz): iki bilgisayar aynı çekim için farklı sonuç (ör. GPU/CPU küçük farkı) kullanmaz.
    Ağa her çekimde sorulmaz: anahtar klasörü süreç başına bir kez listelenir. Ağ yoksa ya da bir yazma başarısız olursa
    o süreç için kapanır (yerel önbellek aynen çalışır)."""

    def __init__(self, kok):
        self.kok = pathlib.Path(kok); self.liste = {}; self.kapali = False
        self._bozuk = set()   # okunamayan ortak dosyalar: yeni sonuç üzerine yazılır
        self._onden = {}; self._hav = None; self._isler = []; self._klasor_var = set()
        import threading
        self._kilit = threading.Lock()

    def _havuz(self):   # ağda dosya başına ~50-100 ms: okuma/yazma 8 iş parçacığıyla paralel
        if self._hav is None:
            import atexit
            import concurrent.futures as cf
            self._hav = cf.ThreadPoolExecutor(8); atexit.register(self.bekle)
        return self._hav

    def bekle(self):
        """Kuyruktaki ortak yazmaların bitmesini bekler (rapor üretiminden önce ve süreç çıkarken)."""
        isler, self._isler = self._isler, []
        for f in isler:
            try:
                f.result()
            except Exception:  # noqa: BLE001
                pass

    @staticmethod
    def gecerli(an, key):
        return isinstance(an, dict) and an.get('surum') == key.split('|')[0] and 'align' in an and 'dets' in an

    def onden_oku(self, shas, key, idx=None):
        """Yerelde olmayan ama ortakta bulunan çekimleri paralel okur (sonra oku() bellekten verir)."""
        if self.kapali:
            return
        var = self._listele(key, idx); bende = idx.anahtarli(key) if idx is not None else set()
        iste = [s for s in shas if s in var and s not in bende and (s, key) not in self._onden]
        if not iste:
            return

        for sha, x in zip(iste, self._havuz().map(lambda s: self._dosya_oku(key, s), iste)):
            self._onden[(sha, key)] = x

    def klasor(self, key):
        import hashlib
        return self.kok / hashlib.sha1(key.encode()).hexdigest()[:16]

    def _listele(self, key, idx):
        if key in self.liste:
            return self.liste[key]
        d = self.klasor(key); ad = {}
        try:
            if d.is_dir():
                ad = {e.name[:-5]: ((st := e.stat()).st_size, st.st_mtime_ns) for e in os.scandir(d) if e.name.endswith('.json') and not e.name.startswith('.')}   # Windows'ta boyut ve zaman listeyle gelir, dosya başına ağ isteği yok
        except OSError as ex:
            self.kapali = True; _kayit(f'ORTAK ANALİZ okunamadı, bu süreçte kapalı: {ex}')
        self.liste[key] = set(ad)
        if ad and idx is not None:
            self._karsilastir(key, ad, idx)
        return self.liste[key]

    def _karsilastir(self, key, ad, idx):
        """Yerelde de bulunan çekimlerin yerel ve ortak sonucu aynı mı? Farklıysa ortak olan geçerli: iki bilgisayar aynı çekime farklı
        sonuç göstermez. Her çift bir kez okunur, sonra yalnız dosyalarından biri değişince: içerik farkı boyu değiştirmeyebilir
        (62.5 / 63.1), boya bakmak yetmiyordu (28.12.2026). Kıyaslananlar: OUT/_ortak_kiyas.json {anahtar: {sha: damga}}."""
        hizli = key.endswith('|hizli'); dosya = 'analiz_hizli.json' if hizli else 'analiz.json'; kf = OUT / '_ortak_kiyas.json'

        def oku(f):
            try:
                return json_oku(f)
            except OSError:   # o an başka süreç yazıyor
                return None
        eski = (oku(kf) or {}).get(key, {}); bak = {}; fark = 0

        def damga(sha):
            try:
                st = (cache_dir(sha) / dosya).stat(); return f'{st.st_size} {st.st_mtime_ns} {ad[sha][0]} {ad[sha][1]}'
            except OSError:
                return None
        for sha in sorted(idx.anahtarli(key) & set(ad)):
            if (d := damga(sha)) and eski.get(sha) != d:
                bak[sha] = d

        def ikisi(sha):
            return sha, oku(cache_dir(sha) / dosya), *self._dosya_oku(key, sha)
        for sha, yerel, ortak, bozuk in self._havuz().map(ikisi, bak):
            if bozuk:   # yereldeki sağlam sonuç üzerine yazılsın (analysis → yaz)
                self._bozuk_isaretle(key, sha)
            if ortak is None:   # bozuk ya da ağ hatası: kıyaslanmış sayılmaz
                bak[sha] = None
            elif yerel != ortak:
                fark += 1; idx.put_analysis(sha, key, ortak, ortaga=False); bak[sha] = damga(sha)
        if fark and not hizli:   # Bulgular ve Özet de yeni sonuca göre yeniden sayılsın (arayuz_ortak.olcum_tazele)
            (OUT / '_olcum_imza.txt').unlink(missing_ok=True)
        if bak:
            Y = {k: v for k, v in (oku(kf) or {}).items() if k.split('|')[0] == key.split('|')[0]}   # eski analiz sürümlerininki atılır
            Y[key] = {s: d for s, d in {**eski, **bak}.items() if d}
            try:
                yaz_atomik(kf, json.dumps(Y), 5)
            except OSError:
                pass   # yazılamadı: sonraki süreç yeniden kıyaslar
            _kayit(f'ORTAK ANALİZ karşılaştırma ({"hızlı" if hizli else "tam"}): {len(bak)} çekim, {fark} farklı'
                   + (' → yerel kopyalar ortakla değiştirildi' if fark else ''))

    def _dosya_oku(self, key, sha):
        """→ (analiz ya da None, bozuk mu). Ağ hatasında (None, False): okunamayan dosya bozuk sayılıp üzerine yazılmaz."""
        try:
            an = json.loads((self.klasor(key) / f'{sha}.json').read_text(encoding='utf-8'))
        except ValueError:
            return None, True
        except OSError:
            return None, False
        return (an, False) if self.gecerli(an, key) else (None, True)

    def _bozuk_isaretle(self, key, sha):
        _kayit(f'ORTAK ANALİZ geçersiz dosya atlandı, yenisiyle değiştirilecek: {sha[:12]}')
        self.liste[key].discard(sha); self._bozuk.add((key, sha))

    def hazirla(self, key, idx):
        if not self.kapali:
            self._listele(key, idx)

    def oku(self, sha, key):
        if self.kapali or sha not in self._listele(key, None):
            return None
        an, bozuk = self._onden.pop((sha, key), None) or self._dosya_oku(key, sha)
        if bozuk:   # yarım ya da başka sürüm: kullanılmaz (yerelde yeniden hesaplanır)
            self._bozuk_isaretle(key, sha)
        return an

    def yaz(self, sha, key, an):
        """Kuyruğa alır (arka planda paralel yazılır; bekle() ile tamamlanır)."""
        if self.kapali or not self.gecerli(an, key):
            return
        with self._kilit:
            liste = self.liste.setdefault(key, set()) if key in self.liste else self._listele(key, None)
            if sha in liste:
                return
            liste.add(sha)   # aynı süreçte ikinci kez kuyruğa girmesin
        veri = json.dumps(an, ensure_ascii=False, default=str)
        self._isler.append(self._havuz().submit(self._yaz, sha, key, veri))

    def _yaz(self, sha, key, veri):
        """Tek dosya. Başka bilgisayarla anlık çakışma (aynı dosyayı aynı anda yazma/okuma) tek dosyayı atlatır, arşivi
        kapatmaz: o çekim sonraki üretimde yeniden yüklenir. Arka arkaya 5 hata (ağ yok, yazma izni yok) → bu süreçte kapalı."""
        if self.kapali:
            return
        d = self.klasor(key); tmp = d / f'.{sha}.{os.getpid()}.tmp'
        try:
            if key not in self._klasor_var:
                d.mkdir(parents=True, exist_ok=True)
                try:   # yalnız bilgi amaçlı (hangi anahtar); başkası aynı anda yazıyorsa önemli değil
                    if not os.path.exists(d / '_anahtar.txt') or (d / '_anahtar.txt').read_text(encoding='utf-8', errors='replace') != key:   # yarım kalmış da olabilir
                        yaz_atomik(d / '_anahtar.txt', key, 5)
                except OSError:
                    pass
                self._klasor_var.add(key)
            tmp.write_text(veri, encoding='utf-8')
            try:
                if (key, sha) in self._bozuk and self._dosya_oku(key, sha)[1]:   # hâlâ bozuksa: başka bilgisayar bu arada onarmış olabilir
                    os.replace(tmp, d / f'{sha}.json'); self._bozuk.discard((key, sha))
                else:
                    os.rename(tmp, d / f'{sha}.json')   # hedef varsa hata: ilk yazan kalır (başka bilgisayar önce yazdıysa)
            except (FileExistsError, PermissionError):
                tmp.unlink(missing_ok=True)
            self._hata = 0
        except OSError as ex:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            with self._kilit:
                self._hata = getattr(self, '_hata', 0) + 1
                if self._hata >= 5 and not self.kapali:
                    self.kapali = True; _kayit(f'ORTAK ANALİZ yazılamadı, bu süreçte kapalı: {ex}')


_ORTAK = None


def ortak_analiz():
    """FLUKE_ORTAK_ANALIZ ortam değişkeni (toplu üretim verir) varsa paylaşılan analiz arşivi, yoksa None."""
    global _ORTAK
    k = os.environ.get('FLUKE_ORTAK_ANALIZ')
    if not k:
        return None
    if _ORTAK is None or str(_ORTAK.kok) != str(pathlib.Path(k)):
        _ORTAK = OrtakAnaliz(k)
    return _ORTAK


class _SiraliBaglanti(sqlite3.Connection):
    """Arayüzde tek bağlantıyı bütün istek iş parçacıkları kullanıyor; aynı sorgu aynı anda iki kez çalışınca hazır ifade
    paylaşılıp "bad parameter or other API misuse" veriyordu (22.12.2026). Çağrılar sıraya girer."""
    def __init__(self, *a, **k):
        import threading
        self.kilit = threading.RLock(); self.derinlik = 0; super().__init__(*a, **k)

    def execute(self, *a):
        with self.kilit:
            return super().execute(*a)

    def executemany(self, *a):
        with self.kilit:
            return super().executemany(*a)

    def executescript(self, *a):
        with self.kilit:
            return super().executescript(*a)

    def commit(self):
        with self.kilit:
            super().commit()

    def close(self):   # başka iş parçacığı sorgu çalıştırırken kapatılırsa süreç çöküyor (22.12.2026, testte görüldü)
        with self.kilit:
            super().close()

    @contextlib.contextmanager
    def islem(self, bekle=60, kip='IMMEDIATE'):
        """Yazma işlemi: ya hepsi yazılır ya hiçbiri. Hata olursa geri alınır; eskiden "database is locked" sonrası işlem açık
        kalıyor, program kapanana dek ne not yazılabiliyor ne yeni veri görünüyordu (22.12.2026). Başka süreç yazarken bağlantı
        kilidi bırakılarak beklenir: aramalar ve sayfalar o sırada çalışır."""
        son = time.time() + bekle
        while True:
            self.kilit.acquire()
            if self.derinlik:   # iç içe: dıştaki işlem yazar
                break
            try:
                super().execute('PRAGMA busy_timeout=100')
                try:
                    super().execute('BEGIN ' + kip)
                finally:
                    super().execute('PRAGMA busy_timeout=60000')
                break
            except sqlite3.OperationalError as ex:
                self.kilit.release()
                if 'locked' not in str(ex) and 'busy' not in str(ex) or time.time() > son:
                    raise
                time.sleep(.05 + random.random() * .05)
            except BaseException:
                self.kilit.release(); raise
        self.derinlik += 1
        try:
            yield self
            if self.derinlik == 1:
                super().commit()
        except BaseException:
            if self.derinlik == 1:
                super().rollback()
            raise
        finally:
            self.derinlik -= 1; self.kilit.release()


class Index:
    def __init__(self, path=DB):
        OUT.mkdir(parents=True, exist_ok=True)
        self._baglan(path); yenilendi = False
        for dene in range(120):   # ilk açılışta paralel birimler aynı anda WAL'a geçirip tablo kurar; WAL geçişi zaman aşımını beklemez
            try:
                self.db.execute('PRAGMA journal_mode=WAL')
                self.db.executescript(SCHEMA)
                if yenilendi:
                    self._raporlari_al()
                break
            except sqlite3.OperationalError as ex:
                if 'locked' not in str(ex) and 'busy' not in str(ex) or dene == 119:
                    raise
                time.sleep(0.25 + random.random() * 0.25)
            except sqlite3.DatabaseError as ex:   # dosya bozulmuş: program hiç açılmıyordu. Kenara alınır (silinmez), yenisi kurulur
                if yenilendi:
                    raise
                self.db.close(); ek = f'.bozuk-{time.strftime("%Y%m%d-%H%M%S")}'
                try:
                    for s in ('-wal', '-shm', ''):   # asıl dosya en son: eski günlük yeni veritabanına uygulanmasın
                        if os.path.exists(f'{path}{s}'):
                            os.replace(f'{path}{s}', f'{path}{ek}{s}')
                    yenilendi = True; _kayit(f'İNDEKS bozulmuş ({ex}); kenara alındı: {path}{ek}')
                except PermissionError:   # başka süreç de aynı anda açtı: o yeniler, bu bekleyip yenisine bağlanır
                    if dene == 119:
                        raise
                    time.sleep(0.25 + random.random() * 0.25)
                self._baglan(path)

    def _raporlari_al(self):
        """Yeni kurulan veritabanında Raporlar listesi boş kalmasın: diskteki raporların kayıtlarından doldurulur."""
        for f in OUT.glob('*/rapor.json'):
            try:
                d = json_oku(f); shots = d['shots']; n = {}
                for s in shots:
                    for b in s['findings']:
                        n[b['sev']] = n.get(b['sev'], 0) + 1
                self.put_report(f.parent.name, d['meta'].get('kapsam', ''), [s['sha'] for s in shots], n)
                self.db.execute('UPDATE rapor SET olusma=? WHERE ad=?', (time.strftime('%Y-%m-%d %H:%M', time.localtime(f.stat().st_mtime)), f.parent.name)); self.db.commit()
            except (OSError, KeyError, TypeError, AttributeError):   # yarım ya da eski biçimde kayıt: o rapor yeniden üretilince girer
                pass

    def _baglan(self, path):
        self.db = sqlite3.connect(str(path), timeout=60, check_same_thread=False, factory=_SiraliBaglanti)
        self.db.row_factory = sqlite3.Row

    def q(self, sql, args=()):
        with self.db.kilit:
            return [dict(r) for r in self.db.execute(sql, args)]

    # -- dosyalar
    def file(self, yol, boyut, mtime):
        r = self.db.execute('SELECT * FROM dosya WHERE yol=? AND boyut=? AND mtime=?', (yol, boyut, mtime)).fetchone()
        return dict(r) if r else None

    def put_file(self, yol, boyut, mtime, info):
        with self.db.islem():
            # aynı adla üstüne yazılmış çekim: eskisinin kaydı kenarda kalır, ona konmuş notların panosu bilinsin
            self.db.execute('REPLACE INTO dosya_diger SELECT * FROM dosya WHERE yol=? AND sha!=?', (yol, info['digest']))
            self.db.execute('REPLACE INTO dosya VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                            (yol, boyut, mtime, info['digest'], info['group'], info['section'], info['panel'], info['title'],
                             str(info['date'] or ''), info['asset'], info['match'], info['note']))

    # -- analizler
    ortaktan = 0   # bu süreçte ortak analiz arşivinden alınan çekim sayısı (rapor satırında gösterilir)

    def analysis(self, sha, key):
        o = ortak_analiz()
        if o is not None:
            o.hazirla(key, self)   # süreç başına bir kez: listeleme + yerel/ortak karşılaştırması (yerel kopyayı düzeltebilir)
        an = self._yerel_analiz(sha, key)
        if o is not None:
            if an is None:   # yerelde yoksa ortak arşivde (başka bilgisayar hesapladı)
                an = o.oku(sha, key)
                if an is not None:
                    self.put_analysis(sha, key, an, ortaga=False); self.ortaktan += 1
            else:   # yerelde var, ortakta yok (bu özellikten önce hesaplanmış): ortağa yükle (ilk yazan kalır)
                o.yaz(sha, key, an)
        return an

    def ortak_onden(self, shas, key):
        """Toplu okumadan önce: yerelde sonucu olmayan çekimleri ortak arşivden paralel okur."""
        o = ortak_analiz()
        if o is None:
            return
        o.hazirla(key, self); o.onden_oku(shas, key, self)

    def ortak_bekle(self):
        if (o := ortak_analiz()) is not None:
            o.bekle()

    def anahtarli(self, key):
        """Bu bilgisayarda bu anahtarla (model + sürüm) sonucu olan çekimler."""
        if key.endswith('|hizli'):
            return {s for s, in self.db.execute('SELECT DISTINCT sha FROM dosya') if s and (cache_dir(s) / 'analiz_hizli.json').exists()}
        return {s for s, in self.db.execute('SELECT sha FROM analiz WHERE anahtar=?', (key,)) if (cache_dir(s) / 'analiz.json').exists()}

    @staticmethod
    def _ayni(an):
        """Önceki sürümün analizi bu sürümde de aynı mı çıkar? Değişebilenler: fotoğrafı ısıya oturmuş çekim (a16 ve öncesi; yeri kaymış olabilir), nokta listesi 30'da kesilmiş çekim (a13) ve
        kamera ekranında güveni düşük sürücü ya da bara bulunan çekim (a15 ve öncesi)."""
        if an.get('surum') != ANALIZ_SURUM and an.get('align') == 'kabul' and not an.get('ekran_konum') and 'kamera ekranı üzerinden' not in (an.get('align_reason') or ''):
            return False
        if str(an.get('surum')).startswith('a13-') and len(an.get('peaks') or []) >= 30:
            return False
        return an.get('surum') == ANALIZ_SURUM or not (an.get('ekran_konum') and any(d['score'] < EKRAN_SINIR.get(d['cls'], 0) for d in an['dets']))

    @staticmethod
    def _onceki(anahtar):
        """Anahtar taşınabilir bir sürümden mi?"""
        return anahtar.split('|')[0] in ONCEKI_ANALIZLER

    @staticmethod
    def _tasi(sha, anahtar):
        """Önceki sürümün bu sürümde aynı çıkacak analizi (_ayni) yeniden hesaplanmaz, sürümü
        güncellenir. Döner: yeni anahtar (indekse çağıran yazar); taşınamazsa eskisi. Yarıda kesilirse sonraki okuma tamamlar."""
        if not TAM_TASINIR:
            return anahtar
        f = cache_dir(sha) / 'analiz.json'
        try:
            an = json_oku(f)
        except OSError:   # dosya başka programda açık: sonraki okumada taşınır, tarama durmasın
            return anahtar
        if not an or an.get('surum') not in (*ONCEKI_ANALIZLER, ANALIZ_SURUM) or not Index._ayni(an):
            return anahtar
        if an['surum'] != ANALIZ_SURUM:
            an['surum'] = ANALIZ_SURUM
            try:
                yaz_atomik(f, json.dumps(an, ensure_ascii=False, default=str), 5)
            except OSError:   # dosya o an açık: sonraki okumada
                return anahtar
        return ANALIZ_SURUM + anahtar[anahtar.index('|'):]

    def _tasinan(self, L):   # [(yeni anahtar, sha, eski anahtar)]
        with self.db.islem():
            self.db.executemany('UPDATE analiz SET anahtar=? WHERE sha=? AND anahtar=?', L)

    def tasi(self):
        """Önceki sürümün taşınabilir analizlerinin hepsi; program açılınca ilk taramadan önce çalışır (süre tahmini ve sayılar doğru olsun)."""
        L = [r for o in ONCEKI_ANALIZLER for r in self.q("SELECT sha, anahtar FROM analiz WHERE anahtar LIKE ?", (o + '|%',))] if TAM_TASINIR else []
        if not L:
            return 0
        import concurrent.futures as cf
        with cf.ThreadPoolExecutor(8) as ex:
            T = [(y, r['sha'], r['anahtar']) for r, y in zip(L, ex.map(lambda r: self._tasi(r['sha'], r['anahtar']), L)) if y != r['anahtar']]
        if T:
            self._tasinan(T); _kayit(f'ANALİZ {len(T)} çekim {ANALIZ_SURUM} sürümüne taşındı, yeniden hesaplanmadı')
        return len(T)

    def _yerel_analiz(self, sha, key):
        if key.endswith('|hizli'):   # hızlı tarama ayrı dosyada; tam analizin (İnceleme, arama) yerini almaz
            f = cache_dir(sha) / 'analiz_hizli.json'
            an = json_oku(f)
            if an and an.get('surum') in ONCEKI_ANALIZLER and key.startswith(ANALIZ_SURUM) and self._ayni(an):
                an['surum'] = ANALIZ_SURUM
                with contextlib.suppress(OSError):   # dosya açık: analiz elde, sürüm yazısı sonraki okumada güncellenir
                    yaz_atomik(f, json.dumps(an, ensure_ascii=False, default=str), 5)
            return an if an and an.get('surum') == key.split('|')[0] else None
        r = self.db.execute('SELECT anahtar FROM analiz WHERE sha=?', (sha,)).fetchone()
        f = cache_dir(sha) / 'analiz.json'; a = r and r['anahtar']
        if a and a != key and self._onceki(a) and key == ANALIZ_SURUM + a[a.index('|'):]:
            y = self._tasi(sha, a)
            if y != a:
                self._tasinan([(y, sha, a)]); a = y
        return json_oku(f) if a == key else None

    def load_analysis(self, sha):
        return json_oku(cache_dir(sha) / 'analiz.json')

    def put_analysis(self, sha, key, an, ortaga=True):
        d = cache_dir(sha); d.mkdir(parents=True, exist_ok=True)
        if ortaga and (o := ortak_analiz()) is not None:   # yeni hesaplanan sonuç ortak arşive (varsa üzerine yazılmaz)
            o.yaz(sha, key, an)
        if key.endswith('|hizli'):
            yaz_atomik(d / 'analiz_hizli.json', json.dumps(an, ensure_ascii=False, default=str), 5)
            return
        yaz_atomik(d / 'analiz.json', json.dumps(an, ensure_ascii=False, default=str), 5)
        with self.db.islem():
            self.db.execute('REPLACE INTO analiz VALUES(?,?,?,?,?,?,?,?,?)',
                            (sha, key, time.strftime('%Y-%m-%d %H:%M'), an['align'], int(an['suspect']), an['tmin'], an['tmax'],
                             len(an['dets']), ' | '.join(an['notes'])))

    def put_measurements(self, sha, rows):
        with self.db.islem():
            self.db.execute('DELETE FROM olcum WHERE sha=?', (sha,))
            self.db.executemany('INSERT INTO olcum VALUES(?,?,?,?,?,?,?,?)', [(sha, *r) for r in rows])

    # -- raporlar
    def put_report(self, ad, kapsam, shas, counts):
        with self.db.islem():
            self.db.execute('REPLACE INTO rapor VALUES(?,?,?,?,?,?,?)', (ad, kapsam, time.strftime('%Y-%m-%d %H:%M'), len(shas),
                                                                          counts.get('Acil', 0), counts.get('Öncelikli', 0), counts.get('İzle', 0)))
            self.db.execute('DELETE FROM rapor_oge WHERE rapor=?', (ad,))
            self.db.executemany('INSERT INTO rapor_oge VALUES(?,?)', [(ad, s) for s in shas])

    # -- notlar
