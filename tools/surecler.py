"""ThermalReporter süreçlerini gösterir ya da toplu üretimi durdurur (hata ayıklama için).

  python tools/surecler.py            -> yalnız listeler, hiçbir şeyi kapatmaz
  python tools/surecler.py durdur     -> toplu üretim süreçlerini (toplu_rapor, fluke_rapor ve açtıkları Edge) onay alıp durdurur,
                                         sonra artık sahibi çalışmayan kilit dosyalarını siler. Arayüze dokunmaz.
"""
import json
import os
import pathlib
import platform
import sys
import time

import psutil

KOK = pathlib.Path(__file__).resolve().parent.parent


def tur(p):
    try:
        c = ' '.join(p.cmdline())
    except (psutil.Error, OSError):
        return None, ''
    ad = (p.info.get('name') or '').lower()
    if ad.startswith('python'):
        for k, t in (('toplu_rapor.py', 'Toplu üretim'), ('fluke_rapor.py', 'Rapor motoru'), ('arayuz.py', 'Arayüz')):
            if k in c:
                return t, c
    if ad == 'msedge.exe' and 'fluke_edge_' in c:
        return 'PDF basımı (Edge)', c
    return None, c


def bul():
    out = []
    for p in psutil.process_iter(['pid', 'name', 'create_time']):
        t, c = tur(p)
        if t:
            out.append((t, p, c))
    return out


def ozet(c):
    if 'toplu_rapor.py' in c:
        return 'Tam tarama' if '--tam' in c.split() else 'Hızlı tarama'
    if '--isci-modu' in c:
        return 'kalıcı motor'
    return ''


def listele(ss):
    if not ss:
        print('Çalışan ThermalReporter süreci yok.')
        return
    print(f'{"Tür":20s} {"PID":>7s}  {"Başlangıç":16s} {"Süre":>8s}  Ayrıntı')
    for t, p, c in sorted(ss, key=lambda x: (x[0], x[1].info['create_time'])):
        bs = p.info['create_time']
        dk = (time.time() - bs) / 60
        print(f'{t:20s} {p.pid:7d}  {time.strftime("%d.%m %H:%M", time.localtime(bs)):16s} {dk:6.0f} dk  {ozet(c)}')


def kilitleri_temizle():
    try:
        a = json.loads((KOK / 'ciktilar' / '_ayarlar.json').read_text(encoding='utf-8'))
    except Exception:  # noqa: BLE001
        a = {}
    kokler = [pathlib.Path(a['cikti'])] if a.get('cikti') else []
    if a.get('arsiv'):
        kokler.append(pathlib.Path(a['arsiv']) / 'RAPORLAR')
    kokler.append(KOK / 'ciktilar' / '_toplu')
    ben = platform.node()
    for k in kokler:
        for kf in list(k.glob('_kilit.json')) + list(k.glob('*/_kilit.json')) + list(k.glob('*/_sistem/_kilit.json')):
            try:
                d = json.loads(kf.read_text(encoding='utf-8'))
            except Exception:  # noqa: BLE001
                continue
            if d.get('pc') == ben and not psutil.pid_exists(int(d.get('pid', 0) or 0)):
                kf.unlink(missing_ok=True)
                print('Eski kilit silindi:', kf)
            elif d.get('pc') != ben:
                print(f'Başka bilgisayarın kilidi, dokunulmadı: {kf} ({d.get("pc")}, {d.get("kullanici", "")})')


def main():
    durdur = len(sys.argv) > 1 and sys.argv[1] == 'durdur'
    ss = bul()
    listele(ss)
    if not durdur:
        return
    hedef = [p for t, p, c in ss if t in ('Toplu üretim', 'Rapor motoru', 'PDF basımı (Edge)')]
    if hedef:
        print(f'\n{len(hedef)} toplu üretim süreci durdurulacak. İşlenmekte olan klasör yarım kalır, bitmiş klasörler korunur.')
        if input('Devam edilsin mi? (E/H): ').strip().lower() not in ('e', 'evet', 'y'):
            print('Hiçbir şey durdurulmadı.')
            return
        tum = set()
        for p in hedef:
            tum.add(p)
            try:
                tum.update(p.children(recursive=True))
            except psutil.Error:
                pass
        for p in tum:
            try:
                p.kill()
            except psutil.Error:
                pass
        psutil.wait_procs(list(tum), timeout=10)
        print('Durduruldu.')
    else:
        print('\nDurdurulacak toplu üretim süreci yok.')
    kilitleri_temizle()
    print('\nŞimdiki durum:')
    listele(bul())


if __name__ == '__main__':
    main()
