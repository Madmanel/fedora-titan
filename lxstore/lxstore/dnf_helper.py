"""Ayudante de línea de órdenes que habla con dnf5daemon por D-Bus.

La interfaz gráfica lanza este módulo como subproceso y lee eventos JSON por
la salida estándar (uno por línea):

    {"event": "progress", "pct": 42, "text": "Descargando paquetes…"}
    {"event": "log", "text": "…"}
    {"event": "result", "items": [...]}                 (consultas)
    {"event": "done", "ok": true, "message": "…"}       (fin de transacción)

Órdenes:
    upgrades                 lista de paquetes actualizables
    info <patrón>…           información de paquetes (instalados/disponibles)
    search <patrón>          busca paquetes instalados y disponibles
    installed                lista los paquetes instalados
    history-undo <id>        revierte una transacción del historial
    install <spec>…          instala paquetes
    remove <spec>…           elimina paquetes
    preview-remove <spec>…   qué se eliminaría (solo consulta, no cambia nada)
    upgrade <spec>…          actualiza paquetes concretos
    upgrade-all              actualiza todo el sistema
    refresh                  recarga los metadatos de los repositorios

Se usa dbus-python + GLib (ambos presentes en Fedora) en lugar de QtDBus para
poder recibir las señales de progreso de dnf5daemon cómodamente.
"""
from __future__ import annotations

import json
import re
import signal
import sys
from typing import Any

BUS_NAME = "org.rpm.dnf.v0"
OBJ_PATH = "/org/rpm/dnf/v0"
IF_SM = BUS_NAME + ".SessionManager"
IF_BASE = BUS_NAME + ".Base"
IF_RPM = BUS_NAME + ".rpm.Rpm"
IF_GOAL = BUS_NAME + ".Goal"
IF_REPO = BUS_NAME + ".rpm.Repo"

# Tiempo de espera generoso para operaciones lentas (segundos).
LONG_TIMEOUT = 6 * 3600


def emit(event: str, **payload: Any) -> None:
    payload["event"] = event
    try:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    except (BrokenPipeError, OSError):
        pass


