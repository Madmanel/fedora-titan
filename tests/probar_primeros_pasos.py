#!/usr/bin/python3
"""Pruebas de «Primeros pasos» con un ayudante de mentira: no instala nada ni pide permisos."""
import json
import os
import subprocess
import sys
import tempfile
import time
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader

os.environ["QT_QPA_PLATFORM"] = "offscreen"
CASA = os.environ["HOME"] = tempfile.mkdtemp(prefix="prueba-pasos-")
os.environ.pop("XDG_STATE_HOME", None)
sys.dont_write_bytecode = True
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "desktop", "bin")
sys.path.insert(0, BIN)


def cargar(nombre):
    c = SourceFileLoader(nombre.replace("-", "_"), os.path.join(BIN, nombre))
    m = module_from_spec(spec_from_loader(c.name, c))
    c.exec_module(m)
    return m


mod, ayu = cargar("titan-welcome"), cargar("titan-welcome-helper")
puestas, conectado = set(), [True]
mod.instalado = lambda q: q in puestas
mod.Ventana.conectado = lambda _: conectado[0]


def ayudante(*pasos, fin=0):
    """Escribe los avisos dados; «cancelar» espera a que la ventana lo pida."""
    guion = "import sys\n"
    for p in pasos:
        guion += "assert sys.stdin.readline() == 'cancelar\\n'\n" if p == "cancelar" else \
            f"print({json.dumps(json.dumps(p))}, flush=True)\n"
    ruta = os.path.join(CASA, "ayudante.py")
    with open(ruta, "w", encoding="utf-8") as fh:
        fh.write(guion + f"open({ruta + '.args'!r}, 'w').write(' '.join(sys.argv[1:]))\nsys.exit({fin})\n")
    mod.AYUDANTE = [sys.executable, ruta]
    return ruta + ".args"


def main():
    app = mod.QApplication([])
    app.setQuitOnLastWindowClosed(False)

    def hasta(cond, que):
        fin = time.time() + 8
        while not cond():
            assert time.time() < fin, que
            app.processEvents()
            time.sleep(0.01)

    def nueva():
        if os.path.exists(mod.MARCA):
            os.unlink(mod.MARCA)
        v = mod.Ventana()
        v.show()
        return v
    hecho = [{"que": q, "estado": "hecho"} for q in ("codecs", "chrome")]
    ahora = {"que": "codecs", "estado": "ahora", "texto": "Descargando, 5 %", "parte": 0.02, "cancelable": True}

    # Nada elegido o sin red: no se puede instalar. «Ahora no» apunta que no vuelva a salir
    v = nueva()
    assert v.b_si.isEnabled() and v.width() == mod.ANCHO
    for f in v.filas.values():
        f.boton.click()
    assert not v.b_si.isEnabled()
    v.filas["codecs"].boton.click()
    conectado[0] = False
    v.pintar()
    assert not v.b_si.isEnabled() and v.b_red.isVisible() and v.aviso.isVisible()
    conectado[0] = True
    v.pintar()
    assert v.b_si.isEnabled() and not v.b_red.isVisible()

    # Solo se pide lo elegido
    args = ayudante(ahora, hecho[0])
    v.b_si.click()
    hasta(lambda: v.fase == "fin", "acaba bien")
    with open(args, encoding="utf-8") as fh:
        assert fh.read() == "codecs"
    assert v.filas["codecs"].estado == "hecho" and v.filas["chrome"].estado == "elegir"
    assert os.path.exists(mod.MARCA) and v.b_si.text() == "Cerrar"

    v = nueva()
    v.b_no.click()
    assert os.path.exists(mod.MARCA) and not v.isVisible()

    # Cancelar vuelve al principio conservando lo que ya se instaló, y no lo da por atendido
    v = nueva()
    ayudante(hecho[0], dict(ahora, que="chrome"), "cancelar", fin=130)
    v.b_si.click()
    hasta(lambda: v.filas["chrome"].estado == "ahora", "en marcha")
    assert v.b_no.text() == "Cancelar" and v.b_no.isEnabled()
    v.b_no.click()
    hasta(lambda: v.fase == "elegir", "cancelado")
    assert [f.estado for f in v.filas.values()] == ["hecho", "elegir"] and not os.path.exists(mod.MARCA)

    # Contraseña no dada: como estaba
    v = nueva()
    ayudante(fin=126)
    v.b_si.click()
    hasta(lambda: v.fase == "elegir", "sin contraseña")
    assert v.b_si.isEnabled() and not v.aviso.isVisible()

    # Falla una: se dice por qué y «Reintentar» pide solo esa
    v = nueva()
    ayudante(hecho[0], {"que": "chrome", "estado": "mal", "error": "Sin red."}, fin=1)
    v.b_si.click()
    hasta(lambda: v.fase == "mal", "falla")
    assert v.aviso.text() == "Sin red." and not os.path.exists(mod.MARCA)
    args = ayudante(hecho[1])
    v.b_si.click()
    hasta(lambda: v.fase == "fin", "reintento")
    with open(args, encoding="utf-8") as fh:
        assert fh.read() == "chrome"

    # El ayudante se corta sin decir nada
    v = nueva()
    ayudante(ahora, fin=1)
    v.b_si.click()
    hasta(lambda: v.fase == "mal", "cortado")
    assert v.aviso.text()

    # Cerrada a medias, sigue hasta el final, avisa y termina
    v, avisos, salidas = nueva(), [], []
    v.avisar = lambda: avisos.append(v.fase)
    salir, mod.QApplication.quit = mod.QApplication.quit, lambda: salidas.append(1)
    ayudante(ahora, "cancelar", *hecho)
    v.b_si.click()
    hasta(lambda: v.filas["codecs"].estado == "ahora", "en marcha")
    v.close()
    assert not v.isVisible() and v.proceso and not salidas
    v.proceso.write(b"cancelar\n")          # solo para que el ayudante de mentira siga
    hasta(lambda: salidas, "termina")
    assert avisos == ["fin"]
    mod.QApplication.quit = salir

    # Al entrar en la sesión: con la marca puesta sale sin cargar Qt
    mod.apuntar()
    r = subprocess.run([sys.executable, "-X", "importtime", os.path.join(BIN, "titan-welcome"), "--inicio"],
                       capture_output=True, text=True, timeout=20)
    assert r.returncode == 0 and "PySide6" not in r.stderr, r.stderr[-500:]

    # Motivos de los fallos de dnf, con sus mensajes de verdad (dnf5 5.4)
    m = ayu.Instalador.motivo
    assert "conexión" in m(">>> Curl error (7): Could not connect to server\nNo match for argument: x")
    assert "firma" in m("Transaction failed: Signature verification failed.\nOpenPGP check for package")
    assert "sitio" in m("installing package x needs 60MB more space on the / filesystem")
    assert "disponible" in m("No match for argument: google-chrome-stable")

    # El ayudante no acepta otra cosa
    for mal in (["vim"], ["codecs", "vim"], ["--pruebas"], []):
        r = subprocess.run([sys.executable, os.path.join(BIN, "titan-welcome-helper"), *mal],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=20)
        assert r.returncode == 1 and not r.stdout, mal
    print("Primeros pasos: todo bien")


if __name__ == "__main__":
    main()
