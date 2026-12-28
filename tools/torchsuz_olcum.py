"""torch'suz çalışma denemesi: bu bilgisayarda bugünkü yol (torch + ultralytics) ile hafif yolu (onnxruntime) kıyaslar.

Ölçülenler: programın eleman bulma kısmının açılışı, fotoğraf başına süre, bellek, diskte kapladığı yer, sonuçların aynı olup olmadığı.
Fotoğraflar programla gelen 24 test çekimidir. Programa, kuruluma ve arşive dokunmaz; geçici klasörü sonunda siler.
Sonuç: teshis\\torchsuz_<PC>_<tarih>.txt
"""
import glob
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import time

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GECICI = os.path.join(os.environ.get('LOCALAPPDATA', KOK), 'FlukeReporter', 'torchsuz_olcum')
PAKET = os.path.join(GECICI, 'paket')
SATIR = []


def yaz(*a):
    m = ' '.join(str(x) for x in a)
    SATIR.append(m)
    print(m, flush=True)


def adim(n, metin, sure):
    print(f'\n[{n}/5] {metin} (tahmini {sure})', flush=True)


def bellek_mb():
    import psutil
    b = psutil.Process().memory_info()
    return round(getattr(b, 'peak_wset', b.rss) / 2**20)


def onnx_tespit(oturum, adlar, g, conf, iou=0.5, sz=960, st=32):
    """ultralytics'in ön işlemesi (letterbox) ve sınıf içi eleme (NMS) adımlarının torch'suz karşılığı."""
    import cv2
    import numpy as np
    H, W = g.shape[:2]
    r = min(sz / H, sz / W)
    w, h = round(W * r), round(H * r)
    dw, dh = (sz - w) % st / 2, (sz - h) % st / 2
    if (W, H) != (w, h):
        g = cv2.resize(g, (w, h), interpolation=cv2.INTER_LINEAR)
    ust, alt, sol, sag = round(dh - .1), round(dh + .1), round(dw - .1), round(dw + .1)
    g = cv2.copyMakeBorder(g, ust, alt, sol, sag, cv2.BORDER_CONSTANT, value=(114, 114, 114))
    x = np.ascontiguousarray(g[..., ::-1].transpose(2, 0, 1))[None].astype(np.float32) / 255
    p = oturum.run(None, {oturum.get_inputs()[0].name: x})[0][0].T
    c = p[:, 4:].argmax(1)
    q = p[np.arange(len(p)), 4 + c]
    k = q > conf
    p, c, q = p[k], c[k], q[k]
    b = np.concatenate([p[:, :2] - p[:, 2:4] / 2, p[:, :2] + p[:, 2:4] / 2], 1)
    i = np.argsort(-q, kind='stable')
    b, c, q = b[i], c[i], q[i]
    z = b + c[:, None] * 7680
    al = (z[:, 2] - z[:, 0]) * (z[:, 3] - z[:, 1])
    sira, tut = np.arange(len(z)), []
    while len(sira) and len(tut) < 300:
        j, d = sira[0], sira[1:]
        tut.append(j)
        a = np.clip(np.minimum(z[j, 2:], z[d, 2:]) - np.maximum(z[j, :2], z[d, :2]), 0, None).prod(1)
        sira = d[a / (al[j] + al[d] - a) <= iou]
    b = (b[tut] - [sol, ust, sol, ust]) / r
    b[:, 0::2] = b[:, 0::2].clip(0, W)
    b[:, 1::2] = b[:, 1::2].clip(0, H)
    return [(adlar[str(int(x))], y.tolist(), float(v)) for x, y, v in zip(c[tut], b, q[tut])]


def cevir():
    """Ayrı süreç: yüklenen paket dosyaları kilitli kalmasın, geçici klasör sonunda silinebilsin."""
    os.environ['YOLO_AUTOINSTALL'] = 'False'
    sys.path.append(PAKET)
    from ultralytics import YOLO
    m = YOLO(os.path.join(GECICI, 'm.pt'))
    with open(os.path.join(GECICI, 'adlar.json'), 'w', encoding='utf-8') as f:
        json.dump({str(k): v for k, v in m.names.items()}, f)
    m.export(format='onnx', imgsz=960, dynamic=True, simplify=False, opset=17, verbose=False)


