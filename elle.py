"""Elle işaretler: açık notlar analize katılır, arşiv yeniden taransa da geçerli kalır.
Bulgu kararları (23.12.2026): satırdaki "yanlış alarm / pano dışı / yansıma" bulguyu saydırmaz, "seviye" verilen seviyeyi yazar; aynı
yer ve aynı sıcaklık aranır; model elemanları yeniden numaralandırsa da işaret aynı yerdeki elemanda kalır.
Bulunamazsa karar uygulanmaz ve bulgu yeniden görünür.
Elle eklenen elemanlar (22.12.2026): "Eksik eleman" notundaki tür ve yer, modelin bulduğu bir eleman gibi analize katılır.
Not metni: "kutu [x0, y0, x1, y1] … tür: Kontaktör (contactor)" (fotoğraf pikseli), "ekran kutusu [x0, y0, x1, y1] …" (kamera ekranı pikseli)
ya da "nokta [x, y] … tür: …" (termal pikseli).
Analiz dosyası değişmez; not çözüldü yapılınca eleman da kalkar. Notlar ortak olduğu için her bilgisayarda aynı sonuç çıkar."""
import hashlib
import json
import pathlib
import re
import sqlite3

import rapor_index

ETIKET = 'Eksik eleman'
_DORT = r' \[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\]'
_KUTU, _EKRAN, _YER = re.compile('kutu' + _DORT), re.compile('ekran kutusu' + _DORT), re.compile(r'\byer' + _DORT)   # yer: elemanın termaldeki kutusu (1.12.1'ten beri)
FOTO = (1280, 960)   # px: görünür fotoğraf; "kutu" bununla yazılır
_NOKTA = re.compile(r'nokta \[\s*(\d+)\s*,\s*(\d+)\s*\]')
_TUR = re.compile(r'tür: [^·]*\(([a-z0-9_]+)\)')   # son küçük harfli parantez: adın kendisinde de parantez olabilir, "Otomatik sigorta (MCB) (mcb)"
NOKTA_PAY = 22   # px (termal): yalnız noktası bilinen elemanın çevresine konan kutunun yarısı


def ayikla(metin):
    """Not metni → {'cls', 'kutu'|'nokta'} ya da None (tür veya yer yoksa eleman eklenemez)."""
    t, k, n = _TUR.search(metin or ''), _EKRAN.search(metin or '') or _KUTU.search(metin or ''), _NOKTA.search(metin or '')
    if not t or not (k or n):
        return None
    s = _SEV.search(metin); e = {'cls': t[1], **({'sev': s[1]} if s else {})}   # sev: kutuyu çizen seviyesini de verdiyse
    return {**e, ('ekran' if k.re is _EKRAN else 'kutu'): [int(v) for v in k.groups()]} if k else {**e, 'nokta': [int(v) for v in n.groups()]}


SEVIYE = 'Seviye (elle verildi)'
# 'Yansıma' 28.12.2026'da 'Yanlış alarm'a katıldı (hiç kullanılmamıştı); eski bir işaret varsa geçerli kalır
KAPATAN = {'Yanlış alarm': 'yanlış alarm', 'Pano dışı (sıcak nokta / eleman pano dışında)': 'pano dışı', 'Yansıma (parlak yüzey)': 'yansıma'}
_SATIR = re.compile(r'(.+?) \((-?\d+(?:\.\d+)?) °C')   # hızlı işaret metni satırın adı ve sıcaklığıyla başlar: "S1 · Klemens #5 yanı (128 °C, Acil) …"
_ELEMAN = re.compile(r'(?!S\d+ ·)(.+) #(\d+)')   # satır bir elemanın: "Sigorta #2"; "S1 · …" ise sahipsiz nokta
_SEV = re.compile(r'\bseviye (Acil|Öncelikli|İzle)\b')


def karar(etiket, metin):
    """Not → {'karar': 'kapat'|'seviye', 'ad', 'tmax', …} ya da None (bir satıra bağlı değil ya da yalnız bilgi notu)."""
    m = _SATIR.match(metin or '')
    if not m or not (etiket in KAPATAN or etiket == SEVIYE):
        return None
    e = {'ad': m[1], 'tmax': float(m[2])}
    if n := _NOKTA.search(metin):
        e['nokta'] = [int(v) for v in n.groups()]
    if y := _YER.search(metin):
        e['yer'] = [int(v) for v in y.groups()]
    if etiket in KAPATAN:
        return {'karar': 'kapat', 'neden': KAPATAN[etiket], **e}
    s = _SEV.search(metin)
    return {'karar': 'seviye', 'sev': s[1], **e} if s else None


