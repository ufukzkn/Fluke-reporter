"""pred_sheet index'ine göre kararlar: stdin {"<id>": "ok" | "<sınıf>" | "unc"}; ok=tahmini etiket olarak ekle,
<sınıf>=o sınıfla ekle, unc=belirsiz (yok sayılan) olarak ekle. Listede olmayanlar eklenmez."""
import json, pathlib, sys
idx = {str(it['id']): it for it in json.loads(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8'))}
dec = json.loads(sys.stdin.buffer.read().decode('utf-8')); files = {}
for k, v in dec.items():
    it = idx[k]; d = files.setdefault(it['src'], json.loads(pathlib.Path(it['src']).read_text(encoding='utf-8')))
    b = {'cls': it['cls'] if v in ('ok', 'unc') else v, 'xyxy': it['xyxy'], 'conf': 'low',
         'note': f"eksik etiket: model {it['score']} | Claude onayı (12.2026)"}
    if v == 'unc': b['uncertain'] = True
    d[it['name']]['boxes'].append(b)
for src, d in files.items():
    lines = [f' {json.dumps(a, ensure_ascii=False)}: {json.dumps(x, ensure_ascii=False)}' for a, x in sorted(d.items())]
    pathlib.Path(src).write_text('{\n' + ',\n'.join(lines) + '\n}\n', encoding='utf-8')
print(len(dec), 'eklendi')
