#!/usr/bin/python3
"""Pruebas del motor del instalador SOLO sobre discos en archivos (loop). Ejecutar como root:
    sudo python3 tests/probar_instalador.py
Comprueba qué ofrece en cada disco y cómo deja las particiones. La copia del sistema y el arranque
se prueban con la ISO en una máquina virtual (tests/instalador-vm.md)."""
import os
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import probar_particiones as pp  # noqa: E402  (vigila que nada toque un disco ajeno)
import titan_instalador as ti  # noqa: E402

tp, MIB, GB = pp.tp, pp.MIB, ti.GB
ti.orden = pp.vigilada
ti.es_uefi = lambda: True
CUENTA = {"nombre": "Ángel Núñez", "usuario": "angel", "clave": "abc123", "equipo": "pc-de-angel", "teclado": "es",
          "zona": "Europe/Madrid", "idioma": "es_ES.UTF-8"}


class Solo(ti.Instalacion):
    """El motor sin copiar ni configurar: solo la parte del disco."""

    def __init__(self):
        super().__init__(pruebas=True, fuente="/")

    def disco_listo(self, dev, modo, **k):
        d = self.disco(dev)
        plan = {"junto": lambda: ti.junto(d, True),
                "manual": lambda: {**next(s for s in ti.zonas(d, True)["sitios"] if s["inicio"] == k["sitio"]),
                                   "clase": "manual"}, "todo": lambda: None}[modo]()
        return self._particiones(d, plan, k.get("tamano"))


def ver(dev):
    return next(d for d in tp.leer_discos(True) if d["ruta"] == dev)


def con_datos(dev, mib, fs="ext4", nombre="DATOS", inicio=None):
    d = ver(dev)
    ini = inicio or (max([p["inicio"] + p["tamano"] for p in d["partes"]] or [MIB]) + MIB - 1) // MIB * MIB
    pp.motor().aplicar([{"op": "crear", "disco": dev, "inicio": ini, "tamano": mib * MIB, "fs": fs, "nombre": nombre,
                         "ref": "n"}], {dev: d["huella"]})
    p = next(x for x in ver(dev)["partes"] if x["inicio"] == ini)
    if fs != "ntfs":
        with tp.Montada(p["ruta"], fs, "rw") as m, open(os.path.join(m, "foto.bin"), "wb") as fh:
            fh.write(b"titan" * 200000)
    return p


def intacto(ruta, fs="ext4"):
    tp.comprobar(ruta, fs)
    with tp.Montada(ruta, fs, "ro") as m, open(os.path.join(m, "foto.bin"), "rb") as fh:
        assert fh.read() == b"titan" * 200000


def vacio():
    dev = pp.disco(40000)
    con_datos(dev, 1000)
    j = ti.junto(ver(dev), True)
    assert j["clase"] == "hueco" and j["max"] > 38 * GB
    p = Solo().disco_listo(dev, "todo")
    assert [x["fs"] for x in ver(dev)["partes"]] == ["", "vfat", "ext4", "btrfs"] and "casa" not in p


def reducir(fs):
    dev = pp.disco(80000)
    p = con_datos(dev, 79990, fs)
    j = ti.junto(ver(dev), True)
    assert j["clase"] == "reducir" and j["min"] == ti.MINIMO_JUNTO, j
    for tam in (j["max"],):
        Solo().disco_listo(dev, "junto", tamano=tam)
    q = ver(dev)["partes"]
    assert [x["fs"] for x in q] == [fs, "vfat", "ext4", "btrfs"] and q[0]["inicio"] == p["inicio"]
    assert q[0]["tamano"] >= ti.RESPIRO and q[1]["inicio"] == q[0]["inicio"] + q[0]["tamano"]
    intacto(q[0]["ruta"], fs) if fs != "ntfs" else tp.comprobar(q[0]["ruta"], fs)


