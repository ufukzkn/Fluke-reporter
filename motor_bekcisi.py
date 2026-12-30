"""Arşiv raporu sürerken rapor motorlarını dakikada bir izler (30.12.2026, Ufuk'un isteği).
Donan motor: günlüğüne satır düşmüyor VE süreç ağacı işlemci de disk de kullanmıyorsa ilerlemiyordur. Bu kesintisiz DONMA_DK
sürerse kapatılır; klasör iş sonunda yeniden denenir. Yavaş ama çalışan motora dokunulmaz.
Bellek: art arda iki ölçümde yetmiyorsa klasörler teker teker işlenir, açılınca eski düzene dönülür."""
import os
import threading
import time

DONMA_DK = 10
ADIM = 60        # sn
CPU_SN, DISK_B = .5, 1e6   # bir adımda bundan azı "boşta" sayılır (açık duran Edge'in kıpırtısı)


def gereken_gb(par, tam=True, isci=1):
    """Bu düzenin gerektirdiği bellek. Tam tarama ölçüldü (30.12.2026: 2 klasör 2,3 GB tepe, 1,5–1,9 GB düşüş); hızlı tarama tahmindir."""
    return .3 + par * .8 if tam else par * .3 + par * isci * .25


def surec_izi(pid):
    """(işlemci sn, okunan + yazılan bayt, bellek GB): süreç ve bütün alt süreçleri. Süreç yoksa None."""
    import psutil
    try:
        p = psutil.Process(pid); L = [p, *p.children(recursive=True)]
    except psutil.Error:
        return None
    c = d = m = 0
    for q in L:
        try:
            t, i = q.cpu_times(), q.io_counters(); c += t.user + t.system; d += i.read_bytes + i.write_bytes; m += q.memory_info().rss
        except psutil.Error:   # bu arada bitti
            pass
    return c, d, m / 1e9


class Bekci:
    def __init__(self, yaz, kapat, par=1, bellek=False, iz=surec_izi, bos=None):
        self.yaz, self.kapat, self.par, self.bellek, self.iz, self.bos = yaz, kapat, par, bellek and par > 1, iz, bos or self._bos
        self.c = threading.Condition(); self.is_ = {}; self.oncelik = None; self.dar = False; self.az = 0; self.bitti = threading.Event(); self.son = None

    @staticmethod
    def _bos():
        import psutil
        return psutil.virtual_memory().available / 1e9

    def basla(self):
        threading.Thread(target=self._don, daemon=True, name='motor bekçisi').start()

    def dur(self):
        self.bitti.set()

    def _don(self):
        while not self.bitti.is_set():
            try:
                self.bak()
            except Exception:  # noqa: BLE001   izleme hatası üretimi durdurmasın
                pass
            self.bitti.wait(ADIM)

    # ---- kanalların çağırdıkları
    def sira(self, durdu, bosalt):
        """Bellek azken sıra bekler; beklerken kanalın boş motoru kapatılır (belleği o tutuyor). Durdurulduysa False."""
        ben = threading.get_ident()
        while not durdu():
            with self.c:
                if self.dar and self.oncelik is None:
                    self.oncelik = ben
                if not self.dar or (self.oncelik == ben and not any(k != ben for k in self.is_)):
                    return True
                bekle = self.oncelik != ben
            if bekle:
                bosalt()
            with self.c:
                self.c.wait(1)
        return False

    def gir(self, p, log, ad):
        with self.c:
            self.is_[threading.get_ident()] = {'p': p, 'log': log, 'ad': ad, 'iz': None, 'dk': 0, 'dondu': False}

    def cik(self):
        """İş bitti; bekçi motoru donduğu için kapattıysa True."""
        with self.c:
            x = self.is_.pop(threading.get_ident(), None); self.c.notify_all(); return bool(x and x['dondu'])

    def birak(self):   # kanal klasörünü bitirdi: sıra ötekine geçebilir
        with self.c:
            if self.oncelik == threading.get_ident():
                self.oncelik = None
            self.c.notify_all()

    # ---- dakikalık bakış
    def bak(self):
        simdi = time.time(); uyudu = self.son is not None and abs(simdi - self.son) > 3 * ADIM; self.son = simdi   # bilgisayar uyuduysa sayım baştan
        with self.c:
            L = list(self.is_.items())
        kendi = 0
        for k, x in L:
            iz = self.iz(x['p'].pid)
            if iz is None:
                continue
            kendi += iz[2]
            try:
                boy = os.path.getsize(x['log'])
            except OSError:
                boy = 0
            o, x['iz'] = x['iz'], (boy, *iz[:2])
            bosta = o is not None and not uyudu and boy == o[0] and iz[0] - o[1] < CPU_SN and iz[1] - o[2] < DISK_B
            x['dk'] = x['dk'] + 1 if bosta else 0
            if x['dk'] >= DONMA_DK:
                with self.c:
                    if self.is_.get(k) is not x:   # tam bu sırada bitti
                        continue
                    x['dondu'] = True
                self.yaz(f"UYARI {x['ad']}: rapor motoru {DONMA_DK} dakikadır hiç ilerlemiyor (işlemci ve disk de boşta); kapatıldı, iş sonunda yeniden denenecek")
                self.kapat(x['p'])
        if self.bellek:
            var, g = self.bos() + kendi, gereken_gb(self.par)
            self.az = self.az + 1 if var < g else 0
            with self.c:
                if not self.dar and self.az >= 2:
                    self.dar = True; self.yaz(f'UYARI bellek az ({var:.1f} GB; {g:.1f} GB gerekiyor): klasörler geçici olarak teker teker işleniyor, bellek açılınca eski düzene dönülür')
                elif self.dar and var >= g + .3:
                    self.dar = False; self.oncelik = None; self.yaz(f'NOT bellek açıldı ({var:.1f} GB): yeniden {self.par} klasör birlikte işleniyor')
                self.c.notify_all()
