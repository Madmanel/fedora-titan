"""Lo que queda en cada proveedor: límites de Claude y ChatGPT, saldo de DeepSeek y OpenRouter, peticiones de Groq.

Solo se pregunta lo que cada uno ofrece de forma oficial, y ninguna de estas consultas gasta mensajes ni saldo.

consultar() devuelve {"lineas": [{"nombre", "queda" (0-100 o None), "valor", "renueva"}], "aviso", "enlace"}."""
import json
import re
import subprocess
import tempfile
import threading
import time
import urllib.parse
from datetime import datetime, timedelta

import termia as T

GEMINI = "https://aistudio.google.com/rate-limit"
MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
_INGLES = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_vistos: dict[str, dict] = {}       # límites que llegan con cada respuesta, por servidor


def cuando(d: datetime) -> str:
    dias = (d.date() - datetime.now().date()).days
    dia = {0: "hoy", 1: "mañana"}.get(dias, f"el {d.day} {MESES[d.month - 1]}")
    return f"{dia} a las {d:%H:%M}"


def dinero(n: float, moneda: str = "USD") -> str:
    return f"{n:.2f}".replace(".", ",") + " " + {"USD": "$", "EUR": "€", "CNY": "¥"}.get(moneda, moneda)


def _linea(nombre: str, queda=None, valor: str = "", renueva: str = "") -> dict:
    if queda is not None:
        queda = max(0, min(100, round(queda)))
    return {"nombre": nombre, "queda": queda, "valor": valor, "renueva": renueva}


# ---------------------------------------------------------------- Claude
def _fecha_claude(s: str) -> str:
    """«Dec 24, 3:40pm (Europe/Madrid)» → «hoy a las 15:40»."""
    m = re.match(r"(?:([A-Za-z]{3})[a-z]* (\d{1,2}),? (?:at )?)?(\d{1,2})(?::(\d{2}))? ?([ap]m)", s, re.I)
    if not m or (m[1] and m[1].lower() not in _INGLES):
        return s
    ahora = datetime.now()
    d = ahora.replace(hour=int(m[3]) % 12 + (12 if m[5].lower() == "pm" else 0), minute=int(m[4] or 0), second=0)
    try:
        if m[1]:
            d = d.replace(month=_INGLES.index(m[1].lower()) + 1, day=int(m[2]))
            if d < ahora - timedelta(days=2):
                d = d.replace(year=d.year + 1)
        elif d < ahora:
            d += timedelta(days=1)
    except ValueError:
        return s
    return cuando(d)


def leer_claude(texto: str) -> list[dict]:
    out = []
    for nombre, usado, renueva in re.findall(r"^\s*([^:\n]{3,60}): (\d+(?:\.\d+)?)% used(?: · resets ([^\n]+))?", texto, re.M):
        m = re.match(r"Current week(?: \((.+)\))?$", nombre)
        if nombre == "Current session":
            nombre = "Sesión"
        elif m:
            nombre = "Semana" if m[1] in (None, "all models") else f"Semana ({m[1].replace(' only', '')})"
        out.append(_linea(nombre, 100 - float(usado), renueva=_fecha_claude(renueva) if renueva else ""))
    return out


def _claude(exe: str, env: dict) -> list[dict]:
    with tempfile.TemporaryDirectory(prefix="connorai_cli_") as d:
        r = subprocess.run([exe, "-p", "/usage", "--output-format", "json", "--tools", "", "--strict-mcp-config",
                            "--no-session-persistence"], env=env, cwd=d, stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=40, creationflags=T.NO_WINDOW)
    return leer_claude(str(json.loads(r.stdout or "{}").get("result") or ""))


# ---------------------------------------------------------------- ChatGPT
def _ventana(minutos) -> str:
    for tope, nombre in ((60 * 24, f"{round((minutos or 0) / 60)} horas"), (60 * 24 * 6, "Días"), (60 * 24 * 8, "Semana")):
        if (minutos or 0) <= tope:
            return nombre if minutos else "Límite"
    return "Mes"


def leer_codex(r: dict) -> list[dict]:
    out = []
    grupos = r.get("rateLimitsByLimitId") or {"codex": r.get("rateLimits") or {}}
    for clave, g in grupos.items():
        for v in (g.get("primary"), g.get("secondary")):
            if v:
                nombre = _ventana(v.get("windowDurationMins"))
                if clave != "codex":
                    nombre += f" ({g.get('limitName') or clave})"
                fin = v.get("resetsAt")
                out.append(_linea(nombre, 100 - v.get("usedPercent", 0),
                                  renueva=cuando(datetime.fromtimestamp(fin)) if fin else ""))
    cred = (r.get("rateLimits") or {}).get("credits") or {}
    if cred.get("hasCredits") and cred.get("balance"):
        out.append(_linea("Créditos", valor=str(cred["balance"])))
    return out


