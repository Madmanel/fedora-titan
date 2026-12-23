#!/usr/bin/python3
"""Modo claro u oscuro en todo el escritorio: panel, ventanas, apps Qt, GTK y web.

Uso: modo.py claro | oscuro | alternar | actual
«actual» vuelve a aplicar el modo en uso (lo llama «Apariencia y escritorio»).
Lo claro se guarda al oscurecer y se restaura tal cual al volver.
"""
import configparser, json, os, subprocess, sys, time

HOME = os.path.expanduser("~")
CONF = os.environ.get("XDG_CONFIG_HOME", os.path.join(HOME, ".config"))
BASE = os.path.dirname(os.path.abspath(__file__))
THEME = os.path.join(CONF, "qt-shell/theme.json")
SAVED = os.path.join(CONF, "qt-shell/modo-claro.json")
LXQT = os.path.join(CONF, "lxqt/lxqt.conf")
GTK = [os.path.join(CONF, d, "settings.ini") for d in ("gtk-3.0", "gtk-4.0")]
OVERRIDE = os.path.join(BASE, "config/themerc-override")
IFACE = "org.gnome.desktop.interface"

DARK_PALETTE = {
    "base_color": "#1e1e21", "window_color": "#2a2a2e", "text_color": "#f5f5f7", "window_text_color": "#f5f5f7",
    "tooltip_base_color": "#3a3a3e", "tooltip_text_color": "#f5f5f7", "link_color": "#4da3ff", "link_visited_color": "#a5a2ff",
}
DARK_WINDOWS = """# Lo escribe modo.py en modo oscuro
window.active.border.color: #48484c
window.inactive.border.color: #3a3a3e
window.active.title.bg.color: #2f2f33
window.inactive.title.bg.color: #27272a
window.active.label.text.color: #f5f5f7
window.inactive.label.text.color: #8e8e93
menu.border.color: #48484c
menu.items.bg.color: #2a2a2e
menu.items.text.color: #f5f5f7
menu.separator.color: #48484c
osd.bg.color: #2a2a2e
osd.border.color: #48484c
osd.label.text.color: #f5f5f7
osd.window-switcher.style-thumbnail.item.active.bg.color: #1f3f63
"""


def mix(a, b, t=0.5):
    """Mezcla dos colores #rrggbb."""
    x, y = ([int(c.lstrip("#")[-6:][i:i + 2], 16) for i in (0, 2, 4)] for c in (a, b))
    return "#" + "".join(f"{round(p + (q - p) * t):02x}" for p, q in zip(x, y))


def light_windows(theme):
    """Barras de título con los colores elegidos en «Apariencia»."""
    def get(key, default):
        return theme.get(key) or default
    active = mix(get("title_active_top", "#f6f7f9"), get("title_active_bottom", "#f6f7f9"))
    inactive = mix(get("title_inactive_top", "#fbfbfc"), get("title_inactive_bottom", "#fbfbfc"))
    return f"""# Lo escribe modo.py con los colores de theme.json
window.active.title.bg.color: {active}
window.inactive.title.bg.color: {inactive}
window.active.border.color: {mix(active, "#000000", 0.14)}
window.inactive.border.color: {mix(inactive, "#000000", 0.10)}
window.active.label.text.color: {get("title_text_active", "#1d1d1f")}
window.inactive.label.text.color: {get("title_text_inactive", "#8e8e93")}
"""


def apply_windows(theme, dark):
    write(OVERRIDE, DARK_WINDOWS if dark else light_windows(theme))
    if os.environ.get("LABWC_PID"):
        subprocess.run(["labwc", "--reconfigure"], check=False)


