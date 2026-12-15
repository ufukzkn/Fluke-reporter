"""Herkese açık dağıtım reposunu (Fluke-Reporter-Dagitim) bu özel repodan günceller.

Yalnız programın çalışması için gereken dosyalar aktarılır (aşağıdaki LISTE). Fabrika çekimleri (IS2), etiketler, teşhis
günlükleri, eğitim betikleri ve belgeler aktarılmaz. Aktarmadan önce her metin dosyası iç ağ / kişisel bilgi için taranır;
bulunursa hiçbir şey gönderilmez. Dağıtım reposunun geçmişi ayrıdır: her aktarım tek bir "Sürüm <kimlik>" commit'idir.

Kullanım:  python tools/dagitim_yayinla.py           -> yalnız denetler, ne aktarılacağını listeler (hiçbir şey göndermez)
           python tools/dagitim_yayinla.py --gonder  -> denetim temizse dağıtım reposuna gönderir
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

KOK = pathlib.Path(__file__).resolve().parent.parent
DAGITIM = 'https://github.com/ufukzkn/Fluke-Reporter-Dagitim.git'
LISTE = [
    # program
    'arayuz.py', 'arayuz.html', 'fluke_rapor.py', 'toplu_rapor.py', 'rapor_index.py', 'termal_pilot.py', 'thermal_alignment.py',
    'is_yonetimi.py', 'konsolsuz.py', 'requirements.txt', 'config', 'assets', 'models/runs/A_v12_tum/weights/best.pt',
    'tools/is2_temp.py', 'tools/sample_report.py', 'tools/eval_unmasked.py', 'tools/build_dataset.py', 'tools/build_v2.py',
    'tools/class_map.py',
    # kurulum, başlatma, bakım araçları
    'Kur.cmd', 'Kur.ps1', 'Kurulum_Sihirbazi.ps1', 'Kurulum_Sihirbazi.cmd', 'Temiz_Baslat.cmd', 'Arayuz.cmd', 'Toplu.cmd',
    'dagitim', 'tools/teshis.py', 'tools/Teshis.cmd', 'tools/Teshis2.cmd', 'tools/TeshisGonder.cmd', 'tools/surecler.py',
    'tools/Surecleri_Goster.cmd', 'tools/Toplu_Uretimi_Durdur.cmd',
]
# Bulunursa aktarım durur (iç ağ, kişisel yol, şirket adı, bilgisayar adı)
YASAK = re.compile(r'10\.131\.|vitrakaro|eczacibasi|ufuk\.ozkan|Bakim_Onarim|STAJYER|C:\\Users\\ufuk|ghp_[A-Za-z0-9]|github_pat_', re.I)
YASAK_UZANTI = {'.is2', '.is3', '.xlsx', '.xls', '.jpg', '.jpeg', '.png', '.db', '.env'}
README = """# Fluke Reporter

Fluke termal kamera çekimlerinden (.IS2) elektrik panosu raporları (PDF / Excel) üreten masaüstü uygulaması.

## Kurulum
Ortak klasördeki **`Fluke Reporter Kurulum.cmd`** dosyasına çift tıklayın (bu repodaki `dagitim/` klasöründe de var).
Program bu bilgisayarın kendi diskine kurulur; her adım ve tahmini süresi ekranda görünür. Aynı dosya güncellemek için de
kullanılır; ayarlarınız ve raporlarınız korunur, hiçbir şey silinmez.

## Kullanım
Masaüstündeki **Fluke Reporter** kısayolu. Arşiv klasörü (ör. `2026 KAYITLARI`) Ayarlar'dan seçilir; raporlar arşivin
içindeki `RAPORLAR` klasörüne yazılır.

Sorun olursa: `tools\\Teshis.cmd` (teşhis günlüğü üretir).

