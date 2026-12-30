"""IS2 dosyalarını pano koduna göre klasörler: <grup>/<bölge>/<pano kodu>/<dosya>.IS2

Kaynak dosyalar taşınmaz ve değiştirilmez, yalnız kopyalanır; hedefte var olan dosyanın üstüne yazılmaz.
İki aşama: planla() hiçbir şey yazmadan her dosyanın yerini belirler, uygula() planı kopyalar.
Pano kodu önce dosyanın içindeki QR kaydından (metadata.json › assetInfo.assetID), QR işe yaramıyorsa bulunduğu klasörün
adından okunur. Kod pano listelerinde (Excel) yoksa ya da ikisi çelişiyorsa tahmin yürütülmez: KARAR klasörüne gider."""
import hashlib
import json
import os
import re
import shutil
import threading
import time
import unicodedata
import zipfile
import zlib
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from urllib.parse import unquote_plus

import termal_pilot as tp

KARAR = '00-KARAR VERİLEMEYENLER'
GRUP_KLASOR = {'02': '02-ADP-KOMPANZASYON', '03': '03-ÜRETİM 1', '04': '04-ÜRETİM 2', '05': '05-ÜRETİM 3', '06': '06-ÜRETİM 4'}
BOLGE = {1: 'HAMMADDE SAHASI', 2: 'DEĞİRMENLER BÖLGESİ', 3: 'HAVUZLAR BÖLGESİ', 4: 'SPREYLER BÖLGESİ', 5: 'SİLOLAR VE YÜKLEME BANTLARI BÖLGESİ',
         6: 'PRES ARKASI YÜKLEME BANTLARI', 7: 'PRES VE KURUTMALAR BÖLGESİ', 8: 'SIRLAMA BANTLARI BÖLGESİ', 9: 'FIRINLAR BÖLGESİ',
         10: 'PAKETLEME BÖLGESİ', 11: 'SHRİNK MAKİNESİ BÖLGESİ', 12: 'TAŞLAMA BÖLGESİ', 13: 'TAŞLAMA PAKETLEME MAKİNALARI BÖLGESİ',
         14: 'SIR HAZIRLAMA BÖLGESİ', 15: 'ARITMA BÖLGESİ', 16: 'TRAFO ODALARI VE DAĞITIM PANOLARI', 17: 'BİNALAR BÖLGESİ', 18: 'TOZEMME PANOLARI'}
KOD = re.compile(r'(?<![A-Z0-9])(?:(?:OCT|FRIT|GES|U[1-4])[\s+_.-]*(?:TR[\s+_-]*\d{1,2}[\s+_-]*)?ADP[\s+_-]*\d{1,2}'
                 r'|(?:OCT|U[1-4])[\s+_-]*(?!20[23]\d(?!\d))\d{1,2}[\s+_-]*\d{3,4})(?!\d)')


AG_BEKLE = 120   # sn: kopyalama sırasında ağ koparsa bu kadar beklenir


class Iptal(Exception):
    pass


def duz(s):   # büyük harf, Türkçe işaretsiz: Ü2-09002 = U2-09002, ÖÇT = OCT
    return unicodedata.normalize('NFKD', str(s).upper().replace('İ', 'I').replace('ı', 'I')).encode('ascii', 'ignore').decode()


def kod_yaz(tok):
    """Liste anahtarı → okunur kod: U209002 → Ü2-09002, U1TR11ADP1 → U1-TR11ADP1 (arşivdeki yazımlar)."""
    m = re.fullmatch(r'(U[1-4]|OCT|FRIT|GES)(.+)', tok)
    if not m:
        return tok
    on, son = m.groups()
    return ('Ü' + on[1:] if on[0] == 'U' and son.isdigit() else on) + '-' + son