def cevir(etiket, metin):
    """Analizi etkileyen not → eleman ya da karar; etkilemeyen → None."""
    return ayikla(metin) if (etiket or '').startswith(ETIKET) else karar(etiket, metin)


def ayni_satir(a, b):
    """İki karar aynı satır için mi: ikincisi öncekinin yerine geçer. Yer de tutmalı: S9 kapatılınca sıradaki nokta da S9 adını alır."""
    return bool(a and b and 'karar' in a and 'karar' in b) and (a['ad'], a['tmax']) == (b['ad'], b['tmax']) and ('nokta' not in a or 'nokta' not in b or a['nokta'] == b['nokta'])


def _ortusme(p, q):
    k = max(0, min(p[2], q[2]) - max(p[0], q[0])) * max(0, min(p[3], q[3]) - max(p[1], q[1]))
    return k / max(1, (p[2] - p[0]) * (p[3] - p[1]) + (q[2] - q[0]) * (q[3] - q[1]) - k)


def eleman_bul(dets, spots, e, ad, k):
    """İşaretin elemanı şimdi kaçıncı? Yeni model elemanları başka sırayla verir ("Kontaktör #17" artık #20 olabilir). İşaretin yeri
    biliniyorsa sıcaklığı tutan elemanlardan orada duran; bilinmiyorsa yalnız adı, numarası ve sıcaklığı aynı olan. Bulunamazsa None:
    ad ve sıcaklıkla tahmin etmek 20 işaretten birinde yandaki cihazın bulgusunu kapatıyordu (28.12.2026, 1.107 bulguda ölçüldü)."""
    A = [j for j, d in enumerate(dets) if 'tmax' in d and any(abs(t - e['tmax']) < .11 for t in [d['tmax'], *(p['tmax'] for p in spots if p.get('owner') == j)])]
    if y := e.get('yer') or e.get('_yer'):
        o, j = max(((_ortusme(y, dets[j]['ir']), j) for j in A if 'ir' in dets[j]), default=(0, None))
        return j if o >= .3 else None
    return k if k in A and dets[k]['ad'] == ad else None


def _yer_f():
    return rapor_index.OUT / '_isaret_yer.json'


def yer_sakla(bulunan):
    """Yeri yazılmamış eski işaretlerin (1.9.2 ve öncesi) elemanı, analiz yenilenmeden önce termaldeki yeriyle kaydedilir; yeni model
    numaraları değiştirince işaret düşmesin. bulunan: {sha: sınıflanmış analiz}. Yalnız bu bilgisayarda durur."""
    Y = rapor_index.json_oku(_yer_f()) or {}; n = 0
    for sha, an in bulunan.items():
        for e in an.get('elle_karar') or []:
            if e['no'] and _ELEMAN.fullmatch(e['ad']) and not e.keys() & {'yer', '_yer'} and (ir := an['dets'][e['no'] - 1].get('ir')):
                Y.setdefault(sha, {})[f"{e['ad']}|{e['tmax']}"] = ir; n += 1
    if n:
        rapor_index.yaz_atomik(_yer_f(), json.dumps(Y, ensure_ascii=False), 5)


