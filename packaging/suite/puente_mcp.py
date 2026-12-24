"""Deja que Claude y ChatGPT, entrando con la cuenta, usen las herramientas de archivos de ConnorAi.

El programa oficial lanza este mismo archivo como servidor MCP. No hace nada por sí solo: pasa cada petición a la
ventana de ConnorAi por un socket en una carpeta privada, y es ConnorAi quien mira los permisos y las carpetas,
pregunta si hace falta y ejecuta. Así las reglas son las mismas con todas las IA. Solo usa la biblioteca estándar."""
import json
import os
import socket
import sys
import threading

NOMBRE = "connorai"
SOLO_LEEN = ("listar", "leer", "buscar")


# ---------------------------------------------------------------- en ConnorAi
class Peticion:
    def __init__(self, con: socket.socket, datos: dict) -> None:
        self._con = con
        args = datos.get("args")
        self.llamada = {"id": str(datos.get("id") or "cli"), "name": str(datos.get("name") or ""),
                        "args": args if isinstance(args, dict) else {}}

    def responder(self, texto: str, vistos: list[dict] | None = None) -> None:
        """vistos: imágenes que «leer» quiere enseñar a la IA. Los PDF escaneados no se pueden pasar por aquí."""
        partes = [{"type": "text", "text": texto}]
        for v in (vistos or [])[:8]:
            if v.get("type") == "image":
                partes.append({"type": "image", "data": v["data"], "mimeType": v["mime"]})
            else:
                partes.append({"type": "text", "text": f"(«{v.get('name', '')}» no tiene texto y no se puede ver aquí.)"})
        try:
            self._con.sendall(json.dumps({"content": partes, "isError": texto.startswith("ERROR")}).encode() + b"\n")
        except OSError:
            pass    # el programa ya ha terminado
        self.cerrar()

    def cerrar(self) -> None:
        try:
            self._con.close()
        except OSError:
            pass


class Puente:
    """Escucha las peticiones y las deja en la cola de la conversación."""

    def __init__(self, carpeta: str, tools: list[dict], cola) -> None:
        self.carpeta, self.cola = carpeta, cola
        with open(os.path.join(carpeta, "herramientas.json"), "w", encoding="utf-8") as f:
            json.dump([{"name": t["name"], "description": t["description"], "inputSchema": t["parameters"],
                        "annotations": {"readOnlyHint": t["name"] in SOLO_LEEN}} for t in tools], f)
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.s.bind(os.path.join(carpeta, "puente"))
        self.s.listen(16)
        threading.Thread(target=self._escuchar, daemon=True).start()

    def _escuchar(self) -> None:
        while True:
            try:
                con, _ = self.s.accept()
            except OSError:
                return
            threading.Thread(target=self._leer, args=(con,), daemon=True).start()

    def _leer(self, con: socket.socket) -> None:
        try:
            with con.makefile("rb") as f:
                datos = json.loads(f.readline())
            self.cola.put(("herramienta", Peticion(con, datos)))
        except (OSError, ValueError, AttributeError):
            con.close()

    def orden(self) -> list[str]:
        return ["/usr/bin/python3", "-I", os.path.abspath(__file__), self.carpeta]

    def opciones(self, cmd: str) -> list[str]:
        """Lo que hay que añadir al lanzar el programa. Solo puede usar estas herramientas, ninguna suya."""
        exe, *args = self.orden()
        if cmd == "claude":
            conf = os.path.join(self.carpeta, "mcp.json")
            with open(conf, "w", encoding="utf-8") as f:
                json.dump({"mcpServers": {NOMBRE: {"command": exe, "args": args}}}, f)
            return ["--mcp-config", conf, "--allowedTools", f"mcp__{NOMBRE}"]
        c = f"mcp_servers.{NOMBRE}."
        out = []
        for k, v in (("command", exe), ("args", args), ("startup_timeout_sec", 30), ("tool_timeout_sec", 86400),
                     ("default_tools_approval_mode", "approve")):     # el permiso lo pide ConnorAi
            out += ["-c", c + k + "=" + json.dumps(v, ensure_ascii=False)]
        return out

    def cerrar(self) -> None:
        try:
            self.s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.s.close()
        while True:     # peticiones que ya nadie va a atender
            try:
                tipo, val = self.cola.get_nowait()
            except Exception:
                return
            if tipo == "herramienta":
                val.cerrar()


# ---------------------------------------------------------------- como servidor MCP
def _servir(carpeta: str) -> None:
    candado = threading.Lock()

    def enviar(ident, **r) -> None:
        with candado:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": ident, **r}) + "\n")
            sys.stdout.flush()

    def llamar(ident, params: dict) -> None:
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.connect(os.path.join(carpeta, "puente"))
                s.sendall(json.dumps({"id": f"cli_{os.getpid()}_{ident}", "name": params.get("name"),
                                      "args": params.get("arguments")}).encode() + b"\n")
                with s.makefile("rb") as f:
                    r = json.loads(f.readline())
        except (OSError, ValueError):
            r = {"content": [{"type": "text", "text": "ERROR: ConnorAi ya no atiende esta tarea."}], "isError": True}
        enviar(ident, result=r)

    for linea in sys.stdin:
        try:
            m = json.loads(linea)
        except ValueError:
            continue
        if not isinstance(m, dict) or "id" not in m or "method" not in m:
            continue    # avisos: no llevan respuesta
        ident, metodo, params = m["id"], m["method"], m.get("params") or {}
        if metodo == "initialize":
            enviar(ident, result={"protocolVersion": params.get("protocolVersion") or "2025-06-18",
                                  "capabilities": {"tools": {}}, "serverInfo": {"name": NOMBRE, "version": "1"}})
        elif metodo == "ping":
            enviar(ident, result={})
        elif metodo == "tools/list":
            with open(os.path.join(carpeta, "herramientas.json"), encoding="utf-8") as f:
                enviar(ident, result={"tools": json.load(f)})
        elif metodo == "tools/call":
            threading.Thread(target=llamar, args=(ident, params), daemon=True).start()
        else:
            enviar(ident, error={"code": -32601, "message": "no disponible"})


if __name__ == "__main__":
    _servir(sys.argv[1])
