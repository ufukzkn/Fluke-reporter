"""Programın PDF için açtığı görünmez Edge'lerden geride kalanları bulur ve kapatır (22.12.2026).

Yalnız geçici "fluke_edge_…" profiliyle açılmış Edge süreçlerine bakar; kullanıcının kendi Edge pencereleri ve WebView2 kullanan
diğer programlar bu profili kullanmaz, onlara dokunulmaz. "Kalmış" sayılan: açan rapor süreci artık çalışmıyor. Süren bir üretimin
Edge'i kapatılmaz. Açan süreç, profil klasöründeki _sahip.json'dan bilinir; eski sürümlerin bıraktıklarında bu dosya yoktur, orada
o Edge'den önce başlamış bir rapor süreci hâlâ varsa kullanımda sayılır."""
import contextlib
import json
import os
import pathlib
import re
import shutil
import tempfile
import time

ONEK = 'fluke_edge_'
_PROFIL = re.compile(r'--user-data-dir=(.+?[\\/]' + ONEK + r'[^\\/" ]+)', re.I)
URETEN = ('fluke_rapor.py', 'toplu_rapor.py')
YENI_SN = 30   # bu kadar yeni açılmış Edge'e dokunma (sahip dosyası henüz yazılıyor olabilir)


def sahip_yaz(prof):
    try:
        import psutil
        (pathlib.Path(prof) / '_sahip.json').write_text(json.dumps({'pid': os.getpid(), 't': psutil.Process().create_time()}), encoding='utf-8')
    except Exception:  # noqa: BLE001   (psutil yok / yazılamadı: eski kurala düşer)
        pass


def surecler(prof):
    """Bu profil klasörüyle açılmış Edge süreçleri (ilk Edge süreci asıl tarayıcıyı başlatıp hemen çıkabiliyor)."""
    try:
        import psutil
    except ImportError:
        return []
    anahtar = os.path.normcase(str(prof)); out = []
    for p in psutil.process_iter(['name']):
        try:
            if (p.info['name'] or '').lower() == 'msedge.exe' and anahtar in os.path.normcase(' '.join(p.cmdline())):
                out.append(p)
        except (psutil.Error, OSError):
            pass
    return out


def oldur(hedef, sure=5):
    """Süreçleri kapatır, en çok `sure` sn bekler. Döner: bu sürede kapananların sayısı."""
    if not hedef:
        return 0
    import psutil
    for p in hedef:
        try:
            p.kill()   # psutil süreç numarası yeniden kullanılmışsa öldürmez
        except psutil.Error:
            pass
    return len(psutil.wait_procs(hedef, timeout=sure)[0])


def _sahip(prof):
    """Klasörü açan rapor süreci çalışıyor mu? True / False; bilinmiyorsa (sahip dosyası yok ya da okunamıyor) None."""
    try:
        import psutil
        s = json.loads((pathlib.Path(prof) / '_sahip.json').read_text(encoding='utf-8'))
    except (ImportError, OSError, ValueError):
        return None
    try:   # başlangıç zamanı da tutmalı: süreç numarası başka bir programa geçmiş olabilir
        return abs(psutil.Process(int(s['pid'])).create_time() - s['t']) < 1
    except (psutil.Error, KeyError, ValueError, TypeError):
        return False


def _klasor_sil(d):
    """Silinebileni siler. Kapanan Edge'in son dosyaları bir süre kilitli kalabiliyor: sahip kaydı en sona bırakılır, kalanı sonraki
    temizlik tamamlar."""
    kalan = False
    for x in list(pathlib.Path(d).iterdir()):
        if x.name != '_sahip.json':
            if x.is_dir():
                shutil.rmtree(x, ignore_errors=True)
            else:
                with contextlib.suppress(OSError):
                    x.unlink()
            kalan = kalan or x.exists()
    if not kalan:
        shutil.rmtree(d, ignore_errors=True)


def profilleri_sil(haric=()):
    """Açan rapor süreci bitmiş geçici Edge klasörlerini siler (her raporda ≈5-10 MB); süren üretiminkine dokunmaz. Sahibi
    bilinmiyorsa 1 saatten eskiyse siler. 23.12.2026: hepsi 1 saat bekliyordu, süren üretiminki de 1 saati geçince yarım siliniyordu."""
    for d in pathlib.Path(tempfile.gettempdir()).glob(ONEK + '*'):
        try:
            if os.path.normcase(str(d)) in haric:
                continue
            s = _sahip(d)
            if s is False or (s is None and time.time() - d.stat().st_mtime > 3600):
                _klasor_sil(d)
        except OSError:
            pass


def uretenler():
    """Şu an çalışan rapor süreçleri (tek rapor ve arşiv raporu): {(pid, başlangıç)}."""
    import psutil
    out = set()
    for p in psutil.process_iter(['name']):
        if (p.info['name'] or '').lower().startswith('python'):
            try:
                c = ' '.join(p.cmdline()); t = p.create_time()   # p.info değil: süreç nesnesi iş parçacıkları arasında ortak, öteki tarama info'yu siler
            except (psutil.Error, OSError):
                continue
            if any(k in c for k in URETEN):
                out.add((p.pid, t))
    return out


def _sahip_canli(prof, baslangic, uretenler):
    s = _sahip(prof)
    return any(t <= baslangic + 1 for t in uretenler) if s is None else s


