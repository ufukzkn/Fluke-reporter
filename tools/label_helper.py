"""Claude'un görsel etiketleme yardımcısı.

grid   : fotoğrafın üstüne piksel ızgarası çizer (koordinat okumak için)
crop   : bir bölgeyi büyütülmüş ve ızgaralı olarak keser
check  : etiket dosyasındaki kutuları fotoğrafa çizer (doğrulama)
export : etiket dosyasını Label Studio görevlerine (predictions) çevirir

Etiket dosyası biçimi (labels/train-v1/claude_labels.json):
{"<görüntü adı>": {"status": "done|skip", "note": "...",
                   "boxes": [{"cls": "contactor", "xyxy": [x0, y0, x1, y1], "conf": "high|low", "note": "..."}]}}
Koordinatlar orijinal görünür fotoğraf pikselidir (1280×960).
"""

import argparse
import json
import pathlib

from PIL import Image, ImageDraw, ImageFont

CLASSES = ['mcb', 'rcd', 'mccb', 'acb', 'contactor', 'overload_relay', 'mpcb', 'relay',
           'special_relay', 'plc', 'vfd', 'soft_starter', 'psu', 'transformer', 'fuse',
           'switch_disconnector', 'terminal_block', 'busbar', 'capacitor', 'reactive_relay',
           'fan', 'brake_resistor', 'socket', 'current_transformer', 'unknown']
COLORS = ['#e6194b', '#3cb44b', '#4363d8', '#f58231', '#911eb4', '#42d4f4', '#f032e6',
          '#bfef45', '#469990', '#9A6324', '#ff4500', '#808000', '#1e90ff', '#e6beff',
          '#ffe119', '#aaffc3', '#00ced1', '#ff8c00', '#8b008b', '#7fff00', '#a9a9a9',
          '#dc143c', '#00ff7f', '#ff69b4', '#ffffff']


def font(size):
    try:
        return ImageFont.truetype('arial.ttf', size)
    except OSError:
        return ImageFont.load_default()


