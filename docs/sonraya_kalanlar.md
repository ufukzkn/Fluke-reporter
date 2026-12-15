# Sonraya kalanlar

Kullanıcıyla konuşulup sonraya bırakılan işler. Bir iş başlayınca durumunu buradan güncelle, bitince sil.
Son güncelleme: 15.12.2026.

## Sürmekte olan (ayrı oturumlarda)
- **PDF üretici alternatifleri** (oturum: pdf-alternatif): kullanıcının **"başla"** demesini bekliyor. Adaylar: kalıcı Chromium (Playwright/CDP), WeasyPrint, ReportLab, PyMuPDF. Gerçek rapor düzeniyle hız, görünüm ve kurulum yükü ölçülecek.
- **Tam taramada daha hafif hizalama** (oturum: hizalama-hafif, 15.12.2026) — UYGULANDI, yalnız erken çıkış: doğrudan eşleşme güçlü ve tekilse önizleme eşlemesi (`fit_preview`, zamanın ~%80'i) atlanır; karar zaten her durumda 'kabul' ve dönüşüm doğrudan eşlemeden. Tüm arşivde (2.945 çekim) 1.640 çekimde devreye girdi; karar/dönüşüm/eleman sıcaklığı/bulgu farkı 0. 60 çekimde hizalama 3,2 → 1,7 s/çekim. Yedek yollar (iki yöntem uyuşması, ikincil aday, sıcak-cihaz teyidi, uyumsuz fotoğraf) değişmedi. Uygulanmayanlar: (a) kaba-ince önizleme araması (5 kat hızlı ama tüm arşivde 8 çekimde karar değişti: 3 kabul→belirsiz, 4 belirsiz→kabul, 1 belirsiz→uyumsuz; 2 çekimde bulgu); (b) OpenCV DFT ile birebir aynı arama (fark 0 ama yalnız ~%20 hızlı). Deneme kodu yalnız scratchpad'deydi; ANALIZ_SURUM artırılmadı (sonuç aynı).

- **Rapor doğruluk incelemesi** (oturum: dogruluk): ana oturumdan "başla" mesajını bekliyor; UI/rapor değişiklikleri bitince başlatılacak. Hızlı ve tam taramanın Acil bulgularını kıyaslayacak (≈3 fark), yanlış alarm/absürt durum taraması yapacak.

## Teşhis sonrası (kullanıcı ThinkPad'de `tools\Teshis.cmd` çalıştırıp günlüğü pushlayınca)
- **Program ortak klasörden açılmıyor:** günlükteki arayüz denemesi, paket yükleme süreleri ve ağ hızı incelenecek. `.cmd` dosyaları artık `pushd` kullanıyor (UNC yolunda `cd /d` çalışmıyordu).
- **Kurulum sihirbazı + ortak kayıt yeri** (kullanıcının tarifi):
  - Herkes programı kendi C: diskine kurar. Sihirbaz GitHub'daki en güncel sürümü çeker (git), kurulum yerini ve masaüstü kısayolunu sorar.
  - Ortak klasörde yalnız kayıtlar durur: rapor dizini, çekim ve pano kayıtları, kim, ne zaman, hangi program sürümüyle üretti, şu an kullanımda mı.
  - Repo özel; ayrı açık bir kurulum reposu gerekip gerekmediği değerlendirilecek.
- **Üretimde güvenli aktarım:**
  - Toplu üretimde ilgili çekimler yerele kopyalanır, boyut ve özetle doğrulanır.
  - Raporlar yerelde üretilir, sonra ortak RAPORLAR'a taşınır.
  - Taşımadan önce kaynak çekimlerin değişmediği ve başka bilgisayarla çakışma olmadığı kontrol edilir.
- **İsteğe bağlı yerel eşleme:**
  - Seçili arşiv ve raporlarının yerel bir kopyası tutulur (~1–2 GB).
  - Açılışta ya da elle eşitlenir; silinenler için önce kullanıcıya sorulur.
  - Üst kademe bunu gerekli görmedi; kullanıcı kendisi için seçenek olarak istiyor.
- Sınırlar ve hız beklentileri teşhis günlüğüne göre belirlenecek.
- **"Alan 2 / Alan 3 / Alan 4" ayrımı:** kullanıcı çıktı klasöründe görüyor, Dizin'de görmüyor. Dizüstündeki kopyada böyle klasör yok; teşhis günlüğünün 7. bölümündeki klasör ağacı inceledikten sonra açıklanacak.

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
