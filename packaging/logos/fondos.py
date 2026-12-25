#!/usr/bin/env python3
"""Dibuja los cuatro fondos de Oliba, cada uno de día (modo claro) y de noche (modo oscuro).
Uso: python3 fondos.py      Escribe desktop/backgrounds/oliba-*.png. Necesita rsvg-convert."""
import math
import os
import random
import subprocess

import generar as g

W, H = 3840, 2160
SALIDA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../desktop/backgrounds")
# cielo de arriba abajo, niebla, halo del sol o la luna, y montes de lejos a cerca
COLORES = {
    "bosque": (("#6d97c4 #a5c3dc #efdcc4 #f8cf98", "#fdebd0", "#fff1d2", "#d8c3ab #b9a993 #8f9490 #657a86 #42596f #2a3c55"),
               ("#0a1122 #172644 #38527c #7a87a0", "#8fa3c0", "#f1d9ae", "#55688a #3b4f72 #293b5b #1b2a45 #121d33 #0a1222")),
    "luna": (("#7fa6cf #b4cde2 #dfe3e2 #f4e3c8", "#ffffff", "#ffffff", "#c9d3da #9db0bf #7590a5"),
             ("#090f20 #101b36 #1c2e56 #35507f", "#6c86b4", "#9db6e0", "#1d2d50 #14213e #0b1429")),
    "lago": (("#5f8fb8 #9fc3d2 #f0d9c0 #f3b98a", "#ffe6cc", "#ffe9c7", "#c99f8f #9c8590 #6d6d88 #46526f #2b3a52"),
             ("#080f1f #13233f #2b4568 #5f7d95", "#86a3b8", "#cfdcea", "#4a6482 #34496a #223452 #16243d #0b1527")),
    "torre": (("#79a3c6 #b9cfd8 #f3dfbd #f6c98b", "#fff0d2", "#fff1d2", "#cbb792 #b6a06f #94884f #6f6f3f #4a5534"),
                   ("#0b1226 #1a2748 #40507a #8a7f93", "#9a9bb5", "#f1d9ae", "#56607f #3f4a68 #2d3853 #1f2940 #121a2c")),
}


def capa(y, amplitud, semilla, color, ondas=1.0, pinos=None):
    """Una línea de monte de lado a lado; pinos=(ancho, alto) la cubre de árboles."""
    r = random.Random(semilla)
    senos = [(r.uniform(.6, 2.2) * ondas, r.uniform(0, 6.28), r.uniform(.4, 1)) for _ in range(4)]
    alto = lambda x: y + amplitud * sum(a * math.sin(x / W * 6.28 * k + p) for k, p, a in senos) / 2.2
    d = f"M0 {H}L0 {alto(0):.0f}"
    if not pinos:
        d += "".join(f"L{x} {alto(x):.0f}" for x in range(0, W + 1, 24))
    else:
        r = random.Random(semilla + 9)
        x = -40
        while x < W + 80:
            w = pinos[0] * r.uniform(.7, 1.25)
            h = pinos[1] * r.uniform(.45, 1.15) * (.65 + .5 * math.sin(x / 310 + semilla) ** 2)
            pie, medio, centro = alto(x + w / 2), w / 2, x + w / 2
            d += f"L{x:.0f} {pie:.0f}"
            pisos = 4 if h > 150 else 3
            izq, der = [], []
            for i in range(pisos):      # cada piso, ancho abajo y estrecho arriba
                y0, y1 = pie - h * i / pisos + h * .03, pie - h * (i + 1) / pisos
                a0, a1 = medio * (1 - i / pisos) ** .85, medio * (1 - (i + 1) / pisos) * .5
                izq += [(centro - a0, y0), (centro - a1, y1)]
                der += [(centro + a0, y0), (centro + a1, y1)]
            d += "".join(f"L{p:.0f} {q:.0f}" for p, q in izq + der[::-1])
            x += w * .82
    return f'<path d="{d}L{W} {H}Z" fill="{color}"/>'


