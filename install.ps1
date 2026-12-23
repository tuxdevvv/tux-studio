# Instalacja Tux Studio na Windows 10/11 dla bieżącego użytkownika.
# Uruchamiaj przez install.bat (dwuklik). Najpierw doinstalowuje brakujące programy:
#   MSYS2 (Python + GTK4 + libadwaita, ffmpeg, ImageMagick, Ghostscript, poppler, qpdf, 7-Zip, OCR)
#   oraz LibreOffice (przez winget), a potem tworzy skróty: menu Start, pulpit i "Wyślij do".
# Opcje:  -BezZaleznosci  (tylko skróty),  -BezPulpitu  (bez skrótu na pulpicie)
param([switch]$BezZaleznosci, [switch]$BezPulpitu)
$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Msys = if ($env:TUX_MSYS2) { $env:TUX_MSYS2 } else { 'C:\msys64' }
$Bash = Join-Path $Msys 'usr\bin\bash.exe'
$Bin = Join-Path $Msys 'ucrt64\bin'
$P = 'mingw-w64-ucrt-x86_64-'

function Krok($t) { Write-Host "-> $t" -ForegroundColor Cyan }
function Uwaga($t) { Write-Host "!  $t" -ForegroundColor Yellow }
function Msys($cmd) {
    $env:MSYSTEM = 'UCRT64'; $env:CHERE_INVOKING = '1'
    & $Bash -lc $cmd | Out-Host  # Out-Host: wynik pacmana na ekran, a funkcja zwraca tylko kod wyjścia
    return $LASTEXITCODE
}
function Winget($id) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { return $false }
    winget install --id $id -e --silent --accept-source-agreements --accept-package-agreements | Out-Host
    return $true
}
function LibreOffice {
    foreach ($b in $env:ProgramFiles, ${env:ProgramFiles(x86)}) {
        if ($b -and (Test-Path (Join-Path $b 'LibreOffice\program\soffice.com'))) { return $true }
    }
    return $false
}

# ---------- 1. Zależności ----------
if (-not $BezZaleznosci) {
    if (-not (Test-Path $Bash)) {
        Krok 'Instaluję MSYS2 (Python, GTK4 i programy do konwersji)...'
        [void](Winget 'MSYS2.MSYS2')
        if (-not (Test-Path $Bash)) {
            Uwaga "Nie znalazłem MSYS2 w $Msys. Zainstaluj go ze strony https://www.msys2.org"
            Uwaga 'i uruchom install.bat jeszcze raz.'
            exit 1
        }
    }

    Krok 'Aktualizuję MSYS2 (za pierwszym razem może to potrwać kilka minut)...'
    # dwa razy: pierwsze przejście aktualizuje sam rdzeń MSYS2 i kończy się, drugie resztę
    [void](Msys 'pacman -Syuu --noconfirm')
    [void](Msys 'pacman -Syuu --noconfirm')

    Krok 'Instaluję Pythona, GTK4 i programy do konwersji...'
    $need = 'python', 'python-gobject', 'python-cairo', 'gtk4', 'libadwaita', 'adwaita-icon-theme', 'librsvg',
            'ffmpeg', 'imagemagick', 'ghostscript', 'poppler', 'qpdf', '7zip', 'fontconfig' | ForEach-Object { $P + $_ }
    if ((Msys "pacman -S --needed --noconfirm $($need -join ' ')") -ne 0) {
        Uwaga 'Nie udało się zainstalować potrzebnych pakietów MSYS2 (sprawdź internet i spróbuj ponownie).'
        exit 1
    }
    # dodatki: OCR po polsku (bez nich reszta działa)
    foreach ($o in 'tesseract-ocr', 'tesseract-data-pol', 'tesseract-data-eng', 'ocrmypdf') {
        if ((Msys "pacman -S --needed --noconfirm $P$o") -ne 0) { Uwaga "Pominąłem dodatek $o (OCR może nie działać)." }
    }

    if (-not (LibreOffice)) {
        Krok 'Instaluję LibreOffice (konwersje Word/Excel/PowerPoint)...'
        [void](Winget 'TheDocumentFoundation.LibreOffice')
        if (-not (LibreOffice)) {
            Uwaga 'LibreOffice nie jest zainstalowany - konwersje dokumentów nie będą działać.'
            Uwaga 'Pobierz go z https://www.libreoffice.org i uruchom install.bat ponownie (albo nie, reszta działa).'
        }
    }
}

# ---------- 2. Sprawdzenie ----------
$Py = Join-Path $Bin 'pythonw.exe'
if (-not (Test-Path $Py)) { $Py = Join-Path $Bin 'python.exe' }
if (-not (Test-Path $Py)) { Uwaga "Brak Pythona z MSYS2 ($Bin). Uruchom install.bat bez opcji."; exit 1 }
& (Join-Path $Bin 'python.exe') -c "import gi; gi.require_version('Gtk','4.0'); gi.require_version('Adw','1'); from gi.repository import Gtk, Adw"
if ($LASTEXITCODE -ne 0) { Uwaga 'Python nie widzi GTK4/libadwaita. Uruchom install.bat ponownie.'; exit 1 }

# ---------- 3. Skróty ----------
Krok 'Tworzę skróty (menu Start, pulpit, "Wyślij do")...'
$Ws = New-Object -ComObject WScript.Shell
function Skrot($dir) {
    $s = $Ws.CreateShortcut((Join-Path $dir 'Tux Studio.lnk'))
    $s.TargetPath = $Py
    $s.Arguments = "-X utf8 `"$Root\tux\studio.py`""
    $s.WorkingDirectory = $env:USERPROFILE
    $s.IconLocation = "$Root\data\icons\tux-studio.ico,0"
    $s.Description = 'Konwerter i narzędzia do PDF, wideo, audio i zdjęć - lokalnie'
    $s.Save()
}
Skrot ([Environment]::GetFolderPath('Programs'))
Skrot ([Environment]::GetFolderPath('SendTo'))  # prawy przycisk na pliku -> Wyślij do -> Tux Studio
if (-not $BezPulpitu) { Skrot ([Environment]::GetFolderPath('Desktop')) }

Write-Host ''
Write-Host 'Gotowe! Tux Studio jest w menu Start i na pulpicie.' -ForegroundColor Green
Write-Host 'Pliki otworzysz też z Eksploratora: prawy przycisk -> Wyślij do -> Tux Studio'
Write-Host '(w Windows 11 najpierw "Pokaż więcej opcji").'
