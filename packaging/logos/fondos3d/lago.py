import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'base.py')).read())
sys.path.insert(0,D)
h=np.load(D+'lago.npy'); h=np.where(h>.9,.9+(h-.9)*.72,h); N=h.shape[0]; E=10.
y,x=np.mgrid[0:14:N*1j,-7:7:N*1j]
gy,gx=np.gradient(h,14/(N-1)); pend=np.hypot(gx,gy)
S=(-.80,-.12,.36) if not NOCHE else (-.80,.22,.55)
if not NOCHE:
    NIEBLA=dict(dens=.0030,alto=9.,fria=lin('#a9bedb'),calida=lin('#ffdcae'),sol=S,foco=5.,suelo=.018,sueloalto=.55,suelodesde=14.)
    mundo(cenit=lin('#3f7cc0'),medio=lin('#9cc3e6'),horiz=lin('#ffd9b0'),halo=lin('#ffc27a'),sol=S,foco=60.,fuerza=1.7); luz(S,8.5,(1,.70,.42)); esc.view_settings.exposure=.75
else:
    NIEBLA=dict(dens=.0030,alto=9.,fria=lin('#1d3052'),calida=lin('#5d7ba6'),sol=S,foco=5.,suelo=.018,sueloalto=.55,suelodesde=14.)
    mundo(cenit=lin('#0b1426'),medio=lin('#182743'),horiz=lin('#3b5378'),halo=lin('#6c8fc0'),sol=S,foco=60.,estrellas=1.9,fuerza=.95); luz(S,2.6,(.66,.80,1)); esc.view_settings.exposure=1.7
r=np.random.default_rng(3)
from numpy import clip
ru=np.load(D+'ruidolago.npy')
roca=np.array(lin('#8d867e')); roca2=np.array(lin('#5f5b5c')); hier=np.array(lin('#4f6236')); nieve=np.array((.86,.9,.95)); tierra=np.array(lin('#7a6a4a'))
k=clip(ru*1.6+.5+.35*np.sin(h*70+ru*9),0,1)[...,None]; col=roca*k+roca2*(1-k)
g=clip((1.0-pend+ru*.5)*2.2,0,1)*clip((1.55-h+ru*.5)*2,0,1); g=g[...,None]; col=col*(1-g)+(hier*(1-k*.45)+tierra*k*.45)*g
n=clip((h-1.12+ru*.5)*2.6,0,1)*clip((2.1-pend+ru*.6)*2.0,0,1); n=n[...,None]; col=col*(1-n)+nieve*n
suelo=material('suelo',attr='col',bump=.20,bescala=1.3,fino=.09); rejilla(x*E,y*E,h*E,suelo,col)
# agua
m=material('agua',color=(.012,.03,.035) if not NOCHE else (.004,.008,.014),rug=.035,brillo=.8,bump=.010,bescala=.9)
malla('agua',[(-70,-20,0),(70,-20,0),(70,140,0),(-70,140,0)],[(0,1,2,3)],m,False)
# abetos
cam=camara((-3.6,1.5,2.1),(3.2,100,9.5),30,(0,.07))
P=np.stack([x,y,h],-1).reshape(-1,3); n=600000 
i=r.integers(0,N-1,n*3); j=r.integers(0,N-1,n*3); u=r.random(n*3); v=r.random(n*3)
H=h[i,j]*(1-u)*(1-v)+h[i,j+1]*u*(1-v)+h[i+1,j]*(1-u)*v+h[i+1,j+1]*u*v; X=-7+(j+u)*14/(N-1); Y=(i+v)*14/(N-1)
q=ru[i,j]; ok=(H>.012)&(pend[i,j]<1.25+q*.5)&(H<1.25+q*.7)&(r.random(n*3)<clip(q*2.6+1.0,.1,1)); cx,cy2=cam.location.x/E,cam.location.y/E
dx,dy=X-cx,Y-cy2; dist=np.hypot(dx,dy); ok&=(dy>0)&(np.abs(dx)<dy*.78+.05)&(dist>.16)&(dist<9)
H,X,Y,dist=H[ok],X[ok],Y[ok],dist[ok]; print('arboles',len(H))
T=.30*r.uniform(.55,1.25,len(H))*np.clip(1.25-H*.55,.4,1.1)
ma=[material('abeto%d'%i,color=lin(c),rug=1,brillo=.05) for i,c in enumerate(('#2f4a35','#3b5636','#28402f'))]
for t in range(6):
    s=np.arange(len(H))%6==t; a=abeto(ma[t%3],t); reparte(a,np.stack([X*E,Y*E,H*E-.02],-1)[s],T[s],r)
if NOCHE: luna(cam,(-.215,1,.335),.040)
bpy.ops.render.render(write_still=True)
