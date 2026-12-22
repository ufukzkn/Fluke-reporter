"""İş yönetimi: toplu üretimde çalışan, takılan, yarım kalan ya da başka bilgisayarın başlattığı işleri listeler; güvenle sonlandırır.

Kurallar (kullanıcı isteği, 15.12.2026):
- Hiçbir şey silinmez. Kapatılan kayıtlar _kapanan/ altına taşınır, "terk edilmiş" işareti _terk/ altına yazılır.
- Başka bilgisayarda gerçekten çalışan işe dokunulmaz: yaşam sinyali taze olan başka bilgisayar işine eylem yok.
- Yaşam sinyali dosyanın değişiklik zamanıdır (sunucu saati); "şimdi" de aynı klasöre yazılan bir deneme dosyasından okunur,
  böylece bilgisayarlar arası saat farkı sonucu değiştirmez.
- Bu bilgisayardaki süreç, numarası yeniden kullanılmış olabileceği için komut satırı ve başlangıç zamanıyla doğrulanır.
- Her eylem ortak çıktı klasöründeki _islem_gunlugu.jsonl dosyasına yazılır.
"""
from __future__ import annotations

import json
import os
import pathlib
import platform
import time

import toplu_rapor as tr

CANLI_SN, YANITSIZ_SN, TERK_SN = 180, 900, 1800   # yaşam sinyali yaşı: taze / yanıt vermiyor / terk edilebilir


def sunucu_simdi(d):
    """Klasörün bulunduğu sunucunun saatiyle "şimdi": deneme dosyası yazılır, değişiklik zamanı okunur."""
    f = pathlib.Path(d) / f'_saat_{platform.node()}_{os.getpid()}.tmp'
    try:
        f.write_text('1', encoding='utf-8'); t = f.stat().st_mtime; f.unlink(missing_ok=True); return t
    except OSError:
        return time.time()


def _oku(f):
    try:
        return json.loads(f.read_text(encoding='utf-8')), f.stat().st_mtime
    except Exception:  # noqa: BLE001
        return None, None


def _bas_ts(x):   # kaydın başlangıç zamanı (yeni kayıtlarda basla_ts; eskilerinde dakika hassasiyetinde metin)
    if x.get('basla_ts'):
        return float(x['basla_ts'])
    try:
        return time.mktime(time.strptime(x.get('basla', ''), '%d.%m.%Y %H:%M'))
    except ValueError:
        return None


def surec_dogrula(pid, basla_ts):
    """Bu bilgisayarda bu kayda ait süreç gerçekten çalışıyor mu: komut satırında toplu_rapor / fluke_rapor geçmeli ve süreç kayıttaki
    başlangıçtan en çok 2 dk önce / sonra başlamış olmalı (numara başka programa geçmişse sahipsiz sayılır). psutil.Process ya da None."""
    try:
        import psutil
        p = psutil.Process(int(pid))
        c = ' '.join(p.cmdline())
        if not p.is_running() or not ('toplu_rapor.py' in c or 'fluke_rapor.py' in c):
            return None
        if basla_ts and abs(p.create_time() - basla_ts) > 120:
            return None
        return p
    except Exception:  # noqa: BLE001
        return None


