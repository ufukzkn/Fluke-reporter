"""Sürüm, güncelleme, kurulum kaydı, kısayol ve yeniden başlatma."""
import depo
import json
import os
import platform
import rapor_index
import re
import shutil
import subprocess
import sys
import threading
import time
import toplu_rapor as tr
import arayuz_ortak
from arayuz_ortak import ROOT, ayar_oku, ayar_yaz, yavas_kaydet


def _git(*a, zaman=90):
    e = dict(os.environ, GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='never')   # depo kapalıysa şifre penceresi açılıp beklemesin
    r = subprocess.run(['git', '-C', str(ROOT), *a], capture_output=True, text=True, encoding='utf-8', errors='replace',
                       timeout=zaman, env=e, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return r.returncode, (r.stdout or '').strip(), (r.stderr or '').strip()


DEPO_KAPALI = ('Açık depo bulunamadı: uygulama final sürümünde. Yeni sürümler ortak klasördeki sürüm paketiyle gelir '
               '(paketin içindeki ThermalReporter_Kurulum.cmd; ayarlar ve önbellek korunur).')


def _depo_kapali(e):   # GitHub deposu private yapıldı / kaldırıldı: oturumsuz erişim bu hatalardan birini verir
    e = e.lower()
    return any(k in e for k in ('repository not found', 'could not read username', 'authentication failed',
                                'terminal prompts disabled', 'error: 403', 'returned error: 401', 'returned error: 403'))


def _git_hata(e):
    if 'dubious ownership' in e:
        return ('Git bu klasöre güvenmiyor (dubious ownership). PowerShell\'de bir kez çalıştırın: '
                f'git config --global --add safe.directory {ROOT.as_posix()}')
    return e.splitlines()[-1] if e else 'bilinmeyen git hatası'


def _kod_imzasi():   # çalışan kodun sürümü: .py dosyalarının değişme zamanları (git olmasa da çalışır)
    return max((f.stat().st_mtime for f in ROOT.glob('*.py')), default=0)


BASLANGIC_KODU = _kod_imzasi()


def surum_no():
    """Kullanıcıya gösterilen sürüm numarası (depo kökündeki SURUM dosyası)."""
    try:
        return (ROOT / 'SURUM').read_text(encoding='utf-8').strip() or '0'
    except OSError:
        return '0'


def _sv(s):   # '1.10.2' → (1, 10, 2): sürümleri sayı olarak karşılaştırmak için
    try:
        return tuple(int(x) for x in str(s).strip().split('.'))
    except ValueError:
        return (0,)


def yenilikler(metin, sonra=None, en_cok=None):
    """YENILIKLER.md → [{'surum', 'tarih', 'maddeler'}], en yeni önce; sonra verilirse yalnız ondan yeni sürümler."""
    out = []
    for blok in re.split(r'(?m)^## ', metin or '')[1:]:
        bas, _, govde = blok.partition('\n')
        sv, _, tarih = bas.partition('—')
        sv = sv.strip()
        if sonra is not None and _sv(sv) <= _sv(sonra):
            continue
        out.append({'surum': sv, 'tarih': tarih.strip(), 'maddeler': [x[2:].strip() for x in govde.splitlines() if x.startswith('- ')]})
    out.sort(key=lambda x: _sv(x['surum']), reverse=True)
    return out[:en_cok] if en_cok else out


def hakkinda():
    """Ayarlar › Hakkında: kurulu sürüm ve bütün sürümlerin kaydı (yerel dosyadan; git ya da internet gerekmez)."""
    try:
        kayit = yenilikler((ROOT / 'YENILIKLER.md').read_text(encoding='utf-8'))
    except OSError:
        kayit = []
    return {'numara': surum_no(), 'surumler': kayit}


def program_surumu():
    """Bu kurulumun sürümü: git varsa son commit (kısa kimlik · tarih), yoksa kurulum bilgisinden (sihirbazın yazdığı)."""
    try:
        if shutil.which('git') and (ROOT / '.git').exists():
            k, s, _ = _git('log', '-1', '--format=%h · %cd', '--date=format:%d.%m.%Y %H:%M', zaman=10)
            if k == 0 and s:
                return f'{surum_no()} ({s})'
    except Exception:  # noqa: BLE001
        pass
    try:
        return json.loads((ROOT / 'kurulum_bilgisi.json').read_text(encoding='utf-8')).get('surum', '')
    except Exception:  # noqa: BLE001
        return ''


KURULUM_ACILIS = time.time()


def kisayol_duzelt(masaustu='', programlar='', kayit='HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\FlukeReporter'):
    """Programın adı ThermalReporter oldu (1.5.2). Bu kuruluma ait eski adlı masaüstü / Başlat menüsü kısayolları yeni adla
    yeniden yazılır, Windows Uygulamalar listesindeki ad da değişir. Başka kurulumun kısayoluna dokunulmaz; yeni kısayol
    yazılamazsa eskisi kalır. Bir kez çalışır."""
    if os.name != 'nt' or not (ROOT / 'ThermalReporter.cmd').exists() or \
            (ayar_oku().get('kisayol_ad') == str(ROOT) and not (ROOT / 'Fluke Reporter.lnk').exists()):   # eski sürümün Kur.ps1'i eski adla koyuyordu
        return
    ps = r"""
$ErrorActionPreference = 'Stop'; $kok = $env:TR_KOK.TrimEnd('\'); $w = New-Object -ComObject WScript.Shell
$m = $(if ($env:TR_MASAUSTU) { $env:TR_MASAUSTU } else { [Environment]::GetFolderPath('Desktop') })
$p = $(if ($env:TR_PROGRAMLAR) { $env:TR_PROGRAMLAR } else { [Environment]::GetFolderPath('Programs') })
foreach ($x in @(@($m, $m), @((Join-Path $p 'Fluke Reporter'), (Join-Path $p 'ThermalReporter')), @($kok, $kok))) {
  $l = Join-Path $x[0] 'Fluke Reporter.lnk'
  if (Test-Path -LiteralPath $l) { $e = $w.CreateShortcut($l)
    if ($e.WorkingDirectory.TrimEnd('\') -ieq $kok) {
      New-Item -ItemType Directory -Force $x[1] | Out-Null; $y = Join-Path $x[1] 'ThermalReporter.lnk'; $s = $w.CreateShortcut($y)
      $s.TargetPath = Join-Path $kok 'ThermalReporter.cmd'; $s.WindowStyle = 7; $s.WorkingDirectory = $kok; $s.IconLocation = $e.IconLocation; $s.Save()
      if (Test-Path -LiteralPath $y) { Remove-Item -LiteralPath $l -Force } } }
  if ($x[0] -ne $x[1] -and (Test-Path -LiteralPath $x[0]) -and -not (Get-ChildItem -LiteralPath $x[0] -Force)) { Remove-Item -LiteralPath $x[0] -Force } }
$rk = $env:TR_KAYIT
if ((Test-Path $rk) -and ("$((Get-ItemProperty $rk).InstallLocation)".TrimEnd('\') -ieq $kok)) {
  Set-ItemProperty $rk DisplayName 'ThermalReporter'; Set-ItemProperty $rk Publisher 'ThermalReporter'
  Set-ItemProperty $rk UninstallString ('"' + (Join-Path $kok 'ThermalReporter_Kaldir.cmd') + '"') }
"""
    try:
        r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps], capture_output=True, timeout=60,
                           env=dict(os.environ, TR_KOK=str(ROOT), TR_MASAUSTU=str(masaustu), TR_PROGRAMLAR=str(programlar), TR_KAYIT=kayit),
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if r.returncode == 0:
            ayar_yaz(kisayol_ad=str(ROOT))
        else:
            yavas_kaydet(f'KISAYOL yeni ada geçirilemedi: {r.stderr.decode("cp850", "replace").strip()[:300]}')
    except (OSError, subprocess.SubprocessError):
        pass