def volando():
    ala = ("M88 92C70 62 40 44 2 40C2 60 6 74 14 84C12 86 11 88 11 90C16 102 24 111 34 116"
           "C33 118 33 120 33 122C44 132 58 138 74 138L92 140Z")
    borde = "M88 92C70 62 40 44 2 40C2 47 2.5 53 4 59C38 62 66 78 86 108Z"
    marron = g.ALA["oscuro"]
    una = f'<path d="{ala}" fill="{g.PLUMA}"/><path d="{borde}" fill="{marron}"/>'
    return (una + f'<g transform="translate(200 0) scale(-1 1)">{una}</g>'
            f'<path d="M100 184C90 172 84 160 84 146L116 146C116 160 110 172 100 184Z" fill="{marron}"/>'
            f'<path d="M72 100C72 140 86 160 100 164C114 160 128 140 128 100Z" fill="{g.PECHO}"/>'
            f'<ellipse cx="100" cy="84" rx="33" ry="31" fill="{g.PLUMA}"/>' + g.en(100, 88, .86, g.cara()))


def degradado(id_, paradas, forma="linear"):
    tam = ' x1="0" y1="0" x2="0" y2="1"' if forma == "linear" else ""
    return (f'<{forma}Gradient id="{id_}"{tam}>' + "".join(
        f'<stop offset="{o}" stop-color="{c}" stop-opacity="{a}"/>' for o, c, a in paradas) + f'</{forma}Gradient>')


def cielo(escena, noche):
    """Degradados, cielo y estrellas. Devuelve también los colores de los montes."""
    c, niebla, halo, montes = COLORES[escena][noche]
    s = "<defs>" + degradado("c", [(o, t, 1) for o, t in zip((0, .33, .6, .78), c.split())])
    s += degradado("h", ((0, halo, .6), (.45, halo, .2), (1, halo, 0)), "radial")
    s += degradado("n", ((0, niebla, 0), (1, niebla, .5))) + "</defs>"
    s += f'<rect width="{W}" height="{H}" fill="url(#c)"/>'
    if noche:
        r = random.Random(4)
        s += "".join(f'<circle cx="{r.uniform(0, W):.0f}" cy="{r.uniform(0, 1050):.0f}" r="{r.choice((1.6, 2, 2.4, 3.4))}" '
                     f'fill="#fff7ea" opacity="{r.uniform(.25, .85):.2f}"/>' for _ in range(190))
    return s, montes.split()


def niebla(y, alto):
    return f'<rect y="{y}" width="{W}" height="{alto}" fill="url(#n)"/>'


def halo(x, y, r):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="url(#h)"/>'


def astro_luna(x, y, r, tono="crema"):
    k = r / 90
    return g.en(x - 100 * k, y - 96 * k, k, g.luna(tono))


def hojas(sitios, color):
    return "".join(f'<path d="M0 0C-26 -40 -22 -96 0 -128C22 -96 26 -40 0 0Z" fill="{color}" '
                   f'transform="translate({x} {y}) rotate({a})"/>' for x, y, a in sitios)


def vuela(x, y, k, giro=-7):
    return f'<g transform="translate({x} {y}) rotate({giro}) scale({k})">{volando()}</g>'


def posada(x, y, k, noche):
    """Sin luna ni rama. De día duerme."""
    return g.en(x, y, k, g.lechuza("oscuro" if noche else "claro", 1 if noche else 0, con_luna=False, con_rama=False))


def bosque(noche):
    s, k = cielo("bosque", noche)
    if noche:
        s += halo(480, 760, 900) + astro_luna(480, 760, 297)
    else:
        s += halo(2560, 1290, 1000) + g.circulo(2560, 1290, 190, "#fff4dc")
    s += capa(1330, 90, 3, k[0]) + niebla(1230, 330) + capa(1450, 100, 11, k[1], 1.3) + niebla(1380, 300)
    s += capa(1600, 70, 21, k[2], 1.2, (46, 120)) + niebla(1520, 300)
    s += capa(1760, 80, 34, k[3], 1.1, (74, 210)) + niebla(1700, 320)
    s += capa(1930, 70, 47, k[4], 1.3, (112, 330)) + capa(2120, 60, 58, k[5], 1, (170, 440))
    if noche:
        return s + vuela(545, 545, 1.95)
    rama = f'stroke="{g.RAMA["claro"]}" stroke-linecap="round" fill="none"'
    s += (f'<path d="M-40 1600C300 1530 700 1500 1240 1560" stroke-width="34" {rama}/>'
          f'<path d="M860 1520C980 1460 1080 1430 1170 1370" stroke-width="20" {rama}/>')
    s += hojas(((1170, 1372, 35), (1100, 1412, -30), (1238, 1560, 82), (1110, 1545, -8),
                (1010, 1530, 150), (1160, 1552, 140), (250, 1545, -20), (130, 1575, 160)), k[4])
    return s + posada(330, 1010, 3.1, False)


