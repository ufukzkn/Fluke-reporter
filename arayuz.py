"""ThermalReporter — yerel arayüz (prototip, 05.12.2026).

Tarayıcıda çalışan küçük yerel uygulama (yalnız bu bilgisayar, 127.0.0.1); ek kütüphane gerekmez.
Veri kaynağı rapor_index (SQLite + analiz önbelleği): her çekim bir kez analiz edilir, raporlar/arama/inceleme indeksten gelir.
Sekmeler:
  Durum      — Excel pano listeleri ↔ arşiv ↔ ortak klasördeki toplu raporlar: tam taramada / hızlı taramada / raporlanmadı / çekim yok.
  Arama      — eleman ölçümleri ve bulgular (fabrika, alan, eleman türü, kritiklik, sıcaklık); sonuçlardan birleşik rapor.
  İnceleme   — çekim bazlı hata ayıklama: tüm tespitler + güven, tepe noktaları, kamera ekranı, hizalama bindirmesi,
               ölçütler; sorun işaretleme (not) ve not kuyruğu.
  Rapor üret — fabrika/alan/pano çoklu seçim → tek PDF + Excel (önbellekteki çekimler saniyeler içinde).
  Raporlar   — üretilmiş raporlar; PDF, Excel, HTML, seçilen biçimlerin zip paketi.
  Eşikler    — cihaz bazlı eşik tablosu; kaydedince tüm raporlar yeniden sınıflanır (IS2 okunmaz).
Kullanım: Arayuz.cmd  ya da  .venv-ml/Scripts/python.exe -X utf8 arayuz.py [--arsiv "<2026 KAYITLARI>"] [--port 8770]
"""
import arayuz_ortak   # önce: git yolu, konsolsuz alt süreçler ve modül yolu burada kurulur
import argparse
import contextlib
import cpu_sinir
import elle
import io
import json
import ortak_esik
import ortak_kayit
import os
import pano_secim
import pathlib
import rapor_index
import re
import shutil
import socket
import subprocess
import termal_pilot as tp
import threading
import time
import toplu_rapor as tr
import webbrowser
import zipfile
from arayuz_esik import EsikIslemleri
from arayuz_guncelle import guncelle, guncelleme_durum, hakkinda, kisayol_duzelt, kurulum_kaydi, kurulumlar, yeniden_baslat
from arayuz_notlar import NotOrtak
from arayuz_ortak import (ALANQ, ALAN_KANON, ALTQ, DURUM_ONB, ETIKETLER, PALET_BG, PENCERE_HAZIR, PY, ROOT, SIRA_F, TOPLU_ONB,
    TORCH_CUDA_URL, _OLCUM_KILIT, _ag_yolu_, _fr, ayar_oku, ayar_yaz, edge_bekci, edge_temizle, ekran_karti, elle_uygula, is_parcaciklari,
    klasor_penceresi, olcum_tazele, onbellek_bakim, onbellek_boyut, onbellek_gb, yavas_kaydet)
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from rapor_index import Index, OUT, kod_okunur, rapor_dosya
from urllib.parse import parse_qs, quote, unquote, urlparse
from arayuz_isler import RaporIsleri
from arayuz_liste import PanoListeleri
from arayuz_toplu import TopluUretim
from arayuz_veri import VeriSorgu


