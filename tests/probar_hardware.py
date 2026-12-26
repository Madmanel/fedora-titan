#!/usr/bin/python3
"""Pruebas de la página «Hardware»: un /sys de mentira, sin tocar el equipo ni pedir permisos."""
import json
import os
import subprocess
import sys
import tempfile
import time
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
CASA = os.environ["HOME"] = tempfile.mkdtemp(prefix="prueba-hardware-")
os.environ.pop("XDG_STATE_HOME", None)
sys.dont_write_bytecode = True
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "desktop", "bin")
sys.path.insert(0, BIN)
import oliba_hardware as th  # noqa: E402

th.elegir(False)

PCI_IDS = """8086  Intel Corporation
\t5916  HD Graphics 620
\t24fd  Wireless 8265 / 8275
\t9d71  Sunrise Point-LP HD Audio
\t15d8  Ethernet Connection (4) I219-V
10de  NVIDIA Corporation
\t1c8d  GP107M [GeForce GTX 1050 Mobile]
\t28e0  AD107M [GeForce RTX 4060 Max-Q / Mobile]
\t1180  GK104 [GeForce GTX 680]
\t0fb9  GP107GL High Definition Audio Controller
14e4  Broadcom Inc. and subsidiaries
\t43a0  BCM4360 802.11ac Dual Band Wireless Network Adapter
C 00  Unclassified device
"""
TODO_FW = set(th.PAQUETES)


class Equipo:
    """Una raíz con los dispositivos dados. paquetes: lo que dice rpm; alias: lo que dice modprobe."""

    def __init__(self, paquetes=TODO_FW, alias=None, seguro=False):
        self.raiz = th.RAIZ = tempfile.mkdtemp(dir=CASA)
        self.paquetes, self.alias, self.avisos = set(paquetes), alias or {}, []
        self.poner("usr/share/hwdata/pci.ids", PCI_IDS)
        self.poner("proc/cmdline", "quiet")
        if seguro is not None:
            self.poner("sys/firmware/efi/efivars/SecureBoot-8be4", b"\x06\0\0\0" + bytes([seguro]))
        th.arranque_seguro.cache_clear()
        th.orden = self.orden

    def orden(self, *args, **_):
        if args[0] == "rpm":
            return "".join(p + "\n" if p in self.paquetes else f"package {p} is not installed\n" for p in args[4:])
        if args[0] == "dpkg-query":
            return "".join(f"installed {p}\n" for p in args[4:] if p in self.paquetes or p == "dpkg")
        if args[0] == "modprobe":
            return self.alias.get(args[2], "")
        if args[0] == "notify-send":
            self.avisos.append(args[5:])
        return ""

    def poner(self, ruta, dato):
        r = os.path.join(self.raiz, ruta)
        os.makedirs(os.path.dirname(r), exist_ok=True)
        with open(r, "wb") as fh:
            fh.write(dato if isinstance(dato, bytes) else dato.encode())

    def _driver(self, d, driver):
        if driver:
            t = os.path.join(self.raiz, "sys/drivers", driver)
            os.makedirs(t, exist_ok=True)
            os.symlink(t, os.path.join(self.raiz, d, "driver"))

    def pci(self, sitio, clase, marca, modelo, driver="", red=False):
        real, d = f"sys/devices/pci0000:00/0000:{sitio}", f"sys/bus/pci/devices/0000:{sitio}"
        for f, v in (("class", "0x" + clase), ("vendor", "0x" + marca), ("device", "0x" + modelo),
                     ("modalias", f"pci:{marca}{modelo}")):
            self.poner(f"{real}/{f}", v + "\n")
        self._driver(real, driver)
        os.makedirs(os.path.join(self.raiz, "sys/bus/pci/devices"), exist_ok=True)
        os.symlink(os.path.join(self.raiz, real), os.path.join(self.raiz, d))
        if red:
            self.red(real, sitio)
        return self

    def red(self, real, nombre):
        os.makedirs(os.path.join(self.raiz, real, "net/w/phy80211"))
        os.makedirs(os.path.join(self.raiz, "sys/class/net"), exist_ok=True)
        os.symlink(os.path.join(self.raiz, real, "net/w"),
                   os.path.join(self.raiz, "sys/class/net", nombre.replace(":", "-")))

    def usb(self, puerto, clase, marca, modelo, producto, driver="", red=False):
        base = f"sys/bus/usb/devices/{puerto}"
        for f, v in (("idVendor", marca), ("idProduct", modelo), ("product", producto)):
            self.poner(f"{base}/{f}", v)
        for f, v in zip(("bInterfaceClass", "bInterfaceSubClass", "bInterfaceProtocol"),
                        (clase[:2], clase[2:4], clase[4:])):
            self.poner(f"{base}:1.0/{f}", v)
        self.poner(f"{base}:1.0/modalias", f"usb:{marca}{modelo}")
        self._driver(f"{base}:1.0", driver)
        if red:
            self.red(f"{base}:1.0", puerto)
        return self

    def uno(self, tipo):
        x = [x for x in th.listar() if x["tipo"] == tipo]
        assert len(x) == 1, x
        return x[0]


