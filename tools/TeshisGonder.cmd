@echo off
rem Program klasorundeki teshis\ sonuclarindan her turun EN SON dosyasini (teshis_, surum_deneme_, torchsuz_, openvino_) GitHubdaki ayri "teshis" dalina gonderir.
rem Programa, arsive ve raporlara dokunmaz. Tek basina calisir: herhangi bir klasore kaydedip cift tiklayin. Sure: 10-30 sn.
chcp 65001 >nul
title Sonuclari gonder
set "BU=%~f0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Invoke-Expression ((Get-Content -LiteralPath $env:BU -Raw -Encoding UTF8) -split ('#P'+'S#'),2)[1]"
echo.
pause
exit /b
#PS#
& {
  $kurulu = { param($k) $k -and (Test-Path -LiteralPath (Join-Path $k 'teshis_gonder.py')) -and (Test-Path -LiteralPath (Join-Path $k '.venv-ml\Scripts\python.exe')) }
  $kok = Split-Path (Split-Path $env:BU)
  if (-not (& $kurulu $kok)) { $kok = "$((Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\FlukeReporter' -ErrorAction SilentlyContinue).InstallLocation)".TrimEnd('\') }
  if (-not (& $kurulu $kok)) {
    Write-Host 'Program klasörü bulunamadı. Açılan pencerede ThermalReporter klasörünü seçin (pencere arkada kalmış olabilir).'
    $p = (New-Object -ComObject Shell.Application).BrowseForFolder(0, 'ThermalReporter program klasörünü seçin', 0x51, 17)
    if ($p) { $kok = $p.Self.Path }
    if (-not (& $kurulu $kok)) { Write-Host 'Seçilen yerde kurulu program yok, bir şey gönderilmedi.'; return }
  }
  Write-Host "Program: $kok"
  $dosya = foreach ($a in 'teshis_', 'surum_deneme_', 'torchsuz_', 'openvino_') { Get-ChildItem -LiteralPath (Join-Path $kok 'teshis') -Filter "$a*.txt" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime | Select-Object -Last 1 }
  if (-not $dosya) { Write-Host "Gönderilecek sonuç yok: $kok\teshis"; return }
  Set-Location -LiteralPath $kok
  foreach ($d in $dosya) {
    Write-Host "Gönderiliyor: $($d.Name) ($($d.LastWriteTime.ToString('dd.MM.yyyy HH:mm')))"
    & '.venv-ml\Scripts\python.exe' -X utf8 -c 'import sys, teshis_gonder as t; ok, m = t.gonder(sys.argv[1]); print(''      Gönderildi:'' if ok else ''      GÖNDERİLEMEDİ:'', m)' $d.FullName
  }
}
