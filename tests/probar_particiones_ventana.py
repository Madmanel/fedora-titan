#!/usr/bin/python3
"""Pruebas de la ventana de Particiones con discos inventados: no lee ni escribe en ninguno y no
necesita permisos. La partición elegida nunca puede cambiar sola: los cambios irían a otra."""
import json
import os
import sys
import tempfile
import time
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["HOME"] = tempfile.mkdtemp(prefix="prueba-ventana-")
sys.dont_write_bytecode = True
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "desktop", "bin")
sys.path.insert(0, BIN)
import oliba_particiones as tp  # noqa: E402

M, G = tp.MIB, 1024 * tp.MIB


def discos(pruebas=False):
    out = []
    for dev in ("x", "y"):
        pos, partes = M, []
        for i, (n, fs, t) in enumerate((("EFI", "vfat", 600 * M), ("Uno", "ext4", 20 * G), ("Dos", "btrfs", 50 * G),
                                        ("Tres", "ntfs", 30 * G)), 1):
            partes.append({"ruta": f"/dev/{dev}{i}", "num": i, "inicio": pos, "tamano": t, "fs": fs, "nombre": n,
                           "tipo": "", "extendida": False, "usos": [], "usado": None})
            pos += t
        d = {"ruta": f"/dev/{dev}", "dev": dev, "tamano": 200 * G, "sector": 512, "nombre": dev, "tipo": "SSD",
             "externo": False, "solo_lectura": False, "tabla": "gpt", "ptuuid": dev, "partes": partes,
             "sin_tabla": "", "usos": []}
        d["huella"] = tp.huella(d)
        out.append(d)
    return out


tp.leer_discos = discos
_carga = SourceFileLoader("ventana", os.path.join(BIN, "oliba-partitions"))
app_mod = module_from_spec(spec_from_loader("ventana", _carga))
_carga.exec_module(app_mod)


def modo_en_vivo(v):
    """Al cambiar de modo o de acento con la ventana abierta, todo se repinta sin perder la elegida."""
    ruta = os.path.join(os.environ["HOME"], ".config", "qt-shell")
    os.makedirs(ruta, exist_ok=True)
    v.elegir(3)
    for modo, acento, fondo in (("dark", "#ff9500", "#171922"), ("light", "#34c759", "#f3f5fa")):
        with open(os.path.join(ruta, "theme.json"), "w", encoding="utf-8") as fh:
            json.dump({"mode": modo, "accent": acento}, fh)
        v.tema()             # lo que llama oliba_common.seguir_modo
        assert fondo in v.styleSheet() and acento in v.styleSheet(), modo
        assert v.grab().toImage().pixelColor(v.width() - 5, 5).name() == fondo
        assert v.sel == 3


def discos_en_vivo(v, app):
    """Un USB conectado con la ventana delante aparece solo; con cambios preparados, espera."""
    def pasa(cond, seg=6):
        fin = time.monotonic() + seg
        while time.monotonic() < fin and not cond():
            app.processEvents()
            time.sleep(0.02)
        return cond()
    v.elegir_disco("/dev/x")
    v.elegir(3)
    v.borrar()
    usb = dict(discos()[1], ruta="/dev/z", dev="z", nombre="USB", externo=True)
    tp.leer_discos = lambda pruebas=False: discos() + [usb]
    v.algo_cambia()
    assert not pasa(lambda: len(v.reales) == 3, 1.5) and len(v.cola) == 1
    assert not v.acc["actualizar"].isEnabled()
    v.deshacer()
    elegida = v.sel
    assert pasa(lambda: v.discos.count() == 3), "no ha aparecido el USB"
    assert (v.ruta, v.sel) == ("/dev/x", elegida)
    tp.leer_discos = discos
    v.acc["actualizar"].trigger()
    assert v.discos.count() == 2


def main():
    app = app_mod.QApplication([])
    v = app_mod.Ventana()
    v.show()
    pedidas = []

    def pedir(orden, fin, avisos=None):          # el ayudante, de mentira
        pedidas.append(orden)
        app.processEvents()
        fin({"usado": 5 * G, "minimo": 6 * G})
    v.pedir = pedir
    vistas = []

    def acepta(dlg):
        vistas.append(dlg.parte.nombre)
        dlg.barra.poner("fin", dlg.barra.inicio + 10 * G)
        return True
    app_mod.DialogoRedimension.exec = acepta
    for ruta in ("/dev/x", "/dev/y"):
        v.elegir_disco(ruta)
        for num, nombre in ((2, "Uno"), (3, "Dos"), (4, "Tres")):
            v.elegir(num)
            for _ in range(3):                    # repintar no puede cambiar la elegida
                v.refrescar()
                app.processEvents()
                assert v.sel == num, f"elegida {num}, ahora {v.sel}"
                assert v.tabla.currentItem().data(0, app_mod.Qt.UserRole) == num
            v.redimensionar()
            assert (pedidas[-1]["disco"], pedidas[-1]["parte"]) == (ruta, num), pedidas[-1]
            assert vistas[-1] == nombre, vistas
            op = v.cola[-1].op
            assert (op["disco"], op["parte"], op["tamano"]) == (ruta, num, 10 * G), op
            v.deshacer()
            assert v.sel == num and not v.cola
            v.borrar()
            assert v.cola[-1].op["parte"] == num
            v.deshacer()
    modo_en_vivo(v)
    discos_en_vivo(v, app)
    print("TODO BIEN")


if __name__ == "__main__":
    main()
