"""Rapor klasörlerindeki dağınık sistem dosyalarını (dizin, günlükler, kilitler, sıra, kurulum kayıtları) _sistem alt klasörüne
toplar. Program bunu açıkken kendiliğinden de yapar; bu araç bir kerelik elle çalıştırmak içindir. Rapor dosyalarına dokunmaz.

Kullanım: Sistem_Dosyalarini_Duzenle.cmd [RAPORLAR klasörü]   (verilmezse Ayarlar'daki çıktı klasörü)"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import toplu_rapor as tr  # noqa: E402


def cikti_koku():
    if len(sys.argv) > 1:
        return pathlib.Path(sys.argv[1])
    try:
        a = json.loads((ROOT / 'ciktilar' / '_ayarlar.json').read_text(encoding='utf-8'))
    except Exception:  # noqa: BLE001
        a = {}
    if a.get('cikti'):
        return pathlib.Path(a['cikti'])
    if a.get('arsiv'):
        return pathlib.Path(a['arsiv']) / 'RAPORLAR'
    return None


k = cikti_koku()
if not k or not k.is_dir():
    print(f'Rapor klasörü bulunamadı: {k}. Klasörü komutun yanına yazın: Sistem_Dosyalarini_Duzenle.cmd "...\\RAPORLAR"')
    sys.exit(1)
print(f'Rapor klasörü: {k}\n(Her klasör birkaç saniye sürer; ağdaysa biraz daha.)\n')
toplam = 0
for d in [k] + [x for x in sorted(k.iterdir()) if x.is_dir() and not x.name.startswith('_')]:
    try:
        t = tr.sistem_tasi(d)
    except OSError as e:
        print(f'  {d.name}: HATA {e}'); continue
    eski = [n for n in tr.SISTEM_ADLARI if (d / n).exists()]
    if t:
        print(f'  {d.name}: {len(t)} öğe _sistem altına taşındı ({", ".join(t)})'); toplam += len(t)
    elif eski:
        print(f'  {d.name}: şu an üretim sürüyor, dokunulmadı (bitince yeniden çalıştırın ya da programı açın)')
    else:
        print(f'  {d.name}: düzenli')
print(f'\nBitti: {toplam} öğe taşındı. Raporlar ve Dizin.html yerinde.')