def luna(noche):
    """La luna enorme asomando detrás de una loma, y la lechuza en una rama."""
    s, k = cielo("luna", noche)
    s += halo(1160, 1180, 1500) + astro_luna(1160, 1180, 800, "azul" if noche else "plateada")
    s += capa(1800, 60, 5, k[0], .8) + niebla(1720, 300) + capa(1930, 50, 16, k[1], .9) + capa(2060, 40, 27, k[2], .7)
    color = g.RAMA["oscuro" if noche else "claro"]
    trazo = f'stroke="{color}" stroke-linecap="round" fill="none"'
    s += (f'<path d="M-40 1390C300 1440 760 1450 1500 1330" stroke-width="40" {trazo}/>'
          f'<path d="M1050 1418C1190 1370 1290 1290 1370 1180" stroke-width="22" {trazo}/>'
          f'<path d="M300 1425C250 1500 230 1560 220 1640" stroke-width="20" {trazo}/>')
    s += hojas(((1370, 1182, 25), (1300, 1275, -35), (1500, 1330, 70), (1390, 1350, 160), (1270, 1378, 10),
                (220, 1640, 185), (240, 1560, 115), (120, 1412, 15)), "#4d7a63" if noche else "#5d8a6a")
    return s + posada(330, 640, 4.6, noche)


def picos(y, alto, semilla, color, paso):
    """Montañas de roca, de puntas rectas."""
    r = random.Random(semilla)
    xs, x = [], -300
    while x < W + 600:
        xs.append(x)
        x += paso * r.uniform(.6, 1.3)
    cimas = [(x, y - alto * r.uniform(.45, 1)) for x in xs]
    valles = [((a[0] + b[0]) / 2, y - alto * r.uniform(.12, .3)) for a, b in zip(cimas, cimas[1:])]
    d = f"M{cimas[0][0]:.0f} {H}"
    for i, c in enumerate(cimas):
        d += f"L{c[0]:.0f} {c[1]:.0f}" + (f"L{valles[i][0]:.0f} {valles[i][1]:.0f}" if i < len(valles) else "")
    return f'<path d="{d}L{cimas[-1][0]:.0f} {H}Z" fill="{color}"/>'


def lago(noche):
    """Montañas y un lago con el reflejo del sol o de la luna; la lechuza cruza el valle."""
    s, k = cielo("lago", noche)
    x, y, orilla = 1290, 760 if noche else 1010, 1500
    s += halo(x, y, 1000)
    s += astro_luna(x, y, 170) if noche else g.circulo(x, y, 180, "#fff3da")
    s += picos(1420, 760, 8, k[0], 620) + niebla(1000, 420)
    s += picos(1480, 640, 21, k[1], 560) + niebla(1150, 340) + picos(1500, 430, 33, k[2], 470)
    s += capa(orilla - 4, 8, 12, k[3], 1, (52, 130))
    agua = COLORES["lago"][noche][0].split()
    s += f'<defs>{degradado("a", ((0, agua[3] if not noche else agua[2], 1), (1, k[3], 1)))}</defs>'
    s += f'<rect y="{orilla}" width="{W}" height="{H - orilla}" fill="url(#a)"/>'
    r = random.Random(6)
    brillo = "#fff3da" if not noche else "#f3e2b9"
    for i in range(15):         # el reflejo: trazos cada vez más anchos y separados
        yy, medio = orilla + 24 + i * i * 2.4 + i * 8, 60 + i * 13 * r.uniform(.6, 1.3)
        s += (f'<rect x="{x - medio + r.uniform(-24, 24):.0f}" y="{yy:.0f}" width="{2 * medio:.0f}" height="{8 + i * .7:.0f}" '
              f'rx="6" fill="{brillo}" opacity="{.75 - i * .035:.2f}"/>')
    for i in range(26):
        s += (f'<rect x="{r.uniform(0, W):.0f}" y="{r.uniform(orilla + 40, 2000):.0f}" width="{r.uniform(90, 330):.0f}" '
              f'height="5" rx="2.5" fill="{agua[1] if not noche else agua[3]}" opacity=".28"/>')
    s += capa(2110, 50, 58, k[4], 1.2, (150, 430))
    return s + vuela(430, 560, 2.5, 6)


