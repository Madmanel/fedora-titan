#!/usr/bin/python3
"""Pruebas del motor de particiones SOLO sobre discos en archivos (loop). Ejecutar como root:
    sudo python3 tests/probar_particiones.py
Crea archivos temporales, los conecta como discos y los borra al acabar. El motor se envuelve para
que se niegue a usar cualquier ruta que no sea uno de esos discos."""
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import traceback

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "desktop", "bin"))
import oliba_particiones as tp  # noqa: E402

T = tempfile.mkdtemp(prefix="prueba-particiones-")
tp.ESTADO = os.path.join(T, "estado")
MIB = tp.MIB
LOOPS = []
_orden = tp.orden


def vigilada(args, *a, **k):
    for x in args:
        m = re.match(r"/dev/\w+", str(x))
        if m and not any(re.fullmatch(re.escape(b) + r"(p\d+)?", str(x)) for b in LOOPS):
            raise SystemExit(f"PRUEBA DETENIDA: orden sobre un disco ajeno: {args}")
    return _orden(args, *a, **k)


tp.orden = vigilada


def sh(*a):
    return subprocess.run(a, check=True, capture_output=True, text=True).stdout.strip()


def disco(mib, sector=512):
    f = os.path.join(T, f"disco{len(LOOPS)}.img")
    with open(f, "wb") as fh:
        fh.truncate(mib * MIB)
    dev = sh("losetup", "-f", "--show", "-P", "-b", str(sector), f)
    LOOPS.append(dev)
    motor().aplicar([{"op": "tabla", "disco": dev}], {dev: huella_ventana(dev)})
    return dev


def motor(avisos=None):
    return tp.Motor((lambda **k: avisos.append(k)) if avisos is not None else (lambda **k: None), pruebas=True)


def ver(dev):
    return next(d for d in tp.leer_discos(True) if d["ruta"] == dev)


def como_udev(args, *a, **k):
    """lsblk sin permisos saca los datos de la tabla de udev, y udev de blkid. Aquí puede no haber udev."""
    r = _orden(args, *a, **k)
    if args[0] == "lsblk":
        datos = json.loads(r.stdout)
        for d in datos["blockdevices"]:
            if d["path"] in LOOPS:
                b = subprocess.run(["blkid", "-p", "-o", "export", d["path"]], capture_output=True, text=True).stdout
                b = dict(x.split("=", 1) for x in b.splitlines() if "=" in x)
                d["pttype"], d["ptuuid"] = b.get("PTTYPE"), b.get("PTUUID")
        r.stdout = json.dumps(datos)
    return r


def huella_ventana(dev):
    """La huella tal como la calcula la ventana, que lee los discos sin permisos de administrador."""
    antes, os.geteuid, tp.orden = (os.geteuid, tp.orden), lambda: 1000, como_udev
    try:
        return ver(dev)["huella"]
    finally:
        os.geteuid, tp.orden = antes


def hacer(dev, *ops, avisos=None):
    ops = [dict(o, disco=o.get("disco", dev)) for o in ops]
    h = {x: huella_ventana(x) for x in {o["disco"] for o in ops} | {o["origen_disco"] for o in ops if "origen_disco" in o}}
    motor(avisos).aplicar(ops, h)


def parte(dev, n):
    return next(p for p in ver(dev)["partes"] if p["num"] == n)


def montar(ruta, fs):
    m = os.path.join(T, "m")
    os.makedirs(m, exist_ok=True)
    if fs == "ntfs":
        sh("ntfs-3g", ruta, m)
    else:
        sh("mount", ruta, m)
    return m


def llenar(ruta, fs, mib, semilla=1):
    """Archivos aleatorios repartidos; borra algunos para dejar huecos."""
    r = random.Random(semilla)
    if fs == "swap":
        return
    if fs == "exfat":           # sin exFAT en el núcleo de pruebas: se compara la partición entera
        with open(ruta, "r+b") as fh:
            fh.seek(100 * MIB)
            fh.write(r.randbytes(mib * MIB))
        return
    if fs == "vfat":
        for i in range(mib):
            f = os.path.join(T, "x")
            open(f, "wb").write(r.randbytes(MIB))
            sh("mcopy", "-i", ruta, f, f"::a{i}")
        return
    m = montar(ruta, fs)
    for i in range(mib):
        os.makedirs(f"{m}/d{i % 7}", exist_ok=True)
        open(f"{m}/d{i % 7}/a{i}", "wb").write(r.randbytes(MIB + r.randrange(5000)))
    for i in range(0, mib, 4):
        os.unlink(f"{m}/d{i % 7}/a{i}")
    sh("umount", m)


