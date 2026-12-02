"""Zayıf sınıfları içeren ek eğitim fotoğrafı seçer (train-v6 vb.).
select_more.py kurallarıyla kullanılmamış panolardan net kareleri alır, A_v6 ile tahmin yapar ve
zayıf sınıf tahmin sayısına göre puanlayıp en iyi N'yi seçer (pano başına bir kare).
Kullanım: python tools/select_weak.py <arşiv kökü> --out prelabels/train-v6 --n 60 --weights <pt>"""
import argparse, collections, hashlib, json, pathlib, random, sys, zipfile
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from select_more import norm, visible, quality  # noqa: E402
from ultralytics import YOLO
WEAK = {'relay': 3, 'mccb': 3, 'busbar': 2, 'terminal_block': 1, 'rcd': 2, 'special_relay': 2,
        'current_transformer': 4, 'acb': 4, 'reactive_relay': 3, 'switch_disconnector': 3}
ap = argparse.ArgumentParser(); ap.add_argument('root', type=pathlib.Path); ap.add_argument('--out', type=pathlib.Path, required=True)
ap.add_argument('--n', type=int, default=60); ap.add_argument('--weights', required=True); ap.add_argument('--scan', type=int, default=500)
ap.add_argument('--seed', type=int, default=20261206)
a = ap.parse_args()
used = set()
m = json.load(open('prelabels/train-v1/train_manifest.json', encoding='utf-8'))
used |= {norm(s['pano']) for s in m['samples']} | set(m['excluded_test_panos'])
used |= {norm(c['pano']) for c in json.load(open('prelabels/test-v2/adp_candidates.json', encoding='utf-8'))}
for prev in sorted(pathlib.Path('prelabels').glob('train-v*/manifest.json')):
    used |= {norm(c['pano']) for c in json.load(open(prev, encoding='utf-8'))['samples']}
per = collections.defaultdict(list)
for p in sorted(a.root.rglob('*.IS2')):
    parts = p.relative_to(a.root).parts
    if norm(parts[-2]) in used or 'drive.google' in parts[-2] or ' (' in p.name: continue
    per[(parts[0], norm(parts[-2]))].append(p)
rng = random.Random(a.seed); keys = list(per); rng.shuffle(keys)
model = YOLO(a.weights); scored = []; rej = collections.Counter()
for (g, pano) in keys[:a.scan]:
    files = per[(g, pano)][:]; rng.shuffle(files)
    for path in files[:3]:
        try: img = visible(path)
        except Exception: rej['okunamadı'] += 1; continue
        sh, br = quality(img)
        if sh < 60 or br < 35: rej['bulanık/karanlık'] += 1; continue
        r = model.predict(img, imgsz=960, conf=0.25, verbose=False)[0]
        cnt = collections.Counter(model.names[int(c)] for c in r.boxes.cls.tolist())
        sc = sum(min(cnt[c], 8) * w for c, w in WEAK.items())
        scored.append((sc, g, pano, path, img, dict(cnt), sh, br)); break
scored.sort(key=lambda t: -t[0])
(a.out / 'images').mkdir(parents=True, exist_ok=True); chosen = []
for sc, g, pano, path, img, cnt, sh, br in scored[:a.n]:
    name = ''.join(ch if ch.isalnum() or ch in '._-' else '_' for ch in f'{len(chosen):03d}_{pano}_{path.stem}.jpg')
    img.save(a.out / 'images' / name, quality=92)
    chosen.append({'path': path.relative_to(a.root).as_posix(), 'pano': pano, 'group': g, 'image': name, 'score': sc,
                   'pred': cnt, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'sharpness': round(sh, 1), 'brightness': round(br, 1)})
(a.out / 'manifest.json').write_text(json.dumps({'seed': a.seed, 'weights': a.weights, 'weak_weights': WEAK, 'scanned': len(scored),
    'rejected': rej, 'samples': chosen}, ensure_ascii=False, indent=1), encoding='utf-8')
print(len(keys), 'aday pano;', len(scored), 'puanlandı;', len(chosen), 'seçildi', dict(rej))
print(collections.Counter(c for s in chosen for c, v in s['pred'].items() for _ in range(v) if c in WEAK))
