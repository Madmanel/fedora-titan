"""Ayudante de línea de órdenes para apt (Debian). Mismas órdenes y eventos que dnf_helper.py.

Las consultas se hacen como el usuario, con python-apt. Lo que cambia el sistema lo hace este
mismo módulo como administrador: la parte de usuario lanza `pkexec titan-apt-helper` y reenvía
sus eventos. No queda nada en memoria al terminar.

    upgrades | info <paquete>… | search <patrón> | installed | preview-remove <paquete>…
    history | history-info <id>
    install | remove | upgrade <paquete>… | upgrade-all | refresh | history-undo <id>
"""
from __future__ import annotations

import datetime
import fnmatch
import gzip
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Iterable

ADMIN = "/usr/libexec/titan-apt-helper"
HISTORIAL = Path("/var/log/apt")
LISTAS = Path("/var/lib/apt/lists")
REGISTRO = "/var/log/titan-tienda.log"
# Las listas de paquetes se renuevan solas al buscar actualizaciones si son más viejas que esto
CADUCIDAD = 6 * 3600
# Quitarlos dejaría el equipo sin escritorio
PROTEGIDOS = {"titan-desktop", "wayfire", "quickshell", "sddm", "network-manager"}

CANCELADO = "Operación cancelada."
SIN_PERMISO = "Autorización cancelada o denegada. No se han aplicado cambios."
NO_ESTA = "No se encontró el paquete solicitado en los repositorios."

_NOMBRE = re.compile(r"[a-z0-9][a-z0-9+.\-]*(:[a-z0-9]+)?")
_VERSION = re.compile(r"[A-Za-z0-9.+:~\-]+")
_IDIOMA = re.compile(r"[a-z]{2,3}(_[A-Z]{2})?\.UTF-8")

_salida = None   # el administrador escribe los eventos por una copia de la salida estándar


class Fallo(RuntimeError):
    """Error con un mensaje que se puede enseñar tal cual."""


def emit(event: str, **payload: Any) -> None:
    payload["event"] = event
    destino = _salida or sys.stdout
    try:
        destino.write(json.dumps(payload, ensure_ascii=False) + "\n")
        destino.flush()
    except (BrokenPipeError, OSError):
        pass


def friendly_error(texto: str) -> str:
    bajo = texto.casefold()
    if "could not get lock" in bajo or "unable to lock" in bajo or "failed to lock" in bajo \
            or "unable to acquire the dpkg frontend lock" in bajo:
        return "Otro gestor de paquetes está trabajando en este momento. Inténtalo de nuevo en unos minutos."
    if "enough free space" in bajo or "no space left" in bajo:
        return "No hay suficiente espacio en disco."
    if "untrusted" in bajo or "unauthenticated" in bajo or "not signed" in bajo or "no_pubkey" in bajo:
        return "El repositorio no está firmado o su clave no es de confianza."
    if "could not resolve" in bajo or "temporary failure resolving" in bajo or "failed to fetch" in bajo \
            or "could not connect" in bajo or "connection failed" in bajo:
        return "No se pudieron descargar los paquetes. Comprueba la conexión a internet."
    limpio = re.sub(r"\b[EW]:\s*", "", texto).strip()
    return limpio or "Error desconocido del gestor de paquetes."


def abrir_cache():
    import apt
    import apt_pkg
    idioma = (os.environ.get("TITAN_IDIOMA") or os.environ.get("LANG") or "")[:2]
    if idioma.isalpha() and idioma != "en":   # descripciones traducidas, si Debian las tiene
        apt_pkg.config.clear("Acquire::Languages")
        for codigo in (idioma, "en"):
            apt_pkg.config.set("Acquire::Languages::", codigo)
    try:
        return apt.Cache()
    except Exception as exc:  # noqa: BLE001 - python-apt lanza SystemError y otros
        raise Fallo(friendly_error(str(exc))) from exc


# ---------------------------------------------------------------------------
# Consultas (como el usuario)
# ---------------------------------------------------------------------------


def _repo(version) -> str:
    for origen in version.origins:
        if origen.archive and origen.archive != "now":
            return f"{origen.codename or origen.archive}/{origen.component}"
    return ""


