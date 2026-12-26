import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'base.py')).read())
sys.path.insert(0,D); from terreno import fbm
r=np.random.default_rng(8)
S=(.27,.90,.36) if not NOCHE else (-.28,.86,.44)
if not NOCHE: mundo(cenit=lin('#6fa3d6'),medio=lin('#b9d3e2'),horiz=lin('#fff0d6'),halo=lin('#ffd08a'),sol=S,foco=30.,fuerza=.9); luz(S,30,(1,.86,.64),.8); esc.view_settings.exposure=.8
else: mundo(cenit=lin('#0d1a30'),medio=lin('#1d3152'),horiz=lin('#3a557f'),halo=lin('#8fb0e0'),sol=S,foco=30.,fuerza=.75); luz(S,14,(.62,.78,1),.8); esc.view_settings.exposure=.45
f=lambda X,Y: fbm(X*.045,Y*.045,5,5)*2.2+.0035*np.clip(Y-14,0,None)**1.5+.05*np.abs(X)
Y,X=np.mgrid[-8:150:700j,-75:75:700j]; Z=f(X,Y)+fbm(X*.6,Y*.6,9,4)*.12
k=np.clip(fbm(X*.25,Y*.25,33,5)*1.8+.5,0,1)[...,None]; col=np.array(lin('#4c6a28'))*k+np.array(lin('#4a3a28'))*(1-k)
rejilla(X,Y,Z,material('suelo',attr='col',bump=.12,bescala=3,nieb=False),col)
cor=material('corteza',color=lin('#4b3b30'),bump=.07,bescala=5,fino=.02,nieb=False); hoja=[material('h%d'%i,color=lin(c),rug=.8,brillo=.1,nieb=False) for i,c in enumerate(('#3f6b33','#557a36','#2f5a35'))]
# un pino grande: tronco con ramas secas abajo y copa de ramas con agujas
def pino(s):
    q=np.random.default_rng(s); V=[];F=[]; n=12; A=30.
    def tubo(p0,p1,r0,r1,m=6):
        p0,p1=np.array(p0,float),np.array(p1,float); d=(p1-p0)/np.linalg.norm(p1-p0); u=np.cross(d,(0,0,1) if abs(d[2])<.9 else (1,0,0)); u/=np.linalg.norm(u); w=np.cross(d,u); b=len(V)
        for p,R in ((p0,r0),(p1,r1)):
            for j in range(m): a=j*6.283/m; V.append(p+R*(math.cos(a)*u+math.sin(a)*w))
        for j in range(m): F.append((b+j,b+(j+1)%m,b+m+(j+1)%m,b+m+j))
    x=y=0.; px=(0,0,-1.)
    for i in range(n):
        z=(i+1)/n*A; x+=q.normal()*.06; y+=q.normal()*.06; g=lambda t:.36*(1-t)**.8+.02+(.22 if t<.01 else 0); tubo(px,(x,y,z),g(i/n),g((i+1)/n),12); px=(x,y,z)
    H=[];HF=[]
    for i in range(110):
        z=2.6+(A-3)*(i/110)**.9; t=z/A; viva=z>8+q.uniform(-1.5,2); a=q.uniform(0,6.283); L=(3.9*(1-t)**.7+.3)*q.uniform(.6,1.15) if viva else q.uniform(.3,1.9)
        d=np.array((math.cos(a),math.sin(a),-.18 if viva else q.uniform(-.25,.2))); p1=np.array((0,0,z))+d*L; tubo((0,0,z),p1,.035 if viva else .022,.006,4)
        if viva:
            for _ in range(int(170*L/3)+30):
                u=q.uniform(.25,1.05); c=np.array((0,0,z))+d*L*u; b=q.uniform(-1,1); lat=np.array((-d[1],d[0],0)); e=c+lat*b*(1.15-u)*.85+np.array((0,0,-abs(b)*.35-.12)); an=(d+lat*b)*.10+np.array((0,0,.05)); w=len(H)
                per=np.cross(e-c+1e-3,(0,0,1)); per/=np.linalg.norm(per)+1e-6
                H+= [c,c+(e-c)*.5+per*.022,e+an,c+(e-c)*.5-per*.022]; HF.append((w,w+1,w+2,w+3))
    b=len(V); V+=H; ob=malla('pino%d'%s,V,F+[tuple(b+i for i in f_) for f_ in HF],None,False); me=ob.data; me.materials.append(cor); me.materials.append(hoja[s%3]); me.polygons.foreach_set('material_index',np.r_[np.zeros(len(F),np.int32),np.ones(len(HF),np.int32)]); me.update(); return ob