def kurulum_kaydi(st):
    """Ortak kayıt: çıktı klasöründeki _kurulumlar/<bilgisayar>_<kullanıcı>.json. Kim, hangi sürümü, nereden (yerel/ağ)
    çalıştırıyor; program açıkken dakikada bir yenilenir (dosyanın değişme zamanı = 'şu an açık' sinyali). Yalnız
    bilgi içindir: hiçbir işi engellemez, başka bilgisayarın kaydına dokunulmaz."""
    surum = program_surumu()
    from rapor_index import ANALIZ_SURUM, RAPOR_SURUM, _ag_yolu
    while True:
        try:
            if st.secili:
                k = st.cikti_kok()   # eski düzendeki dağınık sistem dosyaları _sistem altına (üretim sürüyorsa sonraki turda)
                for x in [k] + [k / ad for ad in st.TOPLU.values()]:
                    try:
                        tr.sistem_tasi(x)
                    except OSError:
                        pass
                d = tr.sis(k) / '_kurulumlar'
                d.mkdir(parents=True, exist_ok=True)
                kul = os.environ.get('USERNAME', '')
                (d / f'{platform.node()}_{kul}.json').write_text(json.dumps({
                    'pc': platform.node(), 'kullanici': kul, 'program': str(ROOT), 'ag_yolu': _ag_yolu(ROOT),
                    'surum': surum, 'rapor_surum': RAPOR_SURUM, 'analiz_surum': ANALIZ_SURUM,
                    'acilis': time.strftime('%d.%m.%Y %H:%M', time.localtime(KURULUM_ACILIS)),
                    'son': time.strftime('%d.%m.%Y %H:%M')}, ensure_ascii=False, indent=1), encoding='utf-8')
        except Exception:  # noqa: BLE001
            pass   # ağ yoksa / yazılamıyorsa sessizce geç: bilgi kaydı
        time.sleep(60)


