# Fluke Reporter

Fluke IS2 dosyalarındaki gömülü görüntülerden yerel PDF ve Excel çıktısı üreten Python pilotu. Yüklenen orijinal çekimler üzerinde yazma yapmaz.

## Yeni bilgisayara kurulum (şirket PC'si, ThinkPad vb.)

1. Python 3.12'yi kur (python.org; kurulumda "Add python.exe to PATH" işaretli).
2. Depoyu klonla. En kolayı arşivin yanına: `...\TERMAL KAMERA KONTROLLERİ\Fluke-reporter` (arşiv `...\TERMAL KAMERA KONTROLLERİ\2026 KAYITLARI` olduğunda ayar gerekmez).
3. `Kur.cmd`'yi çift tıkla. Python ortamını (`.venv-ml`) kurar; NVIDIA ekran kartı varsa torch'un CUDA sürümünü, yoksa işlemci sürümünü seçer; masaüstüne "Fluke Reporter" kısayolu koyar. İnternet gerekir (pypi.org, download.pytorch.org).
4. Kısayolla aç. Arşiv başka bir yerdeyse **Toplu rapor** sekmesinde "Değiştir…" ile arşiv kök klasörünü seç; seçim saklanır.

Varsayılan model (`models/runs/A_v12_tum/weights/best.pt`, 19 MB) depoda gelir; diğer modeller Git dışındadır.

## Klasör başına raporlar (normal kullanım)

Uygulamada **Toplu rapor** sekmesi: arşivdeki her alan klasörü için ayrı PDF + Excel üretir, arşivin `RAPORLAR\Hızlı tarama` ve `RAPORLAR\Tam analiz` klasörlerine aynı klasör yapısıyla yazar. 40 MB'ı aşan rapor bölümlere ayrılır; yalnız değişen klasörler yeniden üretilir; durdurulan iş kaldığı yerden sürer. Birden çok klasör aynı anda işlenir (çekirdek sayısına göre: 16 iş parçacığında 4, 8'de 2).

- **Hızlı tarama:** model yok, yalnız işlemci; sıcak noktaları bulur.
- **Tam analiz:** eleman tanıma modeliyle; ekran kartı varsa onu kullanır.

Komut satırından aynısı: `Toplu.cmd` (hızlı tarama) veya `Toplu.cmd --tam`; tek grup için `Toplu.cmd "06-ÜRETİM 4" --tam`.

## Eski pilot


Windows ve Python 3.10+ ile `Baslat.cmd` dosyasını aç veya komut satırında arşiv kökünü ver:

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
