"""Grounding DINO ile görünür pano fotoğraflarını ön-etiketler.

IS2 dosyalarını salt okunur açar, görünür fotoğrafı çıkarır, metin sorgularıyla
eleman kutuları bulur ve Label Studio'ya aktarılacak görev dosyası üretir.

Kullanım (.venv-ml ile):
    python tools/prelabel_gdino.py tests/fixtures/thermal/v1 --out prelabels/test-v1
"""

import argparse
import io
import json
import pathlib
import zipfile

import torch
from PIL import Image, ImageDraw, ImageFont
from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor

MODEL_ID = 'IDEA-Research/grounding-dino-base'

# Metin sorgusu → sınıf kodu (docs/eleman_envanteri.md). Aynı sınıfa birden çok ifade gidebilir.
PROMPTS = {
    'miniature circuit breaker': 'mcb',
    'residual current device': 'rcd',
    'molded case circuit breaker': 'mccb',
    'contactor': 'contactor',
    'thermal overload relay': 'overload_relay',
    'motor protection circuit breaker': 'mpcb',
    'relay': 'relay',
    'plc module': 'plc',
    'frequency inverter': 'vfd',
    'power supply': 'psu',
    'transformer': 'transformer',
    'fuse': 'fuse',
    'rotary switch': 'switch_disconnector',
    'terminal block': 'terminal_block',
    'busbar': 'busbar',
    'capacitor': 'capacitor',
    'fan': 'fan',
}
COLORS = ['#e6194b', '#3cb44b', '#4363d8', '#f58231', '#911eb4', '#42d4f4', '#f032e6',
          '#bfef45', '#469990', '#9A6324', '#800000', '#808000', '#000075', '#e6beff',
          '#ffe119', '#aaffc3', '#a9a9a9']


def visible_photo(path):
    with zipfile.ZipFile(path) as archive:
        name = next(n for n in archive.namelist()
                    if n.startswith('Images/Main/') and n.lower().endswith('.jpg'))
        return Image.open(io.BytesIO(archive.read(name))).convert('RGB')


def match_class(label):
    """Modelin döndürdüğü metni en uzun eşleşen sorguya bağlar."""
    label = label.strip().lower()
    hits = [p for p in PROMPTS if p in label or label in p]
    return PROMPTS[max(hits, key=len)] if hits else None


def detect(model, processor, image, device, box_threshold, text_threshold, chunk=1):
    # Çok sınıflı sorguda skorlar düşüyor; varsayılan olarak her sınıf ayrı sorgulanır.
    phrases, found = list(PROMPTS), []
    for i in range(0, len(phrases), chunk):
        text = '. '.join(phrases[i:i + chunk]) + '.'
        inputs = processor(images=image, text=text, return_tensors='pt').to(device)
        with torch.no_grad():
            outputs = model(**inputs)
        result = processor.post_process_grounded_object_detection(
            outputs, inputs.input_ids, threshold=box_threshold,
            text_threshold=text_threshold, target_sizes=[image.size[::-1]])[0]
        labels = result.get('text_labels', result.get('labels'))
        for box, score, label in zip(result['boxes'].tolist(), result['scores'].tolist(), labels):
            cls = match_class(label)
            if cls:
                found.append({'cls': cls, 'score': round(score, 3), 'xyxy': [round(v, 1) for v in box]})
    return nms(found)


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union else 0


def nms(items, limit=.6):
    """Farklı sorgulardan gelen çakışan kutulardan en yüksek skorluyu tutar."""
    kept = []
    for item in sorted(items, key=lambda d: -d['score']):
        if all(iou(item['xyxy'], k['xyxy']) < limit for k in kept):
            kept.append(item)
    return kept


def drop_huge(items, size, frac=.5):
    """Görüntünün yarısından büyük kutular genelde 'pano'nun kendisidir; ayıklanır."""
    w, h = size
    return [d for d in items if (d['xyxy'][2] - d['xyxy'][0]) * (d['xyxy'][3] - d['xyxy'][1]) < frac * w * h]


def overlay(image, items, path):
    canvas = image.copy()
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype('arial.ttf', 18)
    except OSError:
        font = ImageFont.load_default()
    classes = list(dict.fromkeys(PROMPTS.values()))
    for d in items:
        color = COLORS[classes.index(d['cls']) % len(COLORS)]
        draw.rectangle(d['xyxy'], outline=color, width=3)
        draw.text((d['xyxy'][0] + 3, d['xyxy'][1] + 2), f"{d['cls']} {d['score']:.2f}", fill=color, font=font)
    canvas.save(path, quality=85)


def ls_task(image_url, image, items):
    w, h = image.size
    results = [{
        'type': 'rectanglelabels', 'from_name': 'label', 'to_name': 'image',
        'original_width': w, 'original_height': h, 'score': d['score'],
        'value': {'x': 100 * d['xyxy'][0] / w, 'y': 100 * d['xyxy'][1] / h,
                  'width': 100 * (d['xyxy'][2] - d['xyxy'][0]) / w,
                  'height': 100 * (d['xyxy'][3] - d['xyxy'][1]) / h,
                  'rotation': 0, 'rectanglelabels': [d['cls']]},
    } for d in items]
    return {'data': {'image': image_url},
            'predictions': [{'model_version': f'{MODEL_ID}-zeroshot', 'result': results}]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=pathlib.Path)
    parser.add_argument('--out', type=pathlib.Path, required=True)
    parser.add_argument('--box-threshold', type=float, default=.25)
    parser.add_argument('--chunk', type=int, default=1, help='Tek sorgudaki sınıf sayısı')
    parser.add_argument('--only', nargs='*', help='Sadece bu IS2 adlarını işle (ör. IR_00777)')
    parser.add_argument('--text-threshold', type=float, default=.25)
    parser.add_argument('--document-root', type=pathlib.Path, default=pathlib.Path.cwd(),
                        help='Label Studio LOCAL_FILES_DOCUMENT_ROOT')
    args = parser.parse_args()

    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    processor = AutoProcessor.from_pretrained(MODEL_ID)
    model = AutoModelForZeroShotObjectDetection.from_pretrained(MODEL_ID).to(device).eval()

    images_dir, review_dir = args.out / 'images', args.out / 'review'
    images_dir.mkdir(parents=True, exist_ok=True)
    review_dir.mkdir(parents=True, exist_ok=True)
    tasks, summary = [], {}
    for path in sorted(args.root.rglob('*.IS2')):
        if args.only and path.stem not in args.only:
            continue
        code = path.parent.name
        stem = f'{code}_{path.stem}'
        image = visible_photo(path)
        image_path = images_dir / f'{stem}.jpg'
        image.save(image_path, quality=92)
        items = drop_huge(detect(model, processor, image, device, args.box_threshold, args.text_threshold, args.chunk), image.size)
        overlay(image, items, review_dir / f'{stem}.jpg')
        rel = image_path.resolve().relative_to(args.document_root.resolve()).as_posix()
        tasks.append(ls_task(f'/data/local-files/?d={rel}', image, items))
        for d in items:
            summary[d['cls']] = summary.get(d['cls'], 0) + 1
        print(f'{stem}: {len(items)} kutu')

    (args.out / 'labelstudio_tasks.json').write_text(json.dumps(tasks, ensure_ascii=False, indent=1), encoding='utf-8')
    print('Sınıf sayıları:', dict(sorted(summary.items(), key=lambda kv: -kv[1])))


if __name__ == '__main__':
    main()
