"""Toplu yama: stdin'de {önek: yama} sözlüğü; her yama lab_patch biçiminde. Dosya: labels/train-v2."""
import json, subprocess, sys
patches = json.loads(sys.stdin.buffer.read().decode('utf-8'))
for prefix, p in patches.items():
    p.setdefault('file', __import__('os').environ.get('LABELS', 'labels/train-v2/claude_labels.json'))
    p['name_prefix'] = prefix
    subprocess.run([sys.executable, '-X', 'utf8', 'tools/lab_patch.py'], input=json.dumps(p, ensure_ascii=False).encode('utf-8'))