def manual():
    dev = pp.disco(60000)
    con_datos(dev, 25000, nombre="VIEJO")
    casa = con_datos(dev, 5000, nombre="CASA")
    z = ti.zonas(ver(dev), True)
    assert [bool(s["parte"]) for s in z["sitios"]] == [True, False] and casa["num"] in [c["parte"] for c in z["casas"]]
    s = Solo()
    s.disco_listo(dev, "manual", sitio=z["sitios"][0]["inicio"])
    intacto(next(x for x in ver(dev)["partes"] if x["inicio"] == casa["inicio"])["ruta"])
    p = s._casa(next(x for x in ver(dev)["partes"] if x["inicio"] == casa["inicio"]))
    assert p["uuid"] and p["opciones"] == "defaults"
    # si la de los archivos tiene otro sistema, se dice antes de borrar la elegida
    with tp.Montada(p["ruta"], "ext4", "rw") as m:
        os.mkdir(os.path.join(m, "etc"))
        open(os.path.join(m, "etc/fstab"), "w", encoding="utf-8").close()
    dev2 = ver(dev)
    try:
        Solo().instalar(dev, dev2["huella"], "manual", CUENTA, sitio=ti.zonas(dev2, True)["sitios"][-1]["inicio"],
                        casa=p["num"])
        raise AssertionError("se ha usado otro sistema como carpeta de archivos")
    except tp.Fallo as e:
        assert "otro sistema" in str(e) and ver(dev)["huella"] == dev2["huella"], e


def negativas():
    dev = pp.disco(30000)
    con_datos(dev, 28000)
    assert ti.junto(ver(dev), True)["motivo"] and ti.junto(ver(dev), False)["motivo"].startswith("Este equipo")
    m = pp.disco(30000)
    subprocess.run(["sfdisk", "-q", m], input="label: dos\n,,\n", text=True, check=True)
    subprocess.run(["partx", "-u", m], check=True)
    assert "BIOS" in ti.junto(ver(m), True)["motivo"] and not ti.zonas(ver(m), True)["sitios"]
    assert ti.motivo_disco({**ver(dev), "usos": ["/run/initramfs/live"]}) == "Es el USB de instalación."
    assert not ti.motivo_disco({**ver(dev), "usos": ["[SWAP]", "/run/media/x/y"]})
    antes = ver(dev)["huella"]
    for mal in ({"huella": "otra"}, {"modo": "junto", "tamano": 30 * GB}, {"modo": "manual", "sitio": 5}):
        try:
            Solo().instalar(**{"disco": dev, "huella": antes, "modo": "todo", "cuenta": CUENTA, **mal})
            raise AssertionError(mal)
        except tp.Fallo:
            assert ver(dev)["huella"] == antes
    for k, v in (("usuario", "root"), ("usuario", "a:b"), ("nombre", "a\nb"), ("clave", "123"), ("equipo", "-a"),
                 ("teclado", "x"), ("zona", "../../etc/passwd"), ("idioma", "es; rm"), ("directo", "x")):
        try:
            ti.revisar_cuenta({**CUENTA, k: v}, ["root"])
            raise AssertionError((k, v))
        except tp.Fallo:
            pass
    ti.revisar_cuenta(CUENTA, ["root"])


if __name__ == "__main__":
    fallos = 0
    try:
        for n, f in (("disco entero", vacio), ("junto a ext4", lambda: reducir("ext4")), ("junto a Btrfs", lambda: reducir("btrfs")),
                     ("junto a NTFS", lambda: reducir("ntfs")), ("elegir la partición", manual), ("lo que no se debe hacer", negativas)):
            try:
                f()
                print("bien ", n)
            except (Exception, SystemExit) as e:
                fallos += 1
                print("MAL  ", n, type(e).__name__, e)
                pp.traceback.print_exc()
    finally:
        for l in pp.LOOPS:
            subprocess.run(["losetup", "-d", l])
        pp.shutil.rmtree(pp.T, ignore_errors=True)
    sys.exit(bool(fallos))
