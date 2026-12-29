"""Düğmelerin yaptığı işler, geçici bir kopyada baştan sona (hızlı tarama; model gerekmez, ≈1 dk).
Programın kopyası, küçük bir arşiv ve çıktılar geçici klasördedir; gerçek arşive, ayarlara ve raporlara dokunulmaz.
Kullanım: .venv-ml/Scripts/python.exe -X utf8 tests/uctan_uca.py [--tam] [--yalniz=<adım adından parça>,…] ["<arşiv>"]
--tam: yalnız modelli tam tarama; sonuç bu bilgisayarın önbelleğindeki analizlerle bayt bayt karşılaştırılır."""
import io
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.error
import urllib.parse
import urllib.request
import zipfile

KOK = pathlib.Path(__file__).resolve().parents[1]
def _bos_kapi():   # iki sohbet aynı anda deneyince biri ötekinin sunucusuna bağlanıyordu (Windows aynı kapıyı ikisine de verir)
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0)); return s.getsockname()[1]


KAPI = next((int(x[7:]) for x in sys.argv if x.startswith('--kapi=')), 0) or _bos_kapi()


def hazirla(t, arsiv):
    """Program kopyası + iki bölgeden 3 pano, pano başına 2 çekim."""
    k, a = t / 'program', t / 'arsiv'; k.mkdir()
    for f in [*KOK.glob('*.py'), *KOK.glob('*.html'), KOK / 'SURUM', KOK / 'YENILIKLER.md']:
        shutil.copy2(f, k)
    for d in ('config', 'tools', 'assets'):
        shutil.copytree(KOK / d, k / d, ignore=shutil.ignore_patterns('esik_kullanici.json', 'esik_tablolari.json', '__pycache__'))
    shutil.copytree(next(arsiv.glob('01-*')), a / next(arsiv.glob('01-*')).name)
    yol = []
    for bolge in sorted(next(arsiv.glob('04-*')).iterdir())[:2]:
        for pano in sorted(p for p in bolge.iterdir() if p.is_dir() and len(list(p.glob('*.IS2'))) > 1)[:2 if not yol else 1]:
            h = a / pano.relative_to(arsiv); h.mkdir(parents=True); yol.append(h.relative_to(a).as_posix())
            for f in sorted(pano.glob('*.IS2'))[:2]:
                shutil.copy2(f, h)
    (k / 'ciktilar').mkdir(); (k / 'ciktilar' / '_ayarlar.json').write_text(json.dumps({'arsiv': str(a)}), encoding='utf-8')
    return k, a, yol


def iste(yol, govde=None):
    r = urllib.request.Request(f'http://127.0.0.1:{KAPI}{yol}', None if govde is None else json.dumps(govde).encode(), {'Content-Type': 'application/json'})
    with urllib.request.urlopen(r, timeout=240) as c:   # eşik kaydı bütün raporları yeniler; bilgisayar meşgulken uzar
        b = c.read()
        return json.loads(b) if 'json' in c.headers.get('Content-Type', '') else b


def bekle(kosul, sure=60, ne=''):
    son = time.time() + sure
    while time.time() < son:
        x = kosul()
        if x:
            return x
        time.sleep(.3)
    raise AssertionError(f'{ne}: {sure} sn içinde olmadı')


SECIM_JS = r"""(async()=>{for(let i=0;i<60&&!document.querySelector('.tree .pn');i++)await new Promise(r=>setTimeout(r,500));
const T=document.querySelector('.tree'),P=[...T.querySelectorAll('.pn input')],K=[...T.querySelectorAll('summary input')],out=[];
const temiz=()=>{T.querySelectorAll('input').forEach(c=>{c.checked=false;c.indeterminate=false});agacAra('')},tikla=c=>{c.checked=!c.checked;tik(c)};
const kay=ad=>out.push([ad,P.filter(c=>c.checked).flatMap(c=>c.dataset.y.split('|')),secili()]);
for(const c of K){const ad=c.closest('summary').innerText.trim();temiz();tikla(c);kay('kutu '+ad);const L=[...c.closest('details').querySelectorAll('.pn input')];tikla(L[0]);kay('biri eksik '+ad);temiz();L.forEach(tikla);kay('tek tek '+ad)}
for(const a of [...K,...P])for(const b of P){if(a===b)continue;temiz();tikla(a);tikla(b);kay('ikili')}
for(const c of P){temiz();const q=c.closest('.pn').innerText.trim().split(' ')[0];agacAra(q);const k=K.find(x=>!x.closest('details').hidden);tikla(k);kay('arama '+q)}
for(const d of ['Raporlanmadı','Hızlı taramada']){temiz();hizliSec(d);kay('hızlı seç '+d)}
return out})()"""


