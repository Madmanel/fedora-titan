#!/usr/bin/python3
"""Traslada los ajustes de quien actualiza desde las versiones en las que todo se llamaba «titan».

Copia, no mueve: lo antiguo se queda donde estaba y se puede volver atrás. Lo que comparten las dos versiones (apps
ancladas, atajos, fondo…) se corrige en su sitio, con una copia previa en ~/.local/state/oliba/antes.
Lo llama oliba-setup-user al entrar y, por si se abre una app sin haber cerrado la sesión, oliba_idioma.

  python3 -m oliba_traslado mirar     enseña lo que haría
  python3 -m oliba_traslado hacer     lo hace
  python3 -m oliba_traslado limpiar   borra lo antiguo, cuando ya no se quiera volver atrás
  python3 -m oliba_traslado volver    lo deshace, para reinstalar la versión anterior (lo usa volver-atras.sh)"""
import glob
import os
import re
import shutil
import subprocess
import sys

HOME = os.path.expanduser("~")
CONFIG = os.environ.get("XDG_CONFIG_HOME") or os.path.join(HOME, ".config")
DATOS = os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local/share")
ESTADO = os.environ.get("XDG_STATE_HOME") or os.path.join(HOME, ".local/state")
CACHE = os.environ.get("XDG_CACHE_HOME") or os.path.join(HOME, ".cache")
RAIZ = os.environ.get("OLIBA_RAIZ", "")                          # solo para las pruebas
MARCA = os.path.join(ESTADO, "oliba/traslado")
ANTES = os.path.join(ESTADO, "oliba/antes")
SELLO = RAIZ + "/var/lib/oliba/traslado"                          # lo cambia el paquete cada vez que sustituye al antiguo
VUELTO = "vuelto "      # en la marca: se ha vuelto atrás, y no se traslada hasta que otra instalación cambie el sello
APPS = [os.path.join(DATOS, "applications"), RAIZ + "/usr/share/applications", RAIZ + "/usr/local/share/applications"]

# Carpetas propias. La caché no hace falta: se vuelve a crear sola
CARPETAS = [(b, v, n) for b, v, n in (
    (CONFIG, "Titan", "Oliba"), (CONFIG, "titan", "oliba"), (CONFIG, "titan-mail", "oliba-mail"),
    (DATOS, "titan", "oliba"), (DATOS, "titan-mail", "oliba-mail"), (DATOS, "titan-removed", "oliba-removed"),
    (ESTADO, "titan", "oliba"), (ESTADO, "titan-mail", "oliba-mail"))]
LLAVERO = "titan-remote"      # con qué nombre guardaba las contraseñas Escritorio remoto
COLA = "salida"      # correos programados: esta se mueve. Con dos copias, al volver atrás saldrían otra vez
SDUSER = os.path.join(CONFIG, "systemd/user")
RCLONE = os.path.join(CONFIG, "rclone/rclone.conf")


def leer(ruta):
    try:
        with open(ruta, encoding="utf-8", newline="") as fh:
            return fh.read()
    except (OSError, UnicodeDecodeError):
        return None


def escribir(ruta, texto):
    """Lo sustituye de golpe, con los permisos que tuviera. Si es un enlace, cambia el archivo al que apunta."""
    ruta = os.path.realpath(ruta)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + ".oliba-tmp"
    modo = os.stat(ruta).st_mode & 0o7777 if os.path.exists(ruta) else 0o600
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8", newline="") as fh:
        fh.write(texto)
    os.chmod(tmp, modo)
    os.replace(tmp, ruta)


def compartidos():
    """Archivos de ajustes que leen las dos versiones."""
    for patron in (CONFIG + "/qt-shell/*.json", CONFIG + "/wayfire.ini", CONFIG + "/lxqt/*.conf",
                   CONFIG + "/gtk-[34].0/settings.ini", CONFIG + "/mimeapps.list", DATOS + "/applications/mimeapps.list",
                   CONFIG + "/autostart/*.desktop", DATOS + "/applications/*.desktop"):
        yield from sorted(glob.glob(patron))


