# ThermalReporter kaldırma (ThermalReporter_Kaldir.cmd çağırır; Windows Ayarlar > Uygulamalar da onu çalıştırır).
# Yalnız kurulum sihirbazıyla kurulmuş klasörü kaldırır (kurulum_bilgisi.json olmalı): geliştirme kopyasına ve ortak
# klasöre dokunmaz. Ortak klasördeki termal kayıtlar ve raporlar silinmez. Klasörde yalnız programın kendi dosyaları silinir:
# içine sonradan konmuş klasör ve dosyalar (ör. termal arşiv) yerinde kalır ve sonunda listelenir.
# Neyin silineceği pencerede tek tek seçilir; kutular boş gelir (yalnız program silinir). -ArsivSil: klasördeki kullanıcı dosyaları da.
param([string]$Hedef = '', [switch]$Sessiz, [switch]$AyarSakla, [switch]$RaporSakla, [switch]$ArsivSil, [string]$Goruntu = '')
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
# Yalnız programın kendi öğeleri; tanınmayan her şey kullanıcınındır
$klasorler = 'ciktilar', 'assets', 'config', 'data', 'dist', 'docs', 'labels', 'models', 'runs', 'tests', 'tools', '__pycache__', '.venv-ml', '.venv', '.git', '.github', '.claude'
$adlar = 'SURUM', 'PAKET.txt', 'requirements.txt', 'kurulum_bilgisi.json', '.gitignore', '.gitattributes'
$uzantilar = '.py', '.pyc', '.cmd', '.ps1', '.md', '.html', '.lnk', '.log'
function KullaniciVar($d) {   # program klasörünün içine konmuş termal kayıt (yerel kopya olan ciktilar dışında)
    foreach ($f in [IO.Directory]::EnumerateFiles($d, '*.is2', 'AllDirectories')) { return $true }; return $false
}
function BagMi($o) { [bool]($o.Attributes -band [IO.FileAttributes]::ReparsePoint) }
$kullanici = @(foreach ($o in Get-ChildItem $Hedef -Force) {
    if (-not $o.PSIsContainer) { if ($adlar -notcontains $o.Name -and $uzantilar -notcontains $o.Extension) { $o }; continue }
    if ($klasorler -notcontains $o.Name) { $o; continue }
    if (-not (BagMi $o) -and $o.Name -notin 'ciktilar', '.venv-ml', '.git') { $dolu = $true; try { $dolu = KullaniciVar $o.FullName } catch {}; if ($dolu) { $o } }
})
$raporlar = @(Get-ChildItem (Join-Path $Hedef 'ciktilar\*\rapor.json') -ErrorAction SilentlyContinue | ForEach-Object { $_.Directory })
$raporSay = $raporlar.Count
$bolunen = Get-Item (Join-Path $Hedef 'ciktilar\Klasör raporları') -ErrorAction SilentlyContinue   # "klasörlere göre ayrı raporlar": içinde rapor.json yok, PDF/Excel var
if ($bolunen) { $bd = @(Get-ChildItem $bolunen.FullName -Recurse -File -ErrorAction SilentlyContinue | Where-Object { $_.Extension -in '.pdf', '.xlsx' } | ForEach-Object { $_.DirectoryName } | Select-Object -Unique).Count; $raporlar += $bolunen; $raporSay += [Math]::Max($bd, 1) }
$ayarSil = -not $AyarSakla; $raporSil = -not ($AyarSakla -or $RaporSakla)
function KaldirmaFormu {
    $f = New-Object System.Windows.Forms.Form -Property @{ Text = $B; Width = 640; Height = 430; StartPosition = 'CenterScreen'; FormBorderStyle = 'FixedDialog'; MaximizeBox = $false; MinimizeBox = $false; TopMost = $true; Font = New-Object System.Drawing.Font('Segoe UI', 9) }
    $ico = Join-Path $Hedef 'assets\fluke_reporter.ico'; if (Test-Path $ico) { try { $f.Icon = New-Object System.Drawing.Icon $ico } catch {} }
    function E($t, $x, $y, $w, $h = 20, $renk = '') { $l = New-Object System.Windows.Forms.Label -Property @{ Text = $t; Left = $x; Top = $y; Width = $w; Height = $h; UseMnemonic = $false }; if ($renk) { $l.ForeColor = $renk }; $f.Controls.Add($l); $l }
    function K($t, $y, $acik = $true) { $c = New-Object System.Windows.Forms.CheckBox -Property @{ Text = $t; Left = 20; Top = $y; Width = 590; Enabled = $acik; UseMnemonic = $false }; $f.Controls.Add($c); $c }
    $b0 = E 'ThermalReporter bu bilgisayardan kaldırılacak' 20 15 590 26; $b0.Font = New-Object System.Drawing.Font('Segoe UI', 11, [System.Drawing.FontStyle]::Bold)
    [void](E $Hedef 20 43 590)
    $c0 = K 'Program dosyaları ve Python paketleri' 75 $false; $c0.Checked = $true
    [void](E 'Bunlar da silinsin (işaretlemediğiniz yerinde kalır):' 20 110 590)
    $c1 = K 'Ayarlarım, sıcaklık sınırlarım ve analiz önbelleği' 134
    $c2 = K $(if ($raporlar.Count) { "Bu bilgisayarda üretilmiş raporlar ($raporSay rapor)" } else { 'Bu bilgisayarda üretilmiş raporlar (yok)' }) 162 ([bool]$raporlar.Count)
    $c3 = K $(if ($kullanici.Count) { 'Bu klasöre konmuş termal arşiv ve öteki dosyalarım' } else { 'Bu klasöre konmuş termal arşiv ve öteki dosyalarım (yok)' }) 190 ([bool]$kullanici.Count)
    if ($kullanici.Count) { [void](E ('İçindekiler: ' + ((@($kullanici | ForEach-Object { $_.Name }) | Select-Object -First 5) -join ', ') + $(if ($kullanici.Count -gt 5) { " ve $($kullanici.Count - 5) öğe daha" })) 38 215 570 36 'DimGray') }
    [void](E "Başka yerdeki arşive (ağ ya da ortak klasör) ve oradaki raporlara hiçbir durumda dokunulmaz." 20 268 590)
    $ok = New-Object System.Windows.Forms.Button -Property @{ Left = 420; Top = 345; Width = 90; Height = 30; Text = 'Kaldır'; DialogResult = 'OK' }
    $ip = New-Object System.Windows.Forms.Button -Property @{ Left = 515; Top = 345; Width = 90; Height = 30; Text = 'Vazgeç'; DialogResult = 'Cancel' }
    $f.Controls.AddRange(@($ok, $ip)); $f.CancelButton = $ip; $f.ActiveControl = $ip   # Enter yanlışlıkla kaldırmasın
    if ($Goruntu) { $f.StartPosition = 'Manual'; $f.Left = -4000; $f.ShowInTaskbar = $false; $f.Show(); $f.Refresh(); $bm = New-Object System.Drawing.Bitmap $f.Width, $f.Height; $f.DrawToBitmap($bm, (New-Object System.Drawing.Rectangle 0, 0, $f.Width, $f.Height)); $bm.Save($Goruntu); $f.Close(); return $null }   # deneme: pencereyi göstermeden resmi
    while ($true) {
        if ($f.ShowDialog() -ne 'OK') { return $null }
        if ($c3.Checked) {   # geri dönüşü olmayan seçim: kaç çekim olduğu yazılıp bir kez daha sorulur
            $n = 0; foreach ($o in $kullanici) { if ($o.PSIsContainer -and -not (BagMi $o)) { $n += @(Get-ChildItem $o.FullName -Recurse -File -Filter *.is2 -ErrorAction SilentlyContinue).Count } elseif ($o.Extension -eq '.is2') { $n++ } }
            if ([System.Windows.Forms.MessageBox]::Show($f, "Bu klasördeki $($kullanici.Count) öğe KALICI olarak silinecek; içlerinde $n termal çekim var. Geri alınamaz.`n`nYedeğiniz olduğundan emin misiniz?", $B, 'YesNo', 'Warning', 'Button2') -ne 'Yes') { $c3.Checked = $false; continue }
        }
        return @{ ayar = $c1.Checked; rapor = $c2.Checked; arsiv = $c3.Checked }
    }
}
if (-not $Sessiz) {
    $sec = KaldirmaFormu
    if (-not $sec) { Bilgi "Vazgeçildi."; exit 1 }
    $ayarSil = $sec.ayar; $raporSil = $sec.rapor; $ArsivSil = $sec.arsiv
}

