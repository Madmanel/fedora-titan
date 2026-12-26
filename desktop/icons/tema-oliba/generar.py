#!/usr/bin/python3 -s
"""Genera el tema de iconos «Oliba»: carpetas con el estilo de los iconos de Oliba
(degradado azul suave, esquinas redondeadas, símbolo blanco). El resto de iconos se
hereda de Papirus. Uso: python3 generar.py  → escribe Oliba/ y Oliba-Dark/ junto a este archivo."""
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
# Oliba (modo claro, hereda de Papirus) y Oliba-Dark (modo oscuro, hereda de Papirus-Dark:
# los iconos de línea salen claros). Las carpetas son las mismas en los dos.
VARIANTES = {"Oliba": "Papirus", "Oliba-Dark": "Papirus-Dark"}

BACK = ('<path d="M12 30a10 10 0 0 1 10-10h28a8 8 0 0 1 6 2.6L64 31h42a10 10 0 0 1 10 10v8H12z" '
        'fill="url(#b)"/>')
FRONT = ('<rect x="8" y="40" width="112" height="72" rx="12" fill="url(#f)"/>'
         '<rect x="8" y="40" width="112" height="72" rx="12" fill="none" stroke="#ffffff" '
         'stroke-opacity="0.35" stroke-width="1.5"/>'
         '<path d="M20 41.5h88" stroke="#ffffff" stroke-opacity="0.55" stroke-width="2" stroke-linecap="round"/>')
DEFS = ('<defs>'
        '<linearGradient id="b" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#3f8cf2"/><stop offset="1" stop-color="#2263d4"/></linearGradient>'
        '<linearGradient id="f" x1="0" y1="0" x2="0.35" y2="1">'
        '<stop offset="0" stop-color="#7cc0ff"/><stop offset="1" stop-color="#3a86f3"/></linearGradient>'
        '</defs>')
def st(w=6):
    return (f'fill="none" stroke="#ffffff" stroke-width="{w}" stroke-linecap="round" '
            'stroke-linejoin="round" opacity="0.95"')


S = st()
F = 'fill="#ffffff" opacity="0.95"'

EMBLEMS = {
    "folder": "",
    "folder-download": f'<path d="M64 60v28M52 77l12 12 12-12M48 98h32" {S}/>',
    "folder-documents": (f'<path d="M52 60h17l9 9v27a3 3 0 0 1-3 3H52a3 3 0 0 1-3-3V63a3 3 0 0 1 3-3z" {S}/>'
                         f'<path d="M57 79h14M57 89h14" {st(4)}/>'),
    "folder-pictures": (f'<rect x="46" y="62" width="36" height="32" rx="5" {S}/>'
                        f'<circle cx="56" cy="72" r="4" {F}/>'
                        f'<path d="M48 92l12-12 8 8 5-5 9 9" {st(5)}/>'),
    "folder-music": (f'<path d="M58 92V64l22-5v28" {S}/>'
                     f'<circle cx="53" cy="92" r="6" {F}/><circle cx="75" cy="87" r="6" {F}/>'),
    "folder-videos": (f'<rect x="44" y="64" width="40" height="30" rx="6" {S}/>'
                      f'<path d="M59 71v16l13-8z" {F}/>'),
    "folder-desktop": (f'<rect x="44" y="62" width="40" height="27" rx="4" {S}/>'
                       f'<path d="M56 98h16M64 89v9" {S}/>'),
    "folder-templates": (f'<rect x="48" y="60" width="32" height="38" rx="4" {S} stroke-dasharray="7 6"/>'),
    "folder-publicshare": (f'<circle cx="64" cy="70" r="7" {S}/>'
                           f'<path d="M50 97a14 14 0 0 1 28 0" {S}/>'),
    "user-home": (f'<path d="M46 80l18-16 18 16" {S}/>'
                  f'<path d="M51 76v20h26V76" {S}/>'),
}
ALIASES = {
    "folder": ["folder-open", "inode-directory", "folder-remote"],
    "folder-desktop": ["user-desktop"],
    "folder-download": ["folder-downloads"],
    "folder-publicshare": ["folder-public"],
}


def svg(emblem):
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">'
            + DEFS + BACK + FRONT + emblem + '</svg>\n')


def main():
    for nombre, padre in VARIANTES.items():
        base = os.path.join(HERE, nombre)
        d = os.path.join(base, "places", "scalable")
        os.makedirs(d, exist_ok=True)
        for name, emblem in EMBLEMS.items():
            for n in [name] + ALIASES.get(name, []):
                with open(os.path.join(d, n + ".svg"), "w", encoding="utf-8") as fh:
                    fh.write(svg(emblem))
        # Nautilus es la app Archivos: lleva su icono de siempre
        apps = os.path.join(base, "apps", "scalable")
        os.makedirs(apps, exist_ok=True)
        shutil.copyfile(os.path.join(HERE, "..", "oliba-files.svg"), os.path.join(apps, "org.gnome.Nautilus.svg"))
        with open(os.path.join(base, "index.theme"), "w", encoding="utf-8") as fh:
            fh.write(f"[Icon Theme]\nName={nombre.replace('Oliba', 'Oliba')}\nComment=Iconos de Oliba (carpetas propias; el resto, de {padre})\n"
                     f"Inherits={padre},Adwaita,hicolor\nDirectories=places/scalable,apps/scalable\n\n"
                     "[places/scalable]\nContext=Places\nSize=64\nMinSize=16\nMaxSize=512\nType=Scalable\n\n"
                     "[apps/scalable]\nContext=Applications\nSize=64\nMinSize=16\nMaxSize=512\nType=Scalable\n")
        print("tema generado en", base)


if __name__ == "__main__":
    main()