def kurulumlar(st):
    """Ortak klasördeki kurulum kayıtları (en yeni önce). acik: son 3 dk içinde yenilenmiş."""
    out = []
    d = tr.sis(st.cikti_kok()) / '_kurulumlar' if st.secili else None
    for f in sorted(d.glob('*.json')) if d and d.is_dir() else []:
        try:
            x = json.loads(f.read_text(encoding='utf-8')); yas = tr.simdi(d) - f.stat().st_mtime
            x['acik'] = yas < 180; x['bu'] = x.get('pc') == platform.node() and x.get('kullanici') == os.environ.get('USERNAME', '')
            x['_yas'] = yas; out.append(x)
        except Exception:  # noqa: BLE001
            pass
    out.sort(key=lambda x: x['_yas'])
    return out


ESKI_DALLAR = {'claude/devir-notu', 'old-main', 'antigravity'}   # eski kurulum/deneme dalları: main'e geçiş önerilir


def _paket_kaydi():
    """PAKET.txt: "1.19.0 (abc1234)" → (bütün yazı, paketin yapıldığı kayıt ya da None)."""
    p = (ROOT / 'PAKET.txt').read_text(encoding='utf-8', errors='replace').strip()
    m = re.search(r'\(([0-9a-f]{7,40})\b', p)
    return p, m and m[1]


def _paket_bagla():
    """Zip'ten kurulmuş programı git'e bağlar: geçmiş iner, paketin yapıldığı kayıt kurulu sürüm sayılır. Program dosyaları
    değişmez, yalnız pakette olmayanlar (test, etiket) eklenir; sonrası bildiğimiz güncelleme. Döner: hata ya da None."""
    kayit = _paket_kaydi()[1]
    if not kayit or not shutil.which('git'):
        return _guncelleme_bak(False)['bilgi']
    adres = depo.calisan(_git)
    if not adres:
        return DEPO_KAPALI
    gecici = ROOT / '_bag'; yeni = not (ROOT / '.git').exists()

    def temizle(yol):
        shutil.rmtree(yol, onerror=lambda f, y, _: (os.chmod(y, 0o700), f(y)))   # git'in salt okunur dosyaları
    try:
        if gecici.exists():
            temizle(gecici)   # yarıda kalmış önceki deneme
        if not yeni:
            _git('remote', 'set-url', 'origin', adres)   # eski kurulumun depo adresi kapanmış olabilir
        k, _, e = _git('clone', '-q', '--no-checkout', '-b', 'main', adres, str(gecici), zaman=1800) if yeni else _git('fetch', '-q', 'origin', zaman=1800)
        if k:
            return _git_hata(e)
        if yeni:
            (gecici / '.git').rename(ROOT / '.git')
        _git('config', 'core.autocrlf', 'true')   # paketteki dosyalar CRLF; yoksa git hepsini "yerel değişiklik" sayıp güncellemez
        k, _, e = _git('reset', '-q', kayit)
        if k:
            if yeni:
                temizle(ROOT / '.git')
            return _git_hata(e)
        _git('checkout-index', '-a', '-q')   # var olan dosyaya dokunmaz
        (ROOT / 'PAKET.txt').unlink()
        yavas_kaydet(f'GUNCELLEME sürüm paketi git\'e bağlandı: {kayit} · {adres}')
        return None
    except (OSError, subprocess.SubprocessError) as e:
        return f'Güncelleme hazırlanamadı: {e}'
    finally:
        if gecici.exists():
            shutil.rmtree(gecici, ignore_errors=True)


