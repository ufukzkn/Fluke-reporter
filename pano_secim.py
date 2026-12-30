"""Çekimin panosunu uygulamadan seçme (22.12.2026). İki durum için: (1) pano listesinde aynı kod birden çok panoya verilmiş,
(2) kamerayla pano etiketi yerine başka bir karekod okutulmuş. Seçim çekimin içeriğine (sha) bağlıdır; IS2'ye, klasöre ve Excel'e
dokunulmaz. Ortak klasörde bilgisayar başına bir dosya (yalnız sona eklenir): <_sistem>/pano_secimleri/<pc>.jsonl; aynı çekim için
en son seçim geçerlidir. Raporlar ve listeler yerel birleşik kopyayı (ciktilar/_pano_secimleri.json) okur."""
import contextlib
import hashlib
import json
import os
import pathlib
import re
import threading
import time
import uuid

import rapor_index
import termal_pilot as tp

YEREL = rapor_index.OUT / '_pano_secimleri.json'
_KILIT = threading.RLock()
_BELLEK = [None, {}]   # (dosya imzası, içerik)
NOT_BASI = ('Excel adayları', 'Bu kod pano listesinde', 'Pano uygulamada seçildi', 'Kameranın okuduğu', 'Klasör yeri')   # bu modülün notları her seferinde yeniden yazılır; metinlerinde '; ' olmamalı (ayraç)


_pc = rapor_index.pc_adi


def _hepsi():
    """{sha: seçim} — kaldırılanlar (kod boş) dahil."""
    try:
        st = YEREL.stat(); im = (st.st_size, st.st_mtime_ns)
    except OSError:
        return {}
    with _KILIT:
        if _BELLEK[0] != im:
            try:
                _BELLEK[1] = json.loads(YEREL.read_text(encoding='utf-8'))
            except OSError:
                return _BELLEK[1]
            except ValueError:   # bozuk dosya: kopyası kalsın (gönderilmemiş seçim içerebilir); gönderilmişler ortak klasörden geri gelir
                try:
                    os.replace(YEREL, YEREL.with_suffix('.bozuk'))
                except OSError:
                    pass
                rapor_index._kayit(f'PANO SEÇİMİ yerel dosya bozuk, kenara alındı: {YEREL.with_suffix(".bozuk").name}'); return _BELLEK[1]
            _BELLEK[0] = im
        return _BELLEK[1]


def _anahtar(x):
    return float(x['zaman']), str(x.get('uid'))


@contextlib.contextmanager
def _kilitli():
    """Yerel dosyayı okuyup yazarken: iş parçacıkları ve süreçler (arayüz, rapor üretimi) arasında tek yazan."""
    with _KILIT:
        with open(YEREL.with_suffix('.kilit'), 'ab') as h:
            try:
                import msvcrt
            except ImportError:
                msvcrt = None
            for i in range(200 if msvcrt else 0):
                try:
                    h.seek(0); msvcrt.locking(h.fileno(), msvcrt.LK_NBLCK, 1); break
                except OSError:
                    if i == 199:
                        raise
                    time.sleep(.05)
            try:
                yield
            finally:
                if msvcrt:
                    h.seek(0); msvcrt.locking(h.fileno(), msvcrt.LK_UNLCK, 1)


def _yaz(d):
    rapor_index.yaz_atomik(YEREL, json.dumps(d, ensure_ascii=False), 20)


def etkin():
    """{sha: {'kod', 'ad', 'yol', …}} — geçerli seçimler."""
    return {s: x for s, x in _hepsi().items() if x.get('kod')}


def ekle(cekimler, kod, ad):
    """cekimler: [(sha, arşive göre yol)]. kod boşsa seçim kaldırılır. Ortak klasöre esitle() gönderir."""
    with _kilitli():
        d = dict(_hepsi())
        for sha, yol in cekimler:
            e = d.get(sha) or {}; ham = time.time(); onceki = float(e.get('onceki') if e.get('bekler') and 'onceki' in e else e.get('zaman') or 0)
            z = max(ham + _SAAT[0], float(e.get('zaman') or 0) + .001)   # geçici; kesin zaman gönderirken ortak klasörün saatiyle (_damga)
            d[sha] = {'sha': sha, 'yol': yol, 'kod': kod, 'ad': ad, 'zaman': z, 'pc': _pc(), 'uid': uuid.uuid4().hex[:12], 'bekler': True, 'ham': ham, 'onceki': onceki}
        _yaz(d)


