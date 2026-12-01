"""Etiketlerden YOLO veri setleri üretir: data/yolo/{ours,public}.

- Sınıflar: class_map.OURS'tan 'unknown' çıkarılmış hali (24 sınıf).
- 'unknown', grup (group) ve belirsiz (uncertain) kutular ile açık setlerdeki 'ignore'
  kutuları eğitim görüntüsünde nötr griyle (114) örtülür; etiket yazılmaz.
- Bizim set: status=skip olanlar dışarıda; pano koduna göre ~%15 doğrulama ayrılır.
- Test seti (labels/test-v1) ayrı 'test' bölümü olarak yazılır; eğitimde kullanılmaz.
- Açık setler: tüm bölümleri tek 'train' olarak; doğrulama bizim val bölümüdür.

Kullanım (.venv-ml ile, repo kökünden):  python tools/build_dataset.py
"""

import json
import pathlib
import random
import re
import shutil
import sys

import yaml
from PIL import Image, ImageDraw

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from class_map import OURS, PUBLIC  # noqa: E402

CLASSES = [c for c in OURS if c != 'unknown']
IDX = {c: i for i, c in enumerate(CLASSES)}
GRAY = (114, 114, 114)
OUT = pathlib.Path('data/yolo')


def masked_copy(src, dst, ignore_boxes):
    image = Image.open(src).convert('RGB')
    if ignore_boxes:
        draw = ImageDraw.Draw(image)
        for x0, y0, x1, y1 in ignore_boxes:
            draw.rectangle([x0, y0, x1, y1], fill=GRAY)
    dst.parent.mkdir(parents=True, exist_ok=True)
    image.save(dst, quality=92)
    return image.size


def write_labels(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(f'{c} {x:.6f} {y:.6f} {w:.6f} {h:.6f}\n' for c, x, y, w, h in rows), encoding='utf-8')


def split_box(box):
    """Eğitimde kullanılacak mı, örtülecek mi?"""
    if box['cls'] == 'unknown' or box.get('group') or box.get('uncertain'):
        return 'ignore'
    return 'keep'


def pano_of(name):
    m = re.match(r'\d+_(.+)_IR_\d+', name)
    return m.group(1) if m else name


def build_ours():
    root = OUT / 'ours'
    if root.exists():
        shutil.rmtree(root)
    labels = json.loads(pathlib.Path('labels/train-v1/claude_labels.json').read_text(encoding='utf-8'))
    items = [(n, e) for n, e in labels.items() if e['status'] == 'done']
    panos = sorted({pano_of(n) for n, _ in items})
    random.Random(20261201).shuffle(panos)
    val_panos = set(panos[:max(1, round(len(panos) * 0.15))])
    stats = {'train': 0, 'val': 0, 'boxes': 0, 'ignored': 0}
    for name, entry in items:
        part = 'val' if pano_of(name) in val_panos else 'train'
        keep = [b for b in entry['boxes'] if split_box(b) == 'keep']
        ign = [b['xyxy'] for b in entry['boxes'] if split_box(b) == 'ignore']
        stem = f'img{len(list((root / part / "images").glob("*.jpg"))) if (root / part / "images").exists() else 0:04d}'
        stem = pathlib.Path(name).stem.encode('ascii', 'replace').decode().replace('?', 'U')
        w, h = masked_copy(pathlib.Path('prelabels/train-v1/images') / name, root / part / 'images' / f'{stem}.jpg', ign)
        rows = [(IDX[b['cls']], (b['xyxy'][0] + b['xyxy'][2]) / 2 / w, (b['xyxy'][1] + b['xyxy'][3]) / 2 / h,
                 (b['xyxy'][2] - b['xyxy'][0]) / w, (b['xyxy'][3] - b['xyxy'][1]) / h) for b in keep]
        write_labels(root / part / 'labels' / f'{stem}.txt', rows)
        stats[part] += 1
        stats['boxes'] += len(rows)
        stats['ignored'] += len(ign)

    test = json.loads(pathlib.Path('labels/test-v1/claude_labels.json').read_text(encoding='utf-8'))
    for name, entry in test.items():
        keep = [b for b in entry['boxes'] if split_box(b) == 'keep']
        ign = [b['xyxy'] for b in entry['boxes'] if split_box(b) == 'ignore']
        stem = pathlib.Path(name).stem.encode('ascii', 'replace').decode().replace('?', 'U')
        w, h = masked_copy(pathlib.Path('prelabels/test-v1/images') / name, root / 'test' / 'images' / f'{stem}.jpg', ign)
        rows = [(IDX[b['cls']], (b['xyxy'][0] + b['xyxy'][2]) / 2 / w, (b['xyxy'][1] + b['xyxy'][3]) / 2 / h,
                 (b['xyxy'][2] - b['xyxy'][0]) / w, (b['xyxy'][3] - b['xyxy'][1]) / h) for b in keep]
        write_labels(root / 'test' / 'labels' / f'{stem}.txt', rows)
    stats['test'] = len(test)

    yaml.safe_dump({'path': str(root.resolve()), 'train': 'train/images', 'val': 'val/images',
                    'test': 'test/images', 'names': dict(enumerate(CLASSES))},
                   open(root / 'data.yaml', 'w', encoding='utf-8'), allow_unicode=True, sort_keys=False)
    stats['val_panos'] = sorted(val_panos)
    return stats


