# Fluke Reporter kurulum sihirbazı (Fluke_Reporter_Kurulum.cmd çağırır).
# Programı bu bilgisayarın KENDİ diskine kurar; ortak klasörde yalnız arşiv, raporlar ve kayıtlar kalır.
# (Teşhis 15.12.2026: program ortak klasörden çalışınca paketlerin yüklenmesi dakikalar sürüyor, pencere açılmıyordu.)
# Yeniden çalıştırmak güvenlidir: var olan kurulumu günceller/onarır, ayarlara ve önbelleğe dokunmaz, hiçbir şey silmez.
# Ortak klasördeki programa ve başka bilgisayarlara dokunmaz.
param([string]$Hedef = '', [string]$Kaynak = '', [switch]$Sessiz, [switch]$OrtamAtla, [switch]$KisayolYok, [switch]$Acma, [switch]$GitYok)
$ErrorActionPreference = 'Continue'
$GITHUB = 'https://github.com/ufukzkn/Fluke-reporter.git'   # herkese açık repo (oturum gerekmez)
$MODELLER = @('models\runs\A_v12_tum\weights\best.pt', 'models\runs\A_v13L\weights\best.pt', 'models\runs\A_v15\weights\best.pt')
# Kaynak: başlatıcının (Fluke_Reporter_Kurulum.cmd) bulunduğu klasör ya da sihirbazın kendi klasörü (repodan çalıştırılınca).
# Program dosyaları GitHub'dan gelir (git ile ya da zip olarak); kaynak klasörden yalnız ek modeller ve arşiv önerisi alınır.
$kaynak = if ($Kaynak) { $Kaynak.TrimEnd('\') } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
$ZIP = 'https://github.com/ufukzkn/Fluke-reporter/archive/refs/heads/main.zip'
$kaynakProgram = Test-Path (Join-Path $kaynak 'arayuz.py')   # eski düzen: programın tam kopyası ortak klasörde
$env:GIT_TERMINAL_PROMPT = '0'; $env:GCM_INTERACTIVE = 'never'   # git şifre sormasın / pencere açmasın (takılıp kalmasın)
$sayac = 0
function Adim($m, $sure) { $script:sayac++; Write-Host ""; Write-Host "[$script:sayac/7] $m" -ForegroundColor Cyan -NoNewline; Write-Host "  (tahmini $sure)" -ForegroundColor DarkGray }
function Bilgi($m) { Write-Host "  $m" }
function Uyari($m) { Write-Host "  ! $m" -ForegroundColor Yellow }
function Sor($soru, $varsayilan) {
    if ($Sessiz) { Bilgi "$soru $varsayilan (varsayılan)"; return $varsayilan }
    $c = Read-Host "  $soru [Enter = $varsayilan]"
    if ([string]::IsNullOrWhiteSpace($c)) { return $varsayilan } else { return $c.Trim().Trim('"') }
}
# Sorular pencereyle sorulur (Evet/Hayır kutusu, Windows klasör seçme penceresi): yol yazmak gerekmez.
Add-Type -AssemblyName System.Windows.Forms
[System.Windows.Forms.Application]::EnableVisualStyles()
$sahip = New-Object System.Windows.Forms.Form -Property @{ TopMost = $true; ShowInTaskbar = $false; Width = 0; Height = 0; StartPosition = 'CenterScreen' }
function Evet($soru, $ayrinti = '') {
    if ($Sessiz) { return $true }
    Bilgi "Soru: $soru"
    $m = if ($ayrinti) { "$soru`n`n$ayrinti" } else { $soru }
    $c = [System.Windows.Forms.MessageBox]::Show($sahip, $m, 'Fluke Reporter kurulumu', 'YesNo', 'Question') -eq 'Yes'
    Bilgi ("  Cevap: " + $(if ($c) { 'Evet' } else { 'Hayır' })); return $c
}
function Mesaj($m, $tur = 'Information') { if (-not $Sessiz) { [void][System.Windows.Forms.MessageBox]::Show($sahip, $m, 'Fluke Reporter kurulumu', 'OK', $tur) } }
function KlasorSec($baslik, $baslangic) {
    # Windows Gezgini görünümlü klasör seçme penceresi (dosya penceresi klasör seçecek şekilde kullanılır)
    Bilgi "Klasör seçme penceresi açıldı: $baslik"
    $d = New-Object System.Windows.Forms.OpenFileDialog -Property @{ Title = $baslik; ValidateNames = $false; CheckFileExists = $false;
        CheckPathExists = $true; FileName = 'Bu klasörü seç'; Filter = 'Klasör|*.klasor' }
    if ($baslangic -and (Test-Path $baslangic)) { $d.InitialDirectory = $baslangic }
    if ($d.ShowDialog($sahip) -ne 'OK') { Bilgi "  Vazgeçildi."; return $null }
    $y = Split-Path $d.FileName -Parent; Bilgi "  Seçilen: $y"; return $y
}
function AgYolu($p) { if ($p -like '\\*') { return $true }; try { return ([IO.DriveInfo]$p.Substring(0, 3)).DriveType -eq 'Network' } catch { return $false } }
function YazJson($f, $o) { [IO.File]::WriteAllText($f, ($o | ConvertTo-Json -Depth 5), (New-Object Text.UTF8Encoding $false)) }
$t0 = Get-Date

Write-Host "FLUKE REPORTER KURULUM SİHİRBAZI" -ForegroundColor Green
Write-Host "Program bu bilgisayarın kendi diskine kurulur; raporlar ve kayıtlar yine ortak klasörde kalır."

Adim "Kaynak" "anında"
Bilgi "Başlatıldığı yer: $kaynak $(if (AgYolu $kaynak) { '(ağ klasörü)' } else { '(yerel disk)' })"
Bilgi "Bilgisayar: $env:COMPUTERNAME | kullanıcı: $env:USERNAME"
$git = (-not $GitYok) -and [bool](Get-Command git -ErrorAction SilentlyContinue)   # -GitYok: git olmayan bilgisayarı denemek için
if (-not $git -and -not $GitYok -and (Get-Command winget -ErrorAction SilentlyContinue)) {
    Bilgi "git yok: kuruluyor (programın kendi içinden güncellenmesini sağlar; ~60 MB, 1-3 dk). Olmazsa program zip olarak kurulur."
    if ($true) {
        winget install -e --id Git.Git --silent --accept-source-agreements --accept-package-agreements
        $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
        foreach ($d in "$env:ProgramFiles\Git\cmd", "$env:LOCALAPPDATA\Programs\Git\cmd") { if (Test-Path $d) { $env:Path += ";$d" } }
        $git = [bool](Get-Command git -ErrorAction SilentlyContinue)
        if ($git) { Bilgi "git kuruldu." } else { Uyari "git kurulamadı (yönetici izni gerekebilir); program zip olarak kurulacak." }
    }
}
Bilgi ("git: " + $(if ($git) { 'var (en güncel sürüm GitHub''dan, olmazsa bu klasörden alınır)' } else { 'yok (program dosyaları bu klasörden kopyalanacak)' }))

Adim "Kurulum yeri" "anında"
$varsay = Join-Path $env:USERPROFILE 'FlukeReporter'
# Bu bilgisayarda zaten kurulu mu? (varsayılan yer ya da masaüstü/Başlat kısayolunun gösterdiği yerel klasör)
$guncelle = $false
if (-not $Hedef) {
    $wsh = New-Object -ComObject WScript.Shell
    $kl = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) | Where-Object { $_ }
    $adaylar = @($varsay) + @($kl | ForEach-Object { (Join-Path $_ 'Fluke Reporter.lnk'), (Join-Path $_ 'Fluke Reporter\Fluke Reporter.lnk') } |
        Where-Object { Test-Path $_ } | ForEach-Object { try { $wsh.CreateShortcut($_).WorkingDirectory } catch {} })
    $mevcut = $adaylar | Where-Object { $_ -and -not (AgYolu $_) -and (Test-Path (Join-Path $_ 'arayuz.py')) -and (Test-Path (Join-Path $_ '.venv-ml')) } | Select-Object -First 1
    if ($mevcut) {
        Bilgi "Bu bilgisayarda kurulum bulundu: $mevcut"
        if (Evet "Fluke Reporter bu bilgisayarda zaten kurulu:`n`n$mevcut`n`nEn güncel sürüme güncellensin mi?" "Ayarlarınız, önbellek ve raporlar korunur. Hayır derseniz başka bir yere yeni kurulum yapabilirsiniz.") {
            $Hedef = $mevcut; $guncelle = $true
        }
    }
}
if (-not $Hedef) {
    $Hedef = $varsay
    if (-not $Sessiz -and -not (Evet "Program şu klasöre kurulacak:`n`n$varsay`n`nUygun mu?" "Hayır derseniz başka bir klasör seçebilirsiniz (içinde 'FlukeReporter' klasörü açılır).")) {
        $sec = KlasorSec 'Programın kurulacağı yeri seçin (içinde FlukeReporter klasörü açılır)' $env:USERPROFILE
        if (-not $sec) { Mesaj 'Kurulum iptal edildi.'; exit 1 }
        $Hedef = if ((Split-Path $sec -Leaf) -eq 'FlukeReporter') { $sec } else { Join-Path $sec 'FlukeReporter' }
    }
}
$Hedef = [IO.Path]::GetFullPath($Hedef)
if ($Hedef.TrimEnd('\') -ieq $kaynak.TrimEnd('\')) { Write-Host "  Kurulum yeri sihirbazın kendi klasörü olamaz." -ForegroundColor Red; exit 1 }
if (AgYolu $Hedef) { Uyari "Seçilen yer bir ağ klasörü; program yavaş açılır."; if (-not (Evet "Seçilen yer bir ağ klasörü; program buradan çok yavaş açılır. Bilgisayarın kendi diski (C:) önerilir.`n`nYine de buraya kurulsun mu?")) { exit 1 } }
$var = Test-Path (Join-Path $Hedef 'arayuz.py')
if ($var) {   # açık program / süren toplu üretim: güncellemeden önce
    $calisan = Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -and $_.CommandLine.Contains($Hedef) }
    if ($calisan | Where-Object { $_.CommandLine -match 'toplu_rapor\.py|--isci-modu' }) {
        Mesaj "Bu bilgisayarda toplu rapor üretimi sürüyor.`n`nÜretim bitince bu dosyayı yeniden çalıştırın (yarıda kesilmesin diye güncelleme yapılmadı)." 'Warning'; exit 1
    }
    $arayuz = $calisan | Where-Object { $_.CommandLine -match 'arayuz\.py' }
    if ($arayuz) {
        if (Evet "Fluke Reporter şu an açık.`n`nGüncelleme için program kapatılsın mı?" "Kaydedilmemiş bir şey yoktur; güncelleme bitince yeniden açabilirsiniz.") {
            $arayuz | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; Start-Sleep 2; Bilgi "Açık program kapatıldı."
        } else { Mesaj 'Güncelleme yapılmadı. Programı kapatıp yeniden deneyin.'; exit 1 }
    }
}
Bilgi ($(if ($var) { "Bu yerde kurulum var: güncellenecek/onarılacak (ayarlar ve önbellek korunur)." } else { "Yeni kurulum: $Hedef" }))
New-Item -ItemType Directory -Force $Hedef | Out-Null

Adim "Program dosyaları" "git ile 10 sn - 2 dk; kopyalamayla ağ hızına göre 10 sn - 3 dk"
$yontem = ''
if ($git -and (Test-Path (Join-Path $Hedef '.git'))) {
    Bilgi "git ile güncelleniyor..."
    git -C $Hedef pull --ff-only
    if ($LASTEXITCODE -eq 0) { $yontem = 'git (güncellendi)' } else { Uyari "git güncellemesi olmadı (GitHub erişimi/oturumu yok olabilir); dosyalar bu klasörden kopyalanacak." }
} elseif ($git -and -not (Get-ChildItem $Hedef -Force | Where-Object { $_.Name -notin @('ciktilar') } | Select-Object -First 1)) {
    $gecici = Join-Path $Hedef '_klon'
    Bilgi "GitHub'dan en güncel sürüm indiriliyor..."
    git clone --progress $GITHUB $gecici
    if ($LASTEXITCODE -ne 0 -and $kaynakProgram -and (Test-Path (Join-Path $kaynak '.git'))) {
        Uyari "GitHub'a erişilemedi (bu bilgisayarda GitHub oturumu yok olabilir); ortak klasördeki sürüm alınıyor..."
        Remove-Item -Recurse -Force $gecici -ErrorAction SilentlyContinue
        git clone --progress $kaynak $gecici
        # origin ortak klasör kalır: uygulamadaki Güncelle, GitHub oturumu olmadan ortak klasördeki sürümü çeker
        if ($LASTEXITCODE -eq 0) { git -C $gecici remote add github $GITHUB 2>$null; $yontem = 'git (ortak klasörden; güncellemeler de oradan)' }
    } elseif ($LASTEXITCODE -eq 0) { $yontem = 'git (GitHub)' }
    if ($yontem) { Get-ChildItem $gecici -Force | Move-Item -Destination $Hedef -Force; Remove-Item -Recurse -Force $gecici }
    else { Remove-Item -Recurse -Force $gecici -ErrorAction SilentlyContinue }
}
$kopyaKaynagi = $kaynak
if (-not $yontem) {   # git yok ya da GitHub'dan klonlanamadı: GitHub'dan zip olarak indir
    $zipDosya = Join-Path $env:TEMP 'fluke_reporter_main.zip'; $zipKlasor = Join-Path $env:TEMP 'fluke_reporter_main'
    Bilgi "GitHub'dan zip olarak indiriliyor (~70 MB; ağ hızına göre 10 sn - 3 dk)..."
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $ProgressPreference = 'SilentlyContinue'
        Invoke-WebRequest -UseBasicParsing $ZIP -OutFile $zipDosya
        Remove-Item -Recurse -Force $zipKlasor -ErrorAction SilentlyContinue
        Expand-Archive $zipDosya $zipKlasor -Force
        $kopyaKaynagi = (Get-ChildItem $zipKlasor -Directory | Select-Object -First 1).FullName
        Bilgi ("İndirildi: {0:N0} MB" -f ((Get-Item $zipDosya).Length / 1MB))
    } catch { Uyari "GitHub'dan indirilemedi: $($_.Exception.Message)"; if (-not $kaynakProgram) { Write-Host "  Program dosyaları alınamadı." -ForegroundColor Red; exit 1 } }
}
if (-not $yontem) {
    Bilgi "Program dosyaları kuruluyor (etiket, test ve geçici klasörler hariç)..."
    $s = Get-Date
    robocopy $kopyaKaynagi $Hedef /E /R:2 /W:2 /NFL /NDL /NP /NJH /NJS `
        /XD .venv .venv-ml .venv-ls venv ciktilar teshis models __pycache__ labelstudio_data data captures outputs RAPORLAR upload prelabels labels tests _klon .git `
        /XF *.lnk kurulum_bilgisi.json *.log | Out-Null
    $kod = $LASTEXITCODE
    $boy = (Get-ChildItem $Hedef -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object Length -Sum)
    Bilgi ("Kopyalandı: {0} dosya, {1:N0} MB, {2:N0} sn" -f $boy.Count, ($boy.Sum / 1MB), ((Get-Date) - $s).TotalSeconds)
    $LASTEXITCODE = $kod
    if ($LASTEXITCODE -ge 8) { Write-Host "  Kopyalama başarısız (robocopy kodu $LASTEXITCODE)." -ForegroundColor Red; exit 1 }
    $yontem = $(if ($kopyaKaynagi -eq $kaynak) { 'kopya (' + $kaynak + ')' } else { 'zip (GitHub)' })
    if ($kopyaKaynagi -ne $kaynak) { Remove-Item -Recurse -Force $zipKlasor, $zipDosya -ErrorAction SilentlyContinue }
}
$surum = ''
if ($git -and (Test-Path (Join-Path $Hedef '.git'))) { $surum = (git -C $Hedef log -1 --format='%h - %cd' --date=format:'%d.%m.%Y %H:%M') }
elseif ($git -and (Test-Path (Join-Path $kaynak '.git'))) { $surum = (git -C $kaynak log -1 --format='%h - %cd' --date=format:'%d.%m.%Y %H:%M') + ' (kopya)' }
else { $surum = 'kopya ' + (Get-Date -Format 'dd.MM.yyyy HH:mm') }
Bilgi "Yöntem: $yontem | sürüm: $surum"
YazJson (Join-Path $Hedef 'kurulum_bilgisi.json') ([ordered]@{ surum = $surum; yontem = $yontem; kaynak = $kaynak; kurulum = (Get-Date -Format 'dd.MM.yyyy HH:mm'); pc = $env:COMPUTERNAME; kullanici = $env:USERNAME })

Adim "Model dosyaları" "her biri ~19 MB; ağdan 2-20 sn"
$modelVar = $false
foreach ($m in $MODELLER) {
    $k = Join-Path $kaynak $m; $h = Join-Path $Hedef $m
    if (-not (Test-Path $k) -and (Test-Path $h)) { Bilgi "Hazır: $m"; $modelVar = $true; continue }
    if (-not (Test-Path $k)) { if ($m -eq $MODELLER[0] -and -not (Test-Path $h)) { Uyari "Ana model bu klasörde yok: $m (tam tarama çalışmaz; hızlı tarama çalışır)." }; continue }
    if ((Test-Path $h) -and (Get-Item $h).Length -eq (Get-Item $k).Length) { Bilgi "Hazır: $m"; $modelVar = $true; continue }
    New-Item -ItemType Directory -Force (Split-Path $h) | Out-Null
    $s = Get-Date; Copy-Item $k $h -Force
    Bilgi ("Kopyalandı: $m ({0:N1} MB, {1:N1} sn)" -f ((Get-Item $h).Length / 1MB), ((Get-Date) - $s).TotalSeconds); $modelVar = $true
}
if (-not $modelVar -and (Test-Path (Join-Path $Hedef $MODELLER[0]))) { $modelVar = $true }

Adim "Python ortamı ve paketler" "ilk kurulumda 5-20 dk (torch ~200 MB indirilir); kuruluysa 10-30 sn"
if ($OrtamAtla) { Bilgi "Atlandı (-OrtamAtla)." }
else {
    Bilgi "Kur.ps1 çalıştırılıyor; her adımı aşağıda görünür, pencereyi kapatmayın..."
    powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Hedef 'Kur.ps1') -KisayolYok
    if ($LASTEXITCODE) { Write-Host "  Python ortamı kurulamadı; yukarıdaki hataya bakın. Sihirbazı yeniden çalıştırabilirsiniz (kaldığı yerden sürer)." -ForegroundColor Red; Mesaj "Kurulum tamamlanamadı (Python paketleri kurulamadı).`n`nSiyah penceredeki hatayı kaydedip yeniden deneyin; kaldığı yerden sürer." 'Error'; exit 1 }
}