def suma(ruta, fs):
    h = hashlib.sha256()
    if fs == "vfat":
        for n in sorted(sh("mdir", "-b", "-i", ruta).split()):
            h.update(n.encode() + subprocess.run(["mtype", "-i", ruta, n], check=True, capture_output=True).stdout)
        return h.hexdigest()
    if fs == "swap":
        return ""
    if fs == "exfat":
        with open(ruta, "rb") as fh:
            fh.seek(MIB)
            for _ in range(390):
                h.update(fh.read(MIB))
        return h.hexdigest()
    m = montar(ruta, fs)
    n = 0
    for c, ds, fs_ in os.walk(m):
        ds.sort()
        for f in sorted(fs_):
            h.update(os.path.relpath(os.path.join(c, f), m).encode() + open(os.path.join(c, f), "rb").read())
            n += 1
    sh("umount", m)
    assert n > 5, "no hay archivos que comparar"
    return h.hexdigest()


def falla(fn, texto):
    try:
        fn()
    except tp.Fallo as e:
        assert texto in str(e), f"otro error: {e}"
        return
    raise AssertionError(f"tenía que fallar: {texto}")


# ------------------------------------------------------------------ pruebas

def crear_todos():
    for sector in (512, 4096):
        dev = disco(3200, sector)
        pos, ops = MIB, []
        for i, fs in enumerate(tp.SISTEMAS):
            ops.append({"op": "crear", "fs": fs, "nombre": fs.upper(), "inicio": pos, "tamano": 400 * MIB, "ref": f"n{i}"})
            pos += 400 * MIB
        hacer(dev, *ops)
        ps = ver(dev)["partes"]
        assert [p["fs"] for p in ps] == list(tp.SISTEMAS), ps
        assert [p["nombre"] for p in ps] == [f.upper() for f in tp.SISTEMAS], ps
        hacer(dev, {"op": "borrar", "parte": 3}, {"op": "formatear", "parte": 1, "fs": "xfs", "nombre": "otro"},
              {"op": "etiqueta", "parte": 2, "nombre": "renombrada"}, {"op": "comprobar", "parte": 1})
        assert parte(dev, 1)["fs"] == "xfs" and parte(dev, 2)["nombre"] == "renombrada"
        assert len(ver(dev)["partes"]) == 6


def tamanos(fs):
    """Mover solapando en los dos sentidos, ampliar, reducir y combinaciones, con datos dentro."""
    def prueba():
        dev = disco(2600)
        t0 = 500 if fs != "xfs" else 600
        hacer(dev, {"op": "crear", "fs": fs, "nombre": "DATOS", "inicio": 400 * MIB, "tamano": t0 * MIB, "ref": "n"})
        p = parte(dev, 1)
        llenar(p["ruta"], fs, 60)
        antes = suma(p["ruta"], fs)
        uuid = tp._sonda(p["ruta"]).get("UUID")
        pasos = [("mover adelante", 437, t0), ("mover atrás", 3, t0), ("mover sin solape", 1500, t0),
                 ("mover un MiB", 1501, t0), ("mover un MiB atrás", 1500, t0)]
        if fs in tp.AMPLIA:
            pasos += [("ampliar", 1500, 900), ("mover y ampliar", 1200, 1300)]
        if fs in tp.REDUCE:
            pasos += [("reducir", 1200, 700), ("mover y reducir", 1300, 400), ("reducir y atrás", 1000, 350)]
        for nombre, ini, tam in pasos:
            avisos = []
            hacer(dev, {"op": "colocar", "parte": 1, "inicio": ini * MIB, "tamano": tam * MIB}, avisos=avisos)
            p = parte(dev, 1)
            assert (p["inicio"], p["tamano"]) == (ini * MIB, tam * MIB), (nombre, p)
            assert suma(p["ruta"], fs) == antes, f"{nombre}: los datos han cambiado"
            i = tp._sonda(p["ruta"])
            assert (i.get("UUID"), i.get("LABEL")) == (uuid, "DATOS"), (nombre, i)
            t = tp.tam_fs(p["ruta"], fs)
            assert t is None or p["tamano"] - 8 * MIB <= t <= p["tamano"], (nombre, t, p["tamano"])
            assert tp.movimiento_pendiente() is None
        if fs == "ntfs":
            with open(p["ruta"], "rb") as fh:
                assert int.from_bytes(fh.read(32)[28:32], "little") == p["inicio"] // 512
    return prueba


