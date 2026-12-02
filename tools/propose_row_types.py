"""device_row kutularına tür önerir (mcb_row, relay_row …) ve inceleme sayfaları üretir.

Her device_row kutusunun içinde (merkezi kutuda kalan) model tahminleri sayılır. Tekil sınıflardan biri
tahminlerin en az %60'ı ve en az 2 tahminse öneri <sınıf>_row, değilse device_row kalır.
Çıktı: <out>/proposals.json  ({"etiket dosyası": {"görüntü": {"kutu no (1 tabanlı)": öneri}}}) ve <out>/sheet_NN.jpg.
Uygulama ayrı: tools/apply_row_types.py (inceleme sonrası).
Kullanım: python tools/propose_row_types.py <ağırlık> <out>
"""
import collections
import json
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

ROWABLE = {'mcb': 'mcb_row', 'rcd': 'rcd_row', 'mpcb': 'mpcb_row', 'contactor': 'contactor_row',
           'relay': 'relay_row', 'fuse': 'fuse_row'}


def sources():
    for i in range(1, 30):
        d = pathlib.Path(f'labels/train-v{i}')
        f = d / ('split_labels.json' if i <= 4 else 'claude_labels.json')
        if f.exists():
            yield f, pathlib.Path(f'prelabels/train-v{i}/images')


def main():
    from ultralytics import YOLO
    model = YOLO(sys.argv[1]); out = pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
    font = ImageFont.truetype('arial.ttf', 15)
    props, crops, stats = {}, [], collections.Counter()
    for lab, imgdir in sources():
        d = json.loads(lab.read_text(encoding='utf-8'))
        for name, e in d.items():
            rows = [(i, b) for i, b in enumerate(e['boxes'], 1) if b['cls'] == 'device_row']
            if e['status'] != 'done' or not rows or not (imgdir / name).exists():
                continue
            img = Image.open(imgdir / name).convert('RGB')
            r = model.predict(img, imgsz=960, conf=0.25, verbose=False)[0]
            preds = [(model.names[int(c)], b) for c, b in zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist())]
            for i, b in rows:
                x0, y0, x1, y1 = b['xyxy']
                inside = collections.Counter(c for c, p in preds if c in ROWABLE and x0 <= (p[0] + p[2]) / 2 <= x1
                                             and y0 <= (p[1] + p[3]) / 2 <= y1)
                tot = sum(inside.values()); top = inside.most_common(1)
                prop = ROWABLE[top[0][0]] if top and top[0][1] >= 2 and top[0][1] / tot >= .6 else 'device_row'
                stats[prop] += 1
                props.setdefault(str(lab), {}).setdefault(name, {})[str(i)] = prop
                pad = 12
                c = img.crop((max(0, x0 - pad), max(0, y0 - pad), min(img.width, x1 + pad), min(img.height, y1 + pad)))
                c.thumbnail((300, 160))
                crops.append((len(crops), prop, dict(inside), c, f'{lab.parent.name}:{name[:4]}#{i}'))
    (out / 'proposals.json').write_text(json.dumps(props, ensure_ascii=False, indent=1), encoding='utf-8')
    index = {}
    for s in range(0, len(crops), 24):
        sheet = Image.new('RGB', (4 * 310, 6 * 200), (30, 30, 30)); dr = ImageDraw.Draw(sheet)
        for j, (k, prop, inside, c, ref) in enumerate(crops[s:s + 24]):
            x, y = (j % 4) * 310, (j // 4) * 200
            sheet.paste(c, (x + 5, y + 34))
            dr.text((x + 5, y + 2), f'{k} {prop}', fill=(255, 230, 80), font=font)
            dr.text((x + 5, y + 18), ' '.join(f'{a}:{n}' for a, n in inside.items())[:40], fill=(200, 200, 200), font=font)
            index[k] = ref
        sheet.save(out / f'sheet_{s // 24:02d}.jpg', quality=85)
    (out / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=0), encoding='utf-8')
    print(len(crops), 'device_row kutusu', dict(stats), '| sayfa', (len(crops) + 23) // 24)


if __name__ == '__main__':
    main()