def existe(x):
    """¿Se llama ya así la app o la orden?"""
    return (os.path.exists(f"{RAIZ}/usr/bin/oliba-{x}") or
            any(os.path.exists(f"{a}/oliba-{x}.desktop") for a in APPS))


def cambiar(s, de="titan", a="oliba"):
    """Los nombres de apps, órdenes, carpetas e iconos dentro de un archivo de ajustes. Un nombre solo se cambia si
    existe el nuevo: el de una app que aún no se ha actualizado se queda, y cambiará cuando lo haga."""
    De, A = de.capitalize(), a.capitalize()
    # una orden con su ruta, también de instalaciones a mano en la carpeta personal, y el nombre suelto de una app
    s = re.sub(rf"(?:(?:~|\$HOME|\$\{{HOME\}}|{re.escape(HOME)}|/usr)[\w./-]*/bin/)?(?<![\w.@-]){de}-([a-z0-9]+(?:-[a-z0-9]+)*)(?![\w@-])",
               lambda m: ("/usr/bin/" if "/bin/" in m[0] else "") + f"{a}-{m[1]}" if existe(m[1]) else m[0], s)
    s = re.sub(rf"/usr/share/backgrounds/{de}/", f"/usr/share/backgrounds/{a}/", s)
    s = re.sub(rf"(?m)^((?:icon_theme|gtk-icon-theme-name)\s*=\s*){De}(-Dark)?[ \t]*$", rf"\g<1>{A}\2", s)
    s = re.sub(rf"(?m)^# {De} · ", f"# {A} · ", s)                         # el rótulo de wayfire.ini
    return re.sub(rf"(?m)^{de}(\s*=\s*/usr/bin/{a}-)", rf"{a}\1", s)       # el arranque de la sesión, en wayfire.ini


def _copiar_carpeta(vieja, nueva):
    """Lo que falta y lo que sea más nuevo en la antigua. En Btrfs no ocupa más, porque comparte los datos."""
    if not os.path.isdir(vieja) or os.path.islink(vieja):
        return
    os.makedirs(nueva, 0o700, exist_ok=True)
    cosas = [os.path.join(vieja, x) for x in os.listdir(vieja) if x != COLA]
    if not cosas:
        return
    r = subprocess.run(["cp", "-a", "--update", "--reflink=auto", "-t", nueva, "--", *cosas],
                       env={**os.environ, "LC_ALL": "C"}, capture_output=True, text=True)
    if r.returncode:
        raise OSError(f"no se ha podido copiar {vieja}: {r.stderr.strip()[-300:]}")


