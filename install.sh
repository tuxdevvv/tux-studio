#!/bin/bash
# Instalacja Tux Studio + Tux Wheel dla bieżącego użytkownika.
# Najpierw sama doinstalowuje brakujące programy (dnf + RPM Fusion; o hasło sudo pyta tylko, gdy czegoś brakuje),
# potem instaluje aplikację w ~/.local.  Opcje:  --bez-zaleznosci  (pomija krok 1),  --bez-rembg  (bez usuwania tła).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
SKIP_DEPS=0; SKIP_REMBG=0
for a in "$@"; do case "$a" in
  --bez-zaleznosci) SKIP_DEPS=1 ;; --bez-rembg) SKIP_REMBG=1 ;;
  *) echo "Nieznana opcja: $a"; exit 1 ;; esac; done

# ---------- 1. Zależności ----------
install_deps() {
  local missing=() c
  # program -> pakiet Fedory
  declare -A PKG=([magick]=ImageMagick [soffice]=libreoffice [gs]=ghostscript [pdftoppm]=poppler-utils
    [pdfunite]=poppler-utils [7z]=7zip [qpdf]=qpdf [ocrmypdf]=ocrmypdf [pw-record]=pipewire-utils
    [wl-copy]=wl-clipboard [gnome-extensions]=gnome-shell)
  for c in "${!PKG[@]}"; do command -v "$c" >/dev/null || missing+=("${PKG[$c]}"); done
  [ -f /usr/share/tesseract/tessdata/pol.traineddata ] || missing+=(tesseract-langpack-pol)
  python3 -c "import gi; gi.require_version('Gtk','4.0'); gi.require_version('Adw','1'); from gi.repository import Gtk, Adw" \
    2>/dev/null || missing+=(python3-gobject gtk4 libadwaita)

  # ffmpeg musi mieć libx264 (H.264/MP4) — wersja ffmpeg-free z Fedory go nie ma, pełna jest w RPM Fusion
  local need_ffmpeg=1 enc=""
  command -v ffmpeg >/dev/null && enc="$(ffmpeg -hide_banner -encoders 2>/dev/null || true)"
  [[ "$enc" == *libx264* ]] && need_ffmpeg=0

  if [ ${#missing[@]} -eq 0 ] && [ $need_ffmpeg -eq 0 ]; then
    echo "✓ Wszystkie potrzebne programy są już zainstalowane."
  elif ! command -v dnf >/dev/null; then
    echo "⚠ To nie Fedora (brak dnf). Zainstaluj ręcznie: ffmpeg (z libx264) ${missing[*]}"
  else
    echo "→ Doinstalowuję brakujące programy (może zapytać o hasło sudo)…"
    if [ $need_ffmpeg -eq 1 ]; then
      rpm -q rpmfusion-free-release >/dev/null 2>&1 || sudo dnf install -y \
        "https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-$(rpm -E %fedora).noarch.rpm"
      if rpm -q ffmpeg-free >/dev/null 2>&1; then
        sudo dnf swap -y ffmpeg-free ffmpeg --allowerasing
      else
        sudo dnf install -y ffmpeg --allowerasing
      fi
    fi
    # sort -u: kilka programów może pochodzić z tego samego pakietu
    [ ${#missing[@]} -gt 0 ] && sudo dnf install -y $(printf '%s\n' "${missing[@]}" | sort -u)
  fi

  # usuwanie tła ze zdjęć (rembg) — przez pip dla użytkownika, duże (~kilkaset MB), więc błąd nie przerywa instalacji
  if [ $SKIP_REMBG -eq 0 ] && ! command -v rembg >/dev/null; then
    echo "→ Instaluję rembg (usuwanie tła ze zdjęć, to chwilę potrwa)…"
    python3 -m pip --version >/dev/null 2>&1 || sudo dnf install -y python3-pip || true
    python3 -m pip install --user --quiet "rembg[cpu,cli]" \
      || echo "⚠ Nie udało się zainstalować rembg — reszta programu działa, brak tylko usuwania tła."
  fi
}
[ $SKIP_DEPS -eq 1 ] || install_deps

# ---------- 2. Aplikacja ----------
UUID=tux-wheel@tuxstudio.github.io
BIN=~/.local/bin; APPS=~/.local/share/applications
mkdir -p "$BIN" "$APPS" ~/.config/autostart ~/.local/share/dbus-1/services \
         ~/.local/share/icons/hicolor/scalable/apps ~/.local/share/gnome-shell/extensions

printf '#!/bin/sh\nexec python3 "%s/tux/studio.py" "$@"\n' "$ROOT" > "$BIN/tux-studio"
printf '#!/bin/sh\nexec python3 "%s/tux/wheel.py" "$@"\n' "$ROOT" > "$BIN/tux-wheel"
chmod +x "$BIN/tux-studio" "$BIN/tux-wheel"

cp "$ROOT/data/icons/io.github.tuxstudio.Studio.svg" ~/.local/share/icons/hicolor/scalable/apps/
cp "$ROOT/data/icons/io.github.tuxstudio.Studio.svg" ~/.local/share/icons/hicolor/scalable/apps/io.github.tuxstudio.Wheel.svg

cat > "$APPS/io.github.tuxstudio.Studio.desktop" <<D
[Desktop Entry]
Type=Application
Name=Tux Studio
Comment=Konwerter i narzędzia do PDF, wideo, audio i zdjęć – lokalnie
Keywords=pdf;konwerter;convert;mp4;mp3;jpg;kompresja;połącz;video;audio;
Exec=$BIN/tux-studio %F
Icon=io.github.tuxstudio.Studio
Categories=Utility;AudioVideo;Graphics;Office;
StartupNotify=true
DBusActivatable=false
MimeType=application/pdf;image/jpeg;image/png;image/webp;image/heic;image/avif;image/tiff;image/gif;video/mp4;video/quicktime;video/x-matroska;video/webm;audio/mpeg;audio/x-wav;audio/flac;audio/ogg;audio/mp4;application/vnd.openxmlformats-officedocument.wordprocessingml.document;application/msword;application/vnd.oasis.opendocument.text;application/vnd.openxmlformats-officedocument.spreadsheetml.sheet;application/vnd.openxmlformats-officedocument.presentationml.presentation;application/zip;application/x-7z-compressed;
D

cat > "$APPS/io.github.tuxstudio.Wheel.desktop" <<D
[Desktop Entry]
Type=Application
Name=Tux Wheel
Comment=Koło konwersji pod kursorem
Exec=$BIN/tux-wheel
Icon=io.github.tuxstudio.Wheel
NoDisplay=true
X-GNOME-UsesNotifications=true
D
cp "$APPS/io.github.tuxstudio.Wheel.desktop" ~/.config/autostart/
printf '[D-BUS Service]\nName=io.github.tuxstudio.Wheel\nExec=%s/tux-wheel\n' "$BIN" \
  > ~/.local/share/dbus-1/services/io.github.tuxstudio.Wheel.service

ln -sfn "$ROOT/extension/$UUID" ~/.local/share/gnome-shell/extensions/$UUID
update-desktop-database "$APPS" 2>/dev/null || true
gtk-update-icon-cache -q -t ~/.local/share/icons/hicolor 2>/dev/null || true

# włącz rozszerzenie (zadziała od następnego logowania, jeśli GNOME jeszcze go nie zna)
gnome-extensions enable "$UUID" 2>/dev/null || \
  gsettings set org.gnome.shell enabled-extensions "$(python3 -c "
import ast,subprocess
v=subprocess.run(['gsettings','get','org.gnome.shell','enabled-extensions'],capture_output=True,text=True).stdout.strip()
l=ast.literal_eval(v.replace('@as ','')) if v else []
print(str(l+['$UUID'] if '$UUID' not in l else l))")"

gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus --method org.freedesktop.DBus.ReloadConfig >/dev/null 2>&1 || true
gdbus call --session --dest io.github.tuxstudio.Wheel --object-path /io/github/tuxstudio/Wheel/Control --method org.freedesktop.DBus.Peer.Ping >/dev/null 2>&1 || true  # uruchom koło w tle przez D-Bus
echo "✓ Zainstalowano. Wyloguj się i zaloguj ponownie, żeby włączyć koło (Shift/Ctrl/Alt podczas przeciągania)."
