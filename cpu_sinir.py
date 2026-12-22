"""İşlemci kullanım sınırı (21.12.2026).

Rapor üreten her alt süreç (toplu üretim, Rapor üret) bir Windows iş nesnesine (Job Object) konur; o sürecin sonradan
açtığı işçi süreçler de kendiliğinden aynı nesneye girer. Nesnenin toplam işlemci payı sert sınırla tutulur
(JOB_OBJECT_CPU_RATE_CONTROL_HARD_CAP): %50 seçiliyse bütün süreçler birlikte bilgisayarın işlemcisinin yarısını geçemez.
Yönetici izni gerekmez. Ayar değişince çalışan işlere de hemen uygulanır. Windows dışında ya da bir hata olursa
hiçbir şey yapmaz (üretim sınırsız sürer)."""
import ctypes
import sys
import threading

DUSUK_ONCELIK = 0x00004000   # BELOW_NORMAL_PRIORITY_CLASS: sınır açıkken diğer programlar (Outlook, tarayıcı) önce gelsin
EN_AZ = 10                   # altında üretim neredeyse durur

_IS = []                     # (iş nesnesi tanıtıcısı, Popen)
_KILIT = threading.Lock()


class _OranBilgisi(ctypes.Structure):   # JOBOBJECT_CPU_RATE_CONTROL_INFORMATION
    _fields_ = [('ControlFlags', ctypes.c_uint32), ('Value', ctypes.c_uint32)]


def _k32():
    from ctypes import wintypes
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.CreateJobObjectW.argtypes = (ctypes.c_void_p, ctypes.c_wchar_p)
    k.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    k.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    return k


def gecerli(v):
    """Ayar değeri → 0 (sınırsız) ya da EN_AZ–99 arası tam sayı."""
    try:
        v = int(v)
    except (TypeError, ValueError):
        return 0
    return 0 if v <= 0 or v >= 100 else max(EN_AZ, v)


def _uygula(k, h, yuzde):
    s = _OranBilgisi()
    if yuzde and 0 < yuzde < 100:
        s.ControlFlags = 0x1 | 0x4; s.Value = int(yuzde * 100)   # ENABLE | HARD_CAP; değer yüzde × 100
    return bool(k.SetInformationJobObject(h, 15, ctypes.byref(s), ctypes.sizeof(s)))   # 15: CpuRateControlInformation


def oncelik(yuzde):
    """Popen creationflags'e eklenecek öncelik bayrağı (sınır açıkken düşük öncelik)."""
    return DUSUK_ONCELIK if sys.platform == 'win32' and yuzde else 0


def bagla(proc, yuzde):
    """Yeni başlatılan süreci iş nesnesine koyar ve sınırı uygular. Döner: başarılı mı."""
    if sys.platform != 'win32' or proc is None:
        return False
    try:
        k = _k32(); h = k.CreateJobObjectW(None, None)
        if not h:
            return False
        if not k.AssignProcessToJobObject(h, int(proc._handle)):
            k.CloseHandle(h); return False
        _uygula(k, h, yuzde)
        with _KILIT:
            _temizle(k); _IS.append((h, proc))
        return True
    except Exception:  # noqa: BLE001
        return False


def guncelle(yuzde):
    """Ayar değişti: çalışan bütün işlere yeni sınırı uygular. Döner: kaç işe uygulandı."""
    if sys.platform != 'win32':
        return 0
    try:
        k = _k32(); n = 0
        with _KILIT:
            _temizle(k)
            for h, _ in _IS:
                n += _uygula(k, h, yuzde)
        return n
    except Exception:  # noqa: BLE001
        return 0


def _temizle(k):   # biten süreçlerin iş nesnelerini kapat
    for x in [x for x in _IS if x[1].poll() is not None]:
        _IS.remove(x)
        try:
            k.CloseHandle(x[0])
        except Exception:  # noqa: BLE001
            pass
