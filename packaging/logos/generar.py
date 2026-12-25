#!/usr/bin/env python3
"""Dibuja los SVG del logo de Oliba: una lechuza en una rama, con la luna detrás.
Uso: python3 generar.py [CARPETA]      (por defecto, svg)
Sin máscaras, recortes ni degradados, para que QtSvg y librsvg los pinten igual."""
import math
import os
import sys

# --- Colores ---
PLUMA, CARA, PECHO, PICO, OJO, MOTA = "#d69d5b", "#fbeedb", "#fff9ef", "#a8652b", "#17142a", "#fff7ea"
TINTA, CREMA = "#22315a", "#fbeedb"          # letras sobre claro y sobre oscuro
ALA = {"claro": "#6d4327", "oscuro": "#80502f"}
RAMA = {"claro": "#4b2f1d", "oscuro": "#b07c4e"}
# base, manchas, sombra, cráter y borde iluminado del cráter
LUNAS = {
    "azul": ("#4a69a6", "#3f5d99", "#3a5690", "#34508a", "#7390c6"),
    "azul-clara": ("#7f9ccb", "#7190c2", "#6a88ba", "#6380b3", "#a9c0e4"),
    "plateada": ("#cfd6e2", "#bcc5d5", "#b3bdcf", "#a9b4c8", "#eef2f8"),
    "crema": ("#f3e2b9", "#e8d3a2", "#e2cb97", "#d9be86", "#fdf4da"),
}
LUNA = "azul"      # la del logo

CRATERES = ((36, 112, 11), (44, 56, 7.5), (27, 84, 4.5), (58, 146, 6), (158, 92, 10), (150, 46, 8),
            (166, 122, 5.5), (72, 22, 5), (122, 17, 3.6), (52, 130, 3.2), (174, 72, 3.4), (146, 142, 4))
MANCHAS = ("M24 74C27 54 42 36 58 32C66 36 60 46 63 55C66 66 55 70 53 82C50 95 36 100 28 94C22 89 23 81 24 74Z",
           "M136 24C152 30 167 45 173 62C176 74 166 78 158 72C150 66 152 56 143 50C133 44 127 32 136 24Z",
           "M146 118C156 110 172 112 176 119C172 132 163 144 154 148C144 146 140 126 146 118Z")
