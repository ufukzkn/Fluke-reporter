"""Grup kutularını tekil kutulara böler (group_crops.py çıktısıyla birlikte kullanılır).

stdin JSON: {"<görüntü öneki>": {"<grup idx>": karar}}
karar:
  {"accept": [1, 3, "5:mcb"], "add": [{"cls","xyxy"}], "keep": "<neden>"}  (alanlar isteğe bağlı)
  - accept: proposals.json'daki model önerileri (1 tabanlı); "k:sınıf" ile sınıf düzeltilir
  - add: elle eklenen tekil kutular
  - keep: verilirse grup kutusu `group_reason` ile kalır (ör. kısmen bölünüp kalan alan için)
  Grup kutusu, keep verilmedikçe silinir. Tekil kutular conf=low, note="grup bölme" ile eklenir.
Kullanım: python tools/split_groups.py <labels.json> <proposals.json>
"""
import json
import pathlib
import sys


def main():
    lab, prop = pathlib.Path(sys.argv[1]), json.loads(pathlib.Path(sys.argv[2]).read_text(encoding='utf-8'))
    d = json.loads(lab.read_text(encoding='utf-8'))
    dec = json.loads(sys.stdin.buffer.read().decode('utf-8'))
    stats = {'gruplar': 0, 'tekil': 0, 'kalan_grup': 0}
    for prefix, groups in dec.items():
        name = next(k for k in d if k.startswith(prefix))
        boxes = d[name]['boxes']
        drop, new = set(), []
        for gi, k in groups.items():
            gi_i = int(gi)
            g = boxes[gi_i - 1]
            assert g.get('group') or g['cls'] == 'device_row', f'{name} #{gi} grup değil'
            stats['gruplar'] += 1
            plist = prop.get(name, {}).get(gi, [])
            for a in k.get('accept', []):
                idx, cls = (a.split(':') + [None])[:2] if isinstance(a, str) else (a, None)
                p = plist[int(idx) - 1]
                new.append({'cls': cls or p['cls'], 'xyxy': p['xyxy'], 'conf': 'low',
                            'note': f'grup bölme (model {p["score"]}) | Claude onayı'})
            if k.get('n'):
                n_parts = int(k['n'])
                horiz = (g['xyxy'][2] - g['xyxy'][0]) >= (g['xyxy'][3] - g['xyxy'][1]) if k.get('dir') is None else k['dir'] == 'h'
                fr = k.get('span', [0, 1])
                gx0, gy0, gx1, gy1 = g['xyxy']
                for j in range(n_parts):
                    a = fr[0] + (fr[1] - fr[0]) * j / n_parts
                    b2 = fr[0] + (fr[1] - fr[0]) * (j + 1) / n_parts
                    xy = ([round(gx0 + (gx1 - gx0) * a), gy0, round(gx0 + (gx1 - gx0) * b2), gy1] if horiz else
                          [gx0, round(gy0 + (gy1 - gy0) * a), gx1, round(gy0 + (gy1 - gy0) * b2)])
                    new.append({'cls': k['cls'], 'xyxy': xy, 'conf': 'low', 'note': f'grup bölme eşit {n_parts} | Claude'})
                stats['tekil'] += n_parts
            for b in k.get('add', []):
                new.append({'cls': b['cls'], 'xyxy': b['xyxy'], 'conf': 'low', 'note': 'grup bölme | Claude elle'})
            stats['tekil'] += len(k.get('accept', [])) + len(k.get('add', []))
            if k.get('keep'):
                g['group_reason'] = k['keep']
                if k.get('keep_xyxy'):
                    g['xyxy'] = k['keep_xyxy']
                stats['kalan_grup'] += 1
            else:
                drop.add(gi_i)
        d[name]['boxes'] = [b for i, b in enumerate(boxes, 1) if i not in drop] + new
    lines = [f' {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}' for k, v in sorted(d.items())]
    lab.write_text('{\n' + ',\n'.join(lines) + '\n}\n', encoding='utf-8')
    print(stats)


if __name__ == '__main__':
    main()