class Listeler:
    """Pano listeleri: kod → (grup, adlar)."""

    def __init__(self, kok, onbellek=None, books=None):
        """books: önceden okunmuş listeler (arşive ulaşılamıyorken)."""
        self.kok = Path(kok); self.sorun = []
        books = tp.load_catalogues(self.kok, self.sorun, onbellek) if books is None else books
        self.kod = {}
        for g, ad in tp.CATALOGUES.items():
            for t, adlar in books.get(ad, {}).items():
                self.kod[t] = (g, sorted(adlar))

    def coz(self, metin):
        """Metindeki pano kodu: (liste anahtarı, None) | (None, listede olmayan kod) | (None, None: kod yok ya da birden çok)."""
        t = duz(unquote_plus(str(metin or '')))
        tam = re.sub('[^A-Z0-9]', '', t)
        if tam in self.kod:
            return tam, None
        b = {re.sub('[^A-Z0-9]', '', m) for m in KOD.findall(t)}
        v = {x for x in b if x in self.kod}
        if len(v) == 1 and len(b) == 1:
            return v.pop(), None
        return None, kod_yaz(b.pop()) if len(b) == 1 else None

    def bolge(self, tok):
        """Bölge numarası; ADP'de 0 (bölge klasörü yok); koddan net çıkmıyorsa None."""
        g, adlar = self.kod[tok]
        if g == '02':
            return 0
        h = re.sub(r'^(OCT|U\d)', '', tok)
        if g != '03' or h[0] == '0':
            n = int(h[:2])
        elif len(h) == 5:   # Üretim 1 listesi: tek haneli bölge + 4 haneli sıra (Ü1-80159 = bölge 8)
            n = int(h[0])
        else:   # Ü1-180001 = bölge 18. Aynı uzunlukta yazım hatası da olabiliyor (Ü1-110020 '… DEĞİRMEN …'): yalnız adı doğruluyorsa
            n = int(h[:2])
            if n != 18 or not any('TOZ' in duz(a) for a in adlar):
                return None
        return n if n in BOLGE else None


def is2_bul(kaynaklar, alt=True, haric=None, dur=None):
    """Kaynaklardaki (dosya ya da klasör) IS2'ler: [(dosya, kaynak kökü)], okunamayan klasörler. haric: çıktı klasörü."""
    out, gorulen, hata = [], set(), []
    hk = os.path.normcase(str(haric)) if haric else None

    def ekle(p, kok):
        k = os.path.normcase(str(p))
        if k not in gorulen:
            gorulen.add(k); out.append((p, kok))
    for k in kaynaklar:
        k = Path(k)
        if k.is_file():
            if k.suffix.lower() == '.is2':
                ekle(k, k.parent)
            continue
        if not k.is_dir():
            hata.append(str(k)); continue
        for d, alts, ds in os.walk(k, onerror=lambda e: hata.append(str(e.filename))):
            if dur and dur():
                raise Iptal
            if hk:
                alts[:] = [a for a in alts if os.path.normcase(os.path.join(d, a)) != hk]
            for f in sorted(ds):
                if f.lower().endswith('.is2'):
                    ekle(Path(d) / f, k)
            if not alt:
                break
            alts.sort()
    return out, hata


def qr_oku(p, deneme=3):
    """Dosyanın içindeki QR kaydı; (metin, hata). Ağ anlık koparsa yeniden dener."""
    try:
        with zipfile.ZipFile(p) as z:
            if 'metadata.json' not in z.namelist():
                return '', None
            m = json.loads(z.read('metadata.json'))
        a = m.get('assetInfo') if isinstance(m, dict) else None
        return (str(a.get('assetID') or '').strip() if isinstance(a, dict) else ''), None
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError):
        return '', 'Dosya bozuk ya da yarım kopyalanmış'
    except (OSError, ValueError, KeyError) as e:
        if isinstance(e, OSError) and not isinstance(e, PermissionError) and deneme > 1:
            time.sleep(1); return qr_oku(p, deneme - 1)
        return '', f'Dosya okunamadı ({type(e).__name__})'


def karar(L, qr, klasorler, elle=None):
    """(liste anahtarı, nereden, neden). Karar verilemezse anahtar None, neden dolu. klasorler: dosyadan yukarı doğru adlar."""
    if elle:
        t, yok = L.coz(elle)
        return (t, 'elle', None) if t else (None, '', f'Yazılan kod pano listelerinde yok: {yok or elle}')
    q, qyok = L.coz(qr)
    k = kyok = None
    for ad in klasorler:
        k, kyok = L.coz(ad)
        if k or kyok:
            break
    if q and (k and k != q or kyok):
        return None, '', f'QR {kod_yaz(q)} diyor, bulunduğu klasör {kod_yaz(k) if k else kyok}'
    if q:
        return q, 'qr', None
    if qyok:
        return None, '', f'QR kodu pano listelerinde yok: {qyok}'
    if k:
        return k, 'klasor', None
    if kyok:
        return None, '', f'Klasör adındaki kod pano listelerinde yok: {kyok}'
    return None, '', 'QR kodu yok' if not qr else 'QR pano kodu değil'


