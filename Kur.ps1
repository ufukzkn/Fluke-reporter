# ThermalReporter kurulumu (Kur.cmd çağırır). Yeniden çalıştırmak güvenlidir: hazır olanı atlar.
#  1. Uygun Python (3.10–3.13) arar; varsa onu kullanır, yoksa winget ile Python 3.12 kurar.
#  2. .venv-ml ortamı varsa ve çalışıyorsa korur; yoksa oluşturur.
#  3. torch: yüklü değilse kurar (NVIDIA ekran kartı varsa CUDA 12.8, yoksa işlemci sürümü).
#  4. Diğer paketler: hepsi içe aktarılabiliyorsa indirme yapmaz; eksik varsa requirements.txt'den kurar.
#  5. Model ve Edge (PDF için) denetlenir; kurulum klasörüne "ThermalReporter" kısayolu konur, masaüstü için sorulur.
param([switch]$KisayolYok, [switch]$Masaustu)
$ErrorActionPreference = 'Continue'   # yerel komutların stderr çıktısı hata sayılmasın; hatalar throw ile
$kok = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $kok
function Bilgi($m) { Write-Host "  $m" }
function Adim($m) { Write-Host ""; Write-Host "== $m" -ForegroundColor Cyan }
function Uygun($exe) {
    try { $v = & $exe -c "import sys;print('%d.%d' % sys.version_info[:2])" 2>$null } catch { return $null }
    if ($v -match '^3\.(1[0-3])$') { return $v } else { return $null }
}

Adim "Python"
$venvPy = Join-Path $kok '.venv-ml\Scripts\python.exe'
if ((Test-Path $venvPy) -and (Uygun $venvPy)) {
    Bilgi "Mevcut ortam kullanılıyor: .venv-ml (Python $(Uygun $venvPy))"
} else {
    if (Test-Path (Join-Path $kok '.venv-ml')) { Bilgi "Bozuk/uyumsuz .venv-ml siliniyor"; Remove-Item -Recurse -Force (Join-Path $kok '.venv-ml') }
    $taban = $null
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($s in '3.12', '3.13', '3.11', '3.10') {
            try { $yol = & py "-$s" -c "import sys;print(sys.executable)" 2>$null } catch { $yol = $null }
            if ($yol -and (Uygun $yol)) { $taban = $yol.Trim(); break }
        }
    }
    if (-not $taban) {
        foreach ($c in @((Get-Command python -ErrorAction SilentlyContinue).Source,
                         "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe", "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
                         "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe", "C:\Program Files\Python312\python.exe")) {
            if ($c -and (Test-Path $c) -and ($c -notlike '*WindowsApps*') -and (Uygun $c)) { $taban = $c; break }
        }
    }
    if (-not $taban) {
        Bilgi "Uygun Python (3.10–3.13) bulunamadı; winget ile Python 3.12 kuruluyor..."
        if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw "winget yok. python.org'dan Python 3.12 kurup ('Add python.exe to PATH' işaretli) Kur.cmd'yi yeniden çalıştırın." }
        winget install -e --id Python.Python.3.12 --scope user --accept-source-agreements --accept-package-agreements
        $taban = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
        if (-not (Test-Path $taban)) { throw "Python kuruldu ama bulunamadı; bilgisayarı yeniden başlatıp Kur.cmd'yi tekrar çalıştırın." }
    }
    Bilgi "Python: $taban ($(Uygun $taban))"
    & $taban -m venv .venv-ml
    if ($LASTEXITCODE) { throw "Python ortamı oluşturulamadı." }
}

Adim "torch (model çalıştırıcısı)"
$nvidia = [bool](Get-Command nvidia-smi -ErrorAction SilentlyContinue)
$tv = & $venvPy -c "import torch;print(torch.__version__, torch.version.cuda or 'cpu')" 2>$null
if ($LASTEXITCODE -eq 0 -and $tv -and -not ($nvidia -and $tv -match ' cpu$')) {
    Bilgi "Kurulu: torch $tv — atlanıyor"
} else {
    $url = if ($nvidia) { 'https://download.pytorch.org/whl/cu128' } else { 'https://download.pytorch.org/whl/cpu' }
    Bilgi ($(if ($nvidia) { "NVIDIA ekran kartı var: CUDA 12.8 sürümü kuruluyor" } else { "Ekran kartı yok: işlemci sürümü kuruluyor" }))
    Bilgi ("torch indiriliyor (" + $(if ($nvidia) { '~2,5 GB' } else { '~200 MB' }) + "); ağ hızına göre 5-20 dk sürebilir, pencereyi kapatmayın...")
    & $venvPy -m pip install --disable-pip-version-check --upgrade torch torchvision --index-url $url
    if ($LASTEXITCODE) { throw "torch kurulamadı (şirket ağı engelliyorsa BT'den download.pytorch.org erişimi isteyin)." }
}

Adim "Diğer paketler"
& $venvPy -c "import PIL, openpyxl, reportlab, numpy, cv2, yaml, ultralytics" 2>$null
if ($LASTEXITCODE -eq 0) {
    Bilgi "Hepsi kurulu — indirme yapılmadı"
} else {
    & $venvPy -m pip install --disable-pip-version-check -r requirements.txt
    if ($LASTEXITCODE) { throw "Paketler kurulamadı (şirket ağı engelliyorsa BT'den pypi.org erişimi isteyin)." }
}
& $venvPy -c "import webview" 2>$null
if ($LASTEXITCODE) { Bilgi "Not: pywebview yok; uygulama Edge penceresinde açılır." }

Adim "Denetim"
if (Test-Path 'models\runs\A_v12_tum\weights\best.pt') { Bilgi "Model: A_v12_tum hazır" } else { Write-Warning "Model dosyası yok (models\runs\A_v12_tum\weights\best.pt): hızlı tarama çalışır, tam analiz çalışmaz." }
$edge = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($edge) { Bilgi "Edge (PDF için): var" } else { Write-Warning "Microsoft Edge bulunamadı: PDF üretilemez, yalnız Excel çıkar." }
Bilgi "Termal görüntü klasörü (ör. 2026 KAYITLARI) uygulamada Ayarlar sekmesinden seçilir."

if (-not $KisayolYok) {
    Adim "Kısayol"
    $yerler = @($kok)
    $msk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'ThermalReporter.lnk'
    $mskEski = Join-Path (Split-Path $msk) 'Fluke Reporter.lnk'   # programın eski adı: varsa program ilk açılışta yenisine çevirir
    if ($Masaustu -or (Test-Path $msk) -or (Test-Path $mskEski)) { $yerler += Split-Path $msk }
    else {
        $c = Read-Host "  Masaüstüne de kısayol konsun mu? (E/H)"
        if ($c -match '^[eEyY]') { $yerler += Split-Path $msk }
    }
    $w = New-Object -ComObject WScript.Shell
    foreach ($d in $yerler) {
        $s = $w.CreateShortcut((Join-Path $d 'ThermalReporter.lnk'))
        $s.TargetPath = Join-Path $kok 'ThermalReporter.cmd'; $s.Arguments = ''; $s.WindowStyle = 7   # simge durumunda: konsol görünmez; "Dosya konumunu aç" program klasörünü gösterir
        $s.WorkingDirectory = $kok; $s.IconLocation = (Join-Path $kok 'assets\fluke_reporter.ico') + ',0'; $s.Save()
        Bilgi "Kısayol: $(Join-Path $d 'ThermalReporter.lnk')"
    }
}
Write-Host ""; Write-Host "Kurulum tamam." -ForegroundColor Green
