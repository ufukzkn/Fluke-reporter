"""Programın GitHub adresleri. Depo adı değişirse kurulu bilgisayarlar yeni adresten de güncellenebilsin (1.5.1).
Eski ad, yeni ada geçişten birkaç sürüm sonra kaldırılabilir. Kurulum dosyalarında (ThermalReporter_Kurulum.cmd / .ps1) da aynı liste var."""
from __future__ import annotations

ADRESLER = ['https://github.com/ufukzkn/Fluke-reporter.git', 'https://github.com/ufukzkn/ThermalReporter.git']


def _sade(u):
    return (u or '').strip().lower().rstrip('/').removesuffix('.git')


def calisan(git):
    """Erişilebilen ilk adres; hiçbiri yanıt vermiyorsa None. git(*argümanlar) → (kod, çıktı, hata)."""
    return next((a for a in ADRESLER if git('ls-remote', '--exit-code', a, 'HEAD')[0] == 0), None)


def origin_duzelt(git):
    """origin bizim adreslerden biriyse ve artık açılmıyorsa çalışan adrese çevirir. Ortak klasörden kurulumlara
    (origin bir klasör) dokunmaz. Döner: yeni adres ya da None (değişiklik yok)."""
    k, u, _ = git('remote', 'get-url', 'origin')
    if k or _sade(u) not in map(_sade, ADRESLER):
        return None
    y = calisan(git)
    if y is None or _sade(y) == _sade(u):
        return None
    return y if git('remote', 'set-url', 'origin', y)[0] == 0 else None
