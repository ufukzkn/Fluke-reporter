"""Etiket dosyasına elle düzeltme uygular (Claude görsel incelemesi sonrası).

stdin JSON: {"<görüntü öneki>": {"set": {"<idx>": {"cls"?, "xyxy"?, "group"?, "uncertain"?}}, "del": [idx], "add": [{"cls","xyxy"}], "status"?, "note"?}}
idx 1 tabanlı, dosyadaki MEVCUT sıraya göre. Sıra: set → del → add (eklenenler sona).
Değişen/eklenen kutulara note'a " | Claude düzeltme (<tarih>)" eklenir. Önce <labels>.bak yedeği alınır (yoksa).
Kullanım: python tools/edit_labels.py <labels.json> < edits.json
"""
import json
import pathlib
import shutil
import sys

TAG = ' | Claude düzeltme (12.2026)'


def main():
    lab = pathlib.Path(sys.argv[1])
    bak = lab.with_suffix('.json.bak')
    if not bak.exists():
        shutil.copy(lab, bak)
    d = json.loads(lab.read_text(encoding='utf-8'))
    ed = json.loads(sys.stdin.buffer.read().decode('utf-8'))
    n = {'set': 0, 'del': 0, 'add': 0}
    for prefix, k in ed.items():
        names = [x for x in d if x.startswith(prefix)]
        assert len(names) == 1, (prefix, names)
        e = d[names[0]]
        boxes = e['boxes']
        for i, ch in k.get('set', {}).items():
            b = boxes[int(i) - 1]
            for f in ('cls', 'xyxy'):
                if f in ch:
                    b[f] = ch[f]
            for f in ('group', 'uncertain'):
                if f in ch:
                    if ch[f]:
                        b[f] = True
                    else:
                        b.pop(f, None)
            b['note'] = b.get('note', '') + TAG
            n['set'] += 1
        for f in ('status', 'note'):
            if f in k:
                e[f] = k[f]
        dels = {int(i) for i in k.get('del', [])}
        e['boxes'] = [b for j, b in enumerate(boxes, 1) if j not in dels]
        n['del'] += len(dels)
        for a in k.get('add', []):
            nb = {'cls': a['cls'], 'xyxy': a['xyxy'], 'conf': a.get('conf', 'low'), 'note': 'Claude eklendi' + TAG}
            for f in ('group', 'uncertain'):
                if a.get(f):
                    nb[f] = True
            e['boxes'].append(nb)
            n['add'] += 1
    lines = [f' {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}' for k, v in sorted(d.items())]
    lab.write_text('{\n' + ',\n'.join(lines) + '\n}\n', encoding='utf-8')
    print(n)


if __name__ == '__main__':
    main()
