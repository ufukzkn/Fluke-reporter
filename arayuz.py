"""Fluke Reporter — yerel arayüz (prototip, 05.12.2026).

Tarayıcıda çalışan küçük yerel uygulama (yalnız bu bilgisayar, 127.0.0.1); ek kütüphane gerekmez.
Veri kaynağı rapor_index (SQLite + analiz önbelleği): her çekim bir kez analiz edilir, raporlar/arama/inceleme indeksten gelir.
Sekmeler:
  Durum      — Excel pano listeleri ↔ arşiv ↔ raporlar: raporlandı / kısmen / raporlanmadı / hiç ölçülmedi.
  Arama      — eleman ölçümleri ve bulgular (fabrika, alan, eleman türü, kritiklik, sıcaklık); sonuçlardan birleşik rapor.
  İnceleme   — çekim bazlı hata ayıklama: tüm tespitler + güven, tepe noktaları, kamera ekranı, hizalama bindirmesi,
               ölçütler; sorun işaretleme (not) ve not kuyruğu.
  Rapor üret — fabrika/alan/pano çoklu seçim → tek PDF + Excel (önbellekteki çekimler saniyeler içinde).
  Raporlar   — üretilmiş raporlar; PDF, Excel, HTML, paylaşım paketi (zip).
  Eşikler    — cihaz bazlı eşik tablosu; kaydedince tüm raporlar yeniden sınıflanır (IS2 okunmaz).
Kullanım: Arayuz.cmd  ya da  .venv-ml/Scripts/python.exe -X utf8 arayuz.py [--arsiv "<2026 KAYITLARI>"] [--port 8770]
"""
from __future__ import annotations

import argparse
import io
import json
import pathlib
import subprocess
import sys
import threading
import time
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import termal_pilot as tp  # noqa: E402
from rapor_index import Index, OUT, cache_dir, guncel_mi, konum_adi, klasor_sec, rapor_dosya  # noqa: E402
from urllib.parse import quote  # noqa: E402

ESIK_F = ROOT / 'config' / 'esik_tablosu.json'
PY = sys.executable
SEVQ = "CASE sev WHEN 'Acil' THEN 0 WHEN 'Öncelikli' THEN 1 WHEN 'İzle' THEN 2 ELSE 3 END"
ETIKETLER = ['Hizalama yanlış', 'Eksik eleman (model görmedi)', 'Yanlış eleman / sınıf', 'Sıcaklık şüpheli', 'Yanlış alarm', 'Kaçırılan sıcak nokta', 'Diğer']


class _Bitti:
    """Rapor zaten günceldi: süreç başlatılmadı, iş bitmiş sayılır."""
    def poll(self):
        return 0


