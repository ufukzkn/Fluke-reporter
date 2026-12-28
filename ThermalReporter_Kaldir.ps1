# ThermalReporter kaldırma (ThermalReporter_Kaldir.cmd çağırır; Windows Ayarlar > Uygulamalar da onu çalıştırır).
# Yalnız kurulum sihirbazıyla kurulmuş klasörü kaldırır (kurulum_bilgisi.json olmalı): geliştirme kopyasına ve ortak
# klasöre dokunmaz. Ortak klasördeki termal kayıtlar ve raporlar silinmez. Klasörde yalnız programın kendi dosyaları silinir:
# içine sonradan konmuş klasör ve dosyalar (ör. termal arşiv) yerinde kalır ve sonunda listelenir.
param([string]$Hedef = '', [switch]$Sessiz, [switch]$AyarSakla)
$ErrorActionPreference = 'Continue'
Set-Location $env:TEMP
Add-Type -AssemblyName System.Windows.Forms
[System.Windows.Forms.Application]::EnableVisualStyles()
$sahip = New-Object System.Windows.Forms.Form -Property @{ TopMost = $true; ShowInTaskbar = $false; Width = 0; Height = 0 }
$B = 'ThermalReporter kaldırma'
function Bilgi($m) { Write-Host "  $m" }
function Mesaj($m, $tur = 'Information') { if (-not $Sessiz) { [void][System.Windows.Forms.MessageBox]::Show($sahip, $m, $B, 'OK', $tur) }; Bilgi $m }
function Adim($n, $m, $sure) { Write-Host ""; Write-Host "[$n/4] $m" -ForegroundColor Cyan -NoNewline; Write-Host "  (tahmini $sure)" -ForegroundColor DarkGray }
function Bitir($kod) { if (-not $Sessiz) { Write-Host ""; Read-Host "Kapatmak için Enter" | Out-Null }; exit $kod }