_ESITLE = threading.Lock(); _UYARI = set()
_SAAT = [0.0]   # ortak klasörün saati eksi bu bilgisayarın saati (sn); esitle() ölçer. Saati yanlış bilgisayarın seçimi sıralamayı bozmasın


def _damga(x):
    """Gönderilecek seçimin ortak saate göre zamanı; değiştirdiği seçimden her zaman sonra. ham: basıldığı andaki yerel saat."""
    if 'ham' in x:
        return max(x['ham'] + _SAAT[0], x.get('onceki', 0) + .001)
    return float(x['zaman']) + _SAAT[0] - x.get('saat', 0.0)   # 1.7.4 ve öncesinden bekleyen


_YEREL_ALAN = ('bekler', 'saat', 'ham', 'onceki')


def _saat_olc(dz):
    import toplu_rapor
    fark = toplu_rapor.simdi(dz) - time.time(); _SAAT[0] = fark if abs(fark) > 5 else 0.0   # birkaç saniyelik fark önemsiz


def esitle(sis):
    """Gönderilmemiş seçimleri ortak klasöre yazar, öteki bilgisayarlarınkini alır. Değişiklik geldiyse True. Ağ yoksa OSError.
    Ağ işleri yerel kilit dışında yapılır (yavaş ağ sayfayı bekletmesin); yerel dosya en sonda yeniden okunup birleştirilir."""
    dz = pathlib.Path(sis) / 'pano_secimleri'
    with _ESITLE:
        d = _hepsi(); bekler = [x for x in d.values() if x.get('bekler')]
        f = dz / (re.sub(r'[^\w.-]', '_', _pc()) + '.jsonl'); hata = None
        if d and not bekler and pathlib.Path(sis).parent.is_dir() and not f.exists():   # rapor klasörü değişti: bu bilgisayarın seçimleri oraya da
            bekler = [x for x in d.values() if x.get('pc') == _pc()]
        if bekler:
            try:
                if not pathlib.Path(sis).parent.is_dir():
                    raise OSError('rapor klasörüne ulaşılamıyor')
                dz.mkdir(parents=True, exist_ok=True); _saat_olc(dz)
                bekler = [{**x, 'zaman': _damga(x)} if x.get('bekler') else x for x in bekler]
                with open(f, 'ab+') as h:   # önceki yazma yarıda kesildiyse yeni satır ona yapışmasın
                    h.seek(0, 2); bas = b''
                    if h.tell():
                        h.seek(-1, 2); bas = b'' if h.read(1) == b'\n' else b'\n'
                    h.write(bas + ''.join(json.dumps({k: v for k, v in x.items() if k not in _YEREL_ALAN}, ensure_ascii=False) + '\n' for x in bekler).encode('utf-8'))
            except OSError as ex:
                hata = ex; bekler = []
        gelen = {}
        for g in sorted(dz.glob('*.jsonl')) if dz.is_dir() else []:
            try:
                metin = g.read_text(encoding='utf-8', errors='replace'); _UYARI.discard(g.name)
            except OSError as ex:   # bir bilgisayarın dosyası okunamıyorsa ötekilerinki yine alınsın
                if g.name not in _UYARI:
                    _UYARI.add(g.name); rapor_index._kayit(f'PANO SEÇİMİ {g.name} okunamadı: {ex}')
                continue
            for sat in metin.split('\n'):
                try:
                    x = json.loads(sat); anahtar = _anahtar(x); e = gelen.get(x['sha'])
                except (ValueError, KeyError, TypeError):
                    continue
                if e is None or anahtar > _anahtar(e):
                    gelen[x['sha']] = x
        degisti = False; gitti = {x['uid']: x for x in bekler}
        with _kilitli():
            d = dict(_hepsi()); yaz = False
            for sha, x in list(d.items()):
                if x.get('bekler') and x.get('uid') in gitti:
                    d[sha] = {k: v for k, v in gitti[x['uid']].items() if k not in _YEREL_ALAN}; yaz = True
            for sha, x in gelen.items():
                if sha not in d or _anahtar(x) > _anahtar(d[sha]):
                    d[sha] = x; degisti = True
            if degisti or yaz:
                _yaz(d)
        if hata and not degisti:
            raise hata
        return degisti


