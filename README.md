# Fluke Reporter

Fluke IS2 dosyalarındaki gömülü görüntülerden yerel PDF ve Excel çıktısı üreten Python pilotu. Yüklenen orijinal çekimler üzerinde yazma yapmaz.

## Çalıştırma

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