P=[]
for _ in range(20000):
    y=r.uniform(8,120); x=r.uniform(-.75,.75)*(y+6); claro=abs(x-(.22*y+.8*math.sin(y*.08)))<3.2+.03*y
    if claro or any((x-a)**2+(y-b)**2<(4.6+.012*y)**2 for a,b in P): continue
    P.append((x,y))
P=np.array(P); print('pinos',len(P)); z=f(P[:,0],P[:,1])
for k in range(6):
    s=np.arange(len(P))%6==k; reparte(pino(k),np.c_[P,z][s],r.uniform(.75,1.15,s.sum()),r)
# helechos y arbolillos
n=9000; yy=r.uniform(2.5,70,n); xx=r.uniform(-.75,.75,n)*(yy+4); ok=fbm(xx*.2,yy*.2,77,3)>-.05; xx,yy=xx[ok],yy[ok]
V=[];F=[]
for i in range(11):
    a=i*.571*2; d=np.array((math.cos(a),math.sin(a),0)); la=np.array((-d[1],d[0],0)); pp=[d*u+np.array((0,0,1.15*u-1.05*u*u)) for u in np.linspace(.05,1,9)]
    for j in range(8):
        w=.17*math.sin((j+.6)/8.6*3.14)
        for sg in (1,-1): b=len(V); V+=[pp[j],pp[j+1],pp[j]+la*sg*w+(d*.10)-np.array((0,0,.04))]; F.append((b,b+1,b+2))
hel=malla('helecho',V,F,hoja[1],False); reparte(hel,np.c_[xx,yy,f(xx,yy)-.02],r.uniform(.35,.95,len(xx)),r)
q=r.integers(0,len(xx),60); ab=abeto(hoja[0],3,16,11); reparte(ab,np.c_[xx[q],yy[q]+6,f(xx[q],yy[q]+6)-.05],r.uniform(1.2,4.2,60),r)
# rama y lechuza
def bola(c,s,col,rug=.9,nom='b'):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=40,ring_count=24,location=c); o=bpy.context.object; o.scale=s; bpy.ops.object.shade_smooth(); o.data.materials.append(material(nom,color=lin(col),rug=rug,nieb=False,bump=.01 if rug>.5 else 0,bescala=40)); return o
exec(open(D+'lechuza.py').read())
# niebla con luz dentro
m=bpy.data.materials.new('aire'); m.use_nodes=True; nt=m.node_tree; nt.nodes.clear(); v=nt.nodes.new('ShaderNodeVolumeScatter'); v.inputs['Density'].default_value=.0085; v.inputs['Anisotropy'].default_value=.55; v.inputs['Color'].default_value=(.97,.97,.97,1); o=nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(v.outputs[0],o.inputs['Volume'])
V=[(sx,sy,z_) for z_ in (-12,34) for sx,sy in ((-130,-20),(130,-20),(130,170),(-130,170))]; malla('aire',V,[(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],m,False)
cy.volume_bounces=2; cy.max_bounces=5; cy.sample_clamp_indirect=4
cz=float(f(np.array([0.]),np.array([0.]))[0]); cam=camara((0,0,cz+1.9),(2.6,30,cz+5.8),26)
bpy.ops.render.render(write_still=True)
