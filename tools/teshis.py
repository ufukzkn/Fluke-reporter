"""ThermalReporter teşhis aracı: program bu bilgisayarda / bu konumda neden yavaş ya da neden açılmıyor?

Ölçer ve tek bir günlük dosyasına yazar (teshis/teshis_<PC>_<tarih>.txt):
  1. Ortam: konum (yerel / ağ), Python, sanal ortam, işlemci, bellek, boş disk, WebView2, antivirüs durumu
  2. Ayarlar: seçili arşiv ve çıktı klasörü
  3. Dosya hızı: yerel deneme klasörü (Downloads\\abc), program klasörü, çıktı klasörü;
     büyük dosya yazma/okuma, çok sayıda küçük dosya, iki yönde kopyalama, robocopy ile kopyalama
  4. Arşiv taraması: klasör ağacını gezme (iki kez: soğuk / ısınmış), robocopy ile listeleme, IS2 okuma hızı
  5. Program başlangıcı: her paketin yüklenme süresi (ayrı süreçte)
  6. Arayüz başlatma denemesi: arayüz.py konsollu çalıştırılır, hataları ve sayfanın kaç saniyede yanıt verdiği yazılır
  7. Çıktı klasörünün yapısı (klasör adları) ve ortak dizin özeti
Hiçbir kaynak dosyaya yazmaz. Deneme dosyaları _teshis_gecici klasörlerinde üretilir ve sonunda silinir.
Kullanım: tools\\Teshis.cmd   (hızlı: tools\\Teshis.cmd hizli  -> arşiv taraması ve arayüz denemesi kısa tutulur)
"""
import ctypes
import json
import os
import pathlib
import platform
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

KOK = pathlib.Path(__file__).resolve().parent.parent
HIZLI = 'hizli' in sys.argv[1:]
IKINCI = 'ikinci' in sys.argv[1:]   # Teshis2.cmd: ilk teşhiste ölçülemeyenler (arşiv, kurulum araçları, yerel kurulum)
TAMDEMO = 'tamdemo' in sys.argv[1:]   # Teshis4.cmd: 1-2 klasörde ağdan ve yerel kopyadan üretim süresi (tam + hızlı)
HIZKIYAS = 'hizkiyas' in sys.argv[1:]   # Hiz_Karsilastir.cmd: bugünkü sürüm ile hızlandırma denemesi (tools/hiz_denemesi.patch) yan yana
KOPYA = 'kopya' in sys.argv[1:]     # Teshis3.cmd: arşivi yerel diske geçici kopyalama süresi (kopyalayıp üretme yöntemi için)
NW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
GUN = KOK / 'teshis'
GUN.mkdir(exist_ok=True)
LOG = GUN / f'teshis{"4" if TAMDEMO else "3" if KOPYA else "2" if IKINCI else ""}_{platform.node()}_{time.strftime("%Y%m%d_%H%M")}.txt'
_f = open(LOG, 'w', encoding='utf-8')
ADIM = [0]
TOPLAM = 7


def yaz(*a):
    s = ' '.join(str(x) for x in a)
    print(s, flush=True)
    _f.write(s + '\n'); _f.flush()


def adim(metin, sure):
    ADIM[0] += 1
    yaz(f'\n[{ADIM[0]}/{TOPLAM}] {metin}  (tahmini {sure})')
    yaz('-' * 78)


def sure(f, *a, **k):
    t = time.perf_counter()
    try:
        r = f(*a, **k)
        return time.perf_counter() - t, r, None
    except Exception as e:  # noqa: BLE001
        return time.perf_counter() - t, None, f'{type(e).__name__}: {e}'


def surucu_turu(p):
    s = str(p)
    if s.startswith('\\\\'):
        return 'ağ (UNC yolu)'
    try:
        t = ctypes.windll.kernel32.GetDriveTypeW(s[:3])
        return {2: 'çıkarılabilir', 3: 'yerel disk', 4: 'ağ sürücüsü (eşlenmiş)', 5: 'CD'}.get(t, f'tür {t}')
    except Exception:  # noqa: BLE001
        return '?'


def bos_alan(p):
    try:
        return f'{shutil.disk_usage(p).free / 2**30:.1f} GB boş'
    except Exception as e:  # noqa: BLE001
        return f'okunamadı ({e})'


def ps(komut, zaman=20):
    try:
        r = subprocess.run(['powershell', '-NoProfile', '-Command', komut], capture_output=True, text=True, timeout=zaman, creationflags=NW,
                           encoding='oem', errors='replace')
        return (r.stdout or r.stderr).strip()
    except Exception as e:  # noqa: BLE001
        return f'çalışmadı ({e})'


def ayarlar():
    for p in (KOK / 'ciktilar' / '_ayarlar.json',):
        try:
            return json.loads(p.read_text(encoding='utf-8'))
        except Exception:  # noqa: BLE001
            pass
    return {}


# ------------------------------------------------------------------ 1
def ortam():
    adim('Ortam bilgisi', '5-20 sn')
    yaz('Tarih            :', time.strftime('%d.%m.%Y %H:%M:%S'))
    yaz('Bilgisayar       :', platform.node(), '| kullanıcı:', os.environ.get('USERNAME', ''))
    yaz('Windows          :', platform.platform())
    yaz('Program klasörü  :', KOK, '|', surucu_turu(KOK), '|', bos_alan(KOK))
    yaz('Çalışma klasörü  :', os.getcwd())
    yaz('Python           :', sys.executable, '|', sys.version.split()[0])
    cfg = pathlib.Path(sys.prefix) / 'pyvenv.cfg'
    if cfg.exists():
        yaz('Sanal ortam      :', sys.prefix, '|', surucu_turu(sys.prefix))
        for l in cfg.read_text(encoding='utf-8', errors='replace').splitlines():
            if l.startswith(('home', 'version', 'executable')):
                yaz('   pyvenv.cfg    :', l.strip())
    yaz('C: diski         :', bos_alan('C:\\'))
    try:
        import psutil
        m = psutil.virtual_memory()
        yaz('Bellek           :', f'{m.total / 2**30:.1f} GB, boşta {m.available / 2**30:.1f} GB', '| çekirdek:', psutil.cpu_count(False), '/', psutil.cpu_count())
    except Exception as e:  # noqa: BLE001
        yaz('Bellek           : psutil yok', e)
    yaz('İşlemci          :', ps("(Get-CimInstance Win32_Processor).Name"))
    yaz('WebView2         :', ps(r"$k='HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}','HKCU:\Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'; foreach($x in $k){ if(Test-Path $x){ (Get-ItemProperty $x).pv } }") or 'bulunamadı')
    yaz('Defender         :', ps("$s=Get-MpComputerStatus -ErrorAction SilentlyContinue; if($s){'gerçek zamanlı koruma: '+$s.RealTimeProtectionEnabled+', ağ dosyası taraması: '+(-not (Get-MpPreference).DisableScanningNetworkFiles)} else {'okunamadı (başka antivirüs ya da yetki)'}"))
    yaz('Diğer antivirüs  :', ps("(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct -ErrorAction SilentlyContinue | ForEach-Object displayName) -join ', '") or 'okunamadı')
    yaz('Ağ bağlantısı    :', ps("(Get-NetConnectionProfile -ErrorAction SilentlyContinue | ForEach-Object { $_.Name + ' (' + $_.InterfaceAlias + ')' }) -join '; '"))
    yaz('VPN bağdaştırıcı :', ps("(Get-NetAdapter -ErrorAction SilentlyContinue | Where-Object { $_.Status -eq 'Up' -and ($_.InterfaceDescription -match 'VPN|Virtual|TAP|Fortinet|Cisco|Palo|WireGuard') } | ForEach-Object InterfaceDescription) -join ', '") or 'yok')
    yaz('Çalışan Fluke    :', ps("(Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -match 'arayuz|toplu_rapor|fluke_rapor' } | ForEach-Object { $_.ProcessId.ToString() + ' ' + ($_.CommandLine -replace '.*\\\\','') }) -join ' | '") or 'yok')
    a = ayarlar()
    yaz('Ayar: arşiv      :', a.get('arsiv', '(seçilmemiş)'), '|', surucu_turu(a['arsiv']) if a.get('arsiv') else '')
    cikti = a.get('cikti') or (str(pathlib.Path(a['arsiv']) / 'RAPORLAR') if a.get('arsiv') else '')
    yaz('Ayar: çıktı      :', cikti or '(yok)', '|', surucu_turu(cikti) if cikti else '', '(ayarda seçili)' if a.get('cikti') else '(varsayılan: arşivin içinde RAPORLAR)')
    return a, cikti


