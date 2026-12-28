@echo off
rem 2025 arsivindeki butun IS2 fotograflarini masaustune, en cok 1 GB lik zip dosyalarina koyar. Arsivi yalniz okur. Gecici arac: is bitince silinecek.
chcp 65001 >nul
title 2025 arsiv zip
set "BU=%~f0"
set "ORNEK_KLASOR=%~1"
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Invoke-Expression ((Get-Content -LiteralPath $env:BU -Raw -Encoding UTF8) -split ('#P'+'S#'),2)[1]"
echo.
pause
exit /b
#PS#
& {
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
  Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
  $top = ($hepsi | Measure-Object Length -Sum).Sum; $gb = { param($b) '{0:N1} GB' -f ($b / 1GB) }
  $hedef = $env:ZIP_HEDEF; if (-not $hedef) { $hedef = [Environment]::GetFolderPath('Desktop') }
  $bos = (New-Object IO.DriveInfo ([IO.Path]::GetPathRoot($hedef))).AvailableFreeSpace
  $parca = [long]1GB; $ps = [Math]::Ceiling($top / $parca)
  Write-Host "$($hepsi.Count) fotoğraf, $(& $gb $top). Yaklaşık $ps zip dosyası olacak (her biri en çok 1 GB)."
  if ($bos -lt $top + 500MB) { Write-Host "Diskte yer yetmiyor: $(& $gb $bos) boş, $(& $gb ($top + 500MB)) gerekli. Bir şey yapılmadı."; return }
  $kl = Join-Path $hedef ('2025_arsiv_' + (Get-Date -Format 'yyyyMMdd_HHmmss')); [void](New-Item -ItemType Directory -Path $kl)
  $no = 0; $z = $null; $dolu = 0; $ok = 0; $atla = @(); $gecen = [long]0; $t0 = Get-Date; $son = $t0
  try {
    foreach ($f in ($hepsi | Sort-Object FullName)) {
      if (-not $z -or ($dolu -gt 0 -and $dolu + $f.Length -gt $parca)) {   # yeni parça: her zip tek başına açılır
        if ($z) { $z.Dispose() }
        $no++; $dolu = 0; $z = [IO.Compression.ZipFile]::Open((Join-Path $kl ("2025_arsiv_{0:00}.zip" -f $no)), 'Create')
      }
      # IS2 zaten sıkıştırılmıştır, yeniden sıkıştırmak yalnız zaman alır
      try { [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($z, $f.FullName, $f.FullName.Substring($kok.Length + 1).Replace('\', '/'), 'NoCompression'); $ok++; $dolu += $f.Length } catch { $atla += $f.FullName }
      $gecen += $f.Length
      if (((Get-Date) - $son).TotalSeconds -ge 5) {
        $son = Get-Date; $kalan = ($son - $t0).TotalMinutes * ($top - $gecen) / [Math]::Max(1, $gecen)
        Write-Host ("  {0} / {1} fotoğraf, %{2:N0}, kalan yaklaşık {3:N0} dk" -f ($ok + $atla.Count), $hepsi.Count, (100 * $gecen / $top), [Math]::Ceiling($kalan))
      }
    }
  } finally { if ($z) { $z.Dispose() } }
  if ($atla) { $atla | Set-Content -LiteralPath (Join-Path $kl 'okunamayanlar.txt') -Encoding UTF8; Write-Host "$($atla.Count) fotoğraf okunamadı; adları okunamayanlar.txt dosyasında." }
  if (-not $env:ZIP_HEDEF) { Start-Process explorer.exe "`"$kl`"" }
  Write-Host "Bitti: $ok fotoğraf, $no zip. Klasör: $kl"
  Write-Host 'Bu klasördeki bütün zip dosyalarını gönderin.'
}
