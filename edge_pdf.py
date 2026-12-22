"""Kalıcı başsız Edge ile HTML → PDF (Chrome DevTools Protocol). Ek paket gerektirmez.

Eski yol her PDF için Edge'i baştan açıp dosyanın bitmesini bekliyor ve süreci zorla kapatıyordu (PDF başına ~4–6 s, bazen
takılan taskkill). Burada Edge süreç başına bir kez açılır, her PDF yeni bir sekmede Page.printToPDF ile yazılır.
Edge, bir Windows iş nesnesine (Job Object, KILL_ON_JOB_CLOSE) bağlanır: program kapanır ya da çökerse Edge de kapanır.
Herhangi bir hata olursa çağıran eski yola döner (fluke_rapor.make_pdf).
"""
from __future__ import annotations

import atexit
import base64
import json
import os
import pathlib
import shutil
import socket
import struct
import subprocess
import tempfile
import time

import edge_temizlik

EDGE = [pathlib.Path(r'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'),
        pathlib.Path(r'C:/Program Files/Microsoft/Edge/Application/msedge.exe')]


class CDPHata(RuntimeError):
    pass


# ---- en küçük websocket istemcisi (yalnız 127.0.0.1, metin çerçeveleri) ----
class _WS:
    def __init__(self, url, timeout=30):
        assert url.startswith('ws://')
        hp, _, yol = url[5:].partition('/')
        host, _, port = hp.partition(':')
        self.s = socket.create_connection((host, int(port)), timeout=timeout)
        anahtar = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f'GET /{yol} HTTP/1.1\r\nHost: {hp}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                        f'Sec-WebSocket-Key: {anahtar}\r\nSec-WebSocket-Version: 13\r\n\r\n').encode())
        bas = b''
        while b'\r\n\r\n' not in bas:
            k = self.s.recv(4096)
            if not k:
                raise CDPHata('websocket el sıkışması kapandı')
            bas += k
        if b' 101 ' not in bas.split(b'\r\n', 1)[0]:
            raise CDPHata('websocket el sıkışması reddedildi')
        self.tampon = bas.split(b'\r\n\r\n', 1)[1]

    def _oku(self, n):
        while len(self.tampon) < n:
            k = self.s.recv(max(65536, n - len(self.tampon)))
            if not k:
                raise CDPHata('websocket kapandı')
            self.tampon += k
        d, self.tampon = self.tampon[:n], self.tampon[n:]
        return d

    def gonder(self, metin):
        veri = metin.encode('utf-8'); n = len(veri); maske = os.urandom(4)
        bas = bytes([0x81]) + (bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack('>H', n) if n < 65536
                               else bytes([0x80 | 127]) + struct.pack('>Q', n))
        self.s.sendall(bas + maske + bytes(b ^ maske[i % 4] for i, b in enumerate(veri)))

    def al(self):
        parcalar = []
        while True:
            b0, b1 = self._oku(2)
            n = b1 & 0x7F
            if n == 126:
                n = struct.unpack('>H', self._oku(2))[0]
            elif n == 127:
                n = struct.unpack('>Q', self._oku(8))[0]
            veri = self._oku(n)
            op = b0 & 0x0F
            if op == 0x8:
                raise CDPHata('websocket kapandı')
            if op == 0x9:   # ping → pong
                self.s.sendall(bytes([0x8A, 0x80 | len(veri)]) + b'\0\0\0\0' + veri); continue
            if op in (0x1, 0x0):
                parcalar.append(veri)
                if b0 & 0x80:
                    return b''.join(parcalar).decode('utf-8')

    def kapat(self):
        try:
            self.s.close()
        except OSError:
            pass


# ---- Windows iş nesnesi: sahibi kapanınca Edge de kapanır ----
def edge_surecleri(prof):
    """Bu profil klasörüyle açılmış Edge süreçleri (ilk Edge süreci asıl tarayıcıyı başlatıp hemen çıkıyor)."""
    try:
        import psutil
    except ImportError:
        return []
    anahtar = os.path.normcase(str(prof)); out = []
    for p in psutil.process_iter(['name', 'cmdline']):
        try:
            if (p.info['name'] or '').lower() == 'msedge.exe' and anahtar in os.path.normcase(' '.join(p.info['cmdline'] or [])):
                out.append(p)
        except (psutil.Error, OSError):
            pass
    return out


