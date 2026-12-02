"""propose_row_types.py çıktısını inceleme kararlarıyla birlikte etiketlere uygular.

Kararlar: labels/row_types_decisions.json  {"<kırpıntı no>": "<sınıf>" | "uncertain" | "delete" | "ok"}
  - "ok" ya da kararı olmayan kırpıntı: öneri (proposals.json) olduğu gibi uygulanır
  - "<sınıf>": o sınıf (örn. "mcb_row", "capacitor_row", "device_row" ya da tekil bir sınıf)
  - "uncertain": kutu device_row + uncertain olur (eğitimde maskelenir)
  - "delete": kutu silinir
Sıra kutularındaki eski uncertain işareti kaldırılır (kural: sıra kutuları kesin verilir).
Yalnız incelenen kırpıntılar uygulanır: --upto N verilirse 0..N arası.
Kullanım: python tools/apply_row_types.py prelabels/row_types [--upto N] [--dry]
"""
import argparse
import json
import pathlib
import shutil

VALID_ROW = {'device_row', 'mcb_row', 'rcd_row', 'mpcb_row', 'contactor_row', 'relay_row', 'fuse_row', 'capacitor_row'}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dir', type=pathlib.Path)
    ap.add_argument('--upto', type=int, default=None)
    ap.add_argument('--dry', action='store_true')
    a = ap.parse_args()
    props = json.loads((a.dir / 'proposals.json').read_text(encoding='utf-8'))
    index = json.loads((a.dir / 'index.json').read_text(encoding='utf-8'))
    dec_f = pathlib.Path('labels/row_types_decisions.json')
    dec = json.loads(dec_f.read_text(encoding='utf-8')) if dec_f.exists() else {}
    # index: kırpıntı no -> "train-vN:NNN_#i"; proposals: dosya -> görüntü -> kutu no -> öneri
    ref2k = {v: int(k) for k, v in index.items()}
    changes = {}
    for lab, imgs in props.items():
        part = pathlib.Path(lab).parent.name
        for name, boxes in imgs.items():
            for i, prop in boxes.items():
                k = ref2k[f'{part}:{name[:4]}#{i}']
                if a.upto is not None and k > a.upto:
                    continue
                d = dec.get(str(k), 'ok')
                changes.setdefault(lab, {}).setdefault(name, {})[int(i)] = prop if d == 'ok' else d
    n = 0
    for lab, imgs in changes.items():
        p = pathlib.Path(lab); data = json.loads(p.read_text(encoding='utf-8'))
        for name, boxes in imgs.items():
            e = data[name]; keep = []
            for i, b in enumerate(e['boxes'], 1):
                if i in boxes:
                    assert b['cls'] == 'device_row', f'{lab} {name} #{i} device_row değil ({b["cls"]})'
                    d = boxes[i]; n += 1
                    if d == 'delete':
                        continue
                    if d == 'uncertain':
                        b['uncertain'] = True
                    else:
                        b['cls'] = d; b.pop('uncertain', None)
                keep.append(b)
            e['boxes'] = keep
        if not a.dry:
            shutil.copy(p, p.with_suffix('.json.bak'))
            p.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    print(n, 'kutu', 'denendi (dry)' if a.dry else 'güncellendi')


if __name__ == '__main__':
    main()