# ------------------------------------------------------------------ 3
def dosya_hizi(yerler):
    adim('Dosya okuma/yazma hızı (her konumda ~60 MB yazılıp silinir)', 'konum başına 10 sn - 3 dk')
    BUYUK, KUCUK_N, KUCUK = 50 * 2**20, 200, 20 * 2**10
    veri = os.urandom(BUYUK)
    kv = os.urandom(KUCUK)
    sonuc = {}
    for ad, yer in yerler:
        if not yer:
            continue
        d = pathlib.Path(yer) / '_teshis_gecici'
        yaz(f'\n  {ad}: {yer}  [{surucu_turu(yer)}]')
        try:
            d.mkdir(parents=True, exist_ok=True)
        except Exception as e:  # noqa: BLE001
            yaz('   klasör oluşturulamadı:', e); continue
        r = {}
        t, _, h = sure(lambda: (d / 'buyuk.bin').write_bytes(veri))
        r['yaz'] = BUYUK / 2**20 / t if not h else 0
        yaz(f'   50 MB tek dosya yazma   : {t:6.2f} sn  ({r["yaz"]:6.1f} MB/s)', h or '')
        t, _, h = sure(lambda: (d / 'buyuk.bin').read_bytes())
        yaz(f'   50 MB tek dosya okuma   : {t:6.2f} sn  ({BUYUK / 2**20 / t:6.1f} MB/s)  (önbellekten gelebilir)', h or '')
        k = d / 'kucuk'; k.mkdir(exist_ok=True)
        t, _, h = sure(lambda: [(k / f'{i:04d}.bin').write_bytes(kv) for i in range(KUCUK_N)])
        r['kucuk'] = t / KUCUK_N * 1000
        yaz(f'   {KUCUK_N} küçük dosya yazma  : {t:6.2f} sn  ({r["kucuk"]:5.1f} ms/dosya)', h or '')
        t, _, h = sure(lambda: [p.stat() for p in k.iterdir()])
        yaz(f'   {KUCUK_N} dosya listele+bilgi: {t:6.2f} sn  ({t / KUCUK_N * 1000:5.1f} ms/dosya)', h or '')
        t, _, h = sure(lambda: [p.read_bytes() for p in k.iterdir()])
        yaz(f'   {KUCUK_N} küçük dosya okuma  : {t:6.2f} sn  ({t / KUCUK_N * 1000:5.1f} ms/dosya)', h or '')
        sonuc[ad] = (d, r)
    # iki yönde kopyalama: yerel <-> diğerleri
    yerel = sonuc.get('Yerel deneme klasörü')
    if yerel:
        yaz('\n  Kopyalama (yerel deneme klasörü ile diğerleri arasında, 50 MB ve 200 küçük dosya):')
        for ad, (d, _) in sonuc.items():
            if ad == 'Yerel deneme klasörü':
                continue
            for yon, kaynak, hedef in (('yerel → ' + ad, yerel[0], d), (ad + ' → yerel', d, yerel[0])):
                t, _, h = sure(shutil.copyfile, kaynak / 'buyuk.bin', hedef / 'kopya.bin')
                yaz(f'   {yon:45s} 50 MB : {t:6.2f} sn ({50 / t:6.1f} MB/s)', h or '')
                (hedef / 'kopya.bin').unlink(missing_ok=True)
                hk = hedef / 'kopya_kucuk'
                t, _, h = sure(shutil.copytree, kaynak / 'kucuk', hk)
                yaz(f'   {yon:45s} 200 dosya (Python)  : {t:6.2f} sn', h or '')
                shutil.rmtree(hk, ignore_errors=True)
                t, _, h = sure(subprocess.run, ['robocopy', str(kaynak / 'kucuk'), str(hk), '/E', '/MT:8', '/NFL', '/NDL', '/NJH', '/NJS', '/NP'], capture_output=True, creationflags=NW)
                yaz(f'   {yon:45s} 200 dosya (robocopy): {t:6.2f} sn', h or '')
                shutil.rmtree(hk, ignore_errors=True)
    for ad, (d, _) in sonuc.items():
        t, _, h = sure(shutil.rmtree, d)
        yaz(f'  Silme ({ad}): {t:5.2f} sn', h or '')


