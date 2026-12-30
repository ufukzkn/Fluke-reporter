"""Bilgisayarlar arasında analiz kaydı (22.12.2026). Analiz sonuçları (JSON) zaten ortak klasördeydi, ama "hangi dosya hangi analiz"
bilgisi yalnız raporu üreten bilgisayarda duruyordu: öteki bilgisayarın envanteri ve bulguları boş kalıyordu. Her bilgisayar kendi dosya
listesini <_sistem>/dosya_kaydi/<pc>.json.gz olarak paylaşır; öteki bunu okur, eksik analizleri ortak klasörden alır. Görüntüler
paylaşılmaz (gerekince IS2'den çıkarılır). IS2'ler okunmaz; eşleşme yol + boyut + değişme zamanı aynıysa kabul edilir."""
import concurrent.futures as cf
import gzip
import hashlib
import json
import os
import pathlib
import re

import rapor_index

ALAN = ('yol', 'boyut', 'mtime', 'sha', 'grup', 'alan', 'pano', 'ad', 'tarih', 'kimlik', 'eslesme', 'okuma_notu')
_ONCEKI = {}   # ortak dosya → son okunan (boyut, zaman)


def _dosya(sis, pc):
    return pathlib.Path(sis) / 'dosya_kaydi' / (re.sub(r'[^\w.-]', '_', pc) + '.json.gz')


def paylas(idx, sis, pc, yollar):
    """Bu bilgisayarın dosya listesini ortak klasöre yazar (yalnız değiştiyse). Yazdıysa True."""
    Y = set(yollar)
    R = sorted([r[k] for k in ALAN] for r in idx.q('SELECT * FROM dosya') if r['yol'] in Y)
    if not R or not pathlib.Path(sis).parent.is_dir():
        return False
    veri = json.dumps({'surum': 1, 'pc': pc, 'dosya': R}, ensure_ascii=False).encode('utf-8')
    f = _dosya(sis, pc); oz = f'{hashlib.sha1(veri).hexdigest()} {f}'; im = rapor_index.OUT / '_dosya_kaydi.txt'
    try:
        if im.read_text(encoding='utf-8') == oz and f.exists():
            return False
    except OSError:
        pass
    f.parent.mkdir(parents=True, exist_ok=True); rapor_index.yaz_atomik(f, gzip.compress(veri, 6, mtime=0))
    im.write_text(oz, encoding='utf-8')
    return True


def kenara_al(idx):
    """Arşiv değişiyor: eskisinin dosya kaydı silinmez, dosya_diger'e geçer. dosya yalnız seçili arşivi tutar; Özet, bulgular, çekim
    listesi ve envanter onu sayar. İki arşivde aynı göreli yollar olabilir, bir arada durursa birbirini ezer."""
    with idx.db.islem():
        idx.db.execute(f"REPLACE INTO dosya_diger SELECT {','.join(ALAN)} FROM dosya"); idx.db.execute('DELETE FROM dosya')
    _ONCEKI.clear()


def geri_al(idx, yerel):
    """Seçili arşivde olup kaydı eksik çekimlerden daha önce okunmuş olanları kenardan getirir. Arşivin adına ya da yoluna değil
    göreli yol + boyut + değişme zamanına bakar: aynı arşiv C:\\ ile de \\\\sunucu ile de açılsa kaydı bulunur."""
    ekle = []
    for r in idx.q('SELECT * FROM dosya_diger') if yerel else ():
        b = yerel.get(r['yol'])
        if b and r['boyut'] == b[0] and abs(r['mtime'] - b[1]) <= 2:
            ekle.append(tuple({**r, 'mtime': b[1]}[k] for k in ALAN))
    if ekle:
        with idx.db.islem():
            idx.db.executemany(f"REPLACE INTO dosya({','.join(ALAN)}) VALUES({','.join('?' * len(ALAN))})", ekle)
    return len(ekle)


