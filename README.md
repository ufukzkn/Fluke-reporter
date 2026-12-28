# ThermalReporter

Fluke IS2 dosyalarındaki gömülü görüntülerden yerel PDF ve Excel çıktısı üreten Python pilotu. Yüklenen orijinal çekimler üzerinde yazma yapmaz.

## En kolay kurulum: Kurulum sihirbazı (ortak klasördeki herkes için)
Ortak klasörün en üstüne yalnız `ThermalReporter_Kurulum.cmd` dosyası konur; herkes ona çift tıklar. Yanında sihirbaz (`.ps1`) yoksa en güncelini GitHub'dan indirir (repo herkese açık olmalı); dosyanın kendisinin güncellenmesi gerekmez.

- **Kurulum:** tek pencerede kurulum yeri (varsayılan `%LOCALAPPDATA%\Programs\ThermalReporter`, Gözat ile değiştirilir), arşiv klasörü (yanındaki `2026 KAYITLARI` önerilir), kısayollar ve "bitince aç" seçilir. git yoksa winget ile sessizce kurulur, olmazsa program zip olarak iner. Python ortamı `Kur.ps1` ile kurulur (ilk kurulumda 5–20 dk). Windows Ayarlar > Uygulamalar listesine eklenir.
- **Güncelleme:** programdaki Güncelle düğmesi, `tools\Guncelle.cmd` ya da kurulum dosyasını yeniden çalıştırmak. Kurulum dosyası var olan kurulumu bulur ve günceller; açık programı kapatmayı sorar, süren toplu üretimde güncellemez. Ayarlar ve önbellek korunur.
- **Kaldırma:** `ThermalReporter_Kaldir.cmd` ya da Windows Ayarlar > Uygulamalar > ThermalReporter. Ortak klasördeki kayıtlar ve raporlar silinmez; ayarlar ve analiz önbelleği istenirse saklanır. Yalnız sihirbazla kurulmuş klasörü kaldırır.

Şirket bilgisayarında çalıştırılan ölçme ve bakım araçlarının listesi: [docs/sirket_araclari.md](docs/sirket_araclari.md).

