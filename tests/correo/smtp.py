"""SMTP mínimo de prueba (contraseña o permiso OAuth2) y el comprobador de permisos que usa Dovecot."""
import base64, http.server, json, socketserver, threading
class H(socketserver.StreamRequestHandler):
    def r(s, t): s.wfile.write(t.encode() + b"\r\n")
    def handle(s):
        s.r("220 prueba"); ok = False
        while l := s.rfile.readline():
            c = l.decode().strip(); u = c.upper()
            if u.startswith("EHLO"): s.r("250-prueba"); s.r("250 AUTH PLAIN XOAUTH2")
            elif u.startswith("AUTH PLAIN"):
                ok = base64.b64decode(c.split()[2]).split(b"\0")[1:] in ([b"marta@ejemplo.es", b"prueba1"], [b"marta@taller.example", b"prueba2"])
                s.r("235 ok" if ok else "535 no")
            elif u.startswith("AUTH XOAUTH2"):
                ok = base64.b64decode(c.split()[2]) == b"user=marta@ejemplo.es\1auth=Bearer permiso-bueno\1\1"
                s.r("235 ok" if ok else "535 no")
            elif u.startswith("RCPT") and ok: open("/tmp/correo-prueba/destinos", "a").write(c + "\n"); s.r("250 ok")
            elif u == "DATA":
                s.r("354 sigue"); d = b""
                while (x := s.rfile.readline()) != b".\r\n": d += x
                open("/tmp/correo-prueba/enviado.eml", "wb").write(d); s.r("250 ok")
            elif u == "QUIT": s.r("221 adios"); return
            else: s.r("250 ok" if ok or u.startswith(("RSET", "NOOP")) else "530 falta entrar")
class T(http.server.BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def do_GET(s):
        si = s.path.endswith("=permiso-bueno")
        s.send_response(200 if si else 401); s.send_header("Content-Type", "application/json"); s.end_headers()
        s.wfile.write(json.dumps({"email": "marta@ejemplo.es", "active": True} if si else {"error": "invalid_token"}).encode())
threading.Thread(target=http.server.HTTPServer(("127.0.0.1", 8099), T).serve_forever, daemon=True).start()
socketserver.ThreadingTCPServer.allow_reuse_address = True
socketserver.ThreadingTCPServer(("127.0.0.1", 1025), H).serve_forever()
