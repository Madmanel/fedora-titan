import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'base.py')).read())
sys.path.insert(0,D); from numpy import clip
h=np.load(D+'nubes.npy'); h=np.where(h>1.7,1.7+(h-1.7)*.8,h); N=h.shape[0]; E=10.; y,x=np.mgrid[0:24:N*1j,-12:12:N*1j]; gy,gx=np.gradient(h,24/(N-1)); pend=np.hypot(gx,gy); ru=np.load(D+'ruidonubes.npy')
NIV=1.12
S=(-.85,.10,.30) if not NOCHE else (-.65,.62,.42)
if not NOCHE:
    NIEBLA=dict(dens=.0026,alto=14.,base=NIV*E,fria=lin('#c3b6cf'),calida=lin('#ffd0a0'),sol=S,foco=4.)
    mundo(cenit=lin('#3f76c2'),medio=lin('#a9bfe8'),horiz=lin('#ffc48c'),halo=lin('#ffb070'),sol=S,foco=90.,fuerza=1.6); luz(S,11,(1,.68,.42),2); esc.view_settings.exposure=.55
else:
    NIEBLA=dict(dens=.0050,alto=14.,base=NIV*E,fria=lin('#20304f'),calida=lin('#4a6592'),sol=S,foco=4.)
    mundo(cenit=lin('#0a1326'),medio=lin('#182845'),horiz=lin('#33496f'),halo=lin('#6b8bc0'),sol=S,foco=60.,estrellas=1.9,fuerza=1.); luz(S,1.7,(.60,.76,1),2); esc.view_settings.exposure=1.0
roca=np.array(lin('#6f6a70')); roca2=np.array(lin('#474650')); nieve=np.array((.86,.9,.96)); k=clip(ru*1.6+.5,0,1)[...,None]; col=roca*k+roca2*(1-k)
n=clip((h-.9+ru*.5)*2,0,1)*clip((1.75-pend+ru*.8)*2.0,0,1); n=n[...,None]; col=col*(1-n)+nieve*n
rejilla(x*E,y*E,h*E,material('suelo',attr='col',bump=.20,bescala=1.1,fino=.09),col)
m=bpy.data.materials.new('nube'); m.use_nodes=True; nt=m.node_tree; nt.nodes.clear()
q=guion(nt,'nube.osl',nivel=NIV*E,dens=5.); v=nt.nodes.new('ShaderNodeVolumeScatter'); v.inputs['Color'].default_value=(.985,.985,.99,1); v.inputs['Anisotropy'].default_value=.35
nt.links.new(q.outputs['C'],v.inputs['Density']); o=nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(v.outputs[0],o.inputs['Volume'])
z0,z1=NIV*E-3.5,NIV*E+2.6; V=[(sx*230,sy,z) for z in (z0,z1) for sx,sy in ((-1,-30),(1,-30),(1,420),(-1,420))]
malla('nubes',V,[(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],m,False)
malla('tapa',[(-900,-60,z0-.05),(900,-60,z0-.05),(900,1500,z0-.05),(-900,1500,z0-.05)],[(0,1,2,3)],material('tapa',color=(.8,.8,.85)),False)
cy.volume_bounces=6; cy.max_bounces=8
for a_,v_ in (('volume_biased',True),('volume_step_rate',.5),('volume_max_steps',400)):
    try: setattr(cy,a_,v_)
    except Exception as e: print(e)
cam=camara((0,-2,1.75*E),(9,100,1.66*E),32)
if NOCHE: luna(cam,(-.04,1,.235),.040)
bpy.ops.render.render(write_still=True)
