"""Claude y ChatGPT, entrando con la cuenta, trabajan con archivos igual que las IA con clave API.

Copia puente_mcp.py a nucleo/ y lo une con el motor. Lo aplica 16_connorai.py, después de connorai_inicio.py."""
import os
import shutil

AQUI = os.path.dirname(os.path.abspath(__file__))

CAMBIOS = {
    "nucleo/termia.py": [
        ("        return self.cli is None\n", "        return True      # con la cuenta, a través de puente_mcp.py\n"),
        ('                self.detalles = {m: {"herramientas": False, "contexto": 200000,',
         '                self.detalles = {m: {"herramientas": True, "contexto": 200000,'),
        ('                self.detalles = {"default": {"herramientas": False, "contexto": 128000,',
         '                self.detalles = {"default": {"herramientas": True, "contexto": 128000,'),
        ('    herramientas = det.get("herramientas")\n',
         '    herramientas = True if tipo in CLI_TIPOS else det.get("herramientas")\n'),
        # ---- la conversación anterior dice también sobre qué archivo se usó cada herramienta
        ('''", ".join(c.get("name", "") for c in m["tool_calls"]) + "]"
''', '''", ".join(
                        f"{c.get('name', '')} {short_args(c.get('name', ''), c.get('args') or {})}".strip()
                        for c in m["tool_calls"]) + "]"
'''),
        ("    def _cli_chat(self, model: str, system: str, msgs: list[dict], cancelled):\n",
         "    def _cli_chat(self, model: str, system: str, msgs: list[dict], cancelled, tools=None):\n"),
        ('''        workdir = tempfile.mkdtemp(prefix="connorai_cli_")
''', '''        workdir = tempfile.mkdtemp(prefix="connorai_cli_")
        q: queue.Queue = queue.Queue()
        puente = None
        if tools:
            import puente_mcp
            try:
                puente = puente_mcp.Puente(workdir, tools, q)
            except OSError as e:
                shutil.rmtree(workdir, ignore_errors=True)
                raise ProvError(f"No se han podido preparar las herramientas de archivos: {e}") from None
'''),
        ('''                    "--tools", "", "--strict-mcp-config", "--no-session-persistence", "--permission-mode", "plan"]
''', '''                    "--tools", "", "--strict-mcp-config", "--no-session-persistence",
                    "--permission-mode", "dontAsk" if puente else "plan"]     # dontAsk: lo no permitido se rechaza
'''),
        ('''            args += ["--system-prompt-file", str(f_sis)]
''', '''            args += ["--system-prompt-file", str(f_sis)] + (puente.opciones(cmd) if puente else [])
'''),
        ('''            args += ["-"]
            entrada = sistema''', '''            args += (puente.opciones(cmd) if puente else []) + ["-"]
            entrada = sistema'''),
        ('''        env["FORCE_COLOR"] = "0"
''', '''        env["FORCE_COLOR"] = "0"
        if puente and cmd == "claude":      # se espera lo que haga falta a que el usuario dé permiso
            env.update(MCP_TOOL_TIMEOUT="86400000", MCP_TIMEOUT="30000", MAX_MCP_OUTPUT_TOKENS="60000",
                       ENABLE_TOOL_SEARCH="false")
'''),
        ('''        except OSError as e:
            shutil.rmtree(workdir, ignore_errors=True)
            raise ProvError(f"No se pudo ejecutar «{cmd}»: {e}") from None
''', '''        except OSError as e:
            if puente:
                puente.cerrar()
            shutil.rmtree(workdir, ignore_errors=True)
            raise ProvError(f"No se pudo ejecutar «{cmd}»: {e}") from None
'''),
        ('''        threading.Thread(target=escribir, daemon=True).start()
        q: queue.Queue = queue.Queue()
''', '''        threading.Thread(target=escribir, daemon=True).start()
'''),
        ('''                if tipo == "eof":
                    break
                if tipo == "err":
''', '''                if tipo == "eof":
                    break
                if tipo == "herramienta":
                    escrito, seguido = True, False      # aunque al final no diga nada, ha trabajado
                    yield "ahora", val
                    continue
                if tipo == "err":
'''),
        ('''            hilo_err.join(timeout=1)
            shutil.rmtree(workdir, ignore_errors=True)
''', '''            if puente:
                puente.cerrar()
            hilo_err.join(timeout=1)
            shutil.rmtree(workdir, ignore_errors=True)
'''),
        ("            yield from self._cli_chat(model, system, msgs, cancelled)\n",
         "            yield from self._cli_chat(model, system, msgs, cancelled, tools)\n"),
        ("        parcial = escrito = False\n", "        parcial = escrito = seguido = False\n"),
        ('''                                if escrito:
                                    yield "text", "\\n\\n"
                                escrito = True
''', '''                                if seguido:
                                    yield "text", "\\n\\n"
                                escrito = seguido = True
'''),
        # ---- el motor: la herramienta se usa en el momento, mientras el programa espera
        ('''                if kind == "gemini_parts":
                    gparts = val
                    continue
''', '''                if kind == "gemini_parts":
                    gparts = val
                    continue
                if kind == "ahora":
                    c = val.llamada
                    if answer and not answer.endswith("\\n"):
                        self.write("\\n")
                    self.set_status(f"{who} usando «{c['name']}»…")
                    self.para_ver = []
                    res = self.run_tool(c)
                    if len(res) > MAX_TOOL_TEXT + 2000:
                        res = res[:MAX_TOOL_TEXT] + "\\n[… resultado recortado]"
                    val.responder(res, self.para_ver)
                    self.para_ver = []
                    msgs.append({"role": "assistant", "content": answer, "tool_calls": [c]})
                    msgs.append({"role": "tool", "results": [{"id": c["id"], "name": c["name"], "content": res}]})
                    if answer:
                        self.transcript.append(f"[{who}]\\n{answer}\\n")
                        tokens += max(1, round(len(answer) / 4))
                    answer_total, answer = answer_total + answer, ""
                    self.history = list(msgs)
                    self.ui(self.save_conversation)
                    if not self.cancel:
                        self.set_status(f"{who} pensando...  (Esc para parar)")
                    continue
'''),
    ],
    "connorai.py": [
        # Se pregunta antes de cambiar archivos, salvo que se elija otra cosa en Ajustes. Hasta ahora era «completo»
        # sin haberlo elegido nadie, así que se cambia también, una sola vez, en las instalaciones que ya había
        ('''        if SR.asegurar_config_remota(self.settings):
            T.save_settings(self.settings)
''', '''        if SR.asegurar_config_remota(self.settings):
            T.save_settings(self.settings)
        if not self.settings.get("permisos_revisados"):
            self.settings["permisos_revisados"] = True
            if self.settings.get("permisos", "completo") == "completo":
                self.settings["permisos"] = "preguntar"
            T.save_settings(self.settings)
'''),
        ('''                 + (" y de Mis carpetas" if T.mis_carpetas_dir() else "") + ".")
''', '''                 + (" y de Mis carpetas" if T.mis_carpetas_dir() else "")
                 + ".\\nPara que use otra carpeta: ⋯ → Dar acceso a una carpeta.")
'''),
    ],
}


def aplicar(copia: str) -> None:
    shutil.copy2(os.path.join(AQUI, "puente_mcp.py"), os.path.join(copia, "nucleo"))
    for rel, pares in CAMBIOS.items():
        p = os.path.join(copia, rel)
        with open(p, encoding="utf-8") as f:
            s = f.read()
        for a, b in pares:
            if s.count(a) != 1:
                raise SystemExit(f"{rel}: {a[:80]!r} aparece {s.count(a)} veces y se esperaba 1; revisar")
            s = s.replace(a, b)
        with open(p, "w", encoding="utf-8") as f:
            f.write(s)
