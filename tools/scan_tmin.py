"""Arşiv taraması: her IS2 için çözülen Tmin/Tmax/medyan ve kamera iç değerleri (s, u). Kalibrasyon anı şüphelilerini bulmak için.
Kullanım: python tools/scan_tmin.py <arşiv> <çıktı.csv>"""
import csv, pathlib, sys
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).parent)); import is2_temp
root = pathlib.Path(sys.argv[1]); out = open(sys.argv[2], 'w', newline='', encoding='utf-8')
w = csv.writer(out); w.writerow(['path', 'tmin', 'p10', 'med', 'tmax', 's', 'u'])
for i, p in enumerate(sorted(root.rglob('*.IS2'))):
    if 'RAPORLAR' in p.parts:
        continue
    try:
        T, info = is2_temp.temperature(str(p), full=False)
        w.writerow([p.relative_to(root).as_posix(), round(float(T.min()), 1), round(float(np.percentile(T, 10)), 1),
                    round(float(np.median(T)), 1), round(float(T.max()), 1), info['s'], info['u']])
    except Exception as ex:
        w.writerow([p.relative_to(root).as_posix(), 'HATA', repr(ex)])
    if i % 200 == 0:
        print(i, flush=True); out.flush()
out.close()