FINAL_SURUM = (1, 22, 0)   # bu ve sonrası: denetimde yenisi bulunmazsa Ayarlar'da "Final sürüm" yazar


def guncelleme_durum(getir):
    """Ayarlar › Program. İnternete yalnız getir (Denetle düğmesi) bakar; son denetimin zamanı ve sonucu saklanır, sayfa sonradan
    açıldığında o gösterilir. Final sürümde sonuç bir kez saklanır: sayfa açılınca git'e de sorulmaz (yavaş bilgisayarda birkaç saniye sürüyordu)."""
    f = rapor_index.OUT / '_guncelleme.json'; k = rapor_index.json_oku(f) or {}; kayit = ROOT / '.git/logs/HEAD'   # her güncelleme, dal ya da kayıt değişikliğinde yazılır
    damga = [surum_no(), kayit.stat().st_mtime if kayit.exists() else 0]
    if not getir and k.get('damga') == damga:
        return k['son']
    r = _guncelleme_bak(getir); paket = (ROOT / 'PAKET.txt').exists()
    if getir and 'hata' not in r:
        k = {'zaman': int(time.time()), 'paket': r if paket else None}
        rapor_index.yaz_atomik(f, json.dumps(k, ensure_ascii=False), 5)
    elif paket and (k.get('paket') or {}).get('numara') == surum_no():   # paketten kurulumda sunucu bilgisi yerelde durmaz
        r = k['paket']
    r['denetim'] = k.get('zaman')
    r['final'] = bool(r['denetim'] and not r.get('geride') and r.get('dal') == 'main' and _sv(surum_no()) >= FINAL_SURUM)
    if r['final']:
        rapor_index.yaz_atomik(f, json.dumps({**k, 'damga': damga, 'son': r}, ensure_ascii=False), 5)
    return r


