"""Llena las dos cuentas inventadas con mensajes de ejemplo."""
import datetime as D, imaplib
from email.message import EmailMessage
from email.utils import format_datetime
A, B = ("marta@ejemplo.es", "prueba1"), ("marta@taller.example", "prueba2")
ahora = D.datetime.now().astimezone()
n = 0
def m(cta, de, asunto, texto, hace, leido=True, estrella=False, html=None, adj=None, ref=None, carpeta="INBOX", mid=None, para=None):
    global n; n += 1
    e = EmailMessage(); e["From"] = de; e["To"] = para or f"Marta Soler <{cta[0]}>"; e["Subject"] = asunto
    f = ahora - D.timedelta(hours=hace); e["Date"] = format_datetime(f)
    e["Message-ID"] = mid or f"<p{n}@ejemplo.es>"
    if ref: e["In-Reply-To"] = ref; e["References"] = ref
    e.set_content(texto)
    if html: e.add_alternative(html, subtype="html")
    if adj: e.add_attachment(b"x" * adj[1], maintype="application", subtype="pdf", filename=adj[0])
    c = imaplib.IMAP4("127.0.0.1", 1143); c.login(*cta)
    marcas = " ".join((["\\Seen"] if leido else []) + (["\\Flagged"] if estrella else []))
    r = c.append(carpeta, f"({marcas})", imaplib.Time2Internaldate(f), e.as_bytes()); assert r[0] == "OK", r; c.logout()
YO = "Marta Soler <marta@ejemplo.es>"
bol = """<html><body style="font-family:sans-serif"><h2 style="color:#1f7a4d">Novedades del huerto</h2>
<img src="https://ejemplo.es/foto.png" width="200"><p>Esta semana toca <b>plantar ajos</b> y proteger los cítricos del frío.</p>
<ul><li>Taller de poda el sábado a las 10:00</li><li>Reparto de compost en la entrada</li></ul>
<p><a href="https://ejemplo.es/huerto">Ver el calendario completo</a></p></body></html>"""
m(A, "Biblioteca Municipal <avisos@biblio.example>", "Tu reserva ya está disponible", "Hola, Marta:\n\nEl libro «La casa de los espíritus» te espera en el mostrador hasta el 30 de diciembre.\n", 1, False)
m(A, "Lucía Ferrer <lucia@correo.example>", "Cena del día 30", "¡Hola! ¿Os va bien cenar el día 30 en casa? Había pensado a las nueve.\n\nLucía", 30, mid="<cena@x>")
m(A, YO, "Re: Cena del día 30", "Nos va genial. ¿Llevamos el postre?\n\nMarta", 27, ref="<cena@x>", carpeta="Enviados", para="Lucía Ferrer <lucia@correo.example>")
m(A, "Lucía Ferrer <lucia@correo.example>", "Re: Cena del día 30", "¡Perfecto! El postre es vuestro. Te adjunto la dirección nueva y cómo llegar en metro.\n\nUn abrazo,\nLucía\n\n> Nos va genial. ¿Llevamos el postre?", 2, False, True, adj=("como-llegar.pdf", 84000), ref="<cena@x>")
m(A, "Huerto Urbano <boletin@huerto.example>", "Novedades del huerto: toca plantar ajos", "Esta semana toca plantar ajos y proteger los cítricos del frío. Taller de poda el sábado a las 10:00.", 5, False, html=bol)
m(B, "Andrés Pol <andres@maderas.example>", "Presupuesto de las estanterías", "Buenas, Marta:\n\nTe paso el presupuesto con las medidas que hablamos. Si te encaja, empezamos el lunes 11.\n\nAndrés", 6, False, True, adj=("presupuesto.pdf", 132000))
m(B, "Nadia Vidal <nadia@clientes.example>", "Fotos del comedor terminado", "Ha quedado precioso, muchísimas gracias. Te mando las fotos por si las quieres para la web.", 9, True, adj=("comedor.pdf", 640000))
textos = [("Compañía del Agua <facturas@agua.example>", "Factura de diciembre", "Ya puedes consultar tu factura de diciembre. Importe: 23,40 €. Se cobrará el 5 de enero."),
 ("Pau Riera <pau@correo.example>", "Ruta del domingo", "He mirado el tiempo y parece que no llueve. Salimos a las 8:30 desde la estación."),
 ("Clínica Dental Sol <citas@dental.example>", "Recordatorio de cita", "Tienes cita el jueves 7 de enero a las 17:15. Responde a este correo para cambiarla."),
 ("Escuela de Música <secretaria@musica.example>", "Horarios del segundo trimestre", "Adjuntamos los horarios. Las clases empiezan el 8 de enero."),
 ("Irene Camps <irene@correo.example>", "¿Me dejas el taladro?", "Solo lo necesito el sábado por la mañana. Te lo devuelvo limpio, prometido."),
 ("Comunidad de vecinos <admin@finca.example>", "Acta de la reunión", "Os enviamos el acta de la última reunión y el calendario de las obras del portal."),
 ("Ferretería Norte <pedidos@norte.example>", "Tu pedido está en camino", "El pedido 2041 llegará mañana entre las 10 y las 14 h."),
 ("Teo Blanco <teo@correo.example>", "Receta del pan", "Harina, agua, sal y paciencia. Lo importante es no tener prisa con el primer reposo.")]
for i in range(48):
    de, a, t = textos[i % 8]
    m(B if i % 3 == 2 else A, de, a if i < 8 else f"{a} ({i // 8 + 1})", t, 22 + i * 13, i not in (1, 4), i == 2)
