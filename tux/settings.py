"""Ustawienia użytkownika wspólne dla Tux Studio i koła Tux (plik JSON w ~/.config/tux-studio)."""
import json
import os

import gi

gi.require_version('Adw', '1')
from gi.repository import Adw, GLib  # noqa: E402

PATH = os.path.join(GLib.get_user_config_dir(), 'tux-studio', 'ustawienia.json')
THEMES = {'system': Adw.ColorScheme.DEFAULT, 'light': Adw.ColorScheme.FORCE_LIGHT,
          'dark': Adw.ColorScheme.FORCE_DARK}


def load():
    try:
        with open(PATH, encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(**changes):
    data = load()
    data.update(changes)
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, PATH)  # zapis atomowy: drugi program nigdy nie przeczyta połowy pliku


def theme():
    t = load().get('theme', 'system')
    return t if t in THEMES else 'system'


def apply_theme(name=None):
    """Ustawia motyw dla bieżącego programu (system / light / dark)."""
    Adw.StyleManager.get_default().set_color_scheme(THEMES[name or theme()])
