"""İki bilgisayar aynı arşivle ve ortak rapor klasörüyle çalışınca: iki program kopyası, ayrı FLUKE_CIKTI ve COMPUTERNAME.
Gerçek arşive, ayarlara ve raporlara dokunulmaz. Yalnız işlemci, en çok 4 iş parçacığı (≈4 dk).
Kullanım: .venv-ml/Scripts/python.exe -X utf8 tests/iki_bilgisayar.py ["<arşiv>"]"""
import json
import os
import pathlib
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import uctan_uca as u  # noqa: E402

KAPAT = 'Yanlış alarm'
PDISI = 'Pano dışı (sıcak nokta / eleman pano dışında)'
SEVIYE = 'Seviye (elle verildi)'


class Bilgisayar:
    def __init__(self, t, ad, k):
        self.ad, self.k, self.cikti = ad, k, t / f'cikti_{ad}'; self.cikti.mkdir(exist_ok=True); self.kapi = u._bos_kapi(); self.p = None; self.gunluk = open(t / f'{ad}.txt', 'ab')

    def ac(self):
        o = {**os.environ, 'FLUKE_CIKTI': str(self.cikti), 'COMPUTERNAME': self.ad, 'CUDA_VISIBLE_DEVICES': '-1', 'OMP_NUM_THREADS': '2'}; o.pop('FLUKE_ORTAK_ANALIZ', None)
        self.p = subprocess.Popen([sys.executable, '-X', 'utf8', str(self.k / 'arayuz.py'), '--port', str(self.kapi), '--tarayici-acma'], cwd=self.k, env=o, stdout=self.gunluk, stderr=self.gunluk,
                                  creationflags=getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0))
        u.bekle(self.hazir, 90, f'{self.ad} açılış')

    def hazir(self):
        try:
            return self.iste('/api/durum').get('durum')
        except OSError:
            return None

    def iste(self, yol, govde=None):
        r = urllib.request.Request(f'http://127.0.0.1:{self.kapi}{yol}', None if govde is None else json.dumps(govde).encode(), {'Content-Type': 'application/json'})
        with urllib.request.urlopen(r, timeout=240) as c:
            return json.loads(c.read())

    def kapat(self):
        if self.p and self.p.poll() is None:
            import psutil
            try:
                P = psutil.Process(self.p.pid); L = [*P.children(recursive=True), P]
            except psutil.Error:
                L = []
            for x in L:
                try:
                    x.kill()
                except psutil.Error:
                    pass
            psutil.wait_procs(L, 15)
        self.p = None

    def bosta(self):
        return not any(m.get('calisiyor') for m in self.iste('/api/toplu')['modlar'])

    def baslat(self, mod='tam', **g):
        r = self.iste('/api/toplu/baslat', {'mod': mod, 'kapsam': [], 'cihaz': 'cpu', **g}); assert not r.get('hata'), (self.ad, r)

    def notlar(self):
        return self.iste('/api/notlar')

    def bulgu(self, sha):
        return {f['eleman']: f['sev'] for f in self.iste('/api/incele?sha=' + sha)['an']['findings']}

    def isaretle(self, sha, etiket, f, son):
        return self.iste('/api/not', {'sha': sha, 'etiket': etiket, 'metin': f + son})

    def sql(self, q, a=()):
        db = sqlite3.connect(next(self.cikti.rglob('index.sqlite'))); db.row_factory = sqlite3.Row
        try:
            return [dict(x) for x in db.execute(q, a)]
        finally:
            db.close()

    def analiz(self, sha):
        return next(self.cikti.rglob(sha + '/analiz.json'))


