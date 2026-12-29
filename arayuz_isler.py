"""Raporlar sayfasındaki tek rapor işleri: başlatma, durdurma, ilerleme."""
import contextlib
import cpu_sinir
import hashlib
import itertools
import json
import os
import pathlib
import platform
import rapor_index
import shutil
import subprocess
import threading
import time
import toplu_rapor as tr
from arayuz_ortak import ISLER_F, PY, ROOT, ayar_oku, cihaz_sec, eski_model, sira_acik, sira_secenegi, yavas_kaydet
from rapor_index import OUT, dosya_adi_temizle, guncel_mi, klasor_sec, konum_adi, rapor_dosya


def model_anahtari(hizli, ensemble):
    """Rapor ve analiz anahtarındaki model bölümü, bu bilgisayarın ayarıyla."""
    return rapor_index.model_anahtari(hizli, ensemble, sira_acik(), eski_model())


class RaporIsleri:
    """Raporlar sayfasındaki tek rapor işleri: başlatma, durdurma, ilerleme. State bunu miras alır; kök, kilitler ve durum alanları oradadır."""
    # -- işler (diskte kalıcı: ciktilar/_isler.json; uygulama kapanıp açılsa da görünür ve devam ettirilebilir)
    def _isler_yukle(self):
        try:
            self.jobs = {j['id']: j for j in json.loads(ISLER_F.read_text(encoding='utf-8'))}
            for j in self.jobs.values():   # kopyalama sürerken uygulama kapanmıştı: iş yarıda, Devam ile yeniden başlar
                if j.get('durum') == 'kopyalaniyor':
                    j['durum'] = 'yarim'
        except Exception:  # noqa: BLE001
            self.jobs = {}
        self.procs, self.hiz, self.kaldirilan = {}, {}, {}

    _isler_kilit = threading.Lock()

    def _isler_yaz(self):
        sirali = sorted(self.jobs.values(), key=lambda j: j['id'], reverse=True)   # en yeni 60 iş + süren/duraklatılmış olanların hepsi
        keep = sirali[:60] + [j for j in sirali[60:] if j.get('durum') in ('calisiyor', 'duraklatiliyor', 'duraklatildi', 'kopyalaniyor', 'yarim')]
        with self._isler_kilit:   # birden çok iş parçacığı yazar; atomik: çökme ya da kapanış yarım dosya bırakmasın
            tr.yaz_atomik(ISLER_F, json.dumps(keep, ensure_ascii=False, indent=1))

    YEREL_TOPLU = 'Klasör raporları'   # Raporlar sekmesinde "klasörlere göre böl": ciktilar/<bu>/<konum>/<tür>/... (yalnız bu bilgisayar)

    def _icinde(self, y, dosya=False):   # arşivin içinde var olan klasör (dosya=True: ya da tek dosya) mı
        p = self.root / y
        return p.resolve().is_relative_to(self.root.resolve()) and (p.exists() if dosya else p.is_dir())

    def _konumlar(self, yollar):   # seçilen yolların kapsadığı panolar: {(grup, alan, kod)}
        return {(p['grup'], p['alan'], p['kod']) for p in self.status for py in p['yollar'] for y in yollar
                if py == y or py.startswith(y.rstrip('/') + '/') or y.startswith(py + '/')}

    def arsiv_izi(self, yollar):
        """İş kaydına: hangi arşivde başladı. Arşiv sonra başka yoldan (ağ, sürücü harfi) açılırsa ilk 3 çekimin içeriğinden tanınır."""
        ornek = []
        with contextlib.suppress(OSError):
            for f in itertools.islice((f for y in yollar or [''] for p in [self.root / y] for f in ([p] if p.is_file() else p.rglob('*.[iI][sS]2'))), 3):
                ornek.append({'source': f.relative_to(self.root).as_posix(), 'sha': hashlib.sha256(f.read_bytes()).hexdigest()})
        return {'arsiv': str(self.root), 'ornek': ornek}

    def baska_arsiv(self, j):
        """İş seçili arşivde başlamadıysa kullanıcıya gösterilecek uyarı; aynı arşivse ya da kayıtta arşiv yoksa (eski kayıt) boş."""
        a = j.get('arsiv')
        if not a or os.path.normcase(a) == os.path.normcase(str(self.root)) \
                or (j.get('ornek') and rapor_index._ayni_arsiv({'meta': {'kok': a}, 'shots': j['ornek']}, self.root)):
            return ''
        ad = pathlib.Path(a).name
        return f"Bu iş {ad if ad and ad != self.root.name else a} arşivinde başladı; önce o arşivi seçin."

    def start_bol(self, yollar, kapsam, ensemble, zorla, cihaz, hizli, pdf, excel, jid=None):
        """Seçimi kaynak klasör yapısını koruyarak alan klasörü başına ayrı raporlara böler (toplu üretim motoru), ama
        çıktı ortak klasöre değil bu bilgisayardaki ciktilar/Klasör raporları altına yazılır. Ağdaki arşivde önce yerel kopya."""
        for y in yollar:
            if not self._icinde(y):
                raise ValueError('geçersiz klasör: ' + y)
        kon = self._konumlar(yollar)
        tek_k = pathlib.PurePosixPath(str(yollar[0]).replace('\\', '/').strip('/')).name if len(yollar) == 1 else ''   # tek klasör seçildiyse onun adı (ör. 02-ADP-KOMPANZASYON)
        ad = dosya_adi_temizle(kapsam or tek_k or (konum_adi(kon) if kon else 'Seçim')) or 'Seçim'
        mod = 'hizli' if hizli else 'tam'
        ilk = (self.jobs.get(jid) or {}).get('basla_ilk') or (self.jobs.get(jid) or {}).get('basla') if jid else None   # Devam et
        jid = jid or str(int(time.time() * 1000))
        rp = f'{self.YEREL_TOPLU}/{ad}/{self.TOPLU[mod]}'
        if any(x.get('rapor') == rp and (set(x.get('yollar') or []) != set(yollar) or self.baska_arsiv(x)) for x in self.jobs.values()):   # aynı ad, başka seçim: birbirinin raporunu ezmesin
            import hashlib
            ad += f" ({hashlib.sha1('|'.join(sorted(yollar)).encode()).hexdigest()[:6]})"
        kok_h = self.tek_kok() / self.YEREL_TOPLU / ad; out = OUT / '_bol' / jid; out.mkdir(parents=True, exist_ok=True)
        cmd = [PY, '-X', 'utf8', str(ROOT / 'toplu_rapor.py'), *yollar, '--arsiv', str(self.root), '--hedef', str(kok_h),
               '--cihaz', cihaz_sec(cihaz), '--is-adi', 'bol_' + jid, '--liste-adi', ad] + ([] if hizli else ['--tam'] + (['--ensemble'] if ensemble else sira_secenegi())) \
            + (['--zorla'] + (['--en-erken', str(ilk)] if ilk else []) if zorla else []) + ([] if pdf else ['--pdfsiz']) + ([] if excel else ['--excelsiz']) \
            + (['--yerel-kopya'] if self.yerel_kopya_acik() else []) + ['--max-mb', str(self.bicim_ayar()['max_mb'])]
        j = {'id': jid, 'tur': 'bol', 'basla_ilk': ilk or time.time(), 'rapor': f'{self.YEREL_TOPLU}/{ad}/{self.TOPLU[mod]}', 'hedef': str(kok_h / self.TOPLU[mod]),
             'kapsam': (kapsam or ad) + ' · klasörlere bölünmüş', 'yollar': yollar, 'ensemble': ensemble, 'hizli': hizli, 'analiz': False,
             'zorla': zorla, 'cihaz': cihaz, 'pdf': pdf, 'excel': excel, 'bol': True, 'basla': time.time(), 'log': str(out / 'uretim.log'), **self.arsiv_izi(yollar)}
        self._surec_baslat(jid, j, cmd, out, 'w')
        return jid

    def start(self, yollar, kapsam, ensemble, zorla=False, cihaz='oto', jid=None, hizli=False, analiz=False, pdf=True, excel=True, parca=False, ad=''):
        if not (pdf or excel):
            raise ValueError('PDF ve Excel ikisi birden kapatılamaz; en az birini seçin.')
        for y in yollar:
            if not self._icinde(y, dosya=True):
                raise ValueError('geçersiz yol: ' + y)
        if not self.status and self.guncelleniyor:   # ilk açılış, önbellek yok: rapor adı için taramanın bitmesi beklenir
            self._rth.join()
        # klasör adı konumdan: seçilen yolların kapsadığı panolar (grup, alan, kod)
        kon = self._konumlar(yollar)
        abs_y = [str((self.root / y).resolve()) for y in yollar]
        jid = jid or str(int(time.time() * 1000))
        ek = ''
        if analiz:   # yalnız analiz: rapor klasörü açılmaz, iş günlüğü ciktilar/_analiz altında
            out = OUT / '_analiz' / jid; name = '_analiz/' + jid; hizli = False
        else:
            ad = dosya_adi_temizle(ad)
            kok_ad = (ad or (konum_adi(kon) if kon else 'Seçim')) + (' - hızlı tarama' if hizli else '')
            mesgul = {x['rapor'] for x in self.jobs.values() if x.get('durum') in ('calisiyor', 'duraklatiliyor', 'kopyalaniyor', 'duraklatildi', 'yarim')
                      and (set(x.get('yollar') or []) != set(yollar) or self.baska_arsiv(x))}   # aynı adlı klasörü başka seçimin ya da başka arşivin süren/yarım işi tutuyor
            out = klasor_sec(kok_ad, abs_y, self.root, mesgul); name = out.name
            ek = name[len(kok_ad):]   # aynı adla başka seçim varsa klasöre eklenen " (abc123)": dosya adına da (PDF'ler tek yerde toplanınca çakışmasın)
            if any(x is not self.jobs.get(jid) and x.get('rapor') == name for x in [*self.calisanlar(), *(x for x in list(self.jobs.values()) if x.get('durum') == 'kopyalaniyor')]):
                raise ValueError('Bu rapor şu anda başka bir işte üretiliyor; o bitince yeniden deneyin.')   # iki süreç aynı klasöre yazmasın
        mkey = model_anahtari(hizli, ensemble)
        j = {'id': jid, 'rapor': name, 'kapsam': kapsam or name, 'yollar': yollar, 'ensemble': ensemble, 'hizli': hizli, 'analiz': analiz,
             'zorla': zorla, 'cihaz': cihaz, 'pdf': pdf, 'excel': excel, 'parca': parca, 'ad': ad, 'basla': time.time(), 'log': str(out / 'uretim.log'), **self.arsiv_izi(yollar)}
        mmb = self.bicim_ayar()['max_mb'] if parca and pdf and not analiz else 0
        if not zorla and not analiz and guncel_mi(out, abs_y, mkey, excel, pdf, self.root) and not rapor_index.parca_eksik(out, mmb):
            j.update(durum='guncel', bitis=time.time())
            self.jobs[jid] = j; self._isler_yaz()
            threading.Thread(target=self.teslim, args=(j,), daemon=True).start()   # klasör sonradan değiştiyse oraya da kopyalanır
            return jid
        out.mkdir(parents=True, exist_ok=True)
        (out / 'kaynaklar.txt').write_text('\n'.join(yollar), encoding='utf-8')
        (out / '_duraklat').unlink(missing_ok=True)
        cmd = [PY, '-X', 'utf8', str(ROOT / 'fluke_rapor.py'), '--liste', str(out / 'kaynaklar.txt'), '--cikti', str(out),
               '--kok', str(self.root), '--kapsam', kapsam or (yollar[0] if len(yollar) == 1 else f'{len(yollar)} seçim'), '--cihaz', cihaz_sec(cihaz)] \
            + (['--hizli'] if hizli else ['--ensemble'] if ensemble else sira_secenegi()) + (['--zorla'] if zorla else []) + (['--yalniz-analiz'] if analiz else []) \
            + ([] if pdf else ['--pdfsiz']) + ([] if excel else ['--excelsiz']) + (['--max-mb', str(mmb)] if mmb else []) + (['--ad', ad] if ad and not analiz else []) \
            + (['--ad-ek', ek] if not analiz and ek else [])
        if self.yerel_kopya_acik():   # ağdaki arşiv: seçilen çekimler önce bu bilgisayara kopyalanır (toplu üretimdeki gibi)
            (out / 'uretim.log').write_text('', encoding='utf-8')
            j.update(durum='kopyalaniyor', bitis=None); self.jobs[jid] = j; self._isler_yaz(); self._temiz = False
            threading.Thread(target=self._kopyala_baslat, args=(jid, yollar, cmd, out), daemon=True).start()
            return jid
        self._surec_baslat(jid, j, cmd, out, 'w')
        return jid

    def _surec_baslat(self, jid, j, cmd, out, kip, kok=None):
        with open(out / 'uretim.log', kip, encoding='utf-8') as lf:   # alt süreç kendi kopyasını tutar; buradaki tanıtıcı kapanır
            y = self.cpu_yuzde()
            proc = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, cwd=kok or self.root,   # göreli kaynak yolları buna göre
                                    env=self.alt_env(), creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0) | cpu_sinir.oncelik(y))
        cpu_sinir.bagla(proc, y)
        j.update(durum='calisiyor', pid=proc.pid, pid_ts=time.time(), bitis=None)
        self.jobs[jid] = j; self.procs[jid] = proc; self.hiz.pop(jid, None); self._isler_yaz()

    def _kopyala_baslat(self, jid, yollar, cmd, out):
        j = self.jobs[jid]; log = out / 'uretim.log'; j['kopyali'] = True   # iş kartı iki adımlı: kopyalama → üretim

        def yaz(m):
            with open(log, 'a', encoding='utf-8') as f:
                f.write(m + '\n')
        try:
            ih = tr.kopya_ihtiyaci(self.root, yollar)
            yaz(f"KOPYA {ih['cekim']} çekim, {ih['toplam'] / 1e6:.0f} MB bu bilgisayara kopyalanıyor (ağdan tek tek okumak çok yavaş)")
            if ih['bos'] < ih['gerekli']:
                yaz(f"HATA yerel kopya için yer yetmiyor: ≈{ih['gerekli'] / 1e9:.1f} GB gerekli, {ih['bos'] / 1e9:.1f} GB boş.")
                ayna = None
            else:
                ayna = tr.ayna_kapsam(self.root, yollar, yaz)
        except Exception as e:  # noqa: BLE001
            yaz(f'HATA yerel kopya: {e}'); ayna = None
        if ayna is None:
            j.update(durum='hata', bitis=time.time()); self._isler_yaz(); return
        if j.get('iptal'):   # kopyalama sürerken İptal et'e basıldı: üretim hiç başlamaz
            yaz('IPTAL kopyalama bitti, üretim başlatılmadı (kullanıcı iptal etti)')
            j.update(durum='iptal', bitis=time.time()); self._isler_yaz(); return
        cmd = list(cmd); cmd[cmd.index('--kok') + 1] = str(ayna)
        try:
            self._surec_baslat(jid, j, cmd, out, 'a', ayna)
        except Exception as e:  # noqa: BLE001   iş "kopyalanıyor"da takılı kalmasın
            yaz(f'HATA üretim başlatılamadı: {e}'); j.update(durum='hata', bitis=time.time()); self._isler_yaz(); return
        if j.get('iptal'):   # İptal, bayrak denetimiyle üretimin başlaması arasındaki anda basıldıysa
            self.iptal(jid)

    def duraklat(self, jid):
        j = self.jobs[jid]
        if j.get('durum') == 'calisiyor' and j.get('tur') == 'bol':
            d = tr.durdur_yolu(pathlib.Path(j['hedef']), platform.node()); d.parent.mkdir(parents=True, exist_ok=True); d.touch()
            j['durum'] = 'duraklatiliyor'; self._isler_yaz(); return
        if j.get('durum') == 'calisiyor':
            (pathlib.Path(j['log']).parent / '_duraklat').write_text('1', encoding='utf-8')
            j['durum'] = 'duraklatiliyor'; self._isler_yaz()

    def uret_tahmin(self, yollar, hizli=False, analiz=False, cihaz='oto', ensemble=False):
        """Rapor üret başlamadan (21.12.2026): kaç çekim, kaçının analizi hazır (bu bilgisayarda ya da ortak depoda), tahmini
        süre aralığı ve gereken disk yeri. Yer yetmezse 'yetmez' döner ve iş başlatılmaz. Süreler yaklaşık: hazır çekimde rapor
        yazımı ~0,5-1 sn; yeni analiz ekran kartıyla ~1 sn, işlemciyle ~4-8 sn (hızlı taramada model yok, ~0,3-1 sn)."""
        from rapor_index import ANALIZ_SURUM, cache_dir
        on = [str(y).replace('\\', '/').strip('/') for y in yollar]
        sat = [r for r in self.idx.q('SELECT yol, sha FROM dosya') if r['sha'] and any(r['yol'] == p or r['yol'].startswith(p + '/') for p in on)]
        shas = {r['sha'] for r in sat}; n = len(shas)   # aynı içerikli "(2)" kopyaları raporda bir kez
        hizli = hizli and not analiz; ensemble = ensemble and not hizli
        # analiz anahtarı fluke_rapor'daki gibi (22.12.2026): dosyanın varlığı yetmez, aynı model ve sürümle yapılmış olmalı
        anahtar = ANALIZ_SURUM + '|' + model_anahtari(hizli, ensemble)
        if hizli:
            hazir = {s for s in shas if (cache_dir(s) / 'analiz_hizli.json').exists()}
        else:
            ak = {r['sha']: r['anahtar'] for r in self.idx.q('SELECT sha, anahtar FROM analiz')}
            hazir = {s for s in shas if ak.get(s) == anahtar and (cache_dir(s) / 'analiz.json').exists()}
        kok = self.cikti_kok() / '_sistem' / 'analiz_ortak'
        try:
            for d in (kok.iterdir() if kok.is_dir() else []):
                try:
                    if (d / '_anahtar.txt').read_text(encoding='utf-8').strip() == anahtar:
                        hazir |= shas & {e.name[:-5] for e in os.scandir(d) if e.name.endswith('.json')}
                except OSError:
                    pass
        except OSError:
            pass
        yeni = len(shas - hazir)
        gpu = cihaz_sec(cihaz) == 'gpu' and bool(getattr(self, 'sistem', {}).get('cuda'))   # seçilen cihaz; GPU seçilip yoksa işlemci
        a_alt, a_ust = (0.3, 1.0) if hizli else (0.8, 1.5) if gpu else (4.0, 8.0)
        if ensemble:   # 3 model: model aşaması ≈3 kat
            a_alt, a_ust = a_alt * 2.5, a_ust * 3
        r_alt, r_ust = (0, 0) if analiz else (0.5, 1.0)
        kopya = 0; bos_kopya = None
        if self.yerel_kopya_acik():
            try:
                k = tr.kopya_ihtiyaci(self.root, on); kopya = k['kopyalanacak']; bos_kopya = k['bos']
            except Exception:  # noqa: BLE001
                pass
        sn = (n * r_alt + yeni * a_alt + kopya / 20e6, n * r_ust + yeni * a_ust + kopya / 5e6)
        cikti = 0 if analiz else n * 0.4e6   # PDF + HTML + Excel + ara görüntüler (ölçülen ~0,35 MB/çekim)
        onbellek = yeni * 0.3e6
        bos = shutil.disk_usage(OUT).free
        hedef_bos = bos
        try:
            hedef_bos = shutil.disk_usage(self.tek_kok()).free
        except OSError:
            pass
        pay = 2e8
        yetmez = []
        if bos < onbellek + (cikti if hedef_bos == bos else 0) + pay:
            yetmez.append(f'bu bilgisayarda {(onbellek + cikti + pay) / 1e9:.1f} GB gerekli, {bos / 1e9:.1f} GB boş')
        elif hedef_bos != bos and hedef_bos < cikti + pay:
            yetmez.append(f'rapor klasöründe {(cikti + pay) / 1e9:.1f} GB gerekli, {hedef_bos / 1e9:.1f} GB boş')
        if bos_kopya is not None and bos_kopya < kopya + pay:
            yetmez.append(f'çekimlerin yerel kopyası için {(kopya + pay) / 1e9:.1f} GB gerekli, {bos_kopya / 1e9:.1f} GB boş')
        return {'cekim': n, 'hazir': n - yeni, 'yeni': yeni, 'gpu': gpu,
                'sn_alt': round(sn[0]), 'sn_ust': round(sn[1]), 'mb': round((cikti + onbellek + kopya) / 1e6),
                'kopya_mb': round(kopya / 1e6), 'bos_gb': round(bos / 1e9, 1), 'yetmez': '; '.join(yetmez)}

    def iptal(self, jid):
        """Rapor üret › İptal et (21.12.2026): hemen durdurur (Duraklat çekim sınırında durur, kopyalama sırasında yoktu).
        Klasörlere bölünmüş iş toplu üretimin kendi iptaliyle (yarım klasör yazılmaz, kilitler temizlenir); tek rapor süreç
        ağacı kapatılarak. İş kapanır (Devam et yok); biten analizler önbellekte kalır, aynı seçim yeniden başlatılınca kullanılır."""
        j = self.jobs.get(jid)
        if not j:
            return
        if j.get('durum') == 'kopyalaniyor':
            j['iptal'] = True; j['asama_not'] = 'iptal ediliyor (kopyalama bitince)'; self._isler_yaz(); return
        if j.get('durum') in ('duraklatildi', 'yarim', 'hata'):   # süreç zaten durmuş: yalnız iş kapanır (Devam et kalkar)
            j.update(durum='iptal'); self._isler_yaz(); return
        if j.get('durum') not in ('calisiyor', 'duraklatiliyor'):
            return
        def oldur():
            if self._canli(jid)[0]:   # süreç bu işin süreci olarak doğrulandıysa (başka programı kapatmamak için)
                p = self.procs.get(jid); pid = p.pid if p else j.get('pid')
                subprocess.run(['taskkill', '/T', '/F', '/PID', str(pid)], capture_output=True,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

        if j.get('tur') == 'bol':   # toplu motor kendi iptaliyle durur (kilitleri bırakır); durmazsa 20 sn sonra süreç ağacı kapatılır
            f = OUT / '_toplu' / ('bol_' + jid) / '_iptal'; f.parent.mkdir(parents=True, exist_ok=True); f.touch()
            threading.Thread(target=lambda: (time.sleep(20), oldur()), daemon=True).start()
        else:
            oldur()
        j.update(durum='iptal', bitis=time.time()); self._isler_yaz()
        yavas_kaydet(f"İŞ iptal edildi: {j.get('kapsam')}")

    def devam(self, jid):
        j = self.jobs[jid]
        if j.get('durum') in ('calisiyor', 'duraklatiliyor', 'kopyalaniyor'):
            return jid
        if (m := self.baska_arsiv(j)):
            raise ValueError(m)
        if j.get('tur') == 'bol':
            return self.start_bol(j['yollar'], j['kapsam'].replace(' · klasörlere bölünmüş', ''), j['ensemble'], j.get('zorla', False), j.get('cihaz', 'oto'),
                                  j.get('hizli', False), j.get('pdf', True), j.get('excel', True), jid)
        return self.start(j['yollar'], j['kapsam'], j['ensemble'], j.get('zorla', False), j.get('cihaz', 'oto'), jid, j.get('hizli', False), j.get('analiz', False),
                          j.get('pdf', True), j.get('excel', True), j.get('parca', False), j.get('ad', ''))

    def kaldir(self, jid):
        j = self.jobs.get(jid)
        if j and j.get('durum') not in ('calisiyor', 'duraklatiliyor', 'kopyalaniyor'):
            self.kaldirilan[jid] = self.jobs.pop(jid); self.procs.pop(jid, None); self.hiz.pop(jid, None); self._isler_yaz()

    def geri(self, jid):   # "Kaldır"ı geri al (yalnız bu oturumda kaldırılanlar)
        if jid in self.kaldirilan:
            self.jobs[jid] = self.kaldirilan.pop(jid); self._isler_yaz()

    def calisanlar(self):
        """Şu an çalışan işler (durumları süreçten güncellenir)."""
        out = []
        for jid in list(self.jobs):
            if self.jobs[jid].get('durum') in ('calisiyor', 'duraklatiliyor'):
                try:
                    if self.job(jid)['durum'] in ('calisiyor', 'duraklatiliyor'):
                        out.append(self.jobs[jid])
                except Exception:  # noqa: BLE001
                    pass
        return out

    def cakisan(self, yollar):
        """Verilen yollarla aynı panoları kapsayan, çalışan işlerin adları."""
        def ort(a, b):
            a, b = a.rstrip('/'), b.rstrip('/')
            return a == b or a.startswith(b + '/') or b.startswith(a + '/')
        return [j['kapsam'] for j in self.calisanlar() if any(ort(y, x) for y in yollar for x in j.get('yollar', []))]

    def _canli(self, jid):
        """Süreç hâlâ çalışıyor mu? (uygulama yeniden açıldıysa Popen yok; PID'ye bakılır)"""
        p = self.procs.get(jid)
        if p is not None:
            return p.poll() is None, p.poll()
        pid = self.jobs[jid].get('pid')
        if not pid:
            return False, None
        # 22.12.2026: yalnız numaraya bakılmaz; bilgisayar yeniden başladıysa numara başka programa geçmiş olabilir. Komut satırında
        # fluke_rapor/toplu_rapor geçmeli ve süreç kayıttaki başlangıç anında başlamış olmalı (eski kayıtlarda pid_ts yok: yalnız komut).
        import is_yonetimi
        return is_yonetimi.surec_dogrula(pid, self.jobs[jid].get('pid_ts')) is not None, None

    def job(self, jid):
        j = self.jobs[jid]; log = pathlib.Path(j['log'])
        lines = log.read_text(encoding='utf-8', errors='replace').splitlines() if log.exists() and j['durum'] != 'guncel' else []
        r = {k: j.get(k) for k in ('id', 'rapor', 'kapsam', 'ensemble', 'cihaz', 'hizli', 'analiz', 'kopyali')}
        r.update(basla=time.strftime('%d.%m %H:%M', time.localtime(j['basla'])), toplam=0, yapilan=0, yeni=0, onbellek=0,
                 hiza={'kabul': 0, 'belirsiz': 0, 'uyumsuz': 0}, simdiki='', asama='Arşiv okunuyor', cihaz_ad='', uyari='', hata='')
        bol = j.get('tur') == 'bol'
        for l in (lines if bol else []):   # toplu üretim motorunun günlüğü: "<tarih> <saat> SÖZCÜK ..."
            w = l.split(' ')[2:] or ['']
            if w[0] == 'BASLA':
                kv = dict(x.split('=', 1) for x in w if '=' in x); r['toplam'] = int(kv.get('birim', 0) or 0); r['asama'] = 'Klasör raporları üretiliyor'
            elif w[0] == 'KOPYA':
                r['asama'] = 'Çekimler bu bilgisayara kopyalanıyor'
            elif w[0] == 'TAMAM':
                r['yapilan'] += 1; r['simdiki'] = ' '.join(w[2:])[:160]
            elif w[0] == 'HATA':
                r['hata'] = ' '.join(w[1:])[:300]
            elif w[0] == 'CIHAZ':
                r['cihaz_ad'] = ' '.join(w[1:])
        for l in ([] if bol else lines):
            w = l.split(' ')
            if w[0] == 'TOPLAM':
                r['toplam'] = int(w[1]); r['asama'] = 'Çekimler analiz ediliyor'
            elif w[0] == 'CIHAZ':
                r['cihaz_ad'] = l[6:]
            elif w[0] == 'UYARI':
                r['uyari'] = l[6:]
            elif w[0] == 'ASAMA':
                r['asama'] = 'Rapor yazılıyor: ' + l[6:]
            elif '/' in w[0] and w[0].replace('/', '').isdigit() and len(w) >= 3:
                r['yapilan'] = int(w[0].split('/')[0]); kv = dict(x.split('=', 1) for x in w if '=' in x)
                r['simdiki'] = w[1] + ' · ' + ' '.join(x for x in w[2:] if '=' not in x)
                r['hiza'][kv.get('hiza', '')] = r['hiza'].get(kv.get('hiza', ''), 0) + 1
                r['yeni' if kv.get('kaynak') == 'yeni' else 'onbellek'] += 1
            elif w[0] == 'HATA':
                r['hata'] = l[5:]
            elif l.startswith('Traceback') or 'Error' in w[0]:
                r['hata'] = l
        if r['hata'] and lines and not bol:
            r['hata'] = lines[-1][:300]
        durum = j['durum']
        if durum == 'kopyalaniyor':
            k = next((l for l in lines if l.startswith('KOPYA ') and 'tamam' not in l), '')
            r['asama'] = 'Çekimler bu bilgisayara kopyalanıyor' + (' · ' + k[6:].split(' bu bilgisayara')[0] if k else '')
            r['hata'] = ''
        if durum in ('calisiyor', 'duraklatiliyor'):
            canli, kod = self._canli(jid)
            if not canli:
                son = lines[-1] if lines else ''
                durum = (('bitti' if any(' BITTI ' in l for l in lines[-3:]) else 'duraklatildi' if any(' DURDURULDU' in l for l in lines[-3:])
                          else 'hata') if bol else
                         'duraklatildi' if any(l.startswith('DURAKLATILDI') for l in lines[-3:]) else
                         'hata' if kod not in (None, 0) else
                         'bitti' if any(' çekim (' in l or l.startswith('Rapor güncel') or (j.get('analiz') and 'çekim analiz edildi' in l) for l in lines[-5:]) else
                         'hata' if r['hata'] or any('rapor üretilmedi' in l for l in lines[-3:]) else 'yarim')
                j['durum'] = durum; j['bitis'] = time.time(); self._isler_yaz()
                if durum == 'bitti':
                    self.refresh_arka()
                    if not bol and not j.get('analiz') and ayar_oku().get('tek_cikti'):   # kopyalama dakikalar sürebilir (ağ, açık dosya): arka planda
                        j['teslim_suruyor'] = True; threading.Thread(target=self.teslim, args=(j,), daemon=True).start()
                    if not j.get('analiz'):
                        threading.Thread(target=self.ana_liste_yaz, daemon=True).start()
        if durum == 'hata' and not r['hata'] and lines and not bol:   # ör. "Okunabilir IS2 çekimi yok …; rapor üretilmedi."
            r['hata'] = next((l for l in reversed(lines) if l.strip()), '')[:300]
        r['teslim_hata'] = j.get('teslim_hata'); r['teslim_suruyor'] = bool(j.get('teslim_suruyor'))   # teslim yukarıda başlamış olabilir
        bit = j.get('bitis') or time.time(); r['sure'] = int(bit - j['basla'])
        # hız: son ~2 dakikadaki ilerlemeden (önbellekten gelenler hızlı, yeniler yavaş; ikisi birlikte)
        h = self.hiz.setdefault(jid, []); now = time.time()
        if durum == 'calisiyor' and r['toplam']:
            h.append((now, r['yapilan'])); h[:] = [x for x in h if now - x[0] < 120]
            if len(h) > 1 and h[-1][1] > h[0][1]:
                r['kalan'] = int((r['toplam'] - r['yapilan']) * (h[-1][0] - h[0][0]) / (h[-1][1] - h[0][1]))
        r['durum'] = durum; r['devam_edebilir'] = durum in ('duraklatildi', 'yarim', 'hata')   # İptal: iş kapanır, Devam et yok
        r['dosya'] = {b: rapor_dosya(OUT / j['rapor'], '.' + b).exists() for b in ('pdf', 'xlsx')} if durum in ('bitti', 'guncel') and not bol else {}
        r['zip'] = ','.join(b for b, k in (('pdf', 'pdf'), ('xlsx', 'excel')) if r['dosya'].get(b) and j.get(k, True))   # paket: yalnız bu işte seçilen biçimler
        r['hazir'] = any(r['dosya'].values())
        r['bol'] = bol
        if bol:
            r['liste'] = durum == 'bitti' and tr.dizin_dosyasi(j['hedef']).exists()
        return r
