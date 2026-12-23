# Tux Studio + Tux Wheel

Konwerter i narzędzia do plików dla Linuksa (GNOME) i Windows: 77 narzędzi do PDF, wideo, audio i zdjęć, wszystko lokalnie.
Koło Tux działa tak: przeciągasz plik, przytrzymujesz **Shift** (konwersja), **Ctrl** (narzędzia) albo **Alt** (akcje)
i upuszczasz go na wybraną opcję. Anulowanie: upuść plik na środek koła („✕ Anuluj”) albo puść klawisz przed upuszczeniem.

## Instalacja (Fedora)
```bash
git clone https://github.com/tuxdevvv/tux-studio.git ~/VibeCode/tux-studio
cd ~/VibeCode/tux-studio && ./install.sh
```
Instalator sam doinstaluje wszystko, czego brakuje: ffmpeg z obsługą H.264 (z RPM Fusion, w miejsce ffmpeg-free),
ImageMagick, LibreOffice, Ghostscript, poppler, 7zip, qpdf, OCR z językiem polskim, GTK4/libadwaita
oraz rembg (usuwanie tła). O hasło sudo pyta tylko wtedy, gdy czegoś brakuje.
Opcje: `./install.sh --bez-rembg` (bez dużej paczki rembg), `./install.sh --bez-zaleznosci` (tylko sama aplikacja).

Potem wyloguj się i zaloguj ponownie, żeby GNOME włączył rozszerzenie koła.

## Instalacja (Windows 10/11)
1. Pobierz projekt: na GitHubie **Code → Download ZIP** i rozpakuj go w stałym miejscu
   (np. `C:\Users\<Ty>\TuxStudio`), albo `git clone https://github.com/tuxdevvv/tux-studio.git`.
2. Kliknij dwukrotnie **`install.bat`**.

Instalator sam pobierze (przez `winget`) i skonfiguruje **MSYS2** – z niego biorą się Python, GTK4/libadwaita,
ffmpeg (z H.264), ImageMagick, Ghostscript, poppler, qpdf, 7-Zip i OCR z językiem polskim – oraz **LibreOffice**.
Za pierwszym razem trwa to kilka–kilkanaście minut. Potem Tux Studio jest w menu Start i na pulpicie.

Pliki otworzysz też prosto z Eksploratora: zaznacz je, prawy przycisk → **Wyślij do → Tux Studio**
(w Windows 11 najpierw „Pokaż więcej opcji”). Można też przeciągnąć pliki do okna programu.

Czym Windows różni się od Linuksa:
- **koła Tux nie ma** (to rozszerzenie GNOME) – zamiast niego jest menu „Wyślij do”,
- **„Usuń tło”** na razie nie działa (rembg nie ma wersji dla Pythona z MSYS2),
- **„Nagraj ekran”** otwiera wbudowane w Windows nagrywanie (Narzędzie wycinania, `Win + Shift + R`),
- dyktafon nagrywa z pierwszego mikrofonu przez ffmpeg.

Opcje: `install.bat -BezPulpitu` (bez skrótu na pulpicie), `install.bat -BezZaleznosci` (tylko skróty).
MSYS2 w innym folderze niż `C:\msys64`? Ustaw zmienną `TUX_MSYS2`. Odinstalowanie: `uninstall.bat`.

## Aktualizacja na drugim komputerze
```bash
cd ~/VibeCode/tux-studio && git pull && ./install.sh
```
Na Windows: pobierz nowy ZIP (albo `git pull`) i uruchom ponownie `install.bat`.

## Testy
`python3 tests/test_core.py`. Więcej szczegółów w [PROJEKT.md](PROJEKT.md).

## Licencja
[MIT](LICENSE)
