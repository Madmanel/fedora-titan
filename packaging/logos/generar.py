#!/usr/bin/env python3
"""Genera los SVG del logo de Linux Titan. Geometría dibujada a mano; sin
máscaras ni recortes, para que QtSvg y librsvg los pinten igual."""
import math, os, sys
OUT = sys.argv[1] if len(sys.argv) > 1 else 'svg'
os.makedirs(OUT+'/anim', exist_ok=True)
f = lambda n: ('%.2f' % n).rstrip('0').rstrip('.')
P = lambda p: f'{f(p[0])} {f(p[1])}'

class Elipse:
    def __init__(s, cx, cy, a, b, ang=0): s.cx, s.cy, s.a, s.b, s.ang = cx, cy, a, b, ang
    def p(s, t):
        th = math.radians(s.ang); x, y = s.a*math.cos(t), s.b*math.sin(t)
        return (s.cx+x*math.cos(th)-y*math.sin(th), s.cy+x*math.sin(th)+y*math.cos(th))
    def arco(s, t0, t1):
        """Comando A desde donde esté el lápiz hasta t1 (t crece en sentido horario)."""
        return f'A{f(s.a)} {f(s.b)} {f(s.ang)} {int(abs(t1-t0) > math.pi)} {int(t1 > t0)} {P(s.p(t1))}'
    def entera(s):
        return f'M{P(s.p(0))}{s.arco(0, math.pi)}{s.arco(math.pi, 2*math.pi)}Z'
    def cortes(s, circ):
        """Valores de t en los que cruza un círculo, en [0, 2pi)."""
        g = lambda t: math.hypot(s.p(t)[0]-circ.cx, s.p(t)[1]-circ.cy)-circ.a
        r, N = [], 1440
        for i in range(N):
            a, b = 2*math.pi*i/N, 2*math.pi*(i+1)/N
            if (g(a) < 0) != (g(b) < 0):
                for _ in range(50):
                    m = (a+b)/2
                    if (g(a) < 0) != (g(m) < 0): b = m
                    else: a = m
                r.append(a)
        return r
def ang(c, p): return math.atan2(p[1]-c.cy, p[0]-c.cx) % (2*math.pi)
def borde(c, p):
    t = ang(c, p); return c.p(t), t
def grad(id, p0, p1, cols, pos=None):
    pos = pos or [i/(len(cols)-1) for i in range(len(cols))]
    return (f'<linearGradient id="{id}" gradientUnits="userSpaceOnUse" x1="{f(p0[0])}" y1="{f(p0[1])}" x2="{f(p1[0])}" y2="{f(p1[1])}">'
            + ''.join(f'<stop offset="{f(o)}" stop-color="{c}"/>' for o, c in zip(pos, cols)) + '</linearGradient>')

# ---------- Símbolo completo ----------
DISCO = Elipse(760, 408, 293, 293)
EXT = Elipse(810, 405.5, 526, 100, -20.4)
INT = Elipse(804, 402.2, 515, 82.5, -21.2)
LUNA = Elipse(1149.5, 206.5, 54, 54)
CURVAS = [((480,330),(640,290),(760,160),(908,155)),
          ((469,455),(560,365),(820,240),(1010,253)),
          ((496,535),(560,445),(860,325),(1048,357))]
def bandas():
    """Cada banda va de su curva a la siguiente, con 1,5 px de solape."""
    cs = []
    for a, b, c, d in CURVAS:
        (a, ta), (d, td) = borde(DISCO, a), borde(DISCO, d); cs.append((a, b, c, d, ta, td))
    r = []
    for i in range(4):
        s = ''
        if i == 0:
            a, b, c, d, ta, td = cs[0]
            td = borde(DISCO, (d[0], d[1]+2))[1]
            s = f'M{P(a)}{DISCO.arco(ta, td if td > ta else td+2*math.pi)}'
        else:
            a, b, c, d, ta, td = cs[i-1]; s = f'M{P(a)}C{P(b)} {P(c)} {P(d)}'
        if i == 3:
            s += DISCO.arco(td-2*math.pi if td > ta else td, ta) + 'Z'
        else:
            a2, b2, c2, d2, ta2, td2 = cs[i]; k = 2; td2 = borde(DISCO, (d2[0], d2[1]+k))[1]
            if i: s += DISCO.arco(td, td2 if td2 > td else td2+2*math.pi)
            q = lambda p: (p[0], p[1]+k)
            fin, tf = borde(DISCO, q(a2))
            s += f'C{P(q(c2))} {P(q(b2))} {P(fin)}'
            if i: s += DISCO.arco(tf, ta)
            s += 'Z'
        r.append(s)
    return r
