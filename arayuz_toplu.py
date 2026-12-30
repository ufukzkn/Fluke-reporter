"""Arşiv raporu: klasör başına üretim, iş sırası, yerel kopya, çıktı klasörü ve ana liste."""
import collections
import cpu_sinir
import elle
import importlib.util
import json
import os
import pano_secim
import pathlib
import platform
import rapor_index
import shutil
import subprocess
import threading
import time
import toplu_rapor as tr
from arayuz_guncelle import BASLANGIC_KODU, _kod_imzasi, surum_no
from arayuz_ortak import (AG_BEKLEME, PALET_BG, PY, ROOT, SIRA_F, YAVAS_LOG, _ag_yolu_, ayar_oku, ayar_yaz, calisanlar, cihaz_sec, ekran_karti, eski_model, is_parcaciklari, sira_acik, sira_secenegi,
    kilit_bilgi, klasor_penceresi, onbellek_bakim, onbellek_gb, yavas_kaydet)
from rapor_index import OUT, rapor_dosya
from toplu_rapor import pid_canli
from urllib.parse import quote


class TopluUretim:
    """Arşiv raporu: klasör başına üretim, iş sırası, yerel kopya, çıktı klasörü ve ana liste. State bunu miras alır; kök, kilitler ve durum alanları oradadır."""
    # ---- Klasör başına toplu raporlar (toplu_rapor.py) ----
    TOPLU = {'hizli': 'Hızlı tarama', 'tam': 'Tam tarama'}

    KAPSAM_YOK = 'Bu üretimin hangi klasörlerle başladığı bu bilgisayarda kayıtlı değil. Klasörleri seçip yeniden başlatın; güncel raporlar yeniden üretilmez.'

    def _son_kapsam(self, mod):
        """Sürdür için: bu çıktı klasöründeki son çalıştırmanın kapsamı; o çalıştırma başka arşivdeyse uyarısıyla."""
        L = json.loads((OUT / f'_toplu_{mod}_kapsam.json').read_text(encoding='utf-8')); c = str(self.cikti_kok())
        if not L or isinstance(L[0], str):   # eski biçim: yalnız kapsam
            return {'son_kapsam': L}
        o = self.__dict__.setdefault('_baska_son', {})   # sayfa sık sorar: içerik karşılaştırması arşiv ve kayıt başına bir kez

        def baska(x):
            k = (str(self.root), x['arsiv'], json.dumps(x['ornek']))
            if k not in o:
                o[k] = self.baska_arsiv(x)
            return o[k]
        x = next((x for x in L if x['cikti'] == c), None) or next((x for x in L if not baska(x)), None)   # ikincisi: aynı arşiv başka yoldan açıldı
        if not x:
            return {'son_kapsam': [], 'baska_arsiv': self.KAPSAM_YOK}
        return {'son_kapsam': x['kapsam'], 'son_zorla': x.get('zorla', 0), **({'baska_arsiv': baska(x)} if baska(x) else {})}

    def _kapsam_yaz(self, mod, kapsam, zorla=0):   # Sürdür için; çıktı klasörü başına son çalıştırma, en yenisi başta. zorla: yeniden üretimin ilk başladığı an
        f = OUT / f'_toplu_{mod}_kapsam.json'; c = str(self.cikti_kok())
        try:
            L = [x for x in json.loads(f.read_text(encoding='utf-8')) if isinstance(x, dict) and x['cikti'] != c]
        except Exception:  # noqa: BLE001
            L = []
        rapor_index.yaz_atomik(f, json.dumps([{'cikti': c, 'kapsam': kapsam, 'zorla': zorla, **self.arsiv_izi(kapsam)}, *L[:19]], ensure_ascii=False), 5)

    def toplu_durum(self):
        modlar = []
        for mod, ad in self.TOPLU.items():
            d = self.cikti_kok() / ad
            if mod == 'tam' and not d.exists() and (d.parent / 'Tam analiz').is_dir():   # eski ad → yeni ad (raporlar korunur)
                try:
                    (d.parent / 'Tam analiz').rename(d)
                except OSError:
                    pass
            r = {'mod': mod, 'ad': ad, 'var': d.is_dir()}
            if d.is_dir():   # Dizin.html ortak dizinden eskiyse ya da eski biçimdeyse yeniden yazılır (arşiv tarama / sekme açılışı)
                tr.dizin_tazele(d, mod)
            try:
                r.update(self._son_kapsam(mod))
            except Exception:  # noqa: BLE001
                r.update(son_kapsam=[], baska_arsiv=self.KAPSAM_YOK)   # boş kapsam "bütün arşiv" demek: Sürdür onunla başlamasın
            try:   # sayılar her zaman diskteki ortak dizinden (bütün raporlar); ağda o an okunamazsa son okunan kullanılır
                try:
                    dz = tr.dizin_oku(d); self._dz_son = {**getattr(self, '_dz_son', {}), mod: (str(d), dz)}
                except OSError as ex:
                    o = getattr(self, '_dz_son', {}).get(mod)
                    if not o or o[0] != str(d):
                        r['dizin_hata'] = str(ex); raise
                    dz = o[1]; r['dizin_eski'] = True; r['dizin_hata'] = str(ex)
                if not dz and not (tr.sis(d) / '_dizin.json').exists():
                    raise FileNotFoundError
                r['sonlar'] = [{'yol': x['yol'], 'ad': x['yol'].rsplit('/', 1)[-1], 'birim': x.get('birim', ''), 'zaman': x['zaman'], 'ureten': tr.ureten(x)}
                               for x in sorted(dz, key=lambda x: -x.get('zaman', 0))[:5] if x.get('zaman')]
                r.update(rapor=len(dz), pano=sum(x['pano'] for x in dz), cekim=sum(x['cekim'] for x in dz),
                         acil=sum(x['Acil'] for x in dz), oncelikli=sum(x.get('Öncelikli', 0) for x in dz), izle=sum(x.get('İzle', 0) for x in dz), tarih=time.strftime('%d.%m.%Y %H:%M', time.localtime((tr.sis(d) / '_dizin.json').stat().st_mtime)))
            except Exception:  # noqa: BLE001
                pass
            pr = self.toplu_p.get(mod)
            benim = r['calisiyor'] = pr is not None and pr.poll() is None   # klasör okunamasa da bilinir: iş ikinci kez başlatılmasın
            try:
                g = tr.sis(d) / '_uretim_gunlugu.txt'
                try:
                    sat = g.read_text(encoding='utf-8').strip().splitlines()
                except FileNotFoundError:   # bu klasöre ilk üretim: günlük henüz yazılmadı
                    sat = []
                bas = max((i for i, x in enumerate(sat) if ' BASLA ' in x), default=None)
                # yerel kopya BASLA'dan önce yazılır: son çalıştırma kopyanın ilk satırından başlar (kopyada kaldıysa BASLA hiç yoktur)
                kb = max((i for i, x in enumerate(sat) if ' KOPYA ' in x and ' çekim, ' in x), default=None)
                if kb is not None and (bas is None or kb > bas or all(' KOPYA ' in x or 'yerel kopya' in x for x in sat[kb:bas])):
                    bas = kb
                son = sat[bas:] if bas is not None else []
                bitti = bool(son) and any(k in son[-1] for k in (' BITTI ', ' DURDURULDU ', ' IPTAL ', ' HATA yerel kopya'))
                cl = calisanlar(d); ben = platform.node()
                r['calisiyor'] = benim or any(x.get('pc') == ben for x in cl)   # bu bilgisayarın üretimi (uygulama yeniden açılmış olabilir)
                kendi = [x for x in cl if x.get('pc') == ben and x.get('ilerleme')]
                if r['calisiyor'] and kendi:   # bu çalıştırmanın canlı sayaçları (klasör bitince güncellenir)
                    r['ilerleme'] = max(kendi, key=lambda x: x.get('basla_ts', 0))['ilerleme']
                kk = [x for x in cl if x.get('pc') == ben and x.get('kopya')]
                if r['calisiyor'] and kk:   # yerel kopya aşaması (rapor üretimi başlamadan): çubukta gösterilir
                    r['kopya'] = max(kk, key=lambda x: x.get('basla_ts', 0))['kopya']
                r['durduruluyor'] = r['calisiyor'] and tr.durdur_yolu(d, platform.node()).exists()
                diger = [x for x in cl if x.get('pc') != ben]
                kl = kilit_bilgi(d)
                if kl and not kl.get('bende'):
                    diger.append(kl); r['eski_surum'] = True
                elif kl:   # bu bilgisayarda eski sürümle başlatılmış üretim hâlâ sürüyor: arayüzden durdurulabilir
                    r['eski_bende'] = {'pid': kl.get('pid'), 'basla': kl.get('basla')}
                if diger:   # ortak klasörde başka bilgisayar da üretiyor: klasörler paylaşılır, aynı rapor iki kez üretilmez
                    r['baska_pc'] = ', '.join(f"{x.get('pc')} ({x.get('kullanici', '')})" for x in diger)
                r['son'] = [x[11:] for x in son[-6:]]
                r['cihaz_ad'] = next((x.split(' CIHAZ ', 1)[1] for x in reversed(son) if ' CIHAZ ' in x), '')   # modelin çalıştığı cihaz
                if son:
                    import re as _re
                    mm = next((m for m in (_re.search(r'birim=(\d+)', x) for x in son if ' BASLA ' in x) if m), None); r['birim'] = int(mm.group(1)) if mm else None
                    r['biten'] = len({x.split('[', 1)[1].split('/', 1)[0] for x in son if ' TAMAM [' in x})
                    duz = {x.split(' DUZELDI ', 1)[1].strip().replace('\\', '/') for x in son if ' DUZELDI ' in x}   # kendiliğinden yeniden denemede düzelenler
                    r['hata'] = sum(1 for x in son if ' HATA ' in x and 'yerel kopya' not in x
                                    and not ((mm := _re.search(r' HATA (.+?)(?: bölüm \d+)?: ', x)) and mm.group(1).replace('\\', '/') in duz))
                    kt = next((x for x in son if ' KOPYA tamam' in x), None)   # bu çalıştırmada yerel kopya yapıldı mı, kaç sn
                    mm = _re.search(r'· (\d+) sn', kt or ''); r['kopya_sn'] = int(mm.group(1)) if mm else None
                    hat = {}
                    for x in son:   # bu çalıştırmanın hataları, klasör bazında (yeniden denemek için)
                        mm = _re.search(r' HATA (.+?)(?: bölüm \d+)?: (.*)$', x)
                        if mm and (self.root / mm.group(1)).is_dir():
                            hat[mm.group(1).replace('\\', '/')] = mm.group(2)[:220]
                    r['hatalar'] = [{'birim': k, 'mesaj': v} for k, v in hat.items() if k not in duz]
                    r['durduruldu'] = ' DURDURULDU ' in son[-1] and not r['calisiyor'] and son[-1] != self.iptal_isareti(mod)
                    t0 = time.mktime(time.strptime(son[0][:19], '%d.%m.%Y %H:%M:%S'))
                    r['basla'] = son[0][:16]
                # tüm arşiv süresi: en çok klasörlü, BITTI ile biten son çalıştırma (sonraki kısmi düzeltmeler sayılmaz)
                tum = None
                for i, x in enumerate(sat):
                    if ' BASLA ' not in x:
                        continue
                    mb = _re.search(r'birim=(\d+)', x); n = int(mb.group(1)) if mb else 0
                    bit = next((y for y in sat[i + 1:] if ' BASLA ' in y or ' BITTI ' in y or ' DURDURULDU ' in y or ' IPTAL ' in y), None)
                    j = sat.index(bit, i + 1) if bit else i
                    uretti = any(' TAMAM ' in y and 'güncel' not in y for y in sat[i + 1:j])
                    if bit and ' BITTI ' in bit and uretti and (tum is None or n >= tum[0]):
                        tum = (n, x[:16], round((time.mktime(time.strptime(bit[:19], '%d.%m.%Y %H:%M:%S'))
                                                 - time.mktime(time.strptime(x[:19], '%d.%m.%Y %H:%M:%S'))) / 60))
                if tum:
                    r['tum'] = {'birim': tum[0], 'basla': tum[1], 'dk': tum[2]}
                # hız (tahmini süre için): üretim yapan son çalıştırmanın süresi / ürettiği çekim (güncel diye atlananlar sayılmaz)
                olculen = 0   # az çekimli çalıştırmada modelin yüklenmesi baskın: 100 çekimi geçen son çalıştırma, yoksa en büyüğü
                for i in reversed([i for i, x in enumerate(sat) if ' BASLA ' in x]):
                    bit = next((y for y in sat[i + 1:] if ' BASLA ' in y or ' BITTI ' in y or ' DURDURULDU ' in y or ' IPTAL ' in y), None)
                    if not bit or ' BASLA ' in bit:
                        continue
                    j = sat.index(bit, i + 1)
                    ur = [y for y in sat[i + 1:j] if ' TAMAM ' in y and 'güncel' not in y]
                    n = sum(int(m_.group(1)) for y in ur for m_ in [_re.search(r' · (\d+) çekim · ', y)] if m_)
                    ya = sum(int(m_.group(1)) for y in ur for m_ in [_re.search(r' · (\d+) yeni analiz', y)] if m_)
                    if n >= 10 and n > olculen:
                        olculen = n
                        sn = time.mktime(time.strptime(bit[:19], '%d.%m.%Y %H:%M:%S')) - time.mktime(time.strptime(sat[i][:19], '%d.%m.%Y %H:%M:%S'))
                        r['hiz'] = round(max(sn, 1) / n, 2)
                        r['hiz_yeni'] = ya / n if any(' yeni analiz' in y for y in ur) else None   # ölçülen çalıştırmada yeni analiz oranı
                        if n >= 100:
                            break
                rt0 = max([self.toplu_t0.get(mod, 0)] + [x.get('basla_ts', 0) for x in cl if x.get('pc') == ben]) if r['calisiyor'] else 0
                if rt0 and (not son or t0 < rt0 - 120):   # yeni çalıştırma henüz günlüğe yazmadı: sabahki eski çalıştırmanın süresi/sayaçları gösterilmez
                    son = []; r.update(son=[], biten=0, birim=None, hata=0, hatalar=[], kopya_sn=None, basla=time.strftime('%d.%m.%Y %H:%M', time.localtime(rt0)),
                                       sure_dk=round((time.time() - rt0) / 60, 1))
                if son:   # geçen süre: BASLA'dan şimdiye (çalışırken canlı), bitmişse son satıra dek (15.12: tum yoksa hiç hesaplanmıyordu, "0 dk")
                    r['sure_dk'] = round(((time.time() if r['calisiyor'] else time.mktime(time.strptime(son[-1][:19], '%d.%m.%Y %H:%M:%S'))) - t0) / 60, 1)
                    mb_ = _re.search(r' (?:BITTI|DURDURULDU)\b.* · (\d+) dk', son[-1]) if bitti else None
                    if mb_:   # bitmiş işin kendi ölçtüğü süre (işin başından: yerel kopya ve hazırlık dahil)
                        r['sure_dk'] = max(r['sure_dk'], float(mb_.group(1)))
            except Exception:  # noqa: BLE001
                pass
            modlar.append(r)
        gruplar = sorted({p['grup_yol'] for p in self.status if p.get('grup_yol')})   # IS2 içeren en üst klasörler (taramadan)
        return {**self.ayar_ozeti(), 'gruplar': gruplar, 'modlar': modlar,
                'kuyruk': [{**k, 'kapsam_ad': ', '.join(k['kapsam']) or 'Tüm arşiv'} for k in self.kuyruk], 'kuyruk_hata': self.kuyruk_hata,
                'diger_sira': self.diger_siralar(),
                'birimler': self.toplu_birimler()}

    def _arsiv_var(self):   # ağ yanıt vermezse 1,5 sn sonra son bilinen durum; hiç bilinmiyorsa en çok 10 sn beklenir
        # os.path.isdir: Path.is_dir ağ hatalarında (WinError 59, 64, 121, 1231) False dönmüyor, hata fırlatıyor
        k = ('arsiv', str(self.root))
        return bool(AG_BEKLEME.al(k, lambda: os.path.isdir(self.root), 1.5 if AG_BEKLEME.biliniyor(k) else 10)[0])

    def is_listesi(self):
        """İş yönetimi listesi; ortak klasör yavaşsa son bilinen liste ve kaç saniyelik olduğu."""
        import is_yonetimi
        kok = self.cikti_kok(); r, yas, yeni = AG_BEKLEME.al(('isyon', str(kok)), lambda: is_yonetimi.listele(kok, self.TOPLU), 4)
        return {**r, 'eski_sn': None if yeni else round(yas)} if r else {'bekliyor': True}

    def ayar_ozeti(self):   # Ayarlar sayfasının ihtiyacı: hızlı (rapor klasörleri taranmaz); toplu durumunun da parçası
        a = ayar_oku()
        return {**self.liste_yeri_ozet(), 'arsiv': str(self.root) if self.secili else '', 'arsiv_var': self.secili and self._arsiv_var(), 'arsiv_secili': self.secili,
                'yeniden_baslat': _kod_imzasi() > BASLANGIC_KODU + 1,
                'ensemble_var': all((ROOT / rapor_index.model_yolu(m)).exists() for m in rapor_index.UCLU) and importlib.util.find_spec('ultralytics') is not None,   # program dosyaları güncellendi, süreç eski
                'cikti': str(self.cikti_kok()) if (self.secili or a.get('cikti')) else '', 'cikti_ozel': bool(a.get('cikti')),
                'tek_cikti': str(self.tek_kok()), 'tek_ozel': bool(a.get('tek_cikti')), 'yapi': a.get('yapi', 'agac'),
                'excel': bool(a.get('excel')), 'pdf': a.get('pdf', True) is not False, 'max_mb': a.get('max_mb', 15),
                'palet': a.get('palet') if a.get('palet') in PALET_BG else 'mevcut',
                'kopya_sakla': bool(a.get('kopya_sakla')), 'oto_onay': a.get('oto_onay', True) is not False, 'sira_modeli': sira_acik(), 'eski_model': eski_model(), 'ekran_karti': ekran_karti(), 'cpu_sinir': self.cpu_yuzde(), 'onbellek_gb': onbellek_gb(), 'oto_toparla': a.get('oto_toparla', True) is not False, 'calisma_sakla': bool(a.get('calisma_sakla')), 'arsiv_agda': bool(self.secili and _ag_yolu_(self.root)), 'kopya_gb': self.kopya_boyutu() / 1e9}

    def toplu_eksik(self, mod, bekle=3):
        """Hesap arka planda, tür başına tek iş parçacığında: istek en çok `bekle` sn bekler, sonra son bilinen sonucu
        (yoksa boş + hesaplaniyor) döner. Eskiden her sekme açılışı yeni bir hesap başlatıyordu; ağda biri 15-20 dk
        sürüyor, üst üste 6'sı birikince pencerenin bütün bağlantıları doluyor, Ayarlar dahil hiçbir sayfa açılmıyordu
        (20.12.2026 şirket PC günlüğü)."""
        if mod not in self.TOPLU:
            return {'birimler': []}
        self._eks_th = getattr(self, '_eks_th', {}); self._eks_son = getattr(self, '_eks_son', {}); self._eks_hata = getattr(self, '_eks_hata', {})
        th = self._eks_th.get(mod)
        if mod in self._eks_son and th is not None and not th.is_alive() and self._mod_calisiyor(mod):
            # o tür üretilirken her klasör bitince dizin değişir ve hesap baştan başlardı: üretim boyunca ağ sürekli taranıyordu
            # (20.12.2026 günlüğü: her istek 3 sn bekliyordu). Üretim sürerken son sonuç; bitince bir kez yeniden hesaplanır.
            return {**self._eks_son[mod], 'hesaplaniyor': False}
        if th is None or not th.is_alive():
            def is_():
                try:
                    self._eks_son[mod] = self._toplu_eksik_hesap(mod); self._eks_hata.pop(mod, None)
                except Exception as e:  # noqa: BLE001
                    self._eks_hata[mod] = str(e) if isinstance(e, tr.DizinHatasi) else f'Klasörler denetlenemedi ({tr.hata_kodu(e) if isinstance(e, OSError) else repr(e)})'
                    yavas_kaydet(f'HATA eksik hesabı {mod}: {e}')
            th = threading.Thread(target=is_, daemon=True, name=f'eksik_{mod}'); th.start(); self._eks_th[mod] = th
        th.join(bekle)
        son = self._eks_son.get(mod); h = self._eks_hata.get(mod); ek = {'hata': h} if h else {}   # hata sürekli "hesaplanıyor" görünmesin
        if son is None:
            return {'birimler': [], 'hesaplaniyor': not h, **ek}
        return {**son, 'hesaplaniyor': th.is_alive(), **ek}

    def _mod_calisiyor(self, mod):
        T = self._toplu_son if self._toplu_son and 'modlar' in self._toplu_son else None
        return bool(T and any(x.get('mod') == mod and x.get('calisiyor') for x in T['modlar']))

    def _iste(self, mod):
        """Klasör çalışan ya da sırada bekleyen bir işte mi: birim → 'calisiyor' / 'sirada' / ''. Toparla aynı klasörü ikinci kez başlatmasın."""
        p = self.toplu_p.get(mod); L = [('sirada', k['kapsam']) for k in self.kuyruk if k['mod'] == mod]
        if p.poll() is None if p else self._mod_calisiyor(mod):
            try:
                L.insert(0, ('calisiyor', self._son_kapsam(mod)['son_kapsam']))
            except (OSError, ValueError, LookupError):   # kapsamı bilinmiyor: hiçbir klasör "işte" sayılmaz
                pass
        bitti = set()   # bu çalıştırmada raporu yazılmış klasörler: sonradan konan işareti o iş artık göremez, yeniden sıraya girmeli
        if L and L[0][0] == 'calisiyor':
            try:
                bitti = {tr.birim_of(x) for x in tr.dizin_oku(self.cikti_kok() / self.TOPLU[mod]) if x.get('zaman', 0) >= self.toplu_t0.get(mod, float('inf'))}
            except OSError:
                pass
        return lambda b: next((d for d, K in L if (not K or any(b == k or b.startswith(k + '/') for k in K)) and not (d == 'calisiyor' and b in bitti)), '')

    def elle_bekleyen(self):
        """Elle işareti değişip raporu henüz yenilenmemiş klasörler (Toparla yeniler). Klasörleri taramaz, yalnız rapor listesini
        okur: `toplu_eksik` ağda dakikalar sürebildiği için pano sayfası da bunu kullanır (28.12.2026)."""
        out = {}
        for mod in self.TOPLU:
            try:
                fark = tr.elle_fark(tr.dizin_oku(self.cikti_kok() / self.TOPLU[mod]), mod == 'hizli')
            except OSError:   # rapor listesi okunamadı: Arşiv raporu sayfası bunu zaten kendi kartında söylüyor
                continue
            E = elle.hepsi(mod == 'hizli') if fark else {}; iste = self._iste(mod)
            for birim, S in sorted(fark.items()):
                for s in sorted(S):
                    ne = [e['neden'] if e.get('karar') == 'kapat' else f"seviye {e['sev']}" if e.get('karar') == 'seviye' else 'eklenen eleman' for e in E.get(s, [])]
                    for d in self.idx.q('SELECT grup, pano, yol FROM dosya WHERE sha=? ORDER BY yol LIMIT 1', (s,)):
                        x = out.setdefault(s, {'sha': s, 'grup': d['grup'], 'pano': d['pano'], 'dosya': d['yol'].rsplit('/', 1)[-1], 'ne': [], 'birim': birim, 'mod': [], 'is': {}})
                        x['mod'].append(mod); x['is'][mod] = iste(birim); x['ne'] = x['ne'] or [f'{n} {a}' if n > 1 else a for a, n in collections.Counter(ne).items()]
        return {'cekim': [{**x, 'ne': x['ne'] or ['işaret geri alındı']} for x in out.values()]}

    def _toplu_eksik_hesap(self, mod):
        """Toplu raporu güncel olmayan klasörler ve nedeni: yeni (hiç üretilmemiş), degisti (yeni / değişen çekim),
        bicim (istenen PDF/Excel eksik), surum (yalnız program ya da eşikler değişti). Toplu üretimle aynı imzalar kullanılır."""
        if mod not in self.TOPLU or not self.root.is_dir():
            return {'birimler': []}
        hedef = self.cikti_kok() / self.TOPLU[mod]; df = tr.sis(hedef) / '_dizin.json'
        a = ayar_oku(); bicim = [b for b, on in (('.pdf', a.get('pdf', True) is not False), ('.xlsx', bool(a.get('excel')))) if on]
        anahtar = (self.t, df.stat().st_mtime if df.exists() else 0, tuple(bicim), a.get('max_mb', 15), len(a.get('gizli_uyari', [])), str(self.root), str(hedef), _kod_imzasi(),
                   pano_secim.YEREL.stat().st_mtime if pano_secim.YEREL.exists() else 0, repr(sorted(elle.hepsi(mod == 'hizli').items())))
        self._eks = getattr(self, '_eks', {})
        if self._eks.get(mod, (None,))[0] == anahtar:
            return self._eks[mod][1]
        dz = tr.dizin_oku(hedef)   # okunamazsa OSError: son bilinen liste kalır, bütün klasörler "hiç üretilmemiş" görünmez
        elle_e = tr.elle_eskiyen(dz, mod == 'hizli')   # üretimdeki ölçüt (uretilecekler)
        by = {}
        for x in dz:
            by.setdefault(tr.birim_of(x), []).append(x)
        out, sha_of, tum, bl = [], None, {}, list(tr.birimler(self.root, [''], haric=[hedef.parent, hedef]))
        try:
            dokum = {f.name for f in (tr.sis(hedef) / '_kaynak').iterdir()}
        except OSError:
            dokum = set()
        for b, uy in bl:
            rel = b.relative_to(self.root).as_posix(); es = by.get(rel); ki, n = tr.kaynak_imza(self.root, uy); tum[rel] = n
            if not es:
                out.append({'birim': rel, 'neden': 'yeni', 'cekim': n, 'yeni': n, 'ne': ['hiç üretilmemiş']}); continue
            im = tr.parca_imza(self.root, uy); ad = sorted({k for x in es for k in tr.ad_degisen(x, im)})
            if es[0].get('ki') == ki and tr.dokum_yolu(hedef, rel).name not in dokum:   # eski raporların çekim listesi: sonraki değişiklikte hangi dosya olduğu bilinsin
                tr.dokum_yaz(hedef, rel, ki, tr.kaynak_dokum(self.root, uy))
            yarim = any(not e.get('oi') for e in es)   # son üretimde bir dosyası yazılamadı (birinde açıktı)
            oi_ok = not yarim and es[0].get('oi') in tr.ortak_imzalar(self.root, uy, tr.kabul_anahtarlari(mod))
            eksik = tr.bicim_eksik(hedef, es, bicim)
            buyuk = '.pdf' in bicim and tr.sinir_asan(es, float(a.get('max_mb', 15))) \
                and f"{mod}|{rel}|buyuk|{a.get('max_mb', 15)}" not in set(a.get('gizli_uyari', []))   # kullanıcı kapattıysa gösterilmez
            if oi_ok and not ad and not eksik and not buyuk and rel not in elle_e and len(es) == es[0].get('bolumler', 1):
                continue
            if es[0].get('ki'):   # kaynak imzası olan kayıt: çekimler değişti mi kesin bilinir
                degisti = es[0]['ki'] != ki; yeni = max(0, n - es[0].get('n_is2', n)) if degisti else 0
            else:   # eski kayıt (kaynak imzası yok): benzersiz çekim sayısından ("(2)" kopyaları aynı çekimdir; önbellekteki sha ile)
                if sha_of is None:
                    sha_of = {r['yol']: r['sha'] for r in self.idx.q('SELECT yol, sha FROM dosya')}
                fl = {f.relative_to(self.root).as_posix() for d in uy for f in pathlib.Path(d).rglob('*') if f.suffix.lower() == '.is2'}
                once = sum(e['cekim'] for e in es); simdi = len({sha_of.get(f, f) for f in fl})
                degisti = simdi > once; yeni = max(0, simdi - once)
            fark = tr.dokum_fark(hedef, rel, es[0].get('ki'), tr.kaynak_dokum(self.root, uy)) if degisti and es[0].get('ki') else None
            ne = (tr.fark_yazi(fark) if fark else [f'{yeni} yeni çekim' if yeni else 'çekimler değişti']) if degisti else []
            e_im = es[0].get('im') or {}
            ne += [{'liste': 'pano listesi (Excel) değişti', 'secim': 'çekimlerin panosu seçildi'}[k] for k in ad if k == 'secim' or not degisti]
            if e_im:
                ne += [t for k, t in (('esik', 'eşikler değişti'), ('surum', 'program sürümü değişti')) if e_im.get(k) != im[k]]
            elif not oi_ok and not degisti:
                ne.append('eşikler ya da program sürümü değişti')
            ne += ['bir dosyası son üretimde yazılamadı (açık olabilir)'] if yarim else []
            ne += ['elle işaretler değişti'] if rel in elle_e else []
            ne += (['PDF/Excel eksik'] if eksik else []) + (['bölümü MB sınırını aşıyor'] if buyuk else [])
            if fark:
                yeni = len(fark['yeni'])
            out.append({'ne': ne, 'fark': {k: [y[len(rel) + 1:] if y.startswith(rel + '/') else y for y in v[:40]] for k, v in fark.items() if v} if fark else None,
                        'birim': rel, 'neden': 'degisti' if degisti else 'ad' if ad else 'yazilamadi' if yarim and all(e_im.get(k) == im[k] for k in ('esik', 'surum')) else 'surum' if not oi_ok else 'bicim' if eksik else 'buyuk' if buyuk else 'elle' if rel in elle_e else 'bicim',
                        'cekim': n, 'yeni': yeni, 'anahtar': f"{mod}|{rel}|buyuk|{a.get('max_mb', 15)}"})
        r = {'birimler': out, 'toplam': len(by), 'eski_ad': tr.eski_adli(self.root, hedef, by, bl), 'tum': tum}   # tum: bütün klasörlerin çekim sayısı (tahmini süre için)
        self._eks[mod] = (anahtar, r)
        return r

    def toparla_plan(self, mod):
        """"Toparla": üretim kararı gerektirmeyen bozuklukları toplar (yeni çekim / sürüm değişikliği dahil değil):
        sınırı aşan bölüm, eksik PDF/Excel, hata veren klasör, dizinde olmayan artık rapor dosyası, bu bilgisayarın sahipsiz
        kayıtları, eskimiş Dizin.html. Hiçbir şey silinmez: artık dosyalar _eski/, kayıtlar _kapanan/ altına taşınır."""
        import is_yonetimi
        if mod not in self.TOPLU or not self.root.is_dir():
            return {'yeniden': [], 'suren': [], 'acik': [], 'artik': [], 'kayit': [], 'dizin': False}
        hedef = self.cikti_kok() / self.TOPLU[mod]
        E = self.toplu_eksik(mod)['birimler']
        yeniden = {b['birim']: b['neden'] for b in E if b['neden'] in ('buyuk', 'bicim', 'yazilamadi')}
        # son bilinen toplu durum yeter (yalnız hata listesi okunur); her seferinde baştan hesap ağda dakikalar sürüyordu (19.12.2026)
        m = next((x for x in (self._toplu_son if self._toplu_son and 'modlar' in self._toplu_son else self.toplu_durum())['modlar']
                  if x['mod'] == mod), {})
        try:   # elle işaretlenen çekimin klasörü: rapor bir kez yenilensin
            for b in tr.elle_eskiyen(tr.dizin_oku(hedef), mod == 'hizli'):
                yeniden.setdefault(b, 'elle')
        except OSError:
            pass
        for h in m.get('hatalar') or []:   # okunabilir çekimi olmayan klasör yeniden üretilerek düzelmez (veri sorunu): Toparla'ya girmez
            if 'Okunabilir IS2' not in h.get('mesaj', ''):
                yeniden.setdefault(h['birim'].replace('\\', '/'), 'hata')
        iste = self._iste(mod); suren = [{'birim': b, 'durum': d} for b in sorted(yeniden) if (d := iste(b))]
        for x in suren:
            yeniden.pop(x['birim'])
        artik, acik = [], []
        try:
            dz = tr.dizin_oku(hedef)
        except OSError:
            dz = None
        for b in [b for b, n in sorted(yeniden.items()) if n in ('yazilamadi', 'hata')]:   # dosyası hâlâ açık: yeniden üretmek yine yazamaz; kapanınca toparlanır
            if F := tr.yazilamayan_dosyalar(hedef, [x for x in dz or [] if tr.birim_of(x) == b]):
                yeniden.pop(b); acik.append({'birim': b, 'dosya': F})
        if dz is not None:   # dizindeki her klasörde, dizinde adı geçmeyen rapor dosyaları (yarım kalmış / eski bölümler)
            beklenen = {}
            for x in dz:
                beklenen.setdefault(tr.birim_of(x), set()).add(x['yol'].rsplit('/', 1)[-1].rsplit('.', 1)[0])
            for b, adlar in beklenen.items():
                d = hedef / b
                # yalnız programın verdiği adlar; başka bilgisayarın şu an yayımladığı klasöre ve son 10 dakikanın dosyasına dokunulmaz
                fazla = [f for f in (d.iterdir() if d.is_dir() else []) if f.is_file() and f.suffix.lower() in ('.pdf', '.xlsx') and f.stem not in adlar and rapor_index.program_adi(f.stem)]
                if fazla and tr.kilit_oku(tr.sis(hedef) / '_kilit' / (tr.birim_ozeti(b) + '.json')):
                    continue
                fazla = [f for f in fazla if tr.simdi(hedef) - f.stat().st_mtime > 600]
                if fazla:
                    try:
                        oteki = tr.oteki_raporlar(hedef, b)
                    except OSError:   # kimin olduğu bilinmiyor: dokunulmaz
                        continue
                    artik += [f.relative_to(hedef).as_posix() for f in fazla if f.stem not in oteki]
        kayit = [j for j in is_yonetimi.listele(self.cikti_kok(), self.TOPLU)['isler'] if j['mod'] == mod and j['bende'] and j['durum'] == 'sahipsiz']
        dizin = (tr.sis(hedef) / '_dizin.json').exists() and (not (hedef / 'Dizin.html').exists()
                                                       or (hedef / 'Dizin.html').stat().st_mtime < (tr.sis(hedef) / '_dizin.json').stat().st_mtime)
        return {'yeniden': [{'birim': k, 'neden': v} for k, v in sorted(yeniden.items())], 'suren': suren, 'acik': acik, 'artik': artik,
                'kayit': [{'pid': j['pid'], 'pc': j['pc']} for j in kayit], 'dizin': dizin, 'calisiyor': bool(m.get('calisiyor') or ((p := self.toplu_p.get(mod)) and p.poll() is None))}   # yeni başlayan iş son bilinen durumda henüz yok

    def toparla(self, mod, cihaz='oto', ensemble=False):
        import is_yonetimi
        P = self.toparla_plan(mod); hedef = self.cikti_kok() / self.TOPLU[mod]; yap = []
        if P['artik']:   # silinmez: <tür>/_eski/<zaman>/<aynı yol>
            ek = hedef / '_eski' / time.strftime('%Y%m%d-%H%M%S')
            kalan = []
            for r in P['artik']:
                try:
                    (ek / r).parent.mkdir(parents=True, exist_ok=True); os.replace(hedef / r, ek / r)
                except OSError:
                    kalan.append(r.rsplit('/', 1)[-1])
            if n := len(P['artik']) - len(kalan):
                yap.append(f'{n} artık dosya _eski klasörüne taşındı')
            if kalan:
                yap.append(f"{len(kalan)} artık dosya taşınamadı, birinde açık olabilir: {', '.join(kalan[:3])}")
        for k in P['kayit']:
            if not is_yonetimi.eylem(self.cikti_kok(), self.TOPLU, 'kapat', mod, k['pc'], k['pid']).get('hata'):
                yap.append(f"sahipsiz kayıt kapatıldı (pid {k['pid']})")
        tr.dizin_tazele(hedef, mod, zorla=True)
        if P['suren']:
            yap.append(f"{len(P['suren'])} klasör zaten " + ('yenileniyor' if any(x['durum'] == 'calisiyor' for x in P['suren']) else 'sırada'))
        if P['yeniden']:
            if P['calisiyor']:
                x = self.toplu_sira(mod, [b['birim'] for b in P['yeniden']], False, cihaz, ensemble)
                yap.append(x['hata'] if x.get('hata') else f"{len(P['yeniden'])} klasör sıraya eklendi, çalışan iş bitince başlar")
            else:
                x = self.toplu_baslat(mod, [b['birim'] for b in P['yeniden']], False, cihaz, ensemble)
                yap.append(x['hata'] if x.get('hata') else f"{len(P['yeniden'])} klasör yeniden üretiliyor")
        is_yonetimi._gunluk(self.cikti_kok(), {'eylem': 'toparla', 'mod': mod, 'ayrinti': yap})
        yavas_kaydet(f"TOPARLA uygulandı {mod}: yeniden={[(x['birim'], x['neden']) for x in P['yeniden']]} artik={P['artik']} "
                     f"kayit={P['kayit']} → {' · '.join(yap) or 'yalnız rapor listesi yenilendi'}"[:2000])   # teşhis
        return {'ok': True, 'yapilan': yap}

    def eski_adliyi_kaldir(self, mod, birim):
        """Adı değişen klasörün eski adla duran raporu: listeden çıkar, dosyaları _eski klasörüne (kullanıcı onaylayınca)."""
        if mod not in self.TOPLU or self._mod_calisiyor(mod):
            return {'hata': 'Üretim sürüyor; bitince yeniden deneyin'}
        hedef = self.cikti_kok() / self.TOPLU[mod]
        if birim not in {x['birim'] for x in self._toplu_eksik_hesap(mod).get('eski_ad', [])}:   # arada klasör geri gelmiş olabilir
            return {'hata': 'Bu klasör artık eski adlı görünmüyor; sayfayı yenileyin'}
        try:
            n = tr.eski_adliyi_kaldir(hedef, birim)
        except OSError as e:
            return {'hata': str(e)}
        tr.dizin_tazele(hedef, mod, zorla=True); yavas_kaydet(f'ESKİ AD {mod}: {birim} raporu kenara alındı ({n} dosya)')
        return {'ok': True, 'dosya': n}

    def gunluk_paketi(self):
        """Teşhis için tek metin dosyası: toplu üretim günlükleri, hata veren klasörlerin günlükleri, yavaş istekler.
        Rapor ya da IS2 içeriği girmez; yalnız günlük satırları (klasör adları, süreler, hata mesajları)."""
        def kuyruk(f, n):
            try:
                return '\n'.join(pathlib.Path(f).read_text(encoding='utf-8', errors='replace').splitlines()[-n:])
            except OSError as e:
                return f'(okunamadı: {e})'
        bol = [f'ThermalReporter günlük paketi · {time.strftime("%d.%m.%Y %H:%M:%S")} · sürüm {surum_no()}',
               f'arşiv ağda: {_ag_yolu_(self.root)} · çıktı ayrı klasör: {self.cikti_kok() != self.root / "RAPORLAR"}']
        T = self._toplu_son or {}
        for mod, ad in self.TOPLU.items():
            m = next((x for x in T.get('modlar') or [] if x.get('mod') == mod), {})
            bol.append(f'\n===== {ad}: rapor {m.get("rapor")} · hata {m.get("hata")} · çalışıyor {m.get("calisiyor")} =====')
            for h in m.get('hatalar') or []:
                bol.append(f'--- HATA {h["birim"]}: {h["mesaj"]}')
                g = self.toplu_gunluk(mod, h['birim'])
                for x in g.get('gunlukler') or []:
                    bol.append(f'[bölüm {x["bolum"]} · {x["zaman"]}]\n{x["metin"]}')
                if g.get('hata'):
                    bol.append(g['hata'])
            bol.append(f'--- üretim günlüğü (ortak, son 300 satır)\n' + kuyruk(tr.sis(self.cikti_kok() / ad) / '_uretim_gunlugu.txt', 300))
            bol.append(f'--- bu bilgisayardaki çalıştırma çıktısı (son 200 satır)\n' + kuyruk(OUT / f'_toplu_{mod}.log', 200))
        bol.append('\n===== yavaş istekler (son 400 satır) =====\n' + kuyruk(YAVAS_LOG, 400))
        bol.append('\n===== şu anki iş parçacıkları =====\n' + is_parcaciklari())
        d = OUT / '_teshis'; d.mkdir(parents=True, exist_ok=True)
        f = d / f'gunluk_{time.strftime("%Y%m%d_%H%M%S")}.txt'
        f.write_text(self.maskele('\n'.join(bol)), encoding='utf-8')
        return f

    def maskele(self, metin):
        """Paket herkese açık depoya gider: arşiv/çıktı yolları, sunucu adı/IP, bilgisayar ve kullanıcı adları gizlenir.
        Klasör (alan/pano) adları, süreler ve hata mesajları kalır."""
        import re
        for yol, ad in ((self.cikti_kok(), '<ÇIKTI>'), (self.root, '<ARŞİV>'), (OUT, '<YEREL>'), (ROOT, '<PROGRAM>'), (pathlib.Path.home(), '<EV>')):
            for v in {str(yol), str(yol).replace('\\', '/'), pathlib.Path(yol).as_posix()}:
                if len(v) > 3:
                    metin = re.sub(re.escape(v), lambda _m, a=ad: a, metin, flags=re.I)
        for k in {platform.node(), os.environ.get('USERNAME', ''), os.environ.get('COMPUTERNAME', ''), pathlib.Path.home().name}:
            if len(k) > 2:
                metin = re.sub(re.escape(k), '<GİZLİ>', metin, flags=re.I)
        metin = re.sub(r'(\\\\|//)[^\\/\s]+', r'\1<SUNUCU>', metin)   # UNC sunucu adı
        metin = re.sub(r'\b\d{1,3}(\.\d{1,3}){3}\b', '<IP>', metin)
        metin = re.sub(r'([A-Za-z]:[\\/]Users[\\/])[^\\/\s]+', r'\1<KULLANICI>', metin, flags=re.I)
        metin = re.sub(r'\S+ \([^)]*\) bilgisayarında', '<PC> (<KULLANICI>) bilgisayarında', metin)
        return metin

    def _bende_is_var(self):   # bu bilgisayarda süren üretim (başka bilgisayarınki güncellemeyi engellemez)
        try:
            if any(p and p.poll() is None for p in self.toplu_p.values()):
                return True
            if any(self.job(k).get('durum') in ('calisiyor', 'duraklatiliyor', 'kopyalaniyor') for k in list(self.jobs)):
                return True
            return any(x.get('pc') == platform.node() and x.get('pid') and pid_canli(x['pid'])
                       for m in self.TOPLU for x in calisanlar(self.cikti_kok() / self.TOPLU[m]))
        except Exception:  # noqa: BLE001
            return False

    def _is_suruyor(self):   # toplu üretim, sırada iş ya da çalışan tek rapor işi var mı (önbelleğe dokunan bakım için)
        try:
            return (any(m.get('calisiyor') for m in self.toplu_durum()['modlar']) or bool(self.kuyruk)
                    or any(self.job(k).get('durum') in ('calisiyor', 'duraklatiliyor') for k in list(self.jobs)))
        except Exception:  # noqa: BLE001
            return True

    def yeniden_analiz(self, mod, kapsam, cihaz='oto'):
        """Ayarlar › Bakım ve teşhis (21.12.2026): seçilen kısmın (tüm arşiv, fabrika ya da alan klasörü) bu türdeki analizlerini
        bu bilgisayarın önbelleğinden VE ortak analiz deposundan siler, sonra o kısmı "güncel olsa da yeniden üret" ile başlatır.
        Ortak depodan da silinmezse sonuçlar oradan geri gelirdi (eski "önbelleği temizle" bu yüzden baştan analiz ettirmiyordu).
        Görüntü kesitleri, raporlar, arşiv ve ayarlar değişmez."""
        from rapor_index import cache_dir
        if mod not in self.TOPLU:
            return {'hata': 'bilinmeyen tür'}
        if any(m.get('calisiyor') for m in self.toplu_durum()['modlar']) or self.kuyruk:
            return {'hata': 'Toplu üretim çalışıyor ya da sırada iş var; bitince yeniden deneyin.'}
        if any(self.job(k).get('durum') in ('calisiyor', 'duraklatiliyor') for k in list(self.jobs)):
            return {'hata': 'Çalışan bir rapor işi var; bitince yeniden deneyin.'}
        for k in kapsam:
            if not self._icinde(k):
                return {'hata': f'klasör bulunamadı: {k}'}
        on = [k.replace('\\', '/').strip('/') + '/' for k in kapsam]
        shas = {r['sha'] for r in self.idx.q('SELECT yol, sha FROM dosya') if r['sha'] and (not on or any(r['yol'].startswith(p) for p in on))}
        if not shas:
            return {'hata': 'Bu kısımda henüz okunmuş çekim yok; "Arşivi yeniden tara" ile tarayıp yeniden deneyin.'}
        hizli = mod == 'hizli'; ad = 'analiz_hizli.json' if hizli else 'analiz.json'
        yerel = ortak = 0
        for s in shas:
            try:
                (cache_dir(s) / ad).unlink(); yerel += 1
            except FileNotFoundError:
                pass
            except OSError as e:
                return {'hata': f'Önbellekteki bir dosya silinemedi (açık olabilir): {e}'}
        kok = self.cikti_kok() / '_sistem' / 'analiz_ortak'
        try:
            dizinler = [d for d in kok.iterdir() if d.is_dir()] if kok.is_dir() else []
        except OSError as e:
            return {'hata': f'Ortak analiz deposuna ulaşılamadı: {e}'}
        for d in dizinler:   # anahtar klasörleri: yalnız bu türünkiler (tam ↔ hızlı ayrı)
            try:
                if (d / '_anahtar.txt').read_text(encoding='utf-8').strip().endswith('|hizli') != hizli:
                    continue
                adlar = {e.name[:-5] for e in os.scandir(d) if e.name.endswith('.json')}
            except OSError:
                continue
            for s in shas & adlar:
                try:
                    (d / f'{s}.json').unlink(); ortak += 1
                except OSError:
                    pass
        yavas_kaydet(f'BAKIM yeniden analiz ({mod}) kapsam={kapsam or "tüm arşiv"}: {len(shas)} çekim · yerel {yerel} · ortak {ortak} silindi')
        x = self.toplu_baslat(mod, kapsam, True, cihaz)
        if x.get('hata'):
            return {'hata': f'Analizler silindi ({len(shas)} çekim) ama üretim başlatılamadı: {x["hata"]} Arşiv raporu sekmesinden başlatın.'}
        return {'ok': True, 'mesaj': f'{len(shas)} çekim yeniden analiz edilecek; {self.TOPLU[mod]} başladı (Arşiv raporu sekmesinde izleyebilirsiniz).'}

    def gunluk_gonder(self):
        import teshis_gonder
        try:
            f = self.gunluk_paketi()
        except Exception as e:  # noqa: BLE001
            return {'hata': f'Günlük toplanamadı: {e}'}
        ok, msg = teshis_gonder.gonder(f, 'gunluk') if not (ROOT / 'PAKET.txt').exists() else (False, 'sürüm paketi kurulumu')
        if ok:
            return {'ok': True, 'yer': msg, 'dosya': str(f)}
        try:   # GitHub kullanılamıyor (depo kapalı / paket kurulumu): ortak klasöre bırakılır, geliştirici oradan alır
            d = self.cikti_kok() / '_sistem' / 'teshis'; d.mkdir(parents=True, exist_ok=True)
            hedef = d / f'{platform.node()}_{f.name}'; shutil.copy2(f, hedef)
            return {'ok': True, 'yer': f'ortak klasör: {hedef}', 'dosya': str(f)}
        except OSError as e:
            return {'hata': f'Gönderilemedi: {msg}; ortak klasöre de yazılamadı: {e}', 'dosya': str(f)}

    def toplu_gunluk(self, mod, birim):   # toplu_rapor'un ara klasöründeki (bölüm başına) uretim.log'lar, son 150 satır
        import hashlib
        if mod not in self.TOPLU:
            return {'hata': 'bilinmeyen tür'}
        d = OUT / '_toplu' / mod / tr.birim_ozeti(birim)
        out = []
        for f in sorted(d.glob('*/uretim.log')) if d.is_dir() else []:
            sat = f.read_text(encoding='utf-8', errors='replace').splitlines()
            out.append({'bolum': f.parent.name.lstrip('b').replace('_', ''), 'metin': '\n'.join(sat[-150:]),
                        'zaman': time.strftime('%d.%m %H:%M', time.localtime(f.stat().st_mtime))})
        return {'birim': birim, 'gunlukler': out} if out else {'hata': 'Bu klasörün günlüğü bu bilgisayarda yok (başka bilgisayarda üretilmiş olabilir).'}

    def toplu_birimler(self):   # kapsam seçimi için rapor birimleri (alan klasörleri), arşiv taramasından
        return sorted({p['alan_yol'] for p in self.status if p.get('alan_yol') and '/' in p['alan_yol']})

    def paket_eksik(self):   # üretimden önce: eksik Python paketi varsa açık mesaj (yoksa iş başlar, alt süreçte çöker)
        if getattr(self, '_paket_tamam', False):
            return None
        r = subprocess.run([PY, '-X', 'utf8', '-c',
                            'import importlib.util as u;t=u.find_spec("torch") and u.find_spec("ultralytics")\n'
                            'E=[m for m in ("PIL","openpyxl","reportlab","numpy","cv2","psutil","onnxruntime") if u.find_spec(m) is None and not (m=="onnxruntime" and t)]\n'
                            'if not t and "onnxruntime" not in E:\n'
                            ' try: import onnxruntime\n'
                            ' except Exception: E=["VC"]\n'
                            'print(",".join(E))'],
                           capture_output=True, text=True, encoding='utf-8', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        eksik = (r.stdout or '').strip()
        if r.returncode == 0 and not eksik:
            self._paket_tamam = True; return None
        if eksik == 'VC':   # paket kurulu ama Windows'un Visual C++ dosyaları yok
            return 'Tanıma paketi (onnxruntime) açılamıyor. Microsoft Visual C++ 2015-2022 (x64) paketini kurun (https://aka.ms/vs/17/release/vc_redist.x64.exe), sonra programı yeniden başlatın.'
        return (f'Eksik Python paketi: {eksik}. ' if eksik else 'Paket denetimi yapılamadı. ') + \
            'Uygulamayı kapatıp program klasöründeki Kur.cmd\'yi çalıştırın (eksikleri kurar), sonra Temiz_Baslat.cmd.'

    _baslat_kilit = threading.Lock()

    def toplu_baslat(self, *a, **k):
        """Aynı anda gelen iki başlatma isteği (iki pencere, hızlı ikinci tık) denetimi birlikte geçemesin."""
        if not self._baslat_kilit.acquire(timeout=30):
            return {'hata': 'Başka bir başlatma isteği sürüyor; birkaç saniye sonra yeniden deneyin.'}
        try:
            return self._toplu_baslat(*a, **k)
        finally:
            self._baslat_kilit.release()

    def _toplu_baslat(self, mod, kapsam, zorla, cihaz, ensemble=False, bicim=None, ilk=0):
        if mod not in self.TOPLU:
            return {'hata': 'bilinmeyen tür'}
        e = self.paket_eksik()
        if e:
            return {'hata': e}
        kl = kilit_bilgi(self.cikti_kok() / self.TOPLU[mod])
        if kl and kl.get('bende'):
            return {'hata': f"Bu bilgisayarda programın eski sürümüyle başlatılmış bir üretim sürüyor ({kl.get('basla')} başladı). "
                            "Bitmesini bekleyin ya da kartındaki “Eski işi durdur” ile durdurun.", 'eski_bende': True}
        if kl:
            return {'hata': f"{kl.get('pc')} bilgisayarında {kl.get('kullanici', '')} programın eski sürümüyle üretiyor ({kl.get('basla')} başladı); "
                            "o bitince ya da o bilgisayar güncellenince başlatın."}
        if any(m.get('calisiyor') for m in self.toplu_durum()['modlar'] if m['mod'] == mod):
            return {'hata': 'bu tür zaten çalışıyor'}
        for k in kapsam:
            if not self._icinde(k):
                return {'hata': f'klasör bulunamadı: {k}'}
        b = bicim or self.bicim_ayar()
        cmd = [PY, '-X', 'utf8', str(ROOT / 'toplu_rapor.py'), *kapsam, '--arsiv', str(self.root), '--cihaz', cihaz_sec(cihaz),
               '--hedef', str(self.cikti_kok())] \
            + (['--tam'] if mod == 'tam' else []) + ([] if mod != 'tam' else ['--ensemble'] if ensemble else sira_secenegi()) + (['--zorla'] + (['--en-erken', str(ilk)] if ilk else []) if zorla else []) \
            + ([] if b['excel'] else ['--excelsiz']) + ([] if b['pdf'] else ['--pdfsiz']) + ['--max-mb', str(b['max_mb'])] \
            + (['--yerel-kopya'] if self.yerel_kopya_acik() else [])
        if '--excelsiz' in cmd and '--pdfsiz' in cmd:
            return {'hata': 'PDF ve Excel ikisi birden kapalı; Çıktılar\'dan en az birini seçin.'}
        if engel := tr.yazma_engeli(self.cikti_kok()):
            return {'hata': f'Üretim başlatılmadı: {engel}.'}
        self._kapsam_yaz(mod, kapsam, (ilk or time.time()) if zorla else 0)
        lf = open(OUT / f'_toplu_{mod}.log', 'w', encoding='utf-8')
        self.toplu_t0[mod] = time.time()   # bu çalıştırmanın başlangıcı: günlükte henüz kendi satırı yokken eskisi gösterilmesin
        y = self.cpu_yuzde()
        self.toplu_p[mod] = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, cwd=str(ROOT), env=self.alt_env(),
                                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0) | cpu_sinir.oncelik(y))
        cpu_sinir.bagla(self.toplu_p[mod], y)
        return {'ok': True}

    def alt_env(self):
        """Rapor üreten alt süreçlerin ortamı: ortak analiz deposu (bilgisayarlar arası, 20.12.2026). Toplu üretim bunu kendi
        kuruyordu; Rapor üret ve tek çekim analizi kullanmıyor, önbelleği boş bilgisayarda her çekimi baştan analiz ediyordu."""
        e = dict(os.environ); e['FLUKE_ORTAK_ANALIZ'] = str(self.cikti_kok() / '_sistem' / 'analiz_ortak')
        return e

    def onbellek_temizle(self):
        """Sınır değişti: aşan görüntüler arka planda hemen silinsin. Arşiv henüz taranmadıysa ya da iş sürüyorsa günlük bakıma kalır."""
        g = getattr(self, '_guncel_sha', None)
        if g and not self._is_suruyor():
            threading.Thread(target=onbellek_bakim, args=(g, self.cikti_kok() / '_sistem' / 'analiz_ortak'), kwargs={'zorla': True}, daemon=True).start()

    @staticmethod
    def cpu_yuzde():
        return cpu_sinir.gecerli(ayar_oku().get('cpu_sinir', 0))

    def yerel_kopya_acik(self):
        """Çekimler üretimden önce bu bilgisayara kopyalanır mı: arşiv ağdaysa her zaman (ağdan tek tek okumak saatler sürer);
        arşiv bu bilgisayardaysa hiç. Kopyanın iş bitince saklanıp saklanmayacağı ayrı ayar (kopya_sakla, varsayılan: silinir)."""
        from rapor_index import _ag_yolu
        return bool(self.secili) and _ag_yolu(self.root)

    @staticmethod
    def kopya_boyutu():
        k = OUT / '_arsiv_kopya'
        try:
            return sum(f.stat().st_size for f in k.rglob('*') if f.is_file()) if k.is_dir() else 0
        except OSError:
            return 0

    def kopya_temizle(self):
        """Bu bilgisayarda üretim sürmüyor ve sırada iş yoksa: arşivin yerel kopyası (saklama kapalıysa) ve toplu üretimin
        yerel çalışma kopyaları (PDF/Excel/HTML ve görseller; ortak klasöre yazıldılar, saklama kapalıysa) silinir.
        Günlükler (uretim.log) ve küçük kayıtlar kalır: İş yönetimi ve hata ayrıntısı onları okur."""
        a = ayar_oku(); k = OUT / '_arsiv_kopya'
        ayna = k.is_dir() and not a.get('kopya_sakla')
        calisma = not a.get('calisma_sakla') and (OUT / '_toplu').is_dir()
        if not (ayna or calisma):
            return True
        if self.kuyruk or any(p.poll() is None for p in self.toplu_p.values() if p) \
                or any(j.get('durum') == 'kopyalaniyor' or (j.get('durum') in ('calisiyor', 'duraklatiliyor') and self._canli(i)[0])
                       for i, j in list(getattr(self, 'jobs', {}).items())) \
                or any(m.get('calisiyor') for m in self.toplu_durum()['modlar']):
            return 'mesgul'   # üretim sürüyor / sırada iş var: sonra yeniden denenir
        if ayna:
            shutil.rmtree(k, ignore_errors=True)
        if calisma:
            for d in sorted((OUT / '_toplu').rglob('*'), key=lambda x: -len(x.parts)):
                try:
                    if d.is_dir() and d.name == 'img':
                        shutil.rmtree(d, ignore_errors=True)
                    elif d.is_file() and d.suffix.lower() in ('.pdf', '.xlsx', '.html'):
                        d.unlink()
                except OSError:
                    pass
        return True

    def kopya_kontrol_ikisi(self, zorla=False, ensemble=False):
        """Hızlı + tam tuşu için tek kontrol: arşiv bir kez taranır, iki taramanın üreteceği klasörlerin birleşimi bir kez
        hesaplanır; iki tarama da aynı yerel kopyayı kullandığı için kopyalanacak miktar da tek."""
        if not self.yerel_kopya_acik():
            return {'kopya': False}
        import rapor_index
        rapor_index.liste_temizle()   # karar taze listeyle verilir (yeni çekim atlanmasın); kontrol içinde arşiv yine bir kez gezilir
        try:
            b = self.bicim_ayar(); bic = [x for x, ac in (('.pdf', b['pdf']), ('.xlsx', b['excel'])) if ac]
            hedefler = {m: self.cikti_kok() / self.TOPLU[m] for m in ('hizli', 'tam')}
            bl = tr.birimler(self.root, [''], haric=[h for x in hedefler.values() for h in (x.parent, x)])
            gerek = {m: tr.uretilecekler(self.root, bl, hedefler[m], m + ('+ens' if m == 'tam' and ensemble else ''), bic, b['max_mb'], zorla)
                     for m in ('hizli', 'tam')}
            birlesik = list({str(x[0]): x for m in gerek for x in gerek[m]}.values())
            if not birlesik:
                return {'kopya': False, 'guncel': True, 'birim': len(bl)}
            k = tr.kopya_ihtiyaci(self.root, tr.kopya_kapsami(self.root, [], birlesik), 'tam')
            k['birim_hizli'], k['birim_tam'], k['birim_top'] = len(gerek['hizli']), len(gerek['tam']), len(bl)
            k['uretim'] = [self._rapor_tahmini(gerek[m], hedefler[m], m, b) for m in ('hizli', 'tam')]
        except Exception as e:  # noqa: BLE001
            import traceback; yavas_kaydet('BAŞLATMA kontrolü HATA ' + traceback.format_exc()[-1500:])   # teşhis
            return {'kopya': False, 'uyari': f'{type(e).__name__}: {e}'}
        return {**k, 'kopya': True, 'yetmez': k['bos'] < k['gerekli'], 'sure_dk': round(k['kopyalanacak'] / 10e6 / 60)}

    def _rapor_tahmini(self, gerek, hedef, mod, b):   # onay penceresine: kaç PDF/Excel çıkacak, PDF'ler kaç MB
        try:
            dz = tr.dizin_oku(hedef)
        except Exception:  # noqa: BLE001  dizin okunamadı: genel ortalamayla
            dz = []
        try:
            return {**tr.rapor_tahmini(gerek, self.root, dz, mod, b['max_mb']), 'pdf': b['pdf'], 'excel': b['excel']}
        except Exception:  # noqa: BLE001  yalnız bilgi: hesaplanamazsa pencere onsuz açılır, başlatma engellenmez
            return None

    def kopya_kontrol(self, mod, kapsam, zorla=False, ensemble=False, ilk=0):
        """Başlatmadan önce: kopyalanacak yalnız üretilecek klasörler (ortak klasörde güncel olanlar kopyalanmaz)."""
        if not self.yerel_kopya_acik():
            return {'kopya': False}
        import rapor_index
        rapor_index.liste_temizle()   # karar taze listeyle verilir (yeni çekim atlanmasın); kontrol içinde arşiv yine bir kez gezilir
        mod = mod if mod in ('hizli', 'tam') else 'hizli'
        try:
            hedef = self.cikti_kok() / self.TOPLU[mod]; b = self.bicim_ayar()
            bl = tr.birimler(self.root, kapsam or [''], haric=[hedef.parent, hedef])
            bic = [x for x, ac in (('.pdf', b['pdf']), ('.xlsx', b['excel'])) if ac]
            gerek = tr.uretilecekler(self.root, bl, hedef, mod + ('+ens' if mod == 'tam' and ensemble else ''), bic, b['max_mb'], zorla, ilk)
            if not gerek:
                return {'kopya': False, 'guncel': True, 'birim': len(bl)}
            k = tr.kopya_ihtiyaci(self.root, tr.kopya_kapsami(self.root, kapsam, gerek), mod)
            k['birim'], k['birim_top'], k['uretim'] = len(gerek), len(bl), [self._rapor_tahmini(gerek, hedef, mod, b)]
        except Exception as e:  # noqa: BLE001
            import traceback; yavas_kaydet('BAŞLATMA kontrolü HATA ' + traceback.format_exc()[-1500:])   # teşhis
            return {'kopya': False, 'uyari': f'{type(e).__name__}: {e}'}
        return {**k, 'kopya': True, 'sakla': bool(ayar_oku().get('kopya_sakla')), 'yetmez': k['bos'] < k['gerekli'], 'sure_dk': round(k['kopyalanacak'] / 10e6 / 60)}

    @staticmethod
    def bicim_ayar():   # toplu üretimin şu anki çıktı ayarları (sıraya eklenen iş bunları eklendiği andaki haliyle taşır)
        a = ayar_oku()
        return {'pdf': a.get('pdf', True) is not False, 'excel': bool(a.get('excel')), 'max_mb': a.get('max_mb', 15)}

    def sira_yaz(self):
        """Sırayı diske yazar: yerelde (kalıcı) ve ortak çıktı klasöründe _sira/<bilgisayar>.json (başka bilgisayarlar salt okunur
        görür; her bilgisayar yalnız kendi dosyasını yazar, kilit gerekmez). Sıra boşsa ortak dosya silinir."""
        try:
            rapor_index.yaz_atomik(SIRA_F, json.dumps(self.kuyruk, ensure_ascii=False, indent=1), 5)
        except OSError:
            pass
        try:
            f = tr.sis(self.cikti_kok()) / '_sira' / f'{platform.node()}.json'
            if self.kuyruk:
                if not self.cikti_kok().parent.is_dir():   # arşiv o an yok: yerinde boş bir klasör açılmasın
                    return
                f.parent.mkdir(parents=True, exist_ok=True)
                tr.yaz_atomik(f, json.dumps({'pc': platform.node(), 'kullanici': os.environ.get('USERNAME', ''), 'zaman': time.time(),
                                           'sira': [{k: x.get(k) for k in ('ad', 'kapsam', 'zorla', 'cihaz', 'ensemble', 'bicim', 'eklendi')} for x in self.kuyruk]}, ensure_ascii=False), 5)
            else:
                f.unlink(missing_ok=True)
        except OSError:   # ortak klasöre ulaşılamıyor: sıra yerelde yine de kalıcı
            pass

    def diger_siralar(self):   # ortak çıktı klasöründe başka bilgisayarların sırası (salt okunur)
        out = []
        d = tr.sis(self.cikti_kok()) / '_sira'
        for f in d.glob('*.json') if d.is_dir() else []:
            try:
                x = json.loads(f.read_text(encoding='utf-8'))
                if x.get('pc') != platform.node() and x.get('sira'):
                    x['bayat'] = tr.simdi(d) - f.stat().st_mtime > 900   # 15 dk yenilenmemiş: o bilgisayarda uygulama kapalı, sıra bekliyor
                    out.append(x)
            except Exception:  # noqa: BLE001
                pass
        return out

    def _kuyruk_isle(self):
        son_nabiz = 0
        while True:
            time.sleep(4)
            try:
                if self.kuyruk and time.time() - son_nabiz > 300:   # ortak sıra dosyası canlı kalsın
                    self.sira_yaz(); son_nabiz = time.time()
                if self.kuyruk and (yok := 'arşive' if not self.root.is_dir() else '' if self.cikti_kok().parent.is_dir() else 'rapor klasörüne'):   # ağ ya da disk yok: iş sıradan düşmesin
                    self.kuyruk_hata = f"{self.TOPLU[self.kuyruk[0]['mod']]}: {yok} ulaşılamıyor; sırada bekliyor, ulaşılınca kendiliğinden başlar"
                elif self.kuyruk and not any(m.get('calisiyor') for m in self.toplu_durum()['modlar']):
                    k = self.kuyruk[0]
                    try:
                        x = self.toplu_baslat(k['mod'], k['kapsam'], k['zorla'], k['cihaz'], k.get('ensemble', False), k.get('bicim'))
                    except Exception as e:  # noqa: BLE001  — iş sessizce kaybolmasın: sırada kalır, hata gösterilir, sonra yeniden denenir
                        self.kuyruk_hata = f"{self.TOPLU[k['mod']]}: başlatılamadı ({e}); sırada bekliyor, yeniden denenecek"
                        yavas_kaydet(f'SIRA başlatılamadı: {e}'); time.sleep(26)
                        continue
                    if self.kuyruk and self.kuyruk[0] is k:
                        self.kuyruk.pop(0)
                    self.sira_yaz()
                    self.kuyruk_hata = f"{self.TOPLU[k['mod']]}: {x['hata']}" if x.get('hata') else ''
                # iş bitince (ve açılışta bir kez) yerel kopyalar temizlenir; üretim sürerken bayrak sıfırlanır
                if any(p and p.poll() is None for p in self.toplu_p.values()):
                    self._temiz = False
                elif not getattr(self, '_temiz', False) and time.time() - getattr(self, '_kt_son', 0) > 30:
                    self._kt_son = time.time(); self._temiz = self.kopya_temizle() != 'mesgul'
            except Exception:  # noqa: BLE001
                pass

    def toplu_sira(self, mod, kapsam, zorla, cihaz, ensemble=False):
        if mod not in self.TOPLU:
            return {'hata': 'bilinmeyen tür'}
        e = self.paket_eksik()
        if e:
            return {'hata': e}
        ks = sorted(kapsam); ad = self.TOPLU[mod] + ' · ' + (', '.join(kapsam) or 'tüm arşiv')
        if any(k['mod'] == mod and sorted(k['kapsam']) == ks for k in self.kuyruk):
            return {'hata': f'{ad} zaten sırada.'}
        durum = {m['mod']: m for m in self.toplu_durum()['modlar']}
        if durum[mod].get('calisiyor') and sorted(durum[mod].get('son_kapsam') or []) == ks:
            return {'hata': f'{ad} şu an çalışıyor; sıraya ikinci kez eklenmedi.'}
        self.kuyruk.append({'id': str(int(time.time() * 1000)), 'mod': mod, 'ad': self.TOPLU[mod], 'kapsam': kapsam, 'zorla': zorla,
                            'cihaz': cihaz, 'ensemble': ensemble, 'bicim': self.bicim_ayar(), 'eklendi': time.strftime('%d.%m %H:%M')})
        self.sira_yaz()
        return {'ok': True, 'sira': len(self.kuyruk)}

    def sira_duzenle(self, sil=None, tasi=None, yon=0):   # sıradan çıkar ya da bir yukarı / aşağı taşı (id ile)
        i = next((n for n, k in enumerate(self.kuyruk) if k.get('id') in (sil, tasi)), None)
        if i is None:
            return {'hata': 'sırada böyle bir iş yok (başlamış olabilir)'}
        if sil:
            self.kuyruk.pop(i); self.kuyruk_hata = ''
        elif 0 <= i + yon < len(self.kuyruk):
            self.kuyruk[i], self.kuyruk[i + yon] = self.kuyruk[i + yon], self.kuyruk[i]
        self.sira_yaz()
        return {'ok': True}

    @staticmethod
    def iptal_isareti(mod):   # duraklatılmış üretimi "iptal et": o duraklatma satırı artık Sürdür göstermez
        try:
            return (OUT / f'_toplu_{mod}_iptal.txt').read_text(encoding='utf-8')
        except OSError:
            return None

    def toplu_iptal(self, mod):
        """Çalışıyorsa hemen durdurur (toplu_rapor yarım klasörleri ortak klasöre yazmadan çıkar); duraklatılmışsa Sürdür'ü kaldırır."""
        if mod not in self.TOPLU:
            return {'hata': 'bilinmeyen tür'}
        p = self.toplu_p.get(mod)
        if p and p.poll() is None:
            f = OUT / '_toplu' / mod / '_iptal'; f.parent.mkdir(parents=True, exist_ok=True); f.touch()
            return {'ok': True, 'calisiyor': True}
        m = next((x for x in self.toplu_durum()['modlar'] if x['mod'] == mod), {})
        if m.get('calisiyor') and any(x.get('pc') == platform.node() and x.get('mod') == mod and x.get('pid') and pid_canli(x['pid'])
                                      for x in calisanlar(self.cikti_kok() / self.TOPLU[mod])):
            # program kapatılıp açılınca süreç bu pencereye ait değil ama bu bilgisayarda: iptal dosyasını o süreç izliyor
            f = OUT / '_toplu' / mod / '_iptal'; f.parent.mkdir(parents=True, exist_ok=True); f.touch()
            return {'ok': True, 'calisiyor': True}
        if m.get('calisiyor'):
            return {'hata': 'Bu üretim başka bir pencereden ya da bilgisayardan başlatılmış; buradan iptal edilemez, Duraklat\'ı kullanın.'}
        d = tr.sis(self.cikti_kok() / self.TOPLU[mod]) / '_uretim_gunlugu.txt'
        try:
            son = [x.rstrip('\n') for x in d.read_text(encoding='utf-8').splitlines() if x.strip()][-1]
            (OUT / f'_toplu_{mod}_iptal.txt').write_text(son, encoding='utf-8')
        except (OSError, IndexError):
            pass
        return {'ok': True}

    def toplu_durdur(self, mod):
        if mod not in self.TOPLU:
            return {'hata': 'bilinmeyen tür'}
        d = self.cikti_kok() / self.TOPLU[mod]
        if d.is_dir():
            tr.durdur_yolu(d, platform.node()).parent.mkdir(parents=True, exist_ok=True); tr.durdur_yolu(d, platform.node()).touch()   # yalnız bu bilgisayarın üretimi duraklar
        return {'ok': True}

    def tek_kok(self):   # Raporlar sekmesindeki (toplu olmayan) raporların kökü: ayarda seçilmişse o, yoksa bu bilgisayardaki ciktilar
        c = ayar_oku().get('tek_cikti')
        return pathlib.Path(c) if c else OUT

    ANA_LISTE = 'Raporlar - ana liste.html'

    def ana_liste_yaz(self):
        """Raporlar sekmesi çıktılarının ana sayfası (21.12.2026): Tek raporlar klasöründeki tekil raporlar ve "Klasör raporları"
        altındaki her işin rapor listesi tek sayfada, göreli bağlantılarla. Klasör bütün olarak taşınırsa bağlantılar çalışır;
        tek başına taşınması gerekmez. Her iş bitince ve Raporlar sekmesi açılınca yazılır (içerik değişmediyse dokunulmaz)."""
        import html as _h
        e = _h.escape; kok = self.tek_kok(); q = lambda p: quote(p.as_posix())
        try:
            idx = {r['ad']: r for r in self.idx.q('SELECT * FROM rapor')}
        except Exception:  # noqa: BLE001
            idx = {}
        tek, bol = [], []
        try:
            dirs = sorted((d for d in kok.iterdir() if d.is_dir() and not d.name.startswith(('_', '.')) and d.name != self.YEREL_TOPLU),
                          key=lambda d: d.stat().st_mtime, reverse=True)
        except OSError:
            dirs = []
        for d in dirs:
            pdf = rapor_dosya(OUT / d.name, '.pdf').name; xl = rapor_dosya(OUT / d.name, '.xlsx').name
            pdf = d / pdf if (d / pdf).is_file() else None; xl = d / xl if (d / xl).is_file() else None
            if not pdf and not xl:
                continue
            r = idx.get(d.name, {}); f = pdf or xl
            tek.append((d.name, r, time.strftime('%d.%m.%Y %H:%M', time.localtime(f.stat().st_mtime)), pdf, xl))
        bk = kok / self.YEREL_TOPLU
        try:
            isler = sorted((d for d in bk.iterdir() if d.is_dir() and not d.name.startswith('_')), key=lambda d: d.name.lower()) if bk.is_dir() else []
        except OSError:
            isler = []
        for d in isler:
            for tur in ('Tam tarama', 'Hızlı tarama'):
                h = d / tur; lf = tr.dizin_dosyasi(h)
                if not lf.is_file():
                    continue
                try:
                    dz = tr.dizin_oku(h)
                except OSError:
                    dz = []
                s = {k: sum(x.get(k, 0) or 0 for x in dz) for k in ('pano', 'cekim', *tr.SEV)}
                bol.append((d.name, tur, len(dz), s, time.strftime('%d.%m.%Y %H:%M', time.localtime(lf.stat().st_mtime)), lf))
        def dosya_bag(pdf, xl):
            return ' · '.join(f'<a href="{q(p.relative_to(kok))}">{t}</a>' for p, t in ((pdf, 'PDF'), (xl, 'Excel')) if p)
        sv = lambda n, k: f'<td class="c" style="{"color:" + {"Acil": "#c62828", "Öncelikli": "#ef6c00", "İzle": "#8a6100"}[k] + ";font-weight:700" if n else "color:#bbb"}">{n or "·"}</td>'
        sat_b = ''.join(f'<tr><td><a href="{q(lf.relative_to(kok))}">{e(ad)}</a></td><td>{e(tur)}</td><td class="c">{n}</td><td class="c">{s["pano"]}</td>'
                        f'<td class="c">{s["cekim"]}</td>' + ''.join(sv(s[k], k) for k in tr.SEV) + f'<td>{zm}</td></tr>' for ad, tur, n, s, zm, lf in bol)
        sat_t = ''.join(f'<tr><td>{e(ad)}</td><td class="c">{r.get("cekim", "") or ""}</td>'
                        + ''.join(sv(r.get({"Acil": "acil", "Öncelikli": "oncelikli", "İzle": "izle"}[k]) or 0, k) for k in tr.SEV)
                        + f'<td>{zm}</td><td>{dosya_bag(pdf, xl)}</td></tr>'
                        for ad, r, zm, pdf, xl in tek)
        th = lambda *a: '<tr>' + ''.join(f'<th>{x}</th>' for x in a) + '</tr>'
        govde = ((f'<h2>Klasörlere bölünmüş raporlar</h2><p class="s">Her satır bir işin rapor listesini açar.</p><table>{th("İş", "Tür", "Rapor", "Pano", "Çekim", *tr.SEV, "Güncelleme")}{sat_b}</table>' if bol else '')
                 + (f'<h2>Tek raporlar</h2><table>{th("Rapor", "Çekim", *tr.SEV, "Tarih", "Dosya")}{sat_t}</table>' if tek else '')
                 or '<p class="s">Henüz rapor yok.</p>')
        metin = ('<!doctype html><html lang="tr"><head><meta charset="utf-8"><title>Termal raporlar — ana liste</title><style>'
                 'body{font:14px/1.45 system-ui,Segoe UI,Arial,sans-serif;color:#1b1e24;margin:24px auto;max-width:1000px;padding:0 16px}'
                 'h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:26px 0 4px}.s{color:#626a77;margin:0 0 10px}'
                 'table{border-collapse:collapse;width:100%}th,td{border:1px solid #d5d9e0;padding:5px 8px}th{background:#f5f6f8;text-align:left}'
                 '.c{text-align:center;font-variant-numeric:tabular-nums}a{color:#1a5fb4;text-decoration:none}a:hover{text-decoration:underline}'
                 '</style></head><body><h1>Termal raporlar — ana liste</h1><p class="s">ThermalReporter › Raporlar sekmesinde üretilen raporlar. '
                 'Bu sayfa her rapor üretilince kendiliğinden güncellenir; klasörle birlikte taşınırsa bağlantılar çalışmaya devam eder.</p>'
                 + govde + '</body></html>')
        f = kok / self.ANA_LISTE
        try:
            if not (f.is_file() and f.read_text(encoding='utf-8') == metin):
                tr.yaz_atomik(f, metin)
        except OSError:
            pass

    def teslim(self, j):
        """Tek rapor ayarda seçilen klasöre de kopyalanır (çalışma kopyası ciktilar'da kalır: arayüz oradan gösterir).
        Yalnız PDF/Excel/HTML; aynı adlı eski dosyanın üstüne yazılır."""
        if not ayar_oku().get('tek_cikti'):
            return None
        j['teslim_suruyor'] = True
        src = OUT / j['rapor']; hedef = self.tek_kok() / j['rapor']
        try:
            hedef.mkdir(parents=True, exist_ok=True)
            var = set(); yarim = rapor_index.pdf_parcalari(src)[1]
            for f in src.iterdir():
                if f.is_file() and f not in yarim and f.suffix.lower() in ('.pdf', '.xlsx', '.html'):
                    if not tr.kopyala_atomik(f, hedef / f.name):   # dosya açık ya da ağ yok: başarı sayılmasın
                        raise OSError(f'{f.name}: ' + getattr(tr.KOPYA_NEDEN, 'metin', 'kopyalanamadı').replace('ortak klasöre', 'seçtiğiniz klasöre').replace('kapatıp yeniden üretin', "kapatıp 'Yeniden kopyala'ya basın"))
                    var.add(f.name)
            for f in hedef.glob('* - Part *.pdf'):   # önceki üretimin parçaları (rapor daha az parçaya bölündüyse ya da bölünmediyse)
                if f.name not in var:
                    f.unlink(missing_ok=True)
            j['teslim'] = str(hedef); j.pop('teslim_hata', None); self._isler_yaz(); return hedef
        except Exception as e:  # noqa: BLE001  (ağ kesintisi vb.: rapor ciktilar'da duruyor)
            j['teslim_hata'] = str(e); self._isler_yaz(); return None
        finally:
            j.pop('teslim_suruyor', None)

    def tek_degis(self, yol, sec, varsayilan):
        if varsayilan:
            ayar_yaz(tek_cikti=None); return {'ok': True}
        if sec:
            yol = klasor_penceresi('Raporlar sekmesindeki raporların yazılacağı klasörü seçin', self.tek_kok())
            if yol is None:
                return {'hata': 'Klasör seçme penceresi açılamadı.'}
            if not yol:
                return {'iptal': True}
        p = pathlib.Path(str(yol or '')).expanduser()
        if not p.is_dir():
            return {'hata': 'klasör bulunamadı'}
        p = p.resolve()
        if self.root.is_dir() and (p == self.root or p.is_relative_to(self.root)):
            return {'hata': 'Arşivin içi seçilemez; arşiv dışında bir klasör seçin.'}
        ayar_yaz(tek_cikti=None if p == OUT.resolve() else str(p))
        return {'ok': True, 'cikti': str(p)}

    def cikti_kok(self):   # toplu raporların kökü: ayarda seçilmişse o, yoksa arşivin içindeki RAPORLAR
        c = ayar_oku().get('cikti')
        return pathlib.Path(c) if c else self.root / 'RAPORLAR'

    def cikti_degis(self, yol, sec, varsayilan, yapi):
        if self.kuyruk or self._bende_is_var():   # Duraklat / İptal işaretleri ve süren işin kaydı çıktı klasöründe: değişirse iş görünmez olurdu
            return {'hata': 'Rapor üretimi sürüyor ya da sırada iş var. Bitince ya da iptal edince klasörü değiştirin.'}
        if varsayilan:
            ayar_yaz(cikti=None); return {'ok': True}
        if sec:
            yol = klasor_penceresi('Raporların yazılacağı klasörü seçin', self.cikti_kok().parent)
            if yol is None:
                return {'hata': 'Klasör seçme penceresi açılamadı; klasör yolunu yazarak seçin.'}
            if not yol:
                return {'iptal': True}
        p = pathlib.Path(str(yol or '')).expanduser()
        if not p.is_dir():
            return {'hata': 'klasör bulunamadı'}
        p = p.resolve()
        if self.root.is_dir() and p != self.root / 'RAPORLAR' and (p == self.root or (p.is_relative_to(self.root) and not p.is_relative_to(self.root / 'RAPORLAR'))):
            return {'hata': 'Çıktı, kaynak çekim klasörlerinin içine yazılamaz; arşivin RAPORLAR klasörünü ya da arşiv dışında bir klasör seçin.'}
        ayar_yaz(cikti=None if p == self.root / 'RAPORLAR' else str(p))
        return {'ok': True, 'cikti': str(p)}