def _gunluk(kok, kayit):
    kayit = {'zaman': time.strftime('%d.%m.%Y %H:%M:%S'), 'pc': platform.node(), 'kullanici': os.environ.get('USERNAME', ''), **kayit}
    try:
        tr.sis(kok).mkdir(parents=True, exist_ok=True)
        with open(tr.sis(kok) / '_islem_gunlugu.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps(kayit, ensure_ascii=False) + '\n')
    except OSError:
        pass


def _tasi(f, hedef_klasor):   # silmeden kenara al: <klasör>/<zaman>_<ad>
    hedef_klasor.mkdir(parents=True, exist_ok=True)
    yeni = hedef_klasor / f"{time.strftime('%Y%m%d-%H%M%S')}_{f.parent.name.strip('_')}_{f.name}"
    os.replace(f, yeni)
    return yeni


def listele(kok, turler):
    """kok: toplu çıktı kökü; turler: {'hizli': 'Hızlı tarama', 'tam': 'Tam tarama'}. İşler, süreçler, sıra ve son eylemler."""
    import psutil
    kok = pathlib.Path(kok); ben = platform.node(); isler = []; bilinen = set()
    for mod, ad in turler.items():
        h = kok / ad
        if not h.is_dir():
            continue
        simdi = sunucu_simdi(h); gr = {}

        def ekle(pc, pid, tur, x, mt, f):
            j = gr.setdefault((pc, int(pid or 0)), {'mod': mod, 'ad': ad, 'pc': pc, 'pid': int(pid or 0), 'kullanici': x.get('kullanici', ''),
                                                    'surum': '', 'basla': x.get('basla', ''), 'basla_ts': _bas_ts(x), 'kapsam': None,
                                                    'suren': [], 'sahiplenme': [], 'eski': False, 'son_mt': 0, 'dosyalar': []})
            j['son_mt'] = max(j['son_mt'], mt); j['dosyalar'].append(f.relative_to(kok).as_posix())
            if tur == 'calisan':
                j.update(surum=x.get('surum') or 'eski sürüm', kapsam=x.get('kapsam'), suren=x.get('suren', []),
                         basla=x.get('basla', j['basla']), basla_ts=_bas_ts(x) or j['basla_ts'], calisan=True)
            elif tur == 'kilit':
                j['sahiplenme'].append(x.get('birim') or '(klasör adı kaydedilmemiş)')
            else:
                j.update(eski=True, surum=j['surum'] or 'eski sürüm (paylaşımı bilmez)')
        for f in sorted((tr.sis(h) / '_calisanlar').glob('*.json')) if (tr.sis(h) / '_calisanlar').is_dir() else []:
            x, mt = _oku(f)
            if x:
                ekle(x.get('pc', '?'), x.get('pid'), 'calisan', x, mt, f)
        for f in sorted((tr.sis(h) / '_kilit').glob('*.json')) if (tr.sis(h) / '_kilit').is_dir() else []:
            x, mt = _oku(f)
            if x:
                ekle(x.get('pc', '?'), x.get('pid'), 'kilit', x, mt, f)
        x, mt = _oku(tr.sis(h) / '_kilit.json')
        if x:
            ekle(x.get('pc', '?'), x.get('pid'), 'eski', x, mt, tr.sis(h) / '_kilit.json')
        for (pc, pid), j in gr.items():
            j['yas'] = max(0, simdi - j['son_mt'])
            tf = tr.terk_yolu(h, pc, pid); terk, tmt = _oku(tf)
            if terk and j['son_mt'] > tmt + 5:   # işaretten sonra yaşam sinyali geldi: o bilgisayar geri döndü, işaret kaldırılır
                yeni = _tasi(tf, tr.sis(h) / '_terk' / '_geri_alinan')
                _gunluk(kok, {'eylem': 'terk işareti geri alındı (bilgisayar geri döndü)', 'mod': mod, 'hedef_pc': pc, 'pid': pid,
                              'kayit': yeni.relative_to(kok).as_posix()})
                terk = None; j['geri_geldi'] = True
            j['terk'] = terk
            ga = tr.sis(h) / '_terk' / '_geri_alinan'   # son bir saatte işareti geri alınmışsa arayüzde görünsün
            if not terk and ga.is_dir() and any(simdi - g.stat().st_mtime < 3600 for g in ga.glob(f'*_{pc}_{pid}.json')):
                j['geri_geldi'] = True
            if pc == ben:
                p = surec_dogrula(pid, j['basla_ts'])
                if p is not None:
                    bilinen.add(p.pid); bilinen.update(c.pid for c in p.children(recursive=True))
                j['durum'] = ('yanit_yok' if j['yas'] > YANITSIZ_SN else 'calisiyor') if p is not None else 'sahipsiz'
                j['eylemler'] = ['durdur'] if p is not None else ['kapat']
            else:
                j['durum'] = 'terk' if terk else 'calisiyor' if j['yas'] <= CANLI_SN else 'gecikiyor' if j['yas'] <= YANITSIZ_SN else 'yanit_yok'
                j['eylemler'] = ['terk'] if not terk and j['yas'] > TERK_SN else []
            j['bende'] = pc == ben
            isler.append(j)
    surecler = []   # bu bilgisayarda kaydı olmayan (ya da kaydına bağlanamayan) ThermalReporter süreçleri
    for p in psutil.process_iter(['name']):   # yalnız ad: ppid / başlangıç zamanı her süreçte istenirse 10 sn sürüyor
        if p.pid in bilinen:
            continue
        ad = (p.info['name'] or '').lower()
        if not ad.startswith('python'):   # komut satırı okumak yavaş: yalnız python süreçlerinde
            continue
        try:
            c = ' '.join(p.cmdline())
        except (psutil.Error, OSError):
            continue
        if ad.startswith('python') and ('toplu_rapor.py' in c or 'fluke_rapor.py' in c) and 'surecler.py' not in c:
            t = 'Toplu üretim' if 'toplu_rapor.py' in c else ('Rapor motoru (toplu)' if '--isci-modu' in c else 'Rapor işi (Raporlar sekmesi)')
            try:
                bs = p.create_time()
            except psutil.Error:
                continue
            surecler.append({'pid': p.pid, 'tur': t, 'basla': time.strftime('%d.%m %H:%M', time.localtime(bs)),
                             'dk': round((time.time() - bs) / 60), 'komut': c[-160:]})
    sira = []
    d = tr.sis(kok) / '_sira'
    for f in sorted(d.glob('*.json')) if d.is_dir() else []:
        x, mt = _oku(f)
        if x and x.get('sira'):
            sira.append({'pc': x.get('pc'), 'kullanici': x.get('kullanici', ''), 'is': len(x['sira']), 'yas': max(0, sunucu_simdi(d) - mt),
                         'bende': x.get('pc') == ben, 'ozet': [f"{k.get('ad')} · {', '.join(k.get('kapsam') or []) or 'tüm arşiv'}" for k in x['sira']]})
    son = []
    try:
        son = [json.loads(s) for s in (tr.sis(kok) / '_islem_gunlugu.jsonl').read_text(encoding='utf-8').splitlines()[-15:] if s.strip()][::-1]
    except Exception:  # noqa: BLE001
        pass
    return {'isler': isler, 'surecler': surecler, 'sira': sira, 'gunluk': son, 'ben': ben,
            'esik': {'canli': CANLI_SN, 'yanitsiz': YANITSIZ_SN, 'terk': TERK_SN}}


def eylem(kok, turler, tur, mod=None, pc=None, pid=None, neden=''):
    """tur: durdur (nazik) | zorla | kapat | terk. Her biri yeniden denetlenir (arayüzdeki görüntü eskimiş olabilir)."""
    kok = pathlib.Path(kok); ben = platform.node(); pid = int(pid or 0)
    L = {(j['mod'], j['pc'], j['pid']): j for j in listele(kok, turler)['isler']}
    j = L.get((mod, pc, pid))
    if tur in ('durdur', 'zorla'):
        if pc not in (None, ben):
            return {'hata': 'Başka bilgisayardaki işe buradan dokunulamaz.'}
        p = surec_dogrula(pid, j['basla_ts'] if j else None) if j else None
        if p is None and not j:   # kaydı olmayan süreç (Süreçler listesi)
            p = surec_dogrula(pid, None)
        if p is None:
            return {'hata': 'Süreç artık çalışmıyor (ya da bu programın süreci değil).'}
        c = ' '.join(p.cmdline())
        if tur == 'durdur':
            if 'toplu_rapor.py' in c:   # mevcut duraklatma sinyali: yeni klasör başlamaz, süren motorlar birkaç saniyede durur
                tr.durdur_yolu(kok / (j['ad'] if j else turler['tam' if '--tam' in c.split() else 'hizli']), ben).touch()
            elif '--cikti' in c and '--isci-modu' not in c:   # Raporlar sekmesindeki rapor işi: kendi duraklatma bayrağı
                cd = c.split('--cikti', 1)[1].split(' --', 1)[0].strip().strip('"')
                (pathlib.Path(cd) / '_duraklat').write_text('1', encoding='utf-8')
            else:
                return {'hata': 'Bu sürecin nazik durdurma yolu yok; "Zorla kapat" kullanın.', 'zorla': True}
            _gunluk(kok, {'eylem': 'durdur (nazik)', 'mod': mod, 'pid': pid})
            return {'ok': True, 'bekle': 60}
        import psutil
        cocuk = p.children(recursive=True)
        for x in cocuk + [p]:
            try:
                x.kill()
            except psutil.Error:
                pass
        psutil.wait_procs(cocuk + [p], timeout=10)
        _gunluk(kok, {'eylem': 'zorla kapat', 'mod': mod, 'pid': pid, 'ayrinti': f'{len(cocuk)} alt süreçle'})
        return {'ok': True}
    if not j:
        return {'hata': 'Kayıt bulunamadı (kapanmış olabilir).'}
    if tur == 'kapat':
        if not j['bende'] or j['durum'] != 'sahipsiz':
            return {'hata': 'Yalnız bu bilgisayarda süreci olmayan (sahipsiz) kayıtlar kapatılabilir.'}
        tasinan = []
        for r in j['dosyalar']:
            f = kok / r
            if f.exists():
                tasinan.append(_tasi(f, f.parents[1] / '_kapanan' if f.parent.name.startswith('_') else f.parent / '_kapanan').relative_to(kok).as_posix())
        _gunluk(kok, {'eylem': 'sahipsiz kayıtları kapat', 'mod': mod, 'hedef_pc': pc, 'pid': pid, 'kayit': tasinan})
        return {'ok': True, 'tasinan': tasinan}
    if tur == 'terk':
        if j['bende'] or j['terk'] or j['yas'] <= TERK_SN:
            return {'hata': 'Yalnız 30 dakikadan uzun süredir yaşam sinyali gelmeyen başka bilgisayar işi terk edilmiş sayılabilir.'}
        tf = tr.terk_yolu(kok / j['ad'], pc, pid); tf.parent.mkdir(parents=True, exist_ok=True)
        tf.write_text(json.dumps({'pc': pc, 'pid': pid, 'isaretleyen_pc': ben, 'isaretleyen': os.environ.get('USERNAME', ''),
                                  'zaman': time.strftime('%d.%m.%Y %H:%M:%S'), 'son_sinyal_dk': round(j['yas'] / 60),
                                  'neden': neden or 'yaşam sinyali 30 dakikadan uzun süredir yok'}, ensure_ascii=False), encoding='utf-8')
        _gunluk(kok, {'eylem': 'terk edilmiş say', 'mod': mod, 'hedef_pc': pc, 'pid': pid, 'kayit': tf.relative_to(kok).as_posix()})
        return {'ok': True}
    return {'hata': 'bilinmeyen eylem'}
