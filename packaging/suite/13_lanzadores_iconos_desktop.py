#!/usr/bin/python3
"""Genera lanzadores, entradas .desktop e iconos con nombres limpios (sin prefijos ni sufijos)."""
import os, shutil
from rutas import PAQUETES, STAGE, SISTEMA as SYS
APPS = os.path.join(SYS, "Apps")
LIBEXEC = os.path.join(STAGE, "usr/libexec")
DESK = os.path.join(STAGE, "usr/share/applications")
ICONS_SVG = os.path.join(STAGE, "usr/share/icons/hicolor/scalable/apps")
ICONS_PNG = os.path.join(STAGE, "usr/share/icons/hicolor/256x256/apps")
for d in (os.path.join(STAGE, "usr/bin"), DESK, os.path.join(STAGE, "usr/share/icons"), LIBEXEC):
    if os.path.isdir(d):
        shutil.rmtree(d, ignore_errors=True)
for d in (LIBEXEC, DESK, ICONS_SVG, ICONS_PNG):
    os.makedirs(d, exist_ok=True)

APPS_META = [
    # slug, Name, source dir, categories, description, icon source, env, kind, requires
    ("music", "Música", "Music", "AudioVideo;Audio;", "Reproductor de música local", "Music/app/recursos/musickey.svg", {"MUSICKEY_DATOS": "data"}, "main", "python3-pyside6"),
    ("radio", "Radio", "Radio", "AudioVideo;Audio;Network;", "Radios de España con portadas y favoritas", "Radio/app/recursos/radiokey.svg", {"RADIO_DATOS": "data"}, "main", "python3-pyside6"),
    ("podcast", "Podcast", "Podcast", "AudioVideo;Audio;Network;", "Podcasts de España con episodios y progreso", "Podcast/app/recursos/podcastkey.svg", {"PODCASTKEY_DATOS": "data"}, "main", "python3-pyside6"),
    ("tube", "Tube", "Tube", "AudioVideo;Video;Network;", "Buscador y reproductor de vídeos de YouTube", "Tube/app/recursos/tubekey.svg", {"TUBE_DATOS": "data"}, "main", "python3-pyside6, yt-dlp"),
    ("agenda", "Agenda", "Agenda", "Office;Calendar;ContactManagement;", "Calendario y contactos con sincronización", "Agenda/app/recursos/agendakey.svg", {"AGENDAKEY_DATOS": "data"}, "main", "python3-pyside6, python3-cryptography, python3-keyring"),
    ("visor-imagenes", "Visor de imágenes", "Fotos", "Graphics;Viewer;RasterGraphics;", "Visor de imágenes", "Fotos/app/recursos/fotoskey.svg", {"FOTOSKEY_DATOS": "data"}, "main", "python3-pyside6"),
    ("mail", "Correo", "Mail", "Office;Email;Network;", "Cliente de correo IMAP con varias cuentas", "Mail/app/recursos/mailkey.svg", {"MAIL_DATOS": "data"}, "main", "python3-pyside6, python3-cryptography, python3-keyring"),
    ("chat", "Chat", "Chat", "Network;Chat;", "Cuentas de chat en pestañas", "Chat/app/recursos/chatkey.png", {"CHAT_DATOS": "data"}, "main", "python3-pyside6"),
    ("git", "Git", "Git", "Development;Network;", "Cliente de GitHub y proyectos git", "Git/app/recursos/gitkey.svg", {"GITKEY_DATOS": "data"}, "main", "python3-pyside6, python3-cryptography, python3-keyring, git"),
    ("torrent", "Torrent", "Torrent", "Network;FileTransfer;", "Gestor de descargas torrent con buscador", "Torrent/app/recursos/torrentkey.svg", {"TORRENTKEY_DATOS": "data"}, "main", "python3-pyside6, rb_libtorrent-python3"),
    ("visorstl", "Visor STL", "VisorSTL", "Graphics;3DGraphics;", "Visor 3D de archivos STL con medidas", "VisorSTL/app/recursos/visorstl.svg", {"VISORSTL_DATOS": "data"}, "main", "python3-pyside6"),
    ("python", "Python", "Python", "Development;IDE;", "Editor de Python con asistente e intérpretes", "Python/app/pythonkey/assets/logo.svg", {}, "python", "python3-pyside6, python3-jedi, python3-autopep8, python3-pyflakes"),
    ("medianas", "MediaNAS", "MediaNAS", "AudioVideo;Video;Network;", "Cliente de películas, series y TV de MediaNAS", "MediaNAS/medianas.png", {}, "medianas", "mpv-libs"),
    ("pdfparade", "PdfParade", "PdfParade", "Office;Graphics;", "Editor de PDF: textos, anotaciones y páginas", "PdfParade/pdfparade.png", {}, "pdfparade", ""),
    ("taskora", "Taskora", "Taskora", "Office;ProjectManagement;", "Convierte correos en tareas con tablero", "Taskora/taskora.png", {}, "taskora", ""),
]