# Versión de un color, con los huecos ya restados: es transparente donde no hay tinta.
MONO = ("M190 96C190 115.5 183.8 133.5 173.3 148.3Q139.4 155 106.3 157.2C100.3 110.8 115.8 90 140 90C141.2 93.8 142.1 "
        "97.8 142.5 102.1C143.2 91.9 142.5 81.8 141 72C141 46 126 27 98 27C70 27 52 56 60 96C57.8 122.3 67.3 144.3 "
        "85.1 157.4L85.2 158.1Q58.9 158.6 33.1 156.2C18.7 140.2 10 119.1 10 96C10 46.3 50.3 6 100 6C149.7 6 190 46.3 "
        "190 96ZM131.7 69C131.7 85.7 116.6 99.2 98 99.2C79.4 99.2 64.3 85.7 64.3 69C64.3 52.3 79.4 38.8 98 38.8C116.6 "
        "38.8 131.7 52.3 131.7 69ZM128.3 69C128.3 57.7 120.4 48.1 109.3 44.1C103.4 50.7 100.2 59.8 98 70C102 74.7 "
        "101.8 81.4 98 88C94.2 81.4 94 74.7 98 70C95.8 59.8 92.6 50.7 86.7 44.1C75.6 48.1 67.7 57.7 67.7 69C67.7 83.8 "
        "81.3 95.8 98 95.8C114.7 95.8 128.3 83.8 128.3 69ZM26.5 159.5Q99.8 167.5 177.1 151.6Q178 151.4 178.9 "
        "151.6Q179.7 151.8 180.5 152.2Q181.2 152.7 181.7 153.5Q182.2 154.2 182.4 155.1Q182.6 156 182.4 156.9Q182.2 "
        "157.7 181.8 158.5Q181.3 159.2 180.5 159.7Q179.8 160.2 178.9 160.4Q100.2 176.5 25.5 168.5Q24.6 168.4 23.8 "
        "167.9Q23.1 167.5 22.5 166.8Q21.9 166.1 21.7 165.3Q21.4 164.4 21.5 163.5Q21.6 162.6 22.1 161.8Q22.5 161.1 "
        "23.2 160.5Q23.9 159.9 24.7 159.7Q25.6 159.4 26.5 159.5ZM152.3 169.2C137.6 179.8 119.5 186 100 186C84.2 186 "
        "69.3 181.9 56.4 174.8Q72 175.4 87.7 175L89 184L103 184L105.6 174.3Q128.8 172.8 152.3 169.2ZM45 112C45 107 41 "
        "103 36 103C31 103 27 107 27 112C27 117 31 121 36 121C41 121 45 117 45 112ZM166.5 92C166.5 87.3 162.7 83.5 "
        "158 83.5C153.3 83.5 149.5 87.3 149.5 92C149.5 96.7 153.3 100.5 158 100.5C162.7 100.5 166.5 96.7 166.5 "
        "92ZM159 46C159 42.1 155.9 39 152 39C148.1 39 145 42.1 145 46C145 49.9 148.1 53 152 53C155.9 53 159 49.9 159 "
        "46ZM91 67C91 70.9 87.9 74 84 74C80.1 74 77 70.9 77 67C77 63.1 80.1 60 84 60C87.9 60 91 63.1 91 67ZM119 "
        "67C119 70.9 115.9 74 112 74C108.1 74 105 70.9 105 67C105 63.1 108.1 60 112 60C115.9 60 119 63.1 119 67ZM50.5 "
        "56C50.5 52.4 47.6 49.5 44 49.5C40.4 49.5 37.5 52.4 37.5 56C37.5 59.6 40.4 62.5 44 62.5C47.6 62.5 50.5 59.6 "
        "50.5 56ZM134.6 129C134.6 127.6 133.4 126.4 132 126.4C130.6 126.4 129.4 127.6 129.4 129C129.4 130.4 130.6 "
        "131.6 132 131.6C133.4 131.6 134.6 130.4 134.6 129ZM123.6 133C123.6 131.6 122.4 130.4 121 130.4C119.6 130.4 "
        "118.4 131.6 118.4 133C118.4 134.4 119.6 135.6 121 135.6C122.4 135.6 123.6 134.4 123.6 133ZM120.6 151C120.6 "
        "149.6 119.4 148.4 118 148.4C116.6 148.4 115.4 149.6 115.4 151C115.4 152.4 116.6 153.6 118 153.6C119.4 153.6 "
        "120.6 152.4 120.6 151ZM126.6 116C126.6 114.6 125.4 113.4 124 113.4C122.6 113.4 121.4 114.6 121.4 116C121.4 "
        "117.4 122.6 118.6 124 118.6C125.4 118.6 126.6 117.4 126.6 116Z")


def circulo(x, y, r, color):
    return f'<circle cx="{x:g}" cy="{y:g}" r="{r:g}" fill="{color}"/>'


def luna(tono=LUNA):
    """Disco de radio 90 centrado en 100,96."""
    base, mancha, sombra, crater, borde = LUNAS[tono]
    punto = lambda grados: f"{100 + 90 * math.cos(math.radians(grados)):.2f} {96 + 90 * math.sin(math.radians(grados)):.2f}"
    s = circulo(100, 96, 90, base) + "".join(f'<path d="{d}" fill="{mancha}"/>' for d in MANCHAS)
    s += f'<path d="M{punto(-52)}A90 90 0 1 1 {punto(142)}A101.7 101.7 0 0 0 {punto(-52)}Z" fill="{sombra}"/>'
    for x, y, r in CRATERES:
        s += circulo(x, y, r, borde) + circulo(round(x - r * .1, 2), round(y - r * .14, 2), round(r * .86, 2), crater)
    return s