Adim 1 'Açık program ve süren işler' 'anında'
$calisan = Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -match '(arayuz|toplu_rapor|fluke_rapor|konsolsuz)\.py' -and $_.CommandLine.IndexOf($Hedef.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase) -ge 0 }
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
$ogeler = @(); $kAd = @($kullanici | ForEach-Object { $_.Name })
foreach ($o in Get-ChildItem $Hedef -Force) {
    if ($kAd -contains $o.Name) { if ($ArsivSil) { $ogeler += $o }; continue }
    if ($o.PSIsContainer) {
        if ($o.Name -eq 'ciktilar' -and -not ($ayarSil -and $raporSil)) {   # ayar/önbellek ile raporlar aynı klasörde, ayrı seçilir
            $rAd = @($raporlar | ForEach-Object { $_.Name })
            $ogeler += Get-ChildItem $o.FullName -Force | Where-Object { if ($rAd -contains $_.Name) { $raporSil } else { $ayarSil } }; continue
        }
        if (-not $ayarSil -and $o.Name -eq 'config') { $ogeler += Get-ChildItem $o.FullName -Force | Where-Object { $_.Name -notin 'esik_kullanici.json', 'esik_tablolari.json' }; continue }
        $ogeler += $o
    } else { $ogeler += $o }
}
$n = 0
foreach ($o in $ogeler) {
    $n++; Write-Progress -Activity 'Siliniyor' -Status $o.Name -PercentComplete ($n * 100 / [Math]::Max($ogeler.Count, 1))
    Remove-Item $o.FullName -Recurse -Force -ErrorAction SilentlyContinue
}
Write-Progress -Activity 'Siliniyor' -Completed
foreach ($d in (Join-Path $Hedef 'config'), (Join-Path $Hedef 'ciktilar'), $Hedef) { if ((Test-Path $d) -and -not (Get-ChildItem $d -Force)) { Remove-Item $d -Force -ErrorAction SilentlyContinue } }   # yalnız boşsa
$kalan = @($ogeler | Where-Object { Test-Path -LiteralPath $_.FullName })
if ($ArsivSil) { $kullanici = @() }
if ($kullanici.Count) { Bilgi "Size ait olduğu için bırakılanlar: $(($kullanici | ForEach-Object { $_.Name }) -join ', ')" }
Bilgi ("Silme {0:N0} sn sürdü." -f ((Get-Date) - $s).TotalSeconds)

Adim 4 'Sonuç' 'anında'
if ($kalan.Count) { Mesaj "Bazı dosyalar silinemedi (açık olabilir): $($kalan.Count) öğe.`n`n$Hedef`n`nBilgisayarı yeniden başlattıktan sonra bu klasörü elle silebilirsiniz." 'Warning'; Bitir 1 }
Mesaj ("ThermalReporter kaldırıldı." + $(if (-not $ayarSil) { "`n`nAyarlar, sıcaklık sınırları ve analiz önbelleği saklandı:`n$Hedef" } else { '' }) + $(if ($raporlar.Count -and -not $raporSil) { "`n`n$raporSay rapor saklandı:`n$(Join-Path $Hedef 'ciktilar')" } else { '' }) +
    $(if ($kullanici.Count) { "`n`nKlasördeki size ait öğelere dokunulmadı: $((@($kullanici | ForEach-Object { $_.Name }) | Select-Object -First 8) -join ', ')`n$Hedef" } else { '' }) + "`n`nOrtak klasördeki kayıtlar ve raporlar yerinde duruyor.")
Bitir 0