class State:
    def __init__(self, arsiv):
        self.root = arsiv; self.jobs = {}; self.idx = Index(); self.lock = threading.Lock(); self.refresh()

    def refresh(self):
        diag = []
        books = tp.load_catalogues(self.root, diag)
        strata, _ = tp.inventory(self.root, diag, OUT)
        sha_of = {r['yol']: r['sha'] for r in self.idx.q('SELECT yol, sha FROM dosya')}
        rep = {}
        for r in self.idx.q('SELECT sha, rapor FROM rapor_oge'):
            rep.setdefault(r['sha'], set()).add(r['rapor'])
        panels = {}
        for (g, sec), folders in strata.items():
            for folder, caps in folders.items():
                code = tp.short_code(folder.name, g) or folder.name
                rel = folder.relative_to(self.root).parts
                names = sorted(books.get(tp.CATALOGUES[g], {}).get(tp.token(code), ()))
                p = panels.setdefault((g, tp.token(code)), {'grup': tp.GROUPS[g], 'alan': sec, 'kod': code, 'ad': names[0] if len(names) == 1 else '',
                                                            'yollar': [], 'kaynak': [], 'alan_yol': '/'.join(rel[:2]) if len(rel) >= 3 else rel[0],
                                                            'grup_yol': rel[0]})
                p['yollar'].append('/'.join(rel)); p['kaynak'] += [c.path.relative_to(self.root).as_posix() for c in caps]
        for g, cat in tp.CATALOGUES.items():   # listede olup hiç ölçülmemiş panolar
            for tok, names in books.get(cat, {}).items():
                if (g, tok) not in panels:
                    panels[(g, tok)] = {'grup': tp.GROUPS[g], 'alan': '—', 'kod': tok, 'ad': sorted(names)[0], 'yollar': [], 'kaynak': [],
                                        'alan_yol': '', 'grup_yol': ''}
        out = []; self.kaynak = {}
        for p in panels.values():
            self.kaynak[(p['grup'], p['kod'])] = p['kaynak']
            n = len(p['kaynak']); rs = [rep.get(sha_of.get(k), set()) for k in p['kaynak']]; r = sum(1 for x in rs if x)
            p.update(cekim=n, raporlu=r, raporlar=sorted(set().union(*rs)) if rs else [],
                     durum='Ölçülmedi' if n == 0 else 'Raporlandı' if r == n else 'Kısmen' if r else 'Raporlanmadı')
            out.append({k: v for k, v in p.items() if k != 'kaynak'})
        self.status = sorted(out, key=lambda p: (p['grup'], p['alan'], p['kod'])); self.t = time.strftime('%d.%m.%Y %H:%M:%S')

    # -- sorgular
    def ara(self, a):
        w, v = ['1=1'], []
        for k, col in (('grup', 'd.grup'), ('alan', 'd.alan'), ('eleman', 'o.eleman')):
            if a.get(k):
                w.append(f'{col}=?'); v.append(a[k])
        if a.get('nokta') == '1':
            w.append("o.tur='_nokta'")
        s = a.get('sev', '')
        if s == 'b':
            w.append("o.sev!='Normal'")
        elif s in ('Acil', 'Öncelikli'):
            w.append(f"({SEVQ.replace('sev', 'o.sev')}) <= ?"); v.append(0 if s == 'Acil' else 1)
        elif s == 'Normal':
            w.append("o.sev='Normal'")
        if a.get('tmin'):
            w.append('o.tmax>=?'); v.append(float(a['tmin']))
        if a.get('q'):
            w.append("(d.pano LIKE ? OR d.ad LIKE ? OR o.aciklama LIKE ? OR d.yol LIKE ?)"); v += [f"%{a['q']}%"] * 4
        sql = (f"SELECT o.*, d.yol, d.grup, d.alan, d.pano, d.ad, substr(d.tarih,1,10) tarih FROM olcum o "
               f"JOIN dosya d ON d.yol=(SELECT MIN(yol) FROM dosya WHERE sha=o.sha) WHERE {' AND '.join(w)} "
               f"ORDER BY {SEVQ.replace('sev', 'o.sev')}, o.tmax DESC LIMIT 3000")
        return self.idx.q(sql, v)

    def cekimler(self, a):
        w, v = ['1=1'], []
        if a.get('hiza'):
            w.append('a.hiza=?'); v.append(a['hiza'])
        if a.get('supheli') == '1':
            w.append('a.supheli=1')
        if a.get('not') == '1':
            w.append("EXISTS(SELECT 1 FROM notlar n WHERE n.sha=a.sha AND n.durum='açık')")
        if a.get('uyari'):
            w.append('a.notlar LIKE ?'); v.append(f"%{a['uyari']}%")
        if a.get('q'):
            w.append('(d.pano LIKE ? OR d.ad LIKE ? OR d.yol LIKE ?)'); v += [f"%{a['q']}%"] * 3
        sql = (f"SELECT a.*, d.yol, d.grup, d.alan, d.pano, d.ad, substr(d.tarih,1,10) tarih, "
               f"(SELECT MIN({SEVQ}) FROM olcum o WHERE o.sha=a.sha) en, "
               f"(SELECT COUNT(*) FROM notlar n WHERE n.sha=a.sha AND n.durum='açık') notsay "
               f"FROM analiz a JOIN dosya d ON d.yol=(SELECT MIN(yol) FROM dosya WHERE sha=a.sha) WHERE {' AND '.join(w)} "
               f"ORDER BY notsay DESC, en, d.yol LIMIT 3000")
        return self.idx.q(sql, v)

    def incele(self, sha):
        fr = _fr()
        an = self.idx.load_analysis(sha)
        if not an:
            return None
        fr.classify(an)
        d = self.idx.q('SELECT * FROM dosya WHERE sha=? ORDER BY yol', (sha,))
        return {'an': an, 'dosya': d, 'notlar': self.idx.q('SELECT * FROM notlar WHERE sha=? ORDER BY id DESC', (sha,)),
                'raporlar': [r['rapor'] for r in self.idx.q('SELECT DISTINCT rapor FROM rapor_oge WHERE sha=?', (sha,))],
                'etiketler': ETIKETLER, 'kamera_doymus': fr.kamera_doymus(an, sha)}

    def pano(self, grup, kod):
        """Rapor üretmeden pano görünümü: panonun çekimleri, güncel eşiklerle bulgular (analiz önbellekten)."""
        info = next((p for p in self.status if p['grup'] == grup and p['kod'] == kod), None)
        if not info:
            return None
        fr = _fr(); shots, seen = [], set()
        for yol in self.kaynak.get((grup, kod), []):
            d = self.idx.q('SELECT * FROM dosya WHERE yol=?', (yol,))
            sha = d[0]['sha'] if d else None
            if sha and sha in seen:
                continue
            seen.add(sha)
            an = self.idx.load_analysis(sha) if sha else None
            rec = {'yol': yol, 'dosya': pathlib.Path(yol).name, 'sha': sha, 'tarih': (d[0]['tarih'] or '')[:16] if d else '', 'analiz': bool(an)}
            if an:
                fr.classify(an)
                rec.update(align=an['align'], amb=an['amb'], tmax=an['tmax'], findings=an['findings'],
                           notes=an['notes'], ekran=fr.ekran_mi(an, sha))
            shots.append(rec)
        shots.sort(key=lambda r: (min((fr.SEV_ORDER[f['sev']] for f in r.get('findings', [])), default=3), r['dosya']))
        return {'pano': info, 'cekimler': shots, 'aksiyon': fr.AKSIYON}

    def rimg(self, sha, t):
        """Rapor görseli (sade, güncel eşiklerle)."""
        fr = _fr(); an = self.idx.load_analysis(sha)
        if not an:
            return None
        fr.classify(an); v, th, _ = fr.draw_images(an, sha)
        b = io.BytesIO(); (v if t == 'v' else th).save(b, 'JPEG', quality=80); return b.getvalue()

    def dimg(self, sha, t):
        fr = _fr()
        an = self.idx.load_analysis(sha); d = self.idx.q('SELECT yol FROM dosya WHERE sha=? LIMIT 1', (sha,))
        if not an:
            return None
        fr.classify(an)
        ims = fr.debug_images(an, sha, (self.root / d[0]['yol']) if d and t == 'o' else None)
        im = ims.get(t)
        if im is None:
            return None
        b = io.BytesIO(); im.save(b, 'JPEG', quality=85); return b.getvalue()

    # -- işler
    def start(self, yollar, kapsam, ensemble, zorla=False):
        for y in yollar:
            if not (self.root / y).resolve().is_relative_to(self.root.resolve()) or not (self.root / y).exists():
                raise ValueError('geçersiz yol: ' + y)
        # klasör adı konumdan: seçilen yolların kapsadığı panolar (grup, alan, kod)
        kon = {(p['grup'], p['alan'], p['kod']) for p in self.status for py in p['yollar'] for y in yollar
               if py == y or py.startswith(y.rstrip('/') + '/') or y.startswith(py + '/')}
        abs_y = [str((self.root / y).resolve()) for y in yollar]
        out = klasor_sec(konum_adi(kon) if kon else 'Seçim', abs_y); name = out.name
        jid = str(int(time.time() * 1000))
        mkey = 'A_v12+A_v13L+A_v15' if ensemble else 'A_v12'
        if not zorla and guncel_mi(out, abs_y, mkey):
            self.jobs[jid] = {'proc': _Bitti(), 'log': out / '_yok', 'rapor': name, 'kapsam': kapsam or ', '.join(yollar[:3]),
                              'basla': time.strftime('%H:%M'), 'hazir': True, 'yenilendi': True}
            return jid
        out.mkdir(parents=True, exist_ok=True)
        (out / 'kaynaklar.txt').write_text('\n'.join(yollar), encoding='utf-8')
        log = out / 'uretim.log'
        cmd = [PY, '-X', 'utf8', str(ROOT / 'fluke_rapor.py'), '--liste', str(out / 'kaynaklar.txt'), '--cikti', str(out),
               '--kapsam', kapsam or (yollar[0] if len(yollar) == 1 else f'{len(yollar)} seçim')] + (['--ensemble'] if ensemble else [])             + (['--zorla'] if zorla else [])
        proc = subprocess.Popen(cmd, stdout=open(log, 'w', encoding='utf-8'), stderr=subprocess.STDOUT, cwd=self.root)
        self.jobs[jid] = {'proc': proc, 'log': log, 'rapor': name, 'kapsam': kapsam or ', '.join(yollar[:3]), 'basla': time.strftime('%H:%M')}
        return jid

    def job(self, jid):
        j = self.jobs[jid]; lines = j['log'].read_text(encoding='utf-8', errors='replace').splitlines() if j['log'].exists() else []
        prog = [l for l in lines if l.split(' ')[0].replace('/', '').isdigit() and '/' in l.split(' ')[0]]
        rc = j['proc'].poll()
        if rc is not None and not j.get('yenilendi'):
            j['yenilendi'] = True; self.refresh()
        return {'rapor': j['rapor'], 'kapsam': j['kapsam'], 'basla': j['basla'], 'bitti': rc is not None, 'kod': rc,
                'ilerleme': prog[-1] if prog else '', 'son': lines[-3:], 'hazir': bool(j.get('hazir'))}

    def zip(self, rapor):
        d = (OUT / rapor).resolve()
        if not d.is_relative_to(OUT.resolve()) or not (d / 'rapor.json').exists():
            return None
        b = io.BytesIO()
        with zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED) as z:
            for ext in ('.pdf', '.xlsx', '.html'):
                f = rapor_dosya(d, ext)
                if f.exists():
                    z.write(f, f'{rapor}/{f.name}')
        return b.getvalue()


