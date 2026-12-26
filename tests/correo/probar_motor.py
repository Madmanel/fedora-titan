import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../desktop/bin"))
import oliba_cuentas as tc, oliba_mail_motor as cm
if not tc.listar():
  for c, p in (("marta@ejemplo.es", "prueba1"), ("marta@taller.example", "prueba2")):
      tc.alta_imap("Marta Soler", c, "127.0.0.1:1143", c, p, "127.0.0.1:1025", c, p, "ninguna", "ninguna")
print("GOA:", [(c["identidad"], c["proveedor"]) for c in tc.listar()])
cs = cm.cuentas(); assert len(cs) == 2, cs
a, b = cs
print("carpetas", a.conectar() and a.carpetas, "sin leer", a.sin_leer(), b.sin_leer())
l, n = a.listar("recibidos"); print(n, [(m.de, m.asunto, m.leido, m.destacado, m.adjuntos) for m in l[:4]]); print(l[0].resumen)
h = next(m for m in l if "huerto" in m.asunto); k = a.leer(h); assert k.html and k.remotas
c = next(m for m in l if m.adjuntos); k = a.leer(c); print("adj", [(x, len(y)) for x, y in k.adjuntos])
r, n = a.buscar("dirección"); print("buscar", n); assert n == 1
a.marcar(l[0], "\\Seen", True); assert a.listar("recibidos")[0][0].leido; a.marcar(l[0], "\\Seen", False)
t = l[-1]; a.mover(t, "archivo"); assert a.listar("archivo")[1] == 1; a.mover(a.listar("archivo")[0][0], "recibidos")
s0 = a.listar("enviados")[1]; a.enviar(a.componer("lucia@correo.example", "Prueba ñ", "Hola, qué tal", c))
assert a.listar("enviados")[1] == s0 + 1; print("enviado", open("/tmp/correo-prueba/enviado.eml").read()[:330])
x = a.listar("enviados")[0][0]; assert x.hilo == "<cena@x>"; a._abrir("enviados").uid("STORE", x.uid, "+FLAGS", "(\\Deleted)"); a.con.expunge()
print("TODO BIEN")
