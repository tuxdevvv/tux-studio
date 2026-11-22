#!/bin/bash
# Instalacja Tux Studio + Tux Wheel dla bieżącego użytkownika (bez sudo).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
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