def main():
    A_ = [x for x in sys.argv[1:] if not x.startswith('--')]; yalniz = [s for x in sys.argv if x.startswith('--yalniz=') for s in x[9:].split(',')]
    arsiv = pathlib.Path(A_[0] if A_ else u.KOK.parent / '2026 KAYITLARI').resolve(); t = pathlib.Path(tempfile.mkdtemp(prefix='iki_pc_')).resolve(); hata = []; PC = []
    try:
        k, a, Y = u.hazirla(t, arsiv); R = a / 'RAPORLAR'; ortak = R / '_sistem' / 'analiz_ortak'
        sys.path.insert(0, str(u.KOK)); from rapor_index import MODEL_DOSYALARI
        for m in MODEL_DOSYALARI:
            (k / m).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(u.KOK / m, k / m)
        k2 = t / 'program2'; shutil.copytree(k, k2)
        A, B = PC[:] = [Bilgisayar(t, 'PC-A', k), Bilgisayar(t, 'PC-B', k2)]; D = {}

        def dene(ad, f):
            if yalniz and not any(s in ad for s in yalniz) and not ad.startswith('A üretir'):
                return
            t0 = time.time()
            try:
                s = f(); print(f'TAMAM  {ad} ({time.time() - t0:.1f} sn){" · " + str(s) if s else ""}', flush=True)
            except Exception as e:  # noqa: BLE001
                hata.append(ad); print(f'HATA   {ad}: {type(e).__name__}: {str(e)[:500]}', flush=True)

        def bitsin(*L):
            time.sleep(1); [u.bekle(x.bosta, 400, f'{x.ad} üretim') for x in L]
            for x in L:   # açık program listesini 5 dakikada bir paylaşır; beklemeden "Arşivi yeniden tara"
                x.iste('/api/yenile', {})

        def a_uretir():
            A.ac(); A.baslat(); bitsin(A); C = A.iste('/api/cekimler'); assert C, 'çekim yok'
            for c in C:   # işaretlenecek satırlar: elemana ait ve yeri belli
                an = A.iste('/api/incele?sha=' + c['sha'])['an']
                for f in an['findings']:
                    if f.get('no') and 'ir' in an['dets'][f['no'] - 1]:
                        D.setdefault('satir', []).append((c['sha'], f"{f['eleman']} ({f['tmax']} °C, {f['sev']}) · yer [{', '.join(map(str, an['dets'][f['no'] - 1]['ir']))}]", f['eleman'], f['sev']))
            B.ac(); u.bekle(lambda: len(B.iste('/api/cekimler')) == len(C), 90, "A'nın analizleri B'ye gelmedi")
            assert {c['sha']: c['en'] for c in B.iste('/api/cekimler')} == {c['sha']: c['en'] for c in C}, 'iki bilgisayarda en ağır seviye farklı'
            return f"{len(C)} çekim, {len(D.get('satir', []))} elemanlı satır; B ortaktan aldı"

        def karar(x, sha):
            return sorted((e['karar'], e.get('neden') or e.get('sev')) for e in x.iste('/api/incele?sha=' + sha)['an'].get('elle_karar') or [])

        def ayni_satir():
            sha, m, ad, sev = D['satir'][0]; A.notlar(); B.notlar()
            A.isaretle(sha, KAPAT, m, ': gerçek bir bulgu değil'); B.iste('/api/not', {'sha': sha, 'etiket': SEVIYE, 'metin': m + ': seviye Acil'})
            u.bekle(lambda: (A.notlar(), B.notlar(), karar(A, sha) == karar(B, sha) and len(karar(A, sha)) == 1)[-1], 20, 'iki bilgisayarda karar farklı kaldı'); assert A.bulgu(sha) == B.bulgu(sha); return f'{ad}: iki bilgisayarda da {karar(A, sha)}'

        def oburunde_geri_al():
            sha, m, ad, sev = D['satir'][0]
            for n in [n for n in B.notlar() if n['durum'] == 'açık']:   # A'nınki de B'den kaldırılır
                B.iste('/api/not', {'id': n['id'], 'durum': 'çözüldü'})
            u.bekle(lambda: not [n for n in A.notlar() if n['durum'] == 'açık'], 20, "B'de kaldırılan işaret A'da açık kaldı"); time.sleep(.5)   # defter arka planda paylaşılır; dolu bilgisayarda 1 saniyeyi aşabiliyor
            assert not karar(A, sha) and A.bulgu(sha) == B.bulgu(sha) and A.bulgu(sha).get(ad) == sev, (A.bulgu(sha), B.bulgu(sha))
            i = [n for n in A.notlar() if n['etiket'] == KAPAT][0]; A.iste('/api/not', {'id': i['id'], 'durum': 'açık'}); t0 = time.time(); u.bekle(lambda: [n for n in B.notlar() if n['uid'] == i['uid']][0]['durum'] == 'açık', 20, 'yeniden açılan işaret B\'ye gelmedi'); s = time.time() - t0
            A.iste('/api/not', {'id': i['id'], 'durum': 'çözüldü'}); u.bekle(lambda: not [n for n in B.notlar() if n['durum'] == 'açık'], 20, "A'da kaldırılan işaret B'de açık kaldı"); return f'yeniden açılan işaret {s:.1f} sn içinde geldi'

        def ag_yok():
            sha, m, ad, sev = D['satir'][-1]; g = t / 'uzakta'; u.bekle(lambda: tasindi(a, g), 20, 'arşiv kenara alınamadı')
            try:
                r = B.isaretle(sha, PDISI, m, ': pano dışında'); assert r.get('ok'), r; assert ad not in B.bulgu(sha), 'ağ yokken işaret B\'de işlemedi'
            finally:
                u.bekle(lambda: tasindi(g, a), 20, 'arşiv geri gelmedi')
            assert [r['paylasildi'] for r in B.sql("SELECT paylasildi FROM notlar WHERE etiket=?", (PDISI,))] == [0]
            u.bekle(lambda: (B.notlar(), time.sleep(.5), [n for n in A.notlar() if n['etiket'] == PDISI and n['durum'] == 'açık'])[-1], 90, 'işaret sonradan gitmedi'); assert ad not in A.bulgu(sha)

        def tasindi(x, y):
            try:
                x.rename(y); return True
            except OSError:
                return False

        def bekleyen_toparla():
            sha, m, ad, sev = D['satir'][-1]
            for x in (A, B):
                c = x.iste('/api/toplu/elle')['cekim']; assert [z['sha'] for z in c] == [sha] and c[0]['ne'] == ['pano dışı'], (x.ad, c)
            r = A.iste('/api/toplu/toparla', {'mod': 'tam', 'cihaz': 'cpu'}); assert not r.get('hata'), r; bitsin(A)
            for x in (A, B):
                assert u.bekle(lambda: not x.iste('/api/toplu/elle')['cekim'], 30, f'{x.ad}: Toparla sonrası bekleyen kaldı')

        def farkli_analiz():
            """B'nin iki sonucu ortaktan farklı: birinin boyu da değişti, ötekinde yalnız bir rakam."""
            S = [c['sha'] for c in B.iste('/api/cekimler')][:2]; B.kapat(); asil = [B.analiz(s).read_bytes() for s in S]
            for s, b, v in zip(S, asil, ('kisa', 'ayni_boy')):
                an = json.loads(b); d = next(d for d in an['dets'] if 'tmax' in d); d['tmax'] = 7 if v == 'kisa' else float(str(d['tmax'])[:-1] + ('1' if str(d['tmax'])[-1] != '1' else '2')); yeni = json.dumps(an, ensure_ascii=False, default=str).encode()
                assert v == 'kisa' or len(yeni) == len(b), 'deneme kuruluşu'; B.analiz(s).write_bytes(yeni)
            B.ac(); B.baslat(zorla=True); bitsin(B)
            kalan = [v for s, b, v in zip(S, asil, ('kisa', 'ayni_boy')) if B.analiz(s).read_bytes() != b]; assert not kalan, f'ortaktan farklı kaldı: {kalan}'

        def bozuk_json():
            f = sorted(x for x in ortak.rglob('*.json'))[0]; asil = json.loads(f.read_text(encoding='utf-8')); f.write_text('{"surum"', encoding='utf-8'); s = f.stem
            B.kapat(); [x.unlink() for x in B.cikti.rglob(s + '/analiz.json')]; db = sqlite3.connect(next(B.cikti.rglob('index.sqlite'))); db.execute('DELETE FROM analiz WHERE sha=?', (s,)); db.commit(); db.close()
            B.ac(); B.baslat(zorla=True); bitsin(B); assert json.loads(f.read_text(encoding='utf-8')) == asil, 'bozuk dosya yenilenmedi ya da farklı'

        def ayni_anda():
            A.baslat(zorla=True); B.baslat(zorla=True); bitsin(A, B); P = [x for x in (R / 'Tam tarama').rglob('*.pdf')]
            assert P and all(p.read_bytes()[:4] == b'%PDF' and p.read_bytes()[-1024:].rstrip().endswith(b'%%EOF') for p in P)
            for x in (A, B):
                u.bekle(lambda: (e := x.iste('/api/toplu/eksik?mod=tam')).get('birimler') == [] and not e.get('hesaplaniyor'), 60, f'{x.ad}: raporlar güncel görünmüyor')
            assert not [x for x in R.rglob('*.tmp')] and {c['sha']: c['en'] for c in A.iste('/api/cekimler')} == {c['sha']: c['en'] for c in B.iste('/api/cekimler')}; return f'{len(P)} PDF'

        for ad, f in (('A üretir, B ortaktan alır', a_uretir), ('Aynı satıra iki bilgisayardan farklı işaret', ayni_satir), ('Öbüründe geri alma ve yeniden açma', oburunde_geri_al),
                      ('Ağ yokken konan işaret sonra gider', ag_yok), ('İşaret iki bilgisayarda da bekler, Toparla yeniler', bekleyen_toparla), ('Yerel analizi ortaktan farklı bilgisayar', farkli_analiz),
                      ('Ortakta bozuk JSON', bozuk_json), ('Aynı anda rapor üretme', ayni_anda)):
            dene(ad, f)
    finally:
        for x in PC:
            x.kapat(); x.gunluk.close()
        if '--birak' in sys.argv:
            print('Klasör:', t)
        else:
            shutil.rmtree(t, ignore_errors=True)
    print('SONUÇ: ' + (f'{len(hata)} sorun: {hata}' if hata else 'hepsi tamam')); return len(hata)


if __name__ == '__main__':
    sys.exit(main())