def torre(noche):
    """Una casa con torre en la loma. La lechuza vive en la torre: de día duerme en la ventana y de noche sale volando."""
    s, k = cielo("torre", noche)
    if noche:
        s += halo(1720, 560, 800) + astro_luna(1720, 560, 200)
    else:
        s += halo(2500, 1240, 1000) + g.circulo(2500, 1240, 180, "#fff4dc")
    s += capa(1330, 90, 13, k[0], .9) + niebla(1240, 320) + capa(1480, 90, 24, k[1], 1.1) + niebla(1420, 300)
    s += capa(1620, 70, 35, k[2], 1, (30, 60)) + niebla(1560, 260)
    pared, sombra, teja, hueco = (("#5c6482", "#474f6c", "#7a4a3f", "#10182b") if noche else
                                  ("#f0dfc0", "#d6bf98", "#b9693f", "#4b3a35"))
    luz = "#f6c86e" if noche else "#7d6450"
    alta = (f'<rect x="560" y="820" width="330" height="1000" fill="{pared}"/><rect x="790" y="820" width="100" height="1000" fill="{sombra}"/>'
             f'<path d="M520 830L725 610L930 830Z" fill="{teja}"/><rect x="530" y="820" width="390" height="26" fill="{sombra}"/>'
             f'<rect x="545" y="1240" width="360" height="22" fill="{sombra}"/>'
             f'<path d="M725 615V520" stroke="{hueco}" stroke-width="12" stroke-linecap="round"/>'
             f'<path d="M660 520H775M775 520L740 500V540ZM660 520L682 502V538Z" fill="{hueco}" stroke="{hueco}" '
             'stroke-width="10" stroke-linejoin="round" stroke-linecap="round"/>'
             f'<path d="M610 1200V1010A85 85 0 0 1 780 1010V1200Z" fill="{hueco}"/>'
             f'<path d="M680 1420V1370A25 25 0 0 1 730 1370V1420Z" fill="{luz}"/>')
    nave = (f'<path d="M880 1420H1420V1840H880Z" fill="{pared}"/><path d="M860 1430L920 1290H1400L1460 1430Z" fill="{teja}"/>'
            f'<rect x="880" y="1430" width="540" height="20" fill="{sombra}"/>'
            + "".join(f'<path d="M{x} 1620V1550A32 32 0 0 1 {x + 64} 1550V1620Z" fill="{luz}"/>' for x in (980, 1120, 1260)))
    s += alta + nave
    s += "".join(f'<path d="M{x} {y}C{x - w} {y - h * .3:.0f} {x - w * .7:.0f} {y - h * .8:.0f} {x} {y - h}'
                 f'C{x + w * .7:.0f} {y - h * .8:.0f} {x + w} {y - h * .3:.0f} {x} {y}Z" fill="{k[4]}"/>'
                 for x, y, w, h in ((330, 1850, 75, 640), (440, 1850, 60, 470), (1560, 1850, 70, 560), (1680, 1850, 55, 400)))
    s += capa(1800, 50, 46, k[3], .8) + capa(1960, 50, 57, k[4], .9)
    if noche:
        return s + vuela(1010, 760, 2.2, 8)
    # solo asoma medio cuerpo: el alféizar tapa el resto
    s += posada(695 - 98 * 1.35, 978, 1.35, False)
    return s + f'<rect x="560" y="1200" width="230" height="40" fill="{pared}"/>'


ESCENAS = {"bosque": bosque, "luna": luna, "lago": lago, "torre": torre}

if __name__ == "__main__":
    for nombre, escena in ESCENAS.items():
        for modo, noche in (("claro", False), ("oscuro", True)):
            dibujo = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}">{escena(noche)}</svg>'
            subprocess.run(["rsvg-convert", "-w", str(W), "-o", f"{SALIDA}/oliba-{nombre}-{modo}.png"],
                           input=dibujo.encode(), check=True)