def _is_bos():
    """Edge'i baştan içine alacak iş nesnesi (KILL_ON_JOB_CLOSE): Python hangi yolla biterse bitsin (İptal, taskkill, çökme) tutamak
    kapanır, Windows Edge'in bütün süreçlerini kapatır. 22.12.2026: sonradan bağlamada (_is_nesnesi) ana tarayıcı süreci işe
    girmiyordu (6 süreçten 1'i), Python zorla öldürülünce Edge'ler kalıyordu; bu bilgisayarda 2 günde 47 Edge, ~15 GB bellek."""
    if os.name != 'nt':
        return None
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE

    class BASIC(ctypes.Structure):
        _fields_ = [('a', ctypes.c_int64), ('b', ctypes.c_int64), ('LimitFlags', wintypes.DWORD), ('c', ctypes.c_size_t),
                    ('d', ctypes.c_size_t), ('e', wintypes.DWORD), ('f', ctypes.c_size_t), ('g', wintypes.DWORD), ('h', wintypes.DWORD)]

    class EXT(ctypes.Structure):
        _fields_ = [('Basic', BASIC), ('Io', ctypes.c_uint64 * 6), ('p', ctypes.c_size_t), ('q', ctypes.c_size_t), ('r', ctypes.c_size_t), ('s', ctypes.c_size_t)]
    job = k32.CreateJobObjectW(None, None)
    if not job:
        return None
    ext = EXT(); ext.Basic.LimitFlags = 0x2000   # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not k32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(ext), ctypes.sizeof(ext)):
        k32.CloseHandle(wintypes.HANDLE(job)); return None
    return job


def _ise_al_ve_baslat(job, proc):
    """Askıda başlatılmış Edge'i işe koyar ve sürdürür; alt süreçleri doğarken işe girer. Döner: işe girdi mi."""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    ok = bool(job) and bool(k32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(int(proc._handle))))
    ctypes.WinDLL('ntdll').NtResumeProcess(wintypes.HANDLE(int(proc._handle)))   # her durumda sürdür (askıda kalmasın)
    return ok


def _is_nesnesi(pidler):
    if os.name != 'nt' or not pidler:
        return None
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.OpenProcess.restype = wintypes.HANDLE

    class BASIC(ctypes.Structure):
        _fields_ = [('a', ctypes.c_int64), ('b', ctypes.c_int64), ('LimitFlags', wintypes.DWORD), ('c', ctypes.c_size_t),
                    ('d', ctypes.c_size_t), ('e', wintypes.DWORD), ('f', ctypes.c_size_t), ('g', wintypes.DWORD), ('h', wintypes.DWORD)]

    class IO(ctypes.Structure):
        _fields_ = [(x, ctypes.c_uint64) for x in 'abcdef']

    class EXT(ctypes.Structure):
        _fields_ = [('Basic', BASIC), ('Io', IO), ('p', ctypes.c_size_t), ('q', ctypes.c_size_t), ('r', ctypes.c_size_t), ('s', ctypes.c_size_t)]
    job = k32.CreateJobObjectW(None, None)
    if not job:
        return None
    ext = EXT(); ext.Basic.LimitFlags = 0x2000   # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    k32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(ext), ctypes.sizeof(ext))
    say = 0
    for pid in pidler:   # sonradan açılan alt süreçler işi kendiliğinden devralır
        h = k32.OpenProcess(0x0101, False, pid)   # PROCESS_TERMINATE | PROCESS_SET_QUOTA
        if h:
            say += bool(k32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(h)))
            k32.CloseHandle(wintypes.HANDLE(h))
    return job if say else None   # tutamak süreç ömrünce açık kalır; süreç bitince Windows kapatır → Edge kapanır


AZALT = ['--disable-background-networking', '--disable-component-update', '--disable-component-extensions-with-background-pages',
         '--disable-sync', '--disable-default-apps', '--no-service-autorun', '--mute-audio',
         '--disable-features=msEdgeSidebarV2,Translate,OptimizationHints,EdgeCollections,msShoppingTrigger,SpareRendererForSitePerProcess']   # 14 → 6 süreç


def _eski_profilleri_sil():
    """Önceki PDF'lerden kalan geçici Edge profil klasörleri (eski yol da bırakıyordu): 1 saatten eskiyse sil; kullanımdaysa Windows izin vermez."""
    for d in pathlib.Path(tempfile.gettempdir()).glob('fluke_edge_*'):
        try:
            if time.time() - d.stat().st_mtime > 3600:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