def _fr():
    """fluke_rapor modülü (ilk çağrıda yüklenir); eşik tablosu her çağrıda diskten tazelenir."""
    import fluke_rapor as fr
    fr.ESIK = json.loads(ESIK_F.read_text(encoding='utf-8'))
    return fr


def make_handler(st):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, ctype='application/json; charset=utf-8', extra=None):
            b = body if isinstance(body, bytes) else body.encode('utf-8')
            self.send_response(code); self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(b)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers(); self.wfile.write(b)

        def js(self, o):
            self.send(200, json.dumps(o, ensure_ascii=False, default=str))

        def do_GET(self):
            u = urlparse(self.path); p = unquote(u.path); a = {k: v[0] for k, v in parse_qs(u.query).items()}
            if p in ('/', '/incele'):
                return self.send(200, (ROOT / 'arayuz.html').read_text(encoding='utf-8'), 'text/html; charset=utf-8')
            if p == '/api/durum':
                return self.js({'t': st.t, 'durum': st.status})
            if p == '/api/ara':
                return self.js(st.ara(a))
            if p == '/api/secenek':
                q = st.idx.q
                return self.js({'grup': [r['grup'] for r in q('SELECT DISTINCT grup FROM dosya ORDER BY 1')],
                                'alan': [r['alan'] for r in q('SELECT DISTINCT alan FROM dosya ORDER BY 1')],
                                'eleman': [r['eleman'] for r in q("SELECT DISTINCT eleman FROM olcum WHERE tur!='_nokta' ORDER BY 1")],
                                'etiketler': ETIKETLER})
            if p == '/api/cekimler':
                return self.js(st.cekimler(a))
            if p == '/api/incele':
                r = st.incele(a.get('sha', ''))
                return self.js(r) if r else self.send(404, '{"hata":"yok"}')
            if p == '/api/pano':
                r = st.pano(a.get('grup', ''), a.get('kod', ''))
                return self.js(r) if r else self.send(404, '{"hata":"yok"}')
            if p == '/api/rimg':
                b = st.rimg(a.get('sha', ''), a.get('t', 'v'))
                return self.send(200, b, 'image/jpeg', {'Cache-Control': 'max-age=300'}) if b else self.send(404, '{"hata":"yok"}')
            if p == '/api/dimg':
                b = st.dimg(a.get('sha', ''), a.get('t', 'v'))
                return self.send(200, b, 'image/jpeg') if b else self.send(404, '{"hata":"yok"}')
            if p == '/api/notlar':
                return self.js(st.idx.q("SELECT n.*, d.pano, d.yol FROM notlar n LEFT JOIN dosya d ON d.yol=(SELECT MIN(yol) FROM dosya WHERE sha=n.sha) ORDER BY n.id DESC"))
            if p == '/api/raporlar':
                rs = st.idx.q('SELECT * FROM rapor ORDER BY olusma DESC')
                for r in rs:
                    r['pdf'] = rapor_dosya(OUT / r['ad'], '.pdf').exists()
                return self.js(rs)
            if p == '/api/isler':
                return self.js([st.job(k) for k in sorted(st.jobs, reverse=True)])
            if p == '/api/esik':
                return self.send(200, ESIK_F.read_bytes())
            if p.startswith('/zip/'):
                b = st.zip(p[5:])
                return self.send(200, b, 'application/zip', {'Content-Disposition': f"attachment; filename*=UTF-8''{quote(p[5:] + '.zip')}"}) if b else self.send(404, '{}')
            if p.startswith('/rapor/'):
                f = (OUT / p[len('/rapor/'):]).resolve()
                if f.name in ('rapor.pdf', 'rapor.xlsx', 'rapor.html'):   # kalıcı bağlantı → raporun konum adlı dosyası
                    f = rapor_dosya(f.parent, f.suffix).resolve()
                if f.is_relative_to(OUT.resolve()) and f.is_file() and f.suffix in ('.html', '.pdf', '.xlsx', '.jpg'):
                    ct = {'.html': 'text/html; charset=utf-8', '.pdf': 'application/pdf', '.jpg': 'image/jpeg',
                          '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}[f.suffix]
                    disp = 'attachment' if f.suffix == '.xlsx' else 'inline'
                    return self.send(200, f.read_bytes(), ct, {'Content-Disposition': f"{disp}; filename*=UTF-8''{quote(f.name)}"})
            self.send(404, '{"hata":"yok"}')

        def do_POST(self):
            if self.headers.get('Host', '').split(':')[0] not in ('127.0.0.1', 'localhost'):
                return self.send(403, '{"hata":"yalnız yerel"}')
            body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
            if self.path == '/api/uret':
                try:
                    jid = st.start(body['yollar'], body.get('kapsam', ''), bool(body.get('ensemble')), bool(body.get('zorla')))
                    return self.js({'is': jid, **st.job(jid)})
                except (ValueError, KeyError, IndexError) as ex:
                    return self.js({'hata': str(ex)})
            if self.path == '/api/not':
                if body.get('id'):
                    st.idx.set_note(int(body['id']), body.get('durum', 'çözüldü'))
                else:
                    st.idx.add_note(body['sha'], body.get('etiket', 'Diğer'), body.get('metin', ''))
                return self.js({'ok': True})
            if self.path == '/api/yenile':
                st.refresh(); return self.js({'ok': True, 't': st.t})
            if self.path == '/api/esik':
                ESIK_F.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding='utf-8')
                n = 0
                for r in st.idx.q('SELECT ad FROM rapor'):
                    if (OUT / r['ad'] / 'rapor.json').exists():
                        subprocess.run([PY, '-X', 'utf8', str(ROOT / 'fluke_rapor.py'), '--yeniden', str(OUT / r['ad'])], cwd=ROOT, capture_output=True)
                        n += 1
                st.refresh()
                return self.js({'mesaj': f'Kaydedildi; {n} rapor yeni eşiklerle yeniden üretildi (PDF/Excel/HTML, IS2 okunmadan).'})
            self.send(404, '{"hata":"yok"}')
    return H


