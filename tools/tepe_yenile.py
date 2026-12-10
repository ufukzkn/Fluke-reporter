"""Önbellekteki analizlerin tepe noktası ↔ eleman ilişkilerini yeni kuralla yeniler (a3: 05.12.2026 sıcak bölge; a4: 10.12.2026 sıra kutuları).

Eleman tespiti ve hizalama değişmediği için yeniden yapılmaz (YOLO/hizalama çalışmaz): IS2'den yalnız sıcaklık haritası
okunur, fluke_rapor.tepeler() kayıtlı tespitler ve hizalamayla yeniden çalışır, analiz anahtarı yeni sürüme taşınır.
Kullanım: .venv-ml/Scripts/python.exe -X utf8 tools/tepe_yenile.py [--arsiv "<2026 KAYITLARI>"]
"""
import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'tools'))
import fluke_rapor as fr  # noqa: E402
import is2_temp  # noqa: E402
from rapor_index import Index  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument('--arsiv', default=str(ROOT.parent / '2026 KAYITLARI'))
arsiv = pathlib.Path(ap.parse_args().arsiv)
idx = Index(); n = degisen = atla = 0
for r in idx.q('SELECT a.sha, a.anahtar, (SELECT MIN(yol) FROM dosya d WHERE d.sha=a.sha) yol FROM analiz a'):
    an = idx.load_analysis(r['sha'])
    if an.get('surum') == fr.ANALIZ_SURUM:
        continue
    if (an.get('surum') or '') < 'a5':   # a5'te hizalama değişti: eski analiz yalnız tepe yenilemesiyle taşınamaz
        atla += 1
        continue
    T, _ = is2_temp.temperature(str(arsiv / r['yol']))
    eski = [(p['x'], p['y'], p['owner'], p['near'], p.get('sira')) for p in an['peaks']]
    if an['align'] == 'kabul' and an.get('affine'):   # a4: sıra kutularının termal karşılığı (sıcaklık ölçülmez)
        ax, bx, ay, by = an['affine']; W, H = an['W'], an['H']
        for d in an['dets']:
            d['ad'] = fr.TR.get(d['cls'], d['cls'])
            if d['cls'] in fr.NO_TEMP:
                b = d['xyxy']; q = [ax * b[0] * 1280 / W + bx, ay * b[1] * 960 / H + by, ax * b[2] * 1280 / W + bx, ay * b[3] * 960 / H + by]
                d['ir_sira'] = [int(min(max(q[0], 0), 767)), int(min(max(q[1], 0), 575)), int(min(max(q[2], 1), 768)), int(min(max(q[3], 1), 576))]
    an['peaks'] = fr._js(fr.tepeler(T, an['amb'], an['dets'], an['align'] == 'kabul'))
    an['surum'] = fr.ANALIZ_SURUM
    yeni = [(p['x'], p['y'], p['owner'], p['near'], p.get('sira')) for p in an['peaks']]
    idx.put_analysis(r['sha'], fr.ANALIZ_SURUM + '|' + r['anahtar'].split('|', 1)[1], an)
    n += 1; degisen += eski != yeni
    if eski != yeni:
        print(f"{r['yol']}: sıcak bölgeyle {sum(1 for p in an['peaks'] if p.get('bolge'))}, sıraya {sum(1 for p in an['peaks'] if p.get('sira') is not None)} nokta", flush=True)
print(f'{n} analiz yenilendi, {degisen} çekimde ilişki değişti; {atla} eski (a5 öncesi) analiz atlandı: yeniden analiz gerekir')