def load(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(path + ".tmp", path)


def ini(path):
    cp = configparser.RawConfigParser()
    cp.optionxform = str
    cp.read(path, encoding="utf-8")
    return cp


def save_ini(cp, path):
    lines = []
    for sec in cp.sections():
        lines += [f"[{sec}]"] + [f"{k}={v}" for k, v in cp.items(sec)] + [""]
    write(path, "\n".join(lines))


def gget(key):
    r = subprocess.run(["gsettings", "get", IFACE, key], capture_output=True, text=True)
    return r.stdout.strip().strip("'")


def gset(key, value):
    subprocess.run(["gsettings", "set", IFACE, key, value], check=False)


def aplicar_gtk_titan():
    """Regenera gtk.css de GTK 3/4 y sincroniza gsettings con theme.json."""
    for cmd in (os.path.join(HOME, ".local/share/qt-desktop/bin/titan-gtk-theme"), "titan-gtk-theme"):
        if os.path.isabs(cmd) and not os.path.isfile(cmd):
            continue
        try:
            subprocess.run([cmd], check=False, timeout=8,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except Exception:
            pass


def aplicar_pantalla_inicio():
    """Sincroniza la pantalla de inicio SDDM con el modo, acento y fondo actuales."""
    script = os.path.join(BASE, "pantalla-inicio.sh")
    if not os.path.isfile(script):
        return
    env = dict(os.environ)
    if os.geteuid() != 0:
        env["SUDO"] = "sudo -n"
    try:
        subprocess.run([script], check=False, timeout=15, env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def is_light(color):
    c = color.lstrip("#")[-6:]
    return sum(int(c[i:i + 2], 16) for i in (0, 2, 4)) > 380


def dark_icons(name):
    """Variante oscura del tema de iconos, si está instalada."""
    for base in (os.path.join(HOME, ".local/share/icons"), "/usr/share/icons"):
        for cand in (name + "-Dark", name + "-dark"):
            if os.path.exists(os.path.join(base, cand, "index.theme")):
                return cand
    return name


def main():
    want = sys.argv[1] if len(sys.argv) > 1 else "alternar"
    theme = load(THEME)
    if want == "alternar":
        want = "claro" if theme.get("mode") == "dark" else "oscuro"
    if want == "actual":
        if theme.get("mode") != "dark":
            apply_windows(theme, False)   # lo demás ya lo ha escrito «Apariencia»
            aplicar_gtk_titan()
            aplicar_pantalla_inicio()
            return
        want = "oscuro"
    if want not in ("claro", "oscuro"):
        sys.exit(__doc__)
    dark = want == "oscuro"
    saved = load(SAVED)
    lx = ini(LXQT)
    if not lx.has_section("Palette"):
        lx.add_section("Palette")
    palette = dict(lx.items("Palette"))
    gtk = {p: ini(p) for p in GTK if os.path.exists(p)}

    if dark:
        # Solo se guarda si lo que hay ahora es claro (también tras usar «Apariencia»)
        if is_light(palette.get("base_color", "#ffffff")):
            saved["palette"] = {k: palette[k] for k in DARK_PALETTE if k in palette}
            saved["lxqt_theme"] = lx.get("General", "theme", fallback="Cupertino")
        name = gget("gtk-theme")
        if name and not name.lower().endswith("dark"):
            saved["gtk_theme"] = name
        name = gget("icon-theme")
        if name and not name.lower().endswith("dark"):
            saved["gtk_icons"] = name
        icons = lx.get("General", "icon_theme", fallback="Papirus")
        if not icons.lower().endswith("dark"):
            saved["icon_theme"] = icons
        write(SAVED, json.dumps(saved, indent=2, ensure_ascii=False))

    for k, v in (DARK_PALETTE if dark else saved.get("palette", {})).items():
        lx.set("Palette", k, v)
    icons = saved.get("icon_theme", "Papirus")
    if dark:
        icons = dark_icons(icons)
    if lx.has_section("General"):
        lx.set("General", "icon_theme", icons)
        lx.set("General", "theme", "dark" if dark else saved.get("lxqt_theme", "Cupertino"))
        lx.set("General", "__theme_updated__", str(int(time.time() * 1000)))
    save_ini(lx, LXQT)

    light_gtk = saved.get("gtk_theme", "Adwaita")
    for path, cp in gtk.items():
        if cp.has_section("Settings"):
            cp.set("Settings", "gtk-application-prefer-dark-theme", "1" if dark else "0")
            cp.set("Settings", "gtk-icon-theme-name", icons)
            save_ini(cp, path)
    gset("color-scheme", "prefer-dark" if dark else "prefer-light")
    gset("gtk-theme", "Adwaita-dark" if dark else light_gtk)

    gset("icon-theme", icons if dark else saved.get("gtk_icons", icons))

    apply_windows(theme, dark)

    theme = load(THEME)
    theme["mode"] = "dark" if dark else "light"
    night = os.path.join(HOME, ".local/share/backgrounds/Cupertino-Dark.png")
    if theme.get("wallpaper", "").endswith("Cupertino-Light.png") and os.path.exists(night):
        theme["wallpaper_dark"] = night
    else:
        theme.pop("wallpaper_dark", None)
    write(THEME, json.dumps(theme, indent=2, ensure_ascii=False))
    aplicar_gtk_titan()
    aplicar_pantalla_inicio()


if __name__ == "__main__":
    main()