# ------------------------------------------------------------------ 4
def arsiv_tarama(arsiv):
    adim('Arşiv taraması (programın "yenile" düğmesinin yaptığı işe benzer)', 'ağda 10 sn - 10 dk; her 2000 öğede ilerleme yazılır')
    if not arsiv or not os.path.isdir(arsiv):
        yaz('  Arşiv seçilmemiş ya da erişilemiyor:', arsiv); return
    yaz('  Arşiv:', arsiv, '|', surucu_turu(arsiv))

    def gez(bilgi):
        n_d = n_f = n_is2 = 0
        boyut = 0
        is2 = []
        t0 = time.perf_counter()
        yigin = [arsiv]
        while yigin:
            y = yigin.pop()
            try:
                with os.scandir(y) as it:
                    for e in it:
                        if e.is_dir(follow_symlinks=False):
                            n_d += 1
                            if e.name not in ('RAPORLAR',) and not e.name.startswith('_'):
                                yigin.append(e.path)
                        else:
                            n_f += 1
                            if e.name.lower().endswith('.is2'):
                                n_is2 += 1
                                is2.append(e.path)
                                if bilgi:
                                    boyut += e.stat().st_size
                        if (n_d + n_f) % 2000 == 0:
                            print(f'    ... {n_d + n_f} öğe, {time.perf_counter() - t0:.0f} sn', flush=True)
            except OSError as ex:
                yaz('   okunamadı:', y, ex)
            if HIZLI and time.perf_counter() - t0 > 60:
                yaz('   (hızlı kip: 60 sn sonra kesildi)'); break
        return time.perf_counter() - t0, n_d, n_f, n_is2, boyut, is2

    t, nd, nf, ni, _, _ = gez(False)
    yaz(f'  Ağaç gezme (yalnız adlar, 1. kez)      : {t:7.1f} sn | {nd} klasör, {nf} dosya, {ni} IS2')
    t, nd, nf, ni, b, is2 = gez(True)
    yaz(f'  Ağaç gezme (boyut + zaman ile, 2. kez) : {t:7.1f} sn | IS2 toplam {b / 2**30:.2f} GB')
    t, r, h = sure(subprocess.run, ['robocopy', arsiv, os.environ.get('TEMP', 'C:\\Windows\\Temp') + '\\_teshis_yok', '/L', '/E', '/NJH', '/NJS', '/NP', '/NDL', '/FP', '/BYTES', '/XD', 'RAPORLAR', '/MT:16'],
                   capture_output=True, creationflags=NW)
    yaz(f'  robocopy ile listeleme (kopyalamaz)    : {t:7.1f} sn', h or '')
    t, r, h = sure(subprocess.run, ['cmd', '/c', 'dir', '/s', '/b', '/a-d', arsiv + '\\*.IS2'], capture_output=True, creationflags=NW)
    yaz(f'  dir /s ile IS2 listeleme               : {t:7.1f} sn', h or '')
    if is2:
        orn = is2[:: max(1, len(is2) // 20)][:20]
        tb = 0
        t0 = time.perf_counter()
        for p in orn:
            try:
                tb += len(pathlib.Path(p).read_bytes())
            except OSError:
                pass
        t = time.perf_counter() - t0
        yaz(f'  {len(orn)} IS2 okuma (arşivin her yerinden) : {t:7.1f} sn | {t / len(orn):.2f} sn/çekim, {tb / 2**20 / max(t, 1e-6):.1f} MB/s')
        tum = sum(os.path.getsize(p) for p in orn) / len(orn) * len(is2) / 2**20
        yaz(f'  Tüm IS2\'leri yerele kopyalamak (tahmin): ~{tum / max(tb / 2**20 / max(t, 1e-6), 0.1) / 60:.1f} dk ({tum / 1024:.2f} GB)')


# ------------------------------------------------------------------ 5
def paketler(py=None, kok=None, baslik='Paketlerin yüklenme süresi (her biri ayrı süreçte; ilk açılışı taklit eder)'):
    adim(baslik, '20 sn - 5 dk')
    py = py or sys.executable; kok = kok or KOK
    yaz('  Python:', py)
    for m in ('json', 'numpy', 'PIL', 'cv2', 'openpyxl', 'reportlab', 'psutil', 'webview', 'torch', 'ultralytics'):
        t0 = time.perf_counter()
        r = subprocess.run([str(py), '-X', 'utf8', '-c', f'import {m}'], capture_output=True, text=True, creationflags=NW, cwd=str(kok))
        t = time.perf_counter() - t0
        yaz(f'  {m:12s} {t:6.1f} sn', '' if r.returncode == 0 else 'HATA: ' + (r.stderr.strip().splitlines() or ['?'])[-1][:150])


# ------------------------------------------------------------------ 6
def pencereler(pid):
    """pid ve alt süreçlerinin ekranda görünen pencere başlıkları."""
    try:
        import psutil
        pids = {pid} | {c.pid for c in psutil.Process(pid).children(recursive=True)}
    except Exception:  # noqa: BLE001
        pids = {pid}
    u = ctypes.windll.user32
    out = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(h, _):
        p_ = ctypes.c_ulong()
        u.GetWindowThreadProcessId(h, ctypes.byref(p_))
        if p_.value in pids and u.IsWindowVisible(h):
            b = ctypes.create_unicode_buffer(256)
            u.GetWindowTextW(h, b, 256)
            if b.value:
                out.append(b.value)
        return True
    u.EnumWindows(cb, 0)
    return out


def arayuz_dene(py=None, kok=None, baslik='Arayüzü başlatma denemesi (konsollu; pencere açılabilir, ölçümden sonra kapatılır)'):
    adim(baslik, 'en çok 3 dk')
    py = py or sys.executable; kok = kok or KOK
    yaz('  Program:', kok)
    port = 8799
    s = socket.socket()
    try:
        s.bind(('127.0.0.1', port))
    except OSError:
        yaz('  8799 portu dolu, deneme atlandı'); return
    finally:
        s.close()
    hata = GUN / 'arayuz_deneme_cikti.txt'
    with open(hata, 'w', encoding='utf-8') as fo:
        t0 = time.perf_counter()
        p = subprocess.Popen([str(py), '-X', 'utf8', str(kok / 'arayuz.py'), '--port', str(port)], stdout=fo, stderr=subprocess.STDOUT, cwd=str(kok), creationflags=NW)
        yanit = None
        limit = 60 if HIZLI else 180
        while time.perf_counter() - t0 < limit and p.poll() is None:
            try:
                urllib.request.urlopen(f'http://127.0.0.1:{port}/', timeout=3).read(100)
                yanit = time.perf_counter() - t0; break
            except Exception:  # noqa: BLE001
                time.sleep(1)
        durum = p.poll()
        if yanit:
            yaz(f'  Sayfa {yanit:.1f} sn sonra yanıt verdi.')
            for u in ('api/durum', 'api/toplu'):
                t, _, h = sure(lambda: urllib.request.urlopen(f'http://127.0.0.1:{port}/{u}', timeout=300).read())
                yaz(f'  /{u:12s}: {t:6.1f} sn', h or '')
            pen = []
            for _ in range(20):
                time.sleep(1)
                pen = pencereler(p.pid)
                if pen:
                    break
            yaz('  Ekrandaki pencere :', ', '.join(pen) if pen else 'YOK (20 sn içinde görünür pencere açılmadı)')
        elif durum is not None:
            yaz(f'  Arayüz {time.perf_counter() - t0:.1f} sn sonra KAPANDI (çıkış kodu {durum}). Çıktısı aşağıda.')
        else:
            yaz(f'  {limit} sn içinde yanıt yok.')
        if p.poll() is None:
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], capture_output=True, creationflags=NW)
        try:
            p.wait(15)
        except Exception:  # noqa: BLE001
            pass
    cikti = hata.read_text(encoding='utf-8', errors='replace').strip().splitlines()
    yaz('  Arayüzün konsol çıktısı (son 40 satır):')
    for l in cikti[-40:]:
        yaz('   |', l)
    try:
        hata.unlink(missing_ok=True)
    except OSError:
        pass


# ------------------------------------------------------------------ 7
def cikti_yapisi(cikti):
    adim('Çıktı klasörünün yapısı ve ortak dizin', '5 sn - 1 dk')
    if not cikti or not os.path.isdir(cikti):
        yaz('  Çıktı klasörü yok / erişilemiyor:', cikti); return
    for kok, dirs, files in os.walk(cikti):
        d = pathlib.Path(kok).relative_to(cikti)
        if len(d.parts) > 4:
            dirs[:] = []; continue
        pdf = sum(f.lower().endswith('.pdf') for f in files)
        yaz(f'  {"  " * len(d.parts)}{d.name or "(kök)"}/  {pdf} pdf' + (f', diğer: {", ".join(sorted(f for f in files if not f.lower().endswith(".pdf"))[:6])}' if files and len(d.parts) <= 1 else ''))
    for dz in pathlib.Path(cikti).glob('*/_sistem/_dizin.json'):
        try:
            v = json.loads(dz.read_text(encoding='utf-8'))
            k = v if isinstance(v, list) else v.get('raporlar', v.get('kayitlar', []))
            yaz(f'  {dz.parent.parent.name}/_sistem/_dizin.json: {len(k)} kayıt; alanlar: {sorted(k[0].keys()) if k else "-"}')
        except Exception as e:  # noqa: BLE001
            yaz(f'  {dz}: okunamadı {e}')


