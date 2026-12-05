"""Önbellekte kamera ekranı doymuş çekimleri yeniden analiz eder (05.12.2026).

Kamera Manuel aralıkta kalıp sahne aralık dışındaysa IS2'deki kamera ekranı tek renk kaydedilir; bu hem gösterimi
hem hizalamanın önizleme tanığını bozar. fluke_rapor.analyze artık bunu algılayıp ekran yerine ölçümden çizilen
termali kullanıyor; bu araç yalnız eski önbellek kayıtlarını aynı analiz anahtarıyla yeniler (diğerleri değişmez).
Kullanım: .venv-ml/Scripts/python.exe -X utf8 tools/doymus_onar.py [--arsiv "<2026 KAYITLARI>"]
"""
import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fluke_rapor as fr  # noqa: E402
from PIL import Image  # noqa: E402
from rapor_index import Index, cache_dir  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument('--arsiv', default=str(ROOT.parent / '2026 KAYITLARI'))
arsiv = pathlib.Path(ap.parse_args().arsiv)
idx = Index(); dets = {}
for r in idx.q('SELECT a.sha, a.anahtar, a.hiza, (SELECT MIN(yol) FROM dosya d WHERE d.sha=a.sha) yol FROM analiz a'):
    an = idx.load_analysis(r['sha'])
    if 'kamera_doymus' in an or not fr.ekran_doymus(Image.open(cache_dir(r['sha']) / 'k.jpg')):
        continue
    names = r['anahtar'].split('|', 1)[1].split('+')
    w = [m for n in names for m in fr.MODELS if pathlib.Path(m).parent.parent.name == n]
    det = dets.get(tuple(w)) or dets.setdefault(tuple(w), fr.Detector(w))
    an2, imgs = fr.analyze(arsiv / r['yol'], det)
    cd = cache_dir(r['sha'])
    imgs['v'].save(cd / 'v.jpg', quality=82); imgs['k'].save(cd / 'k.jpg', quality=85); imgs['t'].save(cd / 't.jpg', quality=88)
    idx.put_analysis(r['sha'], r['anahtar'], an2)
    print(f"{r['yol']}: hizalama {r['hiza']} → {an2['align']} (önizleme benzerliği {an2['onizleme_benzerlik']})", flush=True)