def main():
    tam = '--tam' in sys.argv; A = [x for x in sys.argv[1:] if not x.startswith('--')]
    yalniz = [s for x in sys.argv if x.startswith('--yalniz=') for s in x[9:].split(',')]
    arsiv = pathlib.Path(A[0] if A else KOK.parent / '2026 KAYITLARI').resolve()
    t = pathlib.Path(tempfile.mkdtemp(prefix='uctan_uca_')).resolve()  # kullanıcı adında nokta varsa TEMP kısa adla gelir (UFUK~1.OZK), program uzun adı kullanır
    hata = []; p = None
    gunluk = open(t / 'sunucu.txt', 'wb')
    try:
        k, a, Y = hazirla(t, arsiv); R = a / 'RAPORLAR'
        if tam:
            sys.path.insert(0, str(KOK)); from rapor_index import MODEL_DOSYALARI
            for m in MODEL_DOSYALARI:
                (k / m).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(KOK / m, k / m)
        p = subprocess.Popen([sys.executable, '-X', 'utf8', str(k / 'arayuz.py'), '--port', str(KAPI), '--tarayici-acma'], cwd=k, stdout=gunluk, stderr=gunluk)

        def acik():
            try:
                return iste('/api/durum')['durum']
            except (OSError, KeyError):
                return None

        def dene(ad, f):
            t0 = time.time()
            try:
                s = f(); print(f'TAMAM  {ad} ({time.time() - t0:.1f} sn){" · " + str(s) if s else ""}', flush=True)
            except Exception as e:  # noqa: BLE001
                hata.append(ad); print(f'HATA   {ad}: {type(e).__name__}: {str(e)[:300]}', flush=True)

        def is_bitsin(jid):
            j = bekle(lambda: next((j for j in iste('/api/isler') if j['id'] == jid and j['durum'] not in ('calisiyor', 'kopyalaniyor', 'duraklatiliyor')), None), 300, 'iş')
            return j

        def uret(**g):
            r = iste('/api/uret', {'yollar': Y[:2], 'kapsam': 'Deneme', 'hizli': True, 'pdf': True, 'excel': True, **g}); assert not r.get('hata'), r
            return r

        def tek_rapor():
            j = is_bitsin(uret()['is']); assert j['durum'] in ('bitti', 'guncel'), j
            q = urllib.parse.quote(j['rapor'])
            assert iste(f'/rapor/{q}/rapor.pdf')[:4] == b'%PDF' and iste(f'/rapor/{q}/rapor.xlsx')[:2] == b'PK' 
            ic = lambda t: sorted(x.rsplit('.', 1)[1] for x in zipfile.ZipFile(io.BytesIO(iste(f'/zip/{q}?tur={t}'))).namelist())
            assert (ic('pdf'), ic('pdf,xlsx'), ic('')) == (['pdf'], ['pdf', 'xlsx'], ['pdf', 'xlsx']) and j['zip'] == 'pdf,xlsx', (ic('pdf'), j.get('zip'))
            assert any(x.get('ad') == j['rapor'] for x in iste('/api/raporlar')), 'Raporlar listesinde yok'
            return j['rapor']

        def guncel_rapor():
            r = uret(); assert r.get('hazir') or is_bitsin(r['is'])['durum'] == 'guncel', r

        def durdur_devam():
            jid = uret(yollar=Y, kapsam='Durdur', zorla=True)['is']; iste('/api/is/duraklat', {'is': jid}); d = is_bitsin(jid)['durum']
            if d == 'duraklatildi':
                assert iste('/api/is/devam', {'is': jid}).get('ok'); d2 = is_bitsin(jid)['durum']; assert d2 in ('bitti', 'guncel'), d2; return 'duraklatıldı, sürdü, bitti'
            assert d == 'bitti', d; return 'duraklatmadan önce bitti'

        def iptal():
            jid = uret(yollar=Y, kapsam='Iptal', zorla=True)['is']; time.sleep(.5); iste('/api/is/iptal', {'is': jid}); d = is_bitsin(jid)['durum']
            assert d in ('iptal', 'bitti'), d; return d

        def bolunmus():
            r = uret(yollar=Y, kapsam='Bolunmus', bol=True); j = is_bitsin(r['is']); assert j['durum'] == 'bitti', j

        def toplu():
            r = iste('/api/toplu/baslat', {'mod': 'hizli', 'kapsam': []}); assert not r.get('hata'), r
            bekle(lambda: list((R / 'Hızlı tarama').rglob('*.pdf')) and not any(m.get('calisiyor') for m in iste('/api/toplu')['modlar']), 300, 'arşiv raporu')
            n = len(list((R / 'Hızlı tarama').rglob('*.pdf'))); e = bekle(lambda: (x := iste('/api/toplu/eksik?mod=hizli')).get('birimler') == [] and x, 30, 'güncel görünme')
            assert n >= 2 and not e['birimler'], (n, e); return f'{n} PDF, hepsi güncel'

        def toplu_durdur():
            r = iste('/api/toplu/baslat', {'mod': 'hizli', 'kapsam': [], 'zorla': True}); assert not r.get('hata'), r
            time.sleep(1); iste('/api/toplu/iptal', {'mod': 'hizli'})
            bekle(lambda: not any(m.get('calisiyor') for m in iste('/api/toplu')['modlar']), 60, 'iptal'); assert 'isler' in iste('/api/isyon')

        def toparla():
            assert 'yeniden' in iste('/api/toplu/toparla', {'mod': 'hizli', 'plan': True}); r = iste('/api/toplu/toparla', {'mod': 'hizli'}); assert not r.get('hata'), r
            bekle(lambda: not any(m.get('calisiyor') for m in iste('/api/toplu')['modlar']), 60, 'toparla')

        def klasorle():
            d = t / 'daginik' / 'alt'; h = t / 'duzenli'; d.mkdir(parents=True); h.mkdir()
            F = list(a.rglob('*.IS2'))
            for i, f in enumerate(F):
                shutil.copy2(f, d.parent / f'{i}.IS2' if i % 2 else d / f.name)
            def kl(islem, **g):
                r = iste('/api/klasorle', {'islem': islem, **g}); assert not r.get('hata'), (islem, r); return r
            kl('cikar'); kl('klasor', yol=str(d.parent)); kl('alt', alt=True); kl('hedef', yol=str(h)); kl('onizle')
            P = bekle(lambda: (x := iste('/api/klasorle'))['asama'] == 'hazir' and x, 40, 'önizleme'); n = P['say']['kopya']; assert n, P['say']
            kl('kopyala'); bekle(lambda: iste('/api/klasorle')['asama'] == 'bitti', 40, 'kopyalama')
            yer = {f.parent.name for f in h.rglob('*.IS2')}; assert len(list(d.parent.rglob('*.IS2'))) == len(F), 'kaynak değişti'
            assert len(list(h.rglob('*.IS2'))) == n, (n, yer); assert {Y[0].split('/')[-1], Y[1].split('/')[-1]} <= yer, yer; return f'{len(F)} dosyadan {n} çekim (aynı içerik bir kez) → {sorted(yer)}'

        def esik_rapor():   # eşik kaydı rapora dokunmaz; istenince tek raporu kendi seçimleriyle yeniler; klasör değiştiyse ya da kopya silindiyse de çekim kaybetmez
            g = dict(yollar=[Y[2]], kapsam='Esik', excel=False); j = is_bitsin(uret(**g)['is']); d = k / 'ciktilar' / j['rapor']; oku = lambda: json.loads((d / 'rapor.json').read_text('utf-8'))
            guncel = lambda: (r := uret(**g)).get('hazir') or is_bitsin(r['is'])['durum'] == 'guncel'
            def esik(v, yenile=True):
                E = iste('/api/esik'); E.pop('_tr'); E['siniflar']['_genel']['mutlak'] = [v, v + 10, v + 20]; r = iste('/api/esik', {**E, '_kendi': True}); assert not r.get('hata'), r; return iste('/api/esik/yenile', {})['mesaj'] if yenile else r['mesaj']
            once = oku(); esik(47, False); assert oku() == once and iste('/api/esik/tablolar')['bekleyen']['rapor'], 'eşik kaydı rapora dokundu'; iste('/api/esik/yenile', {}); s = oku(); assert s['meta']['imza'] != once['meta']['imza'], 'rapor yenilenmedi'
            assert s['meta']['model_anahtari'] == 'hizli' and all(x['align'] == 'atlandi' for x in s['shots']) and not list(d.glob('*.xlsx')) and list(d.glob('*.pdf')), 'seçimler korunmadı'
            assert s['meta']['dosya_adi'] == once['meta']['dosya_adi'] and guncel(), 'yenilenen rapor güncel değil'
            f = a / Y[2] / 'IR_ESIK.IS2'; shutil.copy2(next(next(arsiv.glob('05-*')).rglob('*.IS2')), f)   # analizi olmayan çekim
            try:
                m = esik(48); y = oku(); assert 'içindeki çekimlerle yenilendi' in m and not y['meta']['imza'] and len(y['shots']) == len(s['shots']), m
                assert not guncel() and len(oku()['shots']) == len(s['shots']) + 1, 'yeni çekim rapora girmedi'
                shutil.move(f, t / f.name); n = len(oku()['shots'])   # rapordaki çekim taşındı
                m = esik(49); y = oku(); assert 'içindeki çekimlerle yenilendi' in m and not y['meta']['imza'] and len(y['shots']) == n, m
                shutil.move(t / f.name, f); sys.path.insert(0, str(KOK)); import toplu_rapor; from unittest import mock   # ağdaki arşiv: rapor sonradan silinen yerel kopyadan üretilmiş
                with mock.patch.object(toplu_rapor, 'OUT', k / 'ciktilar'):
                    ayna = str(toplu_rapor.ayna_yolu(a))
                y['meta'].update(kok=ayna, kaynak_yollar=[str(pathlib.Path(ayna) / Y[2])]); (d / 'rapor.json').write_text(json.dumps(y), 'utf-8')
                m = esik(50); y = oku(); assert y['meta']['imza'] and y['meta']['kok'] == str(a.resolve()) and len(y['shots']) == n and guncel(), m
            finally:
                f.unlink()
            iste('/api/esik/tablo', {'islem': 'uygula', 'ad': 'Program varsayılanı'})

        def esikler():
            E = iste('/api/esik'); E.pop('_tr'); E['siniflar']['fan']['mutlak'] = [41, 51, 61]
            r = iste('/api/esik', {**E, '_kendi': True}); assert not r.get('hata'), r; assert iste('/api/esik/ortak')['kendi'] and not (R / '_sistem' / 'esikler.json').exists()
            r = iste('/api/esik/esitle', {'yon': 'gonder', 'imza': ''}); assert not r.get('hata'), r; assert iste('/api/esik/ortak')['durum'] == 'esit'
            r = iste('/api/esik/tablo', {'islem': 'uygula', 'ad': 'Program varsayılanı'}); assert not r.get('hata'), r; assert iste('/api/esik')['siniflar']['fan']['mutlak'] != [41, 51, 61]

        def esik_isci():   # kalıcı işçi (arşiv raporu) açıkken eşik değişirse sonraki rapor yeni eşikle çıkar ve imzası onunla aynıdır
            f = k / 'config' / 'esik_kullanici.json'; eski = f.read_bytes() if f.exists() else None
            E = iste('/api/esik'); E.pop('_tr'); q = subprocess.Popen([sys.executable, '-X', 'utf8', str(k / 'fluke_rapor.py'), '--isci-modu'], cwd=k, text=True,
                                                                     encoding='utf-8', stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            try:
                acil = []
                for i, s in enumerate(([900, 901, 902], [5, 6, 7])):
                    for x in E['siniflar'].values():
                        x['mutlak'] = s
                    f.write_text(json.dumps({a: b for a, b in E.items() if not a.startswith('_')}, ensure_ascii=False), encoding='utf-8')
                    d = t / 'isci' / str(i); d.mkdir(parents=True)
                    q.stdin.write(json.dumps({'argv': [str(a / Y[0]), '--cikti', str(d), '--kok', str(a), '--hizli', '--isci', '1', '--pdfsiz'], 'log': str(d / 'g.log')}) + '\n'); q.stdin.flush()
                    while not (z := q.stdout.readline()).startswith('SONUC'):
                        assert z, 'işçi kapandı'
                    assert z.split()[1] == '0', (d / 'g.log').read_text('utf-8')[-400:]
                    acil.append(sum(g['sev'] == 'Acil' for s_ in json.loads((d / 'rapor.json').read_text('utf-8'))['shots'] for g in s_['findings']))
                assert acil[0] == 0 and acil[1] > 0, acil; return f'Acil {acil[0]} → {acil[1]}'
            finally:
                q.kill(); q.wait(10)
                f.unlink(missing_ok=True) if eski is None else f.write_bytes(eski)

        def notlar():
            import hashlib   # çekim listesi yalnız tam taramayla dolar; burada hızlı tarama var
            sha = hashlib.sha256(next(a.rglob('*.IS2')).read_bytes()).hexdigest(); n0 = len(iste('/api/notlar')); iste('/api/not', {'sha': sha, 'etiket': 'Diğer', 'metin': 'deneme'})
            N = iste('/api/notlar'); assert len(N) == n0 + 1; iste('/api/not', {'id': N[0]['id'], 'durum': 'çözüldü'})

        def yeni_cekim():
            eski = list((a / Y[0]).glob('*.IS2')); shutil.copy2(next(f for f in (arsiv / Y[0]).glob('*.IS2') if f.name not in {e.name for e in eski}) if len(list((arsiv / Y[0]).glob('*.IS2'))) > 2
                                                               else next((arsiv / Y[1]).glob('*.IS2')), a / Y[0] / 'IR_YENI.IS2')
            iste('/api/yenile', {}); e = bekle(lambda: (x := iste('/api/toplu/eksik?mod=hizli')).get('birimler') and x, 30, 'yeni çekimin görülmesi'); assert len(e['birimler']) == 1, e

        def secim():
            """Rapor üret ağacı: işaretlenen panoların çekimleri = sunucuya giden yolların kapsadığı çekimler. (28.12.2026: fabrikanın doğrudan
            altındaki panoların kutusu bütün fabrikayı seçiyordu.) Gerçek sayfada; bütün kutular, panolar, ikili seçimler, arama, hızlı seçim."""
            g = pathlib.PurePosixPath(Y[0]).parts[0]   # fabrikanın doğrudan altında, alanı olmayan iki pano
            for n, y in enumerate(Y[:2]):
                shutil.copytree(a / y, a / g / f'Ü2-9900{n}')
            iste('/api/yenile', {}); bekle(lambda: iste('/api/yenile', {}) and sum('Ü2-9900' in y for d in iste('/api/durum')['durum'] for y in d['yollar']) == 2, 90, 'yeni panolar')
            sys.path.insert(0, str(KOK)); import edge_pdf
            E = edge_pdf.Edge()
            try:
                h = E._cagir('Target.createTarget', {'url': 'about:blank'})['targetId']; s = E._cagir('Target.attachToTarget', {'targetId': h, 'flatten': True})['sessionId']
                E._cagir('Page.navigate', {'url': f'http://127.0.0.1:{KAPI}/#uret'}, s)
                bekle(lambda: E._cagir('Runtime.evaluate', {'expression': "!!document.querySelector('.tree .pn')"}, s)['result'].get('value'), 60, 'ağaç')
                r = E._cagir('Runtime.evaluate', {'expression': SECIM_JS, 'awaitPromise': True, 'returnByValue': True}, s)['result']; L = r.get('value'); assert L, r
            finally:
                E.kapat()
            alt = lambda Q: {f for y in Q for f in (a / y).rglob('*.IS2')}  # noqa: E731
            kotu = [(ad, len(alt(p)), len(alt(y))) for ad, p, y in L if alt(p) != alt(y)]; assert not kotu, kotu[:5]
            return f'{len(L)} seçim'

        def pano_imlec():
            """Pano sayfası: imleç bir cihazın üstündeyken o derece ve cihaz yazar, yalnız o çekimin satırı vurgulanır; okunan derece dosyadakiyle aynıdır."""
            for d in iste('/api/durum')['durum']:
                X = iste(f"/api/pano?grup={urllib.parse.quote(d['grup'])}&kod={urllib.parse.quote(d['kod'])}")
                aday = [(i, f['no'], c) for i, c in enumerate(X['cekimler']) for f in c.get('findings') or [] if f.get('no') and 'ir' in c['dets'][f['no'] - 1]]
                if aday:
                    break
            else:
                raise AssertionError('cihaz bulgusu olan analizli çekim yok')
            t0 = time.time(); i, no, c = aday[0]; q = c['dets'][no - 1]['ir']; g = iste('/api/tgrid?sha=' + c['sha']); x, y = (q[0] + q[2]) / 2, (q[1] + q[3]) / 2
            import base64, struct  # noqa: E401
            T = base64.b64decode(g['d']); beklenen = struct.unpack_from('<h', T, 2 * (int(y / 576 * g['h']) * g['w'] + int(x / 768 * g['w'])))[0] / 10
            sys.path.insert(0, str(KOK)); import edge_pdf
            E = edge_pdf.Edge(); js = lambda k: E._cagir('Runtime.evaluate', {'expression': k, 'returnByValue': True, 'awaitPromise': True}, s)['result'].get('value')  # noqa: E731
            try:
                h = E._cagir('Target.createTarget', {'url': 'about:blank'})['targetId']; s = E._cagir('Target.attachToTarget', {'targetId': h, 'flatten': True})['sessionId']
                E._cagir('Emulation.setDeviceMetricsOverride', {'width': 1200, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False}, s)
                E._cagir('Page.navigate', {'url': f"http://127.0.0.1:{KAPI}/#pano/{urllib.parse.quote(d['grup'])}/{urllib.parse.quote(d['kod'])}"}, s)
                bekle(lambda: js(f"!!document.querySelector('#pk{i} .fig[data-t=t] img')?.naturalWidth || (document.querySelector('#pk{i}')?.scrollIntoView(),false)"), 60, 'pano görseli')
                js(f"document.querySelector('#pk{i} .imgs').scrollIntoView({{block:'center'}})"); time.sleep(.5)
                l, u, w, b = js(f"(()=>{{const r=document.querySelector('#pk{i} .fig[data-t=t]').getBoundingClientRect();return [r.left,r.top,r.width,r.height]}})()"); o = min(w / 848, b / 576)
                git = lambda a: E._cagir('Input.dispatchMouseEvent', {'type': 'mouseMoved', 'x': l + (w - 848 * o) / 2 + x * o + a, 'y': u + (b - 576 * o) / 2 + y * o}, s)  # noqa: E731
                yaz = lambda: git(1) and None or git(0) and None or js(f"document.querySelector('#pk{i} .fig[data-t=t] .rd').textContent")  # noqa: E731
                t1 = time.time(); m = bekle(lambda: (t := yaz()) and ' °C (' in t and t, 20, 'canlı derece')
                assert abs(float(m.split(' ')[0]) - beklenen) <= 1.5 and '#' in m, (m, beklenen)
                assert js(f"document.querySelectorAll('#pk{i} tr.hl').length") == 1 and js(f"[...document.querySelectorAll('.hl')].every(e=>e.closest('#pk{i}'))"), 'vurgu'
            finally:
                E.kapat()
            return f'{m} (sayfa {t1 - t0:.0f} sn, derece {time.time() - t1:.0f} sn)'

        def tam_tarama():
            r = iste('/api/toplu/baslat', {'mod': 'tam', 'kapsam': []}); assert not r.get('hata'), r
            bekle(lambda: list((R / 'Tam tarama').rglob('*.pdf')) and not any(m.get('calisiyor') for m in iste('/api/toplu')['modlar']), 160, 'tam tarama')
            C = iste('/api/cekimler'); assert C, 'çekim listesi boş'; ayni = 0; farkli = []
            sys.path.insert(0, str(KOK)); import rapor_index as ri
            for c in C:
                x = next((k / 'ciktilar').rglob(c['sha'] + '/analiz.json')); z = ri.cache_dir(c['sha']) / 'analiz.json'
                if z.exists() and json.loads(z.read_bytes()).get('surum') == ri.ANALIZ_SURUM:   # eski sürümün analizi farklı olabilir
                    ayni += x.read_bytes() == z.read_bytes(); farkli += [c['sha'][:8]] if x.read_bytes() != z.read_bytes() else []
            assert not farkli, (ayni, farkli); assert iste('/api/incele?sha=' + C[0]['sha'])
            bekle(lambda: (x := iste('/api/toplu/eksik?mod=tam')).get('birimler') == [] and not x.get('hesaplaniyor'), 30, 'güncel görünme')
            return f"{len(C)} çekim, {len(list((R / 'Tam tarama').rglob('*.pdf')))} PDF; {f'{ayni} analiz öncekiyle birebir aynı' if ayni else 'karşılaştırılacak eski analiz yok'}"

        bekle(acik, 60, 'açılış')
        for ad, f in (('Tam tarama', tam_tarama), ('Pano sayfasında imleç ayrıntısı', pano_imlec)) if tam else (('Tek rapor: PDF, Excel, zip', tek_rapor), ('Güncel rapor yeniden üretilmez', guncel_rapor), ('Duraklat ve devam', durdur_devam), ('İptal', iptal),
                      ('Klasör başına ayrı rapor', bolunmus), ('Eşik değişince tek rapor', esik_rapor), ('Arşiv raporu (hızlı)', toplu), ('Yeni çekim gelince yalnız o klasör eskir', yeni_cekim),
                      ('Arşiv raporunu iptal, İş yönetimi', toplu_durdur), ('Toparla', toparla),
                      ('Eşikler', esikler), ('İşçi açıkken eşik değişmesi', esik_isci), ('Notlar', notlar), ('IS2 klasörle: önizle, kopyala', klasorle),
                      ('Rapor seçimi ağacı', secim), ('Klasör denemesi', lambda: str(iste('/api/klasor-deneme', {}))[:120]), ('Önbelleği sil', lambda: str(iste('/api/onbellek-sil', {}))[:120])):
            if not yalniz or any(s in ad for s in yalniz):
                dene(ad, f)
    finally:
        if p:
            import psutil
            try:
                q = psutil.Process(p.pid)
                for x in [*q.children(recursive=True), q]:
                    x.kill()
            except psutil.Error:
                pass
            p.wait(10)
        gunluk.close(); y = [x for x in (t / 'sunucu.txt').read_text('utf-8', 'replace').splitlines() if 'Error' in x or 'Traceback' in x]
        L = t / 'program' / 'ciktilar' / '_yavas_istekler.log'; y += [x for x in (L.read_text('utf-8', 'replace').splitlines() if L.exists() else []) if ' HATA ' in x]
        if y:
            hata.append('günlük'); print('GÜNLÜKTE HATA:', *y[:8], sep='\n  ')
        if os.environ.get('SAKLA'):
            print('saklandı:', t)
        else:
            shutil.rmtree(t, ignore_errors=True)
    print('SONUÇ:', 'hepsi tamam' if not hata else f'{len(hata)} sorun: {hata}'); return bool(hata)


if __name__ == '__main__':
    sys.exit(main())