def tahmini_arsiv():
    """Ayarda arşiv yoksa: kurulumun başlatıldığı klasörün (ortak klasör) yanındaki '2026 KAYITLARI' gibi klasör."""
    try:
        k = pathlib.Path(json.loads((KOK / 'kurulum_bilgisi.json').read_text(encoding='utf-8')).get('kaynak', ''))
    except Exception:  # noqa: BLE001
        return ''
    import re
    for d in (k, k.parent):
        try:
            a = sorted(x for x in d.iterdir() if x.is_dir() and re.fullmatch(r'\d{4} KAYITLARI', x.name))
        except OSError:
            continue
        if a:
            return str(a[-1])
    return ''
GITHUB = 'https://github.com/ufukzkn/Fluke-reporter.git'   # geliştirme reposu (özel): teşhis günlükleri buraya gider


def kurulum_araclari():
    adim('İnternet ve kurulum araçları (git, GitHub, winget, paket sunucuları)', '10 sn - 1 dk')
    ortam_ = dict(os.environ, GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='never')
    gv = shutil.which('git')
    yaz('  git            :', (subprocess.run(['git', '--version'], capture_output=True, text=True, creationflags=NW).stdout.strip() + f' ({gv})') if gv else 'YOK')
    if gv:
        t0 = time.perf_counter()
        try:
            r = subprocess.run(['git', 'ls-remote', '--heads', GITHUB], capture_output=True, text=True, timeout=40, env=ortam_, creationflags=NW, encoding='utf-8', errors='replace')
            yaz(f'  GitHub erişimi : {"VAR (oturum açık; sihirbaz GitHub\'dan çekebilir)" if r.returncode == 0 else "YOK: " + (r.stderr.strip().splitlines() or ["?"])[-1][:150]} ({time.perf_counter() - t0:.1f} sn)')
        except subprocess.TimeoutExpired:
            yaz('  GitHub erişimi : 40 sn içinde yanıt yok')
        if (KOK / '.git').exists():
            for a in (['remote', '-v'], ['log', '-1', '--format=%h %cd', '--date=format:%d.%m.%Y %H:%M'], ['status', '-sb']):
                r = subprocess.run(['git', '-C', str(KOK), *a], capture_output=True, text=True, creationflags=NW, encoding='utf-8', errors='replace')
                yaz(f'  git {" ".join(a[:1]):7s}     :', ' | '.join((r.stdout or r.stderr).strip().splitlines()[:3]))
    yaz('  winget         :', ps('(winget --version) 2>$null') or 'YOK')
    for ad, url in (('github.com', 'https://github.com'), ('pypi.org (paketler)', 'https://pypi.org/simple/pip/'),
                    ('download.pytorch.org', 'https://download.pytorch.org/whl/cpu/'), ('files.pythonhosted.org', 'https://files.pythonhosted.org/')):
        t, r_, h = sure(lambda: urllib.request.urlopen(urllib.request.Request(url, method='HEAD'), timeout=15).status)
        ok = not h or h.startswith('HTTPError')   # sunucu yanıt verdiyse (404 bile) erişim var
        yaz(f'  {ad:22s}: {"erişilebilir" if ok else "ERİŞİLEMİYOR " + h[:120]} ({t:.1f} sn)')
    yaz('  Proxy ayarı    :', ps("(Get-ItemProperty 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings').ProxyServer") or 'yok')
    yaz('  Ağ bağdaştırıcıları (VPN tespiti için):')
    for l in ps("Get-NetAdapter | Where-Object Status -eq 'Up' | ForEach-Object { $_.Name + ' | ' + $_.InterfaceDescription + ' | ' + $_.LinkSpeed }").splitlines()[:8]:
        yaz('   ', l)


def yerel_kurulum():
    for k in (pathlib.Path(os.environ.get('USERPROFILE', 'C:\\')) / 'FlukeReporter', *(pathlib.Path(os.environ.get('LOCALAPPDATA', 'C:\\')) / 'Programs' / a for a in ('ThermalReporter', 'FlukeReporter'))):
        py = k / '.venv-ml' / 'Scripts' / 'python.exe'
        if (k / 'arayuz.py').exists() and py.exists():
            return k, py
    return None, None


def ikinci():
    global TOPLAM
    TOPLAM = 7
    yaz('THERMALREPORTER TEŞHİS 2 (ilk teşhiste ölçülemeyenler)')
    yaz('Günlük:', LOG)
    yaz('Not: evden VPN ile bağlıysanız ağ hızları ofistekinden düşük çıkar; günlük bunu bağdaştırıcı listesinden ayırt eder.')
    t0 = time.time()
    a, cikti = ortam()
    arsiv = a.get('arsiv') if a.get('arsiv') and os.path.isdir(a['arsiv']) else tahmini_arsiv()
    cikti = cikti if cikti and os.path.isdir(cikti) else (os.path.join(arsiv, 'RAPORLAR') if arsiv else '')
    yerel_k, yerel_py = yerel_kurulum()
    adimlar = [(kurulum_araclari, ()), (arsiv_tarama, (arsiv,)), (cikti_yapisi, (cikti,)),
               (dosya_hizi, ([('Yerel deneme klasörü', str(pathlib.Path(os.environ.get('USERPROFILE', 'C:\\')) / 'Downloads' / 'abc'))]
                             + ([('Rapor (çıktı) klasörü', cikti)] if cikti and os.path.isdir(cikti) else []),))]
    if yerel_k:
        adimlar += [(paketler, (yerel_py, yerel_k, f'Yerel kurulumda paket yükleme süreleri ({yerel_k})')),
                    (arayuz_dene, (yerel_py, yerel_k, 'Yerel kurulumdan arayüz başlatma denemesi'))]
    else:
        adimlar += [(lambda: (adim('Yerel kurulum', 'anında'), yaz('  Yerel kurulum yok (%USERPROFILE%\\FlukeReporter). ThermalReporter_Kurulum.cmd çalıştırıldıktan sonra bu teşhis tekrarlanırsa yerel açılış hızı da ölçülür.')), ()),
                    (arayuz_dene, (None, None, 'Bu klasörden arayüz başlatma denemesi (pencere artık açılıyor mu?)'))]
    for f, arg in adimlar:
        try:
            f(*arg)
        except Exception as e:  # noqa: BLE001
            import traceback
            yaz('  BEKLENMEYEN HATA:', e); yaz(traceback.format_exc())
    yaz(f'\nBitti: toplam {(time.time() - t0) / 60:.1f} dk. Günlük: {LOG}')
    _f.close()
    if 'gonderme' not in sys.argv[1:]:
        yaz_ = print
        yaz_('\nGünlük GitHub\'a (ayrı "teshis" dalına) gönderiliyor (sormadan; programın kendisi değişmez)...')
        gonder(LOG)


def arsiv_sec():
    """Arşiv: ayar > kurulum yeri > program klasörünün yanı > Windows klasör seçme penceresi."""
    import re
    a = ayarlar().get('arsiv')
    if a and os.path.isdir(a):
        return a
    t = tahmini_arsiv()
    if t:
        return t
    for d in (KOK.parent, KOK.parent.parent):
        try:
            x = sorted(y for y in d.iterdir() if y.is_dir() and re.fullmatch(r'\d{4} KAYITLARI', y.name))
        except OSError:
            continue
        if x:
            return str(x[-1])
    yaz('  Arşiv bulunamadı: klasör seçme penceresi açılıyor (ör. 2026 KAYITLARI)...')
    r = ps("Add-Type -AssemblyName System.Windows.Forms; $d=New-Object System.Windows.Forms.FolderBrowserDialog; "
           "$d.Description='Termal kayıt (arşiv) klasörünü seçin (ör. 2026 KAYITLARI)'; if($d.ShowDialog() -eq 'OK'){$d.SelectedPath}", 600)
    return r if r and os.path.isdir(r) else ''


