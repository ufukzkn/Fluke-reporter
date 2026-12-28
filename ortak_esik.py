"""Eşiklerin bilgisayarlar arasında eşitliği (22.12.2026). Her bilgisayar kendi eşikleriyle çalışır; Kaydet'e basılınca değerler ortak
klasöre de yazılır: <_sistem>/esikler.json. Öteki bilgisayar farkı görünce kendiliğinden değiştirmez; kullanıcı eşitler ya da bilerek
kendi eşiğiyle devam eder (arayuz_esik.py)."""
import getpass
import hashlib
import json
import pathlib
import time

import rapor_index as ri


def _dosya(sis):
    return pathlib.Path(sis) / 'esikler.json'


def yerel():
    return ri.esik_degerleri(ri.esik_yukle())


def imza(V):
    return hashlib.sha1(json.dumps(V, sort_keys=True).encode()).hexdigest()[:12]


def oku(sis):
    """Ortak kayıt {'degerler', 'pc', 'kullanici', 'zaman'}; hiç yazılmadıysa None. Ulaşılamıyor ya da bozuksa OSError / ValueError."""
    f = _dosya(sis)
    if not f.parent.parent.is_dir():
        raise OSError('ortak klasöre ulaşılamıyor')
    try:
        x = json.loads(f.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return None
    try:
        x['degerler'] = ri.esik_degerleri(x['degerler']); return x
    except (KeyError, TypeError, AttributeError) as e:
        raise ValueError(f'ortak eşik dosyası bozuk: {e!r}') from e


def yaz(sis, V):
    f = _dosya(sis)
    if not f.parent.parent.is_dir():
        raise OSError('ortak klasöre ulaşılamıyor')
    f.parent.mkdir(parents=True, exist_ok=True)
    try:   # daha yeni sürümün eklediği eleman türleri silinmesin
        eski = json.loads(f.read_text(encoding='utf-8'))['degerler']['siniflar']
        V = {**V, 'siniflar': {**{k: v for k, v in eski.items() if k not in V['siniflar']}, **V['siniflar']}}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    try:
        kul = getpass.getuser()
    except Exception:  # noqa: BLE001
        kul = ''
    ri.yaz_atomik(f, json.dumps({'pc': ri.pc_adi(), 'kullanici': kul, 'zaman': time.strftime('%d.%m.%Y %H:%M'), 'degerler': V}, ensure_ascii=False, indent=1), 5)


def farklar(Y, O):
    """[(bölüm, anahtar, yerel değer, ortak değer)]; yalnız iki tarafta da olan satırlar (sürüm farkında yeni türler sorulmaz)."""
    L = [('siniflar', k, v, O['siniflar'][k]) for k, v in Y['siniflar'].items() if k in O['siniflar'] and v != O['siniflar'][k]]
    L += [(g, '', Y[g], O[g]) for g in ('ortam', 'benzer', 'fark_dusur') if Y[g] != O[g]]
    return L


def birlestir(Y, O):
    """O'daki değerler; O'da olmayan satırlar (başka sürümün türleri) Y'den kalır."""
    S = {k: O['siniflar'].get(k, v) for k, v in Y['siniflar'].items()}; ri.uc_tamamla(S, O['siniflar'])
    return {**{g: O.get(g, Y[g]) for g in Y}, 'siniflar': S}


def durum(sis, paylas=True):
    """Eşikler sayfası ve açılış uyarısı için. Ortak kayıt yoksa ve bu bilgisayarın eşikleri değiştirilmişse onları paylaşır
    (paylas=False: bilgisayar bilerek kendi eşiğini kullanıyor, yazılmaz)."""
    Y = yerel(); x = oku(sis)
    if x is None:
        if paylas and ri.ESIK_KULLANICI.exists():
            yaz(sis, Y); return {'durum': 'esit', 'fark': []}
        return {'durum': 'yok', 'fark': []}
    F = farklar(Y, x['degerler'])
    return {'durum': 'farkli' if F else 'esit', 'fark': [{'bolum': b, 'tur': k, 'yerel': a, 'ortak': o} for b, k, a, o in F], 'imza': imza(x['degerler']),
            'pc': x.get('pc', ''), 'kullanici': x.get('kullanici', ''), 'zaman': x.get('zaman', '')}
