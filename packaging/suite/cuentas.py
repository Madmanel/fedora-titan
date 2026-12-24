"""Cuentas de Claude y ChatGPT de ConnorAi, separadas de las de Claude Code y Codex.

Los programas oficiales («claude» y «codex») guardan su sesión en la carpeta que se les indique. ConnorAi les da
una suya en Datos/Cuentas, así que cambiar de cuenta aquí no toca la de Claude Code ni la de Codex. Mientras no se
entre con una cuenta propia, se usa la sesión del PC. ConnorAi no lee las sesiones: solo pregunta su estado."""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import termia as T

NOMBRES = {"claude": "Claude", "codex": "ChatGPT"}
PROGRAMAS = {"claude": "Claude Code", "codex": "Codex"}
VARIABLES = {"claude": "CLAUDE_CONFIG_DIR", "codex": "CODEX_HOME"}
ENTRAR = {"claude": ["auth", "login"], "codex": ["login"]}
SALIR = {"claude": ["auth", "logout"], "codex": ["logout"]}
ESTADO = {"claude": ["auth", "status", "--json"], "codex": ["login", "status"]}
CLAVES = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENAI_API_KEY", "CODEX_API_KEY")


def raiz() -> Path:
    return T.datos_dir() / "Cuentas"


def carpeta(cmd: str) -> Path:
    return raiz() / cmd


def propia(cmd: str) -> bool:
    return carpeta(cmd).is_dir()


def entorno(cmd: str, env: dict | None = None, en: Path | None = None) -> dict:
    """Entorno para lanzar el programa con la cuenta de ConnorAi (o la que haya en la carpeta «en»)."""
    env = T.clean_env() if env is None else env
    for k in CLAVES:                # con una clave de API en el entorno, se cobraría aparte de la suscripción
        env.pop(k, None)
    en = en or (carpeta(cmd) if propia(cmd) else None)
    if en is not None:
        env[VARIABLES[cmd]] = str(en)
    return env


def programa(cmd: str) -> str | None:
    return T.Provider._encontrar_cli(cmd)


def estado(cmd: str, en: Path | None = None) -> dict:
    """{"instalado", "dentro", "propia", "cuenta", "plan"}. Tarda alrededor de un segundo: fuera del hilo principal."""
    d = {"instalado": bool(programa(cmd)), "dentro": False, "propia": propia(cmd), "cuenta": "", "plan": ""}
    if not d["instalado"]:
        return d
    try:
        r = subprocess.run([programa(cmd), *ESTADO[cmd]], env=entorno(cmd, en=en), stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=25,
                           creationflags=T.NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return d
    if cmd == "claude":
        try:
            j = json.loads(r.stdout or "{}")
        except ValueError:
            j = {}
        d["dentro"] = bool(j.get("loggedIn"))
        d["cuenta"] = str(j.get("email") or "")
        d["plan"] = str(j.get("subscriptionType") or "").capitalize()
    else:
        d["dentro"] = r.returncode == 0
        if re.search(r"api key", r.stdout + r.stderr, re.I):
            d["plan"] = "clave API"
    return d


def preparar_entrada(cmd: str) -> Path:
    """Carpeta provisional para entrar: si se cancela, la cuenta que había sigue igual."""
    p = raiz() / f"{cmd}.nueva"
    shutil.rmtree(p, ignore_errors=True)
    raiz().mkdir(parents=True, exist_ok=True)
    os.chmod(raiz(), 0o700)
    p.mkdir(mode=0o700)
    return p


def descartar_entrada(cmd: str) -> None:
    shutil.rmtree(raiz() / f"{cmd}.nueva", ignore_errors=True)


def confirmar_entrada(cmd: str) -> None:
    """La cuenta recién iniciada sustituye a la anterior."""
    nueva, actual, vieja = raiz() / f"{cmd}.nueva", carpeta(cmd), raiz() / f"{cmd}.vieja"
    shutil.rmtree(vieja, ignore_errors=True)
    if actual.exists():
        os.replace(actual, vieja)
    try:
        os.replace(nueva, actual)
    except OSError:
        if vieja.exists():
            os.replace(vieja, actual)
        raise
    shutil.rmtree(vieja, ignore_errors=True)


def cerrar_sesion(cmd: str) -> None:
    """Cierra la sesión propia. La carpeta se queda: ConnorAi no vuelve por su cuenta a la sesión del PC."""
    if not propia(cmd):
        return
    try:
        subprocess.run([programa(cmd) or cmd, *SALIR[cmd]], env=entorno(cmd), stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=25, creationflags=T.NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        pass
    shutil.rmtree(carpeta(cmd), ignore_errors=True)
    carpeta(cmd).mkdir(mode=0o700, parents=True, exist_ok=True)


def usar_la_del_pc(cmd: str) -> None:
    cerrar_sesion(cmd)
    shutil.rmtree(carpeta(cmd), ignore_errors=True)
