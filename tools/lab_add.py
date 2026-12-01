"""Etiket dosyasına kayıt ekler; dosyayı satır başına bir görüntü olacak şekilde yazar."""
import json, sys, pathlib
p = pathlib.Path('labels/train-v1/claude_labels.json')
d = json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
d.update(json.loads(sys.stdin.buffer.read().decode('utf-8')))
lines = [f' {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}' for k, v in sorted(d.items())]
p.write_text('{\n' + ',\n'.join(lines) + '\n}\n', encoding='utf-8')
print(len(d), 'kayıt;', sum(1 for v in d.values() if v['status'] == 'done'), 'done')