def tasinanlari_al(idx, yerel, cek):
    """Klasörünün adı değişmiş ya da başka klasöre taşınmış çekimler: kaydı yeni yoluna geçer, bulguları ve notları yeniden okumayı beklemez.
    Aynı çekim sayılması için dosya adı, boyutu ve değişme zamanı tutmalı ve tek bir içeriğe karşılık gelmeli. yerel: okunmamışlar
    {yol: (boyut, zaman)}; cek: [(yol, grup kodu, klasör adı)]. Pano adını ve notunu çağıran tazeler (pano_secim.tazele)."""
    import termal_pilot as tp
    var = {r['yol'] for r in idx.q('SELECT yol FROM dosya')}; K = {}; ekle = []
    yeni = [(y, g, k) for y, g, k in cek if y in yerel and y not in var]
    for r in idx.q('SELECT * FROM dosya UNION ALL SELECT * FROM dosya_diger') if yeni else ():
        K.setdefault((r['yol'].rsplit('/', 1)[-1], r['boyut']), []).append(r)
    for y, g, k in yeni:
        b, z = yerel[y]; p = y.split('/'); A = [r for r in K.get((p[-1], b), ()) if abs(r['mtime'] - z) <= 2]
        if len({r['sha'] for r in A}) == 1:
            ekle.append(tuple({**A[0], 'yol': y, 'mtime': z, 'grup': tp.GROUPS.get(g, g), 'alan': p[-3] if len(p) >= 4 else '—', 'pano': tp.short_code(k, g) or k}[a] for a in ALAN))
    if ekle:
        with idx.db.islem():
            idx.db.executemany(f"REPLACE INTO dosya({','.join(ALAN)}) VALUES({','.join('?' * len(ALAN))})", ekle)
    return len(ekle)


def olmayanlari_ayir(idx, kok, yollar):
    """Arşivden silinmiş, taşınmış ya da klasörünün adı değişmiş çekimlerin kaydı kenara geçer (geri gelirse geri_al getirir): Özet, Bulgular ve
    Çekimler onları eski yerleriyle saymasın. yollar: taramada bulunanlar. kok: arşivin kendisi (yerel kopya değil: kopya eksikse çekim silinmiş sayılmasın).
    Dosyanın gerçekten yok olduğuna ayrıca bakılır; ağ koptuysa dokunulmaz."""
    import toplu_rapor
    Y = set(yollar); aday = [r['yol'] for r in idx.q('SELECT yol FROM dosya') if r['yol'] not in Y] if Y else []
    if not aday:
        return 0
    with cf.ThreadPoolExecutor(8) as ex:
        yok = [(y,) for y, v in zip(aday, ex.map(lambda y: toplu_rapor.var_mi(pathlib.Path(kok) / y), aday)) if not v]
    if not yok or not pathlib.Path(kok).is_dir():
        return 0
    with idx.db.islem():
        idx.db.executemany(f"REPLACE INTO dosya_diger SELECT {','.join(ALAN)} FROM dosya WHERE yol=?", yok); idx.db.executemany('DELETE FROM dosya WHERE yol=?', yok)
        # "aynı cihaz, öteki çekimde sayıldı" denen bulgu, sayılan çekim gidince hiç sayılmaz olurdu: bağı kalkar, kalan çekimler arasında yeniden bakılır
        kardes = [s for s, in idx.db.execute('SELECT DISTINCT sha FROM tekrar WHERE ana_sha NOT IN (SELECT sha FROM dosya)')]
        idx.db.execute('DELETE FROM tekrar WHERE ana_sha NOT IN (SELECT sha FROM dosya)')
    if kardes:
        import ayni_cihaz
        try:
            ayni_cihaz.tazele(idx, kok, kardes)
        except Exception as ex:  # noqa: BLE001   (bağ kurulamazsa cihazlar ayrı sayılır, uyarı kaybolmaz)
            rapor_index._kayit(f'TEKRAR yeniden bakılamadı: {ex!r}')
    return len(yok)