class Duzen:
    """Hedef klasör adları. Hedefte (yoksa arşivde) aynı grup / bölge / pano için klasör varsa onun yazımı kullanılır."""

    def __init__(self, L, hedef, arsiv=None):
        self.L, self.kokler, self._a = L, [Path(x) for x in (hedef, arsiv) if x], {}

    def _alt(self, d):
        if d not in self._a:
            try:
                self._a[d] = sorted((x.name for x in os.scandir(d) if x.is_dir()), key=lambda n: (len(n), n))
            except OSError:
                self._a[d] = []
        return self._a[d]

    def _ad(self, ust, uyan, yedek):   # ust: her kökte aranacak üst klasörler
        for u in ust:
            for n in self._alt(u) if u else []:
                if uyan(n):
                    return n
        return yedek

    def yer(self, tok):
        g = self.L.kod[tok][0]; b = self.L.bolge(tok)
        if b is None:
            return None
        ga = [self._ad([k], lambda n: n.startswith(g + '-') or n.startswith(g + ' '), None) for k in self.kokler]
        par = [next((x for x in ga if x), GRUP_KLASOR[g])]
        ust = [k / x if x else None for k, x in zip(self.kokler, ga)]
        if b:
            def no(n):
                m = re.match(r'(\d{1,2})\s*[-. ]', n)
                return bool(m) and int(m[1]) == b
            ba = [self._ad([u], no, None) for u in ust]
            par.append(next((x for x in ba if x), f'{b}- {BOLGE[b]}'))
            ust = [u / x if u and x else None for u, x in zip(ust, ba)]
        par.append(self._ad(ust, lambda n: re.sub('[^A-Z0-9]', '', duz(n)) == tok, kod_yaz(tok)))
        return '/'.join(par)