def karar_isle(an, sira):
    """Kararları sınıflanmış analize işler (fluke_rapor.classify çağırır): noktanın / elemanın seviyesi kalkar ya da verilen olur.
    an['elle_karar']: uygulananlar (önceki seviyesiyle). sira: seviye → sıra numarası."""
    an['elle_karar'] = out = []
    if an.get('suspect'):
        return   # sıcaklık çözümü şüpheli çekimde bulgu yok
    dets, spots = an['dets'], an['spots']
    for e in an.get('kararlar') or []:
        m = _ELEMAN.fullmatch(e['ad']); k = eleman_bul(dets, spots, e, m[1], int(m[2]) - 1) if m else None; L = []
        if m:
            if k is None:
                continue
        else:
            uy = lambda p: abs(p['tmax'] - e['tmax']) < .11 and (max(abs(p['x'] - e['nokta'][0]), abs(p['y'] - e['nokta'][1])) <= 3 if 'nokta' in e else True)  # noqa: E731, B023
            L = [p for p in spots if uy(p)]
            if not L and e['karar'] == 'seviye':   # sınırın altındaki tepe noktası: listeye eklenir
                L = [dict(p, sev=None, neden=[]) for p in an['peaks'] if uy(p)][:1]; spots += L
            if not L or (len(L) > 1 and 'nokta' not in e):   # yeri yazılmamış notta iki nokta aynı sıcaklıkta: hangisi olduğu belli değil
                continue
            k = L[0].get('owner')
            if k is not None and max([dets[k]['tmax'], *(p['tmax'] for p in spots if p.get('owner') == k)]) - e['tmax'] > .11:
                continue   # elemanın en sıcak yeri başka: bu nokta elemanın bulgusunu belirlemiyor
        if k is not None:
            L = [p for p in spots if p.get('owner') == k and not (p.get('uc') and p['tmax'] - e['tmax'] > .11)]   # gövdeye konmuş eski işaret daha sıcak bağlantı ucunu kapatmaz
            if not any(abs(t - e['tmax']) < .11 for t in [dets[k]['tmax'], *(p['tmax'] for p in L)]):
                continue
            L = [dets[k], *L]
        else:
            L = L[:1]
        eski = min((x.get('sev') for x in L), key=lambda s: sira[s]); neden = next((x['neden'] for x in L if x.get('sev') == eski and x.get('neden')), [])
        for x in L:
            x['sev'] = None
        if e['karar'] == 'seviye':
            # satırın derecesi değişmesin: seviye, işaretlenen derecenin sahibine yazılır (bağlantı ucu gövdeden sıcak olabilir)
            hd = next((x for x in L if abs(x['tmax'] - e['tmax']) < .11), L[0])
            for x in {id(y): y for y in (L[0], hd)}.values():   # gövde de: kutunun rengi satırla aynı
                x.update(sev=e['sev'], neden=[f"seviye elle verildi (hesaplanan: {eski or 'Normal'})", *neden], elle_sev=True)
        if k is not None and (onceki := next((o for o in out if o['no'] == k + 1), None)):   # aynı elemana iki işaret (numarası değişmişken yeniden işaretlenmiş): sonuncusu geçerli
            eski = onceki['eski']; out.remove(onceki)
        if m and e['ad'] != (ad := f"{dets[k]['ad']} #{k + 1}"):
            e = {**e, 'ad': ad, 'not_ad': e['ad']}   # not_ad: notta yazan ad; arayüz notu bununla bulur
        out.append({**e, 'eski': eski, 'no': None if k is None else k + 1, 'dt': L[0].get('dt')})
    for k, d in enumerate(dets):   # çizilen kutuya verilen seviye; satırından sonradan konan işaret ağır basar
        if d.get('elle_iste') and 'tmax' in d and not any(o['no'] == k + 1 for o in out):
            L = [d, *(p for p in spots if p.get('owner') == k)]; eski = min((x.get('sev') for x in L), key=lambda s: sira[s]); hd = max(L, key=lambda x: x['tmax'])
            neden = next((x['neden'] for x in L if x.get('sev') == eski and x.get('neden')), [])
            for x in L:
                x['sev'] = None
            for x in {id(y): y for y in (d, hd)}.values():
                x.update(sev=d['elle_iste'], neden=[f"seviye elle verildi (hesaplanan: {eski or 'Normal'})", *neden], elle_sev=True)


def karar_yazi(e):
    return f"elle işaretlendi: {e['neden']}, bulgu sayılmıyor (hesaplanan: {e['eski'] or 'Normal'})"


def _sorgu(sql, v=()):
    try:
        db = sqlite3.connect(f'{pathlib.Path(rapor_index.DB).as_uri()}?mode=ro', uri=True, timeout=30)
    except sqlite3.Error:
        return []
    try:
        return db.execute(sql, v).fetchall()
    except sqlite3.Error:   # notlar tablosu henüz yok
        return []
    finally:
        db.close()


