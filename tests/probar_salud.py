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
    import oliba_particiones as tp
    import oliba_salud as ts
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

    # lo que permite cada conexión, con un /sys inventado
    def sys_de(dev, **archivos):
        raiz = tempfile.mkdtemp(dir=tp.ESTADO)
        os.makedirs(f"{raiz}/devices/puerto/disco/{dev}")
        os.makedirs(f"{raiz}/class/block")
        os.symlink(f"{raiz}/devices/puerto/disco/{dev}", f"{raiz}/class/block/{dev}")
        for k, v in archivos.items():
            with open(f"{raiz}/devices/puerto/{k}", "w", encoding="ascii") as fh:
                fh.write(v + "\n")
        return raiz

    def sata(ahora, tope):
        return {"interface_speed": {k: {"units_per_second": v, "bits_per_unit": 100000000}
                                    for k, v in (("current", ahora), ("max", tope)) if v}}
    c = ts.conexion("sda", sata(30, 60), sys_de("sda"))
    assert (c["nombre"], c["limite"]) == ("SATA a 3 Gb/s", 300e6) and "SATA a 6 Gb/s" in c["aviso"], c
    c = ts.conexion("sda", sata(60, 60), sys_de("sda", idVendor="1", speed="480", version=" 2.10"))
    assert (c["nombre"], c["limite"]) == ("USB 2.0", 60e6) and "puerto USB 3" in c["aviso"], c
    c = ts.conexion("sda", {}, sys_de("sda", idVendor="1", speed="480", version=" 2.00"))
    assert "propio disco" in c["aviso"], c
    c = ts.conexion("sda", sata(30, 30), sys_de("sda", idVendor="1", speed="5000"))
    assert (c["nombre"], c["limite"], c["aviso"]) == ("SATA a 3 Gb/s", 300e6, ""), c
    c = ts.conexion("nvme0n1", {}, sys_de("nvme0n1", current_link_speed="8.0 GT/s PCIe", current_link_width="4",
                                          max_link_speed="16.0 GT/s PCIe", max_link_width="4"))
    assert (c["nombre"], c["limite"]) == ("PCIe 3.0 x4", 3940e6) and "PCIe 4.0 x4" in c["aviso"], c
    raiz = sys_de("otro", current_link_speed="8.0 GT/s PCIe", current_link_width="4")
    sub = raiz + "/devices/virtual/nvme-subsystem/nvme-subsys0"
    os.makedirs(sub + "/nvme0n1")
    os.makedirs(sub + "/nvme0")
    os.symlink(raiz + "/devices/puerto", sub + "/nvme0/device")
    os.symlink(sub + "/nvme0n1", raiz + "/class/block/nvme0n1")
    assert ts.conexion("nvme0n1", {}, raiz)["limite"] == 3940e6
    assert ts.conexion("sda", {}, sys_de("sda")) is None

    assert ts.mecanico(7200, 1, 0.012) and ts.mecanico(None, 1, 0.012)
    assert not ts.mecanico(None, 1, 0.001) and not ts.mecanico(0, 1, 0.012) and not ts.mecanico(None, 0, 0.012)

    # lo que queda al recuperar cuenta también el paso 2: a un cuarto del primero en 100 s, 300 + 400
    for fase, seg in (("escribir", 700), ("comprobar", 300), ("leer", 300)):
        dicho = []
        r = ts.Recorrido("/dev/null", 512, lambda **m: dicho.append(m), lambda: False)
        r._decir(fase, 25, 100, [], time.monotonic() - 100, True)
        assert abs(dicho[0]["queda"] - seg) < 2, (fase, dicho)

    # una caja USB que se cuelga pasa al modo de siempre sin perder lo que ya hubiera puesto
    raiz = sys_de("sda", idVendor="0bda", idProduct="9201")
    assert ts.usb_uas("sda", raiz) == ""
    os.makedirs(raiz + "/drivers/uas")
    os.symlink(raiz + "/drivers/uas", raiz + "/devices/puerto/disco/driver")
    assert ts.usb_uas("sda", raiz) == "0bda:9201"
    q = os.path.join(tp.ESTADO, "quirks")
    for antes, luego in (("\n", "0bda:9201:u"), ("1:2:u\n", "1:2:u,0bda:9201:u"), ("0bda:9201:u\n", "0bda:9201:u\n")):
        with open(q, "w", encoding="ascii") as fh:
            fh.write(antes)
        assert ts.sin_uas("0bda:9201", q)
        with open(q, encoding="ascii") as fh:
            assert fh.read() == luego
    assert not ts.sin_uas("0bda:9201", "/no/existe/quirks")

    # el aviso de desconexión tiene que llegar entero, con el bloque a medio escribir
    def sin_disco(x, p):
        raise OSError(errno.ENODEV, "sin disco")
    try:
        with ts.Recorrido(q, 512, None, None) as r:
            r._uno(sin_disco, 0, MIB)
    except ts.Desconectado:
        pass
    else:
        raise AssertionError("no se ha notado la desconexión")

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

    # pararla o que se desconecte, y seguir donde se quedó aunque cambie de nombre
    ts.identidad, ts.ANOTAR, ts.REPASO = lambda d: "prueba", 0, 8 * MIB
    pasar, uno = ts.Recorrido.pasar, ts.Recorrido._uno
    for zonas, fase, corte, vale in (([], "escribir", "parar", "si"), ([], "comprobar", "parar", "si"),
                                     ([], "escribir", "cable", "ojo"), ([], "comprobar", "cable", "ojo"),
                                     ([[20 * MIB, 20 * MIB + 4096, "fija"]], "escribir", "parar", "no"),
                                     ([[20 * MIB, 20 * MIB + 4096, "fija"]], "comprobar", "cable", "no")):
        with Malo(zonas) as dev:
            subprocess.run(["sfdisk", "-q", dev], input="label: gpt\nstart=2048\n", text=True, check=True)
            subprocess.run(["partx", "-u", dev])
            lecturas[:] = [bien, bien]
            ahora, sitios = [""], []

            def pasar_(self, tamano, f, **k):
                ahora[0] = f
                return pasar(self, tamano, f, **k)

            def uno_(self, fn, pos, n):
                sitios.append((ahora[0], pos))
                if corte == "cable" and ahora[0] == fase and pos >= 100 * MIB:
                    raise ts.Desconectado("se ha desconectado")
                return uno(self, fn, pos, n)
            ts.Recorrido.pasar, ts.Recorrido._uno = pasar_, uno_
            try:
                ts.recuperar(motor, dev, motor.disco(dev)["huella"],
                             lambda: corte == "parar" and ahora[0] == fase and sitios[-1:] == [(fase, 100 * MIB)])
            except (ts.Parado, ts.Desconectado) as e:
                assert corte == "parar" or "seguir donde se quedó" in str(e), e
            else:
                raise AssertionError("no se ha cortado")
            finally:
                ts.Recorrido._uno = uno
            for p in motor.disco(dev)["partes"]:       # al volver a conectarlo, el núcleo ya no las ve
                subprocess.run(["partx", "-d", "--nr", str(p["num"]), dev])
            m = ts.resumen(ts.a_medias(motor.disco(dev)))
            assert m["paso"] == (1 if fase == "escribir" else 2) and 48 <= m["avance"] <= 52, m
            corte, sitios[:] = "", []
            ts.Recorrido._uno = uno_
            r = ts.recuperar(motor, dev, motor.disco(dev)["huella"], nunca, seguir=True)
            ts.Recorrido.pasar, ts.Recorrido._uno = pasar, uno
            assert sitios[0][0] == fase and 88 * MIB <= sitios[0][1] <= 96 * MIB, sitios[0]
            assert r["vale"] == vale and r["malo"] == (ts.TROZO if zonas else 0), r
            assert ts.a_medias(motor.disco(dev)) is None and not motor.disco(dev)["tabla"]
            with open(dev, "rb") as fh:
                assert zonas or not any(fh.read()), "tiene que haber quedado todo a cero"
            print("BIEN  seguir:", fase, vale)
    with Malo([]) as dev:                                 # si después se ha usado para otra cosa, no se toca
        ts._guardar("prueba", {"fase": "escribir", "pos": 100 * MIB, "tamano": 200 * MIB, "cortes": 0, "malas": []})
        assert ts.a_medias(motor.disco(dev))
        subprocess.run(["mkfs.ext4", "-q", dev], check=True)
        assert ts.a_medias(motor.disco(dev)) is None
        try:
            ts.recuperar(motor, dev, motor.disco(dev)["huella"], nunca, seguir=True)
        except tp.Fallo as e:
            assert "empezar de cero" in str(e), e
        else:
            raise AssertionError("no podía seguir")
    os.unlink(ts._apunte("prueba"))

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
