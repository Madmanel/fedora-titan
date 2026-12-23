#!/usr/bin/python3
"""Genera lanzadores, entradas .desktop e iconos con nombres limpios (sin prefijos ni sufijos)."""
import os, shutil
STAGE = "/tmp/opencode/titan-suite-stage"
SYS = os.path.join(STAGE, "usr/share/titan/suite/Sistema")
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
    ("music", "Music", "Music", "AudioVideo;Audio;", "Reproductor de música local", "Music/app/recursos/musickey.svg", {"MUSICKEY_DATOS": "data"}, "main", "python3-pyside6"),
    ("radio", "Radio", "Radio", "AudioVideo;Audio;Network;", "Radios de España con portadas y favoritas", "Radio/app/recursos/radiokey.svg", {"RADIO_DATOS": "data"}, "main", "python3-pyside6"),
    ("podcast", "Podcast", "Podcast", "AudioVideo;Audio;Network;", "Podcasts de España con episodios y progreso", "Podcast/app/recursos/podcastkey.svg", {"PODCASTKEY_DATOS": "data"}, "main", "python3-pyside6"),
    ("tube", "Tube", "Tube", "AudioVideo;Video;Network;", "Buscador y reproductor de vídeos de YouTube", "Tube/app/recursos/tubekey.svg", {"TUBE_DATOS": "data"}, "main", "python3-pyside6, yt-dlp"),
    ("agenda", "Agenda", "Agenda", "Office;Calendar;ContactManagement;", "Calendario y contactos con sincronización", "Agenda/app/recursos/agendakey.svg", {"AGENDAKEY_DATOS": "data"}, "main", "python3-pyside6, python3-cryptography, python3-keyring"),
    ("visor-imagenes", "Visor de imágenes", "Fotos", "Graphics;Viewer;RasterGraphics;", "Visor de imágenes", "Fotos/app/recursos/fotoskey.svg", {"FOTOSKEY_DATOS": "data"}, "main", "python3-pyside6"),
    ("mail", "Mail", "Mail", "Office;Email;Network;", "Cliente de correo IMAP con varias cuentas", "Mail/app/recursos/mailkey.svg", {"MAIL_DATOS": "data"}, "main", "python3-pyside6, python3-cryptography, python3-keyring"),
    ("chat", "Chat", "Chat", "Network;Chat;", "Cuentas de chat en pestañas", "Chat/app/recursos/chatkey.png", {"CHAT_DATOS": "data"}, "main", "python3-pyside6"),
    ("git", "Git", "Git", "Development;Network;", "Cliente de GitHub y proyectos git", "Git/app/recursos/gitkey.svg", {"GITKEY_DATOS": "data"}, "main", "python3-pyside6, python3-cryptography, python3-keyring, git"),
    ("torrent", "Torrent", "Torrent", "Network;FileTransfer;", "Gestor de descargas torrent con buscador", "Torrent/app/recursos/torrentkey.svg", {"TORRENTKEY_DATOS": "data"}, "main", "python3-pyside6, rb_libtorrent-python3"),
    ("visorstl", "Visor STL", "VisorSTL", "Graphics;3DGraphics;", "Visor 3D de archivos STL con medidas", "VisorSTL/app/recursos/visorstl.svg", {"VISORSTL_DATOS": "data"}, "main", "python3-pyside6"),
    ("connorai", "ConnorAi", "ConnorAi", "Development;Network;", "Asistente de IA con archivos y terminal", "ConnorAi/recursos/icono-512.png", {}, "connorai", "python3-pyside6, python3-tkinter"),
    ("python", "Python", "Python", "Development;IDE;", "Editor de Python con asistente e intérpretes", "Python/app/pythonkey/assets/logo.svg", {}, "python", "python3-pyside6, python3-jedi, python3-autopep8, python3-pyflakes"),
    ("medianas", "MediaNAS", "MediaNAS", "AudioVideo;Video;Network;", "Cliente de películas, series y TV de MediaNAS", "MediaNAS/medianas.png", {}, "medianas", "mpv-libs"),
    ("pdfparade", "PdfParade", "PdfParade", "Office;Graphics;", "Editor de PDF: textos, anotaciones y páginas", "PdfParade/pdfparade.png", {}, "pdfparade", ""),
    ("taskora", "Taskora", "Taskora", "Office;ProjectManagement;", "Convierte correos en tareas con tablero", "Taskora/taskora.png", {}, "taskora", ""),
]

