"""İkinci tur veri seti: data/yolo/ours_v2 (birinci tura dokunmaz).

Değişiklikler (01.12.2026 risk taraması):
- Eğitimde örneği olmayan sınıflar çıkarıldı: overload_relay, soft_starter, brake_resistor (→ yok sayılır).
- Doğrulama ayrımı pano bazında ama sınıf dengeli: ~%15 pano, mümkün olan en çok sınıfı kapsayacak seed seçilir.
- Test = test-v1 (24 üretim çekimi) + test-v2 (ADP çekimleri).
Kullanım:  python tools/build_v2.py
"""
import collections
import json
import pathlib
import random
import shutil
import sys

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import build_dataset as bd  # noqa: E402
from class_map import OURS  # noqa: E402

DROP = {'overload_relay', 'soft_starter', 'brake_resistor', 'unknown'}
CLASSES = [c for c in OURS if c not in DROP]
IDX = {c: i for i, c in enumerate(CLASSES)}
ROOT = pathlib.Path('data/yolo/ours_v2')


def kind(b):
    if b['cls'] in DROP or b.get('group') or b.get('uncertain'):
        return 'ignore'
    return 'keep'


def write(entry, src, part, stem):
    keep = [b for b in entry['boxes'] if kind(b) == 'keep']
    ign = [b['xyxy'] for b in entry['boxes'] if kind(b) == 'ignore']
    w, h = bd.masked_copy(src, ROOT / part / 'images' / f'{stem}.jpg', ign)
    rows = [(IDX[b['cls']], (b['xyxy'][0] + b['xyxy'][2]) / 2 / w, (b['xyxy'][1] + b['xyxy'][3]) / 2 / h,
             (b['xyxy'][2] - b['xyxy'][0]) / w, (b['xyxy'][3] - b['xyxy'][1]) / h) for b in keep]
    bd.write_labels(ROOT / part / 'labels' / f'{stem}.txt', rows)
    return collections.Counter(CLASSES[r[0]] for r in rows)


def ascii_stem(name):
    return pathlib.Path(name).stem.encode('ascii', 'replace').decode().replace('?', 'U')


def main():
    if ROOT.exists():
        shutil.rmtree(ROOT)
    labels = json.loads(pathlib.Path('labels/train-v1/claude_labels.json').read_text(encoding='utf-8'))
    items = [(n, e) for n, e in labels.items() if e['status'] == 'done']
    by_pano = collections.defaultdict(collections.Counter)
    for n, e in items:
        for b in e['boxes']:
            if kind(b) == 'keep':
                by_pano[bd.pano_of(n)][b['cls']] += 1
        by_pano[bd.pano_of(n)]
    panos = sorted(by_pano)
    total = collections.Counter()
    for c in by_pano.values():
        total.update(c)
    k = round(len(panos) * 0.15)
    best = None
    for seed in range(2000):
        pick = random.Random(seed).sample(panos, k)
        val = collections.Counter()
        for p in pick:
            val.update(by_pano[p])
        covered = sum(1 for c in CLASSES if total[c] >= 8 and val[c] >= 2)
        share = sum(val.values()) / max(1, sum(total.values()))
        score = covered - abs(share - 0.15) * 10
        if best is None or score > best[0]:
            best = (score, seed, set(pick), covered)
    val_panos = best[2]
    counts = {'train': collections.Counter(), 'val': collections.Counter(), 'test': collections.Counter()}
    for n, e in items:
        part = 'val' if bd.pano_of(n) in val_panos else 'train'
        counts[part].update(write(e, pathlib.Path('prelabels/train-v1/images') / n, part, ascii_stem(n)))
    for test_name, img_dir in (('test-v1', 'prelabels/test-v1/images'), ('test-v2', 'prelabels/test-v2/images')):
        t = json.loads(pathlib.Path(f'labels/{test_name}/claude_labels.json').read_text(encoding='utf-8'))
        for n, e in t.items():
            if e['status'] != 'done':
                continue
            counts['test'].update(write(e, pathlib.Path(img_dir) / n, 'test', ascii_stem(n)))
    yaml.safe_dump({'path': str(ROOT.resolve()), 'train': 'train/images', 'val': 'val/images', 'test': 'test/images',
                    'names': dict(enumerate(CLASSES))}, open(ROOT / 'data.yaml', 'w', encoding='utf-8'),
                   allow_unicode=True, sort_keys=False)
    report = {'classes': CLASSES, 'seed': best[1], 'covered_classes': best[3], 'val_panos': sorted(val_panos),
              'counts': {p: dict(c) for p, c in counts.items()}}
    (ROOT / 'build_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'sınıf {len(CLASSES)}, seed {best[1]}, val kapsadığı sınıf {best[3]}')
    for c in CLASSES:
        print(f'  {c:20s}{counts["train"][c]:5d}{counts["val"][c]:5d}{counts["test"][c]:5d}')


if __name__ == '__main__':
    main()


def build_public_v2():
    """Birinci tur açık setin (24 sınıf) etiketlerini 21 sınıfa yeniden numaralar."""
    src = pathlib.Path('data/yolo/public')
    dst = pathlib.Path('data/yolo/public_v2')
    if dst.exists():
        shutil.rmtree(dst)
    old = yaml.safe_load(open(src / 'data.yaml', encoding='utf-8'))['names']
    remap = {int(i): IDX[n] for i, n in old.items() if n in IDX}
    (dst / 'train' / 'labels').mkdir(parents=True)
    shutil.copytree(src / 'train' / 'images', dst / 'train' / 'images')
    for f in (src / 'train' / 'labels').glob('*.txt'):
        rows = [l.split() for l in f.read_text(encoding='utf-8').splitlines() if l.strip()]
        out = [' '.join([str(remap[int(r[0])])] + r[1:]) for r in rows if int(r[0]) in remap]
        (dst / 'train' / 'labels' / f.name).write_text('\n'.join(out) + ('\n' if out else ''), encoding='utf-8')
    yaml.safe_dump({'path': str(dst.resolve()), 'train': 'train/images', 'val': str((ROOT / 'val' / 'images').resolve()),
                    'names': dict(enumerate(CLASSES))}, open(dst / 'data.yaml', 'w', encoding='utf-8'),
                   allow_unicode=True, sort_keys=False)
    print('public_v2 hazır:', len(list((dst / 'train' / 'images').glob('*.jpg'))), 'görüntü')


if __name__ == '__main__' and 'public' in sys.argv[1:]:
    build_public_v2()
