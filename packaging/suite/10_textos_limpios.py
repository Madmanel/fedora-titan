#!/usr/bin/python3
import os, glob
from rutas import SISTEMA as S
rep = [
    ('"Según Oliba"', '"Según el escritorio"'),
    ("Oliba usa el Python del sistema", "Se usa el Python del sistema"),
    ("Tu editor de Python para Oliba: usa", "Tu editor de Python: usa"),
    ("en Oliba \"\n                           \"para Windows va incluido con Git (Sistema/Apps/Git/runtime/git/windows).\"",
     "en Windows \"\n                           \"va incluido con Git.\""),
    ("Con un disco Oliba conectado también vale la cuenta de ", "Con los datos compartidos conectados también vale la cuenta de "),
    ("El aspecto sigue el tema elegido en Oliba.", "El aspecto sigue el tema del escritorio."),
    ("Gestor de descargas torrent con buscador integrado para Oliba. Funciona en Linux y Windows ",
     "Gestor de descargas torrent con buscador integrado. Funciona en Linux y Windows "),
    ("de credenciales compartida de Oliba (la misma de BóvedaKey y Mail); en Git/datos/ajustes.json ",
     "de credenciales compartida (la misma que usan Mail y Agenda); en Git/datos/ajustes.json "),
    ("que BóvedaKey y Mail", "que Mail y Agenda"),
    ("en BóvedaKey o Mail", "en Mail o Agenda"),
    ("que BóvedaKey, Mail y Git", "que Mail y Git"),
    ("en BóvedaKey, Mail o Git", "en Mail o Git"),
    ("Ese archivo no es una bóveda de Oliba.", "Ese archivo no es una bóveda de credenciales."),
    ("Elige la frase maestra de Oliba:", "Elige la frase maestra:"),
    ("pensado para Oliba: sin anuncios", "sin anuncios"),
    ("Music · Reproductor de música local para Oliba. Lee", "Music · Reproductor de música local. Lee"),
    ("Agenda/1.0 (Oliba)", "Agenda/1.0"),
    ("Podcast/1.0 (Oliba)", "Podcast/1.0"),
    ("Radio/1.0 (Oliba)", "Radio/1.0"),
    ("La bóveda es de una versión que MailKey/BóvedaKey no entiende.",
     "La bóveda es de una versión que estas aplicaciones no entienden."),
    ("BóvedaKey y Mail. Elige una frase maestra", "Mail y Agenda. Elige una frase maestra"),
    ("Escribe la frase maestra de tu bóveda de credenciales compartida",
     "Escribe la frase maestra de tu bóveda"),
]
for f in glob.glob(os.path.join(S, "Apps", "**", "*.py"), recursive=True) + glob.glob(os.path.join(S, "Python", "**", "*.py"), recursive=True):
    try: s = open(f, encoding="utf-8").read()
    except Exception: continue
    o = s
    for a, b in rep:
        s = s.replace(a, b)
    # Windows AppUserModelID (no visible en Linux)
    s = s.replace('SetCurrentProcessExplicitAppUserModelID("Oliba.', 'SetCurrentProcessExplicitAppUserModelID("Apps.')
    if s != o:
        open(f, "w", encoding="utf-8").write(s)

# El nombre visible en español
p = os.path.join(S, "Apps/Music/app/main.py")
s = open(p, encoding="utf-8").read()
for a, b in [('setWindowTitle("Music")', 'setWindowTitle("Música")'), ('preparar_ventana(self, "Music"', 'preparar_ventana(self, "Música"'),
             ('QLabel("Music"', 'QLabel("Música"'), ('QLabel("Music · ', 'QLabel("Música · '), ("— Music", "— Música")]:
    s = s.replace(a, b)
open(p, "w", encoding="utf-8").write(s)
print("bare2 ok")