Bu repo, özel geliştirme reposundan otomatik aktarılan dağıtım kopyasıdır.
"""


def git(*a, cwd, env=None, gizli=False):
    r = subprocess.run(['git', *a], cwd=str(cwd), capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
    if r.returncode and not gizli:
        raise SystemExit(f'git {" ".join(a[:2])} olmadı: {(r.stderr or r.stdout).strip()[-400:]}')
    return r.returncode, r.stdout.strip()


def dosyalar():
    """LISTE'deki yolların git'te izlenen dosyaları (izlenmeyen yerel dosyalar, ör. önbellek, aktarılmaz)."""
    izlenen = set(git('ls-files', '-z', cwd=KOK)[1].split('\0'))
    out = []
    for y in LISTE:
        p = KOK / y
        if p.is_dir():
            out += sorted(f for f in izlenen if f.startswith(y.rstrip('/') + '/'))
        elif y in izlenen:
            out.append(y)
        else:
            print(f'  UYARI: listede var ama git\'te izlenmiyor, atlandı: {y}')
    return out


def denetle(liste):
    sorun = []
    for f in liste + ['.gitignore']:
        p = KOK / f
        if p.suffix.lower() in YASAK_UZANTI:
            sorun.append(f'{f}: yasak dosya türü'); continue
        if p.suffix.lower() in ('.pt',):
            continue
        try:
            for i, satir in enumerate(p.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
                m = YASAK.search(satir)
                if m:
                    sorun.append(f'{f}:{i}: "{m.group(0)}" -> {satir.strip()[:120]}')
        except OSError as e:
            sorun.append(f'{f}: okunamadı {e}')
    return sorun


def main():
    gonder = '--gonder' in sys.argv[1:]
    if git('status', '--porcelain', '--', *LISTE, cwd=KOK)[1]:
        print('UYARI: aktarılacak dosyalarda commit edilmemiş değişiklik var; aktarılan, son commit\'teki halleridir.')
    liste = dosyalar()
    boy = sum((KOK / f).stat().st_size for f in liste)
    print(f'Aktarılacak: {len(liste)} dosya, {boy / 1e6:.1f} MB')
    sorun = denetle(liste)
    if sorun:
        print('\nDURDU: iç ağ / kişisel bilgi ya da yasak dosya bulundu (hiçbir şey gönderilmedi):')
        for s in sorun:
            print('  ', s)
        sys.exit(1)
    print('Denetim temiz: iç ağ yolu, kişisel yol, şirket adı, çekim/Excel dosyası yok.')
    kaynak = git('rev-parse', '--short', 'HEAD', cwd=KOK)[1]
    if not gonder:
        print('\nDeneme: hiçbir şey gönderilmedi. Göndermek için: python tools/dagitim_yayinla.py --gonder')
        for f in liste:
            print('  ', f)
        return
    tmp = pathlib.Path(tempfile.mkdtemp(prefix='fluke_dagitim_'))
    try:
        k, _ = git('clone', '-q', DAGITIM, str(tmp / 'r'), cwd=tmp, gizli=True)
        r = tmp / 'r'
        if k:
            raise SystemExit(f'Dağıtım reposu klonlanamadı: {DAGITIM}\nGitHub\'da bu adla boş bir repo oluşturulmuş olmalı.')
        for x in r.iterdir():   # dağıtım kopyası her seferinde baştan kurulur (silinen dosyalar orada da silinsin)
            if x.name != '.git':
                shutil.rmtree(x) if x.is_dir() else x.unlink()
        for f in liste + ['.gitignore']:
            (r / f).parent.mkdir(parents=True, exist_ok=True)
            # git'teki son commit'in içeriği (çalışma klasöründeki commit'lenmemiş değişiklik aktarılmaz)
            veri = subprocess.run(['git', 'show', f'HEAD:{f}'], cwd=str(KOK), capture_output=True).stdout
            if f.lower().endswith('.cmd'):   # cmd.exe için CRLF (git deposunda LF saklanıyor olabilir)
                veri = veri.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
            (r / f).write_bytes(veri)
        (r / 'README.md').write_text(README, encoding='utf-8')
        (r / '.gitattributes').write_text('*.cmd -text\n', encoding='utf-8')   # CRLF olduğu gibi saklansın ve indirilsin
        env = dict(os.environ, GIT_AUTHOR_NAME='Fluke Reporter', GIT_AUTHOR_EMAIL='fluke-reporter@users.noreply.github.com',
                   GIT_COMMITTER_NAME='Fluke Reporter', GIT_COMMITTER_EMAIL='fluke-reporter@users.noreply.github.com')
        git('add', '-A', cwd=r)
        if not git('status', '--porcelain', cwd=r)[1]:
            print('Dağıtım reposu zaten güncel; gönderilecek değişiklik yok.'); return
        git('commit', '-q', '-m', f'Sürüm {kaynak} ({time.strftime("%d.%m.%Y %H:%M")})', cwd=r, env=env)
        git('branch', '-M', 'main', cwd=r)
        git('push', '-q', 'origin', 'main', cwd=r)
        print(f'Gönderildi: {DAGITIM} (Sürüm {kaynak})')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
