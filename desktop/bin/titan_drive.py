"""Google Drive en Titan (con rclone).

El servicio de cuentas del sistema ya no da acceso a Google Drive, así que Titan usa rclone:
cada cuenta de Google puede tener un remoto «titan-<correo>» y un servicio de usuario
titan-drive@<correo>.service que monta el Drive en ~/Google Drive/<correo>, donde Archivos lo
muestra. Al activarlo se inicia sesión en Google desde el navegador (lo gestiona rclone).
"""
import os
import shutil
import subprocess

HOME = os.path.expanduser("~")
CARPETA = os.path.join(HOME, "Google Drive")
RCLONE = shutil.which("rclone")


def disponible():
    return RCLONE is not None


def remoto(correo):
    return "titan-" + correo.strip().lower()


def punto_montaje(correo):
    return os.path.join(CARPETA, correo.strip().lower())


def _unidad(correo):
    esc = subprocess.run(["systemd-escape", correo.strip().lower()], capture_output=True, text=True).stdout.strip()
    return f"titan-drive@{esc}.service"


def _run(args, timeout=20):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()
    except Exception as e:
        return 1, "", str(e)


def configurado(correo):
    if not RCLONE:
        return False
    rc, out, _ = _run([RCLONE, "listremotes"])
    return rc == 0 and (remoto(correo) + ":") in out.splitlines()


def activo(correo):
    rc, out, _ = _run(["systemctl", "--user", "is-active", _unidad(correo)])
    return out == "active"


def montar(correo):
    """Activa el montaje (y lo deja activado para las siguientes sesiones)."""
    os.makedirs(punto_montaje(correo), exist_ok=True)
    rc, out, err = _run(["systemctl", "--user", "enable", "--now", _unidad(correo)], timeout=40)
    if rc != 0:
        raise RuntimeError(err or out or "no se pudo montar Google Drive")


def desconectar(correo, borrar_remoto=True):
    """Desmonta, desactiva el servicio y (por defecto) olvida el inicio de sesión."""
    _run(["systemctl", "--user", "disable", "--now", _unidad(correo)], timeout=40)
    if borrar_remoto and RCLONE:
        _run([RCLONE, "config", "delete", remoto(correo)])
    try:
        os.rmdir(punto_montaje(correo))
        os.rmdir(CARPETA)            # solo si ya no queda ninguna cuenta
    except OSError:
        pass


def orden_inicio_sesion(correo):
    """Orden que crea el remoto: rclone abre el navegador para iniciar sesión en Google y espera
    la respuesta en 127.0.0.1. Se lanza con QProcess para no bloquear la ventana."""
    return [RCLONE, "config", "create", remoto(correo), "drive", "scope=drive"]


def cuentas_montadas():
    """Correos con Drive montado ahora (para la barra lateral de Archivos)."""
    res = []
    try:
        with open("/proc/self/mounts", encoding="utf-8") as fh:
            for linea in fh:
                partes = linea.split()
                if len(partes) > 2 and partes[2].startswith("fuse.rclone"):
                    mp = partes[1].replace("\\040", " ")
                    if os.path.dirname(mp) == CARPETA:
                        res.append(os.path.basename(mp))
    except OSError:
        pass
    return sorted(res)
