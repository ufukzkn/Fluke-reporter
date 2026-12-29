# Sonraya kalanlar

Kullanıcıyla konuşulup sonraya bırakılan işler. Bir iş başlayınca durumunu buradan güncelle, bitince sil.
Son güncelleme: 15.12.2026.

## Sürmekte olan (ayrı oturumlarda)
- **PDF üretici alternatifleri** (oturum: pdf-alternatif): kullanıcının **"başla"** demesini bekliyor. Adaylar: kalıcı Chromium (Playwright/CDP), WeasyPrint, ReportLab, PyMuPDF. Gerçek rapor düzeniyle hız, görünüm ve kurulum yükü ölçülecek.
- **Tam taramada daha hafif hizalama** (oturum: hizalama-hafif, 15.12.2026) — UYGULANDI. (1) Erken çıkış: doğrudan eşleşme güçlü ve tekilse önizleme eşlemesi atlanır (sonuç birebir aynı; tüm arşivde 1.640/2.945 çekim). (2) Kullanıcı kararıyla kaba-ince önizleme araması VARSAYILAN (`thermal_alignment.COARSE`; ~6 kat hızlı). Tüm arşivde 8 çekimde karar değişti: 3 kabul→belirsiz, 4 belirsiz→kabul, 1 belirsiz→uyumsuz; 2 çekimde bulgu. Ayarlar › Hizalama (tam tarama): Hızlı (önerilen) / Hassas (yavaş) → `_ayarlar.json` 'hizalama'; komut satırında `--hassas-hizalama`. Hassas modun önbellek ve rapor imzası '|hassas' ekiyle ayrı (geçince yeniden üretilir). Var olan önbellek eski (hassas) aramayla üretildi, hızlı modda olduğu gibi kullanılır. Yedek yollar (iki yöntem uyuşması, ikincil aday, sıcak-cihaz teyidi, uyumsuz fotoğraf) değişmedi. Denenip bırakılan: OpenCV DFT ile birebir aynı arama (yalnız ~%20 hızlı).

- **Rapor doğruluk incelemesi** (oturum: dogruluk): ana oturumdan "başla" mesajını bekliyor; UI/rapor değişiklikleri bitince başlatılacak. Hızlı ve tam taramanın Acil bulgularını kıyaslayacak (≈3 fark), yanlış alarm/absürt durum taraması yapacak.

## Teşhis sonrası (kullanıcı ThinkPad'de `tools\Teshis.cmd` çalıştırıp günlüğü pushlayınca)
- **Program ortak klasörden açılmıyor:** günlükteki arayüz denemesi, paket yükleme süreleri ve ağ hızı incelenecek. `.cmd` dosyaları artık `pushd` kullanıyor (UNC yolunda `cd /d` çalışmıyordu).
- **Dağıtım (15.12):** Tek repo (Fluke-reporter); teşhisler bitince kullanıcı repoyu public yapacak (temizlemeden; şirket bu bilgilerde hassas değil). Ortak klasörün en üstünde yalnız `Fluke_Reporter_Kurulum.cmd` (programdakiyle aynı dosya; yanında sihirbaz yoksa GitHub'dan indirir) durur; sihirbaz GitHub'dan git ya da zip ile kurar. Public'ten önce: `teshis` dalını silip günlükleri ayrı özel bir yere yönlendirmek önerildi (cevap bekliyor).
- **Kurulum sihirbazı + ortak kayıt yeri** (yapıldı; kullanıcının tarifi):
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
  - Öncelik düşük (15.12): yalnız kullanıcının kendisi açar. Yapılırsa süre hesabında taşıma (kopyalama) süresi analiz/üretim süresinden ayrı ölçülüp gösterilmeli; adil karşılaştırma için.
  - Üst kademe bunu gerekli görmedi; kullanıcı kendisi için seçenek olarak istiyor.
- Sınırlar ve hız beklentileri teşhis günlüğüne göre belirlenecek.
- ~~"Alan 2 / Alan 3 / Alan 4" ayrımı~~: çözüldü (15.12): ADP'de pano kodunun trafo öneki alan sayılıyordu (pilot kalıntısı); kaldırıldı, RAPOR_SURUM r4.

## Bekleyen (kullanıcı "başla" deyince)
1. **Epoch karşılaştırması.**
   - Durum: A_v12_tum, 67 turluk eğitimin 57. turunun ağırlıkları. Seçim, eğitime girmiş bir doğrulama setine göre yapıldı; anlamlı bir ölçü değil.
   - Yapılacak: 40 ve 100 turluk modelleri eğitip eğitime girmemiş v3/v4 test setlerinde karşılaştırmak. Eğitim dizüstünde yapılır.
2. **2025 fotoğraflarıyla model denemesi:** eğitimde hiç kullanılmamış 2025 pano fotoğraflarından 30–40 güzel örnek seçip modelin başarısına bakmak.
3. **Uçtan uca test seti:** Türkçe ve iç içe yollar, pano listesiz arşiv, uzun yol, iki bilgisayar, güncelleme. Kullanıcı şimdilik token ayırmıyor.

## Şimdilik yapılmayacak (kullanıcı kararı)
- **OpenVINO (15.12 ölçüldü):** 24 çekimde model CPU'da torch 0,20 s, OpenVINO 0,18 s (sonuçlar birebir aynı), Intel iGPU 0,07 s (1 kutu eksik, skor farkı ≤0,03). Hizalama ise ~2,5 s/çekim; asıl darboğaz o. Kazanç küçük; 29.12'de (1.21.0) isteğe bağlı seçenek olarak eklendi: Ayarlar › Üretim, f32 ile sonuçlar işlemciyle aynı.
- **3 model birleşik:** yaklaşık 3 kat yavaş; hız öncelikli. Ek modeller şirket PC'sinde yok.
- **Antivirüs istisnası:** BT ile konuşulmalı; yakın zamanda zor.
