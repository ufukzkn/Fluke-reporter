@echo off
rem 2025 fotograflarindan 100 ornegi masaustune zipler. Ortak klasoru yalniz okur. Gecici arac: is bitince silinecek.
chcp 65001 >nul
title 2025 ornek zip
set "BU=%~f0"
set "ORNEK_KLASOR=%~1"
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Invoke-Expression ((Get-Content -LiteralPath $env:BU -Raw -Encoding UTF8) -split ('#P'+'S#'),2)[1]"
echo.
pause
exit /b
#PS#
& {
  $adet = 100
  $kok = $env:ORNEK_KLASOR   # klasör bu dosyanın üstüne sürüklendiyse sorulmaz
  if (-not $kok) {
    Write-Host 'Açılan pencerede 2025 fotoğraflarının olduğu klasörü seçin (pencere arkada kalmış olabilir).'
    $p = (New-Object -ComObject Shell.Application).BrowseForFolder(0, '2025 fotoğraflarının olduğu klasörü seçin', 0x51, 17)
    if (-not $p) { Write-Host 'Klasör seçilmedi, bir şey yapılmadı.'; return }
    $kok = $p.Self.Path
  }
  $kok = $kok.TrimEnd('\')
  Write-Host "Aranıyor: $kok (ağda birkaç dakika sürebilir)"
  $n = 0
  $hepsi = @(Get-ChildItem -LiteralPath $kok -Recurse -File -Filter *.IS2 -ErrorAction SilentlyContinue | ForEach-Object { $n++; if ($n % 200 -eq 0) { Write-Host "  $n fotoğraf bulundu..." }; $_ })
  if (-not $hepsi) { Write-Host 'Bu klasörde IS2 fotoğrafı yok.'; return }
  # her klasörden sırayla birer tane: örnek tek panoya yığılmasın
  $gr = @($hepsi | Group-Object DirectoryName | Sort-Object { Get-Random } | ForEach-Object { , @($_.Group | Sort-Object { Get-Random }) })
  $sec = New-Object System.Collections.ArrayList
  for ($i = 0; $sec.Count -lt [Math]::Min($adet, $hepsi.Count); $i++) { foreach ($g in $gr) { if ($i -lt $g.Count -and $sec.Count -lt $adet) { [void]$sec.Add($g[$i]) } } }
  Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
  $zip = Join-Path ([Environment]::GetFolderPath('Desktop')) ('2025_ornek_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.zip')
  Write-Host "$($hepsi.Count) fotoğraftan $($sec.Count) tanesi ziplenecek."
  $z = [IO.Compression.ZipFile]::Open($zip, 'Create'); $ok = 0
  try {
    foreach ($f in $sec) {
      try { [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($z, $f.FullName, $f.FullName.Substring($kok.Length + 1).Replace('\', '/'), 'Fastest'); $ok++ } catch { Write-Host "  Okunamadı, atlandı: $($f.Name)" }
      if ($ok % 10 -eq 0) { Write-Host "  $ok / $($sec.Count)" }
    }
  } finally { $z.Dispose() }
  Start-Process explorer.exe "/select,`"$zip`""
  Write-Host ("Bitti: $ok fotoğraf, {0:N0} MB. Masaüstünde: $zip" -f ((Get-Item -LiteralPath $zip).Length / 1MB))
}
