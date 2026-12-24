#!/usr/bin/python3
"""Pruebas de «Salud del disco» SOLO sobre un disco inventado que falla. Ejecutar como root:
    sudo python3 tests/probar_salud.py
Hace falta fusepy: el disco es un archivo FUSE que da errores donde se le dice, conectado como loop.
Una zona «cura» deja de fallar al escribirla (el disco pone un sector de reserva); una «fija», nunca."""
import errno
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "desktop", "bin"))
MIB = 1024 * 1024


def disco_malo(punto, zonas):
    from fuse import FUSE, FuseOSError, Operations
    n = 200 * MIB
    f = open(punto + ".img", "w+b")
    f.truncate(n)

    class Disco(Operations):
        def getattr(self, ruta, fh=None):
            if ruta == "/":
                return {"st_mode": 0o40755, "st_nlink": 2}
            if ruta == "/d":
                return {"st_mode": 0o100600, "st_nlink": 1, "st_size": n}
            raise FuseOSError(errno.ENOENT)

        def read(self, ruta, k, pos, fh):
            if any(a < pos + k and b > pos for a, b, _ in zonas):
                raise FuseOSError(errno.EIO)
            return os.pread(f.fileno(), k, pos)

        def write(self, ruta, x, pos, fh):
            for z in [z for z in zonas if z[0] < pos + len(x) and z[1] > pos]:
                if z[2] == "fija":
                    raise FuseOSError(errno.EIO)
                if pos <= z[0] and pos + len(x) >= z[1]:
                    zonas.remove(z)
            return os.pwrite(f.fileno(), x, pos)
    FUSE(Disco(), punto, foreground=True, nothreads=True, direct_io=True)


class Malo:
    """Conecta un disco inventado con las zonas malas que se pidan y lo desconecta al acabar."""

    def __init__(self, zonas):
        self.zonas = zonas

    def __enter__(self):
        self.t = tempfile.mkdtemp(prefix="prueba-salud-")
        self.m = os.path.join(self.t, "m")
        os.mkdir(self.m)
        self.p = subprocess.Popen([sys.executable, os.path.abspath(__file__), self.m, repr(self.zonas)])
        for _ in range(100):
            if os.path.exists(self.m + "/d"):
                break
            time.sleep(0.05)
        self.dev = subprocess.run(["losetup", "-f", "--show", "-P", "--direct-io=on", self.m + "/d"], check=True,
                                  capture_output=True, text=True).stdout.strip()
        return self.dev

    def __exit__(self, *_):
        subprocess.run(["losetup", "-d", self.dev])
        for _ in range(50):
            if subprocess.run(["umount", self.m], capture_output=True).returncode == 0:
                break
            time.sleep(0.1)
        self.p.wait(10)
        shutil.rmtree(self.t)


def smart(pasa=True, horas=100, **at):
    ids = {"cambiados": 5, "pendientes": 197, "ilegibles": 198}
    return {"smart_status": {"passed": pasa}, "power_on_time": {"hours": horas}, "temperature": {"current": 35},
            "ata_smart_attributes": {"table": [{"id": ids[k], "raw": {"value": v}} for k, v in at.items()]}}


