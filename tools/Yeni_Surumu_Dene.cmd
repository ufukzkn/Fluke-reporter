@echo off
rem Yeni surumu (GitHub'daki dev dali) kurulu programa dokunmadan bu bilgisayarda dener. Tek basina calisir: herhangi bir klasore kaydedip cift tiklayin.
rem Kurulu program, ayarlar, raporlar ve arsiv degismez; arsivden 6 cekim gecici klasore kopyalanir, is bitince silinir. Toplam sure: 5-15 dk.
rem Sonuc: <program klasoru>\teshis\surum_deneme_<PC>_<tarih>.txt; bitince GitHubdaki ayri "teshis" dalina kendisi gonderir.
chcp 65001 >nul
title Yeni surumu dene
set "BU=%~f0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Invoke-Expression ((Get-Content -LiteralPath $env:BU -Raw -Encoding UTF8) -split ('#P'+'S#'),2)[1]"
echo.
pause
exit /b
#PS#
& {
  $kurulu = { param($k) $k -and (Test-Path -LiteralPath (Join-Path $k 'arayuz.py')) -and (Test-Path -LiteralPath (Join-Path $k '.venv-ml\Scripts\python.exe')) }
  $kok = Split-Path (Split-Path $env:BU)
  if (-not (& $kurulu $kok)) { $kok = "$((Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\FlukeReporter' -ErrorAction SilentlyContinue).InstallLocation)".TrimEnd('\') }
  if (-not (& $kurulu $kok)) {
    Write-Host 'Program klasörü bulunamadı. Açılan pencerede ThermalReporter klasörünü seçin (pencere arkada kalmış olabilir).'
    $p = (New-Object -ComObject Shell.Application).BrowseForFolder(0, 'ThermalReporter program klasörünü seçin', 0x51, 17)
    if ($p) { $kok = $p.Self.Path }
    if (-not (& $kurulu $kok)) { Write-Host 'Seçilen yerde kurulu program yok, bir şey yapılmadı.'; return }
  }
  Write-Host "Program: $kok (sürüm $((Get-Content -LiteralPath (Join-Path $kok 'SURUM') -TotalCount 1)))"
  $arsiv = $null
  try { $arsiv = (Get-Content -LiteralPath (Join-Path $kok 'ciktilar\_ayarlar.json') -Raw -Encoding UTF8 | ConvertFrom-Json).arsiv } catch { }
  if (-not $arsiv) { $arsiv = Join-Path (Split-Path $kok) '2026 KAYITLARI' }
  if (-not (Test-Path -LiteralPath $arsiv)) { Write-Host "Arşive ulaşılamıyor: $arsiv"; Write-Host 'Programda arşivi seçip ya da ağa bağlanıp yeniden deneyin.'; return }
  Write-Host "Arşiv: $arsiv (yalnız okunur)"
  $t = Join-Path $env:TEMP ('tr_dene_' + (Get-Date -Format 'HHmmss')); New-Item -ItemType Directory $t | Out-Null
  try {
    Write-Host ''; Write-Host '[1/3] Yeni sürüm indiriliyor (~30 MB, 10-60 sn)...'
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; $ProgressPreference = 'SilentlyContinue'
    try { Invoke-WebRequest -UseBasicParsing 'https://github.com/ufukzkn/Fluke-reporter/archive/refs/heads/dev.zip' -OutFile "$t\d.zip" -ErrorAction Stop }
    catch { Write-Host "İndirilemedi: $($_.Exception.Message)"; return }
    Add-Type -AssemblyName System.IO.Compression.FileSystem; [IO.Compression.ZipFile]::ExtractToDirectory("$t\d.zip", "$t\y")
    $yeni = (Get-ChildItem -LiteralPath "$t\y" -Directory)[0].FullName; $surum = Get-Content -LiteralPath (Join-Path $yeni 'SURUM') -TotalCount 1
    Write-Host "      Denenecek sürüm: $surum"
    $py = Join-Path $kok '.venv-ml\Scripts\python.exe'; $d = Join-Path $yeni 'tests\uctan_uca.py'
    $rapor = Join-Path $kok "teshis\surum_deneme_$($env:COMPUTERNAME)_$(Get-Date -Format 'yyyyMMdd_HHmm').txt"; New-Item -ItemType Directory -Force (Split-Path $rapor) | Out-Null
    $sat = New-Object System.Collections.ArrayList; [void]$sat.Add("Denenen sürüm $surum, kurulu sürüm $((Get-Content -LiteralPath (Join-Path $kok 'SURUM') -TotalCount 1)), bilgisayar $env:COMPUTERNAME")
    $env:PYTHONUNBUFFERED = '1'; $sorun = 0
    Write-Host '[2/3] Düğmelerin yaptığı işler deneniyor: rapor, duraklatma, iptal, eşik, not, klasörleme (3-8 dk)...'
    & $py -X utf8 $d $arsiv 2>&1 | ForEach-Object { Write-Host "      $_"; [void]$sat.Add("$_") }; $sorun += [int]($LASTEXITCODE -ne 0)
    Write-Host '[3/3] Eleman tanımalı tam tarama deneniyor (1-5 dk)...'
    & $py -X utf8 $d --tam $arsiv 2>&1 | ForEach-Object { Write-Host "      $_"; [void]$sat.Add("$_") }; $sorun += [int]($LASTEXITCODE -ne 0)
    $son = if ($sorun) { 'SONUÇ: SORUN VAR. Bu sürüme henüz geçmeyin.' } else { "SONUÇ: sürüm $surum bu bilgisayarda sorunsuz çalıştı." }
    [void]$sat.Add($son); [IO.File]::WriteAllLines($rapor, [string[]]$sat, (New-Object Text.UTF8Encoding $true))
    Write-Host ''; Write-Host $son; Write-Host "Ayrıntı: $rapor"
    Write-Host ''; Write-Host "Sonuç GitHub'a (ayrı teshis dalı) gönderiliyor..."; Push-Location -LiteralPath $kok
    & $py -X utf8 -c 'import sys, teshis_gonder as t; ok, m = t.gonder(sys.argv[1]); print(''Gönderildi:'' if ok else ''GÖNDERİLEMEDİ (dosya yukarıdaki yerde duruyor):'', m)' $rapor; Pop-Location
  } finally { Remove-Item -LiteralPath $t -Recurse -Force -ErrorAction SilentlyContinue }
}
