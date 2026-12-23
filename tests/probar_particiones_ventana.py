#!/usr/bin/python3
"""Pruebas de la ventana de Particiones con discos inventados: no lee ni escribe en ninguno y no
necesita permisos. La partición elegida nunca puede cambiar sola: los cambios irían a otra."""
import os
import sys
import tempfile
from importlib.machinery import SourceFileLoader

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["HOME"] = tempfile.mkdtemp(prefix="prueba-ventana-")
sys.dont_write_bytecode = True
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "desktop", "bin")
sys.path.insert(0, BIN)
import titan_particiones as tp  # noqa: E402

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
app_mod = SourceFileLoader("ventana", os.path.join(BIN, "titan-partitions")).load_module()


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
    print("TODO BIEN")


if __name__ == "__main__":
    main()