def cocuk(yol, conf):
    """Ayrı süreç: yalnız kendi paketlerini yükler; böylece açılış ve bellek karışmaz."""
    fotolar = sorted(glob.glob(os.path.join(GECICI, 'foto', '*.jpg')))
    t = time.perf_counter()
    import cv2
    import numpy as np
    if yol == 'torch':
        from ultralytics import YOLO
        m = YOLO(os.path.join(GECICI, 'm.pt'))

        def bul(g):
            r = m.predict(g, imgsz=960, conf=conf, verbose=False, device='cpu')[0]
            return [(m.names[int(c)], b, float(s)) for c, b, s in zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())]
    else:
        sys.path.append(PAKET)
        import onnxruntime
        oturum = onnxruntime.InferenceSession(os.path.join(GECICI, 'm.onnx'), providers=['CPUExecutionProvider'])
        with open(os.path.join(GECICI, 'adlar.json'), encoding='utf-8') as f:
            adlar = json.load(f)

        def bul(g):
            return onnx_tespit(oturum, adlar, g, conf)
    acilis = time.perf_counter() - t
    G = [cv2.imdecode(np.fromfile(f, np.uint8), 1) for f in fotolar]
    t = time.perf_counter()
    bul(G[0])
    ilk = time.perf_counter() - t
    sure, sonuc = [], []
    for g in G:
        t = time.perf_counter()
        sonuc.append(bul(g))
        sure.append(time.perf_counter() - t)
    with open(os.path.join(GECICI, f'{yol}.json'), 'w', encoding='utf-8') as f:
        json.dump({'acilis': acilis, 'ilk': ilk, 'foto': statistics.median(sure), 'bellek': bellek_mb(), 'sonuc': sonuc}, f)


def boyut_mb(yollar):
    n = 0
    for y in yollar:
        for k, _, ds in os.walk(y):
            for d in ds:
                try:
                    n += os.path.getsize(os.path.join(k, d))
                except OSError:
                    pass
    return round(n / 2**20)


def ayni_mi(a, b):
    """Aynı kutu: aynı tür, köşeler en çok 1 piksel, güven en çok 0,005 farklı."""
    n = toplam = 0
    for x, y in zip(a, b):
        toplam += max(len(x), len(y))
        n += sum(any(c == c2 and abs(s - s2) <= .005 and max(abs(u - v) for u, v in zip(k, k2)) <= 1 for c2, k2, s2 in y) for c, k, s in x)
    return n, toplam


