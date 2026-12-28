"""Eşik tablosu: denetim, eşitleme ve özel tablolar."""
import json
import subprocess
import threading
import time

import ortak_esik
import rapor_index
from arayuz_ortak import PY, ROOT, _fr, ayar_oku, ayar_yaz, olcum_tazele, yavas_kaydet
from rapor_index import OUT

VARSAYILAN = 'Program varsayılanı'
ONCEKI = 'Eşitlemeden önceki'   # ortaktaki değerler alınırken bu bilgisayarınkiler bu adla saklanır


def esik_dogrula(body):
    """Eşikler sayfasından gelen tabloyu denetler: (değerler, hata). Boş/geçersiz kutu 0 olarak kaydediliyordu (20.12.2026)."""
    import math
    try:
        V = rapor_index.esik_degerleri(body)
    except (KeyError, TypeError, AttributeError):
        return None, 'Eşik tablosu eksik geldi; sayfayı yenileyip yeniden deneyin.'
    tr = _fr().ESIK_AD

    def kontrol(ad, ucl):
        if len(ucl) != 3 or not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and 0 < x < 1000 for x in ucl):
            return f'{ad}: üç sınırın hepsi 0 ile 1000 °C arasında bir sayı olmalı (boş bırakılamaz).'
        if not ucl[0] < ucl[1] < ucl[2]:
            return f'{ad}: sınırlar İzle < Öncelikli < Acil sırasında artmalı.'
    for k, v in V['siniflar'].items():
        h = kontrol('Genel' if k == '_genel' else tr.get(k, k), v['mutlak'])
        if h:
            return None, h
    for g, ad in (('ortam', 'Ortam farkı'), ('benzer', 'Benzer/faz farkı')):
        h = kontrol(ad, [V[g][k] for k in rapor_index.ESIK_SEVIYE])
        if h:
            return None, h
    if set(V['siniflar']) != set(rapor_index.esik_degerleri(rapor_index.esik_yukle())['siniflar']):
        return None, 'Eleman türleri değişmiş; sayfayı yenileyip yeniden deneyin.'
    return V, None