Write-Host "THERMALREPORTER KALDIRMA" -ForegroundColor Green
if (-not $Hedef.Trim()) { Mesaj "Bu dosya doğrudan çalıştırılmaz. Program klasöründeki ThermalReporter_Kaldir.cmd dosyasını kullanın." 'Warning'; Bitir 1 }
try { $Hedef = [IO.Path]::GetFullPath($Hedef.TrimEnd('\', '.')).TrimEnd('\') } catch { $Hedef = '' }
if (-not $Hedef) { Mesaj "Klasör yolu okunamadı; hiçbir şey silinmedi." 'Warning'; Bitir 1 }
Bilgi "Klasör: $Hedef"
# Güvenlik: yalnız sihirbazın kurduğu klasör (sürücü kökü, kullanıcı klasörü, geliştirme kopyası, ağ klasörü değil)
$yasak = @([IO.Path]::GetPathRoot($Hedef).TrimEnd('\'), $env:USERPROFILE.TrimEnd('\'), $env:LOCALAPPDATA.TrimEnd('\'), (Join-Path $env:LOCALAPPDATA 'Programs'))
if (-not (Test-Path (Join-Path $Hedef 'kurulum_bilgisi.json')) -or -not (Test-Path (Join-Path $Hedef 'arayuz.py')) -or ($yasak -contains $Hedef) -or $Hedef -like '\\*') {
    Mesaj "Bu klasör kurulum sihirbazıyla kurulmuş bir ThermalReporter değil (ya da bir ağ klasörü); güvenlik için kaldırılmadı:`n`n$Hedef" 'Warning'; Bitir 1
}
if (-not $Sessiz) {
    $c = [System.Windows.Forms.MessageBox]::Show($sahip, "ThermalReporter bu bilgisayardan kaldırılacak:`n`n$Hedef`n`nOrtak klasördeki termal kayıtlar ve raporlar SİLİNMEZ.`nBu klasöre sizin koyduğunuz dosyalar da yerinde kalır.`n`nDevam edilsin mi?", $B, 'YesNo', 'Warning')
    if ($c -ne 'Yes') { Bilgi "Vazgeçildi."; exit 1 }
    $nr = @(Get-ChildItem (Join-Path $Hedef 'ciktilar\*\rapor.json') -ErrorAction SilentlyContinue).Count
    $AyarSakla = [System.Windows.Forms.MessageBox]::Show($sahip, "Ayarlarınız, sıcaklık sınırlarınız ve analiz önbelleği saklansın mı?`n`nEvet: yeniden kurarsanız (aynı yere) hepsi hazır olur.`nHayır: hepsi silinir$(if ($nr) { "; bu bilgisayarda üretilmiş $nr rapor da (ciktilar klasörü) silinir" }).", $B, 'YesNo', 'Question') -eq 'Yes'
}

Adim 1 'Açık program ve süren işler' 'anında'
$calisan = Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -and $_.CommandLine.Contains($Hedef) }
if ($calisan | Where-Object { $_.CommandLine -match 'toplu_rapor\.py|--isci-modu' }) { Mesaj "Toplu rapor üretimi sürüyor; yarıda kesilmesin diye kaldırılmadı. Üretim bitince yeniden deneyin." 'Warning'; Bitir 1 }
if ($calisan) {
    if (-not $Sessiz -and [System.Windows.Forms.MessageBox]::Show($sahip, "ThermalReporter şu an açık. Kapatılıp kaldırılsın mı?", $B, 'YesNo', 'Question') -ne 'Yes') { Bilgi "Vazgeçildi."; exit 1 }
    $calisan | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; Start-Sleep 2; Bilgi "Program kapatıldı."
} else { Bilgi "Açık program yok." }

Adim 2 'Kısayollar, Uygulamalar kaydı, ortak kayıt' 'anında'
$w = New-Object -ComObject WScript.Shell
foreach ($ad in 'ThermalReporter', 'Fluke Reporter') {   # ikincisi programın eski adı
    $bas = Join-Path ([Environment]::GetFolderPath('Programs')) $ad
    foreach ($l in @((Join-Path ([Environment]::GetFolderPath('Desktop')) "$ad.lnk"), (Join-Path $bas "$ad.lnk"))) {
        if ((Test-Path $l) -and ($w.CreateShortcut($l).WorkingDirectory.TrimEnd('\') -ieq $Hedef)) { Remove-Item $l -Force; Bilgi "Silindi: $l" }
    }
    if ((Test-Path $bas) -and -not (Get-ChildItem $bas -Force)) { Remove-Item $bas -Force }
}
$rk = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\FlukeReporter'
if ((Test-Path $rk) -and ((Get-ItemProperty $rk).InstallLocation.TrimEnd('\') -ieq $Hedef)) { Remove-Item $rk -Force; Bilgi "Windows Uygulamalar listesinden çıkarıldı." }
try {   # ortak klasördeki "kim hangi sürümü kullanıyor" kaydı (yalnız bu bilgisayarınki)
    $a = Get-Content (Join-Path $Hedef 'ciktilar\_ayarlar.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $kok = if ($a.cikti) { $a.cikti } elseif ($a.arsiv) { Join-Path $a.arsiv 'RAPORLAR' } else { '' }
    $kf = Join-Path $kok "_sistem\_kurulumlar\$($env:COMPUTERNAME)_$($env:USERNAME).json"
    if (-not (Test-Path $kf)) { $kf = Join-Path $kok "_kurulumlar\$($env:COMPUTERNAME)_$($env:USERNAME).json" }   # eski düzen
    if ($kok -and (Test-Path $kf)) { Remove-Item $kf -Force; Bilgi "Ortak kayıttan çıkarıldı: $kf" }
} catch {}

Adim 3 'Program dosyaları siliniyor' 'Python ortamıyla birlikte 10 sn - 2 dk'
$s = Get-Date
# Yalnız programın kendi öğeleri; tanınmayan her şey kullanıcınındır
$klasorler = 'ciktilar', 'assets', 'config', 'data', 'dist', 'docs', 'labels', 'models', 'runs', 'tests', 'tools', '__pycache__', '.venv-ml', '.venv', '.git', '.github', '.claude'
$adlar = 'SURUM', 'PAKET.txt', 'requirements.txt', 'kurulum_bilgisi.json', '.gitignore', '.gitattributes'
$uzantilar = '.py', '.pyc', '.cmd', '.ps1', '.md', '.html', '.lnk', '.log'
function KullaniciVar($d) {   # program klasörünün içine konmuş termal kayıt (yerel kopya olan ciktilar dışında)
    foreach ($f in [IO.Directory]::EnumerateFiles($d, '*.is2', 'AllDirectories')) { return $true }; return $false
}
$ogeler = @(); $kullanici = @()
foreach ($o in Get-ChildItem $Hedef -Force) {
    if ($o.PSIsContainer) {
        if ($klasorler -notcontains $o.Name) { $kullanici += $o; continue }
        if ($AyarSakla -and $o.Name -eq 'ciktilar') { continue }
        $bag = [bool]($o.Attributes -band [IO.FileAttributes]::ReparsePoint)
        $dolu = $false; if (-not $bag -and $o.Name -notin 'ciktilar', '.venv-ml', '.git') { try { $dolu = KullaniciVar $o.FullName } catch { $dolu = $true } }
        if ($dolu) { $kullanici += $o; continue }
        if ($AyarSakla -and $o.Name -eq 'config') { $ogeler += Get-ChildItem $o.FullName -Force | Where-Object { $_.Name -notin 'esik_kullanici.json', 'esik_tablolari.json' }; continue }
        $ogeler += $o
    } elseif ($adlar -contains $o.Name -or $uzantilar -contains $o.Extension) { $ogeler += $o } else { $kullanici += $o }
}
$n = 0
foreach ($o in $ogeler) {
    $n++; Write-Progress -Activity 'Siliniyor' -Status $o.Name -PercentComplete ($n * 100 / [Math]::Max($ogeler.Count, 1))
    Remove-Item $o.FullName -Recurse -Force -ErrorAction SilentlyContinue
}
Write-Progress -Activity 'Siliniyor' -Completed
foreach ($d in (Join-Path $Hedef 'config'), $Hedef) { if ((Test-Path $d) -and -not (Get-ChildItem $d -Force)) { Remove-Item $d -Force -ErrorAction SilentlyContinue } }   # yalnız boşsa
$kalan = @($ogeler | Where-Object { Test-Path -LiteralPath $_.FullName })
if ($kullanici.Count) { Bilgi "Size ait olduğu için bırakılanlar: $(($kullanici | ForEach-Object { $_.Name }) -join ', ')" }
Bilgi ("Silme {0:N0} sn sürdü." -f ((Get-Date) - $s).TotalSeconds)

Adim 4 'Sonuç' 'anında'
if ($kalan.Count) { Mesaj "Bazı dosyalar silinemedi (açık olabilir): $($kalan.Count) öğe.`n`n$Hedef`n`nBilgisayarı yeniden başlattıktan sonra bu klasörü elle silebilirsiniz." 'Warning'; Bitir 1 }
Mesaj ("ThermalReporter kaldırıldı." + $(if ($AyarSakla) { "`n`nAyarlar, sıcaklık sınırları ve analiz önbelleği saklandı:`n$Hedef" } else { '' }) +
    $(if ($kullanici.Count) { "`n`nKlasördeki size ait öğelere dokunulmadı: $((@($kullanici | ForEach-Object { $_.Name }) | Select-Object -First 8) -join ', ')`n$Hedef" } else { '' }) + "`n`nOrtak klasördeki kayıtlar ve raporlar yerinde duruyor.")
Bitir 0
