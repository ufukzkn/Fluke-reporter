"""Elle eklenen elemanlar (22.12.2026): "Eksik eleman" notundaki tür ve yer, modelin bulduğu bir eleman gibi analize katılır.
Not metni: "kutu [x0, y0, x1, y1] … tür: Kontaktör (contactor)" (fotoğraf pikseli) ya da "nokta [x, y] … tür: …" (termal pikseli).
Analiz dosyası değişmez; not çözüldü yapılınca eleman da kalkar. Notlar ortak olduğu için her bilgisayarda aynı sonuç çıkar."""
import hashlib
import json
import pathlib
import re
import sqlite3

import rapor_index

ETIKET = 'Eksik eleman'
_KUTU = re.compile(r'kutu \[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\]')
_NOKTA = re.compile(r'nokta \[\s*(\d+)\s*,\s*(\d+)\s*\]')
_TUR = re.compile(r'tür: [^·]*\(([a-z0-9_]+)\)')   # son küçük harfli parantez: adın kendisinde de parantez olabilir, "Otomatik sigorta (MCB) (mcb)"
NOKTA_PAY = 22   # px (termal): yalnız noktası bilinen elemanın çevresine konan kutunun yarısı


def ayikla(metin):
    """Not metni → {'cls', 'kutu'|'nokta'} ya da None (tür veya yer yoksa eleman eklenemez)."""
    t, k, n = _TUR.search(metin or ''), _KUTU.search(metin or ''), _NOKTA.search(metin or '')
    if not t or not (k or n):
        return None
    return {'cls': t[1], 'kutu': [int(v) for v in k.groups()]} if k else {'cls': t[1], 'nokta': [int(v) for v in n.groups()]}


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


def hepsi():
    """{sha: [eleman, …]} — açık notlardan."""
    out = {}
    for sha, metin in _sorgu("SELECT sha, metin FROM notlar WHERE durum='açık' AND etiket LIKE ? ORDER BY olusma, metin", (ETIKET + '%',)):
        e = ayikla(metin)
        if e and e not in out.setdefault(sha, []):
            out[sha].append(e)
    return {s: L for s, L in out.items() if L}


def anahtar(L):
    return hashlib.sha1(json.dumps(sorted(L, key=str), sort_keys=True).encode()).hexdigest()[:12]


def yollar():
    """{sha: [arşive göre yol, …]} — yalnız elle eleman eklenmiş çekimler."""
    out = {}
    for s in hepsi():
        out[s] = [y for (y,) in _sorgu('SELECT yol FROM dosya WHERE sha=?', (s,))]
    return out


def kapsam(kok, kaynaklar):
    """Rapor kaynaklarındaki (klasör / IS2) çekimlere elle eklenenler: {sha: anahtar}. Raporun güncelliği buna da bağlıdır."""
    E = hepsi()
    if not E or not kok:
        return {}
    k = [pathlib.PurePath(x).relative_to(kok).as_posix() if pathlib.PurePath(x).is_relative_to(kok) else str(x) for x in kaynaklar]
    return {s: anahtar(E[s]) for s, Y in yollar().items() if any(b == '.' or y == b or y.startswith(b + '/') for y in Y for b in k)}


def uygula(an, sha, L, is2):
    """Elemanları analize ekler (yerinde): sıcaklığını IS2'den okur, yakındaki sıcak noktaları yeniden eşler. Sona eklenir;
    modelin bulduğu elemanların numarası değişmez. IS2 okunamazsa analiz olduğu gibi kalır (an['_elle'] yazılmaz)."""
    if not L or an.get('align') == 'atlandi' or an.get('_elle'):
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
        d = {'cls': e['cls'], 'ad': fr.TR[e['cls']], 'score': 1.0, 'elle': True}; q = None
        if 'kutu' in e:
            b = d['xyxy'] = e['kutu']
            if ok:
                q = kirp([A[0] * b[0] * sx + A[1], A[2] * b[1] * sy + A[3], A[0] * b[2] * sx + A[1], A[2] * b[3] * sy + A[3]])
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