def copiar(fs):
    def prueba():
        a, b = disco(900), disco(900)
        hacer(a, {"op": "crear", "fs": fs, "nombre": "ORIG", "inicio": MIB, "tamano": 400 * MIB, "ref": "n"})
        o = parte(a, 1)["ruta"]
        llenar(o, fs, 40)
        antes = suma(o, fs)
        for destino, ini in ((b, 10), (a, 450)):
            hacer(destino, {"op": "copiar", "origen_disco": a, "origen": 1, "inicio": ini * MIB,
                            "tamano": 400 * MIB, "ref": "c"})
            q = next(p for p in ver(destino)["partes"] if p["inicio"] == ini * MIB)["ruta"]
            u, v = tp._sonda(o).get("UUID"), tp._sonda(q).get("UUID")
            assert u and v and u != v, "la copia comparte identificador"
            assert suma(q, fs) == antes and suma(o, fs) == antes, "los datos han cambiado"
    return prueba


def cortes():
    """Corta el movimiento a mitad de una tanda, destroza lo que aún no estaba asegurado y reanuda."""
    r = random.Random(7)
    real = tp.copiar_bloques
    for salto in (1, 5, 37, -1, -5, -37, 900):
        dev = disco(1700)
        hacer(dev, {"op": "crear", "fs": "ext4", "nombre": "X", "inicio": 60 * MIB, "tamano": 300 * MIB, "ref": "n"})
        llenar(parte(dev, 1)["ruta"], "ext4", 150)
        antes = suma(parte(dev, 1)["ruta"], "ext4")
        ops = {"op": "colocar", "parte": 1, "inicio": (60 + salto) * MIB, "tamano": 300 * MIB}

        def corta(origen, desde, destino, hasta, n, avance, hecho=0, asegurar=None):
            limite = hecho + r.randrange(MIB, n // 3)
            tanda = min(tp.TANDA, abs(hasta - desde))

            def mira(h):
                if h >= limite:
                    # corte ANTES de anotar esta tanda: queda escrita en el disco, pero no en el diario;
                    # y además la siguiente quedó escrita con basura
                    ini = n - h - tanda if hasta > desde else h
                    if ini >= 0 and h + tanda <= n:
                        with open(destino, "r+b") as fh:
                            fh.seek(hasta + (n - j_hecho[0] - tanda if hasta > desde else j_hecho[0]))
                            fh.write(r.randbytes(tanda))
                    raise KeyboardInterrupt
                j_hecho[0] = h
                asegurar(h)
            j_hecho = [hecho]
            real(origen, desde, destino, hasta, n, avance, hecho, mira)
        tp.copiar_bloques = corta
        cortado = 0
        try:
            hacer(dev, ops)
        except KeyboardInterrupt:
            cortado += 1
        for _ in range(2):
            try:
                motor().reanudar()
            except KeyboardInterrupt:
                cortado += 1
        tp.copiar_bloques = real
        assert cortado >= 2 and tp.movimiento_pendiente()
        falla(lambda: hacer(dev, ops), "quedó a medias")
        motor().reanudar()
        assert tp.movimiento_pendiente() is None
        p = parte(dev, 1)
        assert p["inicio"] == (60 + salto) * MIB and suma(p["ruta"], "ext4") == antes, f"salto {salto}"
        sh("e2fsck", "-f", "-n", p["ruta"])


def vecinas():
    """Con otra partición del mismo disco montada y escribiéndose, se cambia la de al lado."""
    dev = disco(1500)
    hacer(dev, {"op": "crear", "fs": "ext4", "nombre": "viva", "inicio": MIB, "tamano": 300 * MIB, "ref": "a"},
          {"op": "crear", "fs": "btrfs", "nombre": "otra", "inicio": 400 * MIB, "tamano": 400 * MIB, "ref": "b"})
    llenar(parte(dev, 2)["ruta"], "btrfs", 50)
    antes = suma(parte(dev, 2)["ruta"], "btrfs")
    m = os.path.join(T, "viva")
    os.makedirs(m)
    sh("mount", parte(dev, 1)["ruta"], m)
    datos = os.urandom(20 * MIB)
    open(m + "/x", "wb").write(datos)
    for op in ({"op": "borrar"}, {"op": "formatear", "fs": "ext4", "nombre": ""}, {"op": "etiqueta", "nombre": "z"},
               {"op": "colocar", "inicio": 2 * MIB, "tamano": 300 * MIB}, {"op": "tabla"}, {"op": "comprobar"}):
        falla(lambda: hacer(dev, dict(op, parte=1)), "en uso")
    hacer(dev, {"op": "colocar", "parte": 2, "inicio": 301 * MIB, "tamano": 1000 * MIB},
          {"op": "crear", "fs": "vfat", "nombre": "usb", "inicio": 1301 * MIB, "tamano": 100 * MIB, "ref": "c"},
          {"op": "etiqueta", "parte": "c", "nombre": "cambio"})
    assert parte(dev, 3)["nombre"] == "CAMBIO"
    assert open(m + "/x", "rb").read() == datos
    sh("umount", m)
    sh("e2fsck", "-f", "-n", parte(dev, 1)["ruta"])
    assert suma(parte(dev, 2)["ruta"], "btrfs") == antes


def huecos_en_la_lista():
    """Borrar una de en medio deja un hueco en los números; el núcleo tiene que seguir viendo las últimas."""
    dev = disco(400)
    for i in range(7):
        hacer(dev, {"op": "crear", "disco": dev, "inicio": MIB + i * 50 * MIB, "tamano": 50 * MIB, "fs": "ext4",
                    "nombre": f"P{i + 1}", "ref": "n"})
    hacer(dev, {"op": "borrar", "disco": dev, "parte": 3})
    assert [p["num"] for p in ver(dev)["partes"]] == [1, 2, 4, 5, 6, 7]
    # udev también relee la tabla cuando alguien la escribe, y a veces el núcleo se queda sin la última
    sh("partx", "-d", "--nr", "7", dev)
    motor().releer(dev)
    assert [p["num"] for p in ver(dev)["partes"]] == [1, 2, 4, 5, 6, 7]


def rechazos():
    dev = disco(1200)
    hacer(dev, {"op": "crear", "fs": "ext4", "nombre": "a", "inicio": MIB, "tamano": 400 * MIB, "ref": "a"},
          {"op": "crear", "fs": "xfs", "nombre": "b", "inicio": 500 * MIB, "tamano": 400 * MIB, "ref": "b"})
    llenar(parte(dev, 1)["ruta"], "ext4", 200)
    f0 = sh("sfdisk", "-d", dev)
    c = {"op": "colocar", "parte": 1}
    falla(lambda: hacer(dev, dict(c, inicio=200 * MIB, tamano=400 * MIB)), "solapar")
    falla(lambda: hacer(dev, dict(c, inicio=MIB, tamano=600 * MIB)), "no cabe")
    falla(lambda: hacer(dev, dict(c, inicio=900 * MIB, tamano=400 * MIB)), "no cabe")
    falla(lambda: hacer(dev, dict(c, inicio=MIB, tamano=60 * MIB)), "el mínimo es")
    falla(lambda: hacer(dev, dict(c, inicio=MIB + 512, tamano=400 * MIB)), "no son válidos")
    falla(lambda: hacer(dev, {"op": "colocar", "parte": 2, "inicio": 500 * MIB, "tamano": 350 * MIB}), "no admite")
    falla(lambda: hacer(dev, {"op": "crear", "fs": "ext4", "nombre": "x" * 40, "inicio": 1000 * MIB,
                              "tamano": 50 * MIB, "ref": "z"}), "no vale")
    falla(lambda: hacer(dev, {"op": "formatear", "parte": 9, "fs": "ext4", "nombre": ""}), "No se encuentra")
    falla(lambda: motor().aplicar([{"op": "borrar", "disco": dev, "parte": 1}], {dev: "vieja"}), "ha cambiado")
    falla(lambda: tp.Motor().aplicar([{"op": "borrar", "disco": dev, "parte": 1}], {}), "No se encuentra el disco")
    assert sh("sfdisk", "-d", dev) == f0, "un rechazo ha tocado la tabla"
    # un fallo a mitad detiene la lista
    falla(lambda: hacer(dev, {"op": "etiqueta", "parte": 1, "nombre": "uno"},
                        {"op": "borrar", "parte": 7}, {"op": "borrar", "parte": 2}), "No se encuentra")
    assert parte(dev, 1)["nombre"] == "uno" and len(ver(dev)["partes"]) == 2


def mbr():
    dev = disco(900)
    sh("wipefs", "-a", dev)
    subprocess.run(["sfdisk", "-q", dev], input="label: dos\n", text=True, check=True, capture_output=True)
    for i in range(4):
        hacer(dev, {"op": "crear", "fs": "ext4", "nombre": f"p{i}", "inicio": (1 + 150 * i) * MIB, "tamano": 100 * MIB, "ref": "x"})
    falla(lambda: hacer(dev, {"op": "crear", "fs": "ext4", "nombre": "", "inicio": 700 * MIB, "tamano": 100 * MIB, "ref": "x"}), "cuatro")
    hacer(dev, {"op": "borrar", "parte": 2}, {"op": "colocar", "parte": 3, "inicio": 110 * MIB, "tamano": 300 * MIB})
    subprocess.run(["sfdisk", "-q", "--no-reread", "--no-tell-kernel", "--append", dev], input="start=1433600,type=5\n", text=True, check=True, capture_output=True)
    sh("partx", "-u", dev)
    falla(lambda: hacer(dev, {"op": "borrar", "parte": 1}), "extendidas")


def main():
    if os.geteuid() != 0:
        sys.exit("Hay que ejecutarlo como root (usa discos en archivos, no los del equipo).")
    pruebas = [("crear, borrar, formatear, renombrar", crear_todos)]
    pruebas += [(f"redimensionar y mover {f}", tamanos(f)) for f in ("ext4", "btrfs", "xfs", "ntfs", "vfat", "swap", "exfat")]
    pruebas += [(f"copiar {f}", copiar(f)) for f in ("ext4", "btrfs", "xfs", "ntfs", "vfat", "exfat", "swap")]
    pruebas += [("cortes de luz al mover", cortes), ("vecina montada", vecinas), ("huecos en la lista", huecos_en_la_lista), ("rechazos", rechazos), ("MBR", mbr)]
    filtro = sys.argv[1] if len(sys.argv) > 1 else ""
    mal = 0
    try:
        for nombre, fn in pruebas:
            if filtro not in nombre:
                continue
            try:
                fn()
                print("BIEN ", nombre, flush=True)
            except (Exception, KeyboardInterrupt):
                mal += 1
                print("MAL  ", nombre, flush=True)
                traceback.print_exc()
            subprocess.run(["umount", os.path.join(T, "m")], capture_output=True)
            for dev in LOOPS:
                subprocess.run(["losetup", "-d", dev], capture_output=True)
            LOOPS.clear()
            shutil.rmtree(tp.ESTADO, ignore_errors=True)
            for f in os.listdir(T):
                if f.endswith(".img"):
                    os.unlink(os.path.join(T, f))
    finally:
        shutil.rmtree(T, ignore_errors=True)
    print("TODO BIEN" if not mal else f"{mal} pruebas mal")
    sys.exit(bool(mal))


if __name__ == "__main__":
    main()
