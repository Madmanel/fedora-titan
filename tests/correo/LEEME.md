# Pruebas de Correo

Todo es local (127.0.0.1) y con cuentas inventadas; no toca las cuentas reales. Hace falta Dovecot (con OAuth2) y
gnome-online-accounts, y ejecutarlo como root en un contenedor: `montar.sh` arranca Dovecot y escribe en `/tmp/correo-prueba`.

    export QT_QPA_PLATFORM=offscreen
    ./montar.sh                                  # servidor nuevo, con mensajes de ejemplo
    ./sesion.sh python3 probar_motor.py          # da de alta las cuentas y prueba IMAP/SMTP
    ./sesion.sh python3 probar_ventana.py        # usa la ventana de verdad
    ./sesion.sh python3 probar_ajustes.py        # ajustes, reglas, adjuntos, Cco y menús (servidor recién montado)
    ./sesion.sh bash probar_avisos.sh            # servicio de avisos
    ./sesion.sh python3 probar_google.py         # permiso OAuth2, como el de Google
    ./sesion.sh python3 probar_lectura.py       # correos con diseño, imágenes, citas, deshacer y rapidez
    ./sesion.sh python3 probar_panel.py         # panel de lectura a la derecha o abajo
    ./sesion.sh python3 probar_corrector.py /tmp # corrector ortográfico, con capturas (necesita hunspell y sus diccionarios; servidor recién montado)
    ./sesion.sh python3 probar_llavero.py       # cerrar sesión y volver: el servicio de cuentas se recupera solo
    ./sesion.sh python3 capturas.py light /tmp   # capturas (light o dark)

Las cuentas de prueba van sin cifrar. GOA 3.58 (Fedora 45) ya no comprueba esas cuentas y las marca como averiadas, pero
da su contraseña igual, así que las pruebas no necesitan un servidor con TLS.