# Kalite filtresi (01.12.2026 örnek incelemesi sonrası):
# - lions: etiketler seyrek; 3'ten az kutulu görüntülerde işaretsiz cihazlar arka plan sayılırdı. Gri olanlar da dışarıda.
# - electrical_devices: tümü gri ve augmentasyonlu; yalnız 3+ kutulu (pano sahnesine yakın) görüntüler.
# - merge_components: masa/ray üstünde tek ürün, pano bağlamı yok → kullanılmıyor.
FILTER = {'lions': {'min_boxes': 3, 'color_only': True},
          'electrical_devices': {'min_boxes': 3, 'color_only': False},
          'merge_components': None}


def is_gray(image_path):
    from PIL import ImageStat
    with Image.open(image_path) as im:
        r, g, b = ImageStat.Stat(im.convert('RGB').resize((64, 64))).mean
    return max(abs(r - g), abs(g - b), abs(r - b)) < 4


def build_public():
    root = OUT / 'public'
    if root.exists():
        shutil.rmtree(root)
    stats = {}
    for set_name, mapping in PUBLIC.items():
        rule = FILTER.get(set_name)
        if rule is None:
            stats[set_name] = {'images': 0, 'boxes': 0, 'note': 'filtre: kullanılmıyor'}
            continue
        src = pathlib.Path('data/public') / set_name
        if not (src / 'data.yaml').exists():
            continue
        names = yaml.safe_load(open(src / 'data.yaml', encoding='utf-8'))['names']
        n_img = n_box = 0
        for img in sorted(src.rglob('images/*.jpg')):
            lab = img.parent.parent / 'labels' / f'{img.stem}.txt'
            if not lab.exists():
                continue
            with Image.open(img) as probe:
                w, h = probe.size
            keep, ign = [], []
            for line in lab.read_text(encoding='utf-8').splitlines():
                parts = line.split()
                if len(parts) != 5:  # poligon/segment satırları atlanır
                    continue
                c, x, y, bw, bh = int(parts[0]), *map(float, parts[1:])
                target = mapping.get(names[c], 'ignore')
                if target is None:
                    continue
                if target == 'ignore':
                    ign.append([(x - bw / 2) * w, (y - bh / 2) * h, (x + bw / 2) * w, (y + bh / 2) * h])
                else:
                    keep.append((IDX[target], x, y, bw, bh))
            if len(keep) < rule['min_boxes'] or (rule['color_only'] and is_gray(img)):
                continue
            stem = f'{set_name}_{n_img:05d}'
            masked_copy(img, root / 'train' / 'images' / f'{stem}.jpg', ign)
            write_labels(root / 'train' / 'labels' / f'{stem}.txt', keep)
            n_img += 1
            n_box += len(keep)
        stats[set_name] = {'images': n_img, 'boxes': n_box}
    ours_val = (OUT / 'ours' / 'val' / 'images').resolve()
    yaml.safe_dump({'path': str(root.resolve()), 'train': 'train/images', 'val': str(ours_val),
                    'names': dict(enumerate(CLASSES))},
                   open(root / 'data.yaml', 'w', encoding='utf-8'), allow_unicode=True, sort_keys=False)
    return stats


if __name__ == '__main__':
    # 'public' argümanıyla yalnız açık set yeniden kurulur (eğitim sürerken bizim sete dokunmamak için)
    only_public = 'public' in sys.argv[1:]
    ours = json.loads((OUT / 'build_report.json').read_text(encoding='utf-8'))['ours'] if only_public else build_ours()
    public = build_public()
    report = {'classes': CLASSES, 'ours': ours, 'public': public}
    (OUT / 'build_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({k: v for k, v in ours.items() if k != 'val_panos'}, ensure_ascii=False), public)