def bul():
    """[{'prof', 'surecler', 'mb', 'kalmis'}] — profil başına bir kayıt."""
    import psutil
    prof = {}; uretenler = []
    for p in psutil.process_iter(['name']):
        ad = (p.info['name'] or '').lower()
        if ad != 'msedge.exe' and not ad.startswith('python'):
            continue
        try:
            c = ' '.join(p.cmdline()); t = p.create_time()
        except (psutil.Error, OSError):
            continue
        if ad != 'msedge.exe':
            if any(k in c for k in URETEN):
                uretenler.append(t)
        elif m := _PROFIL.search(c):
            prof.setdefault(os.path.normcase(m[1]), []).append(p)
    out = []
    for yol, ps in prof.items():
        tum = {p.pid: p for p in ps}   # alt süreçlerin (sayfa, ekran) komut satırında profil yazmayabiliyor
        for p in ps:
            try:
                tum.update({q.pid: q for q in p.children(recursive=True) if q.name().lower() == 'msedge.exe'})
            except psutil.Error:
                pass
        mb = 0
        for q in tum.values():
            try:
                mb += q.memory_info().rss / 1e6
            except psutil.Error:
                pass
        t0 = min(p.create_time() for p in ps)
        out.append({'prof': yol, 'surecler': list(tum.values()), 'mb': mb,
                    'kalmis': time.time() - t0 > YENI_SN and not _sahip_canli(yol, t0, uretenler)})
    return out


_RAPOR_ADI = re.compile(r' - Termal (rapor|hızlı tarama) \d{4}-\d\d-\d\d')


def sekme_kayitlari():
    """Alt+Tab'da görüntüsüz duran eski rapor sekmelerinin Windows'taki (explorer.exe) kayıtları: [pencere]. Edge kapansa da kayıt
    kalıyordu; 1.7.12'den beri yenisi oluşmaz (edge_pdf.SEKME_KAYDI). Kaydın hangi Edge'in olduğu bilinemez: kullanıcının Edge'i açıksa
    arkadaki sekmesi olabileceği için hiçbirine dokunulmaz; hiç Edge penceresi yoksa adsızlar da (boş sekme) eskidir."""
    if os.name != 'nt':
        return []
    import ctypes
    import psutil
    from ctypes import wintypes
    u = ctypes.WinDLL('user32'); kayit = []; edge = []

    def metin(oku, h):
        b = ctypes.create_unicode_buffer(300); oku(wintypes.HWND(h), b, 300); return b.value

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def bak(h, _):
        if u.IsWindowVisible(wintypes.HWND(h)) and metin(u.GetClassNameW, h) == 'Chrome_WidgetWin_1':
            pid = wintypes.DWORD(); u.GetWindowThreadProcessId(wintypes.HWND(h), ctypes.byref(pid))
            try:
                if psutil.Process(pid.value).name().lower() == 'msedge.exe':
                    edge.append(metin(u.GetWindowTextW, h))
            except psutil.Error:
                pass
        return True
    u.EnumWindows(bak, 0)
    u.FindWindowExW.restype = wintypes.HWND; h = None
    while h := u.FindWindowExW(None, wintypes.HWND(h), 'Windows.Internal.Shell.TabProxyWindow', None):   # EnumWindows bu kabuk pencerelerini vermiyor
        if u.IsWindowVisible(wintypes.HWND(h)):
            kayit.append((h, metin(u.GetWindowTextW, h)))
    return [h for h, ad in kayit if (_RAPOR_ADI.search(ad) and not any(e != 'ThermalReporter' for e in edge)) or (not ad and not edge)]


def sekme_kayitlarini_sil():
    """Kayıtlar Windows'un olduğundan yok edilemez; gizlenince Alt+Tab listesinden düşer. Döner: kaç kayıt."""
    L = sekme_kayitlari()
    if L:
        import ctypes
        from ctypes import wintypes
        for h in L:
            ctypes.windll.user32.ShowWindowAsync(wintypes.HWND(h), 0)   # SW_HIDE; beklemez
    return len(L)


def durum():
    """{'kalmis': Edge sayısı, 'kalmis_surec', 'kalmis_mb', 'kullanimda', 'sekme': Alt+Tab'da kalan eski kayıt}"""
    L = bul(); k = [x for x in L if x['kalmis']]
    return {'kalmis': len(k), 'kalmis_surec': sum(len(x['surecler']) for x in k), 'kalmis_mb': round(sum(x['mb'] for x in k)), 'kullanimda': len(L) - len(k),
            'sekme': len(sekme_kayitlari())}


def temizle():
    """Kalmış Edge'leri kapatır, geçici profil klasörlerini ve Alt+Tab'da kalan kayıtları siler. Döner: durum() + 'kapanan' (kapanan süreç)."""
    L = bul(); k = [x for x in L if x['kalmis']]; hedef = [p for x in k for p in x['surecler']]
    kapanan = oldur(hedef)
    profilleri_sil(haric={x['prof'] for x in L if not x['kalmis']})
    for x in k:
        with contextlib.suppress(OSError):
            _klasor_sil(x['prof'])
    return {'kalmis': len(k), 'kalmis_surec': len(hedef), 'kalmis_mb': round(sum(x['mb'] for x in k)), 'kullanimda': len(L) - len(k), 'kapanan': kapanan,
            'sekme': sekme_kayitlarini_sil()}


if __name__ == '__main__':
    d = temizle()
    if d['kalmis']:
        print(f"{d['kalmis']} kalmış Edge kapatıldı ({d['kalmis_surec']} süreç, ≈{d['kalmis_mb']} MB bellek). Windows'un tamamlaması bir dakikayı bulabilir.")
    else:
        print('Programdan kalan açık Edge yok.')
    if d['sekme']:
        print(f"Alt+Tab listesinden {d['sekme']} eski rapor satırı kaldırıldı.")
    if d['kullanimda']:
        print(f"{d['kullanimda']} Edge şu an süren bir rapor işi tarafından kullanılıyor; dokunulmadı.")
    print('Kendi Edge pencerelerinize dokunulmadı.')
