#!/bin/bash
UUID=tux-wheel@tuxstudio.github.io
gnome-extensions disable $UUID 2>/dev/null
pkill -f tux/wheel.py
rm -f ~/.local/bin/tux-studio ~/.local/bin/tux-wheel ~/.config/autostart/io.github.tuxstudio.Wheel.desktop \
  ~/.local/share/applications/io.github.tuxstudio.{Studio,Wheel}.desktop \
  ~/.local/share/dbus-1/services/io.github.tuxstudio.Wheel.service \
  ~/.local/share/icons/hicolor/scalable/apps/io.github.tuxstudio.{Studio,Wheel}.svg \
  ~/.local/share/gnome-shell/extensions/$UUID
echo "Odinstalowano (pliki projektu zostają; programy systemowe jak ffmpeg też)."
