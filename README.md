# Tux Studio + Tux Wheel

Konwerter i narzędzia do plików dla Linuksa (GNOME): 77 narzędzi do PDF, wideo, audio i zdjęć, wszystko lokalnie.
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

## Aktualizacja na drugim komputerze
```bash
cd ~/VibeCode/tux-studio && git pull && ./install.sh
```

## Testy
`python3 tests/test_core.py`. Więcej szczegółów w [PROJEKT.md](PROJEKT.md).

## Licencja
[MIT](LICENSE)
