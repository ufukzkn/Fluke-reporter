"""Satır kararlarını biriktirir ve uygular.
stdin: {"<sayfa id>": karar}  (karar = split_groups biçimi; "keep" için {"keep": "neden"})
Kararlar labels/train-v*/manual_split_decisions.json'a eklenir, sonra split_labels.auto.json'dan
yeniden split_labels.json üretilir (indeks kayması olmaz).
Kullanım: python tools/row_dec.py <sheets/index.json> <dr_v klasörlerinin kökü>
"""
import json, pathlib, subprocess, sys
idx = {str(x['id']): x for x in json.load(open(sys.argv[1], encoding='utf-8'))}
root = pathlib.Path(sys.argv[2])
new = json.loads(sys.stdin.buffer.read().decode('utf-8'))
touched = set()
for k, dec in new.items():
    it = idx[k]
    p = pathlib.Path(f"labels/train-v{it['set']}/manual_split_decisions.json")
    d = json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
    d.setdefault(it['image'], {})[str(it['g'])] = dec
    p.write_text(json.dumps(d, ensure_ascii=False, indent=0), encoding='utf-8')
    touched.add(it['set'])
for s in sorted(touched):
    lab = pathlib.Path(f'labels/train-v{s}')
    (lab / 'split_labels.json').write_text((lab / 'split_labels.auto.json').read_text(encoding='utf-8'), encoding='utf-8')
    dec = (lab / 'manual_split_decisions.json').read_text(encoding='utf-8')
    r = subprocess.run([sys.executable, '-X', 'utf8', 'tools/split_groups.py', str(lab / 'split_labels.json'),
                        str(root / f'dr_v{s}' / 'proposals.json')], input=dec.encode('utf-8'), capture_output=True)
    print(f'v{s}', r.stdout.decode('utf-8').strip(), r.stderr.decode('utf-8')[-300:])
