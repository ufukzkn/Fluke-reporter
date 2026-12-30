"""Pano listeleri, pano seçimi ve IS2 klasörleme."""
import os
import pano_klasorle
import pano_secim
import pathlib
import rapor_index
import termal_pilot as tp
import threading
import time
import zipfile
from arayuz_ortak import ayar_oku, ayar_yaz, is2_penceresi, klasor_penceresi, yavas_kaydet
from rapor_index import OUT, kod_okunur


class PanoListeleri:
    """Pano listeleri, pano seçimi ve IS2 klasörleme. State bunu miras alır; kök, kilitler ve durum alanları oradadır."""
    # -- pano seçimi: aynı kodu paylaşan panolar ve yanlış okutulan karekodlar
    def _secim_eksik_oku(self, yollar):   # listede gösterilecek ama hiç okunmamış çekimler (yalnız okunur)
        gr = {y: (g, k) for y, g, k in self._cek}
        try:
            for y in yollar:
                p = self.root / y; st_ = p.stat(); parca = pathlib.PurePosixPath(y).parts
                try:
                    info, _ = tp.read_capture(tp.Capture(p, gr[y][0], parca[-3] if len(parca) >= 4 else '—', gr[y][1]), self.root, self._books, {})
                    self.idx.put_file(y, st_.st_size, st_.st_mtime, info)
                except Exception as ex:  # noqa: BLE001
                    self._secim_bozuk.add(y); yavas_kaydet(f'PANO SEÇİMİ okunamadı {y}: {ex!r}')
            pano_secim.tazele(self.idx, self._cek, self._books)
        except OSError as ex:
            yavas_kaydet(f'PANO SEÇİMİ okuma yarıda kaldı: {ex}')

    def secim_liste(self):
        """Belirsizleri ayıkla sayfası: hangi çekimlerin panosu belirsiz, adaylar, çekim sırasında önceki / sonraki pano ve varsa tahmin."""
        if not hasattr(self, '_cek'):
            return {'hazir': False, 'gruplar': []}
        B = self._books; S = pano_secim.etkin(); R = {r['yol']: r for r in self.idx.q('SELECT yol, sha, tarih, pano, ad, kimlik FROM dosya')}
        adlar = lambda g, t: sorted(B.get(tp.CATALOGUES.get(g, ''), {}).get(t, ()))
        self._secim_bozuk = getattr(self, '_secim_bozuk', set()); hepsi, eksik, gorulen = [], [], set()
        for y, g, kl in self._cek:
            r = R.get(y); kod = tp.short_code(kl, g) or tp.short_code((r or {}).get('kimlik') or '', g); t = tp.token(kod) if kod else ''
            n = adlar(g, t) if t else []; s = S.get(r['sha']) if r else None
            kq = tp.short_code((r or {}).get('kimlik') or '', g); fark = bool(kod and kq and tp.token(kq) != t)   # klasör başka pano, karekod başka pano diyor
            tur = 'qr' if not kod else 'fark' if fark else 'cakisma' if len(n) > 1 else 'elle' if s else ''
            if not r:
                if tur and y not in self._secim_bozuk:
                    eksik.append(y)
                continue
            if r['sha'] in gorulen:   # aynı dosyanın "(2)" kopyası
                continue
            gorulen.add(r['sha'])
            hepsi.append({'yol': y, 'g': g, 'tok': t, 'kod': kod or kod_okunur(kl), 'kq': kq if fark else '', 'adlar': n, 'tur': tur, 'secim': s, **{k: r[k] for k in ('sha', 'tarih', 'pano', 'ad')}})
        th = getattr(self, '_secim_th', None)
        if eksik and not (th and th.is_alive()):
            self._secim_th = threading.Thread(target=self._secim_eksik_oku, args=(eksik,), daemon=True); self._secim_th.start()
        hepsi.sort(key=lambda x: (x['tarih'] or '', x['yol'].rsplit('/', 1)[-1]))
        L = self.liste(); listede = {t: ' / '.join(a) for t, (g, a) in L.kod.items() if g != '02'}
        cekilen = {x['tok'] for x in hepsi if x['tok']} | {tp.token(x['secim']['kod']) for x in hepsi if x['secim']} | {tp.token(p['kod']) for p in self.status if p['cekim']}
        G = {}; i = 0; komsu = lambda x: {'pano': x['pano'], 'ad': x['ad'], 'saat': (x['tarih'] or '')[11:16], 'gun': (x['tarih'] or '')[:10]} if x else None
        while i < len(hepsi):
            j = i; x = hepsi[i]; ayni = lambda a, b: (a['g'], a['kod'], a['kq'], (a['tarih'] or '')[:10]) == (b['g'], b['kod'], b['kq'], (b['tarih'] or '')[:10])
            while j < len(hepsi) and ayni(hepsi[j], x):
                j += 1
            if x['tur']:
                o = hepsi[i - 1] if i else None; s = hepsi[j] if j < len(hepsi) else None
                gun = lambda k: k if k and (k['tarih'] or '')[:10] == (x['tarih'] or '')[:10] else None
                o, s = gun(o), gun(s)
                on = {tp.token(k['kod'])[:2]: k['kod'].split('-')[0] for k in (o, s) if k and '-' in k['kod']}   # arşivdeki yazım: Ü3-… değil U3-…
                yz = lambda t: on.get(t[:2], pano_klasorle.kod_yaz(t).split('-')[0]) + '-' + pano_klasorle.kod_yaz(t).split('-', 1)[1]
                th_ = [{'kod': yz(t), 'ad': listede[t], 'guclu': gu} for t, gu in pano_secim.tahmin(o and o['kod'], s and s['kod'], listede, cekilen)] if x['tur'] == 'qr' else []
                gr = G.setdefault((x['g'], x['kod'], x['kq']), {'tur': x['tur'], 'kod': x['kod'], 'kq': x['kq'], 'grup': tp.GROUPS[x['g']], 'alan': rapor_index.alan_adi(x['yol'].split('/')[1]) if x['yol'].count('/') >= 3 else '',
                                                       'adaylar': [{'kod': x['kod'], 'ad': a} for a in x['adlar']] if x['tur'] == 'cakisma' else
                                                                  [{'kod': k, 'ad': a} for k, tk in ((x['kod'], x['tok']), (x['kq'], tp.token(x['kq']))) for a in L.kod.get(tk, ('', []))[1]] if x['tur'] == 'fark' else [], 'seri': []})
                gr['seri'].append({'once': komsu(o), 'sonra': komsu(s), 'tahmin': th_,
                                   'cekim': [{'sha': c['sha'], 'dosya': c['yol'].rsplit('/', 1)[-1], 'tarih': (c['tarih'] or '')[:16],
                                              'secim': {k: c['secim'].get(k) for k in ('kod', 'ad', 'pc')} if c['secim'] else None} for c in hepsi[i:j]]})
            i = j
        out = sorted(G.values(), key=lambda g: ({'qr': 0, 'fark': 1, 'cakisma': 2, 'elle': 3}[g['tur']], g['grup'], g['kod']))
        return {'hazir': True, 'okunuyor': len(eksik), 'gruplar': out,
                'bekleyen': sum(1 for g in out if g['tur'] != 'elle' and any(not c['secim'] for s in g['seri'] for c in s['cekim']))}

    def secim_yap(self, b):
        shalar = {str(s) for s in b.get('sha') or []}; kod = str(b.get('kod') or '').strip(); ad = str(b.get('ad') or '').strip()
        R = [r for r in self.idx.q('SELECT yol, sha, pano, grup FROM dosya ORDER BY yol')]; cek = {r['sha']: r['yol'] for r in reversed(R) if r['sha'] in shalar}
        if not cek:
            raise ValueError('Önce çekimleri işaretleyin.')
        if kod:
            L = self.liste(); t, yok = L.coz(kod)
            if not t:
                raise ValueError(f'Pano listelerinde bu kod yok: {yok or kod}')
            adl = L.kod[t][1]
            if ad and ad not in adl:
                raise ValueError(f'{pano_klasorle.kod_yaz(t)} kodunun listedeki adlarından birini seçin.')
            if not ad:
                if len(adl) > 1:
                    raise ValueError(f'{pano_klasorle.kod_yaz(t)} kodu listede {len(adl)} panoda geçiyor; adını da seçin.')
                ad = adl[0]
            kod = next((r['pano'] for r in R if tp.token(r['pano']) == t and tp.short_code(r['pano'], '03')), None) or pano_klasorle.kod_yaz(t)   # arşivdeki yazımı (U3-… / Ü3-…)
        pano_secim.ekle(list(cek.items()), kod, ad)
        if hasattr(self, '_cek'):
            pano_secim.tazele(self.idx, self._cek, self._books)

        def gonder():
            try:
                pano_secim.esitle(self._sis())
            except OSError as ex:
                yavas_kaydet(f'PANO SEÇİMİ sonra gönderilecek: {ex}')
        t = threading.Thread(target=gonder, daemon=True); t.start(); t.join(.7); self.tara_sonra()
        return {'ok': True, 'n': len(cek), 'kod': kod, 'ad': ad}

    # -- pano listeleri ve klasörleme
    def klas(self):
        with self.lock:
            if not hasattr(self, '_klas'):
                self._klas = pano_klasorle.Is(); self._klas.hedef = ayar_oku().get('klasorle_hedef') or ''
        if not self._klas.mesgul():
            self._klas.liste_kok = str(self.root)
        return self._klas

    def panolar(self):
        if not self.root.is_dir() and not tp.elle_liste():
            return {'satir': [], 'hata': 'Arşiv klasörü seçilmedi ya da ulaşılamıyor.', **self.liste_yeri_ozet()}
        L = pano_klasorle.Listeler(self.root, OUT / '_pano_listeleri_ekran.json')
        dur = {p.get('anahtar'): p for p in self.status}; out = []
        for t, (g, adlar) in L.kod.items():
            p = dur.get(f'{g}|{t}') or {}; b = L.bolge(t)
            out.append({'kod': pano_klasorle.kod_yaz(t), 'ad': adlar, 'g': g, 'grup': tp.GROUPS[g], 'bolge': b,
                        'bolge_ad': f'{b} · {rapor_index.tr_baslik(pano_klasorle.BOLGE[b])}' if b else '',
                        'cekim': p.get('cekim', 0), 'pano': p.get('kod') if p.get('cekim') else ''})
        return {'satir': out, 'sorun': L.sorun, 'excel': [f.name for f in self.liste_excel()], **self.liste_yeri_ozet()}

    def liste_excel(self):
        """Pano listesi Excel'leri (programın okudukları; liste başına bir dosya)."""
        try:
            L = {}
            for f in tp.liste_dosyalari(self.root):
                if k := tp.liste_adi(f.stem):
                    L.setdefault(k, f)
            return list(L.values())
        except OSError:
            return []

    liste_sorun = []

    @staticmethod
    def liste_denetle(diag, books, panels):
        """Pano adlarını sessizce boş bırakan liste sorunları. Yalnız arşivde çekimi olan fabrikalar için: listesi okunamayan ve panolarının
        önemli bölümü listede bulunmayan (kod sütunu bozulmuş, satırları silinmiş) listeler. panels: {(grup, kod anahtarı): …}, yalnız çekimi olanlar."""
        out = []; neden = {d['yol']: d.get('ayrıntı', '') for d in diag if d['durum'] == tp.LISTE_EKSIK}
        for g, ad in tp.CATALOGUES.items():
            K = [t for (x, t) in panels if x == g and tp.short_code(panels[x, t]['kod'], g)]
            if not K:
                continue
            yok = [t for t in K if t not in books.get(ad, {})]
            if ad not in books:
                out.append(f"{tp.GROUPS[g]}: pano listesi okunamadı, {len(K)} panonun adı raporlarda boş kalır. {neden.get(ad, '')}")
            elif len(yok) >= 3 and len(yok) * 10 >= len(K):
                out.append(f'{tp.GROUPS[g]}: çekimi olan {len(K)} panonun {len(yok)} tanesi pano listesinde yok, adları boş kalır. Excel\'deki kod sütunu değişmiş ya da satırlar silinmiş olabilir.')
        return out

    def liste_yeri_ozet(self):
        """Pano listesi klasörü: şu an okunan yer, elle seçilmiş mi, seçilen yere ulaşılamıyor mu."""
        y = ayar_oku().get('liste_klasor') or ''; o = getattr(self, '_ly', None)
        if o and o[0] == (str(self.root), y) and time.time() - o[1] < 30:   # durum sorgusu sık gelir; ağdaki klasör her seferinde taranmasın
            return {**o[2], 'liste_sorun': self.liste_sorun}
        L = self.liste_excel() if self._arsiv_var() or tp.elle_liste() else []
        r = {'liste_yeri': str(L[0].parent) if L else '', 'liste_n': len(L), 'liste_ozel': y, 'liste_kopuk': bool(y) and not tp.elle_liste()}
        self._ly = ((str(self.root), y), time.time(), r); return {**r, 'liste_sorun': self.liste_sorun}

    def liste_yeri(self, b):
        """Pano listesi Excel'lerinin klasörünü elle seçer ({sec} pencere, {yol} yazılan) ya da arşivdekine döner ({don})."""
        if self.kuyruk or self._bende_is_var():   # süren üretimin yarısı eski, yarısı yeni adlarla çıkmasın
            return {'hata': 'Rapor üretimi sürüyor ya da sırada iş var. Bitince ya da iptal edince değiştirin.'}
        if b.get('don'):
            ayar_yaz(liste_klasor=''); self.refresh(); return {'ok': True, **self.liste_yeri_ozet()}
        yol = b.get('yol')
        if b.get('sec'):
            yol = klasor_penceresi('Pano listesi Excel dosyalarının bulunduğu klasörü seçin', next((f.parent for f in self.liste_excel()), self.root if self.root.is_dir() else pathlib.Path.home()))
            if yol is None:
                return {'hata': 'Klasör seçme penceresi açılamadı; "Yolu yaz…" ile klasör yolunu yapıştırın.'}
            if not yol:
                return {'iptal': True}
        p = pathlib.Path(str(yol or '')).expanduser()
        p = p.parent if p.is_file() else p
        if not p.is_dir():
            return {'hata': 'Klasör bulunamadı.'}
        if not any(tp.liste_adi(f.stem) for f in p.glob('*.xlsx') if not f.name.startswith('~$')):
            return {'hata': 'Bu klasörde pano listesi Excel’i yok. Beklenen adlar: “Ü1 Pano Kodları” … “Ü4 Pano Kodları”, “ADP-KOMPANSAZYON” (.xlsx).'}
        ayar_yaz(liste_klasor=str(p.resolve())); self.refresh()
        return {'ok': True, **self.liste_yeri_ozet()}

    def liste_sayfa(self, g):
        """Bir pano listesi Excel'i, sayfa görünümü için: Excel sırasıyla satırlar ve karekod resimleri. Değişmeyen dosya bellekten."""
        import base64
        import pano_liste
        ad = tp.CATALOGUES.get(g); f = next((x for x in self.liste_excel() if tp.liste_adi(x.stem) == ad), None)
        if not f:
            return {'hata': 'Bu listenin Excel dosyası bulunamadı ya da arşive ulaşılamıyor.'}
        try:
            z = f.stat(); k = (str(f), z.st_size, z.st_mtime); B = self.__dict__.setdefault('_liste_bellek', {})
            if B.get(g, (None,))[0] != k:
                R, diger = pano_liste.oku(f)
                for r in R:
                    r['t'] = pano_klasorle.kod_yaz(tp.token(r['kod'])) if r['kod'] else ''
                    r['qr_farkli'] = bool(r['qr'] and r['qr_kod'] and tp.token(r['qr_kod']) != tp.token(r['kod']))
                    r['qr'] = base64.b64encode(r['qr']).decode() if r['qr'] else ''
                B[g] = (k, {'dosya': f.name, 'satir': R, 'diger': diger, 'tarih': time.strftime('%d.%m.%Y %H:%M', time.localtime(z.st_mtime))})
            return B[g][1]
        except Exception as e:  # noqa: BLE001  — açık/bozuk Excel: sayfa, programın bildiği listeyi karekodsuz gösterir
            yavas_kaydet(f'LİSTE okunamadı {f.name}: {type(e).__name__}: {e}')
            return {'hata': f'{f.name} şu an okunamadı (başka yerde açık olabilir); karekodsuz gösteriliyor.'}

    def liste_ac(self, b):
        """Pano listesi Excel'ini Excel'de ya da bulunduğu klasörde açar (program yazmaz). Yalnız listedeki dosyalar açılır."""
        L = self.liste_excel()
        if not L:
            return {'hata': 'Pano listesi Excel dosyaları bulunamadı ya da arşive ulaşılamıyor.'}
        if b.get('ad'):
            f = next((x for x in L if x.name == b['ad']), None)
            if not f:
                return {'hata': 'Bu Excel artık yok; sayfayı yenileyin.'}
            os.startfile(str(f))
        else:
            os.startfile(str(L[0].parent))
        return {'ok': True}

    def klasorle(self, b):
        """Klasörleme sayfasının işlemleri; kaynak dosyalar yalnız okunur."""
        k = self.klas(); a = b.get('islem'); bas = self.root if self.root.is_dir() else pathlib.Path.home()
        plan = {'arsiv': self.root if self.root.is_dir() else None, 'onbellek': OUT / '_pano_listeleri_ekran.json'}
        if a in ('klasor', 'dosya', 'hedef'):
            if k.mesgul():
                raise ValueError('Klasörleme sürüyor; önce durdurun.')
            if b.get('yol'):
                y = [str(b['yol']).strip().strip('"')]
            elif a == 'dosya':
                y = is2_penceresi('Klasörlenecek IS2 dosyalarını seçin (Ctrl ile birden çok)', bas)
            else:
                y = klasor_penceresi('Çıktı klasörünü seçin' if a == 'hedef' else 'IS2 dosyalarının bulunduğu klasörü seçin',
                                     k.hedef if a == 'hedef' and k.hedef and pathlib.Path(k.hedef).is_dir() else bas)
                y = None if y is None else [y] if y else []
            if y is None:
                return {'hata': 'Seçme penceresi açılamadı; "Yolu yaz…" ile yapıştırın.'}
            if not y:
                return {'iptal': True}
            y = [os.path.abspath(x) for x in y]
            if a == 'hedef':
                if not pathlib.Path(y[0]).is_dir():
                    return {'hata': 'Klasör bulunamadı: ' + y[0]}
                k.degis(hedef=y[0]); ayar_yaz(klasorle_hedef=y[0])
            else:
                yok = [x for x in y if not (pathlib.Path(x).is_dir() or (pathlib.Path(x).is_file() and x.lower().endswith('.is2')))]
                if yok:
                    return {'hata': 'Klasör ya da IS2 dosyası bulunamadı: ' + yok[0]}
                k.degis(kaynak=list(dict.fromkeys(k.kaynak + y)))
        elif a == 'cikar':
            k.degis(kaynak=[x for x in k.kaynak if x != b['yol']] if b.get('yol') else [])
        elif a == 'alt':
            k.degis(alt=bool(b.get('alt')))
        elif a == 'onizle':
            k.onizle(**plan)
        elif a == 'elle':
            if not str(b.get('kod', '')).strip():
                return {'hata': 'Pano kodunu yazın.'}
            k.elle_yaz([int(n) for n in b.get('no') or []], str(b['kod']).strip()[:60], **plan)
        elif a in ('yerlestir', 'geri'):   # kopyalandıktan sonra karar verilemeyenler klasöründe duranlar
            if k.mesgul():
                raise ValueError('Klasörleme sürüyor; önce bitmesini bekleyin.')
            if a == 'geri':
                n = pano_klasorle.geri_al(k.son); yavas_kaydet(f'KARARSIZ geri alındı: {n} dosya'); k.son = []; r = {'ok': True, 'n': n}
            else:
                if not str(b.get('kod', '')).strip():
                    return {'hata': 'Pano kodunu yazın.'}
                sec = set(b.get('yol') or []); og = [o for o in k.bek if o['yol'] in sec and not o['bozuk']]
                if not og:
                    return {'hata': 'Seçili çekim yok.'}
                r = pano_klasorle.yerlestir(og, str(b['kod']).strip()[:60], self.liste(), plan['arsiv']); k.son = r['tasinan']
                yavas_kaydet(f"KARARSIZ yerleştirildi: {len(r['tasinan'])} dosya → {r['yer']}" + (f" · {len(r['hata'])} hata" if r['hata'] else ''))
            if self.root.is_dir() and any(pathlib.Path(o['kok']) == self.root for o in k.bek):
                threading.Thread(target=self.refresh, daemon=True).start()
            return r
        elif a == 'kopyala':
            def bitince(s):
                yavas_kaydet(f"KLASÖRLEME bitti: {s['kopya']} dosya kopyalandı, {len(s['hata'])} hata → {k.hedef}")
                h = pathlib.Path(k.hedef)
                if s['kopya'] and self.root.is_dir() and (h == self.root or h.is_relative_to(self.root) or self.root.is_relative_to(h)):
                    self.refresh()   # açık arşive eklendi: ekran güncellensin
            k.kopyala(bitince)
        elif a == 'durdur':
            k.durdur()
        elif a == 'ac':
            h = pathlib.Path(k.hedef) / (pano_klasorle.KARAR if b.get('karar') else '')
            if b.get('karar') and k.bek and not h.is_dir():
                h = pathlib.Path(k.bek[0]['kok']) / pano_klasorle.KARAR
            if not k.hedef and not b.get('karar') or not h.is_dir():
                return {'hata': 'Klasör bulunamadı.'}
            os.startfile(str(h))
        else:
            return {'hata': 'bilinmeyen işlem'}
        return {'ok': True}

    def klasor_deneme(self):
        """Ayarlar › Bakım ve teşhis › Klasör denemesi: açık arşivden kendi seçtiği 5 çekimle okuma, yazma, silme gerçekten çalışıyor mu.
        Raporların yazıldığı klasörde geçici bir alt klasör açar ve geri siler; IS2'lere dokunmaz."""
        if not self.secili or not self.root.is_dir():
            return {'hata': 'Arşiv klasörüne ulaşılamıyor: ' + str(self.root)}
        t = time.time(); yol = [c[0] for c in getattr(self, '_cek', [])]
        if not yol:
            return {'hata': 'Arşiv henüz taranmadı; tarama bitince yeniden deneyin.'}
        yer = self.cikti_kok(); yeni = not yer.exists()   # raporların gerçekten yazıldığı klasör
        try:
            yer.mkdir(exist_ok=True)
        except OSError as e:
            return {'hata': f'Rapor klasörü açılamadı ({yer}): {e.strerror or e}'}
        r = pano_klasorle.deneme(yer, [str(self.root / yol[i * (len(yol) - 1) // 4]) for i in range(5)] if len(yol) > 4 else [str(self.root / y) for y in yol])
        if yeni:
            try:
                yer.rmdir()
            except OSError:
                pass
        iyi = not any('HATA' in x or 'silinemedi' in x for x in r)
        r.insert(0, f'Sonuç: {"sorun yok, okuma ve yazma çalışıyor" if iyi else "HATA var, kırmızı satıra bakın"} ({time.time() - t:.0f} sn)')
        for x in r:
            yavas_kaydet('KLASÖR DENEMESİ ' + x)
        return {'satir': r}

    def liste(self):
        try:
            return pano_klasorle.Listeler(self.root, OUT / '_pano_listeleri_ekran.json')
        except OSError as ex:   # arşive ulaşılamıyor: pano seçimi yine yapılabilsin, son taramadaki listeyle; seçim bağlantı gelince gönderilir
            if not getattr(self, '_books', None):
                raise ValueError('Arşive ulaşılamıyor, pano listesi okunamadı. Bağlantı gelince yeniden deneyin.') from ex
            return pano_klasorle.Listeler(self.root, books=self._books)

    def bekleyenler(self):
        """Karar verilemeyenler klasöründe duran çekimler: çıktı klasöründe ve açık arşivde."""
        k = self.klas()
        kok = {os.path.normcase(str(x)): str(x) for x in (k.hedef, self.root) if x and (pathlib.Path(x) / pano_klasorle.KARAR).is_dir()}
        k.bek = pano_klasorle.bekleyen(kok.values(), self.liste()) if kok else []
        return {'oge': k.bek, 'geri': len(k.son)}

    def klasorle_foto(self, i, bek=False):   # karar verilemeyen çekimin görünür fotoğrafı (yoksa termal önizleme)
        k = self.klas(); L = k.bek if bek else (k.plan or {}).get('oge') or []
        if not 0 <= i < len(L):
            return None
        try:
            with zipfile.ZipFile(L[i]['yol']) as z:
                n = [x for x in z.namelist() if x.lower().endswith(('.jpg', '.jpeg'))]
                n = [x for x in n if x.lower().startswith('images/main/')] or n
                return tp.read_image(z, max(n, key=lambda x: z.getinfo(x).file_size))[0] if n else None
        except Exception:  # noqa: BLE001
            return None