class State(PanoListeleri, VeriSorgu, RaporIsleri, TopluUretim, EsikIslemleri):
    """Programın durumu ve arşiv taraması. İşler görevine göre ayrı sınıflardadır (arayuz_*.py)."""
    def __init__(self, arsiv):
        self.secili = bool(str(arsiv)) and str(arsiv) != '.'   # kullanıcı bir klasör seçti mi (tahmin yok)
        self.root = arsiv if self.secili else ROOT / '__klasor_secilmedi__'; self.idx = Index(); ALAN_KANON.tazele(self.idx.db); self._tg = {}; self.notort = NotOrtak(self); self.lock = threading.Lock(); self._isler_yukle()
        self.toplu_p = {}; self.toplu_t0 = {}; self.kuyruk_hata = ''
        # Açılış: son taramanın sonucu diskten hemen gelir, güncel tarama arka planda (ağ klasörü yavaşken ekran beklemesin)
        self._rth = None; self._tth = None; self._tl = threading.Lock(); self._toplu_son = None
        self.status, self.kaynak, self.t = [], {}, ''; self._ortak_kilit = threading.Lock()
        self._gorsel_kl = {}; self._gorsel_sira = threading.BoundedSemaphore(4)
        try:
            o = json.loads(DURUM_ONB.read_text(encoding='utf-8'))
            if o.get('root') == str(self.root) and o.get('surum') == 3:
                self.status, self.t = o['status'], o['t']
                self.kaynak = {(g, k): v for g, k, v in o['kaynak']}
        except Exception:  # noqa: BLE001   bozuk / eski önbellek: sessizce yeniden hesaplanır
            pass
        try:
            o = json.loads(TOPLU_ONB.read_text(encoding='utf-8'))
            if o.get('arsiv') == (str(self.root) if self.secili else ''):
                self._toplu_son = o
        except Exception:  # noqa: BLE001
            pass
        self.refresh_arka()
        try:   # toplu iş sırası: biri bitince sıradaki başlar; diskte kalıcı (uygulama yeniden açılınca sürer)
            self.kuyruk = [k for k in json.loads(SIRA_F.read_text(encoding='utf-8')) if k.get('mod') in self.TOPLU]
        except Exception:  # noqa: BLE001
            self.kuyruk = []
        threading.Thread(target=self._kuyruk_isle, daemon=True).start()
        self.sistem = {'denetleniyor': True}
        threading.Thread(target=self.sistem_denetle, daemon=True).start()

    def refresh_arka(self):   # arka planda yeniden tara (zaten taranıyorsa yeniden başlatmaz)
        with self._tl:
            if self._rth is None or not self._rth.is_alive():
                self._rth = threading.Thread(target=self.refresh, daemon=True); self._rth.start()

    @property
    def guncelleniyor(self):
        return self._rth is not None and self._rth.is_alive()

    def toplu_durum_api(self):
        """Arayüz için toplu durum: hesap arka planda; 1,5 sn'de bitmezse son bilinen durum döner (ağ yavaşken ekran donmasın)."""
        with self._tl:
            # son hesap 8 sn'den yeniyse yeniden başlatılmaz: ağdaki arşivde hesap uzun sürer, 3 sn'lik yoklama onu hiç
            # bitmeyen bir döngüye sokuyor ve üstteki "güncelleniyor" çubuğu sürekli dönüyordu (16.12.2026)
            if (self._tth is None or not self._tth.is_alive()) and time.time() - getattr(self, '_toplu_son_t', 0) > 8:
                self._tth = threading.Thread(target=self._toplu_hesapla, daemon=True); self._tth.start()
            th = self._tth
        th.join(1.5)
        if self._toplu_son is None:   # hiç önbellek yok: en çok 10 sn beklenir (ağda hesap dakikalar sürebilir; sayfa askıda kalmasın)
            th.join(10)
        if self._toplu_son is None:   # hâlâ yok: boş durum + "hesaplanıyor"; arayüz 3 sn'de bir yeniden sorar
            return {'modlar': [], 'gruplar': [], 'kuyruk': [], 'birimler': [], 'guncelleniyor': self.guncelleniyor,
                    'hesaplaniyor': True, **self.ayar_ozeti()}
        return {**self._toplu_son, 'guncelleniyor': self.guncelleniyor, 'hesaplaniyor': bool(th and th.is_alive())}

    def _toplu_hesapla(self):
        try:
            r = self.toplu_durum(); self._toplu_son = r; self._toplu_son_t = time.time()
            tr.yaz_atomik(TOPLU_ONB, json.dumps(r, ensure_ascii=False))   # "Yeniden başlat" yazarken keserse yarım dosya kalmasın
        except Exception:  # noqa: BLE001
            if self._toplu_son is None:
                self._toplu_son = {'hata_ic': True, 'modlar': [], 'gruplar': [], 'kuyruk': [], 'birimler': []}

    def tarama_koku(self):
        """Arşiv ağdaysa ve kopyası bu bilgisayarda saklanıyorsa tarama kopyadan yapılır (önce eşitlenir; bu bilgisayarda
        toplu üretim sürüyorsa o zaten eşitlemiştir). Yoksa arşivin kendisi."""
        if not (_ag_yolu_(self.root) and ayar_oku().get('kopya_sakla')):
            return self.root
        ayna = tr.ayna_yolu(self.root)
        if not ayna.is_dir():
            return self.root
        if any(p and p.poll() is None for p in getattr(self, 'toplu_p', {}).values()):
            return ayna
        try:
            return tr.ayna_esitle(self.root, [self.cikti_kok()]) or self.root
        except Exception:  # noqa: BLE001
            return self.root

    def tarama_kaydet(self, sn, kaynak):   # son taramanın süresi: ağdan taramada arayüz bunu tahmin olarak gösterir
        try:
            f = OUT / '_tarama_suresi.json'
            d = rapor_index.json_oku(f); d = d if isinstance(d, dict) else {}
            d[f'{self.root}|{kaynak}'] = round(sn, 1); rapor_index.yaz_atomik(f, json.dumps(d, ensure_ascii=False), 5)
        except (OSError, ValueError):
            pass

    def tarama_bilgi(self):
        """Arayüz notu için: arşiv ağda mı, tarama kopyadan mı yapılacak, aynı yoldan son tarama kaç sn sürdü."""
        ag = bool(self.secili) and _ag_yolu_(self.root)
        kopya = ag and bool(ayar_oku().get('kopya_sakla')) and tr.ayna_yolu(self.root).is_dir()
        try:
            d = rapor_index.json_oku(OUT / '_tarama_suresi.json')
        except OSError:
            d = None
        d = d if isinstance(d, dict) else {}
        return {'ag': ag, 'kopya': kopya, 'son_sn': d.get(f"{self.root}|{'kopya' if kopya else 'ag' if ag else 'yerel'}")}

    def refresh(self):
        import rapor_index
        rapor_index.LISTE_OMUR = 120; rapor_index.liste_temizle()   # arşiv yeniden taranıyor: ağ klasör listeleri tazelenir
        self.idx.tasi()   # olcum_tazele ve ortak_al'dan önce: biri o sırada değişen dosyayı atlar, öteki hazır analizi boşuna ağdan alır
        if not self.root.is_dir():   # arşiv bulunamadı (başka bir PC'de farklı yol): uygulama açılır, "Toplu rapor" sekmesinden seçilir
            self.status, self.kaynak, self.t = [], {}, time.strftime('%d.%m.%Y %H:%M:%S')
            return
        diag = []
        t_bas = time.time(); kok = self.root; tara = self.tarama_koku()
        books = tp.load_catalogues(tara, diag, yedek=OUT / '_pano_listeleri.json')
        strata, _ = tp.inventory(tara, diag, OUT)
        cek = [(c.path.relative_to(tara).as_posix(), g, f.name) for (g, _), F in strata.items() for f, cs in F.items() for c in cs]
        if self.root != kok:   # tarama sürerken başka arşiv seçildi (ağda dakikalar sürer): onun taraması geçerli
            return
        self._ortak_oku(kok, tara, cek, books)
        if self.root != kok:
            return
        sha_of = {r['yol']: r['sha'] for r in self.idx.q('SELECT yol, sha FROM dosya')}
        anl = {r['sha'] for r in self.idx.q("SELECT DISTINCT sha FROM analiz")}; secim = pano_secim.etkin()
        rep = {}
        for r in self.idx.q('SELECT sha, rapor FROM rapor_oge'):
            rep.setdefault(r['sha'], set()).add(r['rapor'])
        panels = {}
        for (g, sec), folders in strata.items():
            for folder, caps in folders.items():
                code = tp.short_code(folder.name, g) or kod_okunur(folder.name)
                rel = folder.relative_to(tara).parts
                kume = {}   # çekimlerin panosu uygulamada seçildiyse o pano, değilse klasörün panosu
                for c in caps:
                    y = c.path.relative_to(tara).as_posix(); s = secim.get(sha_of.get(y))
                    kume.setdefault((s['kod'], s.get('ad') or '') if s and tp.token(s['kod']) != tp.token(code) else (code, ''), []).append(y)
                for (kod_, ad_), ys in kume.items():
                    names = [ad_] if ad_ else sorted(books.get(tp.CATALOGUES.get(g, ''), {}).get(tp.token(kod_), ()))
                    p = panels.setdefault((g, tp.token(kod_)), {'grup': tp.GROUPS[g], 'alan': sec, 'kod': kod_, 'ad': ' ya da '.join(names),
                                                                'yollar': [], 'kaynak': [], 'alan_yol': '/'.join(rel[:-1]) if len(rel) >= 2 else (rel[0] if rel else ''),
                                                                'grup_yol': rel[0] if rel else ''})
                    p['yollar'].append('/'.join(rel)); p['kaynak'] += ys
        self.liste_sorun = self.liste_denetle(diag, books, panels)
        for g, cat in tp.CATALOGUES.items():   # listede olup hiç ölçülmemiş panolar
            for tok, names in books.get(cat, {}).items():
                if (g, tok) not in panels:
                    panels[(g, tok)] = {'grup': tp.GROUPS[g], 'alan': '—', 'kod': tok, 'ad': sorted(names)[0], 'yollar': [], 'kaynak': [],
                                        'alan_yol': '', 'grup_yol': ''}
        # toplu raporlar (ortak klasör): panonun klasörü hangi alan raporunda. Özet durumu bunlara göre: Raporlar sekmesinde
        # bu bilgisayarda üretilen raporlar ayrıca p['raporlar']'da listelenir ama durumu belirlemez (16.12.2026)
        toplu = {}
        if self.secili:
            for mod, ad in self.TOPLU.items():
                try:
                    dz = tr.dizin_oku(self.cikti_kok() / ad)
                except Exception:  # noqa: BLE001
                    dz = []
                for x in dz:
                    toplu.setdefault(mod, []).append((x, tr.bolum_klasorleri(x, mod) if x.get('bolumler', 1) > 1 else None))
        out = []; kaynak = {}
        for (g, tok), p in panels.items():   # anahtar: listede olup ölçülmemiş pano 'kod'unu Excel'deki biçimiyle, ölçülmüş olan
            p['anahtar'] = f'{g}|{tok}'       # klasör adıyla taşır (OCT15006 ↔ OCT-15006); arşiv karşılaştırması bununla yapılır
        for p in panels.values():
            kaynak[(p['grup'], p['kod'])] = p['kaynak']
            n = len(p['kaynak']); rs = [rep.get(sha_of.get(k), set()) for k in p['kaynak']]; r = sum(1 for x in rs if x)
            an = sum(1 for k in p['kaynak'] if sha_of.get(k) in anl)
            tp_ = []; yol_ = set(p['yollar'])
            for mod in ('tam', 'hizli'):
                for x, kesin in tr.panonun_raporlari(toplu.get(mod, []), yol_):
                    tp_.append({'mod': mod, 'ad': self.TOPLU[mod], 'yol': x['yol'], 'zaman': x.get('zaman', 0), 'ureten': tr.ureten(x), 'kesin': kesin,
                                'parca': f"{x.get('bolum', 1)}/{x.get('bolumler', 1)}" if x.get('bolumler', 1) > 1 else ''})
            p.update(cekim=n, raporlu=r, analizli=an, raporlar=sorted(set().union(*rs)) if rs else [], toplu=tp_,
                     tam=any(t['mod'] == 'tam' for t in tp_), hizli=any(t['mod'] == 'hizli' for t in tp_),
                     durum='Çekim yok' if n == 0 else 'Tam taramada' if any(t['mod'] == 'tam' for t in tp_)
                     else 'Hızlı taramada' if tp_ else 'Raporlanmadı')
            out.append({k: v for k, v in p.items() if k != 'kaynak'})
        self.status, self.kaynak = sorted(out, key=lambda p: (p['grup'], p['alan'], p['kod'])), kaynak; self.t = time.strftime('%d.%m.%Y %H:%M:%S')
        self._tara = tara; threading.Thread(target=self.ortak_al, daemon=True).start()   # öteki bilgisayarların analizleri
        self.tarama_kaydet(time.time() - t_bas, 'kopya' if tara != self.root else 'ag' if _ag_yolu_(self.root) else 'yerel')
        guncel = {sha_of[k] for (g, k_), v in kaynak.items() for k in (v if isinstance(v, (list, tuple, set)) else []) if k in sha_of}
        if guncel and not getattr(self, '_bakim_basladi', False) and not self._is_suruyor():   # günde bir kez, arka planda; iş varken değil
            self._bakim_basladi = True; self._guncel_sha = guncel
            threading.Thread(target=onbellek_bakim, args=(guncel, self.cikti_kok() / '_sistem' / 'analiz_ortak'), daemon=True).start()
        if not self._is_suruyor():   # sayılar güncel eşik/sınıflamayla (imza değişmediyse anında döner)
            threading.Thread(target=olcum_tazele, daemon=True).start()
        try:   # sonraki açılış bunu hemen gösterir
            rapor_index.yaz_atomik(DURUM_ONB, json.dumps({'surum': 3, 'root': str(self.root), 't': self.t, 'status': self.status,
                                       'kaynak': [[g, k, v] for (g, k), v in kaynak.items()]}, ensure_ascii=False), 5)
        except OSError:
            pass

    # -- bilgisayarlar arasında ortak: pano seçimleri, dosya kaydı, analiz sonuçları (22.12.2026)
    def _sis(self):
        return self.cikti_kok() / '_sistem'

    def _ortak_oku(self, kok, tara, cek, books):
        """Tarama sırasında: ortak pano seçimleri ve dosya kaydı alınır, indeksteki pano adları güncel listeyle eşitlenir."""
        try:
            pano_secim.esitle(self._sis())
        except OSError as ex:
            yavas_kaydet(f'PANO SEÇİMİ eşitlenemedi: {ex}')
        try:
            var = {r['yol'] for r in self.idx.q('SELECT yol FROM dosya')}
            kl = {(tara / y).parent for y, _, _ in cek if y not in var}
            self._okunmamis = {f.relative_to(tara).as_posix(): bm for f, bm in rapor_index.is2_bilgi(kl).items()} if kl else {}
            if self.root != kok:
                return
            ortak_kayit.geri_al(self.idx, {y: b for y, b in self._okunmamis.items() if y not in var})
            n = ortak_kayit.dosyalari_al(self.idx, self._sis(), NotOrtak.pc(), self._okunmamis) if kl else 0
            if n:
                yavas_kaydet(f'ORTAK KAYIT {n} çekimin kaydı öteki bilgisayarlardan alındı')
        except Exception as ex:  # noqa: BLE001
            yavas_kaydet(f'ORTAK KAYIT okunamadı: {type(ex).__name__}: {ex}')
        try:
            if self.root == kok and self._okunmamis and (n := ortak_kayit.tasinanlari_al(self.idx, self._okunmamis, cek)):
                yavas_kaydet(f'KAYIT klasörü değişen {n} çekim yeni yerine geçti')
            if self.root == kok and (n := ortak_kayit.olmayanlari_ayir(self.idx, tara, [c[0] for c in cek])):
                yavas_kaydet(f'KAYIT arşivde artık olmayan {n} çekim sayılardan çıkarıldı (notları duruyor)')
        except Exception as ex:  # noqa: BLE001
            yavas_kaydet(f'KAYIT ayıklanamadı: {type(ex).__name__}: {ex}')
        try:
            pano_secim.tazele(self.idx, cek, books)
        except Exception as ex:  # noqa: BLE001
            yavas_kaydet(f'PANO ADI tazelenemedi: {type(ex).__name__}: {ex}')
        self._cek, self._books = cek, books

    def ortak_al(self):
        """Arka planda: öteki bilgisayarların tam analizleri envantere, Bulgular'a ve ana sayfaya girer; bu bilgisayarın dosya kaydı
        paylaşılır. Üretim sürerken yapılmaz (üretim zaten ortak analizleri kullanır)."""
        if not self.secili or not self.root.is_dir() or self._is_suruyor() or not self._ortak_kilit.acquire(blocking=False):
            return 0
        try:
            t0 = time.time(); yollar = [c[0] for c in getattr(self, '_cek', [])]; sha = {r['yol']: r['sha'] for r in self.idx.q('SELECT yol, sha FROM dosya')}
            E = elle.hepsi(); n = 0

            def isle(s, an):
                fr = _fr()
                if s in E:
                    if eski := self.analiz_oku(s):   # yerini yeni sonuca bırakacak eski analiz: işaretin elemanı yeriyle saklanır
                        fr.classify(eski); elle.yer_sakla({s: eski})
                        E[s] = elle.hepsi()[s]
                    elle_uygula(self.idx, self.root, an, s, E[s])
                fr.classify(an)
                return fr.measurement_rows(an)
            with _OLCUM_KILIT:
                n = ortak_kayit.analizleri_al(self.idx, self._sis(), rapor_index.ANALIZ_SURUM, {sha[y] for y in yollar if y in sha}, isle, dur=self._is_suruyor)
                if n:
                    import ayni_cihaz
                    ayni_cihaz.tazele(self.idx, self.root)
            ortak_kayit.paylas(self.idx, self._sis(), NotOrtak.pc(), yollar)
            if n:
                yavas_kaydet(f'ORTAK ANALİZ {n} çekim öteki bilgisayarlardan alındı ({time.time() - t0:.0f} s)'); self.tara_sonra()
            return n
        except Exception as ex:  # noqa: BLE001
            yavas_kaydet(f'ORTAK ANALİZ alınamadı: {type(ex).__name__}: {ex}')
            return 0
        finally:
            self._ortak_kilit.release()

    def ortak_tur(self):
        """Program açıkken 5 dakikada bir: yeni pano seçimi, dosya kaydı ya da analiz geldiyse işlenir."""
        if not hasattr(self, '_cek') or self.guncelleniyor or not self.root.is_dir():
            return
        yeni = pano_secim.esitle(self._sis())
        if getattr(self, '_okunmamis', None):
            yeni = ortak_kayit.dosyalari_al(self.idx, self._sis(), NotOrtak.pc(), self._okunmamis) or yeni
        if yeni:
            pano_secim.tazele(self.idx, self._cek, self._books); self.tara_sonra()
        else:
            self.ortak_al()

    def tara_sonra(self):   # süren tarama varsa o bitince yeniden tara (yeni veri ona yetişmemiş olabilir)
        def calis():
            t = self._rth
            if t is not None and t.is_alive() and t is not threading.current_thread():
                t.join()
            self.refresh_arka()
        threading.Thread(target=calis, daemon=True).start()

    # -- sistem: ekran kartı denetimi ve (istenirse) destek paketinin kurulumu
    def sistem_denetle(self):
        kod = ('import importlib.util as u,json,sys;u.find_spec("torch") or sys.exit(print("{}"));import torch;c=torch.cuda.is_available();print(json.dumps({"torch":torch.__version__,"cuda":c,'
               '"cuda_surum":torch.version.cuda,"gpu":torch.cuda.get_device_name(0) if c else None}))')
        d = {'torch': None, 'cuda': False, 'gpu': None, 'nvidia': None}
        try:
            r = subprocess.run([PY, '-X', 'utf8', '-c', kod], capture_output=True, text=True, timeout=120, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            d.update(json.loads(r.stdout.strip().splitlines()[-1]))
        except Exception as ex:  # noqa: BLE001
            d['hata'] = 'torch denetlenemedi: ' + str(ex)[:200]
        try:
            r = subprocess.run(['nvidia-smi', '--query-gpu=name', '--format=csv,noheader'], capture_output=True, text=True, timeout=20,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            d['nvidia'] = r.stdout.strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else None
        except Exception:  # noqa: BLE001
            pass
        d.update(self.intel_denetle()); d['kurulum'] = self.sistem.get('kurulum') if hasattr(self, 'sistem') else None
        self.sistem = d

    INTEL_PAKET = 'openvino==2026.5.1'   # sonuçları denetlenen sürüm; --no-deps: yanında gelen kullanım istatistiği paketi kurulmaz (numpy zaten var)

    @staticmethod
    def intel_denetle():
        """intel: bilgisayardaki Intel ekran kartının adı (Windows sürücü kaydından); intel_hazir: destek paketi kurulu ve kart çalışıyorsa adı."""
        import importlib.util
        import winreg
        d = {'intel': None, 'intel_hazir': None, 'intel_paket': False}; k = r'SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}'
        for i in range(8):
            with contextlib.suppress(OSError), winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, f'{k}\\{i:04d}') as h:
                ad = str(winreg.QueryValueEx(h, 'DriverDesc')[0])
                if 'intel' in ad.lower():
                    d['intel'] = ad.replace('(R)', '').replace('(TM)', ''); break
        importlib.invalidate_caches()
        d['intel_paket'] = importlib.util.find_spec('openvino') is not None   # kurulu ama kart çalışmıyorsa da kaldırılabilsin
        if d['intel'] and d['intel_paket']:
            with contextlib.suppress(Exception):
                r = subprocess.run([PY, '-X', 'utf8', '-c', 'import tespit;print((tespit.intel_kart() or ("",""))[1])'], cwd=ROOT, capture_output=True, text=True, encoding='utf-8',
                                   timeout=120, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                d['intel_hazir'] = d['intel'] if r.returncode == 0 and r.stdout.strip() else None
        return d

    def gpu_kur(self, tur='nvidia'):
        if self.sistem.get('kurulum') == 'calisiyor':
            return
        log = OUT / '_gpu_kurulum.log'
        self.sistem['kurulum'] = 'calisiyor'

        def isle():
            with open(log, 'w', encoding='utf-8') as f:
                for paket in ([['--no-deps', self.INTEL_PAKET]] if tur == 'intel' else [['--upgrade', 'torch', 'torchvision', '--index-url', TORCH_CUDA_URL], ['ultralytics>=8.3,<9']]):   # ayrı ayrı: birlikte istenirse pip ekran kartsız torch'u seçebilir
                    r = subprocess.run([PY, '-m', 'pip', 'install', *paket], stdout=f, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                    if r.returncode:
                        break
            self.sistem_denetle(); hazir = self.sistem.get('intel_hazir' if tur == 'intel' else 'cuda')
            self.sistem['kurulum'] = 'bitti' if r.returncode == 0 and hazir else 'hata'
            if hazir:   # kuran kullanmak istiyor
                ayar_yaz(ekran_karti='intel' if tur == 'intel' else True)
        threading.Thread(target=isle, daemon=True).start()

    TORCH_PAKET = ('torch', 'torchvision', 'ultralytics', 'ultralytics-thop', 'polars', 'polars-runtime-32')   # 1.17.0'dan önce kurulanlar; opencv-python kalır (cv2'yi headless ile paylaşır)

    def torch_durum(self):
        """PyTorch'un kapladığı yer ve kaldırılabilir mi. İşlemciyle çalışan paket eksikse dokunulmaz: kaldırınca program çalışamaz."""
        import tespit
        from importlib import metadata
        b = 0
        for p in self.TORCH_PAKET:
            try:
                b += sum((f.size or 0) for f in metadata.distribution(p).files or [])
            except metadata.PackageNotFoundError:
                continue
        try:
            metadata.version('onnxruntime'); hazir = all((ROOT / tespit.onnx_yolu(rapor_index.model_yolu(m))).exists() for m in (rapor_index.ANA_MODEL, rapor_index.SIRA_MODELI, rapor_index.EKRAN_MODELI))
        except metadata.PackageNotFoundError:
            hazir = False
        S = self.sistem
        return {'gb': b / 1e9, 'kaldirilabilir': bool(b) and hazir and not S.get('denetleniyor') and not S.get('hata') and S.get('kurulum') != 'calisiyor'}

    def paket_kaldir(self, tur):
        """Ayarlar › Üretim › Ekran kartını kullan: gpu_kur'un kurduğunu kaldırır (tur: nvidia = PyTorch, intel = OpenVINO); program işlemciyle sürer."""
        if self._is_suruyor():
            return {'hata': 'Rapor üretimi sürüyor; bitince yeniden deneyin.'}
        if self.sistem.get('kurulum') == 'calisiyor':
            return {'hata': 'Destek paketi kuruluyor; bitince yeniden deneyin.'}
        r = self._intel_kaldir() if tur == 'intel' else self._torch_kaldir()
        if r.get('ok') and ekran_karti() == ('intel' if tur == 'intel' else True):
            ayar_yaz(ekran_karti=False)
        return r

    def _intel_kaldir(self):
        r = subprocess.run([PY, '-X', 'utf8', '-m', 'pip', 'uninstall', '-y', '--disable-pip-version-check', 'openvino', 'openvino-telemetry'], capture_output=True, text=True,
                           encoding='utf-8', errors='replace', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        shutil.rmtree(OUT / '_openvino', ignore_errors=True)   # kart için derlenen modeller (fluke_rapor.model_yukle)
        self.sistem_denetle(); kaldi = self.sistem.get('intel_paket')
        yavas_kaydet(f'BAKIM OpenVINO kaldırıldı: çıkış {r.returncode} {r.stderr.strip()[-300:]}')
        if r.returncode or kaldi:
            return {'hata': 'Intel desteği tam kaldırılamadı (dosyası açık olabilir). Programı kapatıp açın, sonra yeniden deneyin; program çalışmayı sürdürür.'}
        return {'ok': True}

    def _torch_kaldir(self):
        d = self.torch_durum()
        if not d['kaldirilabilir']:
            return {'hata': 'PyTorch kaldırılmadı: kurulu değil ya da onsuz çalışmak için gereken paket eksik.'}
        r = subprocess.run([PY, '-X', 'utf8', '-m', 'pip', 'uninstall', '-y', '--disable-pip-version-check', *self.TORCH_PAKET], capture_output=True, text=True, encoding='utf-8',
                           errors='replace', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self._paket_tamam = False; self.sistem_denetle(); kalan = self.torch_durum()['gb']
        yavas_kaydet(f"BAKIM PyTorch kaldırıldı: {d['gb'] - kalan:.2f} GB, çıkış {r.returncode} {r.stderr.strip()[-300:]}")
        if r.returncode or kalan:
            return {'hata': 'PyTorch tam kaldırılamadı (dosyası açık olabilir). Programı kapatıp açın, sonra yeniden deneyin; program çalışmayı sürdürür.'}
        return {'ok': True, 'gb': d['gb']}

    def onbellek_sil(self):
        """Ayarlar › Bakım › Önbelleği sil: bu bilgisayardaki bütün görüntüler. Analiz sonuçları kalır (yeniden analiz ayrı düğme)."""
        if self._is_suruyor():
            return {'hata': 'Rapor üretimi sürüyor; bitince yeniden deneyin.'}
        if not self.secili or not self.root.is_dir():
            return {'hata': 'Arşive ulaşılamıyor. Görüntüler arşivdeki çekimlerden yeniden çıkarıldığı için şimdi silinmedi; bağlantı gelince deneyin.'}
        from rapor_index import CACHE
        n = b = 0
        for f in CACHE.glob('*/*/*.jpg'):
            try:
                k = f.stat().st_size; f.unlink(); n += 1; b += k
            except OSError:   # o an açık olan görüntü kalır
                continue
        yavas_kaydet(f'BAKIM önbellek elle silindi: {n} görüntü, {b / 1e6:.0f} MB')
        return {'ok': True, 'n': n, 'gb': b / 1e9}

    def arsiv_degis(self, yol, sec):
        if sec:
            yol = klasor_penceresi('Termal görüntülerin (IS2) bulunduğu klasörü seçin', self.root if self.root.is_dir() else pathlib.Path.home())
            if yol is None:
                return {'hata': 'Klasör seçme penceresi açılamadı; "Yolu yaz…" ile klasör yolunu yapıştırın.'}
            if not yol:
                return {'iptal': True}
        p = pathlib.Path(str(yol or '')).expanduser()
        if not p.is_dir():
            return {'hata': 'klasör bulunamadı'}
        p = p.resolve()
        # Her klasör seçilebilir: altındaki IS2'ler taranır, başka dosyalar yok sayılır. Pano listeleri (01-PANO…) yoksa
        # panolar klasör adıyla anılır.
        if not any(f.suffix.lower() == '.is2' for f in p.rglob('*.[iI][sS]2')):
            return {'hata': 'Bu klasörde ve alt klasörlerinde IS2 dosyası yok.'}
        baska = p != self.root
        if baska and (self.kuyruk or self._bende_is_var()):   # süren üretim eski arşivin kaydını yeninin üstüne yazar, sıradaki iş yeni arşivde başlardı
            return {'hata': 'Rapor üretimi sürüyor ya da sırada iş var. Bitince ya da iptal edince arşivi değiştirin.'}
        ayar_yaz(arsiv=str(p))
        self.root = p; self.secili = True; self._toplu_son = None
        if baska:
            self._cek, self._okunmamis = [], {}; ortak_kayit.kenara_al(self.idx)
        self.refresh()
        uyari = '' if tp.elle_liste() or any(x.is_dir() and tp.liste_klasoru_mu(x.name) for x in p.iterdir()) \
            else 'Pano listesi (01-PANO LİSTELERİ) yok: panolar klasör adıyla anılacak.'
        return {'ok': True, 'arsiv': str(p), 'uyari': uyari}

    def zip(self, rapor, tur=''):
        """Raporun seçilen biçimleri tek zip'te (tur: 'pdf,xlsx'); verilmezse üretilmiş PDF ve Excel."""
        d = (OUT / rapor).resolve()
        if not d.is_relative_to(OUT.resolve()) or not (d / 'rapor.json').exists():
            return None
        b = io.BytesIO()
        with zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED) as z:
            for ext in [e for e in ('.pdf', '.xlsx') if not tur or e[1:] in tur.split(',')]:
                f = rapor_dosya(d, ext)
                # PDF parçalara bölündüyse parçalar da; yalnız parçalama bittiyse (yarıda kalan eksik parça verirdi)
                for x in [f, *(rapor_index.pdf_parcalari(d)[0] if ext == '.pdf' else [])]:
                    if x.exists():
                        z.write(x, f'{rapor}/{x.name}')
        return b.getvalue()


def make_handler(st):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, ctype='application/json; charset=utf-8', extra=None):
            b = body if isinstance(body, bytes) else body.encode('utf-8')
            self._yanitlandi = True
            self.send_response(code); self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(b)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers(); self.wfile.write(b)

        def js(self, o):
            self.send(200, json.dumps(o, ensure_ascii=False, default=str))

        def do_GET(self):
            self._zamanla(self._do_GET)

        def do_POST(self):
            self._zamanla(self._do_POST)

        def _zamanla(self, f):
            t = time.time(); self._yanitlandi = False
            try:
                if self.headers.get('Host', '').split(':')[0] not in ('127.0.0.1', 'localhost'):   # başka bir site bu bilgisayarın adresine yönlenip bulguları okuyamasın
                    self.send(403, '{"hata":"yalnız yerel"}')
                else:
                    f()
            except Exception as ex:  # noqa: BLE001
                # Yanıtsız kapanan bağlantı arayüzde "Bağlantı kesildi" gibi görünüyor, basılan düğme hiçbir şey yapmıyordu:
                # hata günlüğe yazılır ve arayüze {hata} döner (J bunu bildirim olarak gösterir).
                import traceback
                yavas_kaydet(f"HATA {self.command} {self.path[:120]}: {ex!r}\n{traceback.format_exc()}")
                if self._yanitlandi:
                    raise
                self.send(500, json.dumps({'hata': f'Beklenmeyen hata ({type(ex).__name__}: {ex})'}, ensure_ascii=False))
            finally:
                sn = time.time() - t
                if sn > 3 and not self.path.startswith('/api/yavas'):
                    yavas_kaydet(f"SUNUCU {self.command} {self.path[:120]} {sn:.1f} sn · iş parçacığı {threading.active_count()}"
                                 f" · arka tarama {'var' if st.guncelleniyor else 'yok'}")

        def _do_GET(self):
            u = urlparse(self.path); p = unquote(u.path); a = {k: v[0] for k, v in parse_qs(u.query).items()}
            if p in ('/', '/incele'):
                return self.send(200, (ROOT / 'arayuz.html').read_text(encoding='utf-8'), 'text/html; charset=utf-8', {'Cache-Control': 'no-cache'})   # güncellemeden sonra eski sayfa kalmasın
            if p == '/api/kurulumlar':   # ortak kayıt: hangi bilgisayar hangi sürümle, şu an açık mı
                return self.js({'kurulumlar': kurulumlar(st)})
            if p == '/api/guncelleme':   # ?getir=1 → git fetch
                return self.js(guncelleme_durum(a.get('getir') == '1'))
            if p == '/api/hakkinda':
                return self.js(hakkinda())
            if p == '/api/durum':
                return self.js({'t': st.t, 'durum': st.status, 'guncelleniyor': st.guncelleniyor, 'tarama': st.tarama_bilgi()})
            if p == '/api/ara':
                return self.js(st.ara(a))
            if p == '/api/esik/ortak':   # ortak klasördeki eşiklerle eşit mi
                return self.js({**st.esik_durum(), '_tr': _fr().ESIK_AD})
            if p == '/api/esik/tablolar':
                return self.js(st.esik_tablolar())
            if p == '/api/liste':
                return self.js(st.liste_sayfa(a.get('g', '')))
            if p == '/api/panolar':
                return self.js(st.panolar())
            if p == '/api/secim':
                return self.js(st.secim_liste())
            if p == '/api/klasorle':
                return self.js(st.klas().durum())
            if p == '/api/klasorle/bekleyen':
                return self.js(st.bekleyenler())
            if p == '/api/klasorle/foto':
                b = st.klasorle_foto(int(a.get('i', -1)), a.get('b') == '1')
                return self.send(200, b, 'image/jpeg', {'Cache-Control': 'no-store'}) if b else self.send(404, '{"hata":"yok"}')
            if p == '/api/envanter':
                return self.js(st.envanter(a.get('q', '')))
            if p == '/api/secenek':
                ALAN_KANON.tazele(st.idx.db)
                q = st.idx.q
                return self.js({'grup': [r['grup'] for r in q('SELECT DISTINCT grup FROM dosya ORDER BY 1')],
                                'alan': [r['alan'] for r in q(f'SELECT DISTINCT {ALANQ} alan FROM dosya d ORDER BY 1')],
                                'alanlar': [[r['grup'], r['alan'], r['alt']] for r in q(f'SELECT DISTINCT d.grup, {ALANQ} alan, {ALTQ} alt FROM dosya d')],
                                'eleman': [r['eleman'] for r in q("SELECT DISTINCT eleman FROM olcum WHERE tur!='_nokta' ORDER BY 1")],
                                'etiketler': ETIKETLER})
            if p == '/api/ozet':
                return self.js(st.ozet())
            if p == '/api/tam_yok':
                return self.js(st.tam_yok(a))
            if p == '/api/cekimler':
                return self.js(st.cekimler(a))
            if p == '/api/incele':
                r = st.incele(a.get('sha', ''))
                return self.js(r) if r else self.send(404, '{"hata":"yok"}')
            if p == '/api/pano':
                r = st.pano(a.get('grup', ''), a.get('kod', ''))
                return self.js(r) if r else self.send(404, '{"hata":"yok"}')
            if p == '/api/rimg':
                e = st.rimg_imza(a.get('sha', ''), a.get('t', 'v'))   # eşik ya da işaret değişince eski renkli görsel kalmasın; değişmediyse yeniden çizilmez
                if e and self.headers.get('If-None-Match') == e:
                    return self.send(304, b'', 'image/jpeg', {'ETag': e, 'Cache-Control': 'no-cache'})
                b = st.rimg(a.get('sha', ''), a.get('t', 'v'))
                return self.send(200, b, 'image/jpeg', {'Cache-Control': 'no-cache', 'ETag': e}) if b else self.send(404, '{"hata":"yok"}')
            if p == '/api/tgrid':
                r = st.tgrid(a.get('sha', ''))
                return self.js(r) if r else self.send(404, '{"hata":"yok"}')
            if p == '/api/cimg':
                b = st.cimg(a.get('sha', ''), a.get('t', 'v'), a.get('ayd') == '1')
                return self.send(200, b, 'image/jpeg', {'Cache-Control': 'max-age=600'}) if b else self.send(404, '{"hata":"yok"}')
            if p == '/api/ornek':   # eleman envanteri kartlarının örnek fotoğrafları
                import ornek_foto
                return self.js(ornek_foto.durum(st.idx, lambda s: st.cimg(s, 'v'), st.root))
            if p == '/api/ornek/foto':
                import ornek_foto
                f = ornek_foto.D / f"{re.sub('[^a-z_]', '', a.get('tur', ''))}_{int(a.get('i', 0))}.jpg"
                return self.send(200, f.read_bytes(), 'image/jpeg') if f.is_file() else self.send(404, '{"hata":"yok"}')
            if p == '/api/dimg':
                b = st.dimg(a.get('sha', ''), a.get('t', 'v'))
                return self.send(200, b, 'image/jpeg') if b else self.send(404, '{"hata":"yok"}')
            if p == '/api/notlar':
                st.notort.esitle_bekle(1)
                return self.js(st.not_liste())
            if p == '/api/raporlar':
                threading.Thread(target=st.ana_liste_yaz, daemon=True).start()   # ana liste eksikse / eskiyse tazelenir
                rs = [r for r in st.idx.q('SELECT * FROM rapor ORDER BY olusma DESC') if (OUT / r['ad']).is_dir()]   # silinmiş klasörler listelenmez
                for r in rs:
                    r['pdf'] = rapor_dosya(OUT / r['ad'], '.pdf').exists(); r['xlsx'] = rapor_dosya(OUT / r['ad'], '.xlsx').exists()
                return self.js(rs)
            if p == '/api/edge':
                import edge_temizlik
                return self.js(edge_temizlik.durum())
            if p == '/api/torch':
                return self.js(st.torch_durum())
            if p == '/api/onbellek':   # Ayarlar: yerel önbelleğin şu anki boyutu
                return self.js(onbellek_boyut())
            if p == '/api/ayar_ozet':   # Ayarlar sayfası: toplu durum hesabını beklemez
                return self.js(st.ayar_ozeti())
            if p == '/api/toplu':   # klasör başına raporlar (toplu_rapor.py → <arşiv>/RAPORLAR/<mod>)
                return self.js(st.toplu_durum_api())
            if p == '/api/isyon':   # İş yönetimi: çalışan / takılı / sahipsiz işler, süreçler, sıra, son eylemler
                return self.js(st.is_listesi())
            if p == '/api/toplu/gunluk':   # ?mod=&birim= → o klasörün motor günlüğü (hatayı görmek için)
                return self.js(st.toplu_gunluk(a.get('mod', ''), a.get('birim', '')))
            if p == '/api/toplu/eksik':   # ?mod=hizli|tam → güncel olmayan klasörler ve nedeni
                return self.js(st.toplu_eksik(a.get('mod', '')))
            if p == '/api/toplu/elle':   # işareti rapora henüz yansımamış çekimler
                return self.js(st.elle_bekleyen())
            if p == '/api/isler':
                return self.js([st.job(k) for k in sorted(st.jobs, reverse=True)])
            if p == '/api/sistem':
                return self.js({**st.sistem, 'acik': ekran_karti()})
            if p == '/api/esik':   # + gösterim için Türkçe sınıf adları (kayıtta geri yazılmaz)
                return self.js({**rapor_index.esik_yukle(), '_yerel': ortak_esik.imza(ortak_esik.yerel()), '_tr': _fr().ESIK_AD})
            if p.startswith('/zip/'):
                b = st.zip(p[5:], a.get('tur', ''))
                return self.send(200, b, 'application/zip', {'Content-Disposition': f"attachment; filename*=UTF-8''{quote(p[5:] + '.zip')}"}) if b else self.dosya_yok()
            if p.startswith('/rapor/'):
                f = (OUT / p[len('/rapor/'):]).resolve()
                if f.name in ('rapor.pdf', 'rapor.xlsx', 'rapor.html'):   # kalıcı bağlantı → raporun konum adlı dosyası
                    f = rapor_dosya(f.parent, f.suffix).resolve()
                if f.is_relative_to(OUT.resolve()) and f.is_file() and f.suffix in ('.html', '.pdf', '.xlsx', '.jpg', '.png'):
                    ct = {'.html': 'text/html; charset=utf-8', '.pdf': 'application/pdf', '.jpg': 'image/jpeg', '.png': 'image/png',
                          '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}[f.suffix]
                    disp = 'attachment' if f.suffix == '.xlsx' else 'inline'
                    return self.send(200, f.read_bytes(), ct, {'Content-Disposition': f"{disp}; filename*=UTF-8''{quote(f.name)}"})
                return self.dosya_yok()
            self.send(404, '{"hata":"yok"}')

        def dosya_yok(self):
            # Raporlar'daki Excel/zip bağlantısı silinmiş rapora gidince pencere "{}" sayfasında kalıyordu (geri düğmesi yok)
            return self.send(404, '<!doctype html><meta charset="utf-8"><body style="font:15px system-ui;padding:40px">'
                             '<h2>Dosya bulunamadı</h2><p>Rapor silinmiş, taşınmış ya da başka bir programda açık olabilir.</p>'
                             '<p><a href="/#raporlar">← Raporlara dön</a></p>', 'text/html; charset=utf-8')

        def _do_POST(self):
            o = self.headers.get('Origin', '')
            if o and urlparse(o).hostname not in ('127.0.0.1', 'localhost'):
                # başka bir web sitesi tarayıcı üzerinden bu yerel sunucuya istek atamasın (üretim, arşiv, eşik, güncelleme)
                return self.send(403, '{"hata":"yalnız program penceresinden"}')
            body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
            if self.path == '/api/uret/tahmin':
                try:
                    return self.js(st.uret_tahmin([str(x) for x in body.get('yollar') or []], bool(body.get('hizli')), bool(body.get('analiz')),
                                                  str(body.get('cihaz') or 'oto'), bool(body.get('ensemble'))))
                except Exception as ex:  # noqa: BLE001
                    return self.js({'hata': str(ex)})
            if self.path == '/api/uret':
                kilitli = False
                try:
                    if not body.get('yer_tamam') and (t := st.uret_tahmin([str(x) for x in body.get('yollar') or []], bool(body.get('hizli')),
                                                                           bool(body.get('analiz')), str(body.get('cihaz') or 'oto'),
                                                                           bool(body.get('ensemble'))))['yetmez']:
                        return self.js({'hata': 'Diskte yer yetmiyor: ' + t['yetmez'] + '. Yer açıp yeniden deneyin ya da seçimi küçültün.'})
                    kilitli = st.uret_kilit.acquire()   # aynı anda gelen iki istek: ikincisi birincinin işini görsün
                    if not body.get('cakisma_tamam') and (c := st.cakisan(body.get('yollar', []))):
                        return self.js({'cakisma': c})
                    if body.get('bol') and not body.get('analiz'):
                        jid = st.start_bol([str(x) for x in body['yollar']], body.get('kapsam', ''), bool(body.get('ensemble')), bool(body.get('zorla')),
                                           body.get('cihaz') if body.get('cihaz') in ('oto', 'gpu', 'cpu') else 'oto', bool(body.get('hizli')),
                                           body.get('pdf', True) is not False, body.get('excel', True) is not False)
                        return self.js({'is': jid, **st.job(jid)})
                    jid = st.start(body['yollar'], body.get('kapsam', ''), bool(body.get('ensemble')), bool(body.get('zorla')),
                                   body.get('cihaz') if body.get('cihaz') in ('oto', 'gpu', 'cpu') else 'oto', hizli=bool(body.get('hizli')),
                                   analiz=bool(body.get('analiz')), pdf=body.get('pdf', True) is not False, excel=body.get('excel', True) is not False,
                                   parca=bool(body.get('parca')), ad=str(body.get('ad') or ''))
                    return self.js({'is': jid, **st.job(jid)})
                except (ValueError, KeyError, IndexError) as ex:
                    return self.js({'hata': str(ex)})
                finally:
                    if kilitli:
                        st.uret_kilit.release()
            if self.path.startswith('/api/toplu/') and self.path != '/api/toplu/kopya-kontrol':
                st._toplu_son_t = 0   # başlat / duraklat / iptal / sıra: kart bir sonraki yoklamada yeni durumu göstersin
            if self.path == '/api/toplu/kopya-kontrol' and body.get('mod') == 'ikisi':   # hızlı + tam: tek tarama, tek kopya
                t0 = time.time(); k = st.kopya_kontrol_ikisi(bool(body.get('zorla')), bool(body.get('ensemble')))
                yavas_kaydet(f"BAŞLATMA kontrolü hızlı+tam yeniden_uret={bool(body.get('zorla'))} → kopya={k.get('kopya')} güncel={k.get('guncel')} "
                             f"birim hızlı/tam={k.get('birim_hizli')}/{k.get('birim_tam')} uyarı={k.get('uyari', '')} · {time.time() - t0:.0f} sn")   # teşhis
                return self.js(k)
            if self.path == '/api/toplu/kopya-kontrol':   # başlatmadan önce: yerel kopya gerekli mi, ne kadar yer
                k = st.kopya_kontrol(str(body.get('mod', '')), [str(x) for x in body.get('kapsam') or []],
                                     bool(body.get('zorla')), bool(body.get('ensemble')), ilk=float(body.get('ilk') or 0))
                yavas_kaydet(f"BAŞLATMA kontrolü {body.get('mod')} yeniden_uret={bool(body.get('zorla'))} kapsam={len(body.get('kapsam') or [])} → "
                             f"kopya={k.get('kopya')} güncel={k.get('guncel')} birim={k.get('birim')} uyarı={k.get('uyari', '')}")   # teşhis
                return self.js(k)
            if self.path == '/api/toplu/baslat':
                return self.js(st.toplu_baslat(str(body.get('mod', '')), [str(x) for x in body.get('kapsam') or []],
                                               bool(body.get('zorla')), body.get('cihaz') if body.get('cihaz') in ('oto', 'gpu', 'cpu') else 'oto',
                                               bool(body.get('ensemble')), ilk=float(body.get('ilk') or 0)))
            if self.path == '/api/toplu/sira':   # sıraya ekle; {sil: i} sıradan çıkarır
                yavas_kaydet(f"SIRA isteği {json.dumps(body, ensure_ascii=False)[:300]}")   # teşhis
                if body.get('sil') or body.get('tasi'):
                    return self.js(st.sira_duzenle(body.get('sil'), body.get('tasi'), int(body.get('yon') or 0)))
                return self.js(st.toplu_sira(str(body.get('mod', '')), [str(x) for x in body.get('kapsam') or []],
                                             bool(body.get('zorla')), body.get('cihaz') if body.get('cihaz') in ('oto', 'gpu', 'cpu') else 'oto',
                                             bool(body.get('ensemble'))))
            if self.path == '/api/isyon/eylem':   # {tur: durdur|zorla|kapat|terk, mod, pc, pid}; arayüz onay aldıktan sonra
                import is_yonetimi
                return self.js(is_yonetimi.eylem(st.cikti_kok(), st.TOPLU, str(body.get('tur', '')), body.get('mod'), body.get('pc'),
                                                 body.get('pid'), str(body.get('neden', ''))))
            if self.path == '/api/toplu/eski-durdur':   # bu bilgisayardaki eski sürüm üretimini durdur (arayüz onay aldıktan sonra)
                ad = st.TOPLU.get(str(body.get('mod', '')))
                return self.js(tr.eski_durdur(tr.sis(st.cikti_kok() / ad) / '_kilit.json') if ad else {'hata': 'bilinmeyen tür'})
            if self.path == '/api/toplu/iptal':
                return self.js(st.toplu_iptal(str(body.get('mod', ''))))
            if self.path == '/api/toplu/durdur':
                return self.js(st.toplu_durdur(str(body.get('mod', ''))))
            if self.path == '/api/guncelle':
                if st._bende_is_var():   # süren üretim eski kodla başladı; yarıda dosyaları değişirse motorlar yeni kodu yükler
                    return self.js({'hata': 'Rapor üretimi sürüyor; bitince (ya da duraklatınca) güncelleyin.'})
                return self.js(guncelle())
            if self.path == '/api/yeniden-baslat':
                yeniden_baslat(self.server.server_address[1], kur=bool(body.get('kur'))); return self.js({'ok': True})
            if self.path == '/api/edge':   # geride kalan görünmez Edge'leri kapat (süren işinkiler ve kullanıcınınkiler hariç)
                return self.js(edge_temizle('elle'))
            if self.path == '/api/cikti':   # toplu rapor çıktı kökü / yapısı: {sec} | {yol} | {varsayilan} | {yapi}
                if 'calisma_sakla' in body:   # toplu üretimin yerel çalışma kopyaları iş bitince saklansın mı (varsayılan: silinir)
                    ayar_yaz(calisma_sakla=bool(body['calisma_sakla'])); st._temiz = False; return self.js({'ok': True})
                if 'oto_toparla' in body:   # üretim bitince Toparla'yı önersin (10 sn sonra kendiliğinden) mi (varsayılan: evet)
                    ayar_yaz(oto_toparla=bool(body['oto_toparla'])); st._temiz = False; return self.js({'ok': True})
                if 'cpu_sinir' in body:   # işlemci kullanım sınırı (%): çalışan işlere de hemen uygulanır
                    y = cpu_sinir.gecerli(body['cpu_sinir'])
                    ayar_yaz(cpu_sinir=y); n = cpu_sinir.guncelle(y)
                    yavas_kaydet(f'AYAR işlemci sınırı %{y or "yok"} · çalışan {n} işe uygulandı'); return self.js({'ok': True, 'uygulanan': n, 'cpu_sinir': y})
                if 'onbellek_gb' in body:   # yerel analiz önbelleğinin üst sınırı; aşan kısım hemen (arka planda) temizlenir
                    ayar_yaz(onbellek_gb=onbellek_gb(body['onbellek_gb'])); st.onbellek_temizle(); return self.js({'ok': True, 'onbellek_gb': onbellek_gb()})
                if 'eski_model' in body:   # önceki ana model (varsayılan: kapalı)
                    ayar_yaz(eski_model=bool(body['eski_model'])); st._temiz = False; return self.js({'ok': True})
                if 'ekran_karti' in body:   # tanıma ekran kartında (varsayılan: kapalı, işlemci)
                    ayar_yaz(ekran_karti='intel' if body['ekran_karti'] == 'intel' else bool(body['ekran_karti'])); return self.js({'ok': True})
                if 'sira_modeli' in body:   # sıkışık sıraları arayan küçük model (varsayılan: açık)
                    ayar_yaz(sira_modeli=bool(body['sira_modeli'])); st._temiz = False; return self.js({'ok': True})
                if 'oto_onay' in body:   # başlatma onayı dokunulmazsa 10 sn sonra kendiliğinden onaylansın mı (varsayılan: evet)
                    ayar_yaz(oto_onay=bool(body['oto_onay'])); st._temiz = False; return self.js({'ok': True})
                if 'kopya_sakla' in body:   # ağdaki arşivin yerel kopyası iş bitince saklansın mı (varsayılan: silinir)
                    ayar_yaz(kopya_sakla=bool(body['kopya_sakla'])); st._temiz = False; return self.js({'ok': True})
                if 'palet' in body:   # arayüz renk paleti: mevcut (varsayılan) | notr | sicak | orman | kum
                    ayar_yaz(palet=body['palet'] if body['palet'] in PALET_BG else 'mevcut'); return self.js({'ok': True})
                if 'excel' in body or 'pdf' in body or 'max_mb' in body:   # toplu üretimin biçimleri ve PDF parça sınırı
                    a = ayar_oku(); y = {k: bool(body[k]) for k in ('excel', 'pdf') if k in body}
                    if not y.get('excel', bool(a.get('excel'))) and not y.get('pdf', a.get('pdf', True) is not False):
                        return self.js({'hata': 'En az bir biçim (PDF ya da Excel) seçili kalmalı.'})
                    if 'max_mb' in body:
                        y['max_mb'] = max(5, min(100, float(body['max_mb'])))
                    ayar_yaz(**y); return self.js({'ok': True})
                if body.get('tek'):   # Raporlar sekmesinin (toplu olmayan) çıktı klasörü
                    return self.js(st.tek_degis(body.get('yol'), bool(body.get('sec')), bool(body.get('varsayilan'))))
                return self.js(st.cikti_degis(body.get('yol'), bool(body.get('sec')), bool(body.get('varsayilan')), body.get('yapi')))
            if self.path == '/api/klasor-deneme':
                return self.js(st.klasor_deneme())
            if self.path == '/api/liste-ac':
                return self.js(st.liste_ac(body))
            if self.path == '/api/sistem/kaldir':
                return self.js(st.paket_kaldir('intel' if body.get('tur') == 'intel' else 'nvidia'))
            if self.path == '/api/onbellek-sil':
                return self.js(st.onbellek_sil())
            if self.path in ('/api/klasorle', '/api/secim'):
                try:
                    return self.js(st.klasorle(body) if self.path == '/api/klasorle' else st.secim_yap(body))
                except ValueError as ex:
                    return self.js({'hata': str(ex)})
            if self.path == '/api/liste-yeri':   # pano listesi Excel'lerinin klasörü: {yol} | {sec: true} | {don: true} (arşivdeki)
                return self.js(st.liste_yeri(body))
            if self.path == '/api/arsiv':   # arşiv kökünü değiştir: {yol} ya da {sec: true} (klasör seçme penceresi)
                return self.js(st.arsiv_degis(body.get('yol'), bool(body.get('sec'))))
            if self.path == '/api/toplu/toparla':   # {mod, plan:true} → yapılacaklar; {mod} → uygula (arayüz onay aldıktan sonra)
                m = str(body.get('mod', ''))
                if body.get('plan'):
                    P = st.toparla_plan(m)
                    oz = (f"yeniden={[(x['birim'], x['neden']) for x in P.get('yeniden', [])]} artik={P.get('artik', [])} "
                          f"kayit={P.get('kayit', [])} dizin={P.get('dizin')}")
                    if getattr(st, '_tp_son', {}).get(m) != oz:   # teşhis: Toparla neyi sayıyor (yalnız değişince yazılır)
                        st._tp_son = {**getattr(st, '_tp_son', {}), m: oz}; yavas_kaydet(f'TOPARLA planı {m}: {oz}'[:1500])
                    return self.js(P)
                return self.js(st.toparla(m, body.get('cihaz') if body.get('cihaz') in ('oto', 'gpu', 'cpu') else 'oto', bool(body.get('ensemble'))))
            if self.path == '/api/toplu/eski-ad':   # {mod, birim}: adı değişen klasörün eski raporunu kenara al
                return self.js(st.eski_adliyi_kaldir(str(body.get('mod', '')), str(body.get('birim', ''))))
            if self.path == '/api/toplu/uyari-gizle':   # bir uyarıyı kalıcı kapat (aynı durum için bir daha gösterilmez)
                g = ayar_oku().get('gizli_uyari', []); k = str(body.get('anahtar', ''))[:400]
                if k and k not in g:
                    ayar_yaz(gizli_uyari=(g + [k])[-500:])
                return self.js({'ok': True})
            if self.path == '/api/toplu/dizin-yenile':   # Dizin.html'i ortak dizinden hemen yeniden yaz
                ad = st.TOPLU.get(str(body.get('mod', '')))
                return self.js({'ok': tr.dizin_tazele(st.cikti_kok() / ad, body['mod'], zorla=True)} if ad else {'hata': 'bilinmeyen tür'})
            if self.path == '/api/toplu/ac':
                ad = str(body.get('ad', ''))
                ad = next((v for v in st.TOPLU.values() if ad.startswith(v)), ad)   # kartta "Tam tarama (modelli)" yazar
                if ad not in st.TOPLU.values():
                    return self.js({'hata': 'bilinmeyen tür'})
                d = st.cikti_kok() / ad
                if body.get('yol'):   # tek rapor: PDF'i aç ya da klasöründe göster
                    f = (d / str(body['yol'])).resolve()
                    if not f.is_relative_to(d.resolve()) or not f.is_file():
                        return self.js({'hata': 'Rapor dosyası bulunamadı (taşınmış ya da silinmiş olabilir)'})
                    if body.get('goster'):
                        subprocess.Popen(['explorer', '/select,', str(f)])
                    else:
                        os.startfile(str(f))
                    return self.js({'ok': True})
                if body.get('dizin') and (tr.sis(d) / '_dizin.json').exists():
                    try:   # Dizin.html yalnız üretim sonunda yazılıyordu: program güncellenince görünüm eski kalırdı
                        dz = tr.dizin_oku(d)
                        if dz:
                            tr.dizin_html(d, dz, 'tam' if ad == 'Tam tarama' else 'hizli')
                    except Exception:  # noqa: BLE001  (ağ kesintisi vb.: eldeki Dizin.html açılır)
                        pass
                    if (d / 'Dizin.html').exists():
                        os.startfile(str(d / 'Dizin.html'))
                elif d.is_dir():
                    subprocess.Popen(['explorer', str(d)])
                else:
                    return self.js({'hata': 'henüz üretilmedi'})
                return self.js({'ok': True})
            if self.path == '/api/klasor':   # raporun PDF'ini Gezgin'de seçili göster
                d = (OUT / str(body.get('rapor', ''))).resolve()
                if not d.is_dir() or OUT.resolve() not in d.parents:
                    return self.js({'hata': 'rapor klasörü bulunamadı'})
                f = rapor_dosya(d, '.pdf')
                j = next((x for x in st.jobs.values() if x.get('rapor') == str(body.get('rapor', '')) and x.get('teslim')), None)
                if j and (pathlib.Path(j['teslim']) / f.name).exists():   # seçilen klasöre kopyalanmışsa orada göster
                    f = pathlib.Path(j['teslim']) / f.name
                subprocess.Popen(['explorer', '/select,', str(f)] if f.exists() else ['explorer', str(d)])
                return self.js({'ok': True})
            if self.path == '/api/is/geri':
                st.geri(str(body.get('is', ''))); return self.js({'ok': True})
            if self.path == '/api/is/teslim':   # Tek raporlar klasörüne kopyalanamayan raporu yeniden kopyala
                j = st.jobs.get(str(body.get('is', '')))
                if not j:
                    return self.js({'hata': 'iş bulunamadı'})
                return self.js({'ok': True} if st.teslim(j) else {'hata': j.get('teslim_hata') or 'kopyalanamadı'})
            if self.path in ('/api/is/duraklat', '/api/is/devam', '/api/is/kaldir', '/api/is/iptal'):
                jid = str(body.get('is', ''))
                if jid not in st.jobs:
                    return self.js({'hata': 'iş bulunamadı'})
                try:
                    {'/api/is/duraklat': st.duraklat, '/api/is/devam': st.devam, '/api/is/kaldir': st.kaldir, '/api/is/iptal': st.iptal}[self.path](jid)
                except ValueError as ex:
                    return self.js({'hata': str(ex)})
                return self.js({'ok': True})
            if self.path == '/api/bol/ac':   # Raporlar sekmesindeki klasöre bölünmüş iş: rapor listesi ya da klasör
                j = st.jobs.get(str(body.get('is', '')))
                if not j or j.get('tur') != 'bol':
                    return self.js({'hata': 'İş bulunamadı'})
                h = pathlib.Path(j['hedef'])
                if body.get('klasor'):
                    os.startfile(str(h if h.is_dir() else h.parent))
                elif tr.dizin_dosyasi(h).exists():
                    os.startfile(str(tr.dizin_dosyasi(h)))
                else:
                    return self.js({'hata': 'Rapor listesi henüz yok'})
                return self.js({'ok': True})
            if self.path == '/api/analiz':
                try:
                    return self.js({'sha': st.analiz_tek(body.get('yol', ''))})
                except (ValueError, subprocess.TimeoutExpired) as ex:
                    return self.js({'hata': str(ex)})
            if self.path == '/api/sistem/kur':
                st.gpu_kur('intel' if body.get('tur') == 'intel' else 'nvidia'); return self.js({'ok': True})
            if self.path == '/api/sistem/denetle':
                st.sistem_denetle(); return self.js({**st.sistem, 'acik': ekran_karti()})
            if self.path == '/api/not':
                if isinstance(body.get('id'), list):   # Notlar: seçilenler birlikte
                    ids = [int(x) for x in body['id'][:5000]]; sh = {r['sha'] for i in ids for r in st.idx.q('SELECT sha FROM notlar WHERE id=?', (i,))}
                    st.notort.durum(ids, body.get('durum', 'çözüldü'))
                    for s in sh:
                        try:
                            st.elle_isle(s)
                        except Exception as ex:  # noqa: BLE001   durum kaydedildi; bağlama arka planda yeniden denenir
                            yavas_kaydet(f'ELLE işlenemedi {s[:12]}: {type(ex).__name__}: {ex}')
                    return self.js({'ok': True})
                if body.get('id'):
                    n = st.idx.q('SELECT sha, etiket FROM notlar WHERE id=?', (int(body['id']),))
                    st.notort.durum(int(body['id']), body.get('durum', 'çözüldü'))
                    sha, etiket = (n[0]['sha'], n[0]['etiket']) if n else ('', '')
                else:
                    sha, etiket = body['sha'], body.get('etiket', 'Diğer')
                    if h := elle.karar(etiket, body.get('metin', '')):   # aynı satırın önceki kararı kapanır, yenisi geçer
                        for n in st.idx.q("SELECT id, etiket, metin FROM notlar WHERE sha=? AND durum='açık'", (sha,)):
                            if elle.ayni_satir(elle.karar(n['etiket'], n['metin']), h):
                                st.notort.durum(n['id'], 'çözüldü')
                    st.notort.ekle(sha, etiket, body.get('metin', ''))
                sonuc = ''
                if sha and (etiket.startswith(elle.ETIKET) or etiket == elle.SEVIYE or etiket in elle.KAPATAN):
                    try:
                        sonuc = st.elle_isle(sha, body.get('metin', ''), etiket)
                    except Exception as ex:  # noqa: BLE001   not kaydedildi; bağlama arka planda yeniden denenir
                        yavas_kaydet(f'ELLE işlenemedi {sha[:12]}: {type(ex).__name__}: {ex}')
                return self.js({'ok': True, 'sonuc': sonuc})
            if self.path == '/api/yenile':   # arka planda tarama sürüyorsa ikincisi başlatılmaz, o beklenir (ağda iki tarama üst üste biniyordu)
                st.refresh_arka(); th = st._rth
                if th:
                    th.join()
                return self.js({'ok': True, 't': st.t})
            if self.path == '/api/yeniden-analiz':   # Ayarlar › Bakım ve teşhis: onaydan sonra
                if body.get('onay') != 'evet':
                    return self.send(403, '{"hata":"onaylanmadı"}')
                return self.js(st.yeniden_analiz(str(body.get('mod', '')), [str(x) for x in body.get('kapsam') or []]))
            if self.path == '/api/gunluk_gonder':   # teşhis: günlükleri GitHub'daki ayrı 'teshis' dalına gönder
                o = self.headers.get('Origin', '')
                if o and urlparse(o).hostname not in ('127.0.0.1', 'localhost'):   # başka siteden tetiklenemesin
                    return self.send(403, '{"hata":"yalnız program penceresinden"}')
                return self.js(st.gunluk_gonder())
            if self.path == '/api/olay':   # teşhis: arayüzdeki önemli kullanıcı olayları (başlatma onayı elle / kendiliğinden)
                yavas_kaydet('ARAYÜZ ' + str(body.get('olay', ''))[:300]); return self.js({'ok': True})
            if self.path == '/api/yavas':   # arayüz: meşgul çizgisi uzun sürdü, bekleyen istekler
                yavas_kaydet(f"ARAYÜZ meşgul {body.get('sn')} sn · bekleyen: {body.get('bekleyen')}\n" + is_parcaciklari())
                return self.js({'ok': True})
            if self.path == '/api/esik':
                return self.js(st.esik_kaydet(body))
            if self.path == '/api/esik/esitle':   # {yon: al|gonder, imza}: ortak klasörle tek tıkla eşitle
                return self.js(st.esik_esitle(str(body.get('yon', '')), str(body.get('imza', ''))))
            if self.path == '/api/esik/kendi':    # fark bilinerek bu bilgisayarın eşikleriyle devam
                return self.js(st.esik_kendi())
            if self.path == '/api/esik/yenile':   # Raporlar'daki raporları şimdiki eşiklerle yenile (yalnız kullanıcı isteyince)
                return self.js(st.esik_yenile())
            if self.path == '/api/esik/arsiv':    # arşiv hatırlatması görüldü: kullanıcı üretimi başlattı ya da kapattı
                return self.js(st.esik_arsiv_tamam())
            if self.path == '/api/esik/tablo':    # {islem: kaydet|uygula|sil, ad}: adlandırılmış özel tablolar
                return self.js(st.esik_tablo(str(body.get('islem', '')), str(body.get('ad', '')), bool(body.get('uzerine'))))
            self.send(404, '{"hata":"yok"}')
    return H


def pencere(url):
    """Uygulama penceresi: Edge 'uygulama' kipi (adres çubuğu, sekme yok; kendi görev çubuğu simgesi).
    Ayrı profil sayesinde pencere kendi sürecidir; kapanınca döner. Edge yoksa varsayılan tarayıcı."""
    from edge_pdf import SEKME_KAYDI, edge_yolu
    edge = edge_yolu()
    if not edge:
        webbrowser.open(url); return None
    prof = OUT / '_uygulama_profil'
    return subprocess.Popen([edge, f'--app={url}', '--window-size=1440,920', f'--user-data-dir={prof}',
                             '--no-first-run', '--no-proxy-server', '--no-default-browser-check', f'--disable-features=Translate,{SEKME_KAYDI}',
                             # profil şişmesin (10.12.2026: eklenti/bileşen indirmeleriyle 907 MB olmuştu): yalnız bu sayfa için gerekenler
                             '--disable-extensions', '--disable-component-extensions-with-background-pages', '--disable-component-update',
                             '--disable-sync', '--disable-background-networking', '--disk-cache-size=52428800'])


def webview_pencere(url, ikon=None, st=None):
    """Yerel pencere (pywebview + Windows'un hazır Edge WebView2 motoru; ayrı tarayıcı profili yok). Pencere kapanana dek
    bekler. pywebview kurulu değilse False döner (Edge 'uygulama' penceresine düşülür)."""
    # WebView2 her açılışta Windows'un otomatik proxy aramasını (WPAD) yapıyor; bazı ağlarda ~45 sn sürüp pencere o süre
    # boş/siyah kalıyordu. Uygulama yalnız yerel sunucuya (127.0.0.1) bağlanır; dış bağlantılar varsayılan tarayıcıda açılır.
    os.environ.setdefault('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS', '--no-proxy-server')
    try:
        import webview
    except ImportError:
        return False
    webview.settings['ALLOW_DOWNLOADS'] = True                 # Excel / zip indirmeleri
    webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER'] = True  # yeni sekmede açılan PDF/HTML varsayılan tarayıcıda
    if ikon is None and (ROOT / 'assets' / 'fluke_reporter.ico').exists():
        ikon = str(ROOT / 'assets' / 'fluke_reporter.ico')
    if os.name == 'nt':   # görev çubuğunda Python değil kendi simgesi ve ayrı grup
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('FlukeReporter.Uygulama')
        except Exception:
            pass
    kok = url.split('#')[0].rstrip('/')

    class Api:   # arayüzdeki "yeni sekmede aç" bağlantıları (PDF/HTML rapor) uygulamanın kendi penceresinde açılır
        def ac(self, adres, baslik=''):
            if not str(adres).startswith(kok):   # dış bağlantı: varsayılan tarayıcı
                import webbrowser
                webbrowser.open(adres); return
            webview.create_window(baslik or 'ThermalReporter', adres, width=1200, height=900, text_select=True, zoomable=True)

        def zum(self, oran=None):   # pencerenin yakınlaştırması (1.0 = %100); oran verilirse önce onu ayarlar
            from System import Action
            b = w.native.webview; s = []

            def yap():
                if oran:
                    b.ZoomFactor = min(5.0, max(0.25, float(oran)))
                s.append(float(b.ZoomFactor))
            w.native.Invoke(Action(yap))
            return s[0]
    # açılış: pencere sayfa çizilene dek gizli kalır (WebView2'nin ilk boş/siyah karesi görünmesin); 8 sn içinde
    # yüklenmezse yine de gösterilir. Arka plan Windows uygulama temasına göre (açık/koyu).
    acik = True
    if os.name == 'nt':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as k:
                acik = bool(winreg.QueryValueEx(k, 'AppsUseLightTheme')[0])
        except OSError:
            pass
    pbg = PALET_BG.get(ayar_oku().get('palet'), PALET_BG['mevcut'])
    w = webview.create_window('ThermalReporter', url, width=1440, height=920, min_size=(900, 600), text_select=True, zoomable=True,
                              js_api=Api(), background_color=pbg[0] if acik else pbg[1], hidden=True)
    arayuz_ortak.ANA_PENCERE = w   # klasör seçme penceresi bunu kullanır (tkinter'den hızlı)
    gosterildi = threading.Event()

    def goster():
        if not gosterildi.is_set():
            gosterildi.set(); w.show()
            PENCERE_HAZIR.set()   # ağır ön yükleme (torch) ancak şimdi başlar
    w.events.loaded += goster
    threading.Timer(8, goster).start()

    def hwnd():
        try:
            return int(w.native.Handle.ToInt64())
        except Exception:  # noqa: BLE001
            import ctypes
            return ctypes.windll.user32.FindWindowW(None, 'ThermalReporter')

    def kapaniyor():   # iş sürerken kapatma: sor (iş arka planda sürer ama bitişi görülmez)
        if st is None or os.name != 'nt':
            return True
        c = st.calisanlar()
        if not c:
            return True
        import ctypes
        ad = '\n'.join('• ' + kod_okunur(str(j.get('kapsam', ''))) for j in c[:5])
        m = (f'{len(c)} iş çalışıyor:\n{ad}\n\nPencereyi kapatırsanız iş arka planda sürer, ama bittiğinde bildirim gelmez. '
             'Bilgisayar kapanırsa iş yarım kalır (sonra "Devam et" ile sürdürülür).\n\nYine de kapatılsın mı?')
        return ctypes.windll.user32.MessageBoxW(hwnd(), m, 'ThermalReporter', 0x4 | 0x30 | 0x100) == 6   # Evet/Hayır, uyarı, varsayılan Hayır
    w.events.closing += kapaniyor

    def izle():   # iş bitince pencere önde değilse görev çubuğu simgesi yanıp söner
        import ctypes
        onceki = set()
        while True:
            time.sleep(3)
            try:
                simdi = {j['id'] for j in st.calisanlar()} | {'toplu_' + k for k, p in st.toplu_p.items() if p.poll() is None}
                h = hwnd()
                if onceki - simdi and h and ctypes.windll.user32.GetForegroundWindow() != h:
                    class FW(ctypes.Structure):
                        _fields_ = [('cbSize', ctypes.c_uint), ('hwnd', ctypes.c_void_p), ('dwFlags', ctypes.c_uint),
                                    ('uCount', ctypes.c_uint), ('dwTimeout', ctypes.c_uint)]
                    f = FW(ctypes.sizeof(FW), h, 0x3 | 0xC, 0, 0)   # başlık + simge, pencere öne gelene dek
                    ctypes.windll.user32.FlashWindowEx(ctypes.byref(f))
                onceki = simdi
            except Exception:  # noqa: BLE001
                pass
    if st is not None and os.name == 'nt':
        threading.Thread(target=izle, daemon=True).start()
    webview.start(private_mode=False, storage_path=str(OUT / '_webview'), icon=ikon)   # tema tercihi (localStorage) kalsın
    return True


class Sunucu(ThreadingHTTPServer):
    """Kapıyı (port) tek başına tutar. Windows'ta SO_REUSEADDR aynı kapıya ikinci sunucunun bağlanmasına izin veriyordu: program
    ikinci kez açılınca iki kopya çalışıyor, iş listesini birbirinin üstüne yazıyordu (22.12.2026)."""
    allow_reuse_address = os.name != 'nt'
    request_queue_size = 64   # varsayılan 5: program kısa süre meşgulken aynı anda gelen isteklerin bir bölümü reddediliyordu (28.12.2026)

    def server_bind(self):
        if os.name == 'nt':
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def sunucu_ac(port, bekle=10):
    """Sunucu; program zaten çalışıyorsa None. Kapı dolu ama yanıt veren yoksa (yeni kapanan kopyanın bağlantıları) biraz bekler."""
    son = time.time() + bekle
    while True:
        try:
            return Sunucu(('127.0.0.1', port), None)
        except OSError:
            try:
                socket.create_connection(('127.0.0.1', port), timeout=2).close()
                return None
            except OSError:
                if time.time() > son:
                    raise
            time.sleep(.3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--arsiv', default=ayar_oku().get('arsiv') or '', help='termal görüntü klasörü (verilmezse Ayarlar\'da seçilen; tahmin edilmez)')
    ap.add_argument('--port', type=int, default=8770)
    ap.add_argument('--tarayici-acma', action='store_true', help='pencere açma (yalnız sunucu)')
    ap.add_argument('--tarayici', action='store_true', help='uygulama penceresi yerine varsayılan tarayıcıda aç')
    ap.add_argument('--edge', action='store_true', help='yerel pencere (pywebview) yerine Edge uygulama penceresi')
    a = ap.parse_args()
    url = f'http://127.0.0.1:{a.port}/'
    srv = sunucu_ac(a.port)
    if srv is None:   # zaten çalışıyor: yalnız pencereyi aç
        if not a.tarayici_acma:
            if a.tarayici:
                webbrowser.open(url)
            elif a.edge or not webview_pencere(url):
                pencere(url)
        return
    st = State(pathlib.Path(a.arsiv).resolve() if a.arsiv else '')
    srv.RequestHandlerClass = make_handler(st)
    # analiz modülünü (torch vb.) önceden yükle: ilk inceleme/analiz beklemesin. Ama pencere ekrana gelince: program ağ
    # klasöründeyken torch'un yüklenmesi (28.12.2026'ya kadar gerekiyordu) dakikalar sürüyor ve pencereyi o süre boyunca göstermiyordu (15.12.2026 teşhis:
    # torch 189 s, ultralytics 175 s; sayfa 26 s'de hazırken pencere açılmadı).
    def _on_yukle():
        PENCERE_HAZIR.wait(90)
        time.sleep(3)
        _fr()
    if a.tarayici_acma or a.tarayici or a.edge:
        PENCERE_HAZIR.set()
    threading.Thread(target=_on_yukle, daemon=True).start()
    threading.Thread(target=kurulum_kaydi, args=(st,), daemon=True).start()
    if not a.tarayici_acma:   # yalnız sunucu kipi (deneme) kullanıcının kısayollarına dokunmaz
        threading.Thread(target=kisayol_duzelt, daemon=True).start()
    threading.Thread(target=st.notort.surekli, daemon=True, name='notlar').start()
    threading.Thread(target=edge_bekci, daemon=True, name='edge').start()
    print('ThermalReporter arayüzü:', url, flush=True)
    if a.tarayici_acma:
        srv.serve_forever(); return
    if a.tarayici:
        webbrowser.open(url); srv.serve_forever(); return
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    if not a.edge and webview_pencere(url, st=st):   # pencere kapanınca uygulama da kapanır
        srv.shutdown(); return
    w = pencere(url)
    if w is None:
        threading.Event().wait()
    w.wait()   # pencere kapanınca uygulama da kapanır
    srv.shutdown()


if __name__ == '__main__':
    main()
