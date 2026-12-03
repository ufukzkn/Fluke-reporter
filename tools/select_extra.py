"""Etiketlenmemiş arşiv çekimlerinden yeni parti seçer (train-v7, v8 …).

Öncelik: (1) hiç etiketlenmemiş panolar, (2) etiketli panoların henüz kullanılmamış başka bir çekimi
(pano başına en çok 1). Test panoları (test-v1 / test-v2 / test-v3) her zaman dışarıda — sızıntı olmasın.
Net (Laplace ≥ 60) ve karanlık olmayan (parlaklık ≥ 35) kareler alınır.
Arşiv sonu (03.12.2026): --min-sharp/--min-bright ile eşikler düşürülebilir, --per-pano ile pano başına daha çok çekim
alınır. --view, etiketleme için ışığı açılmış (CLAHE) kopyaları <out>/view/ altına yazar; eğitim yine özgün kareyi kullanır.
Çıktı: <out>/images/*.jpg, <out>/manifest.json ve boş (pending) labels/<parti>/claude_labels.json.
Kullanım: python tools/select_extra.py "../2026 KAYITLARI" --out prelabels/train-v7 --n 150 [--seed 20261207]
"""
import argparse
import collections
import hashlib
import json
import pathlib
import random
import sys
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from select_more import norm, quality, visible  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('root', type=pathlib.Path); ap.add_argument('--out', type=pathlib.Path, required=True)
    ap.add_argument('--n', type=int, default=150); ap.add_argument('--seed', type=int, default=20261207)
    ap.add_argument('--min-sharp', type=float, default=60); ap.add_argument('--min-bright', type=float, default=35)
    ap.add_argument('--per-pano', type=int, default=1); ap.add_argument('--view', action='store_true')
    a = ap.parse_args()
    m = json.load(open('prelabels/train-v1/train_manifest.json', encoding='utf-8'))
    test = set(m['excluded_test_panos']) | {norm(c['pano']) for c in json.load(open('prelabels/test-v2/adp_candidates.json', encoding='utf-8'))}
    tm = json.load(open('tests/fixtures/thermal/v1/test_set_manifest.json', encoding='utf-8-sig'))
    test |= {norm(pathlib.PurePosixPath(s['path']).parent.name) for s in tm['samples']}
    t3 = pathlib.Path('labels/test-v3/manifest.json')  # test-v3 panoları da asla seçilmez
    if t3.exists():
        test |= {norm(p) for p in json.load(open(t3, encoding='utf-8'))['panos']}
    used_shots, used_panos = set(), set()
    for f in [pathlib.Path('prelabels/train-v1/train_manifest.json')] + sorted(pathlib.Path('prelabels').glob('train-v*/manifest.json')):
        for s in json.load(open(f, encoding='utf-8'))['samples']:
            used_shots.add(norm(s['path'])); used_panos.add(norm(s['pano']))
    fresh, extra = collections.defaultdict(list), collections.defaultdict(list)
    for p in sorted(a.root.rglob('*.IS2')):
        rel = p.relative_to(a.root); pano = norm(rel.parts[-2])
        if 'RAPORLAR' in rel.parts or ' (' in p.name or 'drive.google' in rel.parts[-2] or pano in test:
            continue
        if norm(rel.as_posix()) in used_shots:
            continue
        (extra if pano in used_panos else fresh)[(rel.parts[0], pano)].append(p)
    rng = random.Random(a.seed)
    order = list(fresh.items()); rng.shuffle(order)
    rest = list(extra.items()); rng.shuffle(rest)
    (a.out / 'images').mkdir(parents=True, exist_ok=True)
    if a.view:
        (a.out / 'view').mkdir(exist_ok=True)
    chosen, rej = [], collections.Counter()
    for kind, items in (('yeni pano', order), ('aynı panonun başka çekimi', rest)):
        for (group, pano), files in items:
            if len(chosen) >= a.n:
                break
            rng.shuffle(files); took = 0
            for path in files:
                if took >= a.per_pano or len(chosen) >= a.n:
                    break
                try:
                    img = visible(path)
                except Exception:  # noqa: BLE001
                    rej['okunamadı'] += 1; continue
                sh, br = quality(img)
                if sh < a.min_sharp or br < a.min_bright:
                    rej['bulanık' if sh < a.min_sharp else 'karanlık'] += 1; continue
                name = ''.join(ch if ch.isalnum() or ch in '._-' else '_' for ch in f'{len(chosen):03d}_{pano}_{path.stem}.jpg')
                img.save(a.out / 'images' / name, quality=92)
                if a.view:
                    import cv2, numpy as np
                    lab = cv2.cvtColor(np.asarray(img.convert('RGB')), cv2.COLOR_RGB2LAB)
                    lab[..., 0] = cv2.createCLAHE(3.0, (8, 8)).apply(lab[..., 0])
                    cv2.imwrite(str(a.out / 'view' / name), cv2.cvtColor(lab, cv2.COLOR_LAB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 92])
                chosen.append({'path': path.relative_to(a.root).as_posix(), 'pano': pano, 'group': group, 'kind': kind,
                               'image': name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                               'sharpness': round(sh, 1), 'brightness': round(br, 1)})
                took += 1
    (a.out / 'manifest.json').write_text(json.dumps({'seed': a.seed, 'rejected': rej, 'samples': chosen}, ensure_ascii=False, indent=1), encoding='utf-8')
    lab = pathlib.Path('labels') / a.out.name; lab.mkdir(parents=True, exist_ok=True)
    lf = lab / 'claude_labels.json'
    if not lf.exists():
        lf.write_text(json.dumps({c['image']: {'status': 'pending', 'note': '', 'boxes': []} for c in chosen}, ensure_ascii=False), encoding='utf-8')
    print(len(chosen), 'seçildi', dict(collections.Counter(c['kind'] for c in chosen)), dict(rej),
          '| aday: yeni pano', len(fresh), 'aynı pano', len(extra))


if __name__ == '__main__':
    main()