def dosyalari_al(idx, sis, pc, yerel):
    """Bu bilgisayarın hiç okumadığı çekimlerin kaydını öteki bilgisayarların listelerinden alır.
    yerel: {arşive göre yol: (boyut, zaman)}. Alınan satır sayısı."""
    var = {r['yol']: (r['boyut'], r['mtime']) for r in idx.q('SELECT yol, boyut, mtime FROM dosya')}
    eksik = {y: b for y, b in yerel.items() if y not in var or var[y][0] != b[0] or abs(var[y][1] - b[1]) > 2}
    d = pathlib.Path(sis) / 'dosya_kaydi'; ekle = {}; okunan = {}
    if not eksik or not d.is_dir():
        return 0
    for f in sorted(d.glob('*.json.gz')):
        if f.name.startswith('.') or f == _dosya(sis, pc):
            continue
        try:
            st = f.stat(); im = (st.st_size, st.st_mtime, len(eksik))
            if _ONCEKI.get(str(f)) == im:
                continue
            R = json.loads(gzip.decompress(f.read_bytes()))['dosya']
            for r in R:
                x = dict(zip(ALAN, r)); b = eksik.get(x['yol'])
                if b and x['boyut'] == b[0] and abs(x['mtime'] - b[1]) <= 2 and re.fullmatch('[0-9a-f]{64}', x['sha'] or ''):
                    ekle[x['yol']] = {**x, 'mtime': b[1]}
            okunan[str(f)] = im
        except (OSError, ValueError, KeyError, TypeError, EOFError):
            continue
    if ekle:
        with idx.db.islem():
            idx.db.executemany(f"REPLACE INTO dosya({','.join(ALAN)}) VALUES({','.join('?' * len(ALAN))})", [tuple(x[k] for k in ALAN) for x in ekle.values()])
    _ONCEKI.update(okunan)   # veritabanına yazıldıktan sonra: yazılamadıysa sonraki turda yeniden denensin
    return len(ekle)


def analizleri_al(idx, sis, surum, shalar, isle, dur=lambda: False):
    """Bu bilgisayarda olmayan (ya da eski analiz sürümüyle duran) tam analizleri ortak klasörden alır. isle(sha, analiz) → ölçüm satırları. Alınan çekim sayısı."""
    kok = pathlib.Path(sis) / 'analiz_ortak'
    var = {r['sha'] for r in idx.q('SELECT sha, anahtar FROM analiz') if r['anahtar'].split('|')[0] == surum}
    var = {s for s in shalar if s in var and (rapor_index.cache_dir(s) / 'analiz.json').exists()}   # önbellek bakımı dosyayı silmiş olabilir
    eksik = {s for s in shalar if s and s not in var}
    if not eksik or not kok.is_dir():
        return 0
    depo = []
    for d in kok.iterdir():
        try:
            key = (d / '_anahtar.txt').read_text(encoding='utf-8').strip()
            if key.split('|')[0] == surum and not key.endswith('|hizli'):
                depo.append((key, d, {e.name[:-5] for e in os.scandir(d) if e.name.endswith('.json') and not e.name.startswith('.')}))
        except OSError:
            continue
    n = 0
    for key, d, ad in sorted(depo, key=lambda t: -len(t[2])):   # en çok sonucu olan model önce
        iste = sorted(eksik & ad)

        def oku(sha):
            try:
                an = json.loads((d / f'{sha}.json').read_text(encoding='utf-8'))
                return (sha, an) if rapor_index.OrtakAnaliz.gecerli(an, key) and an.get('align') != 'atlandi' else (sha, None)
            except (OSError, ValueError):
                return sha, None
        with cf.ThreadPoolExecutor(8) as ex:
            for i in range(0, len(iste), 50):   # küçük gruplar: veritabanı kilidi ağ okurken tutulmaz
                if dur():
                    return n
                grup = [(s, a) for s, a in ex.map(oku, iste[i:i + 50]) if a]
                hazir = []
                for sha, an in grup:
                    ham = json.loads(json.dumps(an))
                    try:
                        hazir.append((sha, ham, isle(sha, an)))
                    except Exception as e:  # noqa: BLE001   (tek bozuk sonuç ötekileri engellemesin)
                        rapor_index._kayit(f'ORTAK ANALİZ işlenemedi {sha[:12]}: {e!r}')
                with idx.db.islem():
                    for sha, ham, olcum in hazir:
                        idx.put_analysis(sha, key, ham, ortaga=False); idx.put_measurements(sha, olcum)
                n += len(hazir); eksik -= {h[0] for h in hazir}
    return n