def hepsi(hizli=False):
    """{sha: [eleman ya da karar, …]} — açık notlardan. hizli: yalnız kararlar (hızlı taramada eleman eklenmez)."""
    out = {}; Y = rapor_index.json_oku(_yer_f()) or {}
    for sha, etiket, metin in _sorgu("SELECT sha, etiket, metin FROM notlar WHERE durum='açık' ORDER BY olusma, metin"):
        e = cevir(etiket, metin)
        if not e or (hizli and 'karar' not in e):
            continue
        if 'yer' not in e and (y := Y.get(sha, {}).get(f"{e.get('ad')}|{e.get('tmax')}")):
            e['_yer'] = y
        L = out.setdefault(sha, [])
        L[:] = [x for x in L if not ayni_satir(x, e)]   # aynı satıra iki açık karar kaldıysa sonuncusu geçerli
        if e not in L:
            L.append(e)
    return {s: L for s, L in out.items() if L}


def anahtar(L):   # _yer yalnız bu bilgisayarda: girerse aynı rapor başka bilgisayarda eski görünür
    return hashlib.sha1(json.dumps(sorted(({k: v for k, v in e.items() if k != '_yer'} for e in L), key=str), sort_keys=True).encode()).hexdigest()[:12]


def yollar(hizli=False):
    """{sha: [arşive göre yol, …]} — yalnız elle işareti olan çekimler."""
    out = {}
    for s in hepsi(hizli):
        out[s] = [y for (y,) in _sorgu('SELECT yol FROM dosya WHERE sha=?', (s,))]
    return out


def kapsam(kok, kaynaklar, hizli=False):
    """Rapor kaynaklarındaki (klasör / IS2) çekimlerin elle işaretleri: {sha: anahtar}. Raporun güncelliği buna da bağlıdır."""
    E = hepsi(hizli)
    if not E or not kok:
        return {}
    k = [pathlib.PurePath(x).relative_to(kok).as_posix() if pathlib.PurePath(x).is_relative_to(kok) else str(x) for x in kaynaklar]
    return {s: anahtar(E[s]) for s, Y in yollar(hizli).items() if any(b == '.' or y == b or y.startswith(b + '/') for y in Y for b in k)}