def anillo(delante):
    if delante: return f'M{P(EXT.p(math.pi))}{EXT.arco(math.pi,0)}L{P(INT.p(0))}{INT.arco(0,math.pi)}Z'
    a, b = math.pi-.06, 2*math.pi+.06          # se mete un poco bajo la mitad delantera
    return f'M{P(EXT.p(a))}{EXT.arco(a,b)}L{P(INT.p(b))}{INT.arco(b,a)}Z'
TONOS = {
 'oscuro': dict(b1=['#fdeac1','#f8d9a6','#f2cc95','#e6ba83','#cc9b6b'], b2=['#f2ba66','#f4c072','#efb96c','#dca361','#b98050','#744f38'],
   b3=['#3a2a23','#7a4a2a','#af672b','#d47f2c','#e48c2d','#e28b2c','#d7822b','#b86c2a'], b4=['#7f4b25','#5c3923','#3b2922','#26201f','#1d1a1c','#201d20','#322f35','#3f3c42'],
   an=['#cd925c','#e3a650','#fcd186','#fee2a7','#fee8b7','#fde5b5'], at=['#cd925c','#85634a','#44352d','#44352d','#5a4233','#6f523e','#8d745a','#fde5b5'], L='#feecc4', T='#f5a531'),
 'claro': dict(b1=['#fbd999','#f6cb88','#efbd78','#e2ab69','#c98f56'], b2=['#eeae52','#f0b45e','#eaac58','#d6954b','#b3743f','#744f38'],
   b3=['#3a2a23','#7a4a2a','#af672b','#cf7a28','#de8427','#dc8326','#d17b26','#b26526'], b4=['#7f4b25','#5c3923','#3b2922','#26201f','#1d1a1c','#201d20','#322f35','#3f3c42'],
   an=['#a8642a','#c97a22','#e8952c','#f0a63e','#eda03a','#d98a2a'], at=['#a8642a','#8c5a34','#6b4a35','#6b4a35','#7a5338','#8c5a34','#a8642a','#d98a2a'], L='#1f1c1e', T='#d5760f'),
}
def defs(m, tenue=True):
    c = TONOS[m]; return ('<defs>' + grad('b1',(598,140),(790,250),c['b1']) + grad('b2',(479,274),(1005,274),c['b2'])
      + grad('b3',(990,215),(500,535),c['b3']) + grad('b4',(705,370),(945,785),c['b4'],[0,.18,.36,.52,.66,.8,.93,1])
      + grad('an',EXT.p(math.pi),EXT.p(0),c['an'],[.02,.1,.3,.55,.75,.96]) + grad('at',EXT.p(math.pi),EXT.p(0),c['at'],[.02,.09,.16,.68,.78,.86,.91,.96])
      + '<radialGradient id="bo" gradientUnits="userSpaceOnUse" cx="690" cy="340" r="395"><stop offset=".82" stop-color="#57555a" stop-opacity="0"/><stop offset="1" stop-color="#57555a" stop-opacity=".6"/></radialGradient>'
      + defs_luna(sueltas=True) + '</defs>')
def defs_luna(sueltas=False):
    s = grad('lu',(1101,193),(1200,220),['#fab63f','#eb972d','#d67e26','#b96722','#955120','#6f3f1f','#51301d','#3d271c'])
    return s if sueltas else f'<defs>{s}</defs>'
def planeta(): return '<g id="saturno">' + ''.join(f'<path fill="url(#b{i+1})" d="{d}"/>' for i, d in enumerate(bandas())) + f'<path fill="url(#bo)" d="{bandas()[3]}"/></g>'
def luna():
    # el filo iluminado de la derecha: media luna entre el borde y otro círculo
    c2 = Elipse(LUNA.cx-3.5, LUNA.cy+2.5, 54, 54); t = LUNA.cortes(c2)
    a, b = LUNA.p(t[0]), LUNA.p(t[1]); ta, tb = t
    filo = f'M{P(b)}{LUNA.arco(tb, ta+2*math.pi)}{c2.arco(ang(c2,a)+2*math.pi, ang(c2,b))}Z'
    return f'<g id="titan"><path fill="url(#lu)" d="{LUNA.entera()}"/><path fill="#f6a837" d="{filo}"/></g>'
def simbolo(m):
    return (f'<path id="anillo-detras" fill="url(#at)" d="{anillo(False)}"/>' + luna() + planeta() + f'<path id="anillo-delante" fill="url(#an)" d="{anillo(True)}"/>')

