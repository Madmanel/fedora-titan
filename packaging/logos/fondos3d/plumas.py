import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'base.py')).read())
r=np.random.default_rng(5)
if not NOCHE: PAL=dict(base='#f4e6cd',punta='#d09a58',barra='#8a5a34',gota='#fff8ea',ojo='#3a2a24',asta='#f7ead2',gris='#93a0b3')
else: PAL=dict(base='#27395c',punta='#152341',barra='#0a1226',gota='#e9c987',ojo='#060a14',asta='#5f78a6',gris='#3f5a8a')
PAL={k:np.array(lin(v)) for k,v in PAL.items()}
def pluma(s,tono):
    q=np.random.default_rng(s); n,m=230,130; t,u=np.mgrid[0:1:n*1j,-1:1:m*1j]      # t: de la base a la punta
    an=.225*np.clip(t/.45,0,1)**.55*np.where(t>.70,np.sqrt(np.clip(1-((t-.70)/.30)**2,0,1)),1)+1e-3
    x=u*an; y=-t-.05*np.abs(u)*0; 
    fase=(t*1.0-np.abs(u)*an*1.25/1)*2*np.pi*62; fl=np.sin(fase+q.uniform(0,6)); borde=np.clip((np.abs(u)-.55)/.45,0,1)
    z=.075*np.sin(t*np.pi*.9)-.17*(x/.23)**2*.35+.0026*fl*(1-np.exp(-np.abs(x)*60))+.007*np.exp(-(x/.0065)**2)+.004*np.sin(t*23+np.sign(u)*2+q.uniform(0,6))*borde
    y=y+.006*fl*borde
    k=np.clip(t*1.25-.15+.10*np.sin(9*u),0,1)[...,None]; b=PAL['base'] if tono<.5 else PAL['base']*.55+PAL['gris']*.45; col=b*(1-k)+PAL['punta']*k
    if tono>=.5: col=col*.55+PAL['gris']*.45
    bar=np.clip(np.sin((t-np.abs(x)*.5)*2*np.pi*5.2+.5)*3-1.9,0,1)*np.clip((t-.30)*4,0,1)*np.clip(1.0-np.abs(u)**6,0,1)*.55; col=col*(1-bar[...,None])+PAL['barra']*bar[...,None]
    mo=(.5+.5*np.sin(x*260+np.sin(t*90)*2)*np.sin(t*210+x*70)); col=col*(1-.13*mo[...,None])
    d=np.hypot(x/(.026*np.clip((t-.79)/.09,.05,1)),(t-.875)/.05); g=np.clip((1.35-d)*4,0,1)[...,None]; col=col*(1-g)+PAL['ojo']*g; g=np.clip((.88-d)*5,0,1)[...,None]; col=col*(1-g)+PAL['gota']*g
    a=np.clip(1.6-np.abs(x)/.0045,0,1)[...,None]*np.clip((.97-t)*12,0,1)[...,None]; col=col*(1-a)+PAL['asta']*a; col*=(1+.10*fl)[...,None]
    o=rejilla(x,y,z,mat,col); return o
mat=material('pluma',attr='col',rug=.55,brillo=.35,nieb=False)
nt=mat.node_tree; b_=[n for n in nt.nodes if n.type=='BSDF_PRINCIPLED'][0]; b_.inputs['Sheen Weight'].default_value=.35; b_.inputs['Subsurface Weight'].default_value=0
mod=[pluma(i,(i%2)) for i in range(10)]
for o in mod: o.hide_render=True
sup=lambda x,y: .42*math.sin(x*.85+y*.35+.6)+.26*math.sin(y*1.05-x*.42+2.)
for fila in range(-9,17):
    for c_ in range(-17,18):
        x=(c_+(fila%2)*.5)*.30+r.normal()*.018; y=fila*.29+r.normal()*.02+.10*math.sin(x*1.1); z=sup(x,y)
        n=Vector((-(sup(x+.01,y)-z)/.01,-(sup(x,y+.01)-z)/.01,1)).normalized(); i=r.integers(0,5)*2+(1 if r.random()<.5+.45*math.sin(x*.9+y*.8) else 0)
        o=bpy.data.objects.new('p',mod[i].data); esc.collection.objects.link(o)
        from mathutils import Matrix
        gz=r.normal()*.07+.16*math.sin(x*.7+.4*y); tilt=.20+r.normal()*.03
        o.matrix_world=Matrix.Translation((x,y,z+.0))@Vector((0,0,1)).rotation_difference(n).to_matrix().to_4x4()@Matrix.Rotation(gz,4,'Z')@Matrix.Rotation(-tilt,4,'X')@Matrix.Scale(r.uniform(.94,1.08),4)
if not NOCHE: mundo(cenit=lin('#9fc0ea'),medio=lin('#c9d8ee'),horiz=lin('#ffe2bd'),halo=lin('#ffd9a0'),sol=(-.7,.5,.4),foco=6.,fuerza=.55); luz((-.72,.55,.42),4.2,(1,.83,.62),4); esc.view_settings.exposure=.95
else: mundo(cenit=lin('#22406f'),medio=lin('#1a3058'),horiz=lin('#142443'),halo=lin('#7fa4e0'),sol=(-.7,.5,.4),foco=6.,fuerza=.7); luz((-.72,.55,.42),3.4,(.72,.84,1),4); esc.view_settings.exposure=.7
cam=camara((.2,-3.6,4.0),(.1,.25,0),46); cam.data.dof.use_dof=True; cam.data.dof.focus_distance=5.4; cam.data.dof.aperture_fstop=.9
bpy.ops.render.render(write_still=True)
