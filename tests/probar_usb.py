#!/usr/bin/python3
"""Pruebas de «USB de arranque» sin permisos y sin tocar ninguna unidad: el USB es un archivo temporal."""
import hashlib
import mmap
import os
import struct
import sys
import tempfile
import threading

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "desktop", "bin"))
import titan_usb as tu  # noqa: E402

M = tu.MIB


def iso(ruta, tam, particiones=False, udf=False, dice=None):
    d = bytearray(os.urandom(tam))
    d[:32768 + 64 * 2048] = bytes(32768 + 64 * 2048)
    d[32768:32774] = b"\1CD001"
    d[32768 + 40:32768 + 72] = b"PRUEBA".ljust(32)
    struct.pack_into("<I", d, 32768 + 80, (dice or tam) // 2048)
    if udf:
        d[32768 + 3 * 2048:32768 + 3 * 2048 + 6] = b"\0NSR02"
    if particiones:
        d[446 + 4], d[510:512] = 0x17, b"\x55\xaa"
    with open(ruta, "wb") as fh:
        fh.write(d)
    return ruta


def reconocer(dirt):
    casos = [("hibrida", dict(particiones=True), "directa", ""), ("windows", dict(udf=True), "windows", ""),
             ("cd", {}, "", "solo para CD"), ("cortada", dict(particiones=True, dice=9 * M), "", "incompleto")]
    for nombre, k, clase, problema in casos:
        im = tu.leer_imagen(iso(os.path.join(dirt, nombre + ".iso"), 2 * M, **k))
        assert im["clase"] == clase and problema in im["problema"] and bool(problema) == bool(im["problema"]), (nombre, im)
    p = os.path.join(dirt, "foto.iso")
    open(p, "wb").write(b"hola")
    assert "No parece" in tu.leer_imagen(p)["problema"]
    assert tu.leer_imagen(os.path.join(dirt, "no-existe"))["problema"]
    assert tu.leer_imagen(dirt)["problema"]


def copiar(dirt):
    """Tamaños que no son múltiplos de nada, cola GPT vieja, byte estropeado y cancelación."""
    for tam in (9 * M + 2048, 4 * M, 3 * M + 512):
        orig = iso(os.path.join(dirt, "a.iso"), tam, particiones=True)
        datos, usb, cap = open(orig, "rb").read(), os.path.join(dirt, "usb.img"), 20 * M
        open(usb, "wb").write(b"\xff" * cap)
        avisos, cancelar = [], threading.Event()
        m = tu.Motor(lambda *a: avisos.append(a), cancelar)
        fd = os.open(usb, os.O_RDWR)
        with open(orig, "rb", buffering=0) as fh, mmap.mmap(-1, tu.BLOQUE) as buf:
            suma = m._escribir(fh, fd, buf, tam, cap)
            assert suma == hashlib.sha256(datos).digest()
            m._comprobar(fd, buf, tam, suma)
            os.lseek(fd, 0, os.SEEK_SET)
            fin = open(usb, "rb").read()
            assert fin[:tam] == datos and fin[-M:] == bytes(M), tam
            assert avisos[-1] == ("comprobar", tam, tam)
            os.pwrite(fd, bytes([fin[tam - 7] ^ 1]), tam - 7)
            try:
                m._comprobar(fd, buf, tam, suma)
                raise AssertionError("no ha visto el byte cambiado")
            except tu.Fallo:
                pass
            m.aviso = lambda *_: cancelar.set()
            fh.seek(0)
            try:
                m._escribir(fh, fd, buf, tam, cap)
                assert tam <= tu.BLOQUE
            except tu.Cancelado:
                assert open(usb, "rb").read(M) == bytes(M), "a medias tiene que quedar sin cabecera"
        os.close(fd)


def en_uso():
    """El disco de la raíz nunca puede salir, y uno sin montar o montado como USB sí."""
    assert tu.en_uso_por_el_sistema("/dev/zz", {"/dev/zz": ["/"]})
    assert tu.en_uso_por_el_sistema("/dev/zz", {"/dev/zz": ["/run/media/ana/X", "/run/initramfs/live"]})
    assert tu.en_uso_por_el_sistema("/dev/zz", {"/dev/zz": ["[SWAP]"]})
    assert not tu.en_uso_por_el_sistema("/dev/zz", {"/dev/zz": ["/run/media/ana/X"]})
    assert not tu.en_uso_por_el_sistema("/dev/zz", {})


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        reconocer(t)
        copiar(t)
    en_uso()
    print("Todo bien")
