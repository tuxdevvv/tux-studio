# Tux Studio + Tux Wheel

Linuksowy odpowiednik Tangerine (macOS) + funkcje iLovePDF i 123apps. Wszystko działa lokalnie.

- **Tux Wheel**: przeciągasz plik, przytrzymujesz **Shift** (konwersja), **Ctrl** (narzędzia) lub **Alt** (akcje),
  pod kursorem pojawia się koło, upuszczasz plik na wybraną opcję.
- **Tux Studio**: okno z 75 narzędziami (m.in. edytor zdjęć z podglądem na żywo, zaczernianie danych w PDF, dyktafon, nagrywanie ekranu) (PDF, wideo, audio, obrazy, dokumenty, archiwa). Uruchamiasz je z menu aplikacji.

## Budowa
| Plik | Co robi |
|---|---|
| `tux/core.py` | silnik: wszystkie konwersje i narzędzia (ffmpeg, ImageMagick, LibreOffice, Ghostscript, poppler, 7z, qpdf) |
| `tux/wheel.py` | program koła w tle (GTK4, D-Bus `io.github.tuxstudio.Wheel`), rysuje koło przez Gsk |
| `tux/studio.py` | aplikacja Tux Studio (GTK4 + libadwaita) |
| `extension/tux-wheel@…/extension.js` | rozszerzenie GNOME: wykrywa przeciąganie i klawisz, ustawia okno koła pod kursorem, obsługuje schowek |
| `install.sh` / `uninstall.sh` | instalacja dla użytkownika (~/.local, autostart, rozszerzenie) |

Dlaczego rozszerzenie? Na Waylandzie zwykła aplikacja nie widzi klawiatury w trakcie przeciągania z innego programu. Powłoka GNOME widzi.

## Testy
- `python3 tests/test_core.py`: sprawdza każdą konwersję i każde narzędzie na wygenerowanych próbkach (111/111).
- `dbus-run-session -- python3 tools/e2e_inner.py <katalog-z-foto.jpg> [ffe1|ffe3|ffe9]`: pełny test
  przeciągania w niewidocznej sesji GNOME (headless, osobny XDG_RUNTIME_DIR, ustawienia w pamięci).
- `tools/preview_wheel.py`, `tools/shot.py`: zrzuty koła i Studio do PNG.

## Opcjonalne dodatki
`sudo dnf install qpdf ocrmypdf tesseract-langpack-pol` odblokowuje: obracanie, hasła, numery stron, znak wodny,
podpis i OCR dla PDF. Usuwanie tła ze zdjęć: `pip install --user "rembg[cpu,cli]"`.

## Uwaga
Testowa sesja GNOME **musi** mieć własny XDG_RUNTIME_DIR. Inaczej zostawia
`/run/user/1000/gnome-shell-disable-extensions`, przez co przy następnym logowaniu wyłączyłyby się rozszerzenia.

## Do sprawdzenia przez użytkownika (stan na 22.11.2026)
- Działanie koła na prawdziwym pulpicie po ponownym zalogowaniu (Pliki, pulpit, Firefox).
- Brak w tej wersji: edycja tekstu w PDF, porównywanie PDF, kamera internetowa, zamiana tekstu na mowę.