def _ozet(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.digest()


def _guvenli(s):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', '-', s).strip(' .')[:80] or 'klasör'


def planla(kaynaklar, hedef, L, arsiv=None, alt=True, elle=None, ilerleme=None, dur=None, okunmus=None):
    """Hiçbir şey yazmadan plan. elle: {dosya yolu: kod}. ilerleme(yapılan, toplam). okunmus: {dosya: QR} (yeniden okunmaz)."""
    hedef = Path(hedef); elle = elle or {}; okunmus = {} if okunmus is None else okunmus
    dosyalar, hata = is2_bul(kaynaklar, alt, hedef, dur)
    with ThreadPoolExecutor(8) as ex:
        okunan = []
        for i, r in enumerate(ex.map(lambda x: okunmus.get(str(x[0])) or qr_oku(x[0]), dosyalar)):
            if dur and dur():
                ex.shutdown(cancel_futures=True); raise Iptal
            okunan.append(r); okunmus[str(dosyalar[i][0])] = r
            if ilerleme and (i % 20 == 0 or i + 1 == len(dosyalar)):
                ilerleme(i + 1, len(dosyalar))
    D = Duzen(L, hedef, arsiv); oge = []; kaynak_yeri = {}
    for (p, kok), (qr, bozuk) in zip(dosyalar, okunan):
        rel = p.parent.relative_to(kok).parts
        kl = list(reversed(rel)) + [kok.name]
        if bozuk:
            t, kay, neden = None, '', bozuk
        else:
            t, kay, neden = karar(L, qr, kl, elle.get(str(p)))
        yer = D.yer(t) if t else None
        if t and not yer:
            neden = f'{kod_yaz(t)} kodundan bölge net çıkmıyor'; t_ = None
        else:
            t_ = t
        try:
            z = p.stat(); boyut, zaman = z.st_size, z.st_mtime
        except OSError:
            boyut = zaman = 0
        if not t_:   # kaynaktaki klasörü korunur: aynı panonun fotoğrafları bir arada kalsın
            yer = '/'.join([KARAR] + [_guvenli(unquote_plus(x)) for x in (kok.name,) + rel[-2:]])
            ad, n = yer, 1
            while kaynak_yeri.setdefault(yer, p.parent) != p.parent:   # adları aynı iki ayrı klasör (iki kart, iki bölge) birleşmesin
                n += 1; yer = f'{ad} ({n})'
        oge.append({'yol': str(p), 'ad': p.name, 'boyut': boyut, 'zaman': zaman, 'qr': ' '.join(unquote_plus(qr).split())[:120], 'klasor': str(p.parent), 'kod': t_, 'kaynak': kay,
                    'neden': neden, 'yer': yer, 'durum': 'kopya', 'bozuk': bool(bozuk), 'oneri': [] if t_ or bozuk else oneriler(L, qr, kl)})
    _cakisma(oge, hedef, dur)
    return {'oge': oge, 'hata': hata, 'boyut': sum(o['boyut'] for o in oge if o['durum'] == 'kopya')}


def _cakisma(oge, hedef, dur=None):
    """Aynı klasöre düşen aynı içerik bir kez kopyalanır; aynı adlı farklı içerik '(2)' ekiyle yanına konur."""
    icerik, adlar, oz = {}, {}, {}

    def ozet(p):
        if p not in oz:
            oz[p] = _ozet(p)
        return oz[p]
    for o in oge:
        if dur and dur():
            raise Iptal
        y = o['yer']
        if y not in icerik:
            icerik[y], adlar[y] = {}, set()
            try:
                for e in os.scandir(hedef / y):
                    if e.is_file() and not e.name.endswith('.yaziliyor'):   # yarıda kalan kopyanın artığı çekim sayılmaz: 'zaten var' denip atlanıyordu (23.12.2026)
                        z = e.stat(); icerik[y].setdefault(z.st_size, []).append((e.path, True, z.st_mtime)); adlar[y].add(e.name.casefold())
            except OSError:
                pass
        ayni = None
        for p, eski, zaman in icerik[y].get(o['boyut'], []):
            try:
                # daha önce buradan kopyalanmış (ad, boyut ve çekim zamanı aynı): ağdan baştan okunmaz (robocopy ile aynı ölçüt)
                if eski and os.path.basename(p).casefold() == o['ad'].casefold() and abs(zaman - o['zaman']) <= 2 or ozet(p) == ozet(o['yol']):
                    ayni = eski; break
            except OSError:
                pass
        if ayni is not None:
            o['durum'] = 'var' if ayni else 'tekrar'; continue
        ad, n = o['ad'], 1
        while ad.casefold() in adlar[y]:
            n += 1; ad = f"{Path(o['ad']).stem} ({n}){Path(o['ad']).suffix}"
        o['hedef_ad'] = ad; adlar[y].add(ad.casefold()); icerik[y].setdefault(o['boyut'], []).append((o['yol'], False, o['zaman']))


def uygula(plan, hedef, liste_kok=None, ilerleme=None, dur=None):
    """Planı kopyalar. Döner: {kopya, hata: [[dosya, neden]], liste}."""
    hedef = Path(hedef); hedef.mkdir(parents=True, exist_ok=True)
    isler = [o for o in plan['oge'] if o['durum'] == 'kopya']
    bos = shutil.disk_usage(hedef).free
    if plan['boyut'] + 50_000_000 > bos:
        raise ValueError(f"Hedef diskte yer yetmiyor: {plan['boyut'] / 1e9:.1f} GB gerekiyor, {bos / 1e9:.1f} GB boş.")
    import rapor_index
    import toplu_rapor as tr
    kopya, hata, iptal, kokler = 0, [], False, {str(Path(o['yol']).anchor) for o in isler} | {str(hedef)}
    agda = any(rapor_index._ag_yolu(k) for k in kokler)

    def tek(o):
        h = hedef / o['yer'] / o['hedef_ad']; son = 0
        while True:
            if dur and dur():
                return None
            try:
                os.makedirs(tr.uzun(h.parent), exist_ok=True)
                if tr.kopyala_atomik(o['yol'], h, ustune=False):
                    return ''
                neden = tr.KOPYA_NEDEN.metin
            except OSError as e:
                neden = e.strerror or str(e)
            if all(os.path.isdir(k) for k in kokler):   # yerler ulaşılabilir: sorun bu dosyada (bir kez daha denenir)
                if son:
                    return neden
                son = 1; time.sleep(1); continue
            t = time.time()   # ağ koptu: en çok 2 dk beklenir
            while not all(os.path.isdir(k) for k in kokler):
                if dur and dur():
                    return None
                if time.time() - t > AG_BEKLE:
                    raise ValueError('Ağ bağlantısı koptu (VPN). Kopyalananlar yerinde; bağlantı gelince yeniden önizleyip kalanları kopyalayın.')
                time.sleep(2)

    ex = ThreadPoolExecutor(4 if agda else 2); it = iter(isler); surer = {}; yapilan = 0
    try:
        while True:
            while len(surer) < 8 and (o := next(it, None)):   # az az verilir: Durdur hemen işlesin
                surer[ex.submit(tek, o)] = o
            if not surer:
                break
            for f in wait(surer, return_when=FIRST_COMPLETED)[0]:
                o = surer.pop(f); neden = f.result(); yapilan += 1
                if neden is None:
                    iptal = True
                elif neden:
                    hata.append([o['yol'], neden])
                else:
                    o['durum'] = 'tamam'; kopya += 1
            if ilerleme:
                ilerleme(yapilan, len(isler))
    finally:
        ex.shutdown(cancel_futures=True)
    bak = [o for o in plan['oge'] if not o['kod'] and o['durum'] in ('tamam', 'var')]
    if bak:
        s = ['Bu klasördeki çekimlerin hangi panoya ait olduğuna karar verilemedi. Lütfen tek tek bakın.', '']
        s += [f"{o['yer'][len(KARAR) + 1:]}/{o.get('hedef_ad', o['ad'])}  |  {o['neden']}" + (f"  |  QR: {o['qr']}" if o['qr'] else '') + f"  |  Geldiği yer: {o['klasor']}" for o in bak]
        f = hedef / KARAR / 'NEDEN.txt'
        try:   # önceki klasörlemelerin satırları kalsın
            s += [x for x in f.read_text(encoding='utf-8-sig', errors='replace').splitlines()[2:] if x and x not in s]
        except OSError:
            pass
        f.write_bytes('\r\n'.join(s).encode('utf-8-sig'))
    return {'kopya': kopya, 'hata': hata, 'iptal': iptal, 'liste': liste_kopyala(hedef, liste_kok) if liste_kok and not iptal else 0}


def bekleyen(kokler, L, dur=None):
    """Kopyalandıktan sonra KARAR klasöründe duran çekimler: [{kok, yol, ad, klasor, qr, neden, oneri}]. Hiçbir şey yazmaz."""
    out = []
    for kok in kokler:
        k = Path(kok) / KARAR
        dosyalar = is2_bul([k], dur=dur)[0] if k.is_dir() else []
        with ThreadPoolExecutor(8) as ex:
            for (p, _), (qr, bozuk) in zip(dosyalar, ex.map(lambda x: qr_oku(x[0]), dosyalar)):
                kl = list(reversed(p.parent.relative_to(k).parts))
                t, _n, neden = (None, '', bozuk) if bozuk else karar(L, qr, kl)
                if t:
                    neden = 'Kod artık pano listelerinde var' if L.bolge(t) is not None else f'{kod_yaz(t)} kodundan bölge net çıkmıyor'
                out.append({'kok': str(kok), 'yol': str(p), 'ad': p.name, 'klasor': ' / '.join(reversed(kl)), 'neden': neden, 'bozuk': bool(bozuk),
                            'qr': ' '.join(unquote_plus(qr).split())[:120], 'oneri': oneriler(L, qr, kl)})
    return out


def oneriler(L, qr, klasorler):
    """Karar verilemeyen çekimde görülen, listede olan ve yeri belli kodlar (kullanıcıya düğme olarak sunulur)."""
    t = [L.coz(x)[0] for x in [qr, *klasorler]]
    return [kod_yaz(x) for x in dict.fromkeys(t) if x and L.bolge(x) is not None]


def yerlestir(ogeler, kod, L, arsiv=None):
    """KARAR klasöründeki çekimleri kullanıcının söylediği panonun klasörüne taşır (aynı kök içinde). Üstüne yazmaz.
    Döner: {tasinan: [[eski, yeni]], ayni: [ad], yer}."""
    import toplu_rapor as tr
    t, yok = L.coz(kod)
    if not t:
        raise ValueError(f'Bu kod pano listelerinde yok: {yok or kod}')
    r = {'tasinan': [], 'ayni': [], 'yer': '', 'kod': kod_yaz(t), 'hata': []}
    yerler = {kok: Duzen(L, kok, arsiv).yer(t) for kok in dict.fromkeys(o['kok'] for o in ogeler)}
    if not all(yerler.values()):
        raise ValueError(f'{kod_yaz(t)} kodundan bölge net çıkmıyor; dosyayı elle taşıyın.')
    for kok, yer in yerler.items():   # bundan sonra hata yükselmez: taşınanların listesi geri almak için hep döner
        r['yer'] = yer; d = Path(kok) / yer
        for o in (o for o in ogeler if o['kok'] == kok):
            p = Path(o['yol'])
            try:
                os.makedirs(tr.uzun(d), exist_ok=True); var = {x.name.casefold(): x for x in d.iterdir() if x.is_file() and x.suffix != '.yaziliyor'}
                b = p.stat().st_size
                if any(x.stat().st_size == b and _ozet(x) == _ozet(p) for x in var.values()):
                    r['ayni'].append(p.name); continue
                ad, n = p.name, 1
                while ad.casefold() in var:
                    n += 1; ad = f'{p.stem} ({n}){p.suffix}'
                os.rename(tr.uzun(p), tr.uzun(d / ad)); r['tasinan'].append([str(p), str(d / ad)])
            except OSError as e:
                r['hata'].append(f'{p.name}: {e.strerror or e}')
        _karar_topla(Path(kok) / KARAR)
    return r


def deneme(klasor, dosyalar):
    """Teşhis: seçilen klasöre birkaç IS2'yi klasörlemenin kopyalama işleviyle yazıp geri siler. Satır satır sonuç döner."""
    import rapor_index
    import toplu_rapor as tr
    ag = lambda p: 'ağda' if rapor_index._ag_yolu(p) else 'bu bilgisayarda'  # noqa: E731
    d = Path(klasor) / f'_klasor_denemesi_{os.getpid()}'; out = [f'Denenen yer: {klasor} ({ag(klasor)})']; yazilan = []
    try:
        t = time.time(); d.mkdir(); out.append(f'Klasör açma izni: tamam ({time.time() - t:.1f} sn)')
        t = time.time(); top = 0
        for p in map(Path, dosyalar[:5]):
            if not tr.kopyala_atomik(p, d / p.name, ustune=False):
                out.append('HATA kopyalama: ' + tr.KOPYA_NEDEN.metin); return out
            yazilan.append(d / p.name); top += p.stat().st_size
        sn = max(time.time() - t, .001)
        out.append(f'Kopyalama: tamam ({len(yazilan)} dosya, {top / 1e6:.1f} MB, {sn:.1f} sn, {top / 1e6 / sn:.1f} MB/sn)')
        out.append('İçerik denetimi: ' + ('tamam' if all(_ozet(a) == _ozet(b) for a, b in zip(dosyalar, yazilan)) else 'HATA, kopya farklı'))
        out.append('Üstüne yazmama: ' + ('HATA, üstüne yazdı' if tr.kopyala_atomik(dosyalar[0], yazilan[0], ustune=False) else 'tamam'))
        y = yazilan[0].with_name('tasindi.is2'); os.rename(yazilan[0], y); yazilan[0] = y; out.append('Ad değiştirme: tamam')
        L = [qr_oku(p) for p in yazilan]; out.append(f'Karekod okuma: {sum(1 for q, e in L if q and not e)} / {len(L)} çekimde pano kodu okundu' ); out += [f'HATA çekim dosyası: {Path(p).name}: {e}' for p, (_, e) in zip(dosyalar, L) if e]
    except OSError as e:
        out.append(f'HATA: {e.strerror or e}')
    finally:   # yalnız bu denemenin yazdıkları
        for p in yazilan:
            try:
                p.unlink()
            except OSError:
                pass
        try:
            d.rmdir(); out.append('Geri silme: tamam, geride dosya kalmadı')
        except OSError:
            if d.exists():
                out.append(f'Deneme klasörü silinemedi, elle silebilirsiniz: {d.name}')
    return out


def geri_al(tasinan):
    """Son yerleştirmeyi geri alır (yalnız yeniden adlandırma)."""
    n = 0
    for eski, yeni in tasinan:
        if Path(yeni).is_file() and not Path(eski).exists():
            Path(eski).parent.mkdir(parents=True, exist_ok=True); os.rename(yeni, eski); n += 1
    return n


def _karar_topla(k):
    """Boşalan alt klasörleri kaldırır; NEDEN.txt'den artık orada olmayanların satırını çıkarır, hiç çekim kalmadıysa siler."""
    for d, _, _ in os.walk(k, topdown=False):
        try:
            os.rmdir(d)   # yalnız boşsa silinir
        except OSError:
            pass
    f = k / 'NEDEN.txt'
    try:
        s = f.read_text(encoding='utf-8-sig', errors='replace').splitlines()
        kal = [x for x in s[2:] if x and (k / x.split('  |  ')[0]).is_file()]
        if kal:
            f.write_bytes('\r\n'.join(s[:2] + kal).encode('utf-8-sig'))
        elif not is2_bul([k])[0]:
            f.unlink(); os.rmdir(k)
    except OSError:
        pass


def liste_kopyala(hedef, liste_kok):
    """Hedefte pano listesi yoksa Excel'leri de koyar: klasör tek başına arşiv olarak açılabilsin."""
    e = tp.elle_liste(); kay = [e] if e else [d for d in Path(liste_kok).iterdir() if d.is_dir() and tp.liste_klasoru_mu(d.name)]
    ad = kay and (kay[0].name if tp.liste_klasoru_mu(kay[0].name) else '01-PANO LİSTELERİ')
    if not kay or any(d.is_dir() and (d.name.startswith('01') or tp.liste_klasoru_mu(d.name)) and d.name != ad for d in Path(hedef).iterdir()):
        return 0
    from rapor_index import yaz_atomik
    d = Path(hedef) / ad; d.mkdir(exist_ok=True); n = 0   # klasör varsa yalnız eksikler: önceki kopya yarıda kesilmiş olabilir
    for f in sorted(kay[0].glob('*.xlsx')):
        if not f.name.startswith('~$') and not (d / f.name).exists():
            yaz_atomik(d / f.name, f.read_bytes()); z = f.stat(); os.utime(d / f.name, (z.st_atime, z.st_mtime)); n += 1
    return n


class Is:
    """Arayüzdeki klasörleme işi (aynı anda tek iş). asama: bos | plan | hazir | kopya | bitti."""

    def __init__(self):
        self.kilit = threading.RLock(); self.kaynak = []; self.hedef = ''; self.alt = True; self.bek = []; self.son = []; self.liste_kok = ''; self.adlar = {}
        self._bosalt()

    def _bosalt(self):
        self.asama = 'bos'; self.plan = None; self.elle = {}; self.okunmus = {}; self.yapilan = self.toplam = 0; self.hata = ''; self.sonuc = None; self._dur = False

    def mesgul(self):
        return self.asama in ('plan', 'kopya')

    def degis(self, **k):   # girdi değişince eski önizleme geçersiz
        with self.kilit:
            if self.mesgul():
                raise ValueError('Klasörleme sürüyor; önce durdurun.')
            for a, v in k.items():
                setattr(self, a, v)
            self._bosalt()

    def _ilerle(self, i, n):
        self.yapilan, self.toplam = i, n

    def _denetle(self):
        if not self.kaynak:
            raise ValueError('Önce klasör ya da IS2 dosyası ekleyin.')
        if not self.hedef:
            raise ValueError('Önce çıktı klasörünü seçin.')
        h = os.path.normcase(os.path.abspath(self.hedef))
        for k in self.kaynak:
            if h == os.path.normcase(os.path.abspath(k)):
                raise ValueError('Çıktı klasörü, okunacak klasörün kendisi olamaz. Başka ya da yeni bir klasör seçin.')

    def _baslat(self, asama, f):
        geri = 'hazir' if asama == 'kopya' else 'bos'
        self.asama = asama; self._dur = False; self.hata = ''; self.yapilan = self.toplam = 0

        def calis():
            try:
                f()
            except Iptal:
                self.hata = 'Durduruldu.'; self.asama = geri
            except Exception as e:  # noqa: BLE001
                self.hata = str(e) if isinstance(e, ValueError) else f'{type(e).__name__}: {e}'; self.asama = geri
        threading.Thread(target=calis, daemon=True).start()

    def onizle(self, arsiv=None, onbellek=None, elle=None):
        with self.kilit:
            if self.mesgul():
                raise ValueError('Klasörleme zaten sürüyor.')
            self._denetle()
            if elle is None:
                self.elle = {}; self.okunmus = {}
            else:
                self.elle.update(elle)
            self.sonuc = None

            def f():
                L = Listeler(self.liste_kok, onbellek)
                if not L.kod:
                    raise ValueError('Pano listeleri (01-PANO LİSTELERİ içindeki Excel dosyaları) bulunamadı; kodlar tanınamaz. Yerini Pano listesi sayfasındaki ya da Ayarlar’daki “Excel klasörü” düğmesiyle gösterin.')
                self.plan = planla(self.kaynak, self.hedef, L, arsiv, self.alt, self.elle, self._ilerle, lambda: self._dur, self.okunmus)
                self.adlar = {o['kod']: L.kod[o['kod']][1] for o in self.plan['oge'] if o['kod']}
                self.asama = 'hazir'
            self._baslat('plan', f)

    def kopyala(self, bitince=None):
        with self.kilit:
            if self.asama != 'hazir':
                raise ValueError('Önce önizleyin.')

            def f():
                self.sonuc = uygula(self.plan, self.hedef, self.liste_kok, self._ilerle, lambda: self._dur)
                self.asama = 'bitti'
                if bitince:
                    bitince(self.sonuc)
            self._baslat('kopya', f)

    def durdur(self):
        self._dur = True

    def elle_yaz(self, no, kod, **k):
        """Karar verilemeyen çekimlerin (plandaki sıra numaraları) panosunu kullanıcı belirler."""
        if self.asama != 'hazir':
            raise ValueError('Önce önizleyin.')
        self.onizle(elle={self.plan['oge'][n]['yol']: kod for n in no if not self.plan['oge'][n]['kod']}, **k)

    def gruplar(self):
        G = {}
        for n, o in enumerate(self.plan['oge']):
            if not o['kod']:
                g = G.setdefault((o['neden'], o['qr'] or o['klasor']), {'yer': set(), 'klasor': unquote_plus(o['klasor']), 'neden': o['neden'], 'qr': o['qr'], 'no': [], 'oneri': o['oneri'], 'bozuk': o['bozuk']})
                g['no'].append(n); g['yer'].add(o['klasor'])
        return [{**g, 'yer': len(g['yer'])} for g in G.values()]

    def durum(self):
        r = {'kaynak': self.kaynak, 'hedef': self.hedef, 'alt': self.alt, 'asama': self.asama, 'yapilan': self.yapilan,
             'toplam': self.toplam, 'hata': self.hata, 'sonuc': self.sonuc}
        P = self.plan
        if r['asama'] not in ('hazir', 'bitti') or not P:
            return r
        A = {}
        for o in P['oge']:
            if o['kod']:
                x = o['yer'].split('/')
                p = A.setdefault(x[0], {}).setdefault(x[1] if len(x) == 3 else '', {}).setdefault(
                    o['kod'], {'n': 0, 'yeni': 0, 'elle': 0, 'klasor': 0, 'kod': x[-1], 'ad': ' / '.join(self.adlar.get(o['kod'], []))})
                p['n'] += 1; p['yeni'] += o['durum'] == ('tamam' if r['asama'] == 'bitti' else 'kopya')
                p['elle'] += o['kaynak'] == 'elle'; p['klasor'] += o['kaynak'] == 'klasor'

        def sira(ad):
            m = re.match(r'\d+', ad)
            return int(m[0]) if m else 0
        r['agac'] = [{'ad': g, 'bolge': [{'ad': b, 'pano': [ps[t] for t in sorted(ps)]} for b, ps in sorted(bs.items(), key=lambda x: sira(x[0]))]}
                     for g, bs in sorted(A.items())]
        r['kararsiz'] = self.gruplar()

        def say(f):
            return sum(1 for o in P['oge'] if f(o))
        r['say'] = {'dosya': len(P['oge']), 'kopya': say(lambda o: o['durum'] == ('tamam' if r['asama'] == 'bitti' else 'kopya')),
                    'var': say(lambda o: o['durum'] == 'var'), 'tekrar': say(lambda o: o['durum'] == 'tekrar'),
                    'kararsiz': say(lambda o: not o['kod']), 'pano': len({o['kod'] for o in P['oge'] if o['kod']}), 'boyut': P['boyut']}
        r['okunamayan'] = P['hata'][:20]
        return r
