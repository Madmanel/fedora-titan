"""Maneja el escritorio de prueba: ratón, teclado y capturas.
   mando.py CARPETA orden [args]…   ordenes separadas por «--»: ir X Y | clic [X Y] [BTN_RIGHT] | tecla KEY_A | combo KEY_LEFTCTRL KEY_C |
   escribir TEXTO | espera S | foto ARCHIVO | vistas | lanza ORDEN…"""
import glob, json, os, socket, struct, subprocess, sys, time
P = os.path.abspath(sys.argv[1]); R = P + "/r"
AMB = dict(os.environ, HOME=P + "/h", XDG_RUNTIME_DIR=R, XDG_CONFIG_HOME=P + "/h/.config", XDG_DATA_HOME=P + "/h/.local/share",
           XDG_CACHE_HOME=P + "/h/.cache", WAYLAND_DISPLAY="wayland-1", QT_QPA_PLATFORM="wayland", XDG_CURRENT_DESKTOP="Titan",
           PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=os.environ["TITAN_DESKTOP"] + "/bin", TITAN_ICONS=os.environ["TITAN_DESKTOP"] + "/icons/tema-titan")
AMB.pop("DISPLAY", 0); AMB.pop("WAYFIRE_SOCKET", 0); AMB["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={R}/bus-ninguno"
s = None
def ipc(m, **d):
    global s
    if s is None:
        s = socket.socket(socket.AF_UNIX); s.connect(glob.glob(R + "/wayfire-*.socket")[0])
    b = json.dumps({"method": m, "data": d}).encode(); s.sendall(struct.pack("<I", len(b)) + b)
    def lee(n):
        o = b""
        while len(o) < n: o += s.recv(n - len(o))
        return o
    r = json.loads(lee(struct.unpack("<I", lee(4))[0]))
    if "error" in r: print(m, r)
    return r
def tecla(k, mods=()):
    for m in mods: ipc("stipc/feed_key", key=m, state=True)
    ipc("stipc/feed_key", key=k, state=True); time.sleep(.03); ipc("stipc/feed_key", key=k, state=False)
    for m in reversed(mods): ipc("stipc/feed_key", key=m, state=False)
    time.sleep(.03)
SIG = {" ": "SPACE", "-": "SLASH", ".": "DOT", "/": ("LEFTSHIFT", "7"), "\n": "ENTER", ",": "COMMA", "=": ("LEFTSHIFT", "0"), "_": ("LEFTSHIFT", "SLASH"), "|": ("RIGHTALT", "1"), "'": "MINUS", ">": ("LEFTSHIFT", "102ND"), "&": ("LEFTSHIFT", "6"), ";": ("LEFTSHIFT", "COMMA"), ":": ("LEFTSHIFT", "DOT"), "*": ("LEFTSHIFT", "RIGHTBRACE")}
def orden(a):
    o, a = a[0], a[1:]
    if o == "ir": ipc("stipc/move_cursor", x=float(a[0]), y=float(a[1])); time.sleep(.05)
    elif o == "clic":
        if len(a) >= 2: orden(["ir", a[0], a[1]]); a = a[2:]
        b = a[0] if a else "BTN_LEFT"
        ipc("stipc/feed_button", combo=b, mode="press"); time.sleep(.05); ipc("stipc/feed_button", combo=b, mode="release"); time.sleep(.15)
    elif o == "tecla": [tecla(k) for k in a]
    elif o == "combo": tecla(a[-1], a[:-1])
    elif o == "escribir":
        for c in a[0].replace("\\n", "\n"):
            k = SIG.get(c, c.upper()); m = []
            if isinstance(k, tuple): m, k = ["KEY_" + k[0]], k[1]
            elif c.isupper(): m = ["KEY_LEFTSHIFT"]
            tecla("KEY_" + k, m)
    elif o == "espera": time.sleep(float(a[0]))
    elif o == "foto": subprocess.run(["grim", *(["-c"] if "-c" in a else []), a[0]], env=AMB, check=True)
    elif o == "vistas": [print(v["app-id"], "|", v["title"], v["geometry"], "activa" if v.get("activated") else "") for v in ipc("window-rules/list-views") if v.get("mapped") and v["app-id"]]
    elif o == "lanza": subprocess.Popen(a, env=AMB, stdout=open(P + "/app.log", "ab"), stderr=subprocess.STDOUT, start_new_session=True)
    elif o == "corre": subprocess.run(a, env=AMB)
    else: sys.exit("no sé hacer " + o)
g = []
for x in sys.argv[2:] + ["--"]:
    if x == "--":
        if g: orden(g)
        g = []
    else: g.append(x)
