"""test-v4 (03.12.2026): test panolarının henüz etiketlenmemiş çekimleri → test setini büyütmek için.

Test panoları (test-v1/v2, sabit fikstür, test-v3 manifest) eğitime hiç girmez; bu yüzden aynı panoların
diğer çekimleri sızıntısız test örneğidir. Zaten bir test setinde olan çekimler (pano + IR no) atlanır.
Netlik/parlaklık eşiği gevşek (etiketleyen kullanılamayanı skip eder). --view ışığı açılmış kopya yazar.
Kullanım: python tools/select_test_v4.py "../2026 KAYITLARI"
"""
import collections, glob, hashlib, json, pathlib, re, sys
import cv2, numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from select_more import norm, quality, visible  # noqa: E402

root = pathlib.Path(sys.argv[1]); out = pathlib.Path('prelabels/test-v4')
m = json.load(open('prelabels/train-v1/train_manifest.json', encoding='utf-8'))
test = set(m['excluded_test_panos']) | {norm(c['pano']) for c in json.load(open('prelabels/test-v2/adp_candidates.json', encoding='utf-8'))}
tm = json.load(open('tests/fixtures/thermal/v1/test_set_manifest.json', encoding='utf-8-sig'))
test |= {norm(pathlib.PurePosixPath(s['path']).parent.name) for s in tm['samples']}
test |= {norm(p) for p in json.load(open('labels/test-v3/manifest.json', encoding='utf-8'))['panos']}
have = set()
for f in glob.glob('labels/test-v[123]/*labels.json'):
    for n in json.load(open(f, encoding='utf-8')):
        k = re.search(r'(?:\d+_)?(.+?)_IR_(\d+)', n)
        if k: have.add((norm(k.group(1)), k.group(2)))
(out / 'images').mkdir(parents=True, exist_ok=True); (out / 'view').mkdir(exist_ok=True)
chosen, rej = [], collections.Counter()
for p in sorted(root.rglob('*.IS2')):
    rel = p.relative_to(root); pano = norm(rel.parts[-2])
    if 'RAPORLAR' in rel.parts or ' (' in p.name or pano not in test:
        continue
    ir = re.search(r'IR_(\d+)', p.stem)
    if ir and (pano, ir.group(1)) in have:
        rej['zaten testte'] += 1; continue
    try:
        img = visible(p)
    except Exception:  # noqa: BLE001
        rej['okunamadı'] += 1; continue
    sh, br = quality(img)
    if sh < 15 or br < 15:
        rej['kullanılamaz'] += 1; continue
    name = ''.join(ch if ch.isalnum() or ch in '._-' else '_' for ch in f'{len(chosen):03d}_{pano}_{p.stem}.jpg')
    img.save(out / 'images' / name, quality=92)
    lab = cv2.cvtColor(np.asarray(img.convert('RGB')), cv2.COLOR_RGB2LAB)
    lab[..., 0] = cv2.createCLAHE(3.0, (8, 8)).apply(lab[..., 0])
    cv2.imwrite(str(out / 'view' / name), cv2.cvtColor(lab, cv2.COLOR_LAB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 92])
    chosen.append({'path': rel.as_posix(), 'pano': pano, 'image': name, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest(),
                   'sharpness': round(sh, 1), 'brightness': round(br, 1)})
(out / 'manifest.json').write_text(json.dumps({'rejected': rej, 'samples': chosen}, ensure_ascii=False, indent=1), encoding='utf-8')
lab_dir = pathlib.Path('labels/test-v4'); lab_dir.mkdir(parents=True, exist_ok=True)
(lab_dir / 'manifest.json').write_text(json.dumps({'note': 'test-v4: test panolarının ek çekimleri (03.12.2026). Eğitime asla girmez.',
                                                   'samples': chosen}, ensure_ascii=False, indent=1), encoding='utf-8')
lf = lab_dir / 'claude_labels.json'
if not lf.exists():
    lf.write_text(json.dumps({c['image']: {'status': 'pending', 'note': '', 'boxes': []} for c in chosen}, ensure_ascii=False), encoding='utf-8')
print(len(chosen), 'seçildi', dict(rej), collections.Counter(c['pano'] for c in chosen).most_common(5))
