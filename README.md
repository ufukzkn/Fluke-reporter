# Fluke Reporter

Fluke IS2 dosyalarındaki gömülü görüntülerden yerel PDF ve Excel çıktısı üreten Python pilotu. Yüklenen orijinal çekimler üzerinde yazma yapmaz.

## Yeni bilgisayara kurulum (şirket PC'si, ThinkPad vb.)

PowerShell'i aç (Başlat → "PowerShell"), aşağıdaki bloğu yapıştırıp Enter'a bas. Program `C:\FlukeReporter` klasörüne kurulur (istersen ilk satırdaki yolu değiştir). Termal görüntülerin nerede olduğu kurulumda sorulmaz: uygulama açılınca **Ayarlar** sekmesinden seçilir.

```powershell
$yer = "C:\FlukeReporter"   # programın kurulacağı klasör
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    winget install -e --id Git.Git --accept-source-agreements --accept-package-agreements
    $env:Path += ";$env:ProgramFiles\Git\cmd"
}
New-Item -ItemType Directory -Force $yer | Out-Null
git config --global --add safe.directory (("$yer\Fluke-reporter") -replace '\\','/')   # "dubious ownership" uyarısını önler
if (Test-Path "$yer\Fluke-reporter\.git") { git -C "$yer\Fluke-reporter" pull } else { git clone -b claude/devir-notu https://github.com/ufukzkn/Fluke-reporter.git "$yer\Fluke-reporter" }
& "$yer\Fluke-reporter\Kur.cmd"
```

- "detected dubious ownership" uyarısı: klasörün sahibi farklı kullanıcı görünüyor (BT/yönetici oluşturduysa). Zararsız; bloktaki `safe.directory` satırı bunu çözer.
- Repo özel olduğu için ilk `git clone`'da GitHub giriş penceresi açılır; kendi hesabınla gir.
- `Kur.cmd` (ayrıntılar `Kur.ps1` içinde) yeniden çalıştırılabilir, hazır olanı atlar:
  1. **Python:** 3.10–3.13 arası bir Python varsa onu kullanır; yoksa winget ile Python 3.12 kurar.
  2. **Ortam:** `.venv-ml` varsa ve çalışıyorsa korur; yoksa oluşturur.
  3. **torch:** kuruluysa atlar; değilse NVIDIA ekran kartı varsa CUDA 12.8, yoksa işlemci sürümünü kurar.
  4. **Paketler:** hepsi kuruluysa hiçbir şey indirmez; eksik varsa `requirements.txt`'den kurar.
  5. **Denetim:** model dosyası ve Edge'i (PDF için) denetler; masaüstüne "Fluke Reporter" kısayolu koyar.
- İnternet gerekir: github.com, pypi.org, download.pytorch.org (şirket ağı engellerse BT'den izin iste).
- Güncellemek için aynı bloğu yeniden çalıştır (`git pull` + eksik paketler).
- **İlk açılışta:** üstte "Termal görüntü klasörü seçilmedi" uyarısı çıkar. **Ayarlar** sekmesinde **Değiştir…** ile `2026 KAYITLARI` klasörünü (içinde `01-PANO LİSTELERİ` olan) seç. Seçim saklanır; başka yılların klasörleri okunmaz. Raporların yazılacağı klasör ve yapısı da aynı yerden değişir.

Varsayılan model (`models/runs/A_v12_tum/weights/best.pt`, 19 MB) depoda gelir; diğer modeller Git dışındadır.

## Klasör başına raporlar (normal kullanım)

Uygulamada **Toplu rapor** sekmesi: arşivdeki her alan klasörü için ayrı PDF + Excel üretir, arşivin `RAPORLAR\Hızlı tarama` ve `RAPORLAR\Tam analiz` klasörlerine aynı klasör yapısıyla yazar. 40 MB'ı aşan rapor bölümlere ayrılır; yalnız değişen klasörler yeniden üretilir; durdurulan iş kaldığı yerden sürer. Birden çok klasör aynı anda işlenir (çekirdek sayısına göre: 16 iş parçacığında 4, 8'de 2).

- **Hızlı tarama:** model yok, yalnız işlemci; sıcak noktaları bulur.
- **Tam analiz:** eleman tanıma modeliyle; ekran kartı varsa onu kullanır.

Raporların yazılacağı klasör (varsayılan: arşivin `RAPORLAR` klasörü) ve yapısı (arşivle aynı grup/alan klasörleri ya da tek klasör) sekmenin üstünden değiştirilebilir. Birden çok üretim **Sıraya ekle** ile peş peşe çalışır (ör. "Hızlı tarama + tam analiz, sırayla"); sıra uygulama açıkken işler.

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