def main():
    os.chdir(KOK)
    sys.path.insert(0, KOK)
    shutil.rmtree(GECICI, ignore_errors=True)
    os.makedirs(os.path.join(GECICI, 'foto'))
    yaz('Torch\'suz çalışma denemesi ·', time.strftime('%d.%m.%Y %H:%M'), '·', platform.node(), '·', platform.processor(), '·', os.cpu_count(), 'iş parçacığı')

    adim(1, 'Geçici paketler indiriliyor (onnx, onnxruntime)', '20 sn - 2 dk')
    if subprocess.run([sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check', '-q', '--target', PAKET, 'onnx', 'onnxruntime']).returncode:
        sys.exit('Paketler indirilemedi. İnternet ya da şirket ağı engelliyor olabilir.')

    adim(2, 'Test fotoğrafları hazırlanıyor', '10-30 sn')
    import fluke_rapor as fr
    for i, p in enumerate(sorted(glob.glob(os.path.join('tests', 'fixtures', 'thermal', 'v1', '**', '*.IS2'), recursive=True))):
        with open(os.path.join(GECICI, 'foto', f'{i:02d}.jpg'), 'wb') as f:
            f.write(fr.hazirla(p, hizli=True)['vis_b'])
    n = len(os.listdir(os.path.join(GECICI, 'foto')))
    if not n:
        sys.exit('Test çekimleri bulunamadı (tests/fixtures/thermal/v1).')
    print(' ', n, 'fotoğraf')

    adim(3, 'Model hafif biçime çevriliyor (aynı ağırlıklar)', '10-60 sn')
    shutil.copy2(fr.MODELS[0], os.path.join(GECICI, 'm.pt'))
    subprocess.run([sys.executable, '-X', 'utf8', os.path.abspath(__file__), 'cevir', '0'], check=True, stdout=subprocess.DEVNULL)

    adim(4, 'İki yol sırayla üçer kez ölçülüyor', '1-4 dk')
    H = {'torch': [], 'onnx': []}
    for yol in ('torch', 'onnx', 'onnx', 'torch', 'torch', 'onnx'):
        subprocess.run([sys.executable, '-X', 'utf8', os.path.abspath(__file__), yol, str(fr.CONF)], check=True)
        with open(os.path.join(GECICI, f'{yol}.json'), encoding='utf-8') as f:
            H[yol].append(json.load(f))
        print(f'  {yol:5s} açılış {H[yol][-1]["acilis"]:.1f} sn, fotoğraf {H[yol][-1]["foto"]:.2f} sn', flush=True)

    adim(5, 'Sonuç', '10 sn')
    sp = os.path.join(sys.prefix, 'Lib', 'site-packages')
    agir = boyut_mb([os.path.join(sp, d) for d in os.listdir(sp) if d.lower().split('-')[0] in ('torch', 'torchvision', 'ultralytics')])
    hafif = boyut_mb([os.path.join(PAKET, 'onnxruntime')])
    orta = {y: {k: statistics.median(h[k] for h in H[y]) for k in ('acilis', 'ilk', 'foto', 'bellek')} for y in H}
    a, b = orta['torch'], orta['onnx']
    say, toplam = ayni_mi(H['torch'][0]['sonuc'], H['onnx'][0]['sonuc'])
    yaz('')
    yaz(f'{"":34s}{"bugünkü (torch)":>18s}{"torch\'suz":>14s}')
    yaz(f'{"Açılış, bilgisayarda ilk kez":34s}{H["torch"][0]["acilis"]:>15.1f} sn{H["onnx"][0]["acilis"]:>11.1f} sn')
    yaz(f'{"Açılış, sonraki seferler":34s}{a["acilis"]:>15.1f} sn{b["acilis"]:>11.1f} sn')
    yaz(f'{"İlk fotoğraf":34s}{a["ilk"]:>15.2f} sn{b["ilk"]:>11.2f} sn')
    yaz(f'{"Fotoğraf başına":34s}{a["foto"]:>15.2f} sn{b["foto"]:>11.2f} sn')
    yaz(f'{"Bellek (en yüksek)":34s}{a["bellek"]:>15.0f} MB{b["bellek"]:>11.0f} MB')
    yaz(f'{"Diskte paketler":34s}{agir:>15d} MB{hafif:>11d} MB')
    yaz('')
    yaz('Bulunan elemanlar:', f'{say}/{toplam} kutu aynı' + (' (birebir aynı sonuç)' if say == toplam else ' (FARK VAR, geçilmemeli)'))
    yaz('"İlk kez" satırında torch\'un dosyaları önceki adımda bir kez okunmuş olur; bilgisayar yeni açıldığında torch daha da yavaş başlar.')
    os.makedirs('teshis', exist_ok=True)
    f = os.path.join('teshis', f'torchsuz_{platform.node()}_{time.strftime("%Y%m%d_%H%M")}.txt')
    with open(f, 'w', encoding='utf-8') as d:
        d.write('\n'.join(SATIR) + '\n')
    print('\nKaydedildi:', os.path.abspath(f))
    print("Sonuç GitHub'a (ayrı teshis dalı) gönderiliyor...", flush=True)
    sys.path.insert(0, os.getcwd())   # program klasörü (cmd buradan başlatır)
    import teshis_gonder
    ok, m = teshis_gonder.gonder(os.path.abspath(f))
    print('Gönderildi:' if ok else 'GÖNDERİLEMEDİ (dosya yukarıdaki yerde duruyor):', m)


if __name__ == '__main__':
    if sys.argv[1:2] == ['cevir']:
        cevir()
    elif len(sys.argv) > 2:
        cocuk(sys.argv[1], float(sys.argv[2]))
    else:
        try:
            main()
        finally:
            shutil.rmtree(GECICI, ignore_errors=True)
            if os.path.isdir(GECICI):
                print('Geçici klasör silinemedi, elle silebilirsiniz:', GECICI)
