"""El servicio de cuentas sobrevive a un cierre de sesión y el depósito de claves no: hay que darse cuenta y reiniciarlo."""
import os, subprocess, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../desktop/bin"))
import titan_cuentas as T, titan_mail_motor as M


def alta(correo, clave):
    T.alta_imap("Marta", correo, "127.0.0.1:1143", correo, clave, "127.0.0.1:1025", correo, clave,
                imap_seguridad="ninguna", smtp_seguridad="ninguna")


def llavero_nuevo():
    os.kill(T._proceso("org.freedesktop.secrets")[0], 15)
    time.sleep(0.5)
    subprocess.run("echo -n prueba | gnome-keyring-daemon --unlock --components=secrets >/dev/null", shell=True, check=True)
    time.sleep(0.5)


def leer():
    time.sleep(1)   # el servicio tarda un momento en ofrecer el correo de una cuenta nueva
    return {c.correo: c.listar("recibidos")[1] for c in M.cuentas()}


for c in T.listar():
    T.quitar(c["path"])
alta("marta@ejemplo.es", "prueba1")
assert not T.renovar_servicio(), "no había motivo para reiniciarlo"
assert leer()["marta@ejemplo.es"] > 20
mala = M.cuentas()[0]
mala._clave = lambda _: "otra"
try:
    mala.conectar()
    raise SystemExit("MAL: ha entrado con otra contraseña")
except M.ErrorPermiso as e:
    print("contraseña cambiada, aviso claro:", e)
print("cuenta normal bien")

goa = T._proceso(T.BUS)[0]
llavero_nuevo()
path = T._call(T.ROOT, "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")[0]
path = next(p for p, i in path.items() if T.IF_ACCOUNT in i)
try:
    M.Cuenta(path, {}, {}, False)._clave("imap-password")
    raise SystemExit("MAL: el fallo que se quiere evitar ya no se reproduce")
except M.ErrorPermiso as e:
    print("fallo reproducido, aviso claro:", e)
renueva = T.renovar_servicio
T.renovar_servicio = lambda: False   # sin el arreglo, el permiso de una cuenta nueva se perdería: que no quede a medias
try:
    alta("marta@taller.example", "prueba2")
    raise SystemExit("MAL: dice que la ha añadido y el permiso no está guardado")
except T.ErrorCuentas as e:
    time.sleep(1)
    assert "llavero" in str(e) and len(T.listar()) == 1
T.renovar_servicio = renueva
print("alta sin permiso guardado: avisa y no deja la cuenta a medias")

assert leer()["marta@ejemplo.es"] > 20 and T._proceso(T.BUS)[0] != goa
print("la cuenta de antes se recupera sola")
llavero_nuevo()
alta("marta@taller.example", "prueba2")
assert len(leer()) == 2
print("cuenta nueva tras cambiar el llavero bien\nTODO BIEN")