def _cola(de, a):
    """Los correos programados pasan de una cola a otra."""
    origen, destino = (os.path.join(DATOS, f"{x.lower()}-mail", COLA) for x in (de, a))
    for ruta in sorted(glob.glob(glob.escape(origen) + "/*")):
        with open(ruta, "rb") as fh:
            correo = fh.read()
        nuevo = re.sub(rb"(?mi)^X-%s-Cuenta:" % de.encode(), b"X-%s-Cuenta:" % a.encode(), correo, count=1)
        os.makedirs(destino, 0o700, exist_ok=True)
        final = os.path.join(destino, os.path.basename(ruta))
        with open(os.open(final + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as fh:
            fh.write(nuevo)
        shutil.copystat(ruta, final + ".tmp")
        os.unlink(ruta)                         # antes de darlo por puesto: mejor en ninguna que saliendo dos veces
        os.replace(final + ".tmp", final)


def _drive(de, a):
    """Google Drive: el acceso guardado en rclone, lo que quede por subir y el servicio que lo monta al entrar."""
    s = leer(RCLONE)
    if s:
        hay = set(re.findall(r"(?m)^\[(.+)\]\s*$", s))
        for m in re.finditer(rf"(?ms)^\[{de}-(.+?)\][^\S\n]*\n(.*?)(?=^\[|\Z)", s):
            if f"{a}-{m[1]}" not in hay:
                s = s.rstrip("\n") + f"\n\n[{a}-{m[1]}]\n{m[2].rstrip()}\n"
        if s != leer(RCLONE):
            escribir(RCLONE, s)
    for vfs in ("vfs", "vfsMeta"):
        for d in glob.glob(f"{glob.escape(CACHE)}/rclone/{vfs}/{de}-*"):
            _copiar_carpeta(d, os.path.join(os.path.dirname(d), a + os.path.basename(d)[len(de):]))
    for enlace in glob.glob(f"{glob.escape(SDUSER)}/{de}-session.target.wants/{de}-drive@*.service"):
        nombre = a + os.path.basename(enlace)[len(de):]
        destino = os.path.join(SDUSER, f"{a}-session.target.wants", nombre)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        if not os.path.lexists(destino):
            os.symlink(f"/usr/lib/systemd/user/{a}-drive@.service", destino)


def corregir():
    """Los ajustes compartidos. Es rápido: se repite en cada entrada, por las apps que se actualicen después."""
    for ruta in compartidos():
        s = leer(ruta)
        if s is None or "itan" not in s:
            continue
        nuevo = cambiar(s)
        if nuevo == s:
            continue
        copia = os.path.join(ANTES, os.path.relpath(ruta, HOME))
        if not os.path.exists(copia):
            os.makedirs(os.path.dirname(copia), 0o700, exist_ok=True)
            shutil.copy2(ruta, copia)
        escribir(ruta, nuevo)
    # Lanzadores a mano de una app que ya trae el sistema: con otro nombre saldría dos veces en el menú
    for ruta in glob.glob(DATOS + "/applications/titan-*.desktop"):
        x = os.path.basename(ruta)[len("titan-"):-len(".desktop")]
        if os.path.exists(f"{RAIZ}/usr/share/applications/oliba-{x}.desktop"):
            os.makedirs(ANTES + "/lanzadores", 0o700, exist_ok=True)
            os.replace(ruta, os.path.join(ANTES, "lanzadores", os.path.basename(ruta)))


def hacer(entrada=True):
    """Todo. entrada: al empezar la sesión; si no, desde una app, y al entrar se repasa lo que haya cambiado entretanto."""
    corregir()
    marca, sello = leer(MARCA), (leer(SELLO) or "").strip()
    if marca is not None and (not (entrada or marca.startswith(VUELTO)) or marca.strip() == "entrada " + sello):
        return
    if any(os.path.isdir(os.path.join(b, v)) for b, v, _ in CARPETAS):
        for b, v, n in CARPETAS:
            vieja, nueva = os.path.join(b, v), os.path.join(b, n)
            _copiar_carpeta(vieja, nueva)
            for ruta in glob.glob(glob.escape(nueva) + "/*.conf") + glob.glob(glob.escape(nueva) + "/*.json"):
                s = leer(ruta)
                if s and cambiar(s) != s:
                    escribir(ruta, cambiar(s))
        _cola("Titan", "Oliba")
    _drive("titan", "oliba")
    os.makedirs(os.path.dirname(MARCA), exist_ok=True)
    escribir(MARCA, ("entrada " if entrada else "app ") + sello + "\n")


def volver():
    """Deja los ajustes como los lee la versión anterior, con los cambios que se hayan hecho desde entonces."""
    _cola("Oliba", "Titan")
    for b, v, n in CARPETAS:
        vieja, nueva = os.path.join(b, v), os.path.join(b, n)
        _copiar_carpeta(nueva, vieja)
        for ruta in glob.glob(glob.escape(vieja) + "/*.conf") + glob.glob(glob.escape(vieja) + "/*.json"):
            s = leer(ruta)
            if s and cambiar(s, "oliba", "titan") != s:
                escribir(ruta, cambiar(s, "oliba", "titan"))
    for sobra in ("traslado", "antes"):          # venían en ~/.local/state/oliba
        ruta = os.path.join(ESTADO, "titan", sobra)
        shutil.rmtree(ruta, ignore_errors=True) if os.path.isdir(ruta) else os.path.exists(ruta) and os.unlink(ruta)
    _drive("oliba", "titan")
    for ruta in compartidos():
        s = leer(ruta)
        if s and cambiar(s, "oliba", "titan") != s:
            escribir(ruta, cambiar(s, "oliba", "titan"))
    for ruta in glob.glob(ANTES + "/lanzadores/*.desktop"):
        os.replace(ruta, os.path.join(DATOS, "applications", os.path.basename(ruta)))
    # Hasta que se cambie el paquete, lo que se abra (el aviso de correo, cada 5 minutos) no debe repetir el traslado
    escribir(MARCA, VUELTO + (leer(SELLO) or "").strip() + "\n")


def limpiar():
    """Borra las copias antiguas. Solo si todo se trasladó al entrar y no queda ninguna app que las use."""
    if not (leer(MARCA) or "").startswith("entrada"):
        sys.exit("Aún no se han trasladado los ajustes: cierra la sesión y vuelve a entrar.")
    if os.path.isdir(RAIZ + "/usr/share/titan"):
        sys.exit("Queda alguna app sin actualizar que usa los nombres antiguos.")
    if glob.glob(os.path.join(DATOS, "titan-mail", COLA, "*")):
        sys.exit("Quedan correos programados sin trasladar.")
    viejas = [os.path.join(b, v) for b, v, _ in CARPETAS] + [os.path.join(CACHE, "titan"), os.path.join(CACHE, "titan-mail")]
    viejas = [v for v in viejas if os.path.isdir(v)]
    s = leer(RCLONE) or ""
    hay = set(re.findall(r"(?m)^\[(.+)\]\s*$", s))
    remotos = [x for x in hay if x.startswith("titan-") and "oliba-" + x[len("titan-"):] in hay]
    enlaces = glob.glob(glob.escape(SDUSER) + "/titan-session.target.wants/titan-drive@*.service")
    print("Se borrará, sin vuelta atrás:", *viejas, *(f"acceso duplicado a Drive ({x})" for x in remotos), sep="\n  ")
    if input("Escribe «borrar» para seguir: ").strip() != "borrar":
        return
    for v in viejas:
        shutil.rmtree(v)
    for x in remotos:
        s = re.sub(rf"(?ms)^\[{re.escape(x)}\][^\S\n]*\n.*?(?=^\[|\Z)", "", s)
    if remotos:
        escribir(RCLONE, s)
    for e in enlaces:
        os.unlink(e)


def mirar():
    for b, v, n in CARPETAS:
        if os.path.isdir(os.path.join(b, v)):
            print("copiar  ", os.path.join(b, v), "→", os.path.join(b, n))
    for ruta in compartidos():
        s = leer(ruta) or ""
        for viejo, nuevo in zip(s.splitlines(), cambiar(s).splitlines()):
            if viejo != nuevo:
                print("cambiar ", ruta + ":", viejo.strip(), "→", nuevo.strip())
            elif re.search(r"(?i)titan", viejo):
                print("se queda", ruta + ":", viejo.strip())
    for x in re.findall(r"(?m)^\[(titan-.+)\]", leer(RCLONE) or "") + glob.glob(SDUSER + "/titan-session.target.wants/*"):
        print("Drive   ", x)


def desde_app():
    """Al abrir una app: solo cuesta mirar si está la marca."""
    marca = leer(MARCA)
    if marca is not None and (not marca.startswith(VUELTO) or marca == VUELTO + (leer(SELLO) or "").strip() + "\n"):
        return
    if os.geteuid() == 0 or not any(os.path.isdir(os.path.join(b, v)) for b, v, _ in CARPETAS):
        return
    try:
        hacer(entrada=False)
    except Exception as e:           # nunca impide abrir la app; al entrar se vuelve a intentar
        print("oliba-traslado:", e, file=sys.stderr)


if __name__ == "__main__":
    orden = {"mirar": mirar, "hacer": hacer, "volver": volver, "limpiar": limpiar}.get(" ".join(sys.argv[1:]))
    if not orden:
        sys.exit(__doc__)
    orden()