def _fila(paquete, version, scope: str, detalle: bool = False) -> dict:
    instalado = scope == "installed"
    fila = {
        "name": paquete.name, "evr": version.version, "summary": version.summary or "",
        "repo_id": "@System" if instalado else _repo(version), "from_repo_id": _repo(version),
        "download_size": 0 if instalado else version.size, "install_size": version.installed_size,
        "arch": version.architecture, "is_installed": instalado, "scope": scope,
    }
    if detalle:
        fila.update(description=version.description or "", license="", url=version.homepage or "")
    return fila


def _filas(paquete, detalle: bool = False) -> list[dict]:
    filas = []
    if paquete.installed is not None:
        filas.append(_fila(paquete, paquete.installed, "installed", detalle))
    if paquete.candidate is not None and _repo(paquete.candidate):
        filas.append(_fila(paquete, paquete.candidate, "available", detalle))
    return filas


def _retenido(paquete) -> bool:
    import apt_pkg
    return paquete._pkg.selected_state == apt_pkg.SELSTATE_HOLD


def listas_viejas() -> bool:
    try:
        ultimas = max(p.stat().st_mtime for p in (LISTAS / "partial", LISTAS / "lock", LISTAS) if p.exists())
    except (OSError, ValueError):
        return True
    return time.time() - ultimas > CADUCIDAD


def cmd_upgrades() -> int:
    if listas_viejas():
        try:   # sin red o sin permiso se responde con lo que haya
            subprocess.run(_orden_admin("refresh", []), stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25)
        except (OSError, subprocess.SubprocessError):
            pass
    cache = abrir_cache()
    emit("result", items=[_fila(p, p.candidate, "upgrades") for p in cache
                          if p.is_upgradable and not _retenido(p)])
    return 0


def cmd_info(nombres: list[str]) -> int:
    cache = abrir_cache()
    items: list[dict] = []
    for nombre in nombres:
        if nombre in cache:
            items += _filas(cache[nombre], detalle=True)
    emit("result", items=items)
    return 0


def cmd_search(patron: str) -> int:
    cache = abrir_cache()
    comparar = re.compile(fnmatch.translate(patron.casefold())).match
    items: list[dict] = []
    for paquete in cache:
        if comparar(paquete.name):
            items += _filas(paquete)
    emit("result", items=items)
    return 0


def cmd_installed() -> int:
    emit("result", items=[_fila(p, p.installed, "installed") for p in abrir_cache() if p.installed is not None])
    return 0


def cmd_preview_remove(nombres: list[str]) -> int:
    cache = abrir_cache()
    marcar_quitar(cache, nombres)
    emit("result", items=[{"name": p.name, "reason": ""} for p in cache.get_changes() if p.marked_delete])
    return 0


# ---------------------------------------------------------------------------
# Historial: /var/log/apt/history.log y sus copias rotadas
# ---------------------------------------------------------------------------

_ACCIONES = {"Install": "Install", "Reinstall": "Reinstall", "Upgrade": "Upgrade",
             "Downgrade": "Downgrade", "Remove": "Remove", "Purge": "Remove"}


def leer_historial(carpeta: Path = HISTORIAL) -> list[dict]:
    """Transacciones, de la más antigua a la más reciente."""
    def rotacion(ruta: Path) -> int:
        numero = re.search(r"\.(\d+)", ruta.name)
        return int(numero.group(1)) if numero else 0

    texto = []
    for ruta in sorted(carpeta.glob("history.log*"), key=rotacion, reverse=True):
        try:
            abrir = gzip.open if ruta.suffix == ".gz" else open
            with abrir(ruta, "rt", encoding="utf-8", errors="replace") as fh:
                texto.append(fh.read())
        except OSError:
            continue
    filas: list[dict] = []
    for bloque in re.split(r"\n\s*\n", "\n\n".join(texto)):
        campos = dict(ln.split(": ", 1) for ln in bloque.splitlines() if ": " in ln)
        if "Start-Date" not in campos:
            continue
        paquetes = []
        for campo, accion in _ACCIONES.items():
            for nombre, arq, datos in re.findall(r"([^\s:,()]+):(\w+) \(([^)]*)\)", campos.get(campo, "")):
                partes = [d.strip() for d in datos.split(",")]
                automatico = "automatic" in partes
                versiones = [d for d in partes if d != "automatic"]
                paquetes.append({"name": nombre, "arch": arq, "action": accion, "versions": versiones,
                                 "nevra": f"{nombre} {' → '.join(versiones)}",
                                 "reason": "dependencia" if automatico else ""})
        try:
            inicio = int(datetime.datetime.strptime(
                " ".join(campos["Start-Date"].split()), "%Y-%m-%d %H:%M:%S").timestamp())
        except ValueError:
            inicio = 0
        filas.append({
            "id": len(filas) + 1, "start_time": inicio, "packages": paquetes,
            "actions": list(dict.fromkeys(p["action"] for p in paquetes)),
            "altered_count": len(paquetes), "command_line": campos.get("Commandline", ""),
            "status": "Error" if "Error" in campos else ("Ok" if "End-Date" in campos else "Sin terminar"),
        })
    return filas


