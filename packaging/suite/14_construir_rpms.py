#!/usr/bin/python3
import os, subprocess, shutil, sys
from rutas import COMUN, ELEGIDAS, LOCALES, PAQUETES, RPMS, SPECS, STAGE
for d in (SPECS, RPMS):
    os.makedirs(d, exist_ok=True)
for f in os.listdir(RPMS):
    fp = os.path.join(RPMS, f)
    shutil.rmtree(fp) if os.path.isdir(fp) else os.remove(fp)

APPS = [
    ("music", "Música", "Music", "python3-pyside6"),
    ("radio", "Radio", "Radio", "python3-pyside6"),
    ("podcast", "Podcast", "Podcast", "python3-pyside6"),
    ("tube", "Tube", "Tube", "python3-pyside6, yt-dlp"),
    ("agenda", "Agenda", "Agenda", "python3-pyside6, python3-cryptography, python3-keyring"),
    ("visor-imagenes", "Visor de imágenes", "Fotos", "python3-pyside6"),
    ("mail", "Correo", "Mail", "python3-pyside6, python3-cryptography, python3-keyring"),
    ("chat", "Chat", "Chat", "python3-pyside6"),
    ("git", "Git", "Git", "python3-pyside6, python3-cryptography, python3-keyring, git"),
    ("torrent", "Torrent", "Torrent", "python3-pyside6, rb_libtorrent-python3"),
    ("visorstl", "Visor STL", "VisorSTL", "python3-pyside6"),
    ("python", "Python", "Python", "python3-pyside6, python3-jedi, python3-autopep8, python3-pyflakes"),
    ("medianas", "MediaNAS", "MediaNAS", "mpv-libs"),
    ("pdfparade", "PdfParade", "PdfParade", "libnotify"),
    ("taskora", "Taskora", "Taskora", ""),
]
HEAD = '''%global debug_package %{nil}
%global __os_install_post %{nil}
'''