# Tipos de archivo que abre cada app (sale en «Abrir con»; el visor de PDF predeterminado no se cambia)
TIPOS = {
    "music": ("%F", "audio/mpeg;audio/mp4;audio/x-m4a;audio/x-m4b;audio/aac;audio/flac;audio/x-flac;audio/ogg;"
              "audio/x-vorbis+ogg;audio/x-opus+ogg;audio/x-wav;audio/wav;audio/vnd.wave;audio/x-aiff;audio/x-ms-wma;"
              "audio/x-matroska;audio/x-ape;audio/x-wavpack;audio/x-musepack;"),
    "visorstl": ("%f", "model/stl;application/sla;application/vnd.ms-pki.stl;model/x.stl-binary;model/x.stl-ascii;"),
    "pdfparade": ("%f", "application/pdf;"),
    "torrent": ("%U", "application/x-bittorrent;x-scheme-handler/magnet;"),
    "python": ("%F", "text/x-python;text/x-python3;"),
}


def una_ventana(programa, ident):
    """Para los programas ya compilados: si está abierto, se trae al frente en vez de abrir otro. No hay
    forma de pasarle el archivo, así que se avisa de cómo abrirlo."""
    return [f'BIN="{programa}"', f'PID="${{XDG_RUNTIME_DIR:-/tmp}}/suite-{slug}.pid"',
            'viejo="$(cat "$PID" 2>/dev/null)"',
            'if [ -n "$viejo" ] && [ "$(readlink "/proc/$viejo/exe" 2>/dev/null)" = "$BIN" ]; then',
            f'    qt-shell-labwc msg activar "{ident}" >/dev/null 2>&1',
            f'    [ $# -eq 0 ] || notify-send -a "{name}" -i {PAQUETES[slug]} "{name} ya está abierto" '
            f'"Arrastra el archivo a su ventana o ábrelo con Archivo → Abrir."',
            '    exit 0', 'fi', 'echo $$ > "$PID"', 'exec "$BIN" "$@"']


