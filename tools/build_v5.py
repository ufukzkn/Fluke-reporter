"""5. tur: train-v1..v4 grup kutuları auto_split ile gerçek etikete çevrilmiş hali (split_labels.json) + device_row sınıfı.

build_v2 ile aynı kurallar (21 sınıf, grup/belirsiz/unknown örtülür, pano bazlı val, test = test-v1 + test-v2).
Kullanım: python tools/build_v3.py
"""
import collections, json, pathlib, random, re, shutil, sys
import yaml
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import build_dataset as bd  # noqa: E402
import build_v2 as v2  # noqa: E402

import os
v2.ROOT = pathlib.Path(os.environ.get('DATA_OUT', 'data/yolo/ours_v5'))
ROOT = v2.ROOT
SOURCES = [(f'labels/train-v{i}/split_labels.json', f'prelabels/train-v{i}/images') for i in (1, 2, 3, 4)]
if os.environ.get('WITH_V5', '1') == '1':
    SOURCES.append(('labels/train-v5/claude_labels.json', 'prelabels/train-v5/images'))
# train-v6 ve sonrası (v7, v8 …): claude_labels.json'u olan her parti otomatik eklenir; yalnız status=done kullanılır.
for _i in range(6, 200):
    if pathlib.Path(f'labels/train-v{_i}/claude_labels.json').exists():
        SOURCES.append((f'labels/train-v{_i}/claude_labels.json', f'prelabels/train-v{_i}/images'))
v2.CLASSES.append('device_row'); v2.IDX['device_row'] = len(v2.CLASSES) - 1
# Türlü sıra sınıfları (02.12.2026): aynı türden, tek tek ayrılamayan bitişik cihaz sırası. device_row = karışık sıra.
# Az örnekli türler (rcd/mpcb/fuse/capacitor_row) eğitimde device_row'a birleşir; etiketlerde türü korunur.
# Geri almak için: MERGE_ROWS=0 ortam değişkeni ya da türü ROW_CLASSES'a taşı.
ROW_CLASSES = ['mcb_row', 'contactor_row', 'relay_row']
RARE_ROWS = ['rcd_row', 'mpcb_row', 'fuse_row', 'capacitor_row']
if os.environ.get('MERGE_ROWS', '1') != '1':
    ROW_CLASSES += RARE_ROWS; RARE_ROWS = []
for _c in ROW_CLASSES:
    v2.CLASSES.append(_c); v2.IDX[_c] = len(v2.CLASSES) - 1
for _c in RARE_ROWS:
    v2.IDX[_c] = v2.IDX['device_row']

# test-v3 (02.12.2026): elle seçilmiş temiz test seti. Bu panolar eskiden eğitimdeydi; artık HİÇBİR çekimi
# eğitime/val'e girmez (sızıntı olmasın). Pano listesi labels/test-v3/manifest.json → "panos".
TEST_V3_MANIFEST = pathlib.Path('labels/test-v3/manifest.json')
TEST_V3_PANOS = ({p.strip().upper().replace('Ü', 'U') for p in json.loads(TEST_V3_MANIFEST.read_text(encoding='utf-8'))['panos']}
                 if TEST_V3_MANIFEST.exists() else set())


def pano_key(name):
    """Görüntü adından normalize pano kodu ('085_Ü2-12027_IR_01437.jpg' → 'U2-12027'; önek numarası olmayanlar da)."""
    m = re.match(r'(?:\d+_)?(.+?)_IR_\d+', name)
    return (m.group(1) if m else name).strip().upper().replace('Ü', 'U')


def main():
    if ROOT.exists():
        shutil.rmtree(ROOT)
    items = []
    excluded = collections.Counter()
    for lab, img in SOURCES:
        d = json.loads(pathlib.Path(lab).read_text(encoding='utf-8'))
        for n, e in d.items():
            if e['status'] != 'done':
                continue
            if pano_key(n) in TEST_V3_PANOS:
                excluded[lab] += 1
                continue
            items.append((n, e, img))
    print('test-v3 panoları nedeniyle eğitimden çıkarılan görüntü:', sum(excluded.values()), dict(excluded))
    by_pano = collections.defaultdict(collections.Counter)
    for n, e, _ in items:
        by_pano[pano_key(n)]
        for b in e['boxes']:
            if v2.kind(b) == 'keep':
                by_pano[pano_key(n)][b['cls']] += 1
    panos = sorted(by_pano)
    total = collections.Counter()
    for c in by_pano.values():
        total.update(c)
    k = round(len(panos) * 0.15)
    best = None
    fold = os.environ.get('FOLD')  # 'i/K': pano bazlı K-katlı çapraz doğrulama, i. parça val olur (test-v3 yine dışarıda)
    if fold:
        fi, fk = map(int, fold.split('/'))
        sh = panos[:]; random.Random(20261203).shuffle(sh)
        pick = set(sh[fi::fk]); val = collections.Counter()
        for p in pick:
            val.update(by_pano[p])
        best = (0, f'fold{fi}/{fk}', pick, sum(1 for c in v2.CLASSES if val[c] >= 3))
    for seed in ([] if fold else range(3000)):
        pick = random.Random(seed).sample(panos, k)
        val = collections.Counter()
        for p in pick:
            val.update(by_pano[p])
        covered = sum(1 for c in v2.CLASSES if total[c] >= 8 and val[c] >= 3)
        share = sum(val.values()) / max(1, sum(total.values()))
        score = covered - abs(share - 0.15) * 10
        if best is None or score > best[0]:
            best = (score, seed, set(pick), covered)
    counts = {'train': collections.Counter(), 'val': collections.Counter(), 'test': collections.Counter()}
    for n, e, img in items:
        part = 'val' if pano_key(n) in best[2] else 'train'
        counts[part].update(v2.write(e, pathlib.Path(img) / n, part, v2.ascii_stem(n)))
    for t, img in (('test-v1', 'prelabels/test-v1/images'), ('test-v2', 'prelabels/test-v2/images')):
        d = json.loads((pathlib.Path(f'labels/{t}/split_labels.json') if pathlib.Path(f'labels/{t}/split_labels.json').exists() else pathlib.Path(f'labels/{t}/claude_labels.json')).read_text(encoding='utf-8'))
        for n, e in d.items():
            if e['status'] == 'done':
                counts['test'].update(v2.write(e, pathlib.Path(img) / n, 'test', v2.ascii_stem(n)))
    yaml.safe_dump({'path': str(ROOT.resolve()), 'train': 'train/images', 'val': 'val/images', 'test': 'test/images',
                    'names': dict(enumerate(v2.CLASSES))}, open(ROOT / 'data.yaml', 'w', encoding='utf-8'),
                   allow_unicode=True, sort_keys=False)
    (ROOT / 'build_report.json').write_text(json.dumps({'seed': best[1], 'covered': best[3],
        'counts': {p: dict(c) for p, c in counts.items()},
        'excluded_test_v3': {'images': sum(excluded.values()), 'by_source': dict(excluded)}}, ensure_ascii=False, indent=1), encoding='utf-8')
    imgs = {p: len(list((ROOT / p / 'images').glob('*.jpg'))) for p in counts}
    print('görüntü', imgs, 'seed', best[1], 'val kapsadığı sınıf', best[3])
    for c in v2.CLASSES:
        print(f'  {c:20s}{counts["train"][c]:5d}{counts["val"][c]:5d}{counts["test"][c]:5d}')


if __name__ == '__main__':
    main()
