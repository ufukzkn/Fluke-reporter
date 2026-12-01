"""Ek eğitim fotoğrafı seçer: kullanılmamış panolardan, net (bulanık olmayan) kareler.

- train-v1, test-v1 ve test-v2'de geçen panolar dışarıda bırakılır.
- Her panodan bir çekim; netlik = Laplace varyansı, parlaklık = ortalama gri.
- Bulanık/karanlık kareler elenir, kalanlardan fabrikaya göre kota ile rastgele seçilir.
Kullanım: python tools/select_more.py ../2026\\ KAYITLARI --out prelabels/train-v2 --n 200
"""

import argparse
import collections
import hashlib
import io
import json
import pathlib
import random
import zipfile

import cv2
import numpy as np
from PIL import Image


def norm(code):
    return code.strip().upper().replace('Ü', 'U')


def visible(path):
    with zipfile.ZipFile(path) as z:
        n = next(x for x in z.namelist() if x.startswith('Images/Main/') and x.lower().endswith('.jpg'))
        return Image.open(io.BytesIO(z.read(n))).convert('RGB')


def quality(img):
    g = cv2.cvtColor(np.asarray(img.resize((640, 480))), cv2.COLOR_RGB2GRAY)
    return float(cv2.Laplacian(g, cv2.CV_64F).var()), float(g.mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('root', type=pathlib.Path)
    ap.add_argument('--out', type=pathlib.Path, required=True)
    ap.add_argument('--n', type=int, default=200)
    ap.add_argument('--seed', type=int, default=20261202)
    ap.add_argument('--min-sharp', type=float, default=60)
    a = ap.parse_args()
    used = set()
    m = json.load(open('prelabels/train-v1/train_manifest.json', encoding='utf-8'))
    used |= {norm(s['pano']) for s in m['samples']}
    used |= set(m['excluded_test_panos'])
    used |= {norm(c['pano']) for c in json.load(open('prelabels/test-v2/adp_candidates.json', encoding='utf-8'))}
    for prev in sorted(pathlib.Path('prelabels').glob('train-v*/manifest.json')):
        used |= {norm(c['pano']) for c in json.load(open(prev, encoding='utf-8'))['samples']}
    per_pano = {}
    for p in sorted(a.root.rglob('*.IS2'), key=lambda p: (str(p.parent), ' (' in p.name, p.name)):
        parts = p.relative_to(a.root).parts
        pano = norm(parts[-2])
        if pano in used or 'drive.google' in parts[-2]:
            continue
        per_pano.setdefault((parts[0], pano), []).append(p)
    rng = random.Random(a.seed)
    groups = collections.defaultdict(list)
    for (group, pano), files in per_pano.items():
        groups[group].append((pano, rng.choice(files)))
    quota = {g: max(10, round(a.n * len(v) / sum(len(x) for x in groups.values()))) for g, v in groups.items()}
    a.out.joinpath('images').mkdir(parents=True, exist_ok=True)
    chosen, rejected = [], collections.Counter()
    for g, items in groups.items():
        rng.shuffle(items)
        taken = 0
        for pano, path in items:
            if taken >= quota[g]:
                break
            try:
                img = visible(path)
            except (zipfile.BadZipFile, StopIteration, OSError):
                rejected['okunamadı'] += 1
                continue
            sharp, bright = quality(img)
            if sharp < a.min_sharp or bright < 35:
                rejected['bulanık' if sharp < a.min_sharp else 'karanlık'] += 1
                continue
            name = f'{len(chosen):03d}_{pano}_{path.stem}.jpg'
            name = ''.join(ch if ch.isalnum() or ch in '._-' else '_' for ch in name)
            img.save(a.out / 'images' / name, quality=92)
            chosen.append({'path': path.relative_to(a.root).as_posix(), 'pano': pano, 'group': g, 'image': name,
                           'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                           'sharpness': round(sharp, 1), 'brightness': round(bright, 1)})
            taken += 1
    (a.out / 'manifest.json').write_text(json.dumps({'seed': a.seed, 'quota': quota, 'rejected': rejected,
                                                     'samples': chosen}, ensure_ascii=False, indent=1), encoding='utf-8')
    print(len(chosen), dict(collections.Counter(c['group'] for c in chosen)), dict(rejected))


if __name__ == '__main__':
    main()