def _guncelleme_bak(getir):
    """Uygulama içi güncelleme: dal, son sürüm, sunucuda bekleyen değişiklikler. getir: önce git fetch."""
    if (ROOT / 'PAKET.txt').exists():   # sürüm paketinden kurulum: depo açıksa ilk güncellemede git'e bağlanır (_paket_bagla), kapalıysa final sürüm
        p, kayit = _paket_kaydi()
        if getir and kayit and shutil.which('git') and (adres := depo.calisan(_git)):
            _, uc, _ = _git('ls-remote', adres, 'refs/heads/main')
            if uc:
                yeni = not uc.startswith(kayit)
                return {'dal': 'main', 'ana': 'main', 'surum': p, 'numara': surum_no(), 'geride': int(yeni), 'yerel_degisiklik': False, 'notlar': [],
                        'yeniler': ['Yeni sürüm GitHub’da hazır. İlk güncellemede programın tamamı bir kez iner (birkaç dakika).'] if yeni else []}
        return {'bilgi': f'{"Uygulama final sürümünde; s" if getir else "S"}ürüm paketinden kuruldu ({p}). Yeni sürüm çıkarsa zip dosyasını bir klasöre çıkarıp içindeki '
                         '"ThermalReporter_Kurulum.cmd" dosyasını çalıştırın; ayarlar ve önbellek korunur.', 'numara': surum_no()}
    if not shutil.which('git') or not (ROOT / '.git').exists():
        try:
            k = json.loads((ROOT / 'kurulum_bilgisi.json').read_text(encoding='utf-8')).get('kaynak', '')
        except Exception:  # noqa: BLE001
            k = ''
        if k:
            return {'hata': f'Bu kurulum git olmadan yapıldı, uygulama içinden güncellenemez. Yeni sürüm çıkarsa {k} klasöründeki "ThermalReporter_Kurulum.cmd" dosyasını yeniden çalıştırın; ayarlar ve önbellek korunur.'}
        return {'hata': 'Bu bilgisayarda git yok; güncelleme için git kurulmalı. Kurmak için Başlat menüsünde "cmd" açıp şunu yazın '
                         '(yönetici izni gerekmez, yalnız bu kullanıcıya kurar): winget install --id Git.Git -e --source winget --scope user '
                         '— sonra programı kapatıp açın.' if not shutil.which('git') else
                'Uygulama içinden güncellenemez: program git ile kurulmamış. Yeni sürüm çıkarsa sürüm paketindeki "ThermalReporter_Kurulum.cmd" ile kurulur; ayarlar ve önbellek korunur.'}
    if getir:
        k, _, e = _git('fetch', '-q', 'origin')
        if k and _depo_kapali(e) and (y := depo.origin_duzelt(_git)):   # deponun adı değişmiş: yeni adresten sürer
            yavas_kaydet(f'GUNCELLEME depo adresi değişti: {y}')
            k, _, e = _git('fetch', '-q', 'origin')
        if k:
            return {'bilgi': DEPO_KAPALI, 'numara': surum_no()} if _depo_kapali(e) else {'hata': _git_hata(e)}
    k, dal, e = _git('rev-parse', '--abbrev-ref', 'HEAD')
    if k:
        return {'hata': _git_hata(e)}
    _, surum, _ = _git('log', '-1', '--format=%h · %cd · %s', '--date=format:%d.%m.%Y %H:%M')
    k, ust, _ = _git('rev-parse', '--abbrev-ref', '@{u}')
    # Program bulunduğu dalı izler (şirket kurulumu main, geliştirme kopyası dev). Yalnız sunucuda karşılığı olmayan ya da
    # eski deneme dallarındaki kurulumlara main'e geçiş önerilir.
    izle = k == 0 and ust.startswith('origin/') and dal not in ESKI_DALLAR
    r = {'dal': dal, 'surum': surum, 'ana': dal if izle else 'main', 'numara': surum_no()}
    try:
        r['notlar'] = yenilikler((ROOT / 'YENILIKLER.md').read_text(encoding='utf-8'), en_cok=3)   # kurulu sürümün son notları
    except OSError:
        r['notlar'] = []
    hedef = ust if izle else 'origin/main'
    _, n, _ = _git('rev-list', '--count', f'HEAD..{hedef}')
    _, yeni, _ = _git('log', '-8', '--format=%cd · %s', '--date=format:%d.%m.%Y', f'HEAD..{hedef}')
    _, degisik, _ = _git('status', '--porcelain', '-uno')
    r.update(geride=int(n or 0), yeniler=yeni.splitlines() if yeni else [], yerel_degisiklik=bool(degisik))
    if r['geride']:   # sunucudaki sürüm numarası ve kurulu sürümden sonraki yenilikler
        _, ys, _ = _git('show', f'{hedef}:SURUM')
        _, ym, _ = _git('show', f'{hedef}:YENILIKLER.md')
        r['yeni_numara'] = ys.strip() or None
        r['gelecek'] = yenilikler(ym, sonra=r['numara'])
    return r


def esik_tasi():
    """Eski sürümde Eşikler kaydı varsayılan dosyaya (Git'te izlenen) yazılıyordu; o değişiklik güncellemeyi engeller.
    Değerler farklıysa kullanıcı dosyasına taşınır, varsayılan dosya Git'teki hâline döner. Sonuç: taşındı mı."""
    k, _, _ = _git('diff', '--quiet', '--', 'config/esik_tablosu.json')
    if not k:
        return False
    try:
        yerel = json.loads(rapor_index.ESIK_VARSAYILAN.read_text(encoding='utf-8'))
        k2, bas, _ = _git('show', 'HEAD:config/esik_tablosu.json')
        if k2:
            return False
        fark = rapor_index.esik_degerleri(yerel) != rapor_index.esik_degerleri(json.loads(bas))
        if fark and not rapor_index.ESIK_KULLANICI.exists():
            rapor_index.yaz_atomik(rapor_index.ESIK_KULLANICI, json.dumps(rapor_index.esik_degerleri(yerel), ensure_ascii=False, indent=1), 5, kalici=True)
    except (OSError, ValueError, KeyError):
        return False
    k3, _, _ = _git('checkout', '--', 'config/esik_tablosu.json')
    return not k3


