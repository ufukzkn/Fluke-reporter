# Sonraya kalanlar

Kullanıcıyla konuşulup sonraya bırakılan işler. Bir iş başlayınca durumunu buradan güncelle, bitince sil.
Son güncelleme: 15.12.2026.

## Sürmekte olan (ayrı oturumlarda)
- **PDF üretici alternatifleri** (oturum: pdf-alternatif): kullanıcının **"başla"** demesini bekliyor. Adaylar: kalıcı Chromium (Playwright/CDP), WeasyPrint, ReportLab, PyMuPDF. Gerçek rapor düzeniyle hız, görünüm ve kurulum yükü ölçülecek.
- **Tam taramada daha hafif hizalama denemesi** (oturum: hizalama-hafif) — ölçüldü, kullanıcı onayı bekliyor. Zamanın ~%80'i `fit_preview` (45 ölçek, tam çözünürlük). Deneme: (1) doğrudan eşleşme güçlü ve tekilse önizleme eşlemesi atlanır, (2) önizleme eşlemesi kaba-ince (1/4 çözünürlük, her 2. ölçek, en iyi 3 ölçek ±1 ve ±5 px tam çözünürlükte). 320 rastgele çekimde hizalama süresi 4,5 → 1,0 s/çekim; durum, dönüşüm, eleman sıcaklığı ve bulgu farkı 0. Yalnız 20 çekimde tanılama değeri (önizleme benzerliği/farkı) zayıf, kararı etkilemeyen eşleşmelerde değişti. Deneme kodu scratchpad'de (hafif.py, karsilastir.py); onay gelirse thermal_alignment.py'ye girip ANALIZ_SURUM artırılmadan (sonuç aynı) uygulanacak.

## Bekleyen (kullanıcı "başla" deyince)
1. **Epoch karşılaştırması.**
   - Durum: A_v12_tum, 67 turluk eğitimin 57. turunun ağırlıkları. Seçim, eğitime girmiş bir doğrulama setine göre yapıldı; anlamlı bir ölçü değil.
   - Yapılacak: 40 ve 100 turluk modelleri eğitip eğitime girmemiş v3/v4 test setlerinde karşılaştırmak. Eğitim dizüstünde yapılır.
2. **2025 fotoğraflarıyla model denemesi:** eğitimde hiç kullanılmamış 2025 pano fotoğraflarından 30–40 güzel örnek seçip modelin başarısına bakmak.
3. **Uçtan uca test seti:** Türkçe ve iç içe yollar, pano listesiz arşiv, uzun yol, iki bilgisayar, güncelleme. Kullanıcı şimdilik token ayırmıyor.

## Şimdilik yapılmayacak (kullanıcı kararı)
- **OpenVINO (15.12 ölçüldü):** 24 çekimde model CPU'da torch 0,20 s, OpenVINO 0,18 s (sonuçlar birebir aynı), Intel iGPU 0,07 s (1 kutu eksik, skor farkı ≤0,03). Hizalama ise ~2,5 s/çekim; asıl darboğaz o. Kazanç küçük olduğu için eklenmedi.
- **3 model birleşik:** yaklaşık 3 kat yavaş; hız öncelikli. Ek modeller şirket PC'sinde yok.
- **Antivirüs istisnası:** BT ile konuşulmalı; yakın zamanda zor.
