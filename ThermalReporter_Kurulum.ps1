# ThermalReporter kurulum sihirbazı (ThermalReporter_Kurulum.cmd çağırır).
# Programı bu bilgisayarın KENDİ diskine kurar; ortak klasörde yalnız arşiv, raporlar ve kayıtlar kalır.
# (Teşhis 15.12.2026: program ortak klasörden çalışınca paketlerin yüklenmesi dakikalar sürüyor, pencere açılmıyordu.)
# Yeniden çalıştırmak güvenlidir: var olan kurulumu günceller/onarır, ayarlara ve önbelleğe dokunmaz, hiçbir şey silmez.
# Ortak klasördeki programa ve başka bilgisayarlara dokunmaz.
param([string]$Hedef = '', [string]$Kaynak = '', [switch]$Sessiz, [switch]$OrtamAtla, [switch]$KisayolYok, [switch]$Acma, [switch]$GitYok)
# -KisayolYok: kısayol ve Windows "Uygulamalar" kaydı yapılmaz (deneme kurulumları için)
$ErrorActionPreference = 'Continue'
$GITHUB = 'https://github.com/ufukzkn/Fluke-reporter.git'   # herkese açık repo (oturum gerekmez)
$MODELLER = @('models\runs\T_final\weights\last.pt', 'models\runs\T_final\weights\last.onnx', 'models\runs\T_tam\weights\last.pt', 'models\runs\S_tam_n640\weights\last.pt', 'models\runs\X_duz_n\weights\last.pt', 'models\sira_sayac.pt', 'models\runs\T_tam\weights\last.onnx', 'models\runs\S_tam_n640\weights\last.onnx', 'models\runs\X_duz_n\weights\last.onnx', 'models\sira_sayac.onnx', 'models\runs\A_v12_tum\weights\best.pt', 'models\runs\A_v13L\weights\best.pt', 'models\runs\A_v15\weights\best.pt')
# Kaynak: başlatıcının (ThermalReporter_Kurulum.cmd) bulunduğu klasör ya da sihirbazın kendi klasörü (repodan çalıştırılınca).
# Program dosyaları GitHub'dan gelir (git ile ya da zip olarak); kaynak klasörden yalnız ek modeller ve arşiv önerisi alınır.
$kaynak = if ($Kaynak) { [IO.Path]::GetFullPath($Kaynak).TrimEnd('\') } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
# Deponun adı değişirse yeni adres de denenir (depo.py ile aynı liste)
foreach ($d in $(if (Test-Path -LiteralPath (Join-Path $kaynak 'PAKET.txt')) { @() } else { @('Fluke-reporter', 'ThermalReporter') })) {   # sürüm paketinden kurulumda GitHub'a sorulmaz
    try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        [void](Invoke-WebRequest -UseBasicParsing -Method Head -TimeoutSec 15 "https://github.com/ufukzkn/$d"); $GITHUB = "https://github.com/ufukzkn/$d.git"; break } catch { }
}
$ZIP = $GITHUB -replace '\.git$', '/archive/refs/heads/main.zip'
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
    $c = [System.Windows.Forms.MessageBox]::Show($sahip, $m, 'ThermalReporter kurulumu', 'YesNo', 'Question') -eq 'Yes'
    Bilgi ("  Cevap: " + $(if ($c) { 'Evet' } else { 'Hayır' })); return $c
}
function Mesaj($m, $tur = 'Information') { if (-not $Sessiz) { [void][System.Windows.Forms.MessageBox]::Show($sahip, $m, 'ThermalReporter kurulumu', 'OK', $tur) } }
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
function ArsivOner {
    $o = ''
    $ka = Join-Path $kaynak 'ciktilar\_ayarlar.json'
    if (Test-Path $ka) { try { $o = (Get-Content $ka -Raw -Encoding UTF8 | ConvertFrom-Json).arsiv } catch {} }
    if (-not $o) {   # kurulum dosyası ortak klasördeyse yanındaki "2026 KAYITLARI" gibi klasör
        $o = @($kaynak, (Split-Path $kaynak), $(if ($paket -and (Split-Path $kaynak)) { Split-Path (Split-Path $kaynak) })) | Where-Object { $_ } | ForEach-Object { Get-ChildItem $_ -Directory -ErrorAction SilentlyContinue } | Where-Object { $_.Name -match '^\d{4} KAYITLARI$' } |
             Sort-Object Name | Select-Object -Last 1 | ForEach-Object { $_.FullName }
    }
    return $o
}
function KurulumFormu($yol, $arsiv) {
    # Alışılmış kurulum ekranı: yol kutusu + Gözat, arşiv kutusu + Gözat, seçenekler, Kur / İptal
    $f = New-Object System.Windows.Forms.Form -Property @{ Text = 'ThermalReporter kurulumu'; Width = 640; Height = 400; StartPosition = 'CenterScreen';
        FormBorderStyle = 'FixedDialog'; MaximizeBox = $false; MinimizeBox = $false; TopMost = $true; Font = New-Object System.Drawing.Font('Segoe UI', 9) }
    $ico = Join-Path $kaynak 'assets\fluke_reporter.ico'; if (Test-Path $ico) { try { $f.Icon = New-Object System.Drawing.Icon $ico } catch {} }
    function E($t, $x, $y, $w, $h = 20, $kalin = $false) { $l = New-Object System.Windows.Forms.Label -Property @{ Text = $t; Left = $x; Top = $y; Width = $w; Height = $h }
        if ($kalin) { $l.Font = New-Object System.Drawing.Font('Segoe UI', 11, [System.Drawing.FontStyle]::Bold) }; $f.Controls.Add($l); $l }
    [void](E 'ThermalReporter bu bilgisayara kurulacak' 20 15 580 26 $true)
    [void](E 'Program bu bilgisayarın kendi diskine kurulur; termal kayıtlar ve raporlar ortak klasörde kalır.' 20 42 590)
    [void](E 'Kurulum yeri' 20 75 300)
    $t1 = New-Object System.Windows.Forms.TextBox -Property @{ Left = 20; Top = 96; Width = 480; Text = $yol }; $f.Controls.Add($t1)
    $b1 = New-Object System.Windows.Forms.Button -Property @{ Left = 510; Top = 94; Width = 95; Height = 26; Text = 'Gözat...' }; $f.Controls.Add($b1)
    $alan = E '' 20 122 590
    $guncel = { try { $d = [IO.Path]::GetPathRoot($t1.Text); $b = (New-Object IO.DriveInfo $d).AvailableFreeSpace / 1GB
        $alan.Text = ('Gerekli alan: yaklaşık 1-4 GB (Python ve paketler)  ·  {0} sürücüsünde {1:N0} GB boş' -f $d.TrimEnd('\'), $b) } catch { $alan.Text = '' } }
    & $guncel; $t1.Add_TextChanged($guncel)
    $b1.Add_Click({ $s = KlasorSec 'Programın kurulacağı klasörü seçin (içinde ThermalReporter klasörü açılır)' (Split-Path $t1.Text)
        if ($s) { $t1.Text = $(if ((Split-Path $s -Leaf) -eq 'ThermalReporter') { $s } else { Join-Path $s 'ThermalReporter' }) } })
    [void](E 'Termal kayıt (arşiv) klasörü  (ör. 2026 KAYITLARI; boş bırakılırsa programın Ayarlar sekmesinden seçilir)' 20 155 590)
    $t2 = New-Object System.Windows.Forms.TextBox -Property @{ Left = 20; Top = 176; Width = 480; Text = $arsiv }; $f.Controls.Add($t2)
    $b2 = New-Object System.Windows.Forms.Button -Property @{ Left = 510; Top = 174; Width = 95; Height = 26; Text = 'Gözat...' }; $f.Controls.Add($b2)
    $b2.Add_Click({ $s = KlasorSec 'Termal kayıt (arşiv) klasörünü seçin (ör. 2026 KAYITLARI)' $(if ($t2.Text) { Split-Path $t2.Text } else { $kaynak }); if ($s) { $t2.Text = $s } })
    $c1 = New-Object System.Windows.Forms.CheckBox -Property @{ Left = 20; Top = 215; Width = 400; Text = 'Masaüstüne kısayol koy'; Checked = $true }
    $c2 = New-Object System.Windows.Forms.CheckBox -Property @{ Left = 20; Top = 240; Width = 400; Text = 'Başlat menüsüne ekle'; Checked = $true }
    $c3 = New-Object System.Windows.Forms.CheckBox -Property @{ Left = 20; Top = 265; Width = 400; Text = 'Kurulum bitince programı aç'; Checked = $true }
    $f.Controls.AddRange(@($c1, $c2, $c3))
    [void](E "İlk kurulum internet hızına göre 5-20 dakika sürer.`nİlerleme siyah pencerede görünür." 20 312 380 36)
    $ok = New-Object System.Windows.Forms.Button -Property @{ Left = 420; Top = 320; Width = 90; Height = 30; Text = 'Kur'; DialogResult = 'OK' }
    $ip = New-Object System.Windows.Forms.Button -Property @{ Left = 515; Top = 320; Width = 90; Height = 30; Text = 'İptal'; DialogResult = 'Cancel' }
    $f.Controls.AddRange(@($ok, $ip)); $f.AcceptButton = $ok; $f.CancelButton = $ip
    while ($true) {
        if ($f.ShowDialog() -ne 'OK') { return $null }
        $y = $t1.Text.Trim().Trim('"')
        if (-not $y -or -not [IO.Path]::IsPathRooted($y)) { [void][System.Windows.Forms.MessageBox]::Show($f, 'Geçerli bir kurulum yeri seçin.', 'ThermalReporter kurulumu'); continue }
        if ($y.TrimEnd('\') -ine $kaynak.TrimEnd('\') -and (Test-Path $y) -and (Get-ChildItem $y -Force | Select-Object -First 1) -and -not (Test-Path (Join-Path $y 'arayuz.py')) -and -not (Test-Path (Join-Path $y 'ciktilar\_ayarlar.json'))) {   # dolu klasör (ör. arşivin kendisi): program dosyaları karışmasın
            $t1.Text = Join-Path $y 'ThermalReporter'
            [void][System.Windows.Forms.MessageBox]::Show($f, "Seçilen klasörde başka dosyalar var:`n$y`n`nProgram karışmasın diye içinde ayrı bir klasör önerildi. Uygunsa yeniden Kur'a basın.", 'ThermalReporter kurulumu'); continue
        }
        if ((AgYolu $y) -and [System.Windows.Forms.MessageBox]::Show($f, "Seçilen yer bir ağ klasörü; program buradan çok yavaş açılır. Bilgisayarın kendi diski önerilir.`n`nYine de buraya kurulsun mu?", 'ThermalReporter kurulumu', 'YesNo', 'Warning') -ne 'Yes') { continue }
        $a = $t2.Text.Trim().Trim('"')
        if ($a -and -not (Test-Path $a)) { [void][System.Windows.Forms.MessageBox]::Show($f, "Arşiv klasörü bulunamadı:`n$a`n`nDüzeltin ya da boş bırakın.", 'ThermalReporter kurulumu'); continue }
        return @{ yol = $y; arsiv = $a; masaustu = $c1.Checked; baslat = $c2.Checked; ac = $c3.Checked }
    }
}
function YazJson($f, $o) { [IO.File]::WriteAllText($f, ($o | ConvertTo-Json -Depth 5), (New-Object Text.UTF8Encoding $false)) }
$t0 = Get-Date

Write-Host "THERMALREPORTER KURULUM SİHİRBAZI" -ForegroundColor Green
Write-Host "Program bu bilgisayarın kendi diskine kurulur; raporlar ve kayıtlar yine ortak klasörde kalır."

Adim "Kaynak" "anında"
Bilgi "Başlatıldığı yer: $kaynak $(if (AgYolu $kaynak) { '(ağ klasörü)' } else { '(yerel disk)' })"
Bilgi "Bilgisayar: $env:COMPUTERNAME | kullanıcı: $env:USERNAME"
# Sürüm paketi (tools\Surum_Paketi_Olustur.cmd; içinde PAKET.txt): program dosyaları yalnız bu klasörden kopyalanır,
# kurulumda GitHub'a gidilmez (GitHub'dan bağımsız dağıtım). git yine de kurulur: depo açıkken program içinden güncellenebilsin; kurulamazsa sorun değil.
$paket = Test-Path (Join-Path $kaynak 'PAKET.txt')
$paketAdi = $(if ($paket) { (Get-Content (Join-Path $kaynak 'PAKET.txt') -Raw).Trim() } else { '' })
if ($paket) { Bilgi "Sürüm paketi: $paketAdi (program dosyaları bu klasörden kopyalanır)" }
function GitBul {   # komut yolunda yoksa bilinen klasörlerde (yalnız bu oturumun yoluna eklenir; program da aynı yerlere bakar)
    if (Get-Command git -ErrorAction SilentlyContinue) { return $true }
    $adaylar = @("$env:ProgramFiles\Git\cmd", "${env:ProgramFiles(x86)}\Git\cmd", "$env:LOCALAPPDATA\Programs\Git\cmd") +
        @(Get-ChildItem "$env:LOCALAPPDATA\GitHubDesktop\app-*\resources\app\git\cmd" -Directory -ErrorAction SilentlyContinue |
          Sort-Object FullName -Descending | ForEach-Object { $_.FullName })
    foreach ($d in $adaylar) {
        if ($d -and (Test-Path (Join-Path $d 'git.exe'))) { $env:Path += ";$d"; Bilgi "git bulundu: $d"; return $true }
    }
    return $false
}
$git = (-not $GitYok) -and (GitBul)   # -GitYok: git olmayan bilgisayarı denemek için
if (-not $git -and -not $GitYok -and (Get-Command winget -ErrorAction SilentlyContinue)) {
    Bilgi "git yok: yalnız bu kullanıcı için kuruluyor (yönetici izni gerekmez; programın kendi içinden güncellenmesini sağlar; ~60 MB, 1-3 dk). Olmazsa kurulum yine sürer."
    if ($true) {
        winget install --id Git.Git -e --source winget --scope user --silent --accept-source-agreements --accept-package-agreements
        $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
        $git = GitBul
        if ($git) { Bilgi "git kuruldu." } else { Uyari "git kurulamadı (yönetici izni gerekebilir); kurulum git olmadan sürüyor." }
    }
}
if ($paket) { Bilgi ("git: " + $(if ($git) { 'var (GitHub açıkken program kendi içinden güncellenebilir)' } else { 'yok (yeni sürüm yine zip ile kurulur)' })); $git = $false }   # paketin dosyaları her zaman bu klasörden
else { Bilgi ("git: " + $(if ($git) { 'var (en güncel sürüm GitHub''dan, olmazsa bu klasörden alınır)' } else { 'yok (program dosyaları bu klasörden kopyalanacak)' })) }

Adim "Kurulum yeri" "anında"
# Varsayılan: %LOCALAPPDATA%\Programs\ThermalReporter (yönetici izni gerekmez, profille dolaşmaz; VS Code vb. kullanıcı kurulumlarının yeri)
$varsay = Join-Path $env:LOCALAPPDATA 'Programs\ThermalReporter'
if ($paket -and -not (AgYolu $kaynak)) { $varsay = $kaynak }   # sürüm paketi: program zip'in çıkarıldığı yerde kalır (ağ klasörüne çıkarıldıysa yukarıdaki yer)
$secim = @{ arsiv = ''; masaustu = $true; baslat = $true; ac = $true }
# Bu bilgisayarda zaten kurulu mu? (varsayılan yer ya da masaüstü/Başlat kısayolunun gösterdiği yerel klasör)
$guncelle = $false
if (-not $Hedef) {
    $wsh = New-Object -ComObject WScript.Shell
    $kl = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) | Where-Object { $_ }
    # Eski ad (Fluke Reporter) ile yapılmış kurulumlar da bulunur ve yerinde güncellenir
    $adaylar = @($varsay, (Join-Path $env:LOCALAPPDATA 'Programs\FlukeReporter'), (Join-Path $env:USERPROFILE 'FlukeReporter')) + @($kl | ForEach-Object { foreach ($ad in 'ThermalReporter', 'Fluke Reporter') { (Join-Path $_ "$ad.lnk"), (Join-Path $_ "$ad\$ad.lnk") } } |
        Where-Object { Test-Path $_ } | ForEach-Object { try { $wsh.CreateShortcut($_).WorkingDirectory } catch {} })
    $adaylar += "$((Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\FlukeReporter' -ErrorAction SilentlyContinue).InstallLocation)"   # kısayolu olmayan kurulum
    $mevcut = $adaylar | Where-Object { $_ -and -not (AgYolu $_) -and (Test-Path (Join-Path $_ 'arayuz.py')) -and (Test-Path (Join-Path $_ '.venv-ml')) } | Select-Object -First 1
    if ($mevcut) {
        Bilgi "Bu bilgisayarda kurulum bulundu: $mevcut"
        if (Evet "ThermalReporter bu bilgisayarda zaten kurulu:`n`n$mevcut`n`nEn güncel sürüme güncellensin mi?" "Ayarlarınız, önbellek ve raporlar korunur. Hayır derseniz başka bir yere yeni kurulum yapabilirsiniz.") {
            $Hedef = $mevcut; $guncelle = $true
        }
    }
}
if (-not $Hedef) {
    if ($Sessiz) { $Hedef = $varsay; $secim.arsiv = ArsivOner }
    else {
        Bilgi "Kurulum penceresi açıldı (yer, arşiv ve seçenekler)..."
        $secim = KurulumFormu $varsay (ArsivOner)
        if (-not $secim) { Bilgi "Kurulum iptal edildi."; exit 1 }
        $Hedef = $secim.yol
        Bilgi "Seçilen yer: $Hedef | arşiv: $(if ($secim.arsiv) { $secim.arsiv } else { '(sonra seçilecek)' })"
    }
} elseif (-not $guncelle) { $secim.arsiv = ArsivOner }
$Hedef = [IO.Path]::GetFullPath($Hedef)
$yerinde = $Hedef.TrimEnd('\') -ieq $kaynak.TrimEnd('\')   # kurulumun kendi içindeki kurulum dosyası (git'siz kurulumu güncelleme)
if ($yerinde -and -not $paket -and -not (Test-Path (Join-Path $Hedef '.venv-ml'))) { Write-Host "  Kurulum yeri kurulum dosyasının kendi klasörü olamaz." -ForegroundColor Red; exit 1 }
if (AgYolu $Hedef) { Uyari "Seçilen yer bir ağ klasörü; program yavaş açılır." }
$var = Test-Path (Join-Path $Hedef 'arayuz.py')
if ($var) {   # açık program / süren toplu üretim: güncellemeden önce
    $calisan = Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -and $_.CommandLine.IndexOf($Hedef.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase) -ge 0 }
    if ($calisan | Where-Object { $_.CommandLine -match 'toplu_rapor\.py|fluke_rapor\.py' }) {
        Mesaj "Bu bilgisayarda rapor üretimi sürüyor.`n`nÜretim bitince bu dosyayı yeniden çalıştırın (yarıda kesilmesin diye güncelleme yapılmadı)." 'Warning'; exit 1
    }
    $arayuz = $calisan | Where-Object { $_.CommandLine -match 'arayuz\.py' }
    if ($arayuz) {
        if (Evet "ThermalReporter şu an açık.`n`nGüncelleme için program kapatılsın mı?" "Kaydedilmemiş bir şey yoktur; güncelleme bitince yeniden açabilirsiniz.") {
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
    if ((git -C $Hedef remote get-url origin) -match '^https://github\.com/ufukzkn/(Fluke-reporter|ThermalReporter)(\.git)?$') { git -C $Hedef remote set-url origin $GITHUB }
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
if (-not $yontem -and -not $paket) {   # git yok ya da GitHub'dan klonlanamadı: GitHub'dan zip olarak indir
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
    } catch { Uyari "GitHub'dan indirilemedi: $($_.Exception.Message)"; if (-not $kaynakProgram -or $yerinde) { Write-Host "  Program dosyaları alınamadı." -ForegroundColor Red; exit 1 } }
}
if ($paket -and $yerinde) { $yontem = "sürüm paketi, çıkarıldığı yerde ($paketAdi)"; Bilgi 'Program dosyaları zaten yerinde; kopyalama gerekmiyor.' }
if (-not $yontem) {
    if ($paket -and (Test-Path (Join-Path $Hedef '.git'))) { Bilgi "Önceki kurulum git'le yapılmış; .git kalır; GitHub açıkken program içinden güncelleme sürer." }
    Bilgi "Program dosyaları kuruluyor (etiket, test ve geçici klasörler hariç)..."
    $s = Get-Date
    robocopy $kopyaKaynagi $Hedef /E /R:2 /W:2 /NFL /NDL /NP /NJH /NJS `
        /XD .venv .venv-ml .venv-ls venv ciktilar teshis models __pycache__ labelstudio_data data captures outputs RAPORLAR upload prelabels labels tests _klon .git `
        /XF *.lnk kurulum_bilgisi.json *.log SURUM PAKET.txt esik_kullanici.json esik_tablolari.json | Out-Null
    $kod = $LASTEXITCODE
    if ($kod -lt 8) { foreach ($f in 'SURUM', 'PAKET.txt') { $k = Join-Path $kopyaKaynagi $f; if (Test-Path -LiteralPath $k) { Copy-Item -LiteralPath $k (Join-Path $Hedef $f) -Force } } }   # en son: kopyalama yarım kalırsa sürüm yeni görünmesin
    $boy = (Get-ChildItem $Hedef -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object Length -Sum)
    Bilgi ("Kopyalandı: {0} dosya, {1:N0} MB, {2:N0} sn" -f $boy.Count, ($boy.Sum / 1MB), ((Get-Date) - $s).TotalSeconds)
    $LASTEXITCODE = $kod
    if ($LASTEXITCODE -ge 8) { Write-Host "  Kopyalama başarısız (robocopy kodu $LASTEXITCODE)." -ForegroundColor Red; exit 1 }
    $yontem = $(if ($paket) { "sürüm paketi ($paketAdi)" } elseif ($kopyaKaynagi -eq $kaynak) { 'kopya (' + $kaynak + ')' } else { 'zip (GitHub)' })
}
if (-not $paket) { Remove-Item (Join-Path $Hedef 'PAKET.txt') -Force -ErrorAction SilentlyContinue }   # önceden paketle kurulmuş, şimdi GitHub'dan: Güncelle yeniden çalışsın
$surum = ''
if ($paket) { $surum = "paket $paketAdi" }
elseif ($git -and (Test-Path (Join-Path $Hedef '.git'))) { $surum = (git -C $Hedef log -1 --format='%h - %cd' --date=format:'%d.%m.%Y %H:%M') }
elseif ($git -and (Test-Path (Join-Path $kaynak '.git'))) { $surum = (git -C $kaynak log -1 --format='%h - %cd' --date=format:'%d.%m.%Y %H:%M') + ' (kopya)' }
else { $surum = 'kopya ' + (Get-Date -Format 'dd.MM.yyyy HH:mm') }
Bilgi "Yöntem: $yontem | sürüm: $surum"
YazJson (Join-Path $Hedef 'kurulum_bilgisi.json') ([ordered]@{ surum = $surum; yontem = $yontem; kaynak = $kaynak; kurulum = (Get-Date -Format 'dd.MM.yyyy HH:mm'); pc = $env:COMPUTERNAME; kullanici = $env:USERNAME })

Adim "Model dosyaları" "2-19 MB; ağdan 2-20 sn"
$modelVar = $false
foreach ($m in $MODELLER) {
    $k = Join-Path $kaynak $m; $h = Join-Path $Hedef $m
    if ($kopyaKaynagi -ne $kaynak -and (Test-Path (Join-Path $kopyaKaynagi $m))) { $k = Join-Path $kopyaKaynagi $m }   # zip ile kurulum: programla gelen modeller zip'in içindedir
    if (-not (Test-Path $k) -and (Test-Path $h)) { Bilgi "Hazır: $m"; $modelVar = $true; continue }
    if (-not (Test-Path $k)) { if ($m -eq $MODELLER[0] -and -not (Test-Path $h)) { Uyari "Ana model bu klasörde yok: $m (tam tarama çalışmaz; hızlı tarama çalışır)." }; continue }
    if ((Test-Path $h) -and (Get-Item $h).Length -eq (Get-Item $k).Length -and (Get-FileHash $h).Hash -eq (Get-FileHash $k).Hash) {   # boyutu aynı, içeriği yeni model olabilir
        Bilgi "Hazır: $m"; $modelVar = $true; continue }
    New-Item -ItemType Directory -Force (Split-Path $h) | Out-Null
    $s = Get-Date; Copy-Item $k $h -Force
    Bilgi ("Kopyalandı: $m ({0:N1} MB, {1:N1} sn)" -f ((Get-Item $h).Length / 1MB), ((Get-Date) - $s).TotalSeconds); $modelVar = $true
}
if (-not $modelVar -and (Test-Path (Join-Path $Hedef $MODELLER[0]))) { $modelVar = $true }
if ($kopyaKaynagi -ne $kaynak) { Remove-Item -Recurse -Force $zipKlasor, $zipDosya -ErrorAction SilentlyContinue }

Adim "Python ortamı ve paketler" "ilk kurulumda 1-5 dk (yaklaşık 120 MB indirilir); kuruluysa 10-30 sn"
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
    $c = $secim.arsiv
    if ($c -and (Test-Path $c)) { $ayar['arsiv'] = $c; Bilgi "Arşiv: $c (raporlar varsayılan olarak içindeki RAPORLAR'a yazılır)" }
    else { Bilgi "Arşiv klasörü programın Ayarlar sekmesinden seçilir." }
    if ($ayar.Count) { New-Item -ItemType Directory -Force (Split-Path $af) | Out-Null; YazJson $af $ayar }
}

Adim "Kısayollar" "anında"
if ($KisayolYok) { Bilgi "Atlandı (-KisayolYok)." }
else {
    $w = New-Object -ComObject WScript.Shell
    $yerler = @($Hedef)
    $msk = [Environment]::GetFolderPath('Desktop'); $prg = [Environment]::GetFolderPath('Programs'); $bas = Join-Path $prg 'ThermalReporter'
    $eskiler = @((Join-Path $msk 'Fluke Reporter.lnk'), (Join-Path $prg 'Fluke Reporter\Fluke Reporter.lnk'), (Join-Path $Hedef 'Fluke Reporter.lnk')) | Where-Object { Test-Path $_ }   # programın eski adı
    if ($guncelle) {   # güncellemede soru yok: var olan kısayollar yenilenir
        if ((Test-Path (Join-Path $msk 'ThermalReporter.lnk')) -or $eskiler -contains (Join-Path $msk 'Fluke Reporter.lnk')) { $yerler += $msk }
        if ((Test-Path (Join-Path $bas 'ThermalReporter.lnk')) -or $eskiler -contains (Join-Path $prg 'Fluke Reporter\Fluke Reporter.lnk')) { $yerler += $bas }
    } else {
        if ($secim.masaustu) { $yerler += $msk }
        if ($secim.baslat) { $yerler += $bas }
    }
    foreach ($d in $yerler) {
        New-Item -ItemType Directory -Force $d | Out-Null
        $s = $w.CreateShortcut((Join-Path $d 'ThermalReporter.lnk'))
        $s.TargetPath = Join-Path $Hedef 'ThermalReporter.cmd'; $s.Arguments = ''; $s.WindowStyle = 7   # simge durumunda: konsol görünmez; "Dosya konumunu aç" program klasörünü gösterir
        $s.WorkingDirectory = $Hedef; $s.IconLocation = (Join-Path $Hedef 'assets\fluke_reporter.ico') + ',0'; $s.Save()
        Bilgi "Kısayol: $(Join-Path $d 'ThermalReporter.lnk')"
    }
    foreach ($l in $eskiler) {   # bu kurulumun eski adlı kısayolu: yenisi konduysa kaldırılır (iki kısayol kalmasın)
        $y = if ((Split-Path $l) -ieq (Join-Path $prg 'Fluke Reporter')) { $bas } else { Split-Path $l }
        if ($w.CreateShortcut($l).WorkingDirectory.TrimEnd('\') -ieq $Hedef.TrimEnd('\') -and (Test-Path (Join-Path $y 'ThermalReporter.lnk'))) { Remove-Item $l -Force; Bilgi "Eski adlı kısayol kaldırıldı: $l" }
    }
    $eb = Join-Path $prg 'Fluke Reporter'; if ((Test-Path $eb) -and -not (Get-ChildItem $eb -Force)) { Remove-Item $eb -Force }
    # Windows Ayarlar > Uygulamalar listesine kayıt (kullanıcıya özel; yönetici izni gerekmez): oradan da kaldırılabilir
    try {
        $rk = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\FlukeReporter'
        New-Item -Path $rk -Force | Out-Null
        $kb = [int]((Get-ChildItem $Hedef -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum / 1KB)
        $deg = [ordered]@{ DisplayName = 'ThermalReporter'; DisplayVersion = ($surum -split ' ')[0]; Publisher = 'ThermalReporter'; InstallLocation = $Hedef
            DisplayIcon = (Join-Path $Hedef 'assets\fluke_reporter.ico'); UninstallString = ('"' + (Join-Path $Hedef 'ThermalReporter_Kaldir.cmd') + '"')
            InstallDate = (Get-Date -Format 'yyyyMMdd') }
        foreach ($k in $deg.Keys) { Set-ItemProperty -Path $rk -Name $k -Value $deg[$k] }
        foreach ($k in 'NoModify', 'NoRepair') { Set-ItemProperty -Path $rk -Name $k -Value 1 -Type DWord }
        Set-ItemProperty -Path $rk -Name EstimatedSize -Value $kb -Type DWord
        Bilgi "Windows Uygulamalar listesine eklendi (oradan da kaldırılabilir)."
    } catch { Uyari "Uygulamalar listesine eklenemedi: $($_.Exception.Message)" }
}

Write-Host ""
Write-Host ("Kurulum tamam ({0:N0} sn). Program: {1}" -f ((Get-Date) - $t0).TotalSeconds, $Hedef) -ForegroundColor Green
if ($OrtamAtla -or $Acma -or -not $secim.ac -or -not (Test-Path (Join-Path $Hedef '.venv-ml\Scripts\pythonw.exe'))) { Mesaj "ThermalReporter kurulumu tamamlandı.`n`nKonum: $Hedef" }
if ($paket) { Bilgi "Güncellemek için: yeni sürümün zip'ini başka bir klasöre çıkarıp içindeki 'ThermalReporter_Kurulum.cmd' dosyasını çalıştırın; ayarlar korunur." }
else { Bilgi "Güncellemek için: programdaki Güncelle düğmesi, tools\Guncelle.cmd ya da ortak klasördeki 'ThermalReporter_Kurulum.cmd'." }
Bilgi "Kaldırmak için: Windows Ayarlar > Uygulamalar > ThermalReporter ya da $(Join-Path $Hedef 'ThermalReporter_Kaldir.cmd')"
if ($kaynakProgram -and -not $paket) { Bilgi "Ortak klasördeki program kopyasına dokunulmadı; herkes yerel kurulum yapınca o klasör kaldırılabilir." }
if (-not $Acma -and -not $OrtamAtla -and (Test-Path (Join-Path $Hedef '.venv-ml\Scripts\pythonw.exe')) -and $(if (-not $guncelle) { $secim.ac -and -not $Sessiz } else { Evet "ThermalReporter $(if ($guncelle) { 'güncellendi' } else { 'kurulumu tamamlandı' }).`n`nProgram şimdi açılsın mı?" "Sonra masaüstündeki 'ThermalReporter' kısayoluyla açabilirsiniz." })) {
    Start-Process (Join-Path $Hedef '.venv-ml\Scripts\pythonw.exe') -ArgumentList '-X', 'utf8', 'arayuz.py' -WorkingDirectory $Hedef
}