for slug, name, src, cats, desc, iconrel, env, kind, requires in APPS_META:
    lines = ["#!/bin/sh", f"# {name}", f'DATA="${{XDG_DATA_HOME:-$HOME/.local/share}}/{slug}"',
             'mkdir -p "$DATA"', "export QT_QPA_PLATFORMTHEME=lxqt"]
    if kind == "main":
        lines += ['export PYTHONPATH="/usr/share/titan/suite/Sistema/Python/comun${PYTHONPATH:+:$PYTHONPATH}"']
        for var, _val in env.items():
            lines.append(f'export {var}="$DATA"')
        lines.append(f'exec /usr/bin/python3 /usr/share/titan/suite/Sistema/Apps/{src}/app/main.py "$@"')
    elif kind == "connorai":
        lines += ['export TERMIA_HOME="$DATA"',
                  'export PYTHONPATH="/usr/share/titan/suite/Sistema/Python/comun${PYTHONPATH:+:$PYTHONPATH}"',
                  f'exec /usr/bin/python3 /usr/share/titan/suite/Sistema/Apps/ConnorAi/connorai.py "$@"']
    elif kind == "python":
        lines += ['export PYTHONPATH="/usr/share/titan/suite/Sistema/Apps/Python/app:/usr/share/titan/suite/Sistema/Python/comun${PYTHONPATH:+:$PYTHONPATH}"',
                  'exec /usr/bin/python3 -m pythonkey "$@"']
    elif kind == "medianas":
        lines += ['export XDG_CONFIG_HOME="$DATA/config"', 'export XDG_CACHE_HOME="$DATA/cache"',
                  'export XDG_DATA_HOME="$DATA/xdg"', 'mkdir -p "$DATA/xdg" "$DATA/config" "$DATA/cache"',
                  'export MEDIANAS_APP_ID="medianas"', 'export MEDIANAS_APP_NOMBRE="MediaNAS"',
                  'exec /usr/share/titan/suite/Sistema/Apps/MediaNAS/medianas-cliente "$@"']
    elif kind == "pdfparade":
        lines += ['export XDG_CONFIG_HOME="$DATA/config"', 'export XDG_CACHE_HOME="$DATA/cache"',
                  'mkdir -p "$DATA/config" "$DATA/cache"',
                  'exec /usr/share/titan/suite/Sistema/Apps/PdfParade/PdfParade "$@"']
    elif kind == "taskora":
        lines.append('exec /usr/share/titan/suite/Sistema/Apps/Taskora/taskora-linux-amd64 -datos "$DATA" "$@"')
    wp = os.path.join(LIBEXEC, slug)
    open(wp, "w").write("\n".join(lines) + "\n")
    os.chmod(wp, 0o755)
    # icono
    src_icon = os.path.join(APPS, iconrel)
    ext = os.path.splitext(iconrel)[1].lower()
    icon_name = slug
    if os.path.exists(src_icon):
        if ext == ".svg":
            shutil.copy2(src_icon, os.path.join(ICONS_SVG, f"{slug}.svg"))
        else:
            shutil.copy2(src_icon, os.path.join(ICONS_PNG, f"{slug}.png"))
    else:
        icon_name = "application-x-executable"
        print("sin icono", slug, src_icon)
    extra = " %U" if slug in ("pdfparade", "taskora", "visor-imagenes", "visorstl") else ""
    extra_lines = ""
    if slug == "visor-imagenes":
        extra_lines = ("MimeType=image/png;image/jpeg;image/jpg;image/webp;image/gif;image/bmp;image/tiff;"
                       "image/svg+xml;image/avif;image/heic;image/heif;image/x-icon;image/vnd.microsoft.icon;"
                       "image/x-portable-pixmap;image/x-portable-anymap;image/x-xbitmap;image/x-xpixmap;\n"
                       "Keywords=imagenes;fotos;visor;galeria;\n")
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
StartupWMClass={slug}
{extra_lines}"""
    open(os.path.join(DESK, f"{slug}.desktop"), "w").write(desk)
    if slug == "pdfparade":
        alias = desk.replace("[Desktop Entry]\n", "[Desktop Entry]\nNoDisplay=true\n", 1)
        open(os.path.join(DESK, "PdfParade.desktop"), "w").write(alias)

print("assets generados:", len(APPS_META))
