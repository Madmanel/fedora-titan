#!/usr/bin/python3
"""MediaNAS con el modo claro/oscuro y el acento del escritorio, y su icono.

Compila una copia adaptada; Proyectos/MediaNAS no se modifica. El reproductor a pantalla completa va
siempre en oscuro. Necesita cargo (o la imagen de podman medianas-escritorio-build)."""
import os
import re
import shutil
import subprocess
import sys
from rutas import ELEGIDAS, REPO, SISTEMA, TRABAJO

if "medianas" not in ELEGIDAS:
    sys.exit(0)
AQUI = os.path.dirname(os.path.abspath(__file__))
ORIGEN = os.path.join(os.path.dirname(REPO), "MediaNAS", "escritorio")
COPIA = os.path.join(TRABAJO, "medianas")
if not os.path.isdir(ORIGEN):
    raise SystemExit(f"No está {ORIGEN}")
os.makedirs(COPIA, exist_ok=True)
for n in ("src", "ui", "recursos"):          # target/ se conserva: así no se recompila todo cada vez
    shutil.rmtree(os.path.join(COPIA, n), ignore_errors=True)
    shutil.copytree(os.path.join(ORIGEN, n), os.path.join(COPIA, n))
for n in ("Cargo.toml", "Cargo.lock", "build.rs"):
    shutil.copy2(os.path.join(ORIGEN, n), COPIA)


def cambiar(rel, pares):
    p = os.path.join(COPIA, rel)
    s = open(p, encoding="utf-8").read()
    for a, b, n in pares:
        if s.count(a) != n:
            raise SystemExit(f"{rel}: {a[:70]!r} aparece {s.count(a)} veces y se esperaban {n}; revisar este paso")
        s = s.replace(a, b)
    open(p, "w", encoding="utf-8").write(s)


def color(nombre, claro, oscuro):
    return f"    out property <color> {nombre}: root.oscuro ? {oscuro} : {claro};\n"


p = os.path.join(COPIA, "ui/app.slint")
s = open(p, encoding="utf-8").read()
s, n = re.subn(r"export global Tema \{.*?\n\}\n", lambda _m: (
    "export global Tema {\n"
    "    in property <bool> escritorio-oscuro: true;\n"
    "    in property <bool> video;      // reproductor: siempre en oscuro\n"
    "    in property <color> acento: #007aff;\n"
    "    out property <bool> oscuro: root.escritorio-oscuro || root.video;\n"
    + color("fondo", "#f3f5fa", "#171922") + color("fondo2", "#ffffff", "#1b1e28")
    + color("lateral", "#f0f3f8", "#222633") + color("panel", "#ffffff", "#222633") + color("panel2", "#eef3fb", "#2c303d")
    + color("linea", "#dce2ec", "#343a4a") + color("texto", "#1d1d1f", "#f2f5fb")
    + color("apagado", "#6d7582", "#9aa5b8") + color("ambar", "#b25000", "#ff9f0a")
    + color("bien", "#1e8e3e", "#30d158") + color("peligro", "#c62828", "#ff453a") + color("paso", "#00000014", "#ffffff22")
    + "    out property <color> sobre-acento: #ffffff;\n"
    "    out property <color> ficha-logo: #2c303d;   // los logos de los canales suelen ser blancos\n"
    "    out property <color> lila: #a78bfa;\n}\n"), s, count=1, flags=re.S)