def _codex(exe: str, env: dict) -> list[dict]:
    p = subprocess.Popen([exe, "app-server"], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                         creationflags=T.NO_WINDOW)
    reloj = threading.Timer(30, p.kill)
    reloj.start()
    try:
        def enviar(d: dict) -> None:
            p.stdin.write(json.dumps(d) + "\n")
            p.stdin.flush()
        enviar({"id": 1, "method": "initialize",
                "params": {"clientInfo": {"name": "connorai", "title": "ConnorAi", "version": "1"}}})
        for ln in p.stdout:
            d = json.loads(ln)
            if d.get("id") == 1:
                enviar({"method": "initialized"})
                enviar({"id": 2, "method": "account/rateLimits/read"})
            elif d.get("id") == 2:
                return leer_codex(d.get("result") or {})
        return []
    finally:
        reloj.cancel()
        p.terminate()       # «codex» es un lanzador: así cierra también al programa que abre
        try:
            p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
        p.stdin.close()
        p.stdout.close()


# ---------------------------------------------------------------- con clave API
def _json(url: str, prov) -> dict:
    with T.http_open("GET", url, prov.headers(), timeout=20) as r:
        d = json.loads(r.read())
    return d.get("data") or d


def _openrouter(prov) -> list[dict]:
    out = []
    k = _json(f"{prov.url}/key", prov)
    try:
        c = _json(f"{prov.url}/credits", prov)
        total, gastado = float(c.get("total_credits") or 0), float(c.get("total_usage") or 0)
        if total:
            out.append(_linea("Saldo", (total - gastado) / total * 100, dinero(total - gastado)))
    except T.ProvError:
        pass        # algunas claves no pueden ver el saldo de la cuenta
    if k.get("limit") and k.get("limit_remaining") is not None:
        out.append(_linea("Límite de esta clave", k["limit_remaining"] / k["limit"] * 100, dinero(k["limit_remaining"])))
    g = k.get("free_model_daily_requests") or {}
    if g.get("limit"):
        out.append(_linea("Modelos gratuitos, hoy", g["remaining"] / g["limit"] * 100,
                          f"{g['remaining']} de {g['limit']} mensajes"))
    return out


def _servidor(url: str) -> str:
    return urllib.parse.urlsplit(url).netloc.lower()


def anotar(url: str, cabeceras, modelo: str = "") -> None:
    """Guarda los límites que algunos proveedores (Groq, OpenAI) mandan con cada respuesta."""
    try:
        tope = int(cabeceras.get("x-ratelimit-limit-requests") or 0)
        queda = cabeceras.get("x-ratelimit-remaining-requests")
        if tope and queda is not None:
            _vistos[_servidor(url)] = {"tope": tope, "queda": int(queda), "modelo": modelo, "dia": time.strftime("%F")}
    except (ValueError, AttributeError):
        pass


# ---------------------------------------------------------------- todos
def es_local(p: dict) -> bool:
    return bool(re.search(r"//(localhost|127\.|0\.0\.0\.0|\[::1\])", str(p.get("url") or "")))


def consultar(p: dict) -> dict:
    """Tarda hasta unos segundos: fuera del hilo principal."""
    d = {"lineas": [], "aviso": "", "enlace": ""}
    prov = T.Provider(p)
    try:
        if prov.cli:
            import cuentas
            exe = cuentas.programa(prov.cli)
            if exe:
                d["lineas"] = (_claude if prov.cli == "claude" else _codex)(exe, cuentas.entorno(prov.cli))
            if not d["lineas"]:
                d["aviso"] = f"{cuentas.NOMBRES[prov.cli]} no ha dicho cuánto te queda. ¿Has entrado con tu cuenta?"
            return d
        sitio = _servidor(prov.url)
        if es_local(p):
            d["aviso"] = "Funciona en tu equipo: no tiene límite."
        elif sitio.endswith("deepseek.com"):
            for b in _json("https://api.deepseek.com/user/balance", prov).get("balance_infos") or []:
                d["lineas"].append(_linea("Saldo", valor=dinero(float(b["total_balance"]), b.get("currency", "USD"))))
        elif sitio.endswith("openrouter.ai"):
            d["lineas"] = _openrouter(prov)
        elif prov.tipo == "gemini":
            d["aviso"] = "Google no deja que las apps lo consulten."
            d["enlace"] = GEMINI
        elif sitio in _vistos:
            v = _vistos[sitio]
            groq = sitio.endswith("groq.com")
            if not groq or v["dia"] == time.strftime("%F"):
                d["lineas"] = [_linea(f"Peticiones{' de hoy' if groq else ''} con {v['modelo'] or 'el último modelo'}",
                                      v["queda"] / v["tope"] * 100, f"{v['queda']} de {v['tope']}")]
        if not d["lineas"] and not d["aviso"]:
            d["aviso"] = ("Aparece después de enviar un mensaje." if sitio.endswith(("groq.com", "openai.com"))
                          else "Este proveedor no dice cuánto te queda.")
    except (T.ProvError, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
        d["lineas"] = []
        d["aviso"] = f"No se ha podido consultar: {str(e).splitlines()[0][:160] if str(e) else 'error'}"
    return d


def corto(d: dict | None) -> tuple[str, int | None]:
    """(texto breve, tanto por ciento) de lo que antes se acaba, para la lista y el pie de la conversación."""
    lineas = (d or {}).get("lineas") or []
    for x in lineas:
        if x["nombre"] == "Saldo":
            return x["valor"], x["queda"]
    con = [x for x in lineas if x["queda"] is not None]
    if not con:
        return "", None
    m = min(con, key=lambda x: x["queda"])
    return f"{m['queda']} %", m["queda"]
