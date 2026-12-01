"""Etiket dosyasındaki bir görüntüye yama uygular.
stdin JSON: {"file": "...json", "name_prefix": "00_", "delete": [idx...], "relabel": {"idx": "cls"},
             "group": [idx...], "move": {"idx": [x0,y0,x1,y1]}, "add": [box...], "note": "..."}
İndeksler 1 tabanlıdır ve yama öncesi sıraya göredir."""
import json, sys, pathlib
p = json.loads(sys.stdin.buffer.read().decode('utf-8'))
f = pathlib.Path(p['file']); d = json.loads(f.read_text(encoding='utf-8'))
name = next(k for k in d if k.startswith(p['name_prefix']))
boxes = d[name]['boxes']
for i, c in p.get('relabel', {}).items(): boxes[int(i)-1]['cls'] = c; boxes[int(i)-1]['note'] += ' | Claude: sınıf düzeltildi'
for i in p.get('group', []): boxes[i-1]['group'] = True
for i, b in p.get('move', {}).items(): boxes[int(i)-1]['xyxy'] = b; boxes[int(i)-1]['note'] += ' | Claude: kutu düzeltildi'
keep = [b for i, b in enumerate(boxes, 1) if i not in set(p.get('delete', []))]
keep += p.get('add', [])
d[name]['boxes'] = keep
d[name]['note'] = p.get('note', d[name]['note'])
d[name]['status'] = p.get('status', 'done')
lines = [f' {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}' for k, v in sorted(d.items())]
f.write_text('{\n' + ',\n'.join(lines) + '\n}\n', encoding='utf-8')
print(name, len(keep))