def to_plain(value: Any) -> Any:
    """Convierte tipos de dbus-python a tipos nativos de Python."""
    if isinstance(value, dict):
        return {str(k): to_plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_plain(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    try:
        return int(value)
    except (TypeError, ValueError):
        return str(value)


def friendly_error(exc: BaseException) -> str:
    name = ""
    message = str(exc)
    getter = getattr(exc, "get_dbus_name", None)
    if callable(getter):
        try:
            name = getter() or ""
        except Exception:
            name = ""
    getmsg = getattr(exc, "get_dbus_message", None)
    if callable(getmsg):
        try:
            message = getmsg() or message
        except Exception:
            pass
    if not message and name:
        message = name
    low = f"{name} {message}".casefold()
    if ("not authorized" in low or "access denied" in low or "authorization" in low
            or "authentication" in low or "not allowed" in low):
        return "Autorización cancelada o denegada. No se han aplicado cambios."
    if "no match for argument" in low or "no packages" in low and "match" in low:
        return "No se encontró el paquete solicitado en los repositorios."
    if "already installed" in low:
        return "El paquete ya está instalado."
    if "locked" in low or "another process" in low or "wait for it to exit" in low:
        return "Otro gestor de paquetes está usando los repositorios en este momento. Inténtalo de nuevo en unos segundos."
    if "not enough" in low and "space" in low:
        return "No hay suficiente espacio en disco."
    # Limpiamos prefijos técnicos del tipo "org.rpm.dnf.v0.Error: "
    if ": " in message and message.split(": ", 1)[0].startswith("org."):
        message = message.split(": ", 1)[1]
    return message or "Error desconocido del gestor de paquetes."


class DaemonSession:
    """Sesión de dnf5daemon con utilidades para lanzar transacciones."""

    def __init__(self) -> None:
        import dbus
        self.dbus = dbus
        self.bus = dbus.SystemBus()
        sm = dbus.Interface(self.bus.get_object(BUS_NAME, OBJ_PATH), IF_SM)
        try:
            self.path = str(sm.open_session({}))
        except dbus.DBusException as exc:
            raise RuntimeError(friendly_error(exc)) from exc
        self.sm = sm
        self.base = dbus.Interface(self.bus.get_object(BUS_NAME, self.path), IF_BASE)
        self.rpm = dbus.Interface(self.bus.get_object(BUS_NAME, self.path), IF_RPM)
        self.goal = dbus.Interface(self.bus.get_object(BUS_NAME, self.path), IF_GOAL)
        self.repo = dbus.Interface(self.bus.get_object(BUS_NAME, self.path), IF_REPO)

    def close(self) -> None:
        try:
            self.sm.close_session(self.path)
        except Exception:
            pass

    # -- consultas ---------------------------------------------------------
    def list_packages(self, options: dict) -> list[dict]:
        try:
            rows = self.rpm.list(options, timeout=300)
        except self.dbus.DBusException as exc:
            raise RuntimeError(friendly_error(exc)) from exc
        return [to_plain(row) for row in rows]


PKG_ATTRS = ["name", "evr", "summary", "repo_id", "from_repo_id", "download_size",
             "install_size", "arch", "is_installed"]
PKG_DETAIL_ATTRS = PKG_ATTRS + ["description", "license", "url"]


def cmd_upgrades() -> int:
    try:
        session = DaemonSession()
    except RuntimeError as exc:
        emit("done", ok=False, message=str(exc))
        return 1
    try:
        items = session.list_packages({"scope": "upgrades", "package_attrs": PKG_ATTRS})
        emit("result", items=items)
    except RuntimeError as exc:
        emit("done", ok=False, message=str(exc))
        return 1
    finally:
        session.close()
    return 0


def cmd_info(patterns: list[str]) -> int:
    try:
        session = DaemonSession()
    except RuntimeError as exc:
        emit("done", ok=False, message=str(exc))
        return 1
    items: list[dict] = []
    try:
        for pattern in patterns:
            for scope in ("installed", "available"):
                try:
                    rows = session.list_packages({
                        "scope": scope,
                        "patterns": [pattern],
                        "package_attrs": PKG_DETAIL_ATTRS,
                    })
                except RuntimeError:
                    continue
                for row in rows:
                    row["scope"] = scope
                    items.append(row)
        emit("result", items=items)
    finally:
        session.close()
    return 0


def cmd_search(pattern: str) -> int:
    """Busca paquetes por nombre/proporciona en instalados y disponibles."""
    try:
        session = DaemonSession()
    except RuntimeError as exc:
        emit("done", ok=False, message=str(exc))
        return 1
    items: list[dict] = []
    try:
        for scope in ("installed", "available"):
            try:
                rows = session.list_packages({
                    "scope": scope,
                    "patterns": [pattern],
                    "package_attrs": PKG_ATTRS,
                })
            except RuntimeError:
                continue
            for row in rows:
                row["scope"] = scope
                items.append(row)
        emit("result", items=items)
    finally:
        session.close()
    return 0


def cmd_installed() -> int:
    """Lista todos los paquetes RPM instalados en el sistema."""
    try:
        session = DaemonSession()
    except RuntimeError as exc:
        emit("done", ok=False, message=str(exc))
        return 1
    try:
        rows = session.list_packages({"scope": "installed", "package_attrs": PKG_ATTRS})
        emit("result", items=rows)
    except RuntimeError as exc:
        emit("done", ok=False, message=str(exc))
        return 1
    finally:
        session.close()
    return 0


def cmd_history_undo(tx_id: str) -> int:
    """Revierte una transacción del historial de dnf5 (requiere autorización)."""
    import subprocess
    emit("progress", pct=-1, text=f"Revirtiendo la transacción {tx_id}…")
    try:
        proc = subprocess.run(
            ["pkexec", "dnf5", "-y", "history", "undo", str(tx_id)],
            capture_output=True, text=True, timeout=LONG_TIMEOUT,
        )
    except Exception as exc:
        emit("done", ok=False, message=f"No se pudo ejecutar dnf5: {exc}")
        return 1
    for line in (proc.stdout or "").splitlines():
        if line.strip():
            emit("log", text=line)
    if proc.returncode == 0:
        emit("done", ok=True, message=f"Transacción {tx_id} revertida")
        return 0
    tail = [ln.strip() for ln in (proc.stderr or "").splitlines() if ln.strip()]
    msg = tail[-1] if tail else "No se pudo revertir la transacción."
    if "Not authorized" in msg or "not authorized" in msg:
        msg = "Autorización cancelada o denegada. No se han aplicado cambios."
    emit("done", ok=False, message=msg)
    return 1


# Claves instaladas por paquetes ya firmados de Fedora: son de confianza.
TRUSTED_KEY_PREFIXES = ("file:///etc/pki/rpm-gpg/", "file:///usr/share/distribution-gpg-keys/")


def is_trusted_key_url(url: str) -> bool:
    return url.startswith(TRUSTED_KEY_PREFIXES) and "/../" not in url


def explain_remove_problems(problems: list[str]) -> str:
    """Convierte el mensaje de dnf en «lo necesita X»."""
    needed_by = []
    for nevra in re.findall(r"installed package (\S+) requires", "\n".join(problems)):
        name = nevra.rsplit("-", 2)[0]
        if name not in needed_by:
            needed_by.append(name)
    if needed_by:
        return "Lo necesitan otros programas instalados: " + ", ".join(needed_by[:6]) + "."
    return "\n".join(problems[:4]) or "Fedora no permite quitar este paquete."


def cmd_preview_remove(specs: list[str]) -> int:
    """Resuelve la desinstalación sin ejecutarla y devuelve los paquetes afectados."""
    import dbus
    try:
        session = DaemonSession()
    except RuntimeError as exc:
        emit("done", ok=False, message=str(exc))
        return 1
    try:
        session.rpm.remove(specs, {}, timeout=60)
        items, result_code = session.goal.resolve({}, timeout=60)
        if int(result_code) == 2:
            problems = [str(p) for p in session.goal.get_transaction_problems_string()]
            emit("done", ok=False, message=explain_remove_problems(problems))
            return 1
        rows = [{"name": str(item[4].get("name") or ""), "reason": str(item[2])}
                for item in items if str(item[0]) == "Package" and str(item[1]) == "Remove"]
        emit("result", items=rows)
        return 0
    except dbus.DBusException as exc:
        emit("done", ok=False, message=friendly_error(exc))
        return 1
    finally:
        try:
            session.goal.reset()
        except Exception:
            pass
        session.close()


def cmd_refresh() -> int:
    import dbus
    try:
        session = DaemonSession()
    except RuntimeError as exc:
        emit("done", ok=False, message=str(exc))
        return 1
    emit("progress", pct=-1, text="Actualizando metadatos de los repositorios de Fedora…")
    try:
        session.base.read_all_repos(timeout=LONG_TIMEOUT)
        emit("done", ok=True, message="Metadatos de Fedora actualizados")
        return 0
    except dbus.DBusException as exc:
        emit("done", ok=False, message=friendly_error(exc))
        return 1
    finally:
        session.close()


def cmd_transaction(action: str, specs: list[str], busy_text: str,
                    done_text: str) -> int:
    import dbus
    from gi.repository import GLib

    try:
        session = DaemonSession()
    except RuntimeError as exc:
        emit("done", ok=False, message=str(exc))
        return 1

    loop = GLib.MainLoop()
    state: dict[str, Any] = {
        "downloads": {},     # id -> [downloaded, total]
        "phase": "resolve",  # resolve | download | transaction
        "finished": False,
    }

    # --- señales de descarga ---------------------------------------------
    def on_download_add(session_path, download_id, description, total):
        state["downloads"][str(download_id)] = [0, int(total)]
        state["phase"] = "download"
        emit("progress", pct=0, text="Descargando paquetes…")

    def on_download_progress(session_path, download_id, total, downloaded):
        state["downloads"][str(download_id)] = [int(downloaded), int(total)]
        total_all = sum(max(t, d) for d, t in state["downloads"].values())
        done = sum(d for d, t in state["downloads"].values())
        pct = int(done * 70 / total_all) if total_all > 0 else -1
        emit("progress", pct=max(0, min(70, pct)), text="Descargando paquetes…")

    def on_download_end(session_path, download_id, status, message):
        if int(status) == 2 and message:
            emit("log", text=f"Error de descarga: {message}")

    def on_mirror_failure(session_path, download_id, message, url, metadata):
        emit("log", text=f"Fallo de espejo ({url}): {message}")

    def on_key_request(session_path, key_id, user_ids, fingerprint, key_url, timestamp):
        if is_trusted_key_url(str(key_url)):
            answer_key(str(key_id), True)
            return
        emit("progress", pct=-1, text="Esperando tu confirmación de la clave del repositorio…")
        emit("key", id=str(key_id), url=str(key_url), fingerprint=str(fingerprint),
             users=[str(u) for u in user_ids])

    def answer_key(key_id, accepted):
        try:
            session.repo.confirm_key(key_id, bool(accepted))
            emit("log", text=f"Clave GPG {key_id} {'aceptada' if accepted else 'rechazada'}")
        except Exception as exc:  # pragma: no cover
            emit("log", text=f"No se pudo confirmar la clave: {exc}")

    def on_stdin(_channel, condition):
        # La interfaz responde a las claves con una línea JSON.
        line = sys.stdin.readline()
        if not line:
            return GLib.SOURCE_REMOVE
        try:
            reply = json.loads(line)
            answer_key(str(reply["id"]), reply["accept"] is True)
        except (ValueError, KeyError, TypeError):
            pass
        return GLib.SOURCE_CONTINUE

    # --- señales de transacción -------------------------------------------
    def on_tx_before_begin(session_path, total):
        state["phase"] = "transaction"
        emit("committing")   # desde aquí ya no se puede cancelar sin dejar el sistema a medias
        emit("progress", pct=70, text="Preparando la transacción…")

    def on_action_start(session_path, nevra, action_code, total):
        state["phase"] = "transaction"
        name = str(nevra).split(".")[0] if nevra else ""
        # Códigos de RpmTransactionItem::Actions: 0 instalar, 1 actualizar,
        # 2 downgrade, 3 eliminar, 4 reinstalar.
        verbs = {0: "Instalando", 1: "Actualizando", 2: "Cambiando versión de",
                 3: "Eliminando", 4: "Reinstalando"}
        verb = verbs.get(int(action_code), "Procesando")
        emit("progress", pct=-1, text=f"{verb} {name}…")

    def on_pkg_progress(session_path, nevra, processed, total):
        if total and int(total) > 0:
            frac = int(processed) / int(total)
            emit("progress", pct=70 + int(frac * 25), text=f"Procesando {str(nevra).split('.')[0]}…")

    def on_tx_progress(session_path, processed, total):
        if total and int(total) > 0:
            frac = min(1.0, int(processed) / int(total))
            emit("progress", pct=70 + int(frac * 30), text=busy_text)

    def on_tx_complete(session_path, success):
        if not success:
            emit("log", text="La transacción no terminó correctamente.")

    def on_script_error(session_path, nevra, scriptlet_type, return_code):
        emit("log", text=f"Error en scriptlet de {nevra} (código {return_code})")

    # Conectamos solo las señales del camino de la sesión.
    conns = []
    try:
        conns.append(session.base.connect_to_signal("download_add_new", on_download_add))
        conns.append(session.base.connect_to_signal("download_progress", on_download_progress))
        conns.append(session.base.connect_to_signal("download_end", on_download_end))
        conns.append(session.base.connect_to_signal("download_mirror_failure", on_mirror_failure))
        conns.append(session.base.connect_to_signal("repo_key_import_request", on_key_request))
        conns.append(session.rpm.connect_to_signal("transaction_before_begin", on_tx_before_begin))
        conns.append(session.rpm.connect_to_signal("transaction_action_start", on_action_start))
        conns.append(session.rpm.connect_to_signal("transaction_action_progress", on_pkg_progress))
        conns.append(session.rpm.connect_to_signal("transaction_transaction_progress", on_tx_progress))
        conns.append(session.rpm.connect_to_signal("transaction_after_complete", on_tx_complete))
        conns.append(session.rpm.connect_to_signal("transaction_script_error", on_script_error))
    except Exception as exc:  # pragma: no cover
        emit("log", text=f"Aviso: no se pudieron suscribir todas las señales ({exc})")

    result_code = 0
    try:
        # 1) Fijar el objetivo de la transacción.
        emit("progress", pct=-1, text="Resolviendo dependencias…")
        if action == "install":
            session.rpm.install(specs, {}, timeout=LONG_TIMEOUT)
        elif action == "remove":
            session.rpm.remove(specs, {}, timeout=LONG_TIMEOUT)
        elif action == "upgrade":
            session.rpm.upgrade(specs, {}, timeout=LONG_TIMEOUT)
        elif action == "upgrade-all":
            # Equivale a `dnf upgrade` sin argumentos: actualiza todos los
            # paquetes instalados que tengan una versión nueva disponible.
            # (system_upgrade exige cambiar de releasever, no sirve aquí.)
            session.rpm.upgrade([], {}, timeout=LONG_TIMEOUT)
        else:
            raise RuntimeError(f"Acción desconocida: {action}")

        # 2) Resolver la transacción.
        transactions, result_code = session.goal.resolve({}, timeout=LONG_TIMEOUT)
        # Con advertencias (código 1) se sigue adelante, como hace dnf, si hay algo que hacer.
        if int(result_code) == 2 or (int(result_code) != 0 and not transactions):
            try:
                problems = [str(p) for p in session.goal.get_transaction_problems_string()]
            except Exception:
                problems = []
            details = "\n".join(problems[:6]) if problems else ""
            if int(result_code) == 2:
                msg = "No se pudo resolver la transacción de paquetes."
            else:
                msg = "La transacción tiene advertencias."
            if details:
                msg = f"{msg}\n{details}"
            session.goal.reset()
            emit("done", ok=False, message=msg)
            return 1

        if not transactions:
            session.goal.reset()
            emit("done", ok=True, message=done_text)
            return 0

        # 3) Ejecutar la transacción de forma asíncrona.
        emit("progress", pct=0, text=busy_text)
        outcome: dict[str, Any] = {}

        def on_reply(*_args):
            outcome["ok"] = True
            loop.quit()

        def on_error(exc):
            outcome["ok"] = False
            outcome["error"] = friendly_error(exc)
            loop.quit()

        def on_terminate():
            # La interfaz pide cancelar: se lo decimos a dnf en vez de morir a medias.
            if state["phase"] != "transaction":
                try:
                    session.goal.cancel()
                except Exception:
                    pass
            return GLib.SOURCE_CONTINUE

        GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN | GLib.IOCondition.HUP, on_stdin)
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, on_terminate)
        session.goal.do_transaction({}, reply_handler=on_reply, error_handler=on_error,
                                    timeout=LONG_TIMEOUT)
        loop.run()

        if outcome.get("ok"):
            emit("progress", pct=100, text=done_text)
            emit("done", ok=True, message=done_text)
            return 0
        emit("done", ok=False, message=outcome.get("error") or "La transacción ha fallado.")
        return 1
    except dbus.DBusException as exc:
        emit("done", ok=False, message=friendly_error(exc))
        return 1
    except RuntimeError as exc:
        emit("done", ok=False, message=str(exc))
        return 1
    except KeyboardInterrupt:
        try:
            session.goal.cancel()
        except Exception:
            pass
        emit("done", ok=False, message="Operación cancelada.")
        return 130
    finally:
        for conn in conns:
            try:
                conn.remove()
            except Exception:
                pass
        try:
            if not state["finished"]:
                session.goal.reset()
        except Exception:
            pass
        session.close()


