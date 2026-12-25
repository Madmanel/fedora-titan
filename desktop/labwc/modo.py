#!/usr/bin/python3 -s
"""Modo claro u oscuro en todo el escritorio: panel, ventanas, apps Qt, GTK y web.

Uso: modo.py claro | oscuro | alternar | actual
«actual» vuelve a aplicar el modo en uso (lo llama el Centro de control).
Titan solo tiene dos modos y ambos son fijos: iconos Titan / Titan-Dark, paletas de
abajo y GTK Adwaita / Adwaita-dark. Solo el color de acento viene de theme.json.
"""
import configparser, json, os, subprocess, sys, time

HOME = os.path.expanduser("~")
CONF = os.environ.get("XDG_CONFIG_HOME", os.path.join(HOME, ".config"))
BASE = os.path.dirname(os.path.abspath(__file__))
THEME = os.path.join(CONF, "qt-shell/theme.json")
LXQT = os.path.join(CONF, "lxqt/lxqt.conf")
GTK = [os.path.join(CONF, d, "settings.ini") for d in ("gtk-3.0", "gtk-4.0")]
# Colores de las barras en la sesión labwc de respaldo: copia de la configuración que prepara
# qt-shell-labwc para cada sesión (la instalada en /usr es de solo lectura). En Wayfire no existe.
LABWC_CONF = os.path.join(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"), "titan-labwc")
OVERRIDE = os.path.join(LABWC_CONF, "themerc-override")
IFACE = "org.gnome.desktop.interface"

LIGHT_PALETTE = {
    "base_color": "#ffffff", "window_color": "#f5f5f7", "text_color": "#1d1d1f", "window_text_color": "#1d1d1f",
    "tooltip_base_color": "#fbfbfd", "tooltip_text_color": "#1d1d1f", "link_visited_color": "#5856d6",
}
DARK_PALETTE = {
    "base_color": "#1e1e21", "window_color": "#2a2a2e", "text_color": "#f5f5f7", "window_text_color": "#f5f5f7",
    "tooltip_base_color": "#3a3a3e", "tooltip_text_color": "#f5f5f7", "link_visited_color": "#a5a2ff",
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


def pareja_fondo(ruta):
    """Los fondos de serie van por parejas, uno de día y otro de noche: se elija el que se elija,
    cada modo usa el suyo. Devuelve (día, noche), o (ruta, None) si la imagen no tiene pareja."""
    for dia, noche in (("-claro.jpg", "-oscuro.jpg"), ("-claro.png", "-oscuro.png"), ("Cupertino-Light.png", "Cupertino-Dark.png")):
        for fin in (dia, noche):
            if ruta.endswith(fin):
                base = ruta[:-len(fin)]
                if os.path.exists(base + dia) and os.path.exists(base + noche):
                    return base + dia, base + noche
    return ruta, None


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
    if not os.path.isdir(LABWC_CONF):
        return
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


def on_color(hexcolor):
    c = hexcolor.lstrip("#")[-6:]
    r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
    return "#1d1d1f" if (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255 > 0.62 else "#ffffff"


def main():
    want = sys.argv[1] if len(sys.argv) > 1 else "alternar"
    theme = load(THEME)
    if want == "alternar":
        want = "claro" if theme.get("mode") == "dark" else "oscuro"
    if want == "actual":
        want = "oscuro" if theme.get("mode") == "dark" else "claro"
    if want not in ("claro", "oscuro"):
        sys.exit(__doc__)
    dark = want == "oscuro"
    acento = str(theme.get("accent") or "#007aff")
    if not (acento.startswith("#") and len(acento) in (7, 9)):
        acento = "#007aff"
    acento = "#" + acento.lstrip("#")[-6:]
    icons = "Titan-Dark" if dark else "Titan"

    # Apps Qt (lxqt.conf: paleta, iconos y tema)
    lx = ini(LXQT)
    for sec in ("General", "Palette"):
        if not lx.has_section(sec):
            lx.add_section(sec)
    pal = dict(DARK_PALETTE if dark else LIGHT_PALETTE)
    pal["highlight_color"] = acento
    pal["highlighted_text_color"] = on_color(acento)
    pal["link_color"] = mix(acento, "#ffffff", 0.25) if dark else mix(acento, "#000000", 0.13)
    for k, v in pal.items():
        lx.set("Palette", k, v)
    lx.set("General", "icon_theme", icons)
    lx.set("General", "icon_follow_color_scheme", "false")
    lx.set("General", "theme", "dark" if dark else "Cupertino")
    lx.set("General", "__theme_updated__", str(int(time.time() * 1000)))
    save_ini(lx, LXQT)

    # Apps GTK
    for path in GTK:
        cp = ini(path)
        if not cp.has_section("Settings"):
            cp.add_section("Settings")
        cp.set("Settings", "gtk-theme-name", "Adwaita")
        cp.set("Settings", "gtk-application-prefer-dark-theme", "1" if dark else "0")
        cp.set("Settings", "gtk-icon-theme-name", icons)
        save_ini(cp, path)
    gset("color-scheme", "prefer-dark" if dark else "prefer-light")
    gset("gtk-theme", "Adwaita-dark" if dark else "Adwaita")
    gset("icon-theme", icons)

    apply_windows(theme, dark)

    theme = load(THEME)
    theme["mode"] = "dark" if dark else "light"
    dia, noche = pareja_fondo(theme.get("wallpaper") or "")
    if noche:
        theme["wallpaper"], theme["wallpaper_dark"] = dia, noche
    else:
        theme.pop("wallpaper_dark", None)
    write(THEME, json.dumps(theme, indent=2, ensure_ascii=False))
    aplicar_gtk_titan()
    aplicar_pantalla_inicio()


if __name__ == "__main__":
    main()