class EsikIslemleri:
    """Eşikler sayfasının işleri. State bunu miras alır.
    Bir bilgisayar ya ortak klasörle eşittir ya da bilerek kendi eşiğini kullanır (ayar: esik_kendi). Kendi eşiğini kullanırken
    ortak klasöre eşik yazmaz; arşiv raporları ise ortaktır, onun eşikleriyle yazılır."""
    _esik_kilit = threading.RLock()

    def esik_durum(self):
        """{'durum': esit | farkli | yok (henüz paylaşılmamış) | ulasilamadi, 'kendi', 'fark', …}"""
        kendi = bool(ayar_oku().get('esik_kendi'))
        try:
            return {**ortak_esik.durum(self._sis(), paylas=not kendi), 'kendi': kendi}
        except (OSError, ValueError) as ex:
            return {'durum': 'ulasilamadi', 'fark': [], 'sorun': str(ex), 'kendi': kendi}

    def esik_kendi(self):
        ayar_yaz(esik_kendi=True)
        return {'mesaj': 'Bu bilgisayar kendi eşikleriyle çalışacak. İstediğiniz an Eşikler sayfasından eşitleyebilirsiniz.'}

    def _esik_uygula(self, yeni):
        """Değerleri bu bilgisayara kaydeder, raporları (IS2 okumadan) ve bulgu tablosunu yeniler. Döner: kullanıcıya mesaj."""
        if yeni == ortak_esik.yerel() and rapor_index.esik_saglam():   # dosya bozuksa varsayılan okunur: aynı görünse de yeniden yazılır
            return 'Bu bilgisayardaki değerler değişmedi; raporlar yeniden üretilmedi.'
        if yeni == self._esik_varsayilan():
            rapor_index.ESIK_KULLANICI.unlink(missing_ok=True)
        else:
            rapor_index.yaz_atomik(rapor_index.ESIK_KULLANICI, json.dumps(yeni, ensure_ascii=False, indent=1), 5, kalici=True)
        n = kalan = kayittan = 0
        for r in self.idx.q('SELECT ad FROM rapor'):
            if (OUT / r['ad'] / 'rapor.json').exists():
                p = subprocess.run([PY, '-X', 'utf8', str(ROOT / 'fluke_rapor.py'), '--yeniden', str(OUT / r['ad'])], cwd=ROOT, capture_output=True)
                if p.returncode:
                    kalan += 1; yavas_kaydet(f"EŞİK rapor yenilenemedi {r['ad']}: " + p.stderr.decode('utf-8', 'replace').strip()[-300:])
                else:
                    n += 1; kayittan += rapor_index.KAYITTAN.encode() in p.stdout
                    if ayar_oku().get('tek_cikti') and (self.tek_kok() / r['ad']).is_dir():   # seçilen klasördeki kopya eski eşikle kalmasın
                        j = {'rapor': r['ad']}; self.teslim(j)
                        if j.get('teslim_hata'):
                            yavas_kaydet(f"EŞİK rapor kopyalanamadı {r['ad']}: {j['teslim_hata']}")
        olcum_tazele(zorla=True)   # Özet/Bulgular sayıları da yeni eşiklerle (yalnız raporlardaki çekimler değil)
        self.refresh()
        return (f'Kaydedildi; {n} rapor yeni eşiklerle yeniden üretildi (PDF/Excel/HTML, IS2 okunmadan).'
                + (f' {kayittan} raporun klasörü değişmiş ya da arşive ulaşılamıyor: bunlar içindeki çekimlerle yenilendi; son hâli için Rapor üret ile yeniden üretin.' if kayittan else '')
                + (f' {kalan} rapor yenilenemedi, eski eşiklerle duruyor. Program yeni güncellendiyse ya da PDF/Excel dosyası açıksa böyle olur: dosyayı kapatıp Raporlar sayfasından yeniden üretin.' if kalan else ''))

    @staticmethod
    def _esik_varsayilan():
        return rapor_index.esik_degerleri(json.loads(rapor_index.ESIK_VARSAYILAN.read_text(encoding='utf-8')))

    def esik_kaydet(self, body):
        """Eşikler sayfasındaki Kaydet. _kendi: yalnız bu bilgisayara; _ortak: kullanıcının gördüğü ortak değerlerin imzası."""
        yeni, hata = esik_dogrula(body)
        if hata:
            return {'hata': hata}
        with self._esik_kilit:
            if body.get('_kendi'):
                ayar_yaz(esik_kendi=True)
                return {'mesaj': self._esik_uygula(yeni) + ' Yalnız bu bilgisayarda geçerli; ortak klasöre yazılmadı.'}
            eski = ortak_esik.yerel(); sis = self._sis(); o = None; ulasilamadi = False
            try:   # öteki bilgisayarın değişikliği görülmeden üstüne yazılmasın
                o = ortak_esik.oku(sis)
                if o and ortak_esik.farklar(eski, o['degerler']) and body.get('_ortak') != ortak_esik.imza(o['degerler']):
                    return {'hata': 'Ortak klasördeki eşikler bu bilgisayardakinden farklı. Önce eşitleyin ya da yalnız bu bilgisayara kaydedin.', 'ortak_farkli': True}
            except (OSError, ValueError) as ex:
                ulasilamadi = isinstance(ex, OSError); yavas_kaydet(f'EŞİK ortak kayıt okunamadı: {ex}')
            ayar_yaz(esik_kendi=False); ek = ''
            if not (o and o['degerler'] == yeni or not o and yeni == eski):
                try:   # raporlardan önce: yenileme uzun sürerse arada başka bilgisayarın kaydettiği değer ezilmesin
                    if ulasilamadi:   # ortaktaki değişiklik görülmeden üstüne yazılmaz
                        raise OSError('ortak kayıt okunamamıştı')
                    ortak_esik.yaz(sis, yeni)
                except OSError as ex:
                    yavas_kaydet(f'EŞİK paylaşılamadı: {ex}')
                    ek = ' Ortak klasöre yazılamadı: öteki bilgisayarlar bu değişikliği görmez. Bağlantı gelince program ikisini karşılaştırıp size sorar.'
            return {'mesaj': self._esik_uygula(yeni) + ek}

    def esik_esitle(self, yon, imza):
        """Tek tıkla eşitle. al: ortaktakiler bu bilgisayara; gonder: bu bilgisayarınkiler ortağa. imza: ekranda görülen ortak değerler."""
        with self._esik_kilit:
            Y = ortak_esik.yerel(); sis = self._sis()
            try:
                o = ortak_esik.oku(sis)
                if yon == 'gonder':
                    if o and ortak_esik.imza(o['degerler']) != imza:
                        return {'hata': 'Ortaktaki eşikler bu sırada değişti. Sayfa yenilendi; farklara yeniden bakın.'}
                    ortak_esik.yaz(sis, Y); ayar_yaz(esik_kendi=False)
                    return {'mesaj': 'Bu bilgisayarın eşikleri ortak klasöre yazıldı. Öteki bilgisayarlar farkı görüp kendileri karar verir.'}
            except (OSError, ValueError) as ex:
                return {'hata': f'Eşitlenemedi: {ex}'}
            if yon != 'al' or not o:
                return {'hata': 'Ortak klasörde kayıtlı eşik yok.'}
            if ortak_esik.imza(o['degerler']) != imza:
                return {'hata': 'Ortaktaki eşikler bu sırada değişti. Sayfa yenilendi; farklara yeniden bakın.'}
            yeni, hata = esik_dogrula(ortak_esik.birlestir(Y, o['degerler']))
            if hata:
                return {'hata': 'Ortaktaki tablo kullanılamıyor. ' + hata}
            sakla = yeni != Y
            if sakla:
                T, hata = self._tablolar_oku()
                if hata:
                    return {'hata': hata}
                T[ONCEKI] = {'degerler': Y, 'zaman': time.strftime('%d.%m.%Y %H:%M')}; self._tablolar_yaz(T)
            ayar_yaz(esik_kendi=False)
            return {'mesaj': self._esik_uygula(yeni) + (f' Önceki değerleriniz “{ONCEKI}” adıyla saklandı.' if sakla else '')}

    # ---- adlandırılmış özel tablolar (yalnız bu bilgisayarda)
    @staticmethod
    def _tablolar_oku():
        f = rapor_index.ESIK_TABLOLAR; T = rapor_index.json_oku(f)
        if T is None and f.exists():   # bozuk dosyanın üstüne yazılıp bütün tablolar silinmesin
            return {}, f'Kayıtlı tablolar okunamadı ({f.name} bozuk).'
        return T or {}, ''

    @staticmethod
    def _tablolar_yaz(T):
        rapor_index.yaz_atomik(rapor_index.ESIK_TABLOLAR, json.dumps(T, ensure_ascii=False, indent=1), 5)

    def esik_tablolar(self):
        T, hata = self._tablolar_oku(); Y = ortak_esik.yerel()
        L = [{'ad': VARSAYILAN, 'zaman': '', 'sabit': True, 'fark': len(ortak_esik.farklar(Y, self._esik_varsayilan()))}]
        L += [{'ad': k, 'zaman': v.get('zaman', ''), 'fark': len(ortak_esik.farklar(Y, v['degerler']))} for k, v in sorted(T.items())]
        return {'tablolar': L, 'hata': hata}

    def esik_tablo(self, islem, ad, uzerine=False):
        ad = ' '.join(ad.split())[:60]
        with self._esik_kilit:
            T, hata = self._tablolar_oku()
            if hata:
                return {'hata': hata}
            if islem == 'kaydet':
                if not ad or ad == VARSAYILAN:
                    return {'hata': 'Tabloya başka bir ad verin.'}
                if ad in T and not uzerine:
                    return {'var': True}
                T[ad] = {'degerler': ortak_esik.yerel(), 'zaman': time.strftime('%d.%m.%Y %H:%M')}; self._tablolar_yaz(T)
                return {'mesaj': f'“{ad}” kaydedildi.'}
            if ad != VARSAYILAN and ad not in T:
                return {'hata': 'Bu tablo artık yok; sayfayı yenileyin.'}
            if islem == 'sil':
                if ad == VARSAYILAN:
                    return {'hata': 'Program varsayılanı silinemez.'}
                del T[ad]; self._tablolar_yaz(T)
                return {'mesaj': f'“{ad}” silindi.'}
            if islem != 'uygula':
                return {'hata': 'Bilinmeyen işlem.'}
            yeni = ortak_esik.birlestir(ortak_esik.yerel(), self._esik_varsayilan() if ad == VARSAYILAN else T[ad]['degerler'])
            yeni, hata = esik_dogrula(yeni)
            if hata:
                return {'hata': hata}
            ayar_yaz(esik_kendi=True)   # tablo yalnız bu bilgisayarda uygulanır; ortağa ancak "Ortağa gönder" ile gider
            mesaj = self._esik_uygula(yeni)
            if self.esik_durum()['durum'] == 'esit':
                ayar_yaz(esik_kendi=False)
            return {'mesaj': f'“{ad}” uygulandı. ' + mesaj}