# ---------------------------------------------------------------- adlandırma
def adlandir(grup, klasor, kimlik, books, secim=None, notu=''):
    """Çekimin pano kodu, adı, eşleşme durumu ve okuma notu. read_capture'ın sonucunu günceller: pano listesi (Excel) ya da
    seçim sonradan değişince IS2 yeniden okunmadan düzelir."""
    kk, kq = tp.short_code(klasor, grup), tp.short_code(kimlik or '', grup)
    kod = kk or kq
    adlar = sorted(books.get(tp.CATALOGUES.get(grup, ''), {}).get(tp.token(kod), ())) if kod else []
    notlar = [n for n in (notu or '').split('; ') if n and not n.startswith(NOT_BASI)]
    ad = ''
    if kk and kq and tp.token(kk) != tp.token(kq):
        es = 'Klasör ve dosya kimliği farklı'; notlar.append(f'Kameranın okuduğu kod ({kq}) bulunduğu klasörle ({kk}) aynı değil')
    elif len(adlar) == 1:
        ad = adlar[0]; es = 'Excel eşleşti' if kk else 'Gömülü kimlik Excel ile eşleşti'
    elif adlar:
        es = 'Birden fazla pano adı'; ad = ' ya da '.join(adlar)
        notlar.append('Bu kod pano listesinde birden çok panoya verilmiş (' + ' | '.join(adlar).replace(';', ',') + '), hangisi olduğu seçilmedi')
    else:
        es = 'Pano adı eşleşmedi'
        if not kod:
            es = 'Karekod pano kodu değil'
            notlar.append('Kameranın okuduğu karekod pano kodu değil (büyük olasılıkla yanlış etiket okutulmuş)')
    pano = kod or rapor_index.kod_okunur(klasor)
    if secim and secim.get('kod'):
        notlar = [n for n in notlar if not n.startswith(NOT_BASI)]
        if tp.token(secim['kod']) != tp.token(pano):
            notlar.append(f'Pano uygulamada seçildi (kameranın okuduğu: {pano})')
        pano, ad, es = secim['kod'], secim.get('ad') or '', 'Uygulamada seçildi'
    return {'pano': pano, 'ad': ad, 'eslesme': es, 'okuma_notu': '; '.join(notlar)}


TESIS = {'03': ('U1',), '04': ('U2',), '05': ('U3',), '06': ('U4', 'OCT')}   # fabrika klasörü → oradaki pano kodlarının başı (dört listede de istisnasız)


def yer_notu(yol, grup, klasor, kimlik=''):
    """Pano klasörü yanlış fabrikaya ya da alana konmuş mu? Kodun başı fabrikayı, sonraki iki hanesi bölgeyi söyler; alan klasörünün adı bölge
    numarasıyla başlar. Karşılaştırılamıyorsa boş. (Üretim 1'in kodlarında bölge ancak 0 ile başlıyorsa bellidir, bk. pano_klasorle.bolge.)"""
    kod = tp.short_code(klasor, grup) or tp.short_code(kimlik or '', grup); t = tp.token(kod); bas = next((b for b in TESIS.get(grup, ()) if t.startswith(b)), None)
    if grup not in TESIS or not kod:
        return ''
    if not bas:
        return f'Klasör yeri: {kod} kodu {tp.GROUPS[grup]} fabrikasının değil, klasör yanlış yere konmuş olabilir'
    p = yol.split('/'); m = re.match(r'\s*(\d{1,2})(?!\d)', p[-3]) if len(p) >= 4 else None; b = t[len(bas):][:2]
    if m and b.isdigit() and (grup != '03' or b[0] == '0') and int(m[1]) != int(b):
        return f'Klasör yeri: {kod} kodu {int(b)}. bölgenin panosu ama klasörü "{p[-3]}" altında, yanlış yere konmuş olabilir'
    return ''


def tazele(idx, cekimler, books):
    """İndeksteki pano kodu / adı / notu güncel liste ve seçimlerle eşitler. cekimler: [(yol, grup, klasör adı)]. Değişen satır sayısı."""
    S = etkin(); var = {r['yol']: r for r in idx.q('SELECT yol, sha, pano, ad, eslesme, okuma_notu, kimlik FROM dosya')}
    is_ = []
    for yol, g, kl in cekimler:
        r = var.get(yol)
        if not r:
            continue
        y = adlandir(g, kl, r['kimlik'], books, S.get(r['sha']), r['okuma_notu'])
        if r['sha'] not in S and (n := yer_notu(yol, g, kl, r['kimlik']).replace(';', ',')):
            y['okuma_notu'] = '; '.join(x for x in (y['okuma_notu'], n) if x)
        if any((r[k] or '') != y[k] for k in y):
            is_.append((y['pano'], y['ad'], y['eslesme'], y['okuma_notu'], yol))
    if is_:
        with idx.db.islem():
            idx.db.executemany('UPDATE dosya SET pano=?, ad=?, eslesme=?, okuma_notu=? WHERE yol=?', is_)
    return len(is_)