def _transaccion(tx_id: str) -> dict:
    fila = next((f for f in leer_historial() if str(f["id"]) == tx_id), None)
    if fila is None:
        raise Fallo("No se encontró la transacción.")
    return fila


def cmd_history() -> int:
    filas = [{k: v for k, v in f.items() if k != "packages"} for f in leer_historial()]
    emit("result", items=filas[::-1])
    return 0


def cmd_history_info(tx_id: str) -> int:
    emit("result", items=[_transaccion(tx_id)])
    return 0


def pasos_para_deshacer(fila: dict) -> list[str]:
    """«paquete-» para quitar y «paquete=versión» para volver a una versión."""
    pasos = []
    for p in fila["packages"]:
        nombre = f"{p['name']}:{p['arch']}"
        if p["action"] == "Install":
            pasos.append(f"{nombre}-")
        elif p["action"] in ("Upgrade", "Downgrade", "Remove") and p["versions"]:
            pasos.append(f"{nombre}={p['versions'][0]}")
    if not pasos:
        raise Fallo("Esta transacción no se puede revertir.")
    return pasos


# ---------------------------------------------------------------------------
# Cálculo de los cambios (igual en la consulta previa y al aplicarlos)
# ---------------------------------------------------------------------------


def _paquete(cache, nombre: str):
    if nombre not in cache:
        raise Fallo(NO_ESTA)
    return cache[nombre]


def _resolver(cache, fijos: Iterable) -> None:
    """Arregla las dependencias que hayan quedado a medias, sin tocar lo que se ha pedido."""
    import apt_pkg
    arreglo = apt_pkg.ProblemResolver(cache._depcache)
    for paquete in fijos:
        arreglo.clear(paquete._pkg)
        arreglo.protect(paquete._pkg)
    try:
        arreglo.resolve(True)
    except Exception as exc:  # noqa: BLE001
        raise Fallo("No se puede hacer: hay dependencias que no se pueden cumplir.\n"
                    + friendly_error(str(exc))) from exc
    if cache.broken_count:
        raise Fallo("No se puede hacer: hay dependencias que no se pueden cumplir.")


def _sobrantes(cache) -> set[str]:
    return {p.fullname for p in cache if (p.is_installed or p.marked_install) and p.is_auto_removable}


def _comprobar_protegidos(cache) -> None:
    malos = [p.name for p in cache.get_changes()
             if p.marked_delete and (p.name in PROTEGIDOS or p.essential
                                     or getattr(p._pkg, "important", False))]
    if malos:
        raise Fallo("Lo necesita el propio sistema: " + ", ".join(malos[:6]) + ".")


def marcar_quitar(cache, nombres: list[str]) -> None:
    """Quita los paquetes, lo que dependa de ellos y las dependencias que ya no use nadie."""
    paquetes = [_paquete(cache, n) for n in nombres]
    if any(not p.is_installed for p in paquetes):
        raise Fallo("El paquete no está instalado.")
    antes = _sobrantes(cache)
    with cache.actiongroup():
        for paquete in paquetes:
            paquete.mark_delete(auto_fix=False)
    _comprobar_protegidos(cache)
    if cache.broken_count:
        _resolver(cache, paquetes)
    for _vuelta in range(20):
        nuevos = [p for p in cache if p.is_installed and not p.marked_delete
                  and p.is_auto_removable and p.fullname not in antes]
        if not nuevos:
            break
        with cache.actiongroup():
            for paquete in nuevos:
                paquete.mark_delete(auto_fix=False)
    if cache.broken_count:
        _resolver(cache, paquetes)
    _comprobar_protegidos(cache)