def kopya():
    """Kopyalayıp üretme yöntemi için: arşivin yerel diske ilk kopyası ve sonraki eşitlemeler ne kadar sürer,
    ağdan okumaya göre ne kazandırır. Kaynağa yazmaz (robocopy yalnız okur); kopya sonunda sorulur."""
    import random
    import threading
    global TOPLAM
    TOPLAM = 6
    yaz('THERMALREPORTER TEŞHİS 3 (arşivi yerel diske geçici kopyalama süresi)')
    yaz('Günlük:', LOG)
    t0 = time.time()
    ortam()
    adim('Arşiv ve içeriği (RAPORLAR hariç)', 'ağda 10 sn - 3 dk')
    arsiv = arsiv_sec()
    if not arsiv:
        yaz('  Arşiv seçilmedi; ölçülemedi.'); return
    yaz('  Arşiv:', arsiv, '|', surucu_turu(arsiv))
    t = time.perf_counter()
    dosyalar, boyut, uzanti = [], 0, {}
    for kok, dirs, fs in os.walk(arsiv):
        dirs[:] = [d for d in dirs if d.upper() != 'RAPORLAR']
        for f in fs:
            y = os.path.join(kok, f)
            try:
                b = os.path.getsize(y)
            except OSError:
                continue
            dosyalar.append((y, b)); boyut += b
            e = os.path.splitext(f)[1].lower() or '(uzantısız)'
            uzanti[e] = uzanti.get(e, 0) + 1
    t_liste = time.perf_counter() - t
    yaz(f'  Listeleme: {len(dosyalar)} dosya, {boyut / 1e9:.2f} GB, {t_liste:.1f} sn')
    yaz('  Türler   :', ', '.join(f'{k} {v}' for k, v in sorted(uzanti.items(), key=lambda x: -x[1])[:8]))
    hedef = pathlib.Path(os.environ.get('USERPROFILE', 'C:\\')) / 'FlukeReporter_gecici_arsiv' / pathlib.Path(arsiv).name
    bos = shutil.disk_usage(hedef.anchor).free
    yaz(f'  Kopya yeri: {hedef} | {surucu_turu(hedef.anchor)} | {bos / 1e9:.1f} GB boş')
    if bos < boyut * 1.2 + 2e9:
        yaz('  Yerel diskte yeterli yer yok; kopyalanmadı.'); return

    def robocopy(baslik):
        """Kaynak salt okunur; /MT:8 paralel; ilerleme her 15 sn hedef boyutundan yazılır."""
        hedef.mkdir(parents=True, exist_ok=True)
        bitti = threading.Event()

        def izle():
            ts = time.perf_counter()
            while not bitti.wait(15):
                b = sum(f.stat().st_size for f in hedef.rglob('*') if f.is_file())
                yaz(f'    ... {time.perf_counter() - ts:5.0f} sn: {b / 1e9:.2f} / {boyut / 1e9:.2f} GB')
        th = threading.Thread(target=izle, daemon=True); th.start()
        t = time.perf_counter()
        r = subprocess.run(['robocopy', arsiv, str(hedef), '/E', '/XD', 'RAPORLAR', '/MT:8', '/R:1', '/W:1', '/NP', '/NFL', '/NDL', '/NJH'],
                           capture_output=True, text=True, encoding='oem', errors='replace', creationflags=NW)
        sn = time.perf_counter() - t
        bitti.set()
        ozet = [x.rstrip() for x in r.stdout.splitlines() if x.strip()][-6:]   # robocopy özet tablosu (dil Windows'a göre)
        yaz(f'  {baslik}: {sn:.1f} sn ({boyut / 1e6 / max(sn, .01):.1f} MB/s) | robocopy çıkış {r.returncode}' + (' (HATA)' if r.returncode >= 8 else ''))
        for x in ozet:
            yaz('    ' + x)
        return sn

    adim('İlk kopyalama (ağ -> yerel disk, 8 paralel)', f'~{boyut / 1e9:.1f} GB; ağ hızına göre 1-20 dk')
    sn1 = robocopy('İlk kopya')
    adim('Eşitleme (değişiklik yokken yeniden; her üretimden önce yapılacak iş)', '5 sn - 2 dk')
    sn2 = robocopy('Eşitleme')
    adim('Okuma hızı: ağdan ve yerel kopyadan aynı 150 IS2', '10 sn - 2 dk')
    is2 = [y for y, _ in dosyalar if y.lower().endswith('.is2')]
    ornek = random.Random(7).sample(is2, min(150, len(is2)))
    def oku(liste):
        t = time.perf_counter(); n = 0
        for y in liste:
            with open(y, 'rb') as f:
                n += len(f.read())
        return time.perf_counter() - t, n
    s_ag, n = oku(ornek)
    s_yr, _ = oku([str(hedef / os.path.relpath(y, arsiv)) for y in ornek])
    yaz(f'  Ağdan   : {s_ag:.2f} sn ({s_ag / max(len(ornek), 1) * 1000:.0f} ms/çekim, {n / 1e6 / max(s_ag, .01):.1f} MB/s)')
    yaz(f'  Yerelden: {s_yr:.2f} sn ({s_yr / max(len(ornek), 1) * 1000:.0f} ms/çekim)  (yeni yazıldığı için önbellekten gelebilir)')
    adim('Özet (bütün arşiv için)', 'anında')
    ag_tum = s_ag / max(len(ornek), 1) * len(is2)
    sr = lambda x: f'{x:.0f} sn' if x < 90 else f'{x / 60:.1f} dk'
    yaz(f'  IS2 sayısı                      : {len(is2)}')
    yaz(f'  Ağdan bir kez okuma (tahmini)  : {sr(ag_tum)}')
    yaz(f'  İlk kopya                       : {sr(sn1)} (bir kez)')
    yaz(f'  Sonraki eşitleme (değişiklik yok): {sr(sn2)} (her üretimden önce)')
    yaz('  Not: rapor üretiminde süreyi çoğunlukla analiz (model) belirler; okuma farkı bunun yanında küçük kalabilir.')
    yaz('  Kopyayla üretim süresi = ilk kopya (ya da eşitleme) + aynı üretimin yerel kopyadan süresi.')
    yaz('  Dikkat: analiz önbelleği çekimin içeriğine göre tutulur; aynı çekimler ikinci kez üretilirse analiz yapılmaz.')
    yaz('  Adil karşılaştırma için iki yöntem ayrı ve boş önbellekle (ya da yalnız hızlı tarama ile) ölçülmeli.')
    yaz(f'\nBitti: toplam {(time.time() - t0) / 60:.1f} dk. Günlük: {LOG}')
    yaz(f'Yerel kopya duruyor: {hedef}')
    _f.close()
    try:
        c = input('\nYerel kopya silinsin mi? Demo için tutmak isterseniz Enter (H). (E/H): ').strip().lower()
    except EOFError:
        c = ''
    if c in ('e', 'evet'):
        t = time.perf_counter(); shutil.rmtree(hedef.parent, ignore_errors=True)
        print(f'Silindi ({time.perf_counter() - t:.1f} sn).')
    else:
        print('Tutuldu. Programda Ayarlar > arşiv olarak bu klasörü seçip demo üretebilirsiniz. İşiniz bitince klasörü silin.')
    if 'gonderme' not in sys.argv[1:]:
        print('\nGünlük GitHub\'a (ayrı "teshis" dalına) gönderiliyor (sormadan; programın kendisi değişmez)...')
        gonder(LOG)


