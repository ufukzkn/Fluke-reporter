"""Hazır "pano dışı" işaretlerini ortak klasördeki notlara ekler (çift tıkla: Pano_Disi_Isaretle.cmd).
Yalnız <rapor klasörü>/_sistem/notlar/hazir_isaretler.jsonl dosyasına yazar; IS2 ve Excel dosyalarına dokunmaz. Yeniden çalıştırmak zararsızdır:
eklenmiş ya da aynı satır için elle karar verilmiş (geri alınmış olsa da) işaret atlanır. Liste: pano_disi_isaretler.json (sha, not metni)."""
import hashlib
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import elle  # noqa: E402
from arayuz_ortak import ayar_oku  # noqa: E402

LISTE = pathlib.Path(__file__).with_name('pano_disi_isaretler.json')
ETIKET = 'Pano dışı (sıcak nokta / eleman pano dışında)'
DOSYA = 'hazir_isaretler.jsonl'


def ekle(kok, bilinen, liste):
    """kok: rapor klasörü; bilinen: programın gördüğü çekimlerin sha'ları. Döner: (eklenen, zaten kararı olan, arşivde bulunmayan)."""
    d = pathlib.Path(kok) / '_sistem' / 'notlar'; var = {}; L = []; atla = yok = 0
    for f in d.glob('*.jsonl') if d.is_dir() else ():
        for s in f.read_text(encoding='utf-8', errors='replace').split('\n'):
            try:
                x = json.loads(s)
            except ValueError:
                continue
            if isinstance(x, dict) and x.get('tip') == 'not':
                var.setdefault(x.get('sha'), []).append(elle.karar(x.get('etiket'), x.get('metin')))
    for sha, metin in liste:
        if sha not in bilinen:
            yok += 1
        elif any(elle.ayni_satir(k, elle.karar(ETIKET, metin)) for k in var.get(sha, ())):
            atla += 1
        else:
            L.append({'tip': 'not', 'uid': hashlib.sha256((sha + metin).encode()).hexdigest()[:16], 'sha': sha, 'etiket': ETIKET, 'metin': metin,
                      'olusma': time.strftime('%Y-%m-%d %H:%M'), 'pc': 'Hazır işaret'})
    if L:
        d.mkdir(parents=True, exist_ok=True)
        with open(d / DOSYA, 'ab') as h:
            h.write(''.join('\n' + json.dumps(x, ensure_ascii=False) for x in L).encode('utf-8') + b'\n')
    return len(L), atla, yok


def main():
    import rapor_index
    a = ayar_oku(); kok = pathlib.Path(a['cikti']) if a.get('cikti') else pathlib.Path(a['arsiv']) / 'RAPORLAR' if a.get('arsiv') else None
    if kok is None or not kok.parent.is_dir():
        return print('Arşiv klasörü seçilmemiş ya da ulaşılamıyor. Önce programı açıp klasörü seçin.') or 1
    print('Rapor klasörü:', kok)
    n, atla, yok = ekle(kok, {r['sha'] for r in rapor_index.Index().q('SELECT DISTINCT sha FROM dosya')}, json.loads(LISTE.read_text(encoding='utf-8')))
    print(f'{n} pano dışı işareti eklendi. Zaten kararı olan: {atla}. Bu arşivde bulunmayan: {yok}.')
    if n:
        print('Program açıksa işaretler birkaç dakika içinde Notlar ekranında görünür. Beğenmediğinizi oradan geri alabilirsiniz.')


if __name__ == '__main__':
    sys.exit(main())
