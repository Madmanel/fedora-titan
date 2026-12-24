"""Prueba el motor sin encender nada, en un libvirt aislado. Uso: probar_motor.py CARPETA_VACÍA"""
import os, subprocess, sys, uuid
P = os.path.abspath(sys.argv[1]); os.makedirs(P + "/r", mode=0o700, exist_ok=True)
os.environ.update(HOME=P, XDG_RUNTIME_DIR=P + "/r", XDG_CONFIG_HOME=P + "/c", XDG_DATA_HOME=P + "/d", XDG_CACHE_HOME=P + "/k", QT_QPA_PLATFORM="offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import maquinas_motor as M
from PySide6.QtCore import QCoreApplication, QTimer
app = QCoreApplication([]); mo = M.Motor()
def espera(que, *a):
    r = []; que(*a, lambda *x: (r.append(x), app.quit())); QTimer.singleShot(20000, app.quit); app.exec(); assert r, "no contesta"; return r[0]
assert espera(mo.conectar) == ("",)
def crea(nombre, efi, tresd, **d):
    d = dict(dict(os="http://fedoraproject.org/fedora/43", corto="", familia="linux", virtio=True), **d)
    p = M.nuevo_disco(nombre); subprocess.run(M.orden_crear_disco(p, 20), check=True)
    return mo.crear(M.xml_maquina(nombre, uuid.uuid4(), d, 2048, 2, p, "", efi, tresd))
a = crea("Ñandú & <hijos> 'x'", False, False)
assert (a.nombre, a.ram, a.cpus, a.efi, a.tresd, a.red, a.iso, a.estado) == ("Ñandú & <hijos> 'x'", 2048, 2, False, False, True, "", "Apagada")
assert a.os.endswith("/43") and a.disco_propio
a.cambiar(nombre="Otra", ram=3072, cpus=4, tresd=True, red=False)
assert (a.nombre, a.ram, a.cpus, a.tresd, a.red) == ("Otra", 3072, 4, True, False)
a.cambiar(tresd=False, red=True); assert (a.tresd, a.red) == (False, True)
iso = P + "/un disco.iso"; open(iso, "wb").write(b"\0" * 4096)
a.poner_iso(iso); assert a.iso == iso
a.poner_iso(""); assert a.iso == ""
assert espera(a.crear_instantanea, "Antes de <tocar>") == ("",)
l = espera(a.instantaneas)[0]; assert [x[1] for x in l] == ["Antes de <tocar>"], l
assert espera(a.volver_a, l[0][0]) == ("",)
assert espera(a.borrar_instantanea, l[0][0]) == ("",)
assert espera(a.instantaneas)[0] == []
w = crea("Windows", False, False, corto="win11", familia="winnt", virtio=False, os="http://microsoft.com/win/11"); assert w.efi
assert mo.nombre_libre("Windows") == "Windows 2"
u = crea("Uefi", True, True); assert u.efi and u.tresd
for m in (a, w, u): m.eliminar()
QTimer.singleShot(500, app.quit); app.exec(); assert not mo.maquinas and not os.listdir(M.DATOS)
assert M.mirar(iso, M._base())["error"]
print("motor: bien")