EDGE = [pathlib.Path(r'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'),
        pathlib.Path(r'C:/Program Files/Microsoft/Edge/Application/msedge.exe')]


def pencere(url):
    """Uygulama penceresi: Edge 'uygulama' kipi (adres çubuğu, sekme yok; kendi görev çubuğu simgesi).
    Ayrı profil sayesinde pencere kendi sürecidir; kapanınca döner. Edge yoksa varsayılan tarayıcı."""
    edge = next((e for e in EDGE if e.exists()), None)
    if not edge:
        webbrowser.open(url); return None
    prof = OUT / '_uygulama_profil'
    return subprocess.Popen([str(edge), f'--app={url}', '--window-size=1440,920', f'--user-data-dir={prof}',
                             '--no-first-run', '--no-default-browser-check', '--disable-features=Translate'])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--arsiv', default=str(ROOT.parent / '2026 KAYITLARI')); ap.add_argument('--port', type=int, default=8770)
    ap.add_argument('--tarayici-acma', action='store_true', help='pencere açma (yalnız sunucu)')
    ap.add_argument('--tarayici', action='store_true', help='uygulama penceresi yerine varsayılan tarayıcıda aç')
    a = ap.parse_args()
    url = f'http://127.0.0.1:{a.port}/'
    try:
        srv = ThreadingHTTPServer(('127.0.0.1', a.port), None)
    except OSError:   # zaten çalışıyor: yalnız pencereyi aç
        if not a.tarayici_acma:
            (webbrowser.open(url) if a.tarayici else pencere(url))
        return
    st = State(pathlib.Path(a.arsiv).resolve())
    srv.RequestHandlerClass = make_handler(st)
    threading.Thread(target=_fr, daemon=True).start()   # analiz modülünü (torch vb.) önceden yükle: ilk pano/inceleme açılışı beklemesin
    print('Fluke Reporter arayüzü:', url, flush=True)
    if a.tarayici_acma:
        srv.serve_forever(); return
    if a.tarayici:
        webbrowser.open(url); srv.serve_forever(); return
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    w = pencere(url)
    if w is None:
        threading.Event().wait()
    w.wait()   # pencere kapanınca uygulama da kapanır
    srv.shutdown()


if __name__ == '__main__':
    main()