def klasor_sec(arsiv, alt, ust):
    """Deneme için 30-90 çekimlik alan klasörleri: toplam en az `alt`, en çok `ust` çekim. Döner: klasörler, çekim, bayt."""
    secilen, toplam_n, toplam_b = [], 0, 0
    for grup in sorted(d for d in os.listdir(arsiv) if os.path.isdir(os.path.join(arsiv, d)) and not d.upper().startswith(('01', 'RAPORLAR'))):
        for alan in sorted(os.listdir(os.path.join(arsiv, grup))):
            y = os.path.join(arsiv, grup, alan)
            if not os.path.isdir(y):
                continue
            n = b = 0
            for k, _, fs in os.walk(y):
                for f in fs:
                    if f.lower().endswith('.is2'):
                        n += 1; b += os.path.getsize(os.path.join(k, f))
            if 30 <= n <= 90 and toplam_n + n <= ust:
                secilen.append(y); toplam_n += n; toplam_b += b
                yaz(f'  Seçildi: {os.path.relpath(y, arsiv)} ({n} çekim, {b / 1e6:.0f} MB)')
            if toplam_n >= alt:
                break
        if toplam_n >= alt:
            break
    if not secilen:
        yaz('  Uygun klasör bulunamadı.')
    yaz(f'  Toplam: {toplam_n} çekim, {toplam_b / 1e6:.0f} MB')
    return secilen, toplam_n, toplam_b