def draw_grid(image, step, offset=(0, 0), scale=1.0):
    draw = ImageDraw.Draw(image)
    w, h = image.size
    f = font(14)
    ox, oy = offset
    first_x = (ox // step + 1) * step if ox % step else ox
    first_y = (oy // step + 1) * step if oy % step else oy
    for gx in range(first_x, ox + int(w / scale) + 1, step):
        x = (gx - ox) * scale
        draw.line([(x, 0), (x, h)], fill=(255, 255, 0), width=1)
        draw.text((x + 2, 2), str(gx), fill=(255, 255, 0), font=f, stroke_width=2, stroke_fill='black')
    for gy in range(first_y, oy + int(h / scale) + 1, step):
        y = (gy - oy) * scale
        draw.line([(0, y), (w, y)], fill=(0, 255, 255), width=1)
        draw.text((2, y + 2), str(gy), fill=(0, 255, 255), font=f, stroke_width=2, stroke_fill='black')
    return image


def cmd_grid(args):
    image = Image.open(args.image).convert('RGB')
    draw_grid(image, args.step).save(args.out, quality=90)


def cmd_crop(args):
    image = Image.open(args.image).convert('RGB')
    x0, y0, x1, y1 = args.box
    part = image.crop((x0, y0, x1, y1))
    scale = args.width / (x1 - x0)
    part = part.resize((args.width, int((y1 - y0) * scale)), Image.Resampling.LANCZOS)
    draw_grid(part, args.step, (x0, y0), scale).save(args.out, quality=90)


def draw_boxes(image, boxes):
    draw = ImageDraw.Draw(image)
    f = font(15)
    for i, b in enumerate(boxes, 1):
        color = COLORS[CLASSES.index(b['cls'])]
        dash = b.get('conf') == 'low'
        draw.rectangle(b['xyxy'], outline=color, width=2 if dash else 3)
        tag = f"{i}:{b['cls']}{'?' if dash else ''}"
        draw.text((b['xyxy'][0] + 3, b['xyxy'][1] + 1), tag, fill=color, font=f, stroke_width=2, stroke_fill='black')
    return image


def cmd_check(args):
    labels = json.loads(args.labels.read_text(encoding='utf-8'))
    # Windows kabuğunda Türkçe karakterli ad bozulabildiği için önek de kabul edilir (ör. "128_")
    name = args.name if args.name in labels else next(k for k in labels if k.startswith(args.name.split('_')[0] + '_'))
    entry = labels[name]
    image = Image.open(args.images / name).convert('RGB')
    draw_boxes(image, entry.get('boxes', [])).save(args.out, quality=90)


def cmd_export(args):
    labels = json.loads(args.labels.read_text(encoding='utf-8'))
    tasks_in = json.loads(args.tasks.read_text(encoding='utf-8'))
    by_name = {t['data']['image'].rsplit('/', 1)[-1]: t for t in tasks_in}
    out, counts = [], {}
    for name, entry in labels.items():
        task = json.loads(json.dumps(by_name[name]))
        task['data']['claude_status'] = entry.get('status', '')
        task['data']['claude_note'] = entry.get('note', '')
        w, h = Image.open(args.images / name).size
        results = []
        for i, b in enumerate(entry.get('boxes', []), 1):
            if b['cls'] not in CLASSES:
                raise SystemExit(f'{name}: bilinmeyen sınıf {b["cls"]}')
            x0, y0, x1, y1 = b['xyxy']
            value = {'x': 100 * x0 / w, 'y': 100 * y0 / h, 'width': 100 * (x1 - x0) / w,
                     'height': 100 * (y1 - y0) / h, 'rotation': 0}
            rid = f'{pathlib.Path(name).stem}_{i}'
            results.append({'id': rid, 'type': 'rectanglelabels', 'from_name': 'label', 'to_name': 'image',
                            'original_width': w, 'original_height': h,
                            'value': {**value, 'rectanglelabels': [b['cls']]}})
            note = ('DOĞRULANMADI. ' if b.get('conf') == 'low' else '') + b.get('note', '')
            if note.strip():
                results.append({'id': rid, 'type': 'textarea', 'from_name': 'note', 'to_name': 'image',
                                'original_width': w, 'original_height': h,
                                'value': {**value, 'text': [note.strip()]}})
            counts[b['cls']] = counts.get(b['cls'], 0) + 1
        task['predictions'] = [{'model_version': 'claude-visual-train-v1', 'result': results}]
        out.append(task)
    args.out.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    print(len(out), 'görev;', dict(sorted(counts.items(), key=lambda kv: -kv[1])))


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(required=True)
    p = sub.add_parser('grid'); p.set_defaults(func=cmd_grid)
    p.add_argument('image', type=pathlib.Path); p.add_argument('out', type=pathlib.Path)
    p.add_argument('--step', type=int, default=80)
    p = sub.add_parser('crop'); p.set_defaults(func=cmd_crop)
    p.add_argument('image', type=pathlib.Path); p.add_argument('out', type=pathlib.Path)
    p.add_argument('--box', type=int, nargs=4, required=True)
    p.add_argument('--width', type=int, default=1100); p.add_argument('--step', type=int, default=20)
    p = sub.add_parser('check'); p.set_defaults(func=cmd_check)
    p.add_argument('labels', type=pathlib.Path); p.add_argument('images', type=pathlib.Path)
    p.add_argument('name'); p.add_argument('out', type=pathlib.Path)
    p = sub.add_parser('export'); p.set_defaults(func=cmd_export)
    p.add_argument('labels', type=pathlib.Path); p.add_argument('images', type=pathlib.Path)
    p.add_argument('tasks', type=pathlib.Path); p.add_argument('out', type=pathlib.Path)
    args = parser.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