for slug, name, src, cats, desc, iconrel, env, kind, requires in APPS_META:
    lines = ["#!/bin/sh", f"# {name}", f'DATA="${{XDG_DATA_HOME:-$HOME/.local/share}}/{slug}"',
             'mkdir -p "$DATA"', "export QT_QPA_PLATFORMTHEME=lxqt"]
    if kind == "main":
        lines += ['export PYTHONPATH="/usr/share/titan/suite/Sistema/Python/comun${PYTHONPATH:+:$PYTHONPATH}"']
        for var, _val in env.items():
            lines.append(f'export {var}="$DATA"')
        lines.append(f'exec /usr/bin/python3 -s /usr/share/titan/suite/Sistema/Apps/{src}/app/main.py "$@"')
    elif kind == "python":
        lines += ['export PYTHONPATH="/usr/share/titan/suite/Sistema/Apps/Python/app:/usr/share/titan/suite/Sistema/Python/comun${PYTHONPATH:+:$PYTHONPATH}"',
                  'exec /usr/bin/python3 -s -m pythonkey "$@"']
    elif kind == "medianas":
        # La sesión sigue en ~/.config/medianas-cliente (la misma de siempre). XDG_DATA_HOME aparte:
        # el programa se crea su propio lanzador ahí y saldría repetido en el menú.
        lines += ['export XDG_DATA_HOME="$DATA/xdg"', 'mkdir -p "$DATA/xdg"',
                  'export MEDIANAS_APP_ID="medianas-cliente"', 'export MEDIANAS_APP_NOMBRE="MediaNAS"',
                  *una_ventana("/usr/share/titan/suite/Sistema/Apps/MediaNAS/medianas-cliente", "medianas-cliente")]
    elif kind == "pdfparade":
        # Lleva su propio Qt, sin el tema de LXQt: con el portal sabe si el escritorio está en oscuro
        lines += ['export QT_QPA_PLATFORMTHEME=xdgdesktopportal',
                  'export XDG_CONFIG_HOME="$DATA/config"', 'export XDG_CACHE_HOME="$DATA/cache"',
                  'mkdir -p "$DATA/config" "$DATA/cache"',
                  *una_ventana("/usr/share/titan/suite/Sistema/Apps/PdfParade/PdfParade", "PdfParade")]
    elif kind == "taskora":
        lines.append('exec /usr/share/titan/suite/Sistema/Apps/Taskora/taskora-linux-amd64 -datos "$DATA" "$@"')
    wp = os.path.join(LIBEXEC, slug)
    open(wp, "w").write("\n".join(lines) + "\n")
    os.chmod(wp, 0o755)
    # icono
    src_icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "iconos", PAQUETES[slug] + ".svg")
    if os.path.exists(src_icon):
        iconrel = src_icon
    else:
        src_icon = os.path.join(APPS, iconrel)
    ext = os.path.splitext(iconrel)[1].lower()
    # Icono con el nombre del paquete: «git» o «python» los taparía el tema de iconos
    icon_name = PAQUETES[slug]
    if os.path.exists(src_icon):
        if ext == ".svg":
            shutil.copy2(src_icon, os.path.join(ICONS_SVG, f"{icon_name}.svg"))
        else:
            shutil.copy2(src_icon, os.path.join(ICONS_PNG, f"{icon_name}.png"))
    else:
        icon_name = "application-x-executable"
        print("sin icono", slug, src_icon)
    extra = " %U" if slug in ("taskora", "visor-imagenes") else ""
    extra_lines = ""
    if slug in TIPOS:
        extra, extra_lines = " " + TIPOS[slug][0], f"MimeType={TIPOS[slug][1]}\n"
    if slug == "visor-imagenes":
        extra_lines = ("MimeType=image/png;image/jpeg;image/jpg;image/webp;image/gif;image/bmp;image/tiff;"
                       "image/svg+xml;image/avif;image/heic;image/heif;image/x-icon;image/vnd.microsoft.icon;"
                       "image/x-portable-pixmap;image/x-portable-anymap;image/x-xbitmap;image/x-xpixmap;\n"
                       "Keywords=imagenes;fotos;visor;galeria;\n")
    fichero = "medianas-cliente" if slug == "medianas" else slug
    desk = f"""[Desktop Entry]
Type=Application
Version=1.0
Name={name}
GenericName={desc}
Comment={desc}
Exec=/usr/libexec/{slug}{extra}
Icon={icon_name}
Terminal=false
Categories={cats.rstrip(';')};
StartupNotify=true
StartupWMClass={fichero}
{extra_lines}"""
    open(os.path.join(DESK, f"{fichero}.desktop"), "w").write(desk)
    if slug == "pdfparade":
        alias = desk.replace("[Desktop Entry]\n", "[Desktop Entry]\nNoDisplay=true\n", 1)
        open(os.path.join(DESK, "PdfParade.desktop"), "w").write(alias)

print("assets generados:", len(APPS_META))
