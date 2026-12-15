# Sonraya kalanlar

Kullanıcıyla konuşulup sonraya bırakılan işler. Bir iş başlayınca durumunu buradan güncelle, bitince sil.
Son güncelleme: 15.12.2026.

## Sürmekte olan (ayrı oturumlarda)
- **Toplu rapor sekmesi UI/UX revizesi** (oturum: toplu-ux):
  - PDF/Excel seçimi, "sırayla" düğmesinin yanında yeniden üret kutusu, arada açılıp kapanan cmd penceresi;
  - günlük aç/kapa, duraklat simgesi, kart açıklamaları;
  - model/cihaz seçimi ve gösterimi, canlı ve renkli sayaçlar, menü rozeti;
  - yeni gelen çekimler, Raporlar sekmesinde "Çıktılar" kutuları, parça sınırının (MB) arayüzden seçimi;
  - "0 dk geçti" hatası, kalıcı ve ortak (salt okunur) sıra;
  - Dizin.html'de sütun sıralama ve "Boyut (MB)" başlığı;
  - hızlı klasör seçme penceresi (pywebview), açılış hızı.
- **PDF üretici alternatifleri** (oturum: pdf-alternatif): kullanıcının **"başla"** demesini bekliyor. Adaylar: kalıcı Chromium (Playwright/CDP), WeasyPrint, ReportLab, PyMuPDF. Gerçek rapor düzeniyle hız, görünüm ve kurulum yükü ölçülecek.
- **Tam taramada daha hafif hizalama denemesi** (oturum: hizalama-hafif): başarıdan ödün vermeden hız. Ana koda kullanıcı onayıyla girilecek.

## Bekleyen (kullanıcı "başla" deyince)
1. **Epoch karşılaştırması.**
   - Durum: A_v12_tum, 67 turluk eğitimin 57. turunun ağırlıkları. Seçim, eğitime girmiş bir doğrulama setine göre yapıldı; anlamlı bir ölçü değil.
   - Yapılacak: 40 ve 100 turluk modelleri eğitip eğitime girmemiş v3/v4 test setlerinde karşılaştırmak. Eğitim dizüstünde yapılır.
2. **2025 fotoğraflarıyla model denemesi:** eğitimde hiç kullanılmamış 2025 pano fotoğraflarından 30–40 güzel örnek seçip modelin başarısına bakmak.
3. **OpenVINO denemesi (Intel işlemci / UHD grafik):**
   - Sorun: ThinkPad'de (i5-8265U, NVIDIA yok) tam tarama yavaş.
   - Yapılacak: modeli FP32 OpenVINO'ya dönüştürmek; hızı ve sonuçların birebir aynı olup olmadığını ölçmek. İşe yararsa Intel'de seçenek olarak eklenir.
   - Önce ThinkPad'deki `uretim.log` dosyasının `CIHAZ` ve `SURELER` satırlarıyla zamanın model mi hizalama mı olduğuna bakılmalı.
4. **Uçtan uca test seti:** Türkçe ve iç içe yollar, pano listesiz arşiv, uzun yol, iki bilgisayar, güncelleme. Kullanıcı şimdilik token ayırmıyor.

## Şimdilik yapılmayacak (kullanıcı kararı)
- **3 model birleşik:** yaklaşık 3 kat yavaş; hız öncelikli. Ek modeller şirket PC'sinde yok.
- **Antivirüs istisnası:** BT ile konuşulmalı; yakın zamanda zor.
