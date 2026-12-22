"""Eşik tablosu: denetim, eşitleme ve özel tablolar."""
import rapor_index
from arayuz_ortak import _fr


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