def main():
    import titan_particiones as tp
    import titan_salud as ts
    tp.ESTADO = tempfile.mkdtemp(prefix="prueba-estado-")

    # lo que dice el disco
    i = ts.interpretar
    assert i(smart(cambiados=0))["estado"] == "bien"
    assert i(smart(cambiados=8, pendientes=0))["motivos"] == ["8 sectores ya cambiados por otros de reserva."]
    assert i(smart(pendientes=1))["estado"] == "riesgo"
    assert i(smart(pasa=False, cambiados=9))["estado"] == "fallando"
    assert i({"smartctl": {"exit_status": 2}})["estado"] == "sin_datos"
    nvme = {"smart_status": {"passed": True}, "nvme_smart_health_information_log":
            {"critical_warning": 0, "media_errors": 0, "percentage_used": 95}}
    assert i(nvme)["estado"] == "riesgo"

    motor = tp.Motor(pruebas=True)
    nunca = lambda: False  # noqa: E731
    lecturas = []
    ts.leer_salud = lambda ruta: lecturas.pop(0)
    bien = i(smart(cambiados=0, pendientes=0))

    # una zona que se cura al escribir y luego otra que no tiene arreglo
    for zonas, malo, despues, vale in (
            ([], 0, bien, "si"),
            ([[10 * MIB, 10 * MIB + 4096, "cura"]], ts.TROZO, bien, "si"),
            ([[10 * MIB, 10 * MIB + 4096, "cura"]], ts.TROZO, i(smart(cambiados=1, pendientes=0)), "ojo"),
            ([[10 * MIB, 10 * MIB + 4096, "cura"], [100 * MIB, 100 * MIB + 2 * ts.TROZO, "fija"]], 3 * ts.TROZO, bien, "no")):
        with Malo(zonas) as dev:
            subprocess.run(["sfdisk", "-q", dev], input="label: dos\nstart=2048\n", text=True, check=True)
            subprocess.run(["partx", "-u", dev])
            r = ts.superficie(motor, dev, nunca)
            assert (r["malo"], r["zonas"]) == (malo, len(zonas)), r
            assert r["partes"] == ([dev + "p1"] if zonas else []), r
            assert motor.disco(dev)["partes"], "buscar no puede cambiar nada"
            lecturas[:] = [bien, despues]
            r = ts.recuperar(motor, dev, motor.disco(dev)["huella"], nunca)
            assert r["vale"] == vale, r
            assert r["malo"] == (2 * ts.TROZO if vale == "no" else 0), r
            d = motor.disco(dev)
            assert not d["partes"] and not d["tabla"], d
            print("BIEN ", len(zonas), "zonas malas:", r["vale"], "-", r["por"])

    # lo que no se puede hacer
    def falla(fn, texto):
        try:
            fn()
        except (tp.Fallo, ts.Parado) as e:
            assert texto in str(e), e
        else:
            raise AssertionError(f"tenía que fallar: {texto}")
    with Malo([]) as dev:
        subprocess.run(["sfdisk", "-q", dev], input="label: gpt\nstart=2048\n", text=True, check=True)
        subprocess.run(["partx", "-u", dev])
        subprocess.run(["mkfs.ext4", "-q", dev + "p1"], check=True)
        m = os.path.join(tp.ESTADO, "m")
        os.mkdir(m)
        ts.PRUEBA = 32 * MIB
        r = ts.velocidad(motor, dev, nunca)
        assert r["lectura"] > 0 and r["respuesta"] > 0 and r["escritura"] is None, r
        subprocess.run(["mount", dev + "p1", m], check=True)
        r = ts.velocidad(motor, dev, nunca)
        assert r["escritura"] > 0 and os.listdir(m) == ["lost+found"], r
        falla(lambda: ts.velocidad(motor, dev, lambda: True), "")
        assert os.listdir(m) == ["lost+found"]
        print("BIEN  velocidad")
        h = motor.disco(dev)["huella"]
        falla(lambda: ts.recuperar(motor, dev, h, nunca), "en uso")
        subprocess.run(["umount", m], check=True)
        falla(lambda: ts.recuperar(motor, dev, "otra", nunca), "ha cambiado")
        antes = subprocess.run(["sha256sum", dev], capture_output=True).stdout
        lecturas[:] = [bien]
        fd = os.open(dev + "p1", os.O_RDONLY | os.O_EXCL)         # ocupada sin estar montada
        try:
            falla(lambda: ts.recuperar(motor, dev, h, nunca), "en uso")
        finally:
            os.close(fd)
        assert subprocess.run(["sha256sum", dev], capture_output=True).stdout == antes
        falla(lambda: ts.superficie(motor, dev, lambda: True), "")
    with Malo([[a * MIB, a * MIB + 4096, "fija"] for a in range(0, 200, 4)]) as dev:
        falla(lambda: ts.velocidad(motor, dev, nunca), "errores al leer")
    print("BIEN  rechazos y parar")
    shutil.rmtree(tp.ESTADO)
    print("TODO BIEN")


if __name__ == "__main__":
    if len(sys.argv) == 3:
        import ast
        disco_malo(sys.argv[1], ast.literal_eval(sys.argv[2]))
    else:
        main()