def build(name, version, release, summary, desc, files_spec, install_cmds, requires=(), extra=""):
    spec = f'''{HEAD}Name:           {name}
Version:        {version}
Release:        {release}
Summary:        {summary}
License:        MIT
BuildArch:      x86_64
{extra}
{chr(10).join("Requires:       " + r.strip() for r in requires if r.strip())}

%description
{desc}

%install
rm -rf %{{buildroot}}
mkdir -p %{{buildroot}}
{install_cmds}
# El árbol puede venir de un disco o una copia sin permisos para los demás: en el sistema lo lee cualquier usuario
chmod -R u=rwX,go=rX %{{buildroot}}/usr/share/oliba
if find %{{buildroot}} ! -type l ! -perm -o=r | grep .; then echo "archivos que un usuario no puede leer" >&2; exit 1; fi

%files
{files_spec}

%post
update-desktop-database -q /usr/share/applications 2>/dev/null || :
gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor 2>/dev/null || :

%postun
update-desktop-database -q /usr/share/applications 2>/dev/null || :
gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor 2>/dev/null || :
'''
    sp = os.path.join(SPECS, f"{name}.spec")
    open(sp, "w").write(spec)
    r = subprocess.run(["rpmbuild", "-bb", "--define", f"_rpmdir {RPMS}", "--define", "dist .fc45", sp],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print("ERROR build", name); print(r.stderr[-1200:]); sys.exit(1)
    print("OK", name)

PUBLICACION = "9"
PROPIAS = {"medianas": "8"}        # las que van por su cuenta
COMUN_MINIMO = {"medianas": "8", "pdfparade": "8"}
# Las bibliotecas que PdfParade lleva dentro son solo suyas: ni se ofrecen a otros programas ni se piden al sistema
SOLO_SUYAS = """%global __provides_exclude_from ^%{_datadir}/oliba/suite/Sistema/Apps/PdfParade/_internal/.*$
%global __requires_exclude_from ^%{_datadir}/oliba/suite/Sistema/Apps/PdfParade/_internal/.*$"""
# El primer oliba-desktop cuyo oliba_common trae BarraPestanas y Pestanas (de ahí salen las pestañas)
ESCRITORIO = "oliba-desktop >= 1.3-49"
build(COMUN, "1.0", PUBLICACION, "Módulos comunes de las aplicaciones de la suite",
      "Temas, decoración y utilidades compartidas por las aplicaciones de la suite.",
      "%{_datadir}/oliba/suite/Sistema/Python/comun",
      "mkdir -p %{buildroot}/usr/share/oliba/suite/Sistema/Python\n"
      f"cp -a {STAGE}/usr/share/oliba/suite/Sistema/Python/comun %{{buildroot}}/usr/share/oliba/suite/Sistema/Python/",
      requires=("python3", ESCRITORIO))

for slug, name, src, req in APPS:
    if slug not in ELEGIDAS:
        continue
    pkg = PAQUETES[slug]
    fichero = "medianas-cliente" if slug == "medianas" else slug
    reqs = [f"{COMUN} >= 1.0-{COMUN_MINIMO.get(slug, PUBLICACION)}"] + ([r.strip() for r in req.split(",") if r.strip()] if req else [])
    files = [f"%{{_datadir}}/oliba/suite/Sistema/Apps/{src}", f"%{{_libexecdir}}/{slug}",
             f"%{{_datadir}}/applications/{fichero}.desktop"]
    if slug == "pdfparade":
        files.append("%{_datadir}/applications/PdfParade.desktop")
    for base in ("/usr/share/icons/hicolor/scalable/apps", "/usr/share/icons/hicolor/256x256/apps"):
        d = os.path.join(STAGE, base.lstrip("/"))
        for f in os.listdir(d) if os.path.isdir(d) else []:
            if f.startswith(f"{pkg}."):
                files.append(f"%{{_datadir}}/icons/hicolor/{base.split('/hicolor/',1)[1]}/{f}")
    install = ("mkdir -p %{buildroot}/usr/share/oliba/suite/Sistema/Apps %{buildroot}/usr/libexec "
               "%{buildroot}/usr/share/applications %{buildroot}/usr/share/icons/hicolor/scalable/apps "
               "%{buildroot}/usr/share/icons/hicolor/256x256/apps\n"
               f"cp -a {STAGE}/usr/share/oliba/suite/Sistema/Apps/{src} %{{buildroot}}/usr/share/oliba/suite/Sistema/Apps/\n"
               f"install -m 755 {STAGE}/usr/libexec/{slug} %{{buildroot}}/usr/libexec/\n"
               f"install -m 644 {STAGE}/usr/share/applications/{fichero}.desktop %{{buildroot}}/usr/share/applications/\n")
    if slug == "pdfparade":
        install += f"install -m 644 {STAGE}/usr/share/applications/PdfParade.desktop %{{buildroot}}/usr/share/applications/\n"
    for base in ("/usr/share/icons/hicolor/scalable/apps", "/usr/share/icons/hicolor/256x256/apps"):
        d = os.path.join(STAGE, base.lstrip("/"))
        for f in os.listdir(d) if os.path.isdir(d) else []:
            if f.startswith(f"{pkg}."):
                install += f"install -m 644 {d}/{f} %{{buildroot}}/usr/share/icons/hicolor/{base.split('/hicolor/',1)[1]}/\n"
    build(pkg, "1.0", PROPIAS.get(slug, PUBLICACION), f"{name}",
          f"{name} — aplicación de la suite adaptada al escritorio (decoración y tema claro/oscuro).",
          "\n".join(files), install, requires=reqs, extra=SOLO_SUYAS if slug == "pdfparade" else "")
# Copia para la ISO; se quitan las versiones anteriores del mismo paquete
os.makedirs(LOCALES, exist_ok=True)
for raiz, _d, ficheros in os.walk(RPMS):
    for f in ficheros:
        nombre = f.rsplit("-", 2)[0]
        for viejo in os.listdir(LOCALES):
            if viejo.endswith(".rpm") and viejo.rsplit("-", 2)[0] == nombre:
                os.remove(os.path.join(LOCALES, viejo))
        shutil.copy2(os.path.join(raiz, f), LOCALES)
print("RPM construidos en", RPMS, "y copiados a", LOCALES)