class Edge:
    def __init__(self):
        exe = next((e for e in EDGE if e.exists()), None)
        if not exe:
            raise CDPHata('Edge bulunamadı')
        _eski_profilleri_sil()
        self.prof = tempfile.mkdtemp(prefix='fluke_edge_')
        edge_temizlik.sahip_yaz(self.prof)
        self.job = _is_bos(); askida = 0x4 if self.job else 0   # CREATE_SUSPENDED: işe konmadan alt süreç açamasın
        self.pr = subprocess.Popen([str(exe), '--headless=new', '--disable-gpu', '--remote-debugging-port=0', f'--user-data-dir={self.prof}',
                                    '--no-first-run', '--no-default-browser-check', '--disable-extensions', *AZALT, 'about:blank'],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0) | askida)
        bastan = self.job is not None and _ise_al_ve_baslat(self.job, self.pr)
        dosya = pathlib.Path(self.prof) / 'DevToolsActivePort'
        t0 = time.time()
        while not (dosya.exists() and dosya.stat().st_size > 0):
            if time.time() - t0 > 20:
                self.kapat(); raise CDPHata('Edge hata ayıklama kapısı açılmadı')
            time.sleep(0.05)
        time.sleep(0.05)
        if not bastan:   # iş nesnesi kurulamadıysa eski yol: açılmış süreçleri sonradan bağlamayı dene
            self.job = _is_nesnesi([p.pid for p in edge_surecleri(self.prof)])
        port, yol = dosya.read_text().split()[:2]
        self.ws = _WS(f'ws://127.0.0.1:{port}{yol}')
        self.no = 0; self.olaylar = []

    def canli(self):
        try:
            self.ws.s.settimeout(5); self._cagir('Browser.getVersion', sure=5)
            return True
        except Exception:  # noqa: BLE001
            return False

    def _cagir(self, yontem, params=None, oturum=None, bekle=None, sure=120):
        self.no += 1; no = self.no
        m = {'id': no, 'method': yontem, 'params': params or {}}
        if oturum:
            m['sessionId'] = oturum
        self.ws.gonder(json.dumps(m))
        t0 = time.time()
        while True:
            if time.time() - t0 > sure:
                raise CDPHata(f'{yontem} zaman aşımı')
            if bekle:
                bekle()
            try:
                r = json.loads(self.ws.al())
            except socket.timeout:
                continue
            if r.get('id') == no:
                if 'error' in r:
                    raise CDPHata(f'{yontem}: {r["error"]}')
                return r.get('result', {})
            if 'method' in r:
                self.olaylar.append(r)

    def _olay_bekle(self, ad, oturum, bekle=None, sure=300):
        t0 = time.time()
        while True:
            for i, r in enumerate(self.olaylar):
                if r.get('method') == ad and r.get('sessionId') == oturum:
                    del self.olaylar[i]; return r
            if time.time() - t0 > sure:
                raise CDPHata(f'{ad} gelmedi')
            if bekle:
                bekle()
            try:
                r = json.loads(self.ws.al())
            except socket.timeout:
                continue
            if 'method' in r:
                self.olaylar.append(r)

    def pdf(self, html_yol, pdf_yol, bekle=None):
        """html_yol → pdf_yol. bekle: uzun adımlarda arada çağrılır (Duraklat denetimi; istisna atarsa iş durur)."""
        self.ws.s.settimeout(1.0)
        if bekle:   # dosya denetimi her mesajda değil, saniyede bir
            ham, son = bekle, [0.0]

            def bekle():
                if time.time() - son[0] >= 1:
                    son[0] = time.time(); ham()
        hedef = self._cagir('Target.createTarget', {'url': 'about:blank'})['targetId']
        try:
            ot = self._cagir('Target.attachToTarget', {'targetId': hedef, 'flatten': True})['sessionId']
            self.olaylar = []
            self._cagir('Page.enable', oturum=ot)
            self._cagir('Page.navigate', {'url': pathlib.Path(html_yol).resolve().as_uri()}, oturum=ot)
            self._olay_bekle('Page.loadEventFired', ot, bekle)
            r = self._cagir('Page.printToPDF', {'printBackground': True, 'preferCSSPageSize': True, 'generateDocumentOutline': True,
                                                'displayHeaderFooter': False, 'transferMode': 'ReturnAsStream'}, oturum=ot, bekle=bekle, sure=1800)
            gecici = pathlib.Path(str(pdf_yol) + '.yaziliyor')
            with open(gecici, 'wb') as fh:
                while True:
                    p = self._cagir('IO.read', {'handle': r['stream'], 'size': 4 << 20}, oturum=ot)
                    fh.write(base64.b64decode(p['data']) if p.get('base64Encoded') else p['data'].encode('latin-1'))
                    if p.get('eof'):
                        break
            self._cagir('IO.close', {'handle': r['stream']}, oturum=ot)
            os.replace(gecici, pdf_yol)
        finally:
            try:
                self._cagir('Target.closeTarget', {'targetId': hedef}, sure=10)
            except Exception:  # noqa: BLE001
                pass

    def kapat(self):
        """Edge'e kapan der, beklemez. Bu bilgisayarda Edge'in tüm süreçleri 15–40 s'de kapanıyor (19.12.2026 ölçüm; zorla
        öldürmek de hızlandırmıyor). Eski yol bu beklemeyi her PDF'te ödüyordu. Profil klasörü sonraki açılışta silinir."""
        if getattr(self, 'ws', None):
            try:
                self.ws.s.settimeout(3); self.no += 1
                self.ws.gonder(json.dumps({'id': self.no, 'method': 'Browser.close'}))
            except Exception:  # noqa: BLE001
                pass
            self.ws.kapat()
        else:
            for q in edge_surecleri(self.prof):
                try:
                    q.kill()
                except Exception:  # noqa: BLE001
                    pass


_EDGE: Edge | None = None


def yazdir(html_yol, pdf_yol, bekle=None):
    """Süreç başına tek Edge'i (gerekirse açarak) kullanır. Hata olursa Edge kapatılır ve CDPHata/OSError yükselir."""
    global _EDGE
    if _EDGE is None or not _EDGE.canli():
        _EDGE = Edge()
    try:
        _EDGE.pdf(html_yol, pdf_yol, bekle)
    except BaseException:
        kapat()
        raise


def kapat():
    global _EDGE
    if _EDGE is not None:
        e, _EDGE = _EDGE, None
        e.kapat()


atexit.register(kapat)