def main(argv: list[str]) -> int:
    import dbus.mainloop.glib

    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    if len(argv) < 2:
        emit("done", ok=False, message="Uso: dnf_helper <orden> [argumentos]")
        return 2
    cmd = argv[1]
    args = argv[2:]
    if cmd == "upgrades":
        return cmd_upgrades()
    if cmd == "info":
        return cmd_info(args)
    if cmd == "search":
        return cmd_search(args[0] if args else "*")
    if cmd == "installed":
        return cmd_installed()
    if cmd == "history-undo":
        if not args:
            emit("done", ok=False, message="Falta el identificador de la transacción.")
            return 2
        return cmd_history_undo(args[0])
    if cmd == "preview-remove":
        return cmd_preview_remove(args)
    if cmd == "refresh":
        return cmd_refresh()
    if cmd == "install":
        return cmd_transaction("install", args, "Instalando paquetes…", "Paquetes instalados")
    if cmd == "remove":
        return cmd_transaction("remove", args, "Eliminando paquetes…", "Paquetes eliminados")
    if cmd == "upgrade":
        return cmd_transaction("upgrade", args, "Actualizando paquetes…", "Paquetes actualizados")
    if cmd == "upgrade-all":
        return cmd_transaction("upgrade-all", [], "Actualizando el sistema…",
                               "Sistema actualizado")
    emit("done", ok=False, message=f"Orden desconocida: {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
