# Tux Studio + Tux Wheel

Linuksowy odpowiednik Tangerine (macOS) + funkcje iLovePDF i 123apps. Wszystko działa lokalnie.

- **Tux Wheel**: przeciągasz plik, przytrzymujesz **Shift** (konwersja), **Ctrl** (narzędzia) lub **Alt** (akcje),
  pod kursorem pojawia się koło, upuszczasz plik na wybraną opcję.
- **Tux Studio**: okno z 77 narzędziami (m.in. edytor zdjęć z podglądem na żywo, zaczernianie danych w PDF, dyktafon, nagrywanie ekranu) (PDF, wideo, audio, obrazy, dokumenty, archiwa). Uruchamiasz je z menu aplikacji.

## Budowa
| Plik | Co robi |
|---|---|
| `tux/core.py` | silnik: wszystkie konwersje i narzędzia (ffmpeg, ImageMagick, LibreOffice, Ghostscript, poppler, 7z, qpdf) |
| `tux/wheel.py` | program koła w tle (GTK4, D-Bus `io.github.tuxstudio.Wheel`), rysuje koło przez Gsk |
| `tux/studio.py` | aplikacja Tux Studio (GTK4 + libadwaita) |
| `extension/tux-wheel@…/extension.js` | rozszerzenie GNOME: wykrywa przeciąganie i klawisz, ustawia okno koła pod kursorem, obsługuje schowek |
| `tux/osdep.py` | różnice Linux/Windows: PATH i nazwy programów, blokada pliku, czcionka, folder, terminal, mikrofon |
| `install.sh` / `uninstall.sh` | instalacja dla użytkownika (~/.local, autostart, rozszerzenie) |
| `install.bat` → `install.ps1` / `uninstall.bat` | Windows: MSYS2 (UCRT64) + LibreOffice przez winget, skróty Start/pulpit/„Wyślij do” |

Dlaczego rozszerzenie? Na Waylandzie zwykła aplikacja nie widzi klawiatury w trakcie przeciągania z innego programu. Powłoka GNOME widzi.

## Testy
- `python3 tests/test_core.py`: każda konwersja i każde narzędzie na wygenerowanych próbkach (122/122).
- `python3 tests/test_options.py [--szybko]`: każde narzędzie z KAŻDĄ wartością każdej opcji, na plikach
  z trudnymi nazwami (spacje, polskie znaki, apostrof, myślnik na początku) (230/230 w trybie --szybko).
- `dbus-run-session -- python3 tools/e2e_inner.py <katalog-z-foto.jpg> [ffe1|ffe3|ffe9] [hold|cancel]`: pełny test
  przeciągania w niewidocznej sesji GNOME (headless, osobny XDG_RUNTIME_DIR, ustawienia w pamięci).
  `hold` = trzymam klawisz do upuszczenia (ma zadziałać), `cancel` = puszczam wcześniej, `center` = upuszczam
  na środek koła „✕ Anuluj” (w obu przypadkach nic się nie dzieje).
- `tools/preview_wheel.py`, `tools/shot.py`: zrzuty koła i Studio do PNG.

## Windows
Program uruchamia `ucrt64\bin\pythonw.exe -X utf8 tux\studio.py` z MSYS2 (GTK4 i libadwaita są tylko tam).
`osdep` przy imporcie dopisuje do PATH `ucrt64\bin`, LibreOffice i 7-Zip z Program Files oraz ukrywa okna konsoli
programów (`CREATE_NO_WINDOW`). Koła nie ma (wymaga powłoki GNOME); zamiast niego skrót w „Wyślij do”.
Brakuje: usuwania tła (rembg/onnxruntime nie działa z Pythonem MSYS2). Dyktafon: `ffmpeg -f dshow`, ekran: Narzędzie
wycinania. Escapowanie dla ffmpeg: `osdep.ffmpeg_filter_path` (`C\:/Windows/Fonts/...`).

## Opcjonalne dodatki
`sudo dnf install qpdf ocrmypdf tesseract-langpack-pol` odblokowuje: obracanie, hasła, numery stron, znak wodny,
podpis i OCR dla PDF. Usuwanie tła ze zdjęć: `pip install --user "rembg[cpu,cli]"`.

## Uwaga
Testowa sesja GNOME **musi** mieć własny XDG_RUNTIME_DIR. Inaczej zostawia
`/run/user/1000/gnome-shell-disable-extensions`, przez co przy następnym logowaniu wyłączyłyby się rozszerzenia.

## Audyt 23.11.2026 – co poprawiono
- Równoległe konwersje LibreOffice (wspólny profil) wywracały się – teraz kolejka z blokadą pliku.
- Konwerter dokumentów odrzuca niepasujące formaty czytelnym komunikatem (np. TXT → XLSX).
- Hasła PDF nie trafiają do linii poleceń qpdf; walidacja strony podpisu; znak wodny z „@”.
- Koło: terminal z listy zainstalowanych, powiadomienia o błędach akcji (kosz/przenieś/kopiuj).
- Usuwanie tła: szybki model isnet (~4 s) domyślnie, duży bria (~30 s) jako opcja.

## Nowe narzędzia (23.11.2026)
- **Zmień nazwy plików** (kategoria Pliki): numery, data zdjęcia/filmu (EXIF, UTC→lokalny), zamiana tekstu,
  wielkość liter; podgląd nowych nazw na liście, zmiana w dwóch etapach (A↔B bez nadpisania), „Cofnij”.
- **Policz strony kolorowe** (kategoria Druk, 08.12): wynik tylko w oknie, bez pliku (`report=True`: narzędzie zwraca
  słowniki zamiast plików, Studio rysuje je w `_finished_report`). Miara: `gs -sDEVICE=inkcov`, średnie pokrycie C/M/Y
  w %. Grupy w `COLOR_TIERS`: czarno-białe (<0,003%), mało koloru (do 25%), dużo koloru (ponad 25%). Niebieskie linki
  liczą się jako kolor, bo drukarka drukuje je w kolorze. Przy każdej grupie numery stron do skopiowania.
- **Wydruk w wymiarze** (kategoria Druk, podgląd kartki na żywo, linie: przerywana ramka / znaczniki drukarskie): zdjęcie lub obraz z PDF w dokładnych cm na A4/A5/Letter (cairo, 300 dpi),
  układy: jeden na stronę / obok siebie / cała strona kopii; automatyczna orientacja; linie cięcia.

## Pomysły na dalej
- (zrobione) Konwertery pokazują tylko formaty pasujące do dodanych plików (Opt.choices_for).
- Brak w tej wersji: edycja tekstu w PDF, porównywanie PDF, kamera internetowa, zamiana tekstu na mowę.
