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

Bu sürüm mevcut raporlama pilotunu çalıştırır. Sabit etiketleme seti arşiv ve SHA-256 manifestiyle yerelde yönetilir. Görsel etiketler kullanıcı onayından sonra değerlendirme başvurusu olarak kullanılır. Saha verileri, yerel etiketler ve üretilen çıktılar Git dışında tutulur.

[İşaretleme kuralları](docs/isaretleme.md)