def hizkiyas():
    """Aynı çekimler bugünkü sürümle ve hızlandırma denemesiyle dönüşümlü üretilir (her biri boş önbellekle): süre, en yüksek bellek,
    geride kalan Edge ve analiz sonuçlarının aynılığı. İki sürüm de geçici kopyadan çalışır; program, arşiv ve ortak RAPORLAR değişmez."""
    import tempfile
    global TOPLAM
    TOPLAM = 8
    yaz('THERMALREPORTER HIZ KARŞILAŞTIRMASI (bugünkü sürüm / hızlandırma denemesi)'); yaz('Günlük:', LOG)
    t0 = time.time(); ortam(); sys.path.insert(0, str(KOK))
    import edge_temizlik
    adim('Arşiv ve deneme klasörü (30-70 çekim)', 'ağda 10 sn - 1 dk')
    arsiv = arsiv_sec()
    if not arsiv:
        yaz('  Arşiv seçilmedi; ölçülemedi.'); return
    yaz('  Arşiv:', arsiv, '|', surucu_turu(arsiv)); secilen, cekim, _b = klasor_sec(arsiv, 30, 90)
    if not secilen:
        return
    with tempfile.TemporaryDirectory(prefix='tr_hiz_', ignore_cleanup_errors=True) as g:
        g = pathlib.Path(g); yerel = g / 'arsiv'; (g / 'tmp').mkdir()
        adim('Çekimleri ve programın iki kopyasını hazırlama', '10 sn - 2 dk')
        for y in secilen:
            shutil.copytree(y, yerel / os.path.relpath(y, arsiv), ignore=lambda d_, fs: [f for f in fs if not f.lower().endswith('.is2') and not os.path.isdir(os.path.join(d_, f))])
        for ad in os.listdir(arsiv):   # pano listeleri (rapordaki adlar için)
            if ad.startswith('01') and os.path.isdir(os.path.join(arsiv, ad)):
                shutil.copytree(os.path.join(arsiv, ad), yerel / ad)
        sys.path.insert(0, str(KOK)); from rapor_index import MODEL_DOSYALARI
        for s in ('eski', 'yeni'):
            h = g / s; h.mkdir()
            for f in KOK.iterdir():
                if f.is_file() and f.suffix in ('.py', '.json', '.html') or f.name == 'SURUM':
                    shutil.copy2(f, h)
            for d_ in ('config', 'assets', 'tools'):
                shutil.copytree(KOK / d_, h / d_, ignore=shutil.ignore_patterns('__pycache__'))
            for m in MODEL_DOSYALARI:
                (h / m).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(KOK / m, h / m)
        r = subprocess.run(['git', 'apply', '--ignore-whitespace', str(KOK / 'tools' / 'hiz_denemesi.patch')], cwd=g / 'yeni', capture_output=True, text=True,
                           creationflags=NW, env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(g)))
        if r.returncode or (g / 'yeni/fluke_rapor.py').read_bytes() == (g / 'eski/fluke_rapor.py').read_bytes():
            yaz('  Hızlandırma denemesi uygulanamadı:', (r.stderr or 'değişiklik yok')[-300:]); return

        def kos(s, no, kok):
            env = dict(os.environ, FLUKE_CIKTI=str(g / f'onb_{s}{no}'), PYTHONIOENCODING='utf-8', TEMP=str(g / 'tmp'), TMP=str(g / 'tmp'))   # Edge profili burada açılır: yalnız bu denemeninkiler sayılır
            kay = [str(pathlib.Path(kok) / os.path.relpath(y, arsiv)) for y in secilen]
            with open(g / f'{s}{no}.txt', 'w+', encoding='utf-8') as cik:
                t = time.perf_counter(); tepe = 0
                p = subprocess.Popen([sys.executable, '-X', 'utf8', str(g / s / 'fluke_rapor.py'), *kay, '--kok', str(kok), '--cikti', str(g / f'rapor_{s}{no}'), '--excelsiz'],
                                     cwd=g / s, env=env, stdout=cik, stderr=subprocess.STDOUT, creationflags=NW)
                while p.poll() is None:
                    tepe = max(tepe, bellek(p.pid)); time.sleep(1)
                sn = time.perf_counter() - t; cik.seek(0); son = cik.read().strip().splitlines()[-1:]
            t = time.perf_counter()
            while (kalan := len(edge_temizlik.surecler(g))) and time.perf_counter() - t < 90:
                time.sleep(1)
            asili = sum(tutamac(q) == 0 for q in edge_temizlik.surecler(g)) if kalan else 0   # kapatılmış ama Windows'un bitiremediği
            yaz(f'  {"bugünkü" if s == "eski" else "hızlı  "} {no}. tur: {sn:.0f} sn ({sn / cekim:.2f} sn/çekim) | en yüksek bellek {tepe / 1e9:.1f} GB | '
                f'Edge {"kapandı" if not kalan else f"{kalan} süreç kaldı, {asili} tanesi kapatılmış ama Windows bitirememiş"} ({time.perf_counter() - t:.0f} sn) | çıkış {p.returncode} | {"".join(son)[:110]}')
            return sn if p.returncode == 0 else None

        sure_ = {}
        for ad, kok, turlar in (('yerel kopyadan', yerel, 2), ('ağdaki arşivden', arsiv, 2)):
            for no in range(1, turlar + 1):
                adim(f'{ad}, {no}. tur: bugünkü ve hızlı sürüm', f'{cekim} çekim, iki kez; 2 - 8 dk')
                for s in (('eski', 'yeni') if no % 2 else ('yeni', 'eski')):   # sıra değişir: ikinci çalışan disk önbelleğinden yararlanmasın
                    sure_.setdefault((ad, s), []).append(kos(s, f'{no}{"" if kok == yerel else "ag"}', kok))
        adim('Sonuçların karşılaştırılması', '5 sn')
        a, b = [{f.relative_to(g / f'onb_{s}1').as_posix(): f.read_bytes() for f in (g / f'onb_{s}1').rglob('*') if f.is_file() and f.suffix in ('.json', '.jpg', '.png', '.npy', '.npz')} for s in ('eski', 'yeni')]
        fark = [k for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
        yaz(f'  Analiz dosyaları: {len(a)} / {len(b)}, farklı {len(fark)}', fark[:8])
        for ad in dict.fromkeys(k[0] for k in sure_):
            e, y = sure_[ad, 'eski'], sure_[ad, 'yeni']
            if None in e + y:
                yaz(f'  {ad}: bir üretim tamamlanamadı, süre karşılaştırılmadı'); continue
            yaz(f'  SONUÇ {ad}: bugünkü {sum(e) / len(e):.0f} sn, hızlı {sum(y) / len(y):.0f} sn ({(sum(y) / sum(e) - 1) * 100:+.0f}%)')
    yaz(f'\nBitti: toplam {(time.time() - t0) / 60:.1f} dk. Günlük: {LOG}'); _f.close()
    if 'gonderme' not in sys.argv[1:]:
        gonder(LOG)


def tutamac(q):
    try:
        return q.num_handles()
    except Exception:  # noqa: BLE001   (arada kapandı)
        return None


def bellek(pid):
    """Sürecin ve alt süreçlerinin (Edge dahil) kullandığı bellek, bayt."""
    import psutil
    try:
        p = psutil.Process(pid); L = [p, *p.children(recursive=True)]
    except psutil.Error:
        return 0
    t = 0
    for x in L:
        try:
            t += x.memory_info().rss
        except psutil.Error:
            pass
    return t


def tamdemo():
    """Kopyalayıp üretme yöntemi gerçekten hızlandırır mı: aynı 1-2 klasör önce ağdan, sonra yerel kopyadan üretilir;
    her çalıştırma ayrı ve boş analiz önbelleğiyle (FLUKE_CIKTI) yapılır, yani hiçbiri öncekinin analizini kullanmaz.
    Raporlar geçici klasöre yazılır (ortak RAPORLAR'a dokunulmaz), sonunda hepsi silinir. Kaynak arşiv yalnız okunur."""
    import tempfile
    global TOPLAM
    TOPLAM = 9
    yaz('THERMALREPORTER TEŞHİS 4 (1-2 klasörde ağdan ve yerel kopyadan üretim süresi)')
    yaz('Günlük:', LOG)
    t0 = time.time()
    ortam()
    adim('Arşiv ve deneme klasörleri (toplam 60-120 çekim)', 'ağda 10 sn - 1 dk')
    arsiv = arsiv_sec()
    if not arsiv:
        yaz('  Arşiv seçilmedi; ölçülemedi.'); return
    yaz('  Arşiv:', arsiv, '|', surucu_turu(arsiv))
    secilen, toplam_n, toplam_b = klasor_sec(arsiv, 60, 130)
    if not secilen:
        return
    adim('Arşivin "güncel mi" imzası: eski yöntem (dosya başına stat) / yeni (klasör listesinden)', 'ağda 10 sn - 1 dk')
    sys.path.insert(0, str(KOK))
    try:
        from rapor_index import is2_bilgi
        t = time.perf_counter(); bilgi = is2_bilgi([arsiv]); yeni = time.perf_counter() - t
        orn = sorted(bilgi)[::max(1, len(bilgi) // 400)]
        t = time.perf_counter()
        for f_ in orn:
            f_.stat()
        eski_dosya = (time.perf_counter() - t) / max(len(orn), 1)
        yaz(f'  Yeni (klasör listesinden, bütün arşiv {len(bilgi)} IS2): {yeni:.1f} sn')
        yaz(f'  Eski (dosya başına stat): {eski_dosya * 1000:.0f} ms/dosya ({len(orn)} örnek) -> bütün arşiv için +{eski_dosya * len(bilgi):.0f} sn')
    except Exception as e:  # noqa: BLE001
        yaz('  ölçülemedi:', e)
    tmp = pathlib.Path(tempfile.gettempdir()) / 'fluke_teshis4'
    shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
    py = sys.executable

    def uret(baslik, kaynaklar, kok, ad, hizli):
        env = dict(os.environ, FLUKE_CIKTI=str(tmp / f'onbellek_{ad}'), PYTHONIOENCODING='utf-8')
        komut = [py, '-X', 'utf8', str(KOK / 'fluke_rapor.py'), *kaynaklar, '--kok', kok, '--cikti', str(tmp / f'rapor_{ad}'), '--excelsiz'] + (['--hizli'] if hizli else [])
        t = time.perf_counter(); son = ''; i = 0
        p = subprocess.Popen(komut, cwd=str(KOK), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', creationflags=NW)
        for satir in p.stdout:
            satir = satir.rstrip()
            if not satir:
                continue
            son = satir; i += 1
            if i % 15 == 0 or satir.startswith(('TOPLAM', 'CIHAZ', 'HATA', 'Traceback')):
                yaz(f'    {time.perf_counter() - t:5.0f} sn | {satir[:110]}')
        p.wait()
        sn = time.perf_counter() - t
        yaz(f'  {baslik}: {sn:.0f} sn ({sn / max(toplam_n, 1):.2f} sn/çekim) | çıkış {p.returncode} | {son[:140]}')
        return sn if p.returncode == 0 else None

    adim('Hızlı tarama, ağdan (boş önbellek)', f'{toplam_n} çekim; 20 sn - 3 dk')
    h_ag = uret('Hızlı, ağdan', secilen, arsiv, 'h_ag', True)
    adim('Tam tarama, ağdan (boş önbellek; model yüklemesi dahil)', f'{toplam_n} çekim; i5\'te 2-10 dk')
    t_ag = uret('Tam, ağdan', secilen, arsiv, 't_ag', False)
    adim('Klasörlerin yerel diske kopyalanması', f'{toplam_b / 1e6:.0f} MB; 5 sn - 1 dk')
    kopya = tmp / 'arsiv'
    t = time.perf_counter()
    for y in secilen + [os.path.join(arsiv, d) for d in os.listdir(arsiv) if d.upper().startswith('01')]:
        subprocess.run(['robocopy', y, str(kopya / os.path.relpath(y, arsiv)), '/E', '/MT:8', '/R:1', '/W:1', '/NP', '/NFL', '/NDL', '/NJH', '/NJS'],
                       capture_output=True, creationflags=NW)
    k_sn = time.perf_counter() - t
    yaz(f'  Kopyalama: {k_sn:.1f} sn ({toplam_b / 1e6 / max(k_sn, .01):.1f} MB/s)')
    yaz('  Not: bu klasörler az önce ağdan okunduğu için Windows önbelleğinden gelmiş olabilir; Teşhis 3\'teki soğuk hız')
    yaz(f'  10,8 MB/s ile beklenen süre ~{toplam_b / 10.8e6:.0f} sn. Özet bu ikisinden büyük olanı kullanır.')
    k_sn = max(k_sn, toplam_b / 10.8e6)
    yerel = [str(kopya / os.path.relpath(y, arsiv)) for y in secilen]
    adim('Hızlı tarama, yerel kopyadan (boş önbellek)', '10 sn - 2 dk')
    h_yr = uret('Hızlı, yerelden', yerel, str(kopya), 'h_yr', True)
    adim('Tam tarama, yerel kopyadan (boş önbellek; model yüklemesi dahil)', "i5'te 2-10 dk")
    t_yr = uret('Tam, yerelden', yerel, str(kopya), 't_yr', False)
    adim('Özet', 'anında')
    f = lambda x: '—' if x is None else f'{x:.0f} sn'
    yaz(f'  {toplam_n} çekim, {len(secilen)} klasör')
    yaz(f'  Hızlı: ağdan {f(h_ag)} | yerel kopya {f(h_yr)} + kopyalama {k_sn:.0f} sn = {f(h_yr + k_sn) if h_yr is not None else "—"}')
    yaz(f'  Tam  : ağdan {f(t_ag)} | yerel kopya {f(t_yr)} + kopyalama {k_sn:.0f} sn = {f(t_yr + k_sn) if t_yr is not None else "—"}')
    if None not in (h_ag, h_yr, t_ag, t_yr):
        for ad, a_, y_ in (('Hızlı', h_ag, h_yr), ('Tam', t_ag, t_yr)):
            fark = a_ - (y_ + k_sn)
            yaz(f'  {ad}: kopyalama yöntemi {"kazandırır" if fark > 0 else "kazandırmaz"} ({abs(fark):.0f} sn, %{abs(fark) / a_ * 100:.0f}); '
                f'kopya zaten güncelse (eşitleme ~2 sn) fark {a_ - y_:.0f} sn')
        oran = 2948 / max(toplam_n, 1)
        yaz(f'  Bütün arşive (~2.948 çekim) oranla: hızlı ağdan ~{h_ag * oran / 60:.0f} dk, yerelden ~{h_yr * oran / 60:.0f} dk + ilk kopya ~2 dk; '
            f'tam ağdan ~{t_ag * oran / 60:.0f} dk, yerelden ~{t_yr * oran / 60:.0f} dk (model yüklemesi her çalıştırmada bir kez; kaba tahmin)')
    s0 = time.perf_counter(); shutil.rmtree(tmp, ignore_errors=True)
    yaz(f'  Geçici dosyalar silindi ({time.perf_counter() - s0:.0f} sn). Ortak RAPORLAR\'a hiçbir şey yazılmadı.')
    yaz(f'\nBitti: toplam {(time.time() - t0) / 60:.1f} dk. Günlük: {LOG}')
    _f.close()
    if 'gonderme' not in sys.argv[1:]:
        print('\nGünlük GitHub\'a (ayrı "teshis" dalına) gönderiliyor (sormadan; programın kendisi değişmez)...')
        gonder(LOG)


def git(*a, env=None, girdi=None):
    r = subprocess.run(['git', *a], capture_output=True, text=True, cwd=str(KOK), env=env, input=girdi, creationflags=NW, encoding='utf-8')
    return r.returncode, (r.stdout or '').strip(), (r.stderr or '').strip()


def gonder(dosya):
    """Günlüğü GitHub'da ayrı 'teshis' dalına gönderir. Çalışma klasörüne, açık dala ve diğer dosyalara dokunmaz
    (geçici bir dizin dosyasıyla yalnız bu günlüğü içeren bir commit kurulur)."""
    import tempfile
    if shutil.which('git') is None:
        print('git bulunamadı; günlüğü elle gönderin:', dosya); return
    print('\nGitHub\'a gönderiliyor (dal: teshis, yalnız bu günlük)...', flush=True)
    # Günlükler her zaman ÖZEL geliştirme reposuna gider (kurulum herkese açık dağıtım reposundan yapılmış olsa da)
    if str(KOK) not in sys.path:
        sys.path.insert(0, str(KOK))
    import depo
    GITHUB = depo.calisan(git) or depo.ADRESLER[0]   # deponun adı değişmiş olabilir
    REF = 'refs/fluke_teshis/teshis'
    git('fetch', '-q', GITHUB, f'+refs/heads/teshis:{REF}')
    var = git('rev-parse', '-q', '--verify', REF)[0] == 0
    env = dict(os.environ)
    env['GIT_INDEX_FILE'] = os.path.join(tempfile.gettempdir(), f'fluke_teshis_{os.getpid()}.index')
    env.setdefault('GIT_AUTHOR_NAME', 'Fluke Teshis ' + platform.node()); env.setdefault('GIT_AUTHOR_EMAIL', 'teshis@fluke-reporter.local')
    env.setdefault('GIT_COMMITTER_NAME', env['GIT_AUTHOR_NAME']); env.setdefault('GIT_COMMITTER_EMAIL', env['GIT_AUTHOR_EMAIL'])
    try:
        git('read-tree', REF if var else '--empty', env=env)
        k, blob, h = git('hash-object', '-w', str(dosya))
        if k:
            print('  olmadı:', h); return
        git('update-index', '--add', '--cacheinfo', f'100644,{blob},teshis/{dosya.name}', env=env)
        k, agac, h = git('write-tree', env=env)
        k, cm, h = git('commit-tree', agac, *(['-p', REF] if var else []), '-m', f'Teşhis günlüğü: {dosya.name}', env=env)
        if k:
            print('  olmadı:', h); return
        k, o, h = git('push', '-q', GITHUB, f'{cm}:refs/heads/teshis')
        print('  Gönderildi: dal teshis, dosya teshis/' + dosya.name if k == 0 else '  Gönderilemedi: ' + (h or o)[-300:])
    finally:
        try:
            os.unlink(env['GIT_INDEX_FILE'])
        except OSError:
            pass


def main():
    yaz('THERMALREPORTER TEŞHİS', '(hızlı kip)' if HIZLI else '')
    yaz('Günlük:', LOG)
    t0 = time.time()
    a, cikti = ortam()
    adim('Ayarlar okundu (yukarıda)', 'anında')
    yerel = pathlib.Path(os.environ.get('USERPROFILE', 'C:\\')) / 'Downloads' / 'abc'
    yerel.mkdir(parents=True, exist_ok=True)
    yerler = [('Yerel deneme klasörü', str(yerel)), ('Program klasörü', str(KOK))]
    if cikti and os.path.isdir(cikti):
        yerler.append(('Çıktı klasörü', cikti))
    elif a.get('arsiv') and os.path.isdir(a['arsiv']):
        yerler.append(('Arşiv klasörü', a['arsiv']))
    for f, arg in ((dosya_hizi, yerler), (arsiv_tarama, a.get('arsiv')), (paketler, None), (arayuz_dene, None), (cikti_yapisi, cikti)):
        try:
            f(arg) if arg is not None or f in (arsiv_tarama,) else f()
        except Exception as e:  # noqa: BLE001
            import traceback
            yaz('  BEKLENMEYEN HATA:', e); yaz(traceback.format_exc())
    yaz(f'\nBitti: toplam {(time.time() - t0) / 60:.1f} dk. Günlük: {LOG}')
    _f.close()
    if 'gonderme' not in sys.argv[1:]:
        try:
            c = input('\nGünlük GitHub\'a (ayrı "teshis" dalına) gönderilsin mi? Programın kendisi değişmez. (E/H): ').strip().lower()
        except EOFError:
            c = ''
        if c in ('e', 'evet', 'y'):
            gonder(LOG)


if __name__ == '__main__':
    if sys.argv[1:2] == ['gonder']:   # TeshisGonder.cmd: ölçüm yapmadan en son günlüğü gönderir
        _f.close(); LOG.unlink(missing_ok=True)
        son = sorted(GUN.glob('teshis*_*.txt'), key=lambda f: f.stat().st_mtime)
        if not son:
            print('Gönderilecek günlük yok: önce tools\\Teshis.cmd çalıştırın.')
        else:
            print('Gönderilecek günlük:', son[-1].name)
            gonder(son[-1])
    elif HIZKIYAS:
        hizkiyas()
    elif TAMDEMO:
        tamdemo()
    elif KOPYA:
        kopya()
    elif IKINCI:
        ikinci()
    else:
        main()