Adim "Ayarlar (arşiv ve rapor klasörü)" "anında"
$af = Join-Path $Hedef 'ciktilar\_ayarlar.json'
$ayar = [ordered]@{}
if (Test-Path $af) { try { (Get-Content $af -Raw -Encoding UTF8 | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $ayar[$_.Name] = $_.Value } } catch {} }
if ($ayar['arsiv']) { Bilgi "Kayıtlı arşiv korunuyor: $($ayar['arsiv'])" }
else {
    $oneri = ''
    $ka = Join-Path $kaynak 'ciktilar\_ayarlar.json'
    if (Test-Path $ka) { try { $oneri = (Get-Content $ka -Raw -Encoding UTF8 | ConvertFrom-Json).arsiv } catch {} }
    if (-not $oneri) {   # sihirbaz ortak klasördeyse yanındaki "2026 KAYITLARI" gibi klasör
        $oneri = @($kaynak, (Split-Path $kaynak)) | ForEach-Object { Get-ChildItem $_ -Directory -ErrorAction SilentlyContinue } | Where-Object { $_.Name -match '^\d{4} KAYITLARI$' } |
                 Sort-Object Name | Select-Object -Last 1 | ForEach-Object { $_.FullName }
    }
    if ($oneri) {
        $c = if (Evet "Termal kayıt (arşiv) klasörü bulundu:`n`n$oneri`n`nBu klasör kullanılsın mı?" "Raporlar bu klasörün içindeki RAPORLAR'a yazılır. Hayır derseniz kendiniz seçebilirsiniz.") { $oneri } else { KlasorSec 'Termal kayıt (arşiv) klasörünü seçin (ör. 2026 KAYITLARI)' (Split-Path $oneri) }
    } elseif (-not $Sessiz -and (Evet "Termal kayıtların (arşivin) bulunduğu klasörü şimdi seçmek ister misiniz?" "Örneğin '2026 KAYITLARI'. Sonra programın Ayarlar sekmesinden de seçebilirsiniz.")) {
        $c = KlasorSec 'Termal kayıt (arşiv) klasörünü seçin (ör. 2026 KAYITLARI)' $kaynak
    } else { $c = $null }
    if ($c -and (Test-Path $c)) { $ayar['arsiv'] = $c; Bilgi "Arşiv: $c (raporlar varsayılan olarak içindeki RAPORLAR'a yazılır)" }
    else { Bilgi "Arşiv klasörü programın Ayarlar sekmesinden seçilir." }
    if ($ayar.Count) { New-Item -ItemType Directory -Force (Split-Path $af) | Out-Null; YazJson $af $ayar }
}

