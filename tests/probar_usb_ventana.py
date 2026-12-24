#!/usr/bin/python3
"""Pruebas de la ventana de «USB de arranque» con USB inventados: no lee ni escribe en ninguno."""
import json
import os
import sys
import tempfile
import time
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["HOME"] = tempfile.mkdtemp(prefix="prueba-usb-")
sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [AQUI, os.path.join(AQUI, "..", "desktop", "bin")]
import titan_usb as tu  # noqa: E402
from probar_usb import M, iso  # noqa: E402

_carga = SourceFileLoader("ventana", os.path.join(AQUI, "..", "desktop", "bin", "titan-usb"))
mod = module_from_spec(spec_from_loader("ventana", _carga))
_carga.exec_module(mod)
conectados = []
tu.leer_usb = lambda: list(conectados)


def usb(n, tam):
    return {"ruta": f"/{n}", "drive": f"/d{n}", "dev": f"/dev/{n}", "tamano": tam, "nombre": n, "tarjeta": False,
            "id": n, "partes": [{"nombre": "<b>x</b>", "fs": "vfat", "tamano": 1, "usado": 5 * M}]}


def main():
    app = mod.QApplication([])
    v = mod.Ventana()
    v.show()

    def hasta(cond, que):
        fin = time.time() + 5
        while not cond():
            assert time.time() < fin, que
            app.processEvents()
            time.sleep(0.01)
    hasta(lambda: v.usbs == [], "lista vacía")
    assert v.vacio.isVisible() and not v.b_grabar.isEnabled()
    v.poner_imagen(iso(os.path.join(os.environ["HOME"], "a.iso"), 3 * M, particiones=True))

    # Uno demasiado pequeño no se puede elegir; con uno solo que vale, sale elegido; con dos, no
    conectados[:] = [usb("mini", M), usb("uno", 9 * M)]
    v.leer()
    hasta(lambda: len(v.filas) == 2, "dos filas")
    assert v.sel == "/uno" and v.b_grabar.isEnabled() and not v.filas["/mini"].isEnabled()
    conectados[:] = [usb("dos", 9 * M), usb("tres", 9 * M)]
    v.leer()
    hasta(lambda: "/dos" in v.filas, "cambio de USB")
    assert v.sel is None and not v.b_grabar.isEnabled()
    v.elegir_usb("/tres")

    # Sin confirmar no se graba; al confirmar se graba en el elegido, y solo en ese
    hechos = []

    def grabar(motor, im, u):
        hechos.append((im["nombre"], u["nombre"]))
        for i in range(100):
            motor._seguir()
            motor.aviso("grabar", i, 100)
            time.sleep(0.01)
        motor.aviso("comprobar", 100, 100)
    tu.Motor.grabar = grabar
    mod.Pregunta.exec = lambda _: False
    v.b_grabar.click()
    assert not hechos and v.paginas.currentIndex() == 0
    mod.Pregunta.exec = lambda _: True
    v.b_grabar.click()
    assert v.paginas.currentIndex() == 1
    otra = v.imagen
    v.recibir(["/otra.iso"])                     # abrir otra imagen a medias no cambia nada
    assert v.imagen is otra
    hasta(lambda: v.paginas.currentIndex() == 2, "final")
    assert hechos == [("a.iso", "tres")] and "listo" in v.t_final.text()

    # Cancelar a medias
    v.volver()
    v.b_grabar.click()
    hasta(lambda: v.escrito, "avance")
    v.b_cancelar.click()
    hasta(lambda: v.paginas.currentIndex() == 2, "cancelado")
    assert "cancelada" in v.t_final.text() and not v.b_expulsar.isVisible()

    # Contraseña cancelada: vuelve al principio con todo elegido
    def sin_permiso(*_):
        raise tu.SinPermiso()
    tu.Motor.grabar = sin_permiso
    v.volver()
    v.b_grabar.click()
    hasta(lambda: v.paginas.currentIndex() == 0, "sin permiso")
    assert v.sel == "/tres" and v.b_grabar.isEnabled()

    # Claro, oscuro y acento con la ventana abierta
    ruta = os.path.join(os.environ["HOME"], ".config", "qt-shell")
    os.makedirs(ruta, exist_ok=True)
    for modo, acento, fondo in (("dark", "#ff9500", "#171922"), ("light", "#34c759", "#f3f5fa")):
        with open(os.path.join(ruta, "theme.json"), "w", encoding="utf-8") as fh:
            json.dump({"mode": modo, "accent": acento}, fh)
        v.tema()
        assert acento in v.styleSheet() and v.grab().toImage().pixelColor(5, 5).name() == fondo, modo
    v.close()
    assert not v.isVisible()
    print("Todo bien")


if __name__ == "__main__":
    main()
    os._exit(0)
