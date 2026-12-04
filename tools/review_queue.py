"""Tam etiket gözden geçirme kuyruğu (04.12.2026).

Tüm done eğitim karelerini (train-v1..v47) eksik cihaz için gözden geçirme sırası. İlerleme: labels/review_full.json.
Öncelik: kondansatörlü veya >=12 kutulu kareler (kör denetimde eksiklerin çoğu burada), sonra kalanlar.

  PY tools/review_queue.py next 10      → sıradaki 10 kare: "v<parti> <görüntü adı>"
  PY tools/review_queue.py done v12 <ad> [v12 <ad> ...] → işaretle
  PY tools/review_queue.py stat         → ilerleme
"""
import json, pathlib, re, sys, glob

P = pathlib.Path('labels/review_full.json')


def lab_file(v):
    return pathlib.Path(f'labels/train-v{v}/split_labels.json' if v <= 4 else f'labels/train-v{v}/claude_labels.json')


def queue():
    items = []
    for v in range(1, 48):
        f = lab_file(v)
        if not f.exists():
            continue
        for n, e in json.load(open(f, encoding='utf-8')).items():
            if e['status'] != 'done':
                continue
            cs = [b['cls'] for b in e['boxes']]
            pri = 0 if ('capacitor' in cs or len(cs) >= 12) else 1
            items.append((pri, v, n))
    items.sort()
    return items


def main():
    st = json.load(open(P, encoding='utf-8')) if P.exists() else {}
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'stat'
    if cmd == 'next':
        k = int(sys.argv[2]) if len(sys.argv) > 2 else 10
        out = [(v, n) for _, v, n in queue() if f'v{v}/{n}' not in st][:k]
        for v, n in out:
            print(f'v{v} {n}')
    elif cmd == 'done':
        a = sys.argv[2:]
        for i in range(0, len(a), 2):
            st[f'{a[i]}/{a[i + 1]}'] = 1
        P.write_text(json.dumps(st, ensure_ascii=False, indent=0), encoding='utf-8')
        print('işaretlendi', len(a) // 2, 'toplam', len(st))
    else:
        q = queue()
        print('gözden geçirilen', len(st), '/', len(q), '| öncelikli kalan',
              sum(1 for p, v, n in q if p == 0 and f'v{v}/{n}' not in st))


if __name__ == '__main__':
    main()
