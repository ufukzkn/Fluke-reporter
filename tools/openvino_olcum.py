"""OpenVINO denemesi: bu bilgisayarda tam taramanın çekim başına süresini ölçer.

Karşılaştırılan yollar (aynı model, aynı 24 test çekimi, tests/fixtures/thermal/v1):
  - şu anki yol: PyTorch, işlemci
  - OpenVINO, işlemci
  - OpenVINO, Intel ekran kartı (varsa)
Ayrıca hizalamanın süresi ölçülür; tam taramada asıl yük odur.
Dönüştürülen model %LOCALAPPDATA%\\FlukeReporter\\openvino_olcum altına yazılır (tools\\OpenVINO_Kaldir.cmd siler).
Programın kendisi değişmez; bu yalnız ölçümdür.
"""
import glob
import io
import os
import shutil
import sys
import time

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
os.chdir(KOK)
HEDEF = os.path.join(os.environ.get('LOCALAPPDATA', KOK), 'FlukeReporter', 'openvino_olcum')
ADIM = [0]


def adim(metin, sure):
    ADIM[0] += 1
    print(f'\n[{ADIM[0]}/6] {metin} (tahmini {sure})', flush=True)


def main():
    adim('Program ve model yükleniyor', '10-30 sn')
    import fluke_rapor as fr
    from PIL import Image
    from ultralytics import YOLO
    from ultralytics.utils import LOGGER
    LOGGER.setLevel(40)
    try:
        import openvino as ov
    except ImportError:
        sys.exit('OpenVINO kurulu değil. tools\\OpenVINO_Olc.cmd ile çalıştırın (önce kurar).')
    agirlik = os.path.join(KOK, fr.MODELS[0])
    aygitlar = ov.Core().available_devices
    gpu = next((d for d in aygitlar if d.startswith('GPU')), None)
    print('  OpenVINO', ov.__version__, '| aygıtlar:', ', '.join(f'{d} = {ov.Core().get_property(d, "FULL_DEVICE_NAME")}' for d in aygitlar))

    adim('Test çekimleri okunuyor', '10-30 sn')
    yollar = sorted(glob.glob(os.path.join(KOK, 'tests', 'fixtures', 'thermal', 'v1', '**', '*.IS2'), recursive=True))
    gorseller = []
    for p in yollar:
        try:
            gorseller.append(Image.open(io.BytesIO(fr.hazirla(p, hizli=True)['vis_b'])).convert('RGB'))
        except Exception as e:
            print('  atlandı:', os.path.basename(p), e)
    if not gorseller:
        sys.exit('Test çekimi bulunamadı (tests/fixtures/thermal/v1).')
    print(f'  {len(gorseller)} çekim')

    adim('Hizalama süresi ölçülüyor (12 çekim)', '30 sn - 2 dk')
    ornek = yollar[:12]
    t = time.time()
    for p in ornek:
        fr.hazirla(p, hizli=True)
    hizli = (time.time() - t) / len(ornek)
    t = time.time()
    for p in ornek:
        fr.hazirla(p, hizli=False)
    tam = (time.time() - t) / len(ornek)
    hizalama = tam - hizli

    adim('Model OpenVINO biçimine dönüştürülüyor (kayıpsız, FP32)', '30 sn - 2 dk')
    os.makedirs(HEDEF, exist_ok=True)
    kopya = os.path.join(HEDEF, 'best.pt')
    shutil.copy2(agirlik, kopya)
    ov_yol = os.path.join(HEDEF, 'best_openvino_model')
    if not os.path.isdir(ov_yol):
        YOLO(kopya).export(format='openvino', imgsz=960, half=False, dynamic=True, verbose=False)

    def kos(model, aygit):
        model.predict(gorseller[0], imgsz=960, conf=fr.CONF, verbose=False, device=aygit)
        sonuc, t0 = [], time.time()
        for g in gorseller:
            r = model.predict(g, imgsz=960, conf=fr.CONF, verbose=False, device=aygit)[0]
            sonuc.append([(int(c), b, float(s)) for c, b, s in zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())])
        return (time.time() - t0) / len(gorseller), sonuc

    adim('Model hızları ölçülüyor (her yol 24 çekim)', '1-4 dk')
    yollar_ = [('Şu anki yol (PyTorch, işlemci)', lambda: kos(YOLO(kopya), 'cpu'))]
    yollar_.append(('OpenVINO, işlemci', lambda: kos(YOLO(ov_yol, task='detect'), 'intel:cpu')))
    if gpu:
        yollar_.append(('OpenVINO, Intel ekran kartı', lambda: kos(YOLO(ov_yol, task='detect'), 'intel:' + gpu.lower())))
    olcum = []
    for ad, f in yollar_:
        print('  ', ad, '...', flush=True)
        try:
            olcum.append((ad,) + f())
        except Exception as e:
            print('   çalışmadı:', str(e).splitlines()[0][:150])

    adim('Sonuçlar karşılaştırılıyor', 'anında')
    ref = olcum[0][2]
    n_ref = sum(len(x) for x in ref)

    def uyum(b):
        ayni, fark = 0, 0.0
        for x, y in zip(ref, b):
            for c, bb, s in x:
                m = [abs(s - s2) for c2, b2, s2 in y if c2 == c and max(abs(u - v) for u, v in zip(bb, b2)) <= 3]
                if m:
                    ayni += 1
                    fark = max(fark, min(m))
        return ayni, fark

    t_ref = olcum[0][1]
    toplam_ref = tam + t_ref
    print('\n' + '=' * 78)
    print(f' SONUÇ  (bu bilgisayar, {len(gorseller)} çekim, çekim başına)')
    print('=' * 78)
    print(f' Hizalama (her yolda aynı, işlemci)       : {hizalama:5.2f} sn')
    print(f' Diğer hazırlık (IS2 okuma, sıcaklık)      : {hizli:5.2f} sn')
    print('-' * 78)
    print(f' {"Model yolu":36s} {"model":>7s} {"model hızı":>11s} {"tam tarama":>11s} {"kazanç":>8s}  sonuç')
    for ad, sure, sonuc in olcum:
        ayni, fark = uyum(sonuc)
        kutu = sum(len(x) for x in sonuc)
        toplam = tam + sure
        esit = 'birebir aynı' if ayni == n_ref == kutu and fark < 0.005 else f'{n_ref} kutudan {ayni} aynı, {kutu} kutu, skor farkı ≤{fark:.2f}'
        print(f' {ad:36s} {sure:6.2f}s {t_ref / sure:9.1f} kat {toplam:9.2f}s {100 * (1 - toplam / toplam_ref):6.0f} %  {"(referans)" if sure == t_ref else esit}')
    print('-' * 78)
    print(' "tam tarama" = hazırlık + hizalama + model; "kazanç" bu süredeki kısalma.')
    print(' Ekran kartında model işlemciyi boşaltır; toplu üretimde kazanç biraz daha büyük olabilir.')
    print('=' * 78)


if __name__ == '__main__':
    main()
