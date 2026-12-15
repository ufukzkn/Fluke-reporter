"""Windows'ta alt süreçler konsol penceresi açmasın.

Uygulama pythonw (konsolsuz) ile açıldığında alt süreçleri de konsolsuzdur; bunlardan başlatılan her konsol programı
(taskkill, nvidia-smi, git, python.exe …) kendi penceresini açar: toplu üretimde ekranda arada bir cmd / Terminal
penceresi belirip kaybolur (15.12.2026: her PDF'ten sonra bir pencere). İçe aktarılınca subprocess.Popen, açıkça
başka bir pencere bayrağı verilmemişse CREATE_NO_WINDOW ile çalışır (kütüphanelerin kendi çağrıları da dahil).
Pencereli programlar (Edge, explorer) bu bayrağı yok sayar.
"""
import os
import subprocess

if os.name == 'nt' and not getattr(subprocess.Popen, '_konsolsuz', False):
    _PENCERE = subprocess.CREATE_NEW_CONSOLE | subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW
    _asil = subprocess.Popen.__init__

    def _init(self, *a, **k):
        if len(a) < 14 and not (k.get('creationflags') or 0) & _PENCERE:   # creationflags konumla verilmemişse
            k['creationflags'] = (k.get('creationflags') or 0) | subprocess.CREATE_NO_WINDOW
        _asil(self, *a, **k)

    subprocess.Popen.__init__ = _init
    subprocess.Popen._konsolsuz = True