def ojo(x, y, abierto=1.0, r=7):
    """abierto: de 0 (cerrado) a 1."""
    if abierto <= .15:
        return (f'<path d="M{x - r * 1.05:g} {y:g}Q{x:g} {y + r * 1.15:g} {x + r * 1.05:g} {y:g}" fill="none" '
                f'stroke="{OJO}" stroke-width="{r * .42:g}" stroke-linecap="round"/>')
    return (f'<ellipse cx="{x:g}" cy="{y:g}" rx="{r}" ry="{r * abierto:g}" fill="{OJO}"/>'
            + circulo(round(x + r * .33, 2), round(y - r * .35 * abierto, 2), round(r * .27 * abierto, 2), "#fff"))


def cara(ojos=1.0):
    """Centrada en 0,0. ojos=None: sin ojos, para la animación."""
    s = f'<ellipse cy="1" rx="32" ry="28.5" fill="{CARA}"/>'
    s += f'<path d="M-19 -30C-8 -24 -3 -12 0 2C3 -12 8 -24 19 -30Z" fill="{PLUMA}"/>'
    if ojos is not None:
        s += ojo(-14, -1, ojos) + ojo(14, -1, ojos)
    return s + f'<path d="M0 2C3.99 6.75 3.8 13.4 0 20.05C-3.8 13.4 -3.99 6.75 0 2Z" fill="{PICO}"/>'


def lechuza(modo, ojos=1.0, con_luna=True, con_rama=True, tono=LUNA):
    """El dibujo completo, en un cuadro de 200x200."""
    ala = ALA[modo]
    s = luna(tono) if con_luna else ""
    s += (f'<path d="M89 184L103 184L112 150L84 150Z" fill="{ala}"/>'
          f'<path d="M98 27C126 27 141 46 141 72C146 104 142 140 108 168C76 160 57 132 60 96C52 56 70 27 98 27Z" fill="{PLUMA}"/>'
          f'<path d="M98 92C76 92 60 98 60 98C60 134 80 160 108 168C113 140 110 108 98 92Z" fill="{PECHO}"/>'
          f'<path d="M140 90C114 90 98 114 108 168C142 142 147 112 140 90Z" fill="{ala}"/>')
    s += "".join(circulo(x, y, 2.6, MOTA) for x, y in ((124, 116), (132, 129), (121, 133), (128, 145), (118, 151)))
    if con_rama:
        s += (f'<path d="M26 164Q100 172 178 156" stroke="{RAMA[modo]}" stroke-width="9" '
              'stroke-linecap="round" fill="none"/>')
    return s + f'<g transform="translate(98 68)">{cara(ojos)}</g>'


def cabeza(simple=False):
    """Solo la cabeza sobre la luna, para iconos pequeños. simple: de 16 a 24 px."""
    # Los hombros acaban en el borde de la luna, sin recorte
    y = lambda x: 100 + math.sqrt(96 ** 2 - (x - 100) ** 2)
    izq, der = 30.6, 169.4
    s = circulo(100, 100, 96, LUNAS[LUNA][0])
    if not simple:
        base, _, _, crater, borde = LUNAS[LUNA]
        for x, y_, r in ((34, 62, 10), (62, 26, 6), (166, 66, 9), (142, 27, 5), (17, 100, 5), (183, 100, 4.5)):
            s += circulo(x, y_, r, borde) + circulo(round(x - r * .1, 2), round(y_ - r * .14, 2), round(r * .86, 2), crater)
    s += (f'<path d="M100 26C146 26 172 60 172 108C172 130 172 148 {der} {y(der):.2f}A96 96 0 0 1 {izq} {y(izq):.2f}'
          f'C28 148 28 130 28 108C28 60 54 26 100 26Z" fill="{PLUMA}"/>')
    if simple:
        return s + (f'<g transform="translate(100 106)"><ellipse rx="68" ry="60" fill="{CARA}"/>'
                    f'<path d="M-42 -62C-16 -46 -6 -24 0 6C6 -24 16 -46 42 -62Z" fill="{PLUMA}"/>'
                    + circulo(-33, 0, 20, OJO) + circulo(33, 0, 20, OJO) + '</g>')
    return s + f'<g transform="translate(100 104) scale(1.95)">{cara()}</g>'


