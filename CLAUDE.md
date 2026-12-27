# ThermalReporter — proje bağlamı

Kullanıcıyla Türkçe konuş. Kullanıcı elektrik panolarındaki elemanları (kontaktör, sigorta, klemens vb.) çok iyi tanımıyor; görsel yorum ve eleman adlandırmada yardım bekliyor.

## Amaç
4 üretim fabrikası + ADP/Kompanzasyon panolarının Fluke termal kamera çekimlerini (.IS2) toplu raporlamak:
- Görüntülü PDF (başlık → fabrika/bölge/alan/pano künyesi → termal + görünür görüntü → anomaliler)
- Filtrelenebilir Excel
- (Fikir olarak duruyor: tam fonksiyonel HTML; paylaşım açısından ikincil.)
- Hafif ve hızlı olsun. Çıktılar arşivdeki `RAPORLAR/` klasörüne.

## Veri
- Arşiv kökü: şirket PC'sinde `C:\Users\ufuk.ozkan\Downloads\TERMAL KAMERA KONTROLLERİ\2026 KAYITLARI`; kişisel dizüstündeki kopya `C:\Users\ufuk_\Downloads\fluke-report\2026 KAYITLARI` (2.474 benzersiz IS2, 1.218 pano)
- `01-PANO LİSTELERİ/` → pano kod–ad Excel'leri (Ü1–Ü4 + ADP-KOMPANSAZYON)
- `02-ADP-KOMPANZASYON/`, `03-ÜRETİM 1/` … `06-ÜRETİM 4/` → `<alan klasörü>/<pano kodu>/IR_xxxxx.IS2`
- Saha verisi, Excel'ler ve çıktılar Git dışında kalır (`.gitignore`). Örnek seti: `is2_ornekler.zip` (repo dışında).

## Mevcut durum
`termal_pilot.py` v0.4.0: örneklem pilotu (≤40 çekim), pano eşleştirme sağlam, IS2'den görünür foto + kamera önizlemesi alıyor, `thermal_alignment.py` ile görünür–önizleme hizalaması yapıyor, sıcaklık verisi `tools/is2_temp.py` ile çözüldü (piksel başına °C, doğrulama ort. 0,2 °C; devir notu §9) — pilota henüz bağlanmadı.
- Sabit test seti: `tests/fixtures/thermal/v1/` (24 IS2, Ü2/Ü3/Ü4'ten 8'er, SHA-256 manifestli; ADP yok).
- Kameralar **el tipi** → sabit ROI yerine görünür fotoğrafta eleman tespiti gerekli. Sınıf listesi ve model planı: [docs/eleman_envanteri.md](docs/eleman_envanteri.md).

**Etiketleme yardımı istenirse** ("docs'u oku, etiketlemeye yardım edeceksin"): yalnız [docs/etiketleme_yardimci.md](docs/etiketleme_yardimci.md) dosyasını oku ve oradaki akışa uy. `devir_yardimci_oturum.md` ve `devam_promptu.md` eskidir.

Ayrıntılar, kararlar, veri tuhaflıkları ve sıradaki adımlar: **[docs/devir_notu.md](docs/devir_notu.md)** — işe başlamadan oku.

## Önce var mı diye bak
Yeni bir işlev, ekran ya da betik yazmadan önce aynı işi yapan var mı diye ara (`grep` ile hem işlev adı hem yaptığı iş); varsa onu kullan ya da genişlet, ikinci kopyasını yazma. Bir davranış değişecekse bütün çağıranların kullandığı tek yerde değişsin. `tests/test_tekrar.py` birebir kopyaları yakalar; Python değiştiren her işten sonra çalıştır. Ortak işler:
- Dosya yazma/okuma, imza, ad, güncellik, önbellek: `rapor_index.py`
- Görünmez Edge açma/kapama ve PDF: `edge_pdf.py` (`EdgeSureci`); kalanları temizleme: `edge_temizlik.temizle`
- Rapor üretme: yalnız `fluke_rapor.main`; ortak klasöre kopyalama ve arşiv raporu: `toplu_rapor.py`
- Arayüz sunucusunun süzgeç, ayar, günlük işleri: `arayuz_ortak.py`; pencere, süzgeç kutusu, tarih, tablo: `arayuz.html` (`dlg`, `coklu`, `gunTr`, `paged`)

## Kurallar
- **Model eğitimi ya da veri seti işinden önce** `yerel/EGITIM_KURALLARI.md` dosyasını oku (kurallar ve bütün deney sonuçları; bu bilgisayarda, Git dışında). Eğitim fotoğrafı asla boyanmaz ya da kapatılmaz; eğitim yalnız önce seti denetleyen `egit.py` ile başlar.
- Kaynak IS2/Excel dosyalarına asla yazma; salt okunur.
- Sıcaklık/anomali iddialarını doğrulanmış radyometrik veriye dayandır; doğrulanmamışsa raporda açıkça "doğrulanmadı" de.
- Emin olmadığın bölge/alan/pano eşleşmelerini kullanıcıya sor.
- Dallar (18.12.2026'dan beri): geliştirme `dev` dalında yapılır ve `dev`'e gönderilir. `main` kararlı daldır; şirket bilgisayarındaki program "Güncelle" ile `main`'i çeker. `main`'e yalnız kullanıcının onayladığı PR/birleştirme ile geçilir; doğrudan `main`'e push yok.
- Sürüm: kullanıcının fark edeceği bir değişikliği `dev`'e gönderirken `SURUM` dosyasını artır (düzeltme 1.0.x, özellik 1.x.0) ve `YENILIKLER.md`'nin başına `## <sürüm> — <gg.aa.yyyy>` başlığıyla kısa, sade maddeler ekle. Program bunları Ayarlar › Program'da ve güncelleme sonrasında gösterir.
