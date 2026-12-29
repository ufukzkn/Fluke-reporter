"""Bu bilgisayarda ana tanıma modelinin hızı: işlemci (onnxruntime, bugünkü yol) ile Intel ekran kartı (OpenVINO).
Programın kendi yolları ölçülür (tespit.Model); aynı 24 test çekiminde sonuçların aynı olup olmadığına da bakılır. Hiçbir ayar
değişmez, arşive dokunulmaz. Çift tıklanan dosya: tools/OpenVINO_Olc.cmd; paketi silen: tools/OpenVINO_Kaldir.cmd."""
import io
import pathlib
import subprocess
import sys
import time

KOK = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))
ARSIV, TUR = 2473, 3   # arşivdeki çekim sayısı; her yol kaç kez ölçülür (sırayla, en hızlısı alınır)
T0 = time.time()


def adim(n, metin, sure):
    print(f'\n[{n}/5] {metin} ({sure})', flush=True)


def main():
    adim(1, 'Intel ekran kartı paketi', 'kuruluysa anında, değilse 1-3 dk; 76 MB iner')
    import arayuz
    try:
        import openvino  # noqa: F401
        print('  zaten kurulu')
    except ImportError:
        if subprocess.call([sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check', '--no-deps', arayuz.State.INTEL_PAKET]):
            sys.exit('  Paket kurulamadı (internet ya da şirket ağı engeli olabilir). Program etkilenmez.')
    import tespit
    kart = tespit.intel_kart()
    if not kart:
        sys.exit('  Bu bilgisayarda kullanılabilir Intel ekran kartı bulunamadı. Program işlemciyle çalışmayı sürdürür.')
    print('  Kart:', kart[1])

    adim(2, '24 test çekimi okunuyor', '5-20 sn')
    import fluke_rapor as fr
    from PIL import Image
    foto = [Image.open(io.BytesIO(fr.is2_fotograflari(p)[0])).convert('RGB') for p in sorted((KOK / 'tests/fixtures/thermal/v1').rglob('*.IS2'))]
    if not foto:
        sys.exit('  Test çekimleri bulunamadı (tests/fixtures/thermal/v1).')
    print(f'  {len(foto)} fotoğraf')

    adim(3, 'Modeller hazırlanıyor; ekran kartında ilk açılış uzun sürer', '20 sn - 2 dk')
    yol = tespit.onnx_yolu(KOK / fr._ri.model_yolu(fr._ri.ANA_MODEL))
    M = {'işlemci': tespit.Model(yol), 'Intel kart': tespit.Model(yol, fr.OUT / '_openvino')}
    boylar = {f.size: f for f in foto}
    for ad, m in M.items():
        t = time.perf_counter()
        for f in boylar.values():
            m.bul(f, 960, fr.CONF)
        print(f'  {ad}: {time.perf_counter() - t:.1f} sn', flush=True)

    adim(4, f'Hız ölçülüyor: {len(foto)} fotoğraf, her yol {TUR} kez', '30 sn - 3 dk')
    sure, kutu = {}, {}
    for i in range(TUR):
        for ad, m in M.items():
            t = time.perf_counter()
            kutu[ad] = [m.bul(f, 960, fr.CONF) for f in foto]
            s = (time.perf_counter() - t) / len(foto)
            sure[ad] = min(s, sure.get(ad, s))
            print(f'  {i + 1}. tur, {ad}: {s:.3f} sn/fotoğraf', flush=True)

    adim(5, 'Sonuçlar karşılaştırılıyor', 'anında')
    ayni = sum(len(a) == len(b) and all(x[0] == y[0] and max(abs(u - v) for u, v in zip(x[1], y[1])) < 2 for x, y in zip(a, b))
               for a, b in zip(*kutu.values()))
    c, k = sure.values()
    dk = (c - k) * ARSIV / 60
    satir = ['', '=' * 64, f' SONUÇ · {kart[1]}', '=' * 64,
             f' {"":24s}{"fotoğraf başına":>17s}{"bütün arşiv":>16s}']
    satir += [f' {ad:24s}{s:14.3f} sn{s * ARSIV / 60:13.1f} dk' for ad, s in sure.items()]
    satir += ['-' * 64, f' Aynı sonuç: {ayni} / {len(foto)} fotoğraf',
              f' Kart {"en çok " + format(dk, ".1f") + " dk kazandırır" if dk > 0 else "bu bilgisayarda kazandırmıyor"} (bütün arşiv, {ARSIV} çekim).',
              ' Süreler yalnız tanıma modelinindir; hizalama ve rapor yazma değişmez.',
              ' Raporlar birkaçı yan yana üretildiği için gerçek kazanç daha az olur.', '=' * 64]
    if tuple(M['Intel kart'].o.q) == ():
        satir.append(' DİKKAT: kart hata verdi, ölçülen işlemcidir.')
    print('\n'.join(satir))
    d = KOK / 'teshis'
    d.mkdir(exist_ok=True)
    f = d / f'openvino_{time.strftime("%Y%m%d_%H%M")}.txt'
    f.write_text('\n'.join(satir), encoding='utf-8')
    print(f'\nToplam {time.time() - T0:.0f} sn. Sonuç gönderiliyor (10-30 sn)…', flush=True)
    import teshis_gonder
    ok, m = teshis_gonder.gonder(f)
    print(f'  Gönderildi: {m}' if ok else f'  GÖNDERİLEMEDİ: {m}\n  Sonuç burada duruyor: {f}\n  Sonra tools\\TeshisGonder.cmd ile gönderebilirsiniz.')


if __name__ == '__main__':
    main()
