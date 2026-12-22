# Programın eski adı. Ortak klasördeki eski Fluke_Reporter_Kurulum.cmd bu dosyayı GitHub'dan indirip çalıştırır; o yüzden
# silinmemeli. Yeni sihirbazı (ThermalReporter_Kurulum.ps1) yanında arar, yoksa indirir ve aynı seçeneklerle başlatır.
param([string]$Hedef = '', [string]$Kaynak = '', [switch]$Sessiz, [switch]$OrtamAtla, [switch]$KisayolYok, [switch]$Acma, [switch]$GitYok)
if (-not $PSBoundParameters.ContainsKey('Kaynak')) { $PSBoundParameters['Kaynak'] = Split-Path -Parent $MyInvocation.MyCommand.Path }
$yeni = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'ThermalReporter_Kurulum.ps1'
if ((Split-Path -Parent $yeni).TrimEnd('\') -ieq $env:TEMP.TrimEnd('\') -or -not (Test-Path $yeni)) {   # TEMP'teki eski bir kopya kullanılmaz
    $yeni = Join-Path $env:TEMP 'ThermalReporter_Kurulum.ps1'; $indi = $false
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; $ProgressPreference = 'SilentlyContinue'
    foreach ($d in 'Fluke-reporter', 'ThermalReporter') {
        try { Invoke-WebRequest -UseBasicParsing "https://raw.githubusercontent.com/ufukzkn/$d/main/ThermalReporter_Kurulum.ps1" -OutFile $yeni -ErrorAction Stop; $indi = $true; break } catch { }
    }
    if (-not $indi) { Write-Host "Kurulum sihirbazı indirilemedi: internet bağlantısını kontrol edip yeniden deneyin." -ForegroundColor Red; exit 1 }
}
& $yeni @PSBoundParameters
if ($?) { exit 0 } else { exit 1 }