def _sin_quitar_nada(cache) -> None:
    fuera = [p.name for p in cache.get_changes() if p.marked_delete]
    if fuera:
        raise Fallo("Para hacerlo habría que quitar otros programas: " + ", ".join(fuera[:8])
                    + (f" y {len(fuera) - 8} más" if len(fuera) > 8 else "") + ".")


def marcar_instalar(cache, nombres: list[str], solo_actualizar: bool = False) -> None:
    paquetes = [_paquete(cache, n) for n in nombres]
    for paquete in paquetes:
        if solo_actualizar and not paquete.is_installed:
            raise Fallo("El paquete no está instalado.")
        if paquete.candidate is None:
            raise Fallo(NO_ESTA)
        if paquete.is_installed and not paquete.is_upgradable:
            continue
        automatico = paquete.is_auto_installed
        paquete.mark_install(auto_fix=False, from_user=not (solo_actualizar and automatico))
    if cache.broken_count:
        _resolver(cache, paquetes)
    _sin_quitar_nada(cache)


def marcar_todo(cache) -> None:
    """Actualiza todo lo que se pueda sin quitar ningún paquete."""
    cache.upgrade(dist_upgrade=True)
    if any(p.marked_delete for p in cache.get_changes()):
        cache.clear()
        cache.upgrade(dist_upgrade=False)   # deja sin tocar lo que obligaría a quitar algo
    _sin_quitar_nada(cache)


def marcar_deshacer(cache, pasos: list[str]) -> None:
    tocados = []
    for paso in pasos:
        if paso.endswith("-"):
            if paso[:-1] in cache and cache[paso[:-1]].is_installed:
                cache[paso[:-1]].mark_delete(auto_fix=False)
                tocados.append(cache[paso[:-1]])
            continue
        nombre, version = paso.split("=", 1)
        paquete = _paquete(cache, nombre)
        elegida = paquete.versions.get(version)
        if elegida is None or not elegida.downloadable:
            raise Fallo(f"La versión anterior de «{paquete.name}» ya no está en los repositorios.")
        paquete.candidate = elegida
        paquete.mark_install(auto_fix=False)
        tocados.append(paquete)
    if cache.broken_count:
        _resolver(cache, tocados)
    _comprobar_protegidos(cache)


# ---------------------------------------------------------------------------
# Parte de usuario de las transacciones: pide permiso y reenvía los eventos
# ---------------------------------------------------------------------------


def _orden_admin(accion: str, datos: list[str]) -> list[str]:
    idioma = os.environ.get("TITAN_IDIOMA") or os.environ.get("LANG") or ""
    return ["pkexec", ADMIN, accion, idioma if _IDIOMA.fullmatch(idioma) else "C.UTF-8", *datos]