# ---------- Letras propias (rejilla: 4 unidades por punto, base en y=523) ----------
def circ(cx, cy, r): return Elipse(cx, cy, r, r).entera()
N = 'M660 192H751V234C785 200 826 184 876 184C966 184 1027 240 1027 336V523H935V340C935 288 904 261 849 261C794 261 751 294 751 346V523H660Z'
LINUX = ['M54 59H151V440H423V523H54Z', 'M485 192H577V523H485Z'+circ(531,103,53), N,
         'M1091 192H1181V370C1181 426 1212 454 1266 454C1320 454 1358 424 1358 372V192H1448V523H1359V481C1326 516 1288 532 1236 532C1148 532 1091 480 1091 392Z',
         'M1493 192H1603L1693 299L1781 192H1890L1749 353L1898 523H1786L1691 411L1595 523H1487L1633 353Z']
TITAN = ['M55 59H477V139H312V523H218V139H55Z', 'M524 192H614V523H524Z'+circ(569.5,103,53),
         'M732 121L820 97V192H930V265H820V395C820 436 838 454 876 454C896 454 912 451 929 445L933 516C910 526 884 531 853 531C776 531 732 492 732 420V265H678V192H732Z',
         'M1002 220C1045 196 1092 184 1146 184C1256 184 1315 236 1315 328V523H1231V487C1200 516 1160 532 1106 532C1028 532 975 490 975 424C975 356 1030 318 1126 318C1164 318 1196 323 1228 332V318C1228 278 1198 258 1140 258C1100 258 1064 267 1026 284ZM1228 389C1198 381 1170 378 1142 378C1092 378 1064 394 1064 422C1064 450 1090 464 1132 464C1186 464 1228 440 1228 408Z']
def letras(x, y, k, cl, ct, hueco=5):
    """Esquina de la L en (x,y); k=1 es el tamaño de la imagen original."""
    e = k/4
    t2 = 1960+hueco*4
    return (f'<g id="linux" fill="{cl}" transform="matrix({e:.5g} 0 0 {e:.5g} {f(x-54*e)} {f(y-59*e)})"><path d="{"".join(LINUX)}"/></g>'
            f'<g id="titan-letras" fill="{ct}" fill-rule="evenodd" transform="matrix({e:.5g} 0 0 {e:.5g} {f(x-54*e+t2*e)} {f(y-59*e)})"><path d="{"".join(TITAN)}"/>'
            f'<path transform="translate(722 0)" d="{N}"/></g>')
ANCHO = lambda k, hueco=5: (1960+hueco*4+1749-54)*k/4

def svg(nombre, vb, cuerpo, titulo='Linux Titan'):
    w, h = vb[2], vb[3]
    open(f'{OUT}/{nombre}.svg', 'w').write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{" ".join(f(v) for v in vb)}" width="{f(w)}" height="{f(h)}">\n<title>{titulo}</title>\n'
        + cuerpo.replace('><', '>\n<') + '\n</svg>\n')

# ---------- Símbolo simplificado, rejilla de 64 ----------
def sencillo(colores, grueso=False):
    """Tres bandas planas, anillo grueso y hueco alrededor del anillo.
    grueso=True es la variante de 16 px: sin bandas y con más anillo."""
    if grueso: D, O, I, L, gap = Elipse(29,36,20,20), Elipse(32,35,32.5,13,-20), Elipse(32,35,32.5,5.2,-20), Elipse(53,12.5,8.5,8.5), 3
    else:      D, O, I, L, gap = Elipse(30,36,19.5,19.5), Elipse(32,36.5,32.5,10.5,-20), Elipse(31.6,35.6,28.4,6.4,-20), Elipse(51.5,12,6.5,6.5), 1.8
    pi = math.pi
    Dg = Elipse(D.cx,D.cy,D.a+gap,D.a+gap)
    # borde de arriba del hueco: por dentro del anillo; de abajo: por fuera
    Ig = Elipse(I.cx,I.cy,I.a-gap*.5,I.b-gap,I.ang); Og = Elipse(O.cx,O.cy,O.a+gap*.5,O.b+gap,O.ang)
    fr = lambda e, c: sorted(t for t in e.cortes(c) if 0 < t < pi)       # delante: [derecha, izquierda]
    bk = lambda e, c: sorted(t for t in e.cortes(c) if pi < t < 2*pi)    # detrás: [izquierda, derecha]
    r = []
    td, ti = fr(Ig, D); pd, pi_ = Ig.p(td), Ig.p(ti)
    arriba = lambda col: f'<path fill="{col}" d="M{P(pi_)}{D.arco(ang(D,pi_), ang(D,pd)+(2*pi if ang(D,pd)<ang(D,pi_) else 0))}{Ig.arco(td,ti)}Z"/>'
    r.append(arriba(colores[0] if not grueso else colores[1]))
    if len(colores) > 3 and not grueso:                       # bandas naranja sobre el disco crema
        q1, q2 = borde(D,(10,33)), borde(D,(48,25)); 
        r.append(f'<path fill="{colores[1]}" d="M{P(q1[0])}C20 28 36 20 {P(q2[0])}{D.arco(q2[1]-2*pi if q2[1]>pi else q2[1], ang(D,pd) if ang(D,pd)<pi else ang(D,pd)-2*pi)}{Ig.arco(td,ti)}{D.arco(ang(D,pi_),q1[1])}Z"/>')
    od, oi = fr(Og, D); a, b = Og.p(od), Og.p(oi)
    ta, tb = ang(D,a), ang(D,b)
    if ta > pi: ta -= 2*pi
    r.append(f'<path fill="{colores[2]}" d="M{P(a)}{D.arco(ta,tb)}{Og.arco(oi,od)}Z"/>')
    if grueso:                                                # solo la mitad delantera, acabada en punta
        a, b = O.p(0), O.p(pi)
        r.append(f'<path fill="{colores[3]}" d="M{P(a)}{O.arco(0,pi)}{Elipse(O.cx,O.cy,O.a,5.2,O.ang).arco(pi,0)}Z"/><path fill="{colores[4]}" d="{L.entera()}"/>')
        return ''.join(r)
    oL, oR = bk(O, Dg); iL, iR = bk(I, Dg)
    r.append(f'<path fill="{colores[3]}" d="M{P(O.p(oL))}{O.arco(oL,0)}{O.arco(0,oR-2*pi)}L{P(I.p(iR))}{I.arco(iR-2*pi,0)}{I.arco(0,iL)}Z"/>')
    r.append(f'<path fill="{colores[4]}" d="{L.entera()}"/>')
    return ''.join(r)

