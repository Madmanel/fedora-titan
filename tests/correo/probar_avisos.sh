#!/bin/bash
# El servicio de avisos: la primera vez calla, luego avisa solo de lo nuevo.
D=$(dirname "$(readlink -f "$0")"); B=/tmp/correo-prueba/bin; mkdir -p $B
printf '#!/bin/sh\nprintf "%%s|" "$@" >> /tmp/correo-prueba/avisos; echo >> /tmp/correo-prueba/avisos\n' > $B/notify-send; chmod +x $B/notify-send; export PATH=$B:$PATH
C="${PY:-python3} $D/../../desktop/bin/oliba-mail-check"; rm -f /tmp/correo-prueba/avisos
$C; [ -e /tmp/correo-prueba/avisos ] && echo "MAL: avisó la primera vez" && exit 1
python3 - <<P
import imaplib
c = imaplib.IMAP4("127.0.0.1", 1143); c.login("marta@ejemplo.es", "prueba1")
c.append("INBOX", "", None, "From: Nico <nico@x.example>\r\nSubject: <b>Hola</b>\r\n\r\nqué tal".encode())
P
$C; [ -e /tmp/correo-prueba/avisos ] && echo "MAL: no han pasado 5 minutos" && exit 1
sed -i 's/"_ultima": [0-9]*/"_ultima": 0/' ~/.local/state/oliba-mail/avisos.json; $C
sed -i 's/"_ultima": [0-9]*/"_ultima": 0/' ~/.local/state/oliba-mail/avisos.json
# Una vez más, sin nada nuevo: es lo que cuesta cada pocos minutos
python3 - $C <<P
import resource, subprocess, sys, time
t = time.time(); subprocess.run(sys.argv[1:], check=True); u = resource.getrusage(resource.RUSAGE_CHILDREN)
print(f"cada vez: {time.time() - t:.1f} s, {u.ru_utime + u.ru_stime:.2f} s de procesador, {u.ru_maxrss // 1024} MB mientras corre")
P
cat /tmp/correo-prueba/avisos; [ $(wc -l < /tmp/correo-prueba/avisos) = 1 ] && echo "TODO BIEN"