def como_admin(accion: str, datos: list[str]) -> int:
    emit("progress", pct=-1, text="Esperando tu autorización…")
    try:
        proc = subprocess.Popen(_orden_admin(accion, datos), stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    except OSError as exc:
        raise Fallo(f"No se pudo pedir autorización: {exc}") from exc
    estado = {"cancelado": False}

    def cancelar(*_args) -> None:
        # El proceso ya es del administrador y no admite señales nuestras: se le pide por la
        # entrada. terminate() solo sirve mientras pkexec sigue preguntando la contraseña.
        estado["cancelado"] = True
        try:
            os.write(proc.stdin.fileno(), b"cancelar\n")
        except (OSError, ValueError):
            pass
        try:
            proc.terminate()
        except OSError:
            pass

    signal.signal(signal.SIGTERM, cancelar)
    signal.signal(signal.SIGINT, cancelar)
    errores: list[str] = []
    lector = threading.Thread(target=lambda: errores.extend(proc.stderr), daemon=True)
    lector.start()
    final = None
    for linea in proc.stdout:
        try:
            evento = json.loads(linea)
        except ValueError:
            continue
        if evento.get("event") == "done":
            final = evento
        sys.stdout.write(linea)
        sys.stdout.flush()
    codigo = proc.wait()
    lector.join(timeout=2)
    if final is not None:
        return 0 if final.get("ok") else 1
    if estado["cancelado"]:
        mensaje = CANCELADO
    elif codigo in (126, 127):
        mensaje = SIN_PERMISO
    else:
        mensaje = (errores[-1].strip() if errores else "") or "El gestor de paquetes se ha cerrado sin terminar."
    emit("done", ok=False, message=mensaje)
    return 1


# ---------------------------------------------------------------------------
# Parte de administrador
# ---------------------------------------------------------------------------

_cancelar = threading.Event()
_TEXTOS = {
    "install": ("Instalando paquetes…", "Paquetes instalados"),
    "remove": ("Eliminando paquetes…", "Paquetes eliminados"),
    "upgrade": ("Actualizando paquetes…", "Paquetes actualizados"),
    "upgrade-all": ("Actualizando el sistema…", "Sistema actualizado"),
    "undo": ("Revirtiendo la transacción…", "Transacción revertida"),
}


def _vigilar_entrada(cierre_cancela: bool) -> None:
    """Una línea cancela mientras aún se esté descargando; en los cambios, también cerrar la Tienda."""
    # os.read y no sys.stdin: el hilo sigue esperando al salir y bloquearía su cerrojo
    if os.read(0, 64) or cierre_cancela:
        _cancelar.set()


def _descarga(tope: int, texto: str):
    import apt.progress.base

    class Descarga(apt.progress.base.AcquireProgress):
        def pulse(self, owner) -> bool:
            if self.total_bytes > 0:
                emit("progress", pct=min(tope, int(self.current_bytes * tope / self.total_bytes)), text=texto)
            return not _cancelar.is_set()

        def fail(self, item) -> None:
            if item.owner.error_text:
                emit("log", text=f"Error de descarga: {item.description}: {item.owner.error_text}")

    return Descarga()


def _instalacion(texto: str):
    import apt.progress.base

    class Instalacion(apt.progress.base.InstallProgress):
        errores: list[str] = []

        def fork(self) -> int:
            pid = os.fork()
            if pid == 0:   # lo que escriban dpkg y los paquetes no debe mezclarse con los eventos
                nada = os.open(os.devnull, os.O_RDONLY)
                registro = os.open(REGISTRO, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o640)
                os.dup2(nada, 0)
                os.dup2(registro, 1)
                os.dup2(registro, 2)
            return pid

        def status_change(self, pkg, percent, status) -> None:
            nombre = str(pkg).split(":")[0]
            emit("progress", pct=70 + int(percent * 0.3), text=f"{texto.rstrip('…')}: {nombre}" if nombre else texto)

        def error(self, pkg, errormsg) -> None:
            self.errores.append(f"{pkg}: {errormsg}")
            emit("log", text=f"Error en {pkg}: {errormsg}")

    return Instalacion()


def _aplicar(accion: str, datos: list[str]) -> None:
    import apt
    import apt_pkg

    texto, hecho = _TEXTOS[accion]
    apt_pkg.config.set("DPkg::Lock::Timeout", "30")
    apt_pkg.config.set("APT::Get::AllowUnauthenticated", "false")
    apt_pkg.config.set("APT::Keep-Downloaded-Packages", "false")   # no llenar /var/cache/apt
    # Ante un archivo de configuración cambiado a mano, se conserva el del usuario
    for opcion in ("--force-confdef", "--force-confold"):
        apt_pkg.config.set("DPkg::Options::", opcion)
    # Solo lo pone el ayudante de Hardware (pkexec limpia el entorno de quien lo abre)
    if os.environ.get("TITAN_SIN_RECOMENDADOS"):
        apt_pkg.config.set("APT::Install-Recommends", "false")
    apt_pkg.config.set("CommandLine::AsString", " ".join(["Tienda:", accion, *datos])[:300])

    emit("progress", pct=-1, text="Resolviendo dependencias…")
    cache = abrir_cache()
    if cache.dpkg_journal_dirty:   # una instalación anterior se cortó a medias
        subprocess.run(["dpkg", "--configure", "-a"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        cache = abrir_cache()
    if accion == "install":
        marcar_instalar(cache, datos)
    elif accion == "upgrade":
        marcar_instalar(cache, datos, solo_actualizar=True)
    elif accion == "remove":
        marcar_quitar(cache, datos)
    elif accion == "upgrade-all":
        marcar_todo(cache)
    else:
        marcar_deshacer(cache, datos)
    if not cache.get_changes():
        emit("done", ok=True, message=hecho)
        return

    descarga = _descarga(70, "Descargando paquetes…")
    try:
        cache.fetch_archives(descarga)
    except apt.cache.FetchCancelledException as exc:
        raise Fallo(CANCELADO) from exc
    if _cancelar.is_set():
        raise Fallo(CANCELADO)
    emit("committing")   # desde aquí ya no se puede cancelar sin dejar el sistema a medias
    emit("progress", pct=70, text=texto)
    instalacion = _instalacion(texto)
    correcto = cache.commit(descarga, instalacion)
    if instalacion.errores or not correcto:
        raise Fallo("\n".join(instalacion.errores[:3]) or "La transacción no terminó correctamente.")
    emit("progress", pct=100, text=hecho)
    emit("done", ok=True, message=hecho)


def _refrescar() -> None:
    import apt
    emit("progress", pct=-1, text="Actualizando las listas de paquetes de Debian…")
    cache = abrir_cache()
    try:
        cache.update(_descarga(100, "Actualizando las listas de paquetes de Debian…"))
    except apt.cache.FetchCancelledException as exc:
        raise Fallo(CANCELADO) from exc
    emit("done", ok=True, message="Listas de paquetes de Debian actualizadas")


def _datos_validos(accion: str, datos: list[str]) -> bool:
    if accion in ("refresh", "upgrade-all"):
        return not datos
    if accion in ("install", "remove", "upgrade"):
        return bool(datos) and all(_NOMBRE.fullmatch(d) for d in datos)
    if accion == "undo":
        def paso(d: str) -> bool:
            nombre, igual, version = d.partition("=")
            if igual:
                return bool(_NOMBRE.fullmatch(nombre) and _VERSION.fullmatch(version))
            return d.endswith("-") and bool(_NOMBRE.fullmatch(d[:-1]))
        return bool(datos) and all(paso(d) for d in datos)
    return False


def main_admin(argv: list[str]) -> int:
    """Punto de entrada de titan-apt-helper: <acción> <idioma> [datos]…"""
    global _salida
    if os.geteuid() != 0 or len(argv) < 3 or not _IDIOMA.fullmatch(argv[2].replace("C.", "en.")) \
            or not _datos_validos(argv[1], argv[3:]):
        emit("done", ok=False, message="Petición no válida.")
        return 2
    os.umask(0o022)
    os.chdir("/")
    os.environ.update(PATH="/usr/sbin:/usr/bin:/sbin:/bin", LANG=argv[2], LC_MESSAGES="C.UTF-8",
                      DEBIAN_FRONTEND="noninteractive", APT_LISTCHANGES_FRONTEND="none",
                      NEEDRESTART_MODE="l")
    _salida = os.fdopen(os.dup(1), "w", encoding="utf-8")
    nada = os.open(os.devnull, os.O_WRONLY)
    os.dup2(nada, 1)   # apt también escribe por su cuenta
    signal.signal(signal.SIGPIPE, signal.SIG_IGN)   # si se cierra la Tienda, dpkg termina lo que empezó
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    threading.Thread(target=_vigilar_entrada, args=(argv[1] != "refresh",), daemon=True).start()
    try:
        if argv[1] == "refresh":
            _refrescar()
        else:
            _aplicar(argv[1], argv[3:])
        return 0
    except Fallo as exc:
        emit("done", ok=False, message=str(exc), cancelado=str(exc) == CANCELADO)
    except Exception as exc:  # noqa: BLE001 - python-apt lanza de todo
        emit("done", ok=False, message=CANCELADO if _cancelar.is_set() else friendly_error(str(exc)),
             cancelado=_cancelar.is_set())
    return 1


# ---------------------------------------------------------------------------


def main(argv: list[str]) -> int:
    orden = argv[1] if len(argv) > 1 else ""
    datos = argv[2:]
    consultas = {
        "upgrades": lambda: cmd_upgrades(),
        "info": lambda: cmd_info(datos),
        "search": lambda: cmd_search(datos[0] if datos else "*"),
        "installed": lambda: cmd_installed(),
        "preview-remove": lambda: cmd_preview_remove(datos),
        "history": lambda: cmd_history(),
        "history-info": lambda: cmd_history_info(datos[0] if datos else ""),
    }
    try:
        if orden in consultas:
            return consultas[orden]()
        if orden == "history-undo":
            return como_admin("undo", pasos_para_deshacer(_transaccion(datos[0] if datos else "")))
        if orden in ("install", "remove", "upgrade", "upgrade-all", "refresh"):
            return como_admin(orden, datos)
    except Fallo as exc:
        emit("done", ok=False, message=str(exc))
        return 1
    emit("done", ok=False, message=f"Orden desconocida: {orden}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
