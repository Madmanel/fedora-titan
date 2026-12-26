"""ConnorAi con las suscripciones de Claude y ChatGPT y con Gemini: errores claros y sin cortes en falso.

Codex avisa de reintentos y cambios de conexión sin dejar de responder; ConnorAi los tomaba por errores y cortaba.
También se quedaba parado si «claude» o «codex» escribían mucho en su salida de errores. Lo aplica 16_connorai.py."""
import os


def aplicar(copia: str) -> None:
    f = os.path.join(copia, "nucleo/termia.py")
    with open(f, encoding="utf-8") as h:
        s = h.read()

    def r(a, b):
        nonlocal s
        if s.count(a) != 1:
            raise SystemExit(f"termia.py: {a[:70]!r} aparece {s.count(a)} veces; revisar connorai_sesiones.py")
        s = s.replace(a, b)

    r('''def http_open(method: str, url: str''','''def explicar_cli(cmd: str, msg: str) -> str:
    """Traduce los errores de «claude» y «codex» a algo que se entienda y diga qué hacer."""
    msg = re.sub(r"\\s+", " ", msg or "").strip()
    nombre, orden = ("Claude", "claude auth login") if cmd == "claude" else ("ChatGPT", "codex login")
    if re.search(r"usage limit|session limit|weekly limit|hit your .{0,20}limit|limit reached|rate.?limit|"
                 r"out of .{0,20}(usage|credits)|\\b429\\b", msg, re.I):
        txt = (f"Has llegado al límite de uso de tu suscripción de {nombre}. La sesión sigue bien: espera a que se "
               f"renueve o elige otro proveedor. El límite es el mismo que gastan las demás apps con esa cuenta.")
    elif re.search(r"\\b401\\b|unauthorized|not logged in|authentication|oauth|session expired|invalid.{0,20}token|"
                   r"token.{0,30}(expired|revoked|invalidated|refresh)|/login|log ?in again|sign in again", msg, re.I):
        txt = (f"La sesión de {nombre} no está iniciada o ha caducado. Abre la pestaña Terminal, escribe "
               f"«{orden}» y entra con tu cuenta; después vuelve a enviar el mensaje.")
    elif re.search(r"\\b(500|502|503|504|529)\\b|overloaded|at capacity|high demand", msg, re.I):
        txt = f"{nombre} está saturado o caído ahora mismo. No es tu sesión: prueba dentro de un rato."
    elif re.search(r"unable to connect|connection (error|refused|reset|closed)|network|dns|resolve|timed? ?out|"
                   r"ENOTFOUND|ECONN|error sending request|stream disconnected", msg, re.I):
        txt = f"No se ha podido conectar con {nombre}. Comprueba la conexión a internet y vuelve a enviar el mensaje."
    elif re.search(r"model.{0,60}(not (supported|found|exist|available)|does not exist|may not exist|access)|"
                   r"requires a newer version", msg, re.I):
        txt = (f"Tu cuenta o la versión instalada de «{cmd}» no admite este modelo. Elige otro o actualiza «{cmd}».")
    else:
        return f"{nombre} ha dado un error: {msg[-600:]}" if msg else f"{nombre} no ha devuelto ninguna respuesta."
    return f"{txt}\\n  (Detalle: {msg[:300]})"


def http_open(method: str, url: str''')
    r('''            return str(e.get("message") or e.get("type") or e)[:400]
''','''            return str(e.get("message") or e.get("type") or e)[:700]
''')
    r('''    extra = ""
    if code in (400, 404, 422)''','''    extra = ""
    if code == 429 and re.search(r"free_tier.*limit: 0\\b", msg, re.I | re.S):
        return ("Este modelo no está incluido en el uso gratuito de la API de Google: con tu clave su límite es 0. "
                "Elige un modelo Flash o activa el pago en Google AI Studio.")
    if code == 404 and re.search(r"no longer available", msg, re.I):
        return f"Google ha retirado este modelo para tu cuenta. Elige otro en Proveedores.\\n  (Detalle: {msg[:300]})"
    if code in (400, 404, 422)''')
    r('''        env["FORCE_COLOR"] = "0"
''','''        env["FORCE_COLOR"] = "0"
        # Este proveedor es el de la suscripción: con una clave de API en el entorno, se cobraría aparte
        for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENAI_API_KEY", "CODEX_API_KEY"):
            env.pop(k, None)
''')
    r('''        errores: list[str] = []
        parcial = escrito = False
''','''        errores: list[str] = []
        avisos: list[str] = []      # avisos de Codex que no cortan la respuesta

        def leer_errores():
            # Se vacía a la vez que la salida: si se llena, el programa se queda parado para siempre
            try:
                for line in proc.stderr:
                    errores.append(line)
                    del errores[:-40]
            except Exception:
                pass

        hilo_err = threading.Thread(target=leer_errores, daemon=True)
        hilo_err.start()
        parcial = escrito = False
''')
    r('''                            raise ProvError(txt or str(ev.get("error")))''','''                            raise ProvError(explicar_cli(cmd, txt or str(ev.get("error"))))''')
    r('''                            raise ProvError(str(ev.get("result") or ev.get("error") or ev.get("subtype")))''','''                            raise ProvError(explicar_cli(cmd, str(ev.get("result") or ev.get("error")
                                                                  or ev.get("subtype"))))''')
    r('''                            raise ProvError(item.get("message") or "Error de Codex")
''','''                            # Es un aviso (p. ej. «Falling back from WebSockets to HTTPS»): Codex sigue
                            avisos.append(str(item.get("message") or ""))
''')
    a = s.index('''                    elif ev.get("type") in ("turn.failed", "error"):''')
    b = s.index('''        finally:
            try:
                if proc.poll() is None:''', a)
    s = s[:a] + '''                    elif ev.get("type") in ("turn.failed", "error"):
                        e = ev.get("error")
                        msg = str((e.get("message") if isinstance(e, dict) else e) or ev.get("message") or "")
                        # Solo «turn.failed» es definitivo; los «error» sueltos son reintentos, salvo que
                        # no haya ninguna sesión: ahí reintentar no sirve y se perdería medio minuto
                        if ev["type"] == "turn.failed" or "missing bearer" in msg.lower():
                            raise ProvError(explicar_cli(cmd, msg or " ".join(avisos)))
                        avisos.append(msg)
''' + s[b:]
    r('''                if proc.poll() is None:
                    proc.wait(timeout=2)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            try:
                if proc.stderr:
                    err = proc.stderr.read()
                    if err:
                        errores.append(err[-1200:])
            except Exception:
                pass
''','''                if proc.poll() is None:
                    if isinstance(sys.exc_info()[1], ProvError):
                        proc.terminate()    # ya se sabe el error: no esperar a sus reintentos
                    proc.wait(timeout=2)
            except Exception:
                try:
                    proc.kill()
                    proc.wait(timeout=2)
                except Exception:
                    pass
            hilo_err.join(timeout=1)
''')
    a = s.index('''            detalle = " ".join(errores).strip()
            if re.search(r"auth|login''')
    b = s.index('''    def _openai(self, model, system''', a)
    s = s[:a] + '''            raise ProvError(explicar_cli(cmd, " ".join(avisos[-1:] + errores[-6:])))

''' + s[b:]
    with open(f, "w", encoding="utf-8") as h:
        h.write(s)
