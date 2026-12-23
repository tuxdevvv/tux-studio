# Usuwa skróty Tux Studio (menu Start, pulpit, "Wyślij do").
# Pliki projektu, MSYS2 i LibreOffice zostają - odinstalujesz je zwykle w Ustawieniach Windows.
foreach ($d in 'Programs', 'SendTo', 'Desktop') {
    $l = Join-Path ([Environment]::GetFolderPath($d)) 'Tux Studio.lnk'
    if (Test-Path $l) { Remove-Item $l }
}
$cache = Join-Path $env:LOCALAPPDATA 'tux-studio\cache'
if (Test-Path $cache) { Remove-Item -Recurse -Force $cache }
Write-Host 'Odinstalowano skróty Tux Studio (pliki projektu zostają; MSYS2 i LibreOffice też).'
