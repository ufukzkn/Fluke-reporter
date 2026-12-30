"""Bulgular, çekimler, envanter ve inceleme görüntüleri: okuma işleri."""
import io
import json
import os
import pathlib
import rapor_index
import subprocess
import termal_pilot as tp
import threading
from arayuz_ortak import (ALANQ, ALAN_KANON, ALTQ, BAGLANAMADI, ELLE_DISI, ETIKETLER, PANO_DISI, PY, ROOT, SATIR_SINIR, SEVQ, TEKRAR, YAKLASIK, _fr,
    cekim_yolu, elle_uygula, cihaz_sec, sira_secenegi, coklu_kosul, not_basi, metin_kosulu, tarih_kosulu, yavas_kaydet)
from rapor_index import OUT, cache_dir


class VeriSorgu:
    """Bulgular, çekimler, envanter ve inceleme görüntüleri: okuma işleri. State bunu miras alır; kök, kilitler ve durum alanları oradadır."""
    # -- sorgular
    # Not hangi bulgu satırına ait: hızlı işaret düğmeleri metne satırın adıyla başlar ("S1 · Klemens #5 yanı (128 °C, …", "Kontaktör #3 (…",
    # eleman listesinden "#3 Kontaktör: …")
    NOT_SATIR = ("n.sha=o.sha AND n.durum='açık' AND (instr(n.metin, CASE WHEN o.tur='_nokta' THEN o.eleman ELSE o.eleman||' #'||o.no END || ' (')=1 "
                 "OR (o.no IS NOT NULL AND instr(n.metin, '#'||o.no||' '||o.eleman||':')=1) "
                 "OR (n.etiket LIKE 'Eksik eleman%' AND o.aciklama LIKE '%eleman elle eklendi%' AND instr(n.metin, 'tür: '||o.eleman||' (')>0))")

    @staticmethod
    def _yer_kosulu(a):
        """Grup / alan / trafo süzgeci: Bulgu listesi ve Çekimler ortak kullanır. yerler: çoklu seçim, her biri "grup", "grup>alan" ya da "grup>alan>trafo"."""
        L = [(col, a[k]) for k, col in (('grup', 'd.grup'), ('alan', ALANQ), ('alt', ALTQ)) if a.get(k)]
        k, d = coklu_kosul(a.get('yerler') or '', lambda y: (' AND '.join(f'{c}=?' for c, _ in zip(('d.grup', ALANQ, ALTQ), y.split('>'))), y.split('>')[:3]))
        return ['1=1', *(f'{c}=?' for c, _ in L), k], [x for _, x in L] + d

    def ara(self, a):
        ALAN_KANON.tazele(self.idx.db)   # yeni taranan alan yazımları da eşlensin
        w, v = self._yer_kosulu(a)
        if a.get('eleman'):
            k, d = coklu_kosul(a['eleman'], lambda x: ('o.eleman=?', [x])); w.append(k); v += d
        if a.get('nokta') == '1':
            w.append("o.tur='_nokta'")
        yer = {'eleman': "o.tur!='_nokta'",   # bulgu nerede: elemanın kendisi mi, elemana bağlanan nokta mı, bağlanamayan nokta mı
               'bagli': "o.tur='_nokta' AND (o.eleman LIKE '% içinde' OR o.eleman LIKE '% yanı' OR o.eleman LIKE '% altında' OR o.eleman LIKE '% üstünde')",
               'taninmadi': "o.tur='_nokta' AND o.eleman LIKE '%eleman tanınamadı'",
               'hizasiz': "o.tur='_nokta' AND o.eleman LIKE '%hizalama yok'",
               'pano_disi': PANO_DISI}.get(a.get('yer', ''))
        if yer:
            w.append(f'({yer})')
        if a.get('hiza'):   # bulgunun çekimi; Çekimler'dekiyle aynı koşul
            k, d = coklu_kosul(a['hiza'], self._hiza_kosulu); w.append(f'EXISTS(SELECT 1 FROM analiz a WHERE a.sha=o.sha AND {k})'); v += d
        if a.get('neden'):   # seviyeyi belirleyen ölçüt(ler): gerekçe metninden (fluke_rapor.judge); dört seçenek birbirini dışlar
            v_ = lambda *m: '(' + ' OR '.join(f"instr(o.aciklama,'{x}')>0" for x in m) + ')'  # noqa: E731
            sn, ort, fr_ = v_('°C sınırı'), v_('ortamın +'), v_('benzerlerine göre', 'faz komşularına göre')
            N = {'sinir': sn, 'ortam': f'NOT {sn} AND {ort} AND NOT {fr_}', 'komsu': f'NOT {sn} AND NOT {ort} AND {fr_}', 'ikisi': f'NOT {sn} AND {ort} AND {fr_}'}
            k, d = coklu_kosul(a['neden'], lambda x: (N.get(x, '0'), [])); w.append(f"{k} AND o.sev!='Normal'"); v += d
        if a.get('dtmin'):
            w.append('o.dt>=?'); v.append(float(a['dtmin']))
        if a.get('isaret'):   # elle işaretlenen bulgular: 'var' = herhangi biri, yoksa not kategorisi
            w.append(f"EXISTS(SELECT 1 FROM notlar n WHERE {self.NOT_SATIR}" + ('' if a['isaret'] == 'var' else ' AND n.etiket=?') + ')')
            if a['isaret'] != 'var':
                v.append(a['isaret'])
        else:   # elle pano dışı işaretlenen nokta aramada çıkmaz; Notlar'da ve "Elle işaret" süzgecinde durur
            w.append(f"NOT (o.tur='_nokta' AND {ELLE_DISI})")
        if a.get('sev'):
            k, d = coklu_kosul(a['sev'], lambda x: ('o.sev=?', [x])); w.append(k); v += d
        if a.get('tmin'):
            w.append('o.tmax>=?'); v.append(float(a['tmin']))
        k, d = tarih_kosulu(a); w += k; v += d
        k, d = metin_kosulu(a.get('q'), ('d.pano', 'd.ad', 'o.aciklama', 'd.yol'))
        if k:
            w.append(k); v += d
        sql = (f"SELECT o.*, d.yol, d.grup, {ALANQ} alan, d.pano, d.ad, substr(d.tarih,1,10) tarih, "
               f"(SELECT group_concat(DISTINCT n.etiket) FROM notlar n WHERE {self.NOT_SATIR}) isaret, "
               "(SELECT group_concat(DISTINCT x.yol) FROM tekrar t JOIN dosya x ON x.sha=t.sha WHERE t.ana_sha=o.sha AND t.ana_no=o.no) ayni FROM olcum o "
               f"JOIN dosya d ON d.yol=(SELECT MIN(yol) FROM dosya WHERE sha=o.sha) WHERE NOT {TEKRAR} AND {' AND '.join(w)} "
               f"ORDER BY {SEVQ.replace('sev', 'o.sev')}, o.tmax DESC LIMIT {SATIR_SINIR}")   # envanterdeki toplamlar da eksiksiz listelensin
        R = self.idx.q(sql, v)
        for r in R:
            if a_ := r.pop('ayni'):
                r['aciklama'] += f" · aynı cihaz, {', '.join(sorted({pathlib.PurePosixPath(y).stem for y in a_.split(',')}))} çekiminde de var"
        return self._pano_cekim(R)

    def tam_yok(self, a):
        """Tam taraması olmayan çekim sayısı (seçili yerde): Bulgu listesi ve Çekimler bunları gösteremez, sayfa söyler."""
        ALAN_KANON.tazele(self.idx.db)
        w, v = self._yer_kosulu(a)
        return self.idx.q(f"SELECT COUNT(DISTINCT d.sha) n FROM dosya d WHERE d.sha!='' AND NOT EXISTS(SELECT 1 FROM analiz a WHERE a.sha=d.sha) AND {' AND '.join(w)}", v)[0]

    def envanter(self, metin=''):
        """Bulgular › Eleman envanteri: pano ve eleman türü başına adet. Sayılar Bulgu listesi'ndeki 'Elemanın kendisi' satırlarıdır
        (aynı koşullar), böylece sayıya tıklayınca aynı sayıda satır gelir."""
        ALAN_KANON.tazele(self.idx.db)
        w, v = "o.tur!='_nokta'", []
        k, d = metin_kosulu(metin, ('d.pano', 'd.ad', 'o.aciklama', 'd.yol'))
        if k:
            w += f' AND {k}'; v = d
        r = self.idx.q(f"SELECT d.grup, {ALANQ} alan, {ALTQ} alt, d.pano, o.eleman, o.tur, COUNT(*) n, SUM(o.sev!='Normal') b FROM olcum o "
                       f"JOIN dosya d ON d.yol=(SELECT MIN(yol) FROM dosya WHERE sha=o.sha) WHERE NOT {TEKRAR} AND {w} GROUP BY 1, 2, 3, 4, 5, 6", v)
        a = self.idx.q("SELECT COUNT(*) n, SUM(hiza!='kabul') h FROM analiz WHERE sha IN (SELECT sha FROM dosya)")[0]
        return {'satir': [[x['grup'], x['alan'], x['alt'] or '', x['pano'], x['eleman'], x['n'], x['b']] for x in r], 'tur': {x['eleman']: x['tur'] for x in r}, 'cekim': a['n'], 'hizasiz': a['h'] or 0}

    @staticmethod
    def _uyari_kosulu(u):
        if u.startswith('not:'):
            return "EXISTS(SELECT 1 FROM notlar n WHERE n.sha=a.sha AND n.durum='açık' AND n.etiket=?)", [u[4:]]
        if u == 'pano_disi':   # programın kendi bulduğu: bulgu notunda "pano dışı olabilir" yazar
            return "EXISTS(SELECT 1 FROM olcum o WHERE o.sha=a.sha AND o.sev!='Normal' AND " + PANO_DISI + ")", []
        if u == 'Kimlik':   # rapor üretilirken eklenen not veritabanında yok; eşleşme durumuna bakılır
            return "d.eslesme NOT IN ('', 'Excel eşleşti', 'Uygulamada seçildi')", []
        if u == 'karanlık':   # "Hizalama şüpheli" notunun metninde de "karanlık" geçer; yalnız fotoğrafın kendi notu aranır
            u = 'fotoğraf karanlık'
        return 'a.notlar LIKE ?', [f'%{u}%']

    @staticmethod
    def _hiza_kosulu(h):
        yak, sup = not_basi(YAKLASIK), not_basi('Hizalama şüpheli')   # ikisinin hizası da 'kabul' yazılıdır; 'kabul' seçimi onları getirmez. Notun başı aranır: başka notta geçen söz karışmasın
        kos = {'kabul': f'NOT {yak} AND NOT {sup}', 'yaklasik': yak, 'supheli': f'{sup} AND NOT {yak}'}.get(h)
        if kos:
            return f"(a.hiza='kabul' AND {kos})", []
        return 'a.hiza=?', [h]

    def cekimler(self, a):
        ALAN_KANON.tazele(self.idx.db)
        w, v = self._yer_kosulu(a)
        if a.get('hiza'):
            k, d = coklu_kosul(a['hiza'], self._hiza_kosulu); w.append(k); v += d
        if a.get('not') == '1':
            w.append("EXISTS(SELECT 1 FROM notlar n WHERE n.sha=a.sha AND n.durum='açık')")
        if a.get('uyari'):
            k, d = coklu_kosul(a['uyari'], self._uyari_kosulu); w.append(k); v += d
        tani = {   # çekim bazında eleman tanıma: bulguların elemana bağlanıp bağlanamadığı (olcum: tur='_nokta' ve eleman metni)
            'yok': "(a.eleman=0 OR a.hiza!='kabul')",
            'hepsi': "EXISTS(SELECT 1 FROM olcum o WHERE o.sha=a.sha AND o.sev!='Normal') AND NOT EXISTS(SELECT 1 FROM olcum o WHERE o.sha=a.sha AND o.sev!='Normal' AND o.tur='_nokta' AND " + BAGLANAMADI + ")",
            'karisik': "a.eleman>0 AND EXISTS(SELECT 1 FROM olcum o WHERE o.sha=a.sha AND o.sev!='Normal' AND o.tur='_nokta' AND " + BAGLANAMADI + ") AND EXISTS(SELECT 1 FROM olcum o WHERE o.sha=a.sha AND o.sev!='Normal' AND NOT (o.tur='_nokta' AND " + BAGLANAMADI + "))",
            'hicbiri': "EXISTS(SELECT 1 FROM olcum o WHERE o.sha=a.sha AND o.sev!='Normal') AND NOT EXISTS(SELECT 1 FROM olcum o WHERE o.sha=a.sha AND o.sev!='Normal' AND NOT (o.tur='_nokta' AND " + BAGLANAMADI + "))",
        }.get(a.get('tani', ''))
        if tani:
            w.append(f'({tani})')
        if a.get('sev'):   # çekimin en ağır bulgusu; 'yok' = hiç bulgusu (İzle ve üstü) olmayan
            S = {'Acil': 0, 'Öncelikli': 1, 'İzle': 2}
            k, d = coklu_kosul(a['sev'], lambda x: (f'COALESCE((SELECT MIN({SEVQ}) FROM olcum o WHERE o.sha=a.sha),3)=?', [S.get(x, 3)])); w.append(k); v += d
        k, d = tarih_kosulu(a); w += k; v += d
        k, d = metin_kosulu(a.get('q'), ('d.pano', 'd.ad', 'd.yol'))
        if k:
            w.append(k); v += d
        # öne çıkanlar (ör. sunum örnekleri): ciktilar/_one_cikan.txt, satır başına bir sha; listede en üstte, ★ ile
        try:
            one = [x.strip() for x in (OUT / '_one_cikan.txt').read_text(encoding='utf-8').split() if x.strip()]
        except OSError:
            one = []
        onesql = ('(CASE a.sha ' + ' '.join(f'WHEN ? THEN {len(one) - k}' for k in range(len(one))) + ' ELSE 0 END)') if one else '0'   # dosyadaki sırayla
        v = one + v
        sql = (f"SELECT a.*, {onesql} one, d.yol, d.grup, COALESCE((SELECT kanon FROM alan_esle WHERE ham=d.alan), d.alan) alan, d.pano, d.ad, substr(d.tarih,1,10) tarih, "
               f"(SELECT MIN({SEVQ}) FROM olcum o WHERE o.sha=a.sha) en, "
               f"(SELECT COUNT(*) FROM notlar n WHERE n.sha=a.sha AND n.durum='açık') notsay, {self._uyari_kosulu('pano_disi')[0]} disi "
               f"FROM analiz a JOIN dosya d ON d.yol=(SELECT MIN(yol) FROM dosya WHERE sha=a.sha) WHERE {' AND '.join(w)} "
               f"ORDER BY one DESC, notsay DESC, en, d.yol LIMIT {SATIR_SINIR}")
        R = self.idx.q(sql, v)
        for r in R:
            if r['notlar']:
                r['notlar'] = ' | '.join(rapor_index.bozuk_yenile(r['notlar'].split(' | ')))
        return self._pano_cekim(R)

    def _pano_cekim(self, R):
        """Satıra panosunun bütün çekim sayısını ekler (pn): panoya göre gruplanınca gösterilir."""
        S = {(x['grup'], x['pano']): x['n'] for x in self.idx.q('SELECT grup, pano, COUNT(DISTINCT sha) n FROM dosya GROUP BY grup, pano')} if R else {}
        for r in R:
            r['pn'] = S.get((r['grup'], r['pano']), 0)
        return R

    def ozet(self):
        ALAN_KANON.tazele(self.idx.db)   # yeni taranan alan yazımları da eşlensin
        """Durum sayfasının üst şeridi: önem derecelerine göre bulgu/çekim/pano sayıları, en sıcak Acil'ler, fabrika dağılımı."""
        J = "JOIN dosya d ON d.yol=(SELECT MIN(yol) FROM dosya WHERE sha=o.sha)"
        say = {r['sev']: r for r in self.idx.q(
            f"SELECT o.sev, COUNT(*) bulgu, COUNT(DISTINCT o.sha) cekim, COUNT(DISTINCT d.grup||'|'||d.pano) pano FROM olcum o {J} "
            f"WHERE o.sev!='Normal' AND NOT {TEKRAR} GROUP BY o.sev")}
        fab = self.idx.q(f"SELECT d.grup, SUM(o.sev='Acil') acil, SUM(o.sev='Öncelikli') oncelikli, SUM(o.sev='İzle') izle FROM olcum o {J} "
                         f"WHERE o.sev!='Normal' AND NOT {TEKRAR} GROUP BY d.grup ORDER BY d.grup")
        # en sıcak Acil'ler: çekim başına bir satır (en sıcak bulgusu)
        top = self.idx.q(f"SELECT o.sha, MAX(o.tmax) tmax, o.eleman, o.aciklama, d.grup, d.pano, d.ad, d.yol, "
                         f"(SELECT COUNT(*) FROM olcum x WHERE x.sha=o.sha AND x.sev='Acil' AND NOT {TEKRAR.replace('o.', 'x.')}) n FROM olcum o {J} "
                         f"WHERE o.sev='Acil' AND NOT {TEKRAR} AND NOT {PANO_DISI} GROUP BY o.sha ORDER BY tmax DESC LIMIT 5")   # pano dışı olabilecekler kartta ayrıca sayılır
        for sv, x in say.items():
            x['disi'] = self.idx.q(f"SELECT COUNT(*) n FROM olcum o {J} WHERE o.sev=? AND {PANO_DISI}", (sv,))[0]['n']
        # grup → alan (ADP: fabrika) → trafo ağacı: her düğümde Acil / Öncelikli / İzle bulgu sayısı ve pano sayısı
        agac = self.idx.q(f"SELECT d.grup, {ALANQ} alan, {ALTQ} alt, SUM(o.sev='Acil') acil, SUM(o.sev='Öncelikli') oncelikli, "
                          f"SUM(o.sev='İzle') izle, COUNT(DISTINCT d.pano) pano FROM olcum o {J} WHERE o.sev!='Normal' AND NOT {TEKRAR} GROUP BY 1, 2, 3")
        # aynı ağaçta analiz edilmiş bütün panolar (bulgusu olmayanlar dahil): Pano sütunundaki "/ toplam"
        tum = self.idx.q(f"SELECT d.grup, {ALANQ} alan, {ALTQ} alt, COUNT(DISTINCT d.pano) pano FROM analiz o {J} GROUP BY 1, 2, 3")
        return {'say': say, 'fabrika': fab, 'en_sicak': top, 'agac': agac, 'agac_pano': tum,
                'cekim_analiz': self.idx.q("SELECT COUNT(*) n FROM analiz WHERE sha IN (SELECT sha FROM dosya)")[0]['n'],
                'pano_analiz': self.idx.q(f"SELECT COUNT(*) n FROM (SELECT DISTINCT d.grup, d.pano FROM analiz o {J})")[0]['n']}

    def analiz_oku(self, sha):
        """Önbellekteki analiz + elle eklenen elemanlar."""
        import elle
        an = self.idx.load_analysis(sha); L = elle.hepsi().get(sha) if an else None
        return elle_uygula(self.idx, self.root, an, sha, L) if L else an

    def elle_isle(self, sha, metin='', etiket='Eksik eleman'):
        """Elle eklenen eleman kaydedildi ya da kaldırıldı: o çekimin bulguları hemen yeniden yazılır (~0,1 sn; model çalışmaz).
        Döner: kullanıcıya gösterilecek kısa sonuç."""
        import elle
        fr = _fr(); an = self.analiz_oku(sha); L = elle.hepsi().get(sha)
        if not an or an.get('align') == 'atlandi':
            return 'çekim henüz analiz edilmemiş; analiz edilince eklenecek' if L else ''
        import ayni_cihaz
        fr.classify(an); self.idx.put_measurements(sha, fr.measurement_rows(an)); elle.yer_sakla({sha: an}); ayni_cihaz.tazele(self.idx, self.root, [sha])
        with self._elle_kilit:
            s = self._elle_oku(); s.pop(sha, None)
            if L and an.get('_elle'):   # IS2'ye ulaşılamadıysa yazılmaz: arka plan yeniden dener
                s[sha] = elle.anahtar(L)
            rapor_index.yaz_atomik(self._elle_f(), json.dumps(s), 5)
        if not L:
            return ''
        if metin and (h := elle.karar(etiket, metin)):
            k = next((x for x in an['elle_karar'] if elle.ayni_satir(x, h)), None)
            return (f"{k['ad']}: " + (f"bulgu sayılmıyor ({k['neden']})" if k['karar'] == 'kapat' else f"seviyesi {k['sev']}") + '. Yeniden taramada da korunur.') if k else 'Not kaydedildi; güncel analizde bu satır bulunamadığı için seviye değişmedi'
        L = [x for x in L if 'karar' not in x]
        ks = [i for i, d in enumerate(an['dets']) if d.get('elle')]; e = elle.ayikla(metin)
        if metin and e is None:
            return ''   # yalnız not: türü ya da yeri yok
        k = ks[L.index(e)] if e in L and len(ks) == len(L) else ks[-1] if ks else None
        if k is None:
            return 'çekim dosyasına ulaşılamadı; ulaşılınca eklenecek'
        d = an['dets'][k]; ad = f"{d['ad']} #{k + 1} eklendi"
        if 'tmax' not in d:
            return ad + '; bu çekimde fotoğraf termale hizalanamadığı için sıcaklığı okunamadı'
        n = sum(1 for p in an['spots'] if p.get('sev') and k in (p.get('owner'), p.get('near')))
        return f"{ad} · {d['tmax']:.0f} °C · " + (f'{n} sıcak nokta bu elemana bağlandı' if n else 'yakınında eşik üstü sıcak nokta yok')

    _elle_kilit = threading.RLock()
    uret_kilit = threading.Lock()

    def _elle_f(self):
        return OUT / '_elle.json'

    def _elle_oku(self):
        try:
            return json.loads(self._elle_f().read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    def elle_esitle(self):
        """Başka bilgisayarda eklenen / kaldırılan elemanlar: yalnız değişen çekimler işlenir."""
        import elle
        E = {s: elle.anahtar(L) for s, L in elle.hepsi().items()}; son = self._elle_oku()
        for sha in [s for s in set(E) | set(son) if E.get(s) != son.get(s)]:
            self.elle_isle(sha)

    def incele(self, sha):
        fr = _fr()
        an = self.analiz_oku(sha); self._gorsel_hazir(sha)
        if not an:
            return None
        fr.classify(an); fr.foto_notu(an, sha)
        for p in an.get('peaks', []):   # sahipsiz tepe: aynı sütundaki eleman (kablo çıkışı/girişi)
            if p.get('owner') is None and p.get('near') is None and p.get('sira') is None and (h := fr.hat(an, p)):
                p['hat'] = list(h)
        try:   # pano içi (görüntü ortası) parlaklığı: kapı/duvar aydınlık, pano içi karanlık olan çekimlerde de otomatik aydınlatma
            from PIL import Image
            g = Image.open(cache_dir(sha) / 'v.jpg').convert('L'); w, h = g.size
            an['bright_merkez'] = round(sum(g.crop((w // 4, h // 4, 3 * w // 4, 3 * h // 4)).getdata()) / (w * h / 4))
        except Exception:  # noqa: BLE001
            pass
        d = self.idx.q('SELECT * FROM dosya WHERE sha=? ORDER BY yol', (sha,)) or [{**r, 'okuma_notu': 'Bu çekim arşivde artık yok: silinmiş, taşınmış ya da aynı adla üstüne yenisi yazılmış'} for r in self.eski_yeri([sha]).values()]
        self.notort.esitle_bekle(.7, zorla=False)   # başka bilgisayarlarda alınan notlar da görünsün
        return {'an': an, 'dosya': d, 'turler': {k: v for k, v in fr.TR.items() if not k.endswith('_row') and k != 'unknown'}, 'notlar': self.idx.q('SELECT * FROM notlar WHERE sha=? ORDER BY id DESC', (sha,)),
                'raporlar': [r['rapor'] for r in self.idx.q('SELECT DISTINCT rapor FROM rapor_oge WHERE sha=?', (sha,)) if (OUT / r['rapor']).is_dir()],
                'etiketler': ETIKETLER, 'kamera_doymus': fr.kamera_doymus(an, sha)}

    def pano(self, grup, kod):
        """Rapor üretmeden pano görünümü: panonun çekimleri, güncel eşiklerle bulgular (analiz önbellekten)."""
        info = next((p for p in self.status if p['grup'] == grup and p['kod'] == kod), None) \
            or next((p for p in self.status if p['grup'] == grup and tp.token(p['kod']) == tp.token(kod)), None)
        if not info:
            return None
        fr = _fr(); shots, seen = [], set()
        for yol in self.kaynak.get((grup, info['kod']), []):
            d = self.idx.q('SELECT * FROM dosya WHERE yol=?', (yol,))
            sha = d[0]['sha'] if d else None
            if sha and sha in seen:
                continue
            seen.add(sha)
            an = self.analiz_oku(sha) if sha else None
            rec = {'yol': yol, 'dosya': pathlib.Path(yol).name, 'sha': sha, 'tarih': (d[0]['tarih'] or '')[:16] if d else '', 'analiz': bool(an), 'ad': d[0]['ad'] if d else ''}
            if an:
                self._gorsel_hazir(sha)
                fr.classify(an); fr.foto_notu(an, sha)
                rec.update(align=an['align'], yaklasik=bool(an.get('hiza_yaklasik')), amb=an['amb'], tmax=an['tmax'], findings=an['findings'],
                           notes=an['notes'], satirlar=fr.satir_topla(an, an['findings']), elle_karar=an.get('elle_karar') or [],
                           spots=[{'x': p['x'], 'y': p['y']} for p in an.get('spots', [])], dets=[{k: d[k] for k in ('ir', 'xyxy', 'ad', 'tmax', 'yaklasik') if d.get(k) is not None} for d in an['dets']],
                           W=an['W'], H=an['H'], affine=an.get('affine'), ekran_konum=bool(an.get('ekran_konum')), suspect=bool(an['suspect']), notlar=self.idx.q('SELECT * FROM notlar WHERE sha=? ORDER BY id DESC', (sha,)), ekran=fr.ekran_mi(an, sha))
                rec['notes'] = fr.ekran_notu(an, rec['notes'], rec['ekran'])
            shots.append(rec)
        shots.sort(key=lambda r: (r['dosya'], r['yol']))   # çekim numarası sabit kalsın: işaret konunca ya da eşik değişince sıra oynamaz; seviye şeritteki renkten görünür
        return {'pano': info, 'cekimler': shots, 'aksiyon': fr.AKSIYON}

    def analiz_tek(self, yol):
        """Tek çekimi rapor üretmeden analiz et (önbelleğe yazar). Döner: sha ya da hata metni."""
        yol = str(yol)
        if not any(yol in v for v in self.kaynak.values()):
            raise ValueError('bilinmeyen çekim')
        r = subprocess.run([PY, '-X', 'utf8', str(ROOT / 'fluke_rapor.py'), yol, '--kok', str(self.root), '--yalniz-analiz', '--isci', '1', '--cihaz', cihaz_sec('oto'), *sira_secenegi()],
                           cwd=self.root, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=300, env=self.alt_env(),
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        sat = next((l for l in r.stdout.splitlines() if l.startswith('ANALIZ ')), '')
        sha = sat.split()[1] if len(sat.split()) > 1 else None
        if not sha:
            raise ValueError('analiz başarısız: ' + (r.stdout + r.stderr).strip().splitlines()[-1][:200] if (r.stdout + r.stderr).strip() else 'analiz başarısız')
        return sha

    def rimg_imza(self, sha, t):
        """Görselin bağlı olduğu her şey: analiz, eşikler, sınıflama/çizim kodu, elle işaretler."""
        import hashlib
        import elle
        try:
            z = os.stat(cache_dir(sha) / 'analiz.json').st_mtime_ns
        except OSError:
            return None
        return '"' + hashlib.sha1(b'|'.join((f'{sha}|{t}|{z}|{elle.anahtar(elle.hepsi().get(sha) or [])}'.encode(), rapor_index.esik_baytlari(), rapor_index.SURUM_IMZASI))).hexdigest() + '"'

    def rimg(self, sha, t):
        """Rapor görseli (sade, güncel eşiklerle)."""
        fr = _fr(); an = self.analiz_oku(sha)
        if not an:
            return None
        self._gorsel_hazir(sha); fr.classify(an); v, th, _ = fr.draw_images(an, sha)
        b = io.BytesIO(); (v if t == 'v' else th).save(b, 'JPEG', quality=80); return b.getvalue()

    def tgrid(self, sha):
        """Çekimin sıcaklık matrisi (sensör çözünürlüğü, °C×10, int16, base64): canlı °C okuma ve palet için. Bellekte önbelleklenir."""
        if sha in self._tg:
            return self._tg[sha]
        d = cekim_yolu(self.idx, self.root, sha)
        if not d:
            return None
        import base64
        import numpy as np
        T, _ = _fr().is2_temp.temperature(str(d))
        h, w = T.shape[0] // 2 * 2, T.shape[1] // 2 * 2
        T = T[:h, :w].reshape(h // 2, 2, w // 2, 2).mean((1, 3))
        q = np.clip(np.round(T * 10), -32768, 32767).astype('<i2')
        r = {'w': int(q.shape[1]), 'h': int(q.shape[0]), 'lo': float(np.percentile(T, 1)), 'hi': float(T.max()),
             'd': base64.b64encode(q.tobytes()).decode()}
        if len(self._tg) > 40:
            self._tg.pop(next(iter(self._tg)))
        self._tg[sha] = r
        return r

    def eski_yeri(self, shalar):
        """Arşivde artık olmayan çekimlerin son bilinen kaydı {sha: satır}: notlarının hangi panoya ait olduğu kaybolmasın."""
        return {s: r[0] for s in shalar if (r := self.idx.q('SELECT * FROM dosya_diger WHERE sha=? ORDER BY mtime DESC, yol LIMIT 1', (s,)))}

    def not_liste(self):
        N = self.idx.q(f"SELECT n.*, d.pano, d.yol, d.grup, {ALANQ} alan, {ALTQ} alt FROM notlar n LEFT JOIN dosya d ON d.yol=(SELECT MIN(yol) FROM dosya WHERE sha=n.sha) ORDER BY n.id DESC")
        E = self.eski_yeri({n['sha'] for n in N if not n['yol']})
        for n in N:
            if e := E.get(n['sha']):
                n.update({k: e[k] for k in ('pano', 'yol', 'grup', 'alan')}, yok=1)
        return N

    def _gorsel_hazir(self, sha):
        """Önbellek bakımı görüntüleri silmiş olabilir (yalnız JSON kalır): eksikse IS2'den (modelsiz, ~0,5 s) yeniden çıkarır."""
        if not sha or all((cache_dir(sha) / f'{t}.jpg').exists() for t in 'vkt'):
            return
        with self._tl:
            kl = self._gorsel_kl.setdefault(sha, threading.Lock())
        with kl, self._gorsel_sira:   # sayfa aynı çekimin iki görselini birlikte ister: ikinci istek yarım dosya okumasın; en çok 4 çekim birden
            try:
                yol = None if all((cache_dir(sha) / f'{t}.jpg').exists() for t in 'vkt') else \
                    cekim_yolu(self.idx, self.root, sha)
                if yol:
                    _fr().gorsel_tamamla(sha, yol)
            except Exception as ex:  # noqa: BLE001
                yavas_kaydet(f'GÖRSEL çıkarılamadı {sha[:12]}: {type(ex).__name__}: {ex}')

    def cimg(self, sha, t, ayd=False):
        """Önbellekteki temel görseller (v: fotoğraf, t: termal, k: kamera ekranı); ayd=True: karanlık fotoğraf yalnız gösterim
        için aydınlatılır (CLAHE + gamma). Model tespiti her zaman ham fotoğrafta yapılır."""
        f = cache_dir(sha) / f'{t}.jpg'
        if t in ('v', 't', 'k'):
            self._gorsel_hazir(sha)
        if t not in ('v', 't', 'k') or not f.exists():
            return None
        if not ayd or t != 'v':
            return f.read_bytes()
        import cv2
        import numpy as np
        im = cv2.imdecode(np.fromfile(str(f), np.uint8), cv2.IMREAD_COLOR)
        lab = cv2.cvtColor(im, cv2.COLOR_BGR2LAB)
        lab[..., 0] = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(lab[..., 0])
        im = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
        im = cv2.LUT(im, np.array([255 * (i / 255) ** 0.75 for i in range(256)], np.uint8))
        return cv2.imencode('.jpg', im, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()

    def dimg(self, sha, t):
        fr = _fr(); self._gorsel_hazir(sha)
        an = self.analiz_oku(sha); d = self.idx.q('SELECT yol FROM dosya WHERE sha=? LIMIT 1', (sha,))
        if not an:
            return None
        fr.classify(an)
        ims = fr.debug_images(an, sha, (self.root / d[0]['yol']) if d and t == 'o' else None)
        im = ims.get(t)
        if im is None:
            return None
        b = io.BytesIO(); im.save(b, 'JPEG', quality=85); return b.getvalue()
