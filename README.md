# Tux Studio + Tux Wheel

Konwerter i narzędzia do plików dla Linuksa (GNOME): 75 narzędzi do PDF, wideo, audio i zdjęć, wszystko lokalnie.
Koło Tux działa tak: przeciągasz plik, stukasz **Shift** (konwersja), **Ctrl** (narzędzia) albo **Alt** (akcje)
i upuszczasz go na wybraną opcję.

## Instalacja (Fedora)
```bash
sudo dnf install ffmpeg ImageMagick libreoffice ghostscript poppler-utils 7zip python3-gobject gtk4 libadwaita
sudo dnf install qpdf ocrmypdf tesseract-langpack-pol   # opcjonalnie: dodatkowe narzędzia PDF
git clone https://github.com/tuxdevvv/tux-studio.git ~/Vibe-Code/Tux-Studio
cd ~/Vibe-Code/Tux-Studio && ./install.sh
```
Potem wyloguj się i zaloguj ponownie, żeby GNOME włączył rozszerzenie koła.
Na Fedorze ffmpeg z obsługą H.264 może wymagać repozytorium RPM Fusion.

## Testy
`python3 tests/test_core.py`. Więcej szczegółów w [PROJEKT.md](PROJEKT.md).
