"""Arşivden etiketlenecek eğitim fotoğraflarını tabakalı seçer.

- IS2 kopyaları SHA-256 ile ayıklanır; kaynak dosyalar salt okunur açılır.
- Test setindeki çekimler **ve aynı panoların diğer çekimleri** dışarıda bırakılır (sızıntı olmasın).
- Her panodan en fazla bir çekim alınır; grup içinde alanlara sırayla dağıtılır.
- Görünür fotoğraf çıkarılır, Label Studio görev dosyası ve manifest yazılır.

Kullanım (.venv-ml ile, repo kökünden):
    python tools/select_train.py "../2026 KAYITLARI" --out prelabels/train-v1
"""

import argparse
import collections
import hashlib
import io
import json
import pathlib
import random
import zipfile

from PIL import Image

QUOTAS = {'02-ADP-KOMPANZASYON': 60, '04-ÜRETIM 2': 100, '05-ÜRETİM 3': 80, '06-ÜRETİM 4': 80}
TEST_MANIFEST = pathlib.Path('tests/fixtures/thermal/v1/test_set_manifest.json')


def norm(code):
    return code.strip().upper().replace('Ü', 'U')


def scan(root):
    rows, seen = [], set()
    # Orijinal ad, ' (2)' kopyasından önce gelsin
    for path in sorted(root.rglob('*.IS2'), key=lambda p: (str(p.parent), ' (' in p.name, p.name)):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        parts = path.relative_to(root).parts
        rows.append({'path': path.relative_to(root).as_posix(), 'sha256': digest, 'group': parts[0],
                     'area': parts[1] if len(parts) > 3 else '', 'pano': parts[-2]})
    return rows


def pick(rows, quotas, test_panos, seed):
    rng = random.Random(seed)
    chosen = []
    for group, quota in quotas.items():
        by_area = collections.defaultdict(lambda: collections.defaultdict(list))
        for r in rows:
            if r['group'] == group and norm(r['pano']) not in test_panos:
                by_area[r['area']][r['pano']].append(r)
        queues = {}
        for area, panos in by_area.items():
            names = sorted(panos)
            rng.shuffle(names)
            queues[area] = [rng.choice(sorted(panos[n], key=lambda r: r['path'])) for n in names]
        areas = sorted(queues)
        taken = 0
        while taken < quota and any(queues.values()):
            for area in areas:
                if queues[area] and taken < quota:
                    chosen.append(queues[area].pop())
                    taken += 1
    return chosen


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=pathlib.Path)
    parser.add_argument('--out', type=pathlib.Path, required=True)
    parser.add_argument('--seed', type=int, default=20261130)
    parser.add_argument('--document-root', type=pathlib.Path, default=pathlib.Path.cwd())
    args = parser.parse_args()

    test = json.loads(TEST_MANIFEST.read_text(encoding='utf-8'))
    test_sha = {s['sha256'] for s in test['samples']}
    rows = scan(args.root)
    test_panos = {norm(r['pano']) for r in rows if r['sha256'] in test_sha}
    chosen = pick(rows, QUOTAS, test_panos, args.seed)
    assert not {c['sha256'] for c in chosen} & test_sha

    images = args.out / 'images'
    images.mkdir(parents=True, exist_ok=True)
    tasks = []
    for i, c in enumerate(chosen):
        src = args.root / c['path']
        with zipfile.ZipFile(src) as archive:
            name = next(n for n in archive.namelist()
                        if n.startswith('Images/Main/') and n.lower().endswith('.jpg'))
            image = Image.open(io.BytesIO(archive.read(name))).convert('RGB')
        dst = images / f"{i:03d}_{c['pano']}_{pathlib.Path(c['path']).stem}.jpg"
        dst = dst.with_name(''.join(ch if ch.isalnum() or ch in '._-' else '_' for ch in dst.name))
        image.save(dst, quality=92)
        c['image'] = dst.name
        rel = dst.resolve().relative_to(args.document_root.resolve()).as_posix()
        tasks.append({'data': {'image': f'/data/local-files/?d={rel}', 'is2': c['path'],
                               'sha256': c['sha256'], 'pano': c['pano'], 'group': c['group'], 'area': c['area']}})

    manifest = {'version': 1, 'seed': args.seed, 'quotas': QUOTAS,
                'excluded_test_panos': sorted(test_panos), 'unique_in_archive': len(rows), 'samples': chosen}
    (args.out / 'train_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding='utf-8')
    (args.out / 'labelstudio_tasks.json').write_text(json.dumps(tasks, ensure_ascii=False, indent=1), encoding='utf-8')
    print('arşivde benzersiz:', len(rows), '| seçilen:', len(chosen))
    print(collections.Counter(c['group'] for c in chosen))
    print('alan sayısı:', {g: len({c['area'] for c in chosen if c['group'] == g}) for g in QUOTAS})


if __name__ == '__main__':
    main()