def portatil(**k):
    return (Equipo(**k).pci("00:02.0", "030000", "8086", "5916", "i915")
            .pci("00:02.1", "038000", "8086", "5916")                       # la misma gráfica, repetida
            .pci("00:1f.3", "040300", "8086", "9d71", "snd_hda_intel")
            .pci("00:1f.6", "020000", "8086", "15d8", "e1000e")
            .pci("00:17.0", "010601", "8086", "9d03", "ahci")
            .pci("00:14.2", "118000", "8086", "9d31"))                      # sensor sin driver: da igual


def probar_mirar():
    e = portatil().pci("02:00.0", "028000", "8086", "24fd", "iwlwifi", red=True)
    e.usb("1-7", "e00101", "8087", "0a2b", "", "btusb")
    e.poner("sys/class/video4linux/video0/name", "Integrated Camera: Integrated C")
    e.poner("sys/class/video4linux/video0/index", "0")
    e.poner("sys/class/video4linux/video1/name", "Integrated Camera: Integrated C")
    e.poner("sys/class/video4linux/video1/index", "1")
    r = th.listar()
    assert [x["tipo"] for x in r] == ["grafica", "wifi", "red", "bluetooth", "sonido", "camara"], r
    assert all(x["estado"] == "bien" and not x["accion"] for x in r), r
    assert r[0]["nombre"] == "Intel HD Graphics 620" and r[5]["nombre"] == "Integrated Camera"

    # NVIDIA: la rama por época, y nada para las que dejarían al escritorio sin arrancar
    for modelo, rama, nombre in (("28e0", "nvidia", "NVIDIA GeForce RTX 4060 Max-Q / Mobile"),
                                 ("1c8d", "nvidia-580xx", "NVIDIA GeForce GTX 1050 Mobile"), ("1180", "", None)):
        assert th.rama_nvidia(modelo) == rama
        e = Equipo().pci("01:00.0", "030000", "10de", modelo, "nouveau").pci("01:00.1", "040300", "10de", "0fb9",
                                                                              "snd_hda_intel")
        x = th.listar()
        assert len(x) == 1, "el sonido de la gráfica no va aparte"
        assert (x[0]["estado"], x[0]["accion"]) == (("mejor", "nvidia") if rama else ("bien", "")), x
        assert nombre is None or x[0]["nombre"] == nombre, x
    # Instalada: funciona, falta reiniciar, o el Arranque seguro no la deja
    nv = dict(paquetes=TODO_FW | {"akmod-nvidia"})
    assert Equipo(**nv).pci("01:00.0", "030000", "10de", "28e0", "nvidia").uno("grafica")["estado"] == "bien"
    e = Equipo(seguro=True, **nv).pci("01:00.0", "030000", "10de", "28e0", "nouveau")
    assert e.uno("grafica")["accion"] == "clave"
    e.poner(th.REINICIAR, "")
    assert e.uno("grafica")["estado"] == "reiniciar"
    e = Equipo(**nv).pci("01:00.0", "030000", "10de", "28e0", "nouveau")
    assert (e.uno("grafica")["estado"], e.uno("grafica")["accion"]) == ("falta", "nvidia")

    # Broadcom: solo si no funciona con el driver libre
    bcm = "02:00.0", "028000", "14e4", "43a0"
    assert Equipo().pci(*bcm, "bcma-pci-bridge").uno("wifi")["accion"] == "broadcom"
    assert Equipo().pci(*bcm, "bcma-pci-bridge", red=True).uno("wifi")["estado"] == "bien"
    x = Equipo(paquetes=TODO_FW | {"akmod-wl"}).pci(*bcm, "wl", red=True).uno("wifi")
    assert x["estado"] == "bien" and x["nombre"] == "Broadcom BCM4360 802.11ac Dual Band"

    # Firmware
    e = Equipo(paquetes=TODO_FW - {"iwlwifi-dvm-firmware"}).pci("02:00.0", "028000", "8086", "24fd", "iwlwifi")
    assert e.uno("wifi")["accion"] == "firmware" and th.firmware_que_falta() == ["iwlwifi-dvm-firmware"]
    e = Equipo(paquetes=TODO_FW - {"amd-gpu-firmware"}, alias={"pci:10026798": "amdgpu\n"})
    e.pci("01:00.0", "030000", "1002", "6798")
    assert e.uno("grafica")["accion"] == "firmware" and th.firmware_que_falta() == ["amd-gpu-firmware"]
    e = Equipo(paquetes=set()).usb("1-7", "e00101", "0bda", "b00a", "Bluetooth Radio", "btusb")
    assert e.uno("bluetooth")["accion"] == "firmware" and th.firmware_que_falta() == ["realtek-firmware"]

    # Sin driver, y con driver que no arranca
    assert Equipo().pci("03:00.0", "020000", "1234", "0001").uno("red")["estado"] == "sin"
    x = Equipo(alias={"pci:12340001": "cosa"}).pci("03:00.0", "020000", "1234", "0001").uno("red")
    assert x["estado"] == "falta" and not x["accion"]
    assert Equipo().usb("1-2", "ffffff", "0bda", "8812", "802.11n WLAN Adapter").uno("wifi")["estado"] == "sin"
    assert not Equipo().usb("1-3", "ffffff", "138a", "0090", "Fingerprint").pci(
        "00:16.0", "078000", "8086", "9d3a").uno_o_nada()

    # Sin rpm (otra distribución) no se inventa nada que instalar
    e = Equipo().pci("01:00.0", "030000", "10de", "28e0", "nouveau")
    th.orden = lambda *a, **k: ""
    assert th.listar()[0]["estado"] == "bien"


