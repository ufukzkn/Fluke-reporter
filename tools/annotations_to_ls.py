"""Önceki oturumun görsel işaretlerini (annotations.json) Label Studio ön-etiketine çevirir.

annotations.json'daki kutular 640×480 görünür kareye göre verilmiştir. Label Studio
yüzde koordinat kullandığı için ölçek bağımsızdır. Türkçe adlar sınıf kodlarına eşlenir;
anlamı belirsiz olanlar 'unknown' olur ve etiketlemede düzeltilir.

Kullanım (.venv-ml ile, repo kökünden):
    python tools/annotations_to_ls.py tests/fixtures/thermal/v1 --out prelabels/test-v1
"""

import argparse
import io
import json
import pathlib
import zipfile

from PIL import Image

# docs/eleman_envanteri.md sınıf listesi + 'unknown'
CLASSES = ['mcb', 'rcd', 'mccb', 'acb', 'contactor', 'overload_relay', 'mpcb', 'relay',
           'special_relay', 'plc', 'vfd', 'soft_starter', 'psu', 'transformer', 'fuse',
           'switch_disconnector', 'terminal_block', 'busbar', 'capacitor', 'reactive_relay',
           'fan', 'brake_resistor', 'socket', 'current_transformer', 'unknown']

TR_TO_CLASS = {
    'Kontaktör': 'contactor',
    'Klemens grubu': 'terminal_block', 'Klemens': 'terminal_block',
    'Sürücü': 'vfd',
    'Otomatik sigorta': 'mcb', 'Otomatik sigorta grubu': 'mcb',
    'Döner motor koruma şalteri': 'mpcb', 'Motor koruma şalteri': 'mpcb',
    'Vidalı sigorta yuvası': 'fuse', 'Çok kutuplu sigortalı ayırıcı': 'fuse',
    'Tak-çıkar arayüz rölesi': 'relay', 'Arayüz rölesi grubu': 'relay',
    'Arayüz rölesi': 'relay', 'Röle': 'relay',
    'Kompakt şalter (MCCB)': 'mccb', 'Kompakt şalter': 'mccb',
    'Kontrol trafosu': 'transformer',
    'Zaman rölesi': 'special_relay', 'Emniyet rölesi': 'special_relay',
    'Kaçak akım koruma şalteri': 'rcd',
    'Güç kaynağı': 'psu',
    'PLC/I/O modülü': 'plc', 'PLC': 'plc',
    'Faz kontrol rölesi': 'special_relay',
    'Yaskawa V1000 sürücü': 'vfd',
    'Döner ayırıcı': 'switch_disconnector',
    'Pano fanı/filtre ızgarası': 'fan', 'Pano fanı': 'fan',
    'Fren direnci': 'brake_resistor',
}
# Tespit edilmeyecek arka plan nesneleri
SKIP = {'Kablo kanalı', 'Endüstriyel priz kapağı'}


def label_config():
    labels = '\n'.join(f'    <Label value="{c}"/>' for c in CLASSES)
    return f'<View>\n  <Image name="image" value="$image" zoom="true" zoomControl="true"/>\n' \
           f'  <RectangleLabels name="label" toName="image">\n{labels}\n  </RectangleLabels>\n' \
           f'  <TextArea name="note" toName="image" placeholder="Not (isteğe bağlı)" editable="true" perRegion="true"/>\n</View>\n'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=pathlib.Path)
    parser.add_argument('--out', type=pathlib.Path, required=True)
    parser.add_argument('--document-root', type=pathlib.Path, default=pathlib.Path.cwd())
    args = parser.parse_args()

    data = json.loads((args.root / 'annotations.json').read_text(encoding='utf-8'))
    frame = data['frame_reference']
    fw, fh = frame['width'], frame['height']
    images_dir = args.out / 'images'
    images_dir.mkdir(parents=True, exist_ok=True)

    tasks, counts, unknown = [], {}, {}
    for capture in data['captures']:
        path = args.root / capture['path']
        code = path.parent.name
        image_path = images_dir / f'{code}_{path.stem}.jpg'
        with zipfile.ZipFile(path) as archive:
            name = next(n for n in archive.namelist()
                        if n.startswith('Images/Main/') and n.lower().endswith('.jpg'))
            image = Image.open(io.BytesIO(archive.read(name))).convert('RGB')
        if not image_path.exists():
            image.save(image_path, quality=92)
        w, h = image.size
        results = []
        for region in capture.get('visible_regions', []):
            label = region['label']
            if label in SKIP:
                continue
            cls = TR_TO_CLASS.get(label, 'unknown')
            if cls == 'unknown':
                unknown[label] = unknown.get(label, 0) + 1
            counts[cls] = counts.get(cls, 0) + 1
            x0, y0, x1, y1 = region['xyxy']
            rid = f"{path.stem}_{region['id']}"
            results.append({
                'id': rid, 'type': 'rectanglelabels', 'from_name': 'label', 'to_name': 'image',
                'original_width': w, 'original_height': h,
                'value': {'x': 100 * x0 / fw, 'y': 100 * y0 / fh, 'width': 100 * (x1 - x0) / fw,
                          'height': 100 * (y1 - y0) / fh, 'rotation': 0, 'rectanglelabels': [cls]},
            })
            # Kaynak Türkçe ad ve onay durumu bölge notu olarak taşınır
            results.append({
                'id': rid, 'type': 'textarea', 'from_name': 'note', 'to_name': 'image',
                'value': {'x': 100 * x0 / fw, 'y': 100 * y0 / fh, 'width': 100 * (x1 - x0) / fw,
                          'height': 100 * (y1 - y0) / fh, 'rotation': 0,
                          'text': [f"{label} ({region.get('status', '')})"]},
            })
        rel = image_path.resolve().relative_to(args.document_root.resolve()).as_posix()
        tasks.append({'data': {'image': f'/data/local-files/?d={rel}', 'is2': capture['path'],
                               'sha256': capture['sha256'], 'pano': code},
                      'predictions': [{'model_version': 'claude-visual-v1-rev2', 'result': results}]})

    (args.out / 'labelstudio_tasks_claude.json').write_text(
        json.dumps(tasks, ensure_ascii=False, indent=1), encoding='utf-8')
    (args.out / 'label_config.xml').write_text(label_config(), encoding='utf-8')
    print('Sınıf sayıları:', dict(sorted(counts.items(), key=lambda kv: -kv[1])))
    print('unknown kaynakları:', unknown)


if __name__ == '__main__':
    main()