if __name__ == '__main__':
    SIM = (290, 95, 1024, 624)
    for m in ('oscuro', 'claro'):
        c = TONOS[m]
        svg(f'simbolo-{m}', SIM, defs(m)+simbolo(m))
        w = ANCHO(1)
        svg(f'logo-vertical-{m}', (270, 75, 1064, 800), defs(m)+simbolo(m)+letras(802-w/2, 735, 1, c['L'], c['T']))
        svg(f'logo-horizontal-{m}', (290, 95, 1024+70+ANCHO(1.9)+20, 624), defs(m)+simbolo(m)+letras(1370, 408-116*1.9/2, 1.9, c['L'], c['T']))
    PEQ = {'oscuro':['#fbdca6','#ee9a34','#a35f2c','#feecc4','#f5a531'], 'claro':['#f3bd6c','#e08a22','#6b4128','#2a2425','#d5760f']}
    for m, cs in PEQ.items():
        svg(f'icono-{m}', (0,2,64,64), sencillo(cs)); svg(f'icono-16-{m}', (0,2,64,64), sencillo(cs, grueso=True))
    # para iconos del sistema: con placa oscura propia, se ve igual sobre claro y sobre oscuro
    for n, fino, k, r in (('icono-placa', False, .8, 14), ('icono-placa-16', True, .86, 12)):
        svg(n, (0,0,64,64), f'<rect width="64" height="64" rx="{r}" fill="#17161b"/><g transform="translate({f(32-32*k)} {f(32-33.5*k)}) scale({k})">{sencillo(PEQ["oscuro"], grueso=fino)}</g>')
    for n, col in (('negro','#1f1c1e'), ('blanco','#ffffff')):
        svg(f'mono-{n}', (0,2,64,64), sencillo([col]*5))
        svg(f'mono-16-{n}', (0,2,64,64), sencillo([col]*5, grueso=True))
        w = ANCHO(1, 18); k = 116/64*1.9
        svg(f'mono-horizontal-{n}', (0,0,64*k+34+w+6,64*k), f'<g transform="scale({k:.5g}) translate(0 -2)">{sencillo([col]*5)}</g>'+letras(64*k+34, 32*k-52, 1, col, col, 18))
    # piezas para la animación: Titan gira entre «anillo» y «saturno»
    d = defs('oscuro')
    svg('anim/anillo', SIM, d+f'<path fill="url(#at)" d="{anillo(False)}"/><path fill="url(#an)" d="{anillo(True)}"/>')
    e = sorted(t for t in EXT.cortes(DISCO) if t < math.pi); n = sorted(t for t in INT.cortes(DISCO) if t < math.pi)
    svg('anim/saturno', SIM, d+planeta()+f'<path fill="url(#an)" d="M{P(EXT.p(e[0]))}{EXT.arco(*e)}L{P(INT.p(n[1]))}{INT.arco(n[1],n[0])}Z"/>')
    svg('anim/titan', (LUNA.cx-58, LUNA.cy-58, 116, 116), defs_luna()+luna())
    svg('anim/letras', (802-ANCHO(1)/2-4, 729, ANCHO(1)+8, 126), letras(802-ANCHO(1)/2, 735, 1, TONOS['oscuro']['L'], TONOS['oscuro']['T']))