def guncelle():
    """Bulunduğu dalı (eski deneme dalındaysa main'e geçerek) yalnız ileri sarar (--ff-only); yerel değişiklik varsa dokunmaz."""
    if (ROOT / 'PAKET.txt').exists() and (h := _paket_bagla()):
        return {'hata': h}
    if esik_tasi():   # eski sürümün eşik kaydı güncellemeyi engellemesin
        yavas_kaydet('GUNCELLEME eski eşik kaydı config/esik_kullanici.json dosyasına taşındı')
    d = guncelleme_durum(True)
    if d.get('hata') or d.get('bilgi'):   # paket kurulumu / depo kapalı: güncellenecek bir şey yok
        return {'hata': d.get('hata') or d['bilgi']}
    if d['yerel_degisiklik']:
        return {'hata': 'Program dosyalarında yerel değişiklik var; güvenlik için otomatik güncellenmedi.'}
    _, once, _ = _git('rev-parse', 'HEAD')
    if d['dal'] != d['ana']:
        k, _, e = _git('checkout', d['ana'])
        if k:
            return {'hata': _git_hata(e)}
    k, _, e = _git('pull', '--ff-only', '-q')
    if k:
        return {'hata': _git_hata(e)}
    _, degisen, _ = _git('diff', '--name-only', once, 'HEAD')
    dg = degisen.splitlines()
    try:
        yn = yenilikler((ROOT / 'YENILIKLER.md').read_text(encoding='utf-8'), sonra=d['numara'])
    except OSError:
        yn = []
    return {'ok': True, 'degisen': len(dg), 'kur': any(x in ('requirements.txt', 'Kur.ps1') for x in dg), 'numara': surum_no(), 'gelecek': yn,
            'surum': _git('log', '-1', '--format=%h · %cd · %s', '--date=format:%d.%m.%Y %H:%M')[1]}


_YB_KOD = r'''
import ctypes, socket, subprocess, sys, time
pid, port = int(sys.argv[1]), int(sys.argv[2])
try:   # eski süreç gerçekten bitene kadar (en çok 30 sn)
    k = ctypes.windll.kernel32; h = k.OpenProcess(0x00100000, False, pid)   # SYNCHRONIZE
    if h:
        k.WaitForSingleObject(h, 30000); k.CloseHandle(h)
except Exception:
    time.sleep(3)
t0 = time.time()
while time.time() - t0 < 15:   # kapı (port) boşalana kadar: yoksa yeni süreç "zaten çalışıyor" sanıp eskiye bağlanır
    s = socket.socket()
    try:
        s.bind(('127.0.0.1', port)); s.close(); break
    except OSError:
        s.close(); time.sleep(0.5)
time.sleep(2)   # eski pencerenin tarayıcı bileşeni (WebView2) kapanabilsin: aynı profili iki pencere paylaşınca sayfa bozuluyordu
if sys.argv[3] == '--konsol':   # paket listesi değişti: kurulum görünür bir pencerede çalışır (adımları ve süresi görünür)
    subprocess.Popen(sys.argv[4:], creationflags=0x00000010)   # CREATE_NEW_CONSOLE
else:
    subprocess.Popen(sys.argv[3:])
'''


def yeniden_baslat(port=8770, kur=False):
    """Güncellemeden sonra yeniden başlatma. Yeni süreç, eskisi ve onun penceresi tamamen kapanınca açılır (eskiden sabit
    2 sn bekleniyordu: yavaş bilgisayarda yeni pencere eskisinin kapanmakta olan tarayıcı bileşenine takılıp sekmeler
    karışıyordu; kapatıp açınca düzeliyordu)."""
    hedef = (['--konsol', os.environ.get('COMSPEC', 'cmd.exe'), '/c', str(ROOT / 'Kur.cmd')] if kur else
             [sys.executable, '-X', 'utf8', str(ROOT / 'arayuz.py'), *sys.argv[1:]])
    subprocess.Popen([sys.executable, '-c', _YB_KOD, str(os.getpid()), str(port), *hedef],
                     cwd=str(ROOT), creationflags=getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    def _kapat():
        if arayuz_ortak.ANA_PENCERE is not None:   # modülden okunur: pencere sonradan açılıyor
            try:
                arayuz_ortak.ANA_PENCERE.destroy()   # pencere düzgün kapansın (tarayıcı bileşeni de)
            except Exception:  # noqa: BLE001
                pass
        time.sleep(2.5)
        os._exit(0)
    threading.Timer(0.5, _kapat).start()