def nombre(color, punto=PLUMA, w=27):
    """Las letras, de trazo único. Alto 164. Devuelve el dibujo y su ancho."""
    st = f'fill="none" stroke="{color}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"'
    h, r = w / 2, 52 - w / 2
    cy = 161 - r - h
    s = f'<circle cx="82" cy="82" r="{82 - h:g}" {st}/>'                                       # O
    x = 184 + h
    s += f'<path d="M{x:g} {h:g}V{160 - h:g}" {st}/>'                                          # l
    x += w + 26
    s += f'<path d="M{x:g} {60 + h:g}V{160 - h:g}" {st}/>' + circulo(x, 24, round(w * .63, 2), punto)   # i
    x += w + 26
    s += f'<path d="M{x:g} {h:g}V{cy:g}" {st}/><circle cx="{x + r:g}" cy="{cy:g}" r="{r:g}" {st}/>'     # b
    x += 2 * r + w + 22
    s += f'<circle cx="{x + r:g}" cy="{cy:g}" r="{r:g}" {st}/><path d="M{x + 2 * r:g} {cy:g}V{160 - h:g}" {st}/>'   # a
    return s, x + 2 * r + h


def svg(ruta, caja, dibujo, escala=1):
    x, y, w, h = caja
    with open(ruta + ".svg", "w", encoding="utf-8") as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x:g} {y:g} {w:g} {h:g}" '
                f'width="{w * escala:g}" height="{h * escala:g}">\n<title>Oliba</title>\n'
                + dibujo.replace("><", ">\n<") + "\n</svg>\n")


def en(x, y, k, dibujo):
    return f'<g transform="translate({x:g} {y:g}) scale({k:g})">{dibujo}</g>'


def main():
    d = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "svg")
    os.makedirs(d + "/anim", exist_ok=True)
    n = lambda f: os.path.join(d, f)
    ancho = nombre(TINTA)[1]
    caja = (6, 2, 188, 188)
    for modo, letra in (("claro", TINTA), ("oscuro", CREMA)):
        let = nombre(letra)[0]
        svg(n(f"simbolo-{modo}"), caja, lechuza(modo), 4)
        svg(n(f"logo-horizontal-{modo}"), (0, 0, 236 + ancho, 200), en(0, 4, 1, lechuza(modo)) + en(232, 20, 1, let), 3)
        vertical = lambda ojos: en(266, 0, 2.66, lechuza(modo, ojos)) + en(532 - ancho * .55, 574, 1.1, let)
        svg(n(f"logo-vertical-{modo}"), (0, 0, 1064, 800), vertical(1))
    # El menú de arranque enseña la lechuza dormida: la animación la despierta
    svg(n("logo-vertical-dormida"), (0, 0, 1064, 800), vertical(0))
    # Iconos: van sobre claro y sobre oscuro, por eso llevan la rama clara
    svg(n("icono-placa"), (6, 2, 188, 188), lechuza("oscuro"), 64 / 188)
    svg(n("icono-placa-32"), (2, 2, 196, 196), cabeza(), 64 / 196)
    svg(n("icono-placa-16"), (2, 2, 196, 196), cabeza(simple=True), 64 / 196)
    for color, tinta in (("negro", "#1f1c1e"), ("blanco", "#ffffff")):
        uno = f'<path fill="{tinta}" d="{MONO}"/>'
        svg(n(f"mono-{color}"), caja, uno, 64 / 188)
        svg(n(f"mono-horizontal-{color}"), (0, 0, 236 + ancho, 200), en(0, 4, 1, uno) + en(232, 20, 1, nombre(tinta, tinta)[0]))
    # Animación: la lechuza sin ojos, y los ojos aparte, de cerrado a abierto
    svg(n("anim/lechuza"), (0, 0, 200, 200), lechuza("oscuro", None), 3)
    for i, a in enumerate((0, .4, .75, 1)):
        svg(n(f"anim/ojo-{i}"), (-10, -10, 20, 20), ojo(0, 0, a), 3)
    svg(n("anim/letras"), (0, 0, ancho, 164), nombre(CREMA)[0], 1.06)


if __name__ == "__main__":
    main()
