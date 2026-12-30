"""Bilgisayarlar arasında paylaşılan notlar."""
import datetime
import json
import rapor_index
import re
import threading
import time
import toplu_rapor
from arayuz_ortak import yavas_kaydet

ZAMAN = '%Y-%m-%d %H:%M:%S.%f'


def _oku_zaman(z):   # kesirli (1.13.4+), saniyeli ya da dakikalı yazı → datetime; okunamazsa None
    for b in (ZAMAN, ZAMAN[:-3], ZAMAN[:-6]):
        try:
            return datetime.datetime.strptime(z or '', b)
        except ValueError:
            pass
    return None


def _kaydir(z, fark, onceki=''):
    """Yerel saatle yazılmış zamanı ortak klasörün saatine çevirir; bilinen son olaydan (onceki) mutlaka sonra olur."""
    t = _oku_zaman(z)
    if t is None:
        return z
    y = (t + datetime.timedelta(seconds=fark)).strftime(ZAMAN)[:-3]; o = _oku_zaman(onceki)
    return y if not o or y > onceki else (o + datetime.timedelta(milliseconds=1)).strftime(ZAMAN)[:-3]


# ---- Notlar ortak klasörde de tutulur (1.5.0): <rapor kökü>/_sistem/notlar/<bilgisayar>.jsonl
# Her bilgisayar yalnız kendi dosyasına ekler (iki bilgisayar aynı dosyaya yazmaz); okurken hepsi birleştirilir.
# Satır: {"tip":"not","uid",...} ya da {"tip":"durum","uid","durum"}. Yerel veritabanı önbellektir; ağ yoksa not yerelde
# kalır (paylasildi=0) ve ortak klasöre ulaşılınca gönderilir.
class NotOrtak:
    def __init__(self, st):
        self.st = st; self.kilit = threading.Lock(); self.okunan = {}; self.olay = {}; self.son = 0.0; self.son_dizin = None
        import uuid
        db = st.idx.db; var = {r['name'] for r in st.idx.q('PRAGMA table_info(notlar)')}
        for ad, tur in (('uid', 'TEXT'), ('pc', 'TEXT'), ('paylasildi', 'INTEGER DEFAULT 0'), ('durum_bekler', 'TEXT')):   # durum_bekler: gönderilememiş durum değişikliğinin zamanı
            if ad not in var:
                db.execute(f'ALTER TABLE notlar ADD COLUMN {ad} {tur}')
        eksik = st.idx.q('SELECT id FROM notlar WHERE uid IS NULL')
        if eksik:
            with db.islem():
                db.executemany('UPDATE notlar SET uid=?, pc=? WHERE id=? AND uid IS NULL', [(uuid.uuid4().hex[:16], self.pc(), r['id']) for r in eksik])

    @staticmethod
    def pc():
        return rapor_index.pc_adi()

    def dizin(self):
        return self.st.cikti_kok() / '_sistem' / 'notlar'

    def dosya(self):
        return self.dizin() / (re.sub(r'[^\w.-]', '_', self.pc()) + '.jsonl')

    @staticmethod
    def _satirlar(f):
        """Not dosyasının geçerli satırları."""
        for sat in f.read_text(encoding='utf-8', errors='replace').split('\n'):   # splitlines olmaz: nottaki U+2028 / U+0085 satırı bölüyordu
            try:
                x = json.loads(sat)
            except ValueError:
                continue
            if isinstance(x, dict) and x.get('uid'):
                yield x

    def _klasor_degisti(self):
        """Rapor klasörü değiştirilip eskisine dönülünce arada eklenen notlar ve verilen kararlar da yazılsın; yalnız o klasörde olmayanlar."""
        d = self.dizin(); once, self.son_dizin = self.son_dizin, d
        if once in (None, d):
            return
        if not d.parent.parent.is_dir():
            self.son_dizin = once; return
        var, son = set(), {}
        for f in d.glob('*.jsonl') if d.is_dir() else ():
            for x in self._satirlar(f):
                if x.get('tip') == 'not':
                    var.add(x['uid'])
                elif x.get('tip') == 'durum':
                    son[x['uid']] = max(son.get(x['uid'], ('', '')), (str(x.get('zaman') or ''), str(x.get('durum') or 'çözüldü')))
        db = self.st.idx.db; biz = {r['uid'] for r in self.st.idx.q('SELECT uid FROM notlar WHERE pc=? AND uid IS NOT NULL', (self.pc(),))}
        with db.islem():
            db.executemany('UPDATE notlar SET paylasildi=0 WHERE uid=?', [(u,) for u in biz - var])
            db.executemany('UPDATE notlar SET durum_bekler=? WHERE uid=? AND durum=? AND durum_bekler IS NULL',
                           [(z, u, dd) for u, (z, dd) in self.olay.items() if u in biz | var and z > (s := son.get(u, ('', 'açık')))[0] and dd != s[1]])

    def _ekle_satir(self, satirlar):
        if not self.st.cikti_kok().parent.is_dir():   # arşiv / rapor kökü yok (seçilmemiş ya da ağ kopuk): yerelde kalsın
            raise OSError('rapor klasörüne ulaşılamıyor')
        d = self.dizin(); d.mkdir(parents=True, exist_ok=True)
        f = self.dosya()
        with open(f, 'ab+') as h:   # yarım kalmış son satır varsa (yazarken ağ koptu) yeni not ona yapışmasın
            h.seek(0, 2); bas = b''
            if h.tell():
                h.seek(-1, 2); bas = b'' if h.read(1) == b'\n' else b'\n'
            h.write(bas + ''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in satirlar).encode('utf-8'))

    def ekle(self, sha, etiket, metin):
        import uuid
        uid = uuid.uuid4().hex[:16]; db = self.st.idx.db
        with db.islem():
            db.execute('INSERT INTO notlar(sha, etiket, metin, olusma, uid, pc, paylasildi) VALUES(?,?,?,?,?,?,0)',
                       (sha, etiket, metin, time.strftime('%Y-%m-%d %H:%M'), uid, self.pc()))
        self.esitle_bekle(.5)   # ortak klasör hızlıysa hemen; yavaşsa arkada sürer, kayıt beklemez
        return uid

    def durum(self, nid, durum):
        """nid: not numarası ya da numaralar (toplu geri alma)."""
        db = self.st.idx.db; z = datetime.datetime.now().strftime(ZAMAN)[:-3]   # kesirli: aynı saniyedeki iki değişiklik karışmasın
        with db.islem():
            db.executemany('UPDATE notlar SET durum=?, durum_bekler=? WHERE id=?', [(durum, z, n) for n in (nid if isinstance(nid, list) else [nid])])
        self.esitle_bekle(.5)

    def surekli(self, ara=60):
        """Program açıkken arka planda: bekleyen not varsa dakikada bir gönderir, yoksa 5 dakikada bir diğer bilgisayarların
        notlarını alır. Ağ koptuysa ya da yavaşsa kullanıcının hiçbir şey yapması gerekmez."""
        tur = 0
        while True:
            time.sleep(ara); tur += 1
            try:
                bekler = self.st.idx.q('SELECT 1 FROM notlar WHERE paylasildi=0 OR durum_bekler IS NOT NULL LIMIT 1')
                if bekler or tur % 5 == 0:
                    self.esitle(True)
                if tur % 5 == 0:
                    self.st.ortak_tur()
                self.st.elle_esitle()   # başka bilgisayarda eklenen elemanlar burada da işlensin (değişiklik yoksa hiçbir şey yapmaz)
            except Exception as ex:  # noqa: BLE001
                yavas_kaydet(f'NOT arka plan eşitleme hatası: {type(ex).__name__}: {ex}')

    def esitle_bekle(self, sn, zorla=True):
        """Eşitlemeyi arka planda başlatır, en çok sn saniye bekler: yavaş ya da kopuk ağ sayfayı ve kaydı bekletmesin."""
        t = threading.Thread(target=self.esitle, args=(zorla,), daemon=True); t.start(); t.join(sn)

    def esitle(self, zorla=False):
        """Gönderilmemiş yerel notları ve durum değişikliklerini ortak dosyaya yazar, diğer bilgisayarlarınkini yerel veritabanına
        alır. En çok 20 sn'de bir ağa bakar (zorla: hemen). Ağ yoksa yerelde bekler, sonraki eşitlemede yeniden denenir."""
        if not zorla and time.time() - self.son < 20:
            return
        if not self.kilit.acquire(timeout=30 if zorla else 0):
            return
        try:
            self.son = time.time(); db = self.st.idx.db
            if self.st.cikti_kok().parent.is_dir() and not self.dosya().exists():   # rapor klasörü değişti: bu bilgisayarın notları yenisine de yazılsın
                if self.st.idx.q('SELECT 1 FROM notlar WHERE paylasildi=1 AND pc=? LIMIT 1', (self.pc(),)):
                    with db.islem():
                        db.execute('UPDATE notlar SET paylasildi=0 WHERE pc=?', (self.pc(),))
            self._klasor_degisti()
            gon = self.st.idx.q('SELECT id, uid, sha, etiket, metin, olusma, pc, durum, durum_bekler, paylasildi FROM notlar '
                             'WHERE uid IS NOT NULL AND (paylasildi=0 OR durum_bekler IS NOT NULL)')
            if gon:
                # saat ortak klasörünkü: saati ileri olan bilgisayarın eski kararı, ötekinin sonraki kararını ezmesin (28.12.2026)
                self.dizin().mkdir(parents=True, exist_ok=True) if self.st.cikti_kok().parent.is_dir() else None
                fark = toplu_rapor.simdi(self.dizin()) - time.time(); fark = fark if abs(fark) > 5 else 0.0
                duzelen = []
                if abs(fark) >= 30:
                    for r in gon:
                        if not r['paylasildi'] and r['pc'] == self.pc() and _oku_zaman(r['olusma']):
                            r['olusma'] = _kaydir(r['olusma'], fark)[:16]; duzelen.append((r['olusma'], r['id']))
                L = [{'tip': 'not', **{k: r[k] for k in ('uid', 'sha', 'etiket', 'metin', 'olusma', 'pc')}} for r in gon if not r['paylasildi']]
                L += [{'tip': 'durum', 'uid': r['uid'], 'durum': r['durum'], 'zaman': _kaydir(r['durum_bekler'], fark, self.olay.get(r['uid'], ('',))[0]) if r['durum_bekler'] else r['olusma'], 'pc': self.pc()}
                      for r in gon if r['durum_bekler'] or (r['durum'] or 'açık') != 'açık']
                self._ekle_satir(L)
                with db.islem():
                    db.executemany('UPDATE notlar SET olusma=? WHERE id=?', duzelen)
                    db.executemany('UPDATE notlar SET paylasildi=1 WHERE id=?', [(r['id'],) for r in gon])
                    db.executemany('UPDATE notlar SET durum_bekler=NULL WHERE id=? AND durum_bekler=?', [(r['id'], r['durum_bekler']) for r in gon if r['durum_bekler']])
            d = self.dizin()
            if not d.is_dir():
                return
            yeni = {}; okundu = {}
            for f in sorted(d.glob('*.jsonl')):
                try:
                    st_ = f.stat(); imza = (st_.st_size, st_.st_mtime)
                    if self.okunan.get(str(f)) == imza:
                        continue
                    satirlar = list(self._satirlar(f))
                except OSError:
                    continue
                for x in satirlar:
                    if x.get('tip') == 'not' and x.get('sha'):
                        yeni[x['uid']] = x
                    elif x.get('tip') == 'durum':   # durum, notun kendisinden önce okunmuş olabilir: bellekte tutulur
                        o = (str(x.get('zaman') or ''), str(x.get('durum') or 'çözüldü'))
                        self.olay[x['uid']] = max(o, self.olay.get(x['uid'], o), key=lambda t: t[0])
                okundu[str(f)] = imza
            if not okundu:
                return
            yerel = {r['uid']: r for r in self.st.idx.q('SELECT uid, durum, durum_bekler FROM notlar WHERE uid IS NOT NULL')}
            with db.islem():
                db.executemany('INSERT INTO notlar(sha, etiket, metin, olusma, uid, pc, paylasildi) VALUES(?,?,?,?,?,?,1)',
                               [(x['sha'], x.get('etiket') or 'Diğer', x.get('metin') or '', x.get('olusma') or '', u, x.get('pc') or '') for u, x in yeni.items() if u not in yerel])
                db.executemany('UPDATE notlar SET durum=? WHERE uid=? AND durum_bekler IS NULL', [(dd, u) for u, (_, dd) in self.olay.items()])
            self.okunan.update(okundu)
        except OSError:   # ağ yok / klasöre yazılamıyor: yerelde bekler
            pass
        except Exception as ex:  # noqa: BLE001
            yavas_kaydet(f'{time.strftime("%Y-%m-%d %H:%M:%S")} NOT eşitleme hatası: {type(ex).__name__}: {ex}')
        finally:
            self.kilit.release()