Adim "Kısayollar" "anında"
if ($KisayolYok) { Bilgi "Atlandı (-KisayolYok)." }
else {
    $w = New-Object -ComObject WScript.Shell
    $yerler = @($Hedef)
    $msk = [Environment]::GetFolderPath('Desktop'); $bas = Join-Path ([Environment]::GetFolderPath('Programs')) 'Fluke Reporter'
    $eski = Join-Path $msk 'Fluke Reporter.lnk'
    if (Test-Path $eski) { $o = $w.CreateShortcut($eski).TargetPath; Bilgi "Masaüstündeki mevcut kısayol: $o (yenisiyle değiştirilecek)" }
    if ($guncelle) {   # güncellemede soru yok: var olan kısayollar yenilenir
        if (Test-Path $eski) { $yerler += $msk }
        if (Test-Path (Join-Path $bas 'Fluke Reporter.lnk')) { $yerler += $bas }
    } else {
    if (Evet "Masaüstüne 'Fluke Reporter' kısayolu konsun mu?") { $yerler += $msk }
    if (Evet "Başlat menüsüne 'Fluke Reporter' eklensin mi?") { New-Item -ItemType Directory -Force $bas | Out-Null; $yerler += $bas }
    }
    foreach ($d in $yerler) {
        $s = $w.CreateShortcut((Join-Path $d 'Fluke Reporter.lnk'))
        $s.TargetPath = Join-Path $Hedef '.venv-ml\Scripts\pythonw.exe'; $s.Arguments = '-X utf8 arayuz.py'
        $s.WorkingDirectory = $Hedef; $s.IconLocation = (Join-Path $Hedef 'assets\fluke_reporter.ico') + ',0'; $s.Save()
        Bilgi "Kısayol: $(Join-Path $d 'Fluke Reporter.lnk')"
    }
}