Equipo.uno_o_nada = lambda _: th.listar()


def probar_aviso():
    e = Equipo().pci("02:00.0", "028000", "14e4", "43a0")
    e.pci("01:00.0", "030000", "10de", "28e0", "nouveau")          # opcional: de eso no se avisa
    th.avisar()
    th.avisar()
    assert len(e.avisos) == 1 and "Wi-Fi" in e.avisos[0][0], e.avisos
    e2 = Equipo().pci("02:00.0", "028000", "14e4", "43a0", "wl", red=True)
    th.avisar()
    assert not e2.avisos
    e = Equipo().pci("02:00.0", "028000", "14e4", "43a0")
    th.avisar()
    assert len(e.avisos) == 1, "si vuelve a fallar, vuelve a avisar"
    os.unlink(os.path.join(CASA, ".local/state/oliba/hardware-avisado"))
    e.poner("proc/cmdline", "root=live rd.live.image")
    th.avisar()
    assert len(e.avisos) == 1
    r = subprocess.run([sys.executable, "-X", "importtime", os.path.join(BIN, "oliba_hardware.py")],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0 and "PySide6" not in r.stderr, r.stderr[-500:]


FWUPD = json.dumps({"Devices": [
    {"Name": "System Firmware", "DeviceId": "a" * 40, "Vendor": "LENOVO", "Version": "1.10",
     "Flags": ["internal", "updatable", "needs-reboot"], "Releases": [{"Version": "1.12"}, {"Version": "1.11"}]},
    {"Name": "Unifying Receiver", "DeviceId": "b" * 40, "Vendor": "Logitech", "Version": "RQR12", "Flags": [],
     "Problems": ["require-ac-power"], "Releases": [{"Version": "RQR24"}]},
    {"Name": "Sin nada", "DeviceId": "c" * 40}, {"Name": "Raro", "DeviceId": "--help", "Releases": [{}]}]})


def cargar(nombre):
    c = SourceFileLoader(nombre.replace("-", "_"), os.path.join(BIN, nombre))
    m = module_from_spec(spec_from_loader(c.name, c))
    c.exec_module(m)
    return m


def probar_ayudante():
    ruta = os.path.join(BIN, "oliba-hardware-helper")
    for mal in ([], ["vim"], ["nvidia", "vim"], ["placa:--help"], ["placa:" + "a" * 39], ["todo"], ["instalar"]):
        r = subprocess.run([sys.executable, ruta, *mal], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           timeout=30)
        assert r.returncode == 1 and not r.stdout and "Centro de control" in r.stderr, (mal, r)

    ayu = cargar("oliba-hardware-helper")
    dichos, hechas = [], []
    import oliba_paquetes
    ayu.decir = oliba_paquetes.decir = lambda **k: dichos.append(k)

    class Falso(ayu.Hardware):
        """Apunta lo que haría; «respuestas» dice cómo acaba cada orden."""
        respuestas, dnf_mal, codigo = {}, "", ""

        def salida(self, *args, **_):
            hechas.append(" ".join(args))
            return next((v for k, v in self.respuestas.items() if " ".join(args).startswith(k)), (0, ""))

        def rpm(self, *args):
            hechas.append(" ".join(args))
            return "rpmfusion" in args[-1]

        def dnf(self, *args, texto=""):
            hechas.append("dnf " + " ".join(args))
            return self.dnf_mal

        def pedir_clave(self, codigo):
            self.codigo = codigo
            return True

        def funciona(self, _):
            return False

    def correr(que, **respuestas):
        dichos.clear()
        hechas.clear()
        f = Falso([que], type("E", (), {"mirar": lambda _: None})(), None)
        f.respuestas = {k.replace("_", " "): v for k, v in respuestas.items()}
        f.avisar = lambda *a: None
        return f, f.todo()

    # NVIDIA sin Arranque seguro: la rama que toca, se comprueba que el driver existe y se pide reiniciar
    ayu.CLAVE_AKMODS = os.path.join(CASA, "clave.der")
    open(ayu.CLAVE_AKMODS, "w").close()
    e = Equipo().pci("01:00.0", "030000", "10de", "1c8d", "nouveau")
    e.poner("run/x", "")
    _, bien = correr("nvidia")
    assert bien and any(h.startswith("dnf install akmod-nvidia-580xx xorg-x11-drv-nvidia-580xx ") for h in hechas)
    assert not any("mokutil" in h or "kmodgenca" in h for h in hechas), hechas
    assert os.path.exists(th.ruta(th.REINICIAR)) and dichos == [{"que": "nvidia", "estado": "hecho"}]
    # Si no compila, se quita y no se deja a medias
    os.unlink(th.ruta(th.REINICIAR))
    _, bien = correr("nvidia", modinfo=(1, ""))
    assert not bien and hechas[-1].startswith("dnf remove akmod-nvidia*") and dichos[-1]["estado"] == "mal"
    assert not os.path.exists(th.ruta(th.REINICIAR))
    # Con Arranque seguro: la clave antes de compilar, y un código de cifras
    e = Equipo(seguro=True).pci("01:00.0", "030000", "10de", "28e0", "nouveau")
    e.poner("run/x", "")
    f, bien = correr("nvidia")
    orden = [next(i for i, h in enumerate(hechas) if h.startswith(p))
             for p in ("kmodgenca -a", "dnf install akmod-nvidia ", "akmods --force", "mokutil --test-key",
                       "mokutil --timeout -1")]
    assert bien and orden == sorted(orden), hechas
    assert len(f.codigo) == 8 and f.codigo.isdigit() and {"que": "nvidia", "codigo": f.codigo} in dichos
    correr("clave", **{"mokutil_--test-key": (0, "x is already enrolled")})
    assert not any("codigo" in d for d in dichos)
    # Una gráfica sin driver oficial válido no instala nada
    Equipo().pci("01:00.0", "030000", "10de", "1180", "nouveau")
    _, bien = correr("nvidia")
    assert not bien and not hechas
    # Broadcom y firmware
    Equipo().pci("02:00.0", "028000", "14e4", "43a0").poner("run/x", "")
    assert correr("broadcom")[1] and "dnf install akmod-wl broadcom-wl" in hechas
    Equipo(paquetes=set()).usb("1-7", "e00101", "0bda", "b00a", "Radio", "btusb").poner("run/x", "")
    assert correr("firmware")[1] and "dnf install realtek-firmware" in hechas and "modprobe btusb" in hechas
    # Firmware de la placa: solo si se puede ahora
    ok = {"fwupdmgr_get-updates": (0, "aviso suelto\n" + FWUPD + "\notro")}
    assert correr("placa:" + "a" * 40, **ok)[1] and hechas[-1].startswith("fwupdmgr update " + "a" * 40)
    assert not correr("placa:" + "b" * 40, **ok)[1] and "cargador" in dichos[-1]["error"] and len(hechas) == 1

    # El código llega a mokutil por un terminal, dos veces, y no por la línea de órdenes
    falso = os.path.join(CASA, "mokutil.py")
    with open(falso, "w", encoding="utf-8") as fh:
        fh.write("import getpass, sys\na = getpass.getpass('input password: ')\n"
                 "b = getpass.getpass('input password again: ')\nsys.exit(0 if a == b == '12345678' else 1)\n")
    ejecutar = os.execve
    ayu.os.execve = lambda _p, _a, ent: ejecutar(sys.executable, [sys.executable, falso], ent)
    h = ayu.Hardware(["clave"], None, None)
    assert h.pedir_clave("12345678") and not h.pedir_clave("00000000")
    ayu.os.execve = ejecutar


def probar_pagina():
    from PySide6.QtWidgets import QApplication, QLabel, QPushButton
    import oliba_hardware_ui as ui
    app = QApplication.instance() or QApplication([])
    ui.PaginaHardware.conectado = lambda _: red[0]
    red = [True]

    def hasta(cond, que):
        fin = time.time() + 10
        while not cond():
            assert time.time() < fin, que
            app.processEvents()
            time.sleep(0.01)

    def textos(p):
        return " | ".join(x.text() for x in p.findChildren(QLabel) if not x.isHidden())

    def boton(p, texto):
        return next((b for b in p.findChildren(QPushButton) if b.text() == texto and not b.isHidden()), None)

    def nueva():
        p = ui.PaginaHardware(lambda: dict(card="#fff", line="#ddd", accent="#007aff", danger="#c62828"))
        p.resumenes, p.fines = [], []
        p.resumen.connect(p.resumenes.append)
        p.acabado.connect(p.fines.append)
        p.show()
        hasta(lambda: p.lista is not None and not p.mirando, "mira")
        app.sendPostedEvents(None, 52)          # DeferredDelete
        return p

    def ayudante(*pasos, fin=0):
        ruta = os.path.join(CASA, "ayudante.py")
        with open(ruta, "w", encoding="utf-8") as fh:
            fh.write("import sys\n" + "".join(
                "assert sys.stdin.readline() == 'cancelar\\n'\n" if p == "cancelar" else
                f"print({json.dumps(json.dumps(p))}, flush=True)\n" for p in pasos)
                + f"open({ruta + '.args'!r}, 'w').write(' '.join(sys.argv[1:]))\nsys.exit({fin})\n")
        ui.ORDEN = [sys.executable, ruta]
        return ruta + ".args"

    portatil()
    p = nueva()
    assert "Todo en orden" in textos(p) and not boton(p, "Instalar") and p.resumenes == [""]

    # NVIDIA con código: se enseña y sigue ahí hasta reiniciar
    e = Equipo(seguro=True).pci("01:00.0", "030000", "10de", "28e0", "nouveau")
    p = nueva()
    assert p.resumenes == [""], "lo opcional no sale en la portada"
    args = ayudante({"que": "nvidia", "estado": "ahora", "texto": "Descargando, 5 %", "parte": 0.05,
                     "cancelable": True}, {"que": "nvidia", "codigo": "12345678"},
                    {"que": "nvidia", "estado": "hecho"})
    e.poner(th.REINICIAR, "")
    boton(p, "Instalar").click()
    hasta(lambda: p.fines, "acaba")
    hasta(lambda: p.lista is not None and not p.mirando, "vuelve a mirar")
    with open(args, encoding="utf-8") as fh:
        assert fh.read() == "nvidia"
    app.sendPostedEvents(None, 52)
    assert "1234 5678" in textos(p) and "código" in p.fines[0] and boton(p, "Reiniciar") and not p.error

    # Cancelar y contraseña no dada: como estaba, sin error
    Equipo().pci("02:00.0", "028000", "14e4", "43a0")
    p = nueva()
    assert p.resumenes == ["Falta el driver de tu Wi-Fi."]
    ayudante({"que": "broadcom", "estado": "ahora", "texto": "Descargando", "parte": 0.1, "cancelable": True},
             "cancelar", fin=130)
    boton(p, "Instalar").click()
    hasta(lambda: p.b_cancelar.isVisible(), "se puede cancelar")
    p.b_cancelar.click()
    hasta(lambda: p.fines, "cancelado")
    assert p.fines == [""] and not p.error
    ayudante(fin=126)
    p.empezar("broadcom")
    hasta(lambda: len(p.fines) == 2, "sin contraseña")
    assert not p.error
    # Fallo contado por el ayudante, y ayudante que se corta
    ayudante({"que": "broadcom", "estado": "mal", "error": "No hay sitio."}, fin=1)
    p.empezar("broadcom")
    hasta(lambda: len(p.fines) == 3, "falla")
    assert p.error == "No hay sitio."
    ayudante(fin=1)
    p.empezar("broadcom")
    hasta(lambda: len(p.fines) == 4, "cortado")
    assert "cortado" in p.error

    # Sin red se dice cómo conseguirla
    red[0] = False
    p = nueva()
    assert "móvil por USB" in textos(p) and boton(p, "Conectar…") and not boton(p, "Instalar")
    red[0] = True
    # En la sesión de la ISO no se instala
    Equipo().pci("02:00.0", "028000", "14e4", "43a0").poner("proc/cmdline", "rd.live.image")
    p = nueva()
    assert not boton(p, "Instalar") and "en el disco" in textos(p)

    # Firmware
    portatil()
    p = nueva()
    th.buscar_firmware = lambda: th.leer_firmware(FWUPD)
    p.buscar()
    hasta(lambda: p.novedades is not None, "busca")
    app.sendPostedEvents(None, 52)
    botones = [b.isEnabled() for b in p.findChildren(QPushButton) if b.text() == "Actualizar"]
    assert botones == [True, False] and "LENOVO System Firmware" in textos(p) and "cargador" in textos(p)
    ayudante({"que": "placa", "estado": "hecho"})
    p.empezar("placa:" + "a" * 40)
    hasta(lambda: p.fines, "actualiza")
    assert [n["id"][0] for n in p.novedades] == ["b"]
    th.buscar_firmware = lambda: None
    p.buscar()
    hasta(lambda: p.busqueda_mal, "sin red")


def probar_debian():
    """Los mismos aparatos, con los paquetes de Debian."""
    th.elegir(True)
    todo = set(th.PAQUETES)
    ayu = cargar("oliba-hardware-helper")
    try:
        for modelo, estado in (("28e0", "mejor"), ("1c8d", "mejor"), ("1180", "bien"), ("2c02", "bien")):
            e = Equipo(paquetes=todo).pci("01:00.0", "030000", "10de", modelo, "nouveau")
            assert e.uno("grafica")["estado"] == estado, modelo
        e = Equipo(paquetes=todo | {"nvidia-driver"}, seguro=True).pci("01:00.0", "030000", "10de", "28e0")
        assert e.uno("grafica")["accion"] == "clave"
        # Nada instalado, ni siquiera un firmware: se sabe que falta
        e = Equipo(paquetes=()).pci("02:00.0", "028000", "8086", "24fd", "iwlwifi")
        assert e.uno("wifi")["accion"] == "firmware" and th.firmware_que_falta() == ["firmware-iwlwifi"]
        x = Equipo(paquetes=todo | {"broadcom-sta-dkms"}).pci("02:00.0", "028000", "14e4", "43a0", "wl", red=True)
        assert x.uno("wifi")["estado"] == "bien"

        dichos, hechas = [], []
        import oliba_paquetes
        ayu.decir = oliba_paquetes.decir = lambda **k: dichos.append(k)
        ayu.CLAVE_AKMODS = os.path.join(CASA, "clave.der")
        ayu.FUENTE = os.path.join(CASA, "drivers.sources")

        class Falso(ayu.HardwareDebian):
            ajustes = os.path.join(CASA, "oliba-nvidia.conf")
            hay, dentro, fallo, compila, cancela = True, (), "", True, False

            def avisar(self, *_):
                pass

            def kernel(self):
                return "7.3.9"

            def pedir_clave(self, codigo):
                self.codigo = codigo
                return True

            def listas(self):
                hechas.append("listas")
                return ""

            def salida(self, *args, **_):
                hechas.append(" ".join(args))
                if args[1] == "policy":
                    si = self.hay or os.path.exists(ayu.FUENTE)
                    return 0, "".join(f"{p}:\n  Candidate: {'1' if si else '(none)'}\n" for p in args[2:])
                if args[1] == "indextargets":
                    return 0, "Debian main\nDebian non-free-firmware\nGoogle LLC main\n"
                if args[0] == "dpkg-query":
                    return 0, "".join(f"{self.dentro[p]} {p}\n" for p in args[4:] if p in self.dentro)
                return int(args[0] == "modinfo" and not self.compila), ""

            def apt(self, accion, *paquetes, texto=""):
                hechas.append(" ".join((accion, *paquetes)))
                if accion == "remove":
                    self.dentro = {p: "config-files" for p in paquetes}
                    return ""
                if self.cancela:
                    raise oliba_paquetes.Cancelado
                self.dentro = {p: "half-configured" if self.fallo else "installed" for p in paquetes}
                return self.fallo

        def correr(que, **k):
            dichos.clear()
            hechas.clear()
            f = Falso([que], type("E", (), {"mirar": lambda _: None})(), None)
            f.dentro = {}
            vars(f).update(k)
            return f, f.todo()

        # NVIDIA: el ajuste de Wayland está puesto antes de instalar, y se queda
        e = Equipo(paquetes=todo).pci("01:00.0", "030000", "10de", "28e0", "nouveau")
        e.poner("run/x", "")
        assert correr("nvidia")[1] and os.path.exists(th.ruta(th.REINICIAR))
        with open(Falso.ajustes, encoding="utf-8") as fh:
            assert "nvidia-current-drm modeset=1" in fh.read()
        assert any(h.startswith("install linux-image-amd64 linux-headers-amd64 ") and " nvidia-driver " in h
                   for h in hechas) and not os.path.exists(ayu.FUENTE), hechas
        # Volver al libre: fuera el driver, su configuración y el ajuste
        assert correr("libre", dentro={"nvidia-driver": "installed", "nvidia-kernel-dkms": "installed"})[1]
        assert "remove nvidia-driver nvidia-kernel-dkms" in hechas and not os.path.exists(Falso.ajustes)
        assert "dpkg --purge nvidia-driver nvidia-kernel-dkms" in hechas
        # Si no compila, o se cancela, no queda nada
        for mal in (dict(fallo="Error en nvidia-kernel-dkms"), dict(compila=False)):
            os.unlink(th.ruta(th.REINICIAR)) if os.path.exists(th.ruta(th.REINICIAR)) else None
            assert not correr("nvidia", **mal)[1] and "compatible" in dichos[-1]["error"], dichos
            assert any(h.startswith("dpkg --purge nvidia-driver") for h in hechas)
            assert not os.path.exists(Falso.ajustes) and not os.path.exists(th.ruta(th.REINICIAR))
        try:
            correr("nvidia", cancela=True)
            raise AssertionError("no ha cancelado")
        except oliba_paquetes.Cancelado:
            assert not os.path.exists(Falso.ajustes) and not any(h.startswith("remove") for h in hechas)
        # Con el disco lleno se dice eso, y también se quita
        assert not correr("nvidia", fallo="No hay suficiente espacio en disco.")[1]
        assert "espacio" in dichos[-1]["error"] and any(h.startswith("remove") for h in hechas)
        # Una RTX 50 no la lleva el driver de Debian
        Equipo(paquetes=todo).pci("01:00.0", "030000", "10de", "2c02", "nouveau")
        assert not correr("nvidia")[1] and not hechas
        # Arranque seguro: el código, y la clave de dkms
        e = Equipo(paquetes=todo, seguro=True).pci("02:00.0", "028000", "14e4", "43a0")
        e.poner("run/x", "")
        f, bien = correr("broadcom")
        assert bien and f.codigo.isdigit() and {"que": "broadcom", "codigo": f.codigo} in dichos
        # Las secciones que falten se añaden, solo esas
        Equipo(paquetes=()).usb("1-7", "e00101", "0bda", "b00a", "Radio", "btusb").poner("run/x", "")
        assert correr("firmware", hay=False)[1] and "install firmware-realtek" in hechas
        with open(ayu.FUENTE, encoding="utf-8") as fh:
            assert "Components: contrib non-free\n" in fh.read()
        os.unlink(ayu.FUENTE)
    finally:
        th.elegir(False)


if __name__ == "__main__":
    probar_mirar()
    probar_aviso()
    probar_ayudante()
    probar_pagina()
    probar_debian()
    print("Hardware: todo bien")