# ---------------------------------------------------------------- raporun güncelliği
_LISTE = {}


def _adlar(kok):
    k = str(kok); v = _LISTE.get(k)
    if not v or time.time() - v[0] > 60:
        diag = []
        try:
            B = tp.load_catalogues(pathlib.Path(kok), diag, onbellek=rapor_index.OUT / '_pano_listeleri.json')
        except OSError:
            B = {}
        if any(x['durum'] == tp.LISTE_OKUNAMADI and tp.token(pathlib.Path(x['yol']).stem) not in B for x in diag):
            B = {}   # bir Excel o an okunamadı: "liste değişti" sanılıp raporlar adsız yenilenmesin
        t = {}
        for ad in sorted(B):
            for tok, n in B[ad].items():
                t.setdefault(tok, []).append(f'{ad}:' + '|'.join(sorted(n)))
        v = _LISTE[k] = (time.time(), t)
    return v[1]


def imzalar(kok, uyeler):
    """{'liste': …, 'secim': …}: verilen pano klasörlerinin Excel'deki adları ve bu klasörlerdeki seçimler. Raporun hangi nedenle
    eskidiğini ayırmak için iki ayrı imza; seçim yoksa boş. Liste okunamadıysa 'liste' boş kalır (karşılaştırılmaz)."""
    kok = pathlib.Path(kok); T = _adlar(kok); bas = []; h = hashlib.sha1()
    for u in sorted(pathlib.Path(x) for x in uyeler):
        y = u.relative_to(kok).as_posix() if u.is_relative_to(kok) else u.as_posix()
        bas.append(y if u.suffix.lower() == '.is2' else '' if y == '.' else y + '/')
        h.update((u.name + '=' + ';'.join(T.get(tp.token(u.name), ())) + '\n').encode())
    S = sorted((x['yol'], s, x['kod'], x.get('ad') or '') for s, x in etkin().items() if any(x['yol'].startswith(b) for b in bas))
    return {'liste': h.hexdigest()[:12] if T else '', 'secim': hashlib.sha1(json.dumps(S).encode()).hexdigest()[:12] if S else ''}


def kapsam(kok, yollar):
    """Rapor kaynaklarının (klasör / IS2) imzaları; tek tek pano klasörlerine indirgenir."""
    f = rapor_index.is2_bilgi(yollar)
    y = imzalar(kok, {p.parent for p in f}); s = imzalar(kok, f)
    return {'liste': y['liste'], 'secim': s['secim']}


# ---------------------------------------------------------------- tahmin
def _sira(kod):
    m = re.fullmatch(r'(OCT|U\d)(\d{2})(\d{3,4})', tp.token(kod))
    return (m[1], m[2], int(m[3])) if m else None


def tahmin(once, sonra, listede, cekilen, en_cok=6):
    """Yanlış okutulan karekod için olası panolar: çekim sırasında önceki ve sonraki pano arasında kalan ya da onlarla aynı
    bölgede olup hiç çekimi olmayan listedeki kodlar. listede: {anahtar: ad}. [(anahtar, güçlü mü)]"""
    a, b = _sira(once or ''), _sira(sonra or ''); bos = [(t, _sira(t)) for t in listede if t not in cekilen]
    bos = [(t, s) for t, s in bos if s]
    if a and b and a[:2] == b[:2]:
        ara = [t for t, s in bos if s[:2] == a[:2] and min(a[2], b[2]) < s[2] < max(a[2], b[2])]
        if ara:
            return [(t, len(ara) == 1) for t in sorted(ara)[:en_cok]]
    ayni = [(t, s) for t, s in bos if any(x and s[:2] == x[:2] for x in (a, b))]
    ayni.sort(key=lambda r: min(abs(r[1][2] - x[2]) for x in (a, b) if x and x[:2] == r[1][:2]))
    return [(t, False) for t, _ in ayni[:en_cok]]