assert n == 1, "no aparece la paleta de MediaNAS"
open(p, "w", encoding="utf-8").write(s)
cambiar("ui/app.slint", [
    ('import { LineEdit,', 'import { Palette, LineEdit,', 1),
    ("#04201c", "Tema.sobre-acento", 3),
    ("zona.has-hover ? #ffffff22 : transparent", "zona.has-hover ? Tema.paso : transparent", 1),
    ("background: #ffffff11;", "background: Tema.ficha-logo;", 2),
    ("Text { text: t.titulo; color: Tema.apagado; font-weight: 700; font-size: 12px;",
     "Text { text: t.titulo; color: #c3cad6; font-weight: 700; font-size: 12px;", 1),
    ("Text { text: c.nombre; color: Tema.apagado; font-weight: 700; font-size: 11px;",
     "Text { text: c.nombre; color: #c3cad6; font-weight: 700; font-size: 11px;", 1),
    ("#0f1c1ecc", "Tema.fondo2.with-alpha(80%)", 2),
    ("#0f1c1ef0", "Tema.fondo2.with-alpha(94%)", 2),
    ("#8fa9a54d", "Tema.apagado.with-alpha(35%)", 2),
    ("#0b141600 30%", "Tema.fondo.with-alpha(0%) 30%", 1),
    ("aviso-bien ? #142a24f0 : #2a1414f0", "Tema.panel", 1),
    # Lo que significa «bien» va en verde: con un acento rojo parecería un aviso
    ("root.futbol == 0 ? Tema.acento", "root.futbol == 0 ? Tema.bien", 2),
    ("root.vpn-activa ? Tema.acento", "root.vpn-activa ? Tema.bien", 2),
    ("aviso-bien ? Tema.acento", "aviso-bien ? Tema.bien", 1),
    ('    in-out property <string> aviso;                  // mensaje',
     '    changed pantalla => { Tema.video = pantalla == "reproductor"; }\n'
     '    property <bool> tema-oscuro: Tema.oscuro;\n'
     '    changed tema-oscuro => { Palette.color-scheme = tema-oscuro ? ColorScheme.dark : ColorScheme.light; }\n'
     '    init => { Palette.color-scheme = tema-oscuro ? ColorScheme.dark : ColorScheme.light; }\n'
     '    in-out property <string> aviso;                  // mensaje', 1),
])
# Sin el logo ni la versión dentro de la ventana
cambiar("ui/app.slint", [
    ('        Image { source: @image-url("../recursos/logo-512.png"); height: 96px; image-fit: contain; }\n', "", 1),
    ("                HorizontalLayout {\n                    alignment: center;\n                    Logo { tam: 30px; }\n"
     "                }\n", "", 1),
    ('Text { text: "Inicia sesión con tu usuario de MediaNAS"; color: Tema.apagado; horizontal-alignment: center; }',
     'Text { text: "Inicia sesión"; color: Tema.texto; font-size: 20px; font-weight: 600; horizontal-alignment: center; }', 1),
    ("                HorizontalLayout {\n                    padding-left: 8px;\n                    padding-bottom: 18px;\n"
     "                    alignment: start;\n                    Logo { }\n                }\n", "", 1),
    ('conexion + "  ·  v" + version', "conexion", 1),
    # El menú lateral, con el mismo tono que en el Centro de control y Correo
    ("            width: 236px;\n            background: Tema.fondo2;", "            width: 236px;\n            background: Tema.lateral;", 1),
])
p = os.path.join(COPIA, "ui/app.slint")
s = open(p, encoding="utf-8").read()
s, n = re.subn(r"// Logo de la web:.*?\ncomponent Logo .*?\n\}\n\n", "", s, count=1, flags=re.S)
assert n == 1 and "Logo {" not in s, "no aparece el logo de MediaNAS"
open(p, "w", encoding="utf-8").write(s)
cambiar("build.rs", [('"fluent-dark"', '"fluent"', 1)])
shutil.copy2(os.path.join(AQUI, "medianas_tema.rs"), os.path.join(COPIA, "src/tema.rs"))
cambiar("src/main.rs", [
    ("    let app_id = integrar::app_id();\n", "    let _tema = tema::seguir(&ui);\n    let app_id = integrar::app_id();\n", 1)])
p = os.path.join(COPIA, "src/main.rs")
s = open(p, encoding="utf-8").read()
s = re.sub(r"^mod video;$", "mod tema;\nmod video;", s, count=1, flags=re.M)
assert "mod tema;" in s
open(p, "w", encoding="utf-8").write(s)
subprocess.run([sys.executable, os.path.join(AQUI, "iconos/png.py"), os.path.join(AQUI, "iconos/medianas.svg"),
                os.path.join(COPIA, "recursos/logo-512.png"), "512"], check=True)
subprocess.run(["cargo", "build", "--release", "-j", os.environ.get("HILOS", "4")], cwd=COPIA, check=True)
shutil.copy2(os.path.join(COPIA, "target/release/medianas-cliente"),
             os.path.join(SISTEMA, "Apps/MediaNAS/medianas-cliente"))
print("medianas ok")