Write-Host ""
Write-Host ("Kurulum tamam ({0:N0} sn). Program: {1}" -f ((Get-Date) - $t0).TotalSeconds, $Hedef) -ForegroundColor Green
if ($OrtamAtla -or $Acma -or -not (Test-Path (Join-Path $Hedef '.venv-ml\Scripts\pythonw.exe'))) { Mesaj "Fluke Reporter kurulumu tamamlandı.`n`nKonum: $Hedef" }
Bilgi "Güncellemek için: programdaki Güncelle düğmesi (git varsa) ya da ortak klasördeki 'Fluke_Reporter_Kurulum.cmd' yeniden çalıştırılır."
if ($kaynakProgram) { Bilgi "Ortak klasördeki program kopyasına dokunulmadı; herkes yerel kurulum yapınca o klasör kaldırılabilir." }
if (-not $Acma -and -not $OrtamAtla -and (Test-Path (Join-Path $Hedef '.venv-ml\Scripts\pythonw.exe')) -and (Evet "Fluke Reporter $(if ($guncelle) { 'güncellendi' } else { 'kurulumu tamamlandı' }).`n`nProgram şimdi açılsın mı?" "Sonra masaüstündeki 'Fluke Reporter' kısayoluyla açabilirsiniz.")) {
    Start-Process (Join-Path $Hedef '.venv-ml\Scripts\pythonw.exe') -ArgumentList '-X', 'utf8', 'arayuz.py' -WorkingDirectory $Hedef
}