Her adım ve tahmini süresi ekranda görünür. Program açıkken çıktı klasöründeki `_kurulumlar\` klasörüne bilgisayar, kullanıcı, program sürümü ve "şu an açık" bilgisi yazılır (yalnız bilgi; hiçbir işi engellemez).

Program ortak klasörden çalıştırılmamalı: paketlerin ağdan yüklenmesi dakikalar sürüyor (teşhis 15.12.2026: torch 189 sn).

## Yeni bilgisayara kurulum (şirket PC'si, ThinkPad vb.)

Programın duracağı klasörde PowerShell aç ve çalıştır:

```powershell
git clone https://github.com/ufukzkn/Fluke-reporter.git
cd Fluke-reporter
.\Kur.cmd
```

**Sonra programı açmak için:** `Fluke-reporter` klasöründeki **ThermalReporter** kısayoluna çift tıkla. Kurulum sırasında "Masaüstüne de kısayol konsun mu?" sorusuna E dersen masaüstünde de olur. `Arayuz.cmd` de aynı şeyi açar. Bundan sonra her şey uygulamanın içinden yapılır; başka bir dosya çalıştırmak gerekmez.

İlk açılışta: **Ayarlar** sekmesinden 2026 görüntü klasörünü seç, sonra **Arşiv raporu** sekmesinden **Üret**'e bas.


- `Kur.cmd` (ayrıntılar `Kur.ps1` içinde) yeniden çalıştırılabilir, hazır olanı atlar:
  1. **Python:** 3.10–3.13 arası bir Python varsa onu kullanır; yoksa winget ile Python 3.12 kurar.
  2. **Ortam:** `.venv-ml` varsa ve çalışıyorsa korur; yoksa oluşturur.
  3. **torch:** kuruluysa atlar; değilse işlemci sürümünü kurar. Ekran kartı desteği isteğe bağlıdır; programda Rapor üret sayfasından eklenir.
  4. **Paketler:** hepsi kuruluysa hiçbir şey indirmez; eksik varsa `requirements.txt`'den kurar.
  5. **Denetim:** model dosyası ve Edge'i (PDF için) denetler; `Fluke-reporter` klasörüne "ThermalReporter" kısayolu koyar; masaüstüne konup konmayacağını sorar.
- İnternet gerekir: github.com, pypi.org, download.pytorch.org (şirket ağı engellerse BT'den izin iste).
- **Program takılırsa / güncelleme sonrası eski gibi davranırsa:** klasördeki `Temiz_Baslat.cmd`'ye çift tıkla (açık arayüzü kapatır, günceller, yeniden açar).
- **Güncellemek:** uygulamada **Ayarlar → Program güncellemesi → Güncelle**, ardından **Yeniden başlat**. (Elle: klasörde `git pull`.) Paket listesi değiştiyse uygulama söyler; o zaman `.\Kur.cmd`'yi bir kez çalıştır.
- **İlk açılışta:** üstte "Termal görüntü klasörü seçilmedi" uyarısı çıkar. **Ayarlar** sekmesinde **Değiştir…** ile `2026 KAYITLARI` klasörünü (içinde `01-PANO LİSTELERİ` olan) seç. Seçim saklanır; başka yılların klasörleri okunmaz. Raporların yazılacağı klasör ve yapısı da aynı yerden değişir.

**Ortak (sunucu) kullanım:**
- Programı her bilgisayarda **yerel diske** kurmak daha hızlıdır. Görüntüler ve raporlar sunucuda kalabilir; yavaşlığı programın kendi binlerce küçük dosyası yaratır.
- Program sunucuya kurulursa da çalışır: analiz önbelleği ve ara dosyalar kendiliğinden her kullanıcının diskine (`%LOCALAPPDATA%\FlukeReporter`) yazılır, ayarlar sunucuda ortak kalır.
- Aynı rapor klasörüne aynı anda tek toplu üretim yapılır: başka bilgisayar üretirken uygulama "X bilgisayarında çalışıyor" der ve başlatmaz (kilit 15 dk yenilenmezse sahipsiz sayılır). Raporlar önce geçici adla yazılıp bitince yerine konur; açık olan rapor güncellenemezse günlükte yazar.

> Ek not: Git "detected dubious ownership" derse, hata mesajının sonundaki `git config --global --add safe.directory …` komutunu bir kez çalıştırıp tekrar dene.

Tam taramanın modelleri depoda gelir: ana model `T_tam` (19 MB), sıra modeli `S_tam_n640` ve kamera ekranı modeli `X_duz_n` (5,5'er MB), sıra sayacı `models/sira_sayac.pt` (1,6 MB). `A_v12_tum`, 1.8.15'e kadarki modeldir. Diğer modeller Git dışındadır.

## Klasör başına raporlar (normal kullanım)

Program klasör adlarını bilmek zorunda değildir; seçilen klasörün ağacını tarar:
- İçinde doğrudan IS2 dosyası olan her klasör bir **pano** sayılır; onun üst klasörü bir **rapor birimidir** (birim başına bir PDF + Excel).
- Çıktı klasöründe girdinin klasör ağacı aynen kurulur (ör. `Girdi\A Fabrikası\Kuzey\Kompresör Odası\Pano K1` → `Çıktı\Hızlı tarama\A Fabrikası\Kuzey\Kompresör Odası\…pdf`).
- IS2 dışındaki dosyalar ve IS2'siz klasörler yok sayılır. Seçilen klasörün dışı okunmaz.
- Klasörde `01-PANO LİSTELERİ` (pano kodu → pano adı Excel'leri) varsa raporlarda pano adları oradan alınır; yoksa panolar klasör adıyla anılır.

Uygulamada **Arşiv raporu** sekmesi: arşivdeki her alan klasörü için ayrı PDF (istenirse Excel de) üretir, arşivin `RAPORLAR\Hızlı tarama` ve `RAPORLAR\Tam tarama` klasörlerine aynı klasör yapısıyla yazar. 15 MB'ı aşan rapor (e-postaya sığsın diye) pano sınırından bölümlere ayrılır; yalnız değişen klasörler yeniden üretilir; durdurulan iş kaldığı yerden sürer. Birden çok klasör aynı anda işlenir (çekirdek sayısına göre: 16 iş parçacığında 4, 8'de 2).

- **Hızlı tarama:** model yok, yalnız işlemci; sıcak noktaları bulur.
- **Tam tarama (modelli):** eleman tanıma modeli ve fotoğraf hizalamasıyla; ekran kartı varsa onu kullanır.

Raporların yazılacağı klasör (varsayılan: arşivin `RAPORLAR` klasörü) sekmenin üstünden değiştirilebilir (çıktıda arşivin klasör ağacı aynen kurulur). Birden çok üretim **Sıraya ekle** ile peş peşe çalışır (ör. "Hızlı tarama + tam analiz, sırayla"); sıra uygulama açıkken işler.

Komut satırından aynısı: `Toplu.cmd` (hızlı tarama) veya `Toplu.cmd --tam`; tek grup için `Toplu.cmd "06-ÜRETİM 4" --tam`.

## Eski pilot


(Eski, artık gerekmez.) Windows ve Python 3.10+ ile `Baslat.cmd` dosyasını aç veya komut satırında arşiv kökünü ver:

```powershell
.\Baslat.cmd "D:\2026 KAYITLARI"
```

Linux için `python -m pip install -r requirements.txt` sonrasında `python termal_pilot.py /yerel/arsiv` kullanılabilir. PDF için Windows'ta Arial, Linux'ta DejaVu Sans kullanılır. İstenirse DejaVu yazı tipleri `fonts/` dizinine de konabilir.

Çıktı varsayılan olarak arşivdeki `RAPORLAR/` dizinine yazılır. `--output` ile farklı konum, `--thermal-exports` ile temiz haricî termal PNG/JPG klasörü verilebilir. Haricî görsellerin göreli yolu ve temel adı IS2 ile aynı olmalıdır.

## Proje durumu

Bu sürüm raporlama pilotunu ve görsel hizalamayı çalıştırır. Görsel işaretler inceleme içindir. Sabit test seti dışındaki saha kayıtları ve üretilen çıktılar Git dışında tutulur.

[İşaretleme kuralları](docs/isaretleme.md)

## Sabit test seti ve otomatik hizalama

`tests/fixtures/thermal/v1/` altında 24 IS2, SHA-256 manifesti ve görsel inceleme işaretleri bulunur. Çekim dosyaları orijinal göreli yollarıyla saklanır.

```powershell
.\Baslat.cmd "tests/fixtures/thermal/v1" --limit 24 --annotations "tests/fixtures/thermal/v1/annotations.json" --output "outputs/test-v1"
```

Hizalama görünür fotoğraf ile gömülü Fluke önizlemesindeki kenarları karşılaştırır. İnceleme işaretleri SHA-256 üzerinden çekime bağlanır. Yetersiz benzerlik, arama sınırına düşme veya kutu örtüşmemesi durumunda ilgili sonuç incelemeye bırakılır. Benzerlik eşiği pilot ayarıdır.

Dikey PDF'de görünür ve termal görüntüler alt alta, sıcak alan ile eleman kodları yanında gösterilir. Excel'de ayrıca **Sıcak Alanlar** sekmesi bulunur. Hizalamada önizleme koordinatları kullanıldığı için işaretler farklı kadrajlı temiz PNG'ye otomatik taşınmaz. Radyometrik sıcaklık ve anomali doğrulaması saha referansı gerektirir.
