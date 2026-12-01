"""uncertain_sheet.py index'ine göre kararları uygular. stdin: {"<id>": "cls" | "ok"}  ("ok" = sınıf aynı, belirsizlik kalkar)"""
import json, pathlib, sys
idx = {str(it['id']): it for it in json.loads(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8'))}
dec = json.loads(sys.stdin.buffer.read().decode('utf-8'))
files = {}
for k, v in dec.items():
    it = idx[k]
    d = files.setdefault(it['src'], json.loads(pathlib.Path(it['src']).read_text(encoding='utf-8')))
    b = d[it['name']]['boxes'][it['box_idx'] - 1]
    assert b['xyxy'] == it['xyxy'], k
    b.pop('uncertain', None)
    if v != 'ok':
        b['cls'] = v
    b['note'] = b.get('note', '') + ' | Claude belirsizlik incelemesi (12.2026)'
for src, d in files.items():
    lines = [f' {json.dumps(a, ensure_ascii=False)}: {json.dumps(b, ensure_ascii=False)}' for a, b in sorted(d.items())]
    pathlib.Path(src).write_text('{\n' + ',\n'.join(lines) + '\n}\n', encoding='utf-8')
print(len(dec), 'karar uygulandı')