def uygula(an, sha, L, is2):
    """Elemanları analize ekler (yerinde): sıcaklığını IS2'den okur, yakındaki sıcak noktaları yeniden eşler. Sona eklenir;
    modelin bulduğu elemanların numarası değişmez. IS2 okunamazsa analiz olduğu gibi kalır (an['_elle'] yazılmaz)."""
    if not L or an.get('_elle'):
        return an
    if K := [e for e in L if 'karar' in e]:
        an['kararlar'] = K; L = [e for e in L if 'karar' not in e]
        if not L:
            an['_elle'] = anahtar(K); return an
    if an.get('align') == 'atlandi':
        return an
    import fluke_rapor as fr
    f = rapor_index.cache_dir(sha) / 'elle.json'
    imza = hashlib.sha1((anahtar(L) + json.dumps([an['dets'], an['peaks'], an.get('affine')], sort_keys=True)).encode()).hexdigest()
    try:
        o = json.loads(f.read_text(encoding='utf-8'))
        if o['imza'] == imza:
            an.update(dets=o['dets'], peaks=o['peaks'], _elle=o['anahtar']); return an
    except (OSError, ValueError, KeyError):
        pass
    try:
        T, _ = fr.is2_temp.temperature(str(is2))
    except Exception:  # noqa: BLE001   (dosya yok, ağ kesik, bozuk)
        return an
    import numpy as np
    W, H, ok, A = an['W'], an['H'], an['align'] == 'kabul', an.get('affine')
    sx, sy = 1280 / W, 960 / H
    kirp = lambda q: [int(np.clip(q[0], 0, 767)), int(np.clip(q[1], 0, 575)), int(np.clip(q[2], 1, 768)), int(np.clip(q[3], 1, 576))]  # noqa: E731
    dets = list(an['dets']); bagla = []
    for e in L:
        if e['cls'] not in fr.TR:
            continue
        d = {'cls': e['cls'], 'ad': fr.TR[e['cls']], 'score': 1.0, 'elle': True, **({'elle_iste': e['sev']} if e.get('sev') else {})}; q = None
        ekran = bool(an.get('ekran_konum'))
        if 'ekran' in e if ekran else 'kutu' in e:   # kutu, analizin kullandığı görüntüde çizilmiş
            b = d['xyxy'] = e.get('ekran') or e['kutu']
            if ok:
                q = kirp([A[0] * b[0] * sx + A[1], A[2] * b[1] * sy + A[3], A[0] * b[2] * sx + A[1], A[2] * b[3] * sy + A[3]])
        elif 'kutu' in e:   # fotoğrafta çizilmiş, ama elemanlar artık kamera ekranında: fotoğraf termale oturmadı, yer yaklaşık, sıcaklık okunmaz
            r = [fr.foto_ir(e['kutu'][i], e['kutu'][i + 1], FOTO[0]) for i in (0, 2)]
            d['xyxy'] = [v for x, y in r for v in ((x - A[1]) / A[0] / sx, (y - A[3]) / A[2] / sy)]; d['yaklasik'] = True
        else:
            if 'ekran' in e:   # kamera ekranında çizilmiş, ama analiz artık fotoğrafı kullanıyor
                import hiza_ek
                try:   # fotoğraf katmanı ekranda dikey kayık durur; kayma çekimin kendi kaydında yazar (yok sayılınca kutu 90 piksele kadar şaşıyordu, 30.12.2026)
                    kay = hiza_ek.EKRAN_X, hiza_ek.EKRAN_Y[0] + hiza_ek.EKRAN_Y[1] * fr.vl_bilgisi(is2)[16]
                except Exception:  # noqa: BLE001   (kayıt yok ya da okunamıyor)
                    kay = 0, 0
                a = hiza_ek.ekran_affine(*kay); b = e['ekran']; q = kirp([a[0] * b[0] * 2 + a[1], a[2] * b[1] * 2 + a[3], a[0] * b[2] * 2 + a[1], a[2] * b[3] * 2 + a[3]])
            else:
                x, y = e['nokta']; q = kirp([x - NOKTA_PAY, y - NOKTA_PAY, x + NOKTA_PAY, y + NOKTA_PAY]); bagla.append((len(dets), q))
            if ok:
                d['xyxy'] = [(q[0] - A[1]) / A[0] / sx, (q[1] - A[3]) / A[2] / sy, (q[2] - A[1]) / A[0] / sx, (q[3] - A[3]) / A[2] / sy]
            else:   # hizalama yok: fotoğraftaki yer yaklaşık
                d['xyxy'] = [*fr.ir_foto(q[0], q[1], W), *fr.ir_foto(q[2], q[3], W)]; d['yaklasik'] = True
        if q and q[2] - q[0] > 2 and q[3] - q[1] > 2 and e['cls'] not in fr.NO_TEMP:
            t = round(float(T[q[1]:q[3], q[0]:q[2]].max()), 1); d.update(ir=q, tmax=t, dt=round(t - an['amb'], 1))
        dets.append(d)
    if len(dets) == len(an['dets']):
        an['_elle'] = anahtar(L); return an
    for k, d in enumerate(dets):   # benzer eleman farkı yeni elemanla birlikte yeniden (fluke_rapor.analyze ile aynı kural)
        d.pop('dt_benzer', None)
        o = [x['tmax'] for j, x in enumerate(dets) if j != k and x['cls'] == d['cls'] and 'tmax' in x]
        if 'tmax' in d and len(o) >= 2:
            d['dt_benzer'] = round(d['tmax'] - float(np.median(o)), 1)
    tepe = fr.tepeler(T, an['amb'], dets, ok) if ok else [dict(p) for p in an['peaks']]
    for k, q in bagla:   # kullanıcı noktayı kendisi gösterdi: hizalama olmasa da o elemana bağlanır
        for p in tepe:
            if q[0] <= p['x'] <= q[2] and q[1] <= p['y'] <= q[3]:
                p.update(owner=k, near=None, sira=None, bolge=False)
    o = fr._js({'imza': imza, 'anahtar': anahtar(L), 'dets': dets, 'peaks': tepe})
    try:
        rapor_index.yaz_atomik(f, json.dumps(o, ensure_ascii=False), 5)
    except OSError:
        pass
    an.update(dets=o['dets'], peaks=o['peaks'], _elle=o['anahtar'])
    return an
