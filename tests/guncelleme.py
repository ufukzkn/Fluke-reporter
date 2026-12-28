"""Programın "Güncelle"si: şirketteki sürümden (origin/main) çalışma kaydına (HEAD) geçiş, geçici bir kopyada (≈1 dk).
Eski sürümde ayar, eşik, not ve rapor bırakılır; güncelleme programın kendi adresiyle yapılır, yeni sürüm açılınca hepsi yerinde mi bakılır.
GitHub yerine geçici bir depo kullanılır; gerçek depoya, programa ve arşive dokunulmaz.
Kullanım: .venv-ml/Scripts/python.exe -X utf8 tests/guncelleme.py [eski kayıt] ["<arşiv>"]"""
import json
import pathlib
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.parse

import uctan_uca as u

KOK = u.KOK


def git(*a, cwd=KOK):
    return subprocess.run(['git', *a], cwd=cwd, capture_output=True, encoding='utf-8', check=True).stdout.strip()


def main():
    eski = sys.argv[1] if len(sys.argv) > 1 else 'origin/main'
    arsiv = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else KOK.parent / '2026 KAYITLARI').resolve()
    t = pathlib.Path(tempfile.mkdtemp(prefix='guncelleme_')); p = None; gunluk = open(t / 'sunucu.txt', 'wb')

    def ac(k):
        s = subprocess.Popen([sys.executable, '-X', 'utf8', str(k / 'arayuz.py'), '--port', str(u.KAPI), '--tarayici-acma'], cwd=k, stdout=gunluk, stderr=gunluk)

        def acik():
            try:
                return u.iste('/api/durum')['durum']
            except (OSError, KeyError):
                return None
        u.bekle(acik, 60, 'açılış'); return s

    def kapat(s):
        import psutil
        try:
            q = psutil.Process(s.pid)
            for x in [*q.children(recursive=True), q]:
                x.kill()
        except psutil.Error:
            pass
        s.wait(10)

    try:
        d = t / 'depo.git'; git('clone', '-q', '--bare', str(KOK), str(d)); E = git('rev-parse', eski)
        Y = git('commit-tree', git('merge-tree', '--write-tree', E, 'HEAD'), '-p', E, '-p', git('rev-parse', 'HEAD'), '-m', 'deneme birleştirmesi')   # GitHub'daki PR birleştirmesinin aynısı; çakışma varsa burada durur
        assert git('rev-parse', Y + '^{tree}') == git('rev-parse', 'HEAD^{tree}'), 'birleştirme sonucu denenen sürümle aynı değil'
        git('update-ref', 'refs/heads/yeni', Y); git('fetch', '-q', str(KOK), 'refs/heads/yeni:refs/heads/yeni', cwd=d); git('update-ref', '-d', 'refs/heads/yeni')
        git('update-ref', 'refs/heads/main', E, cwd=d); git('symbolic-ref', 'HEAD', 'refs/heads/main', cwd=d)
        _, a, yol = u.hazirla(t, arsiv); k = t / 'kurulum'; git('clone', '-q', '-b', 'main', str(d), str(k))
        (k / 'ciktilar').mkdir(exist_ok=True); (k / 'ciktilar' / '_ayarlar.json').write_text(json.dumps({'arsiv': str(a)}), encoding='utf-8')
        p = ac(k); once = u.iste('/api/guncelleme')['numara']
        r = u.iste('/api/uret', {'yollar': yol[:2], 'kapsam': 'Eski rapor', 'hizli': False, 'pdf': True, 'excel': True}); assert not r.get('hata'), r
        j = u.bekle(lambda: next((x for x in u.iste('/api/isler') if x['id'] == r['is'] and x['durum'] == 'bitti'), None), 120, 'eski sürümde rapor')
        T = u.iste('/api/esik'); T.pop('_tr'); uc = T['siniflar'].get('capacitor_ucu', {'mutlak': [51, 61, 71]})['mutlak']; T['siniflar']['capacitor']['mutlak'] = [51, 61, 71]; assert not u.iste('/api/esik', {**T, '_kendi': True}).get('hata')
        sha = u.bekle(lambda: u.iste('/api/cekimler'), 30, 'çekim listesi')[0]['sha']
        n = u.iste('/api/not', {'sha': sha, 'etiket': 'Diğer', 'metin': 'güncelleme denemesi'}); assert not (n or {}).get('hata'), n
        eski_cekim = {c['sha'] for c in u.iste('/api/cekimler')}
        git('update-ref', 'refs/heads/main', Y, cwd=d)
        g = u.iste('/api/guncelleme?getir=1'); assert g['geride'] > 0 and not g['yerel_degisiklik'], g
        s = u.iste('/api/guncelle', {}); assert s.get('ok'), s; assert git('rev-parse', 'HEAD', cwd=k) == Y and not git('status', '--porcelain', '-uno', cwd=k)
        kapat(p); p = ac(k)
        assert u.iste('/api/guncelleme')['numara'] == (KOK / 'SURUM').read_text().strip()
        T = u.iste('/api/esik')['siniflar']; assert T['capacitor']['mutlak'] == [51, 61, 71], T['capacitor']
        assert T.get('capacitor_ucu', T['capacitor'])['mutlak'] == uc, T['capacitor_ucu']   # eski sürümde ayrı satır yoksa gövdenin değerini alır
        assert any(x['metin'] == 'güncelleme denemesi' for x in u.iste('/api/notlar')), 'not kayboldu'
        assert any(x.get('ad') == j['rapor'] for x in u.iste('/api/raporlar')), 'rapor listeden düştü'
        assert u.iste(f"/rapor/{urllib.parse.quote(j['rapor'])}/rapor.pdf")[:4] == b'%PDF'
        assert {c['sha'] for c in u.iste('/api/cekimler')} == eski_cekim, 'çekim listesi değişti'
        r = u.iste('/api/uret', {'yollar': yol[:2], 'kapsam': 'Eski rapor', 'hizli': False, 'pdf': True, 'excel': True}); assert not r.get('hata'), r
        assert r.get('hazir') or u.bekle(lambda: next((x for x in u.iste('/api/isler') if x['id'] == r['is'] and x['durum'] in ('bitti', 'guncel')), None), 120, 'yeni sürümde rapor')
        print(f"TAMAM  {once} → {s['numara']}: ayar, eşik, not, rapor ve çekimler yerinde; paket kurulumu {'gerekiyor' if s['kur'] else 'gerekmiyor'}"); return 0
    finally:
        if p:
            kapat(p)
        gunluk.close(); L = [x for x in (t / 'sunucu.txt').read_text('utf-8', 'replace').splitlines() if 'Error' in x or 'Traceback' in x]
        if L:
            print('GÜNLÜKTE HATA:', *L[:8], sep='\n  ')
        for i in range(20):   # kapatılan programın açık dosyası Windows'ta birkaç saniye tutulabilir
            try:
                shutil.rmtree(t, onerror=lambda f, y, _: (pathlib.Path(y).chmod(stat.S_IWRITE), f(y))); break
            except PermissionError:
                time.sleep(1)


if __name__ == '__main__':
    sys.exit(main())
