"""Ejecuta una orden dentro de un pseudo-terminal y reenvía su salida a stdout.

Se usa para que flatpak (y otras herramientas) muestren su progreso interactivo
con porcentajes aunque las lancemos desde la interfaz gráfica sin terminal.

Uso: python3 -m lxstore.pty_run <programa> [argumentos…]
"""
from __future__ import annotations

import errno
import os
import pty
import select
import signal
import sys


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        sys.stderr.write("Uso: pty_run <programa> [argumentos…]\n")
        return 2
    cmd = argv[1:]
    try:
        pid, master_fd = pty.fork()
    except OSError as exc:
        sys.stderr.write(f"No se pudo crear el pseudo-terminal: {exc}\n")
        return 127
    if pid == 0:  # proceso hijo
        try:
            os.execvp(cmd[0], cmd)
        except OSError as exc:
            try:
                sys.stderr.write(f"No se pudo ejecutar {cmd[0]}: {exc}\n")
            finally:
                os._exit(127)
    # proceso padre: bombea la salida del pseudo-terminal a stdout
    out_fd = sys.stdout.fileno()

    def forward(_signum, _frame):
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass

    signal.signal(signal.SIGTERM, forward)
    try:
        while True:
            try:
                ready, _, _ = select.select([master_fd], [], [], 1.0)
            except (OSError, ValueError):
                break
            if not ready:
                # ¿Ha terminado ya el hijo?
                try:
                    done_pid, status = os.waitpid(pid, os.WNOHANG)
                except ChildProcessError:
                    break
                if done_pid == pid:
                    # Drenamos lo que quede pendiente
                    _drain(master_fd, out_fd)
                    return _exit_code(status)
                continue
            try:
                data = os.read(master_fd, 65536)
            except OSError as exc:
                if exc.errno == errno.EIO:
                    break
                raise
            if not data:
                break
            _write_all(out_fd, data)
    except KeyboardInterrupt:
        try:
            os.kill(pid, 15)
        except OSError:
            pass
    finally:
        try:
            os.close(master_fd)
        except OSError:
            pass
    try:
        _, status = os.waitpid(pid, 0)
    except ChildProcessError:
        return 0
    return _exit_code(status)


def _drain(master_fd: int, out_fd: int) -> None:
    while True:
        try:
            ready, _, _ = select.select([master_fd], [], [], 0)
        except (OSError, ValueError):
            return
        if not ready:
            return
        try:
            data = os.read(master_fd, 65536)
        except OSError:
            return
        if not data:
            return
        _write_all(out_fd, data)


def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        try:
            written = os.write(fd, view)
        except OSError:
            return
        view = view[written:]


def _exit_code(status: int) -> int:
    try:
        return os.waitstatus_to_exitcode(status)
    except ValueError:
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
