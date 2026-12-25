# mide unos 55 cm; mira a la cámara
cz=float(f(np.array([0.]),np.array([0.]))[0]); O=np.array((-1.05,6.2,cz+3.05))
def tubo3(pts,rs,mat):
    V=[];F=[]
    for k,(p,R) in enumerate(zip(pts,rs)):
        for j in range(10): a=j*.6283; V.append((p[0],p[1]+R*math.cos(a),p[2]+R*math.sin(a)))
        if k: b=(k-1)*10; F+=[(b+j,b+(j+1)%10,b+10+(j+1)%10,b+10+j) for j in range(10)]
    malla('rama',V,F,mat)
xs=np.linspace(-3.6,1.9,16); tubo3([(O[0]+x,O[1]+.08+.05*math.sin(x*2.1),O[2]-.055+.05*math.sin(x*1.3+.4)-.05*0) for x in xs],np.linspace(.085,.018,16),cor)
def b(x,y,z,sx,sy,sz,c,rug=.9,rot=(0,0,0)):
    o=bola((O[0]+x,O[1]+y,O[2]+z+.02),(sx,sy,sz),c,rug); o.rotation_euler=rot; return o
crema,blanco,pardo,osc='#e9d3ac','#fbf3e4','#a9713c','#2a201c'
b(0,.02,.21,.135,.12,.215,crema); b(0,.05,.20,.150,.115,.205,pardo)        # cuerpo y espalda
b(.125,.03,.18,.050,.10,.185,pardo,rot=(0,-.12,0)); b(-.125,.03,.18,.050,.10,.185,pardo,rot=(0,.12,0))
b(0,.02,.455,.135,.115,.118,pardo)                                          # cabeza
for s in (-1,1):
    b(s*.056,-.062,.448,.072,.045,.080,blanco,rot=(0,s*.18,0))
    if NOCHE: b(s*.054,-.098,.455,.027,.016,.030,'#0c0a0a',.12); b(s*.054+.009,-.113,.466,.006,.004,.006,'#ffffff',.3)
    else:
        P_=[(s*.054+.030*math.cos(a),-.108,.452-.020*math.sin(a)) for a in np.linspace(.25,2.89,9)]
        for p in P_: b(*p,.0055,.004,.0055,osc)
b(0,-.108,.425,.012,.014,.026,'#d9a05a',.5)
for x,z,rr in ((-.045,.555,.35),(0,.565,0),(.045,.555,-.35),(-.085,.535,.7),(.085,.535,-.7)): b(x,-.055,z-.012,.024,.030,.045,pardo,rot=(.5,-rr,0))   # flequillo
for x in (-.05,.05): b(x,-.05,.0,.028,.035,.018,'#c99a5b')
g_=np.random.default_rng(2)
for _ in range(16): x,z=g_.uniform(-.08,.08),g_.uniform(.09,.31); b(x,-.12*math.sqrt(max(.05,1-(x/.135)**2-((z-.21)/.215)**2))+.022,z,.006,.006,.009,'#8a5a30')
