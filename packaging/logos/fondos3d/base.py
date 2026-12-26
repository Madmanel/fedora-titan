try: import OpenImageIO
except Exception as e: print("SIN OIIO",e)
import bpy, numpy as np, math, sys, os
from mathutils import Vector
A=sys.argv[sys.argv.index('--')+1:]; MODO,ANCHO,SPP,SAL=A[0],int(A[1]),int(A[2]),A[3]; NOCHE=MODO=='oscuro'
D=os.path.dirname(os.path.abspath(sys.argv[sys.argv.index('--python')+1]))+'/'
bpy.ops.wm.read_factory_settings(use_empty=True); esc=bpy.context.scene
esc.render.engine='CYCLES'; cy=esc.cycles; cy.device='CPU'
for a in ('shading_system',):
    try: setattr(cy,a,True)
    except Exception as e: print('OSL?',e,[p for p in dir(cy) if 'shad' in p or 'osl' in p])
cy.samples=SPP; esc.render.image_settings.compression=90; cy.use_adaptive_sampling=True; cy.adaptive_threshold=.02; cy.use_denoising=True; cy.max_bounces=5; cy.diffuse_bounces=2; cy.transparent_max_bounces=24
esc.render.resolution_x=ANCHO; esc.render.resolution_y=ANCHO*9//16; esc.render.filepath=SAL
esc.view_settings.view_transform='AgX'
try: esc.view_settings.look='AgX - '+('Base Contrast' if NOCHE else 'Punchy')
except Exception as e: print(e)
def lin(h): h=h.lstrip('#'); return tuple((lambda c:c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4)(int(h[i:i+2],16)/255) for i in (0,2,4))
def guion(nt,f,**k):
    n=nt.nodes.new('ShaderNodeScript'); n.mode='EXTERNAL'; n.filepath=D+f
    if not n.inputs:
        with bpy.context.temp_override(edit_text=None,node=n): 
            try: bpy.ops.node.shader_script_update()
            except Exception as e: print(e)
    for a,v in k.items(): n.inputs[a].default_value = (*v,1) if len(getattr(n.inputs[a],'default_value',0) if hasattr(n.inputs[a].default_value,'__len__') else [])==4 else v
    return n
NIEBLA={}
def material(nombre,color=None,attr=None,rug=.9,emis=None,brillo=.2,bump=0,bescala=8,nieb=True,fino=0):
    m=bpy.data.materials.new(nombre); m.use_nodes=True; nt=m.node_tree; nt.nodes.clear()
    b=nt.nodes.new('ShaderNodeBsdfPrincipled'); b.inputs['Roughness'].default_value=rug; b.inputs['Specular IOR Level'].default_value=brillo
    if color: b.inputs['Base Color'].default_value=(*color,1)
    if attr:
        a=nt.nodes.new('ShaderNodeAttribute'); a.attribute_name=attr; nt.links.new(a.outputs['Color'],b.inputs['Base Color'])
    if bump:
        t=nt.nodes.new('ShaderNodeTexNoise'); t.inputs['Scale'].default_value=bescala; t.inputs['Detail'].default_value=8
        g=nt.nodes.new('ShaderNodeNewGeometry'); nt.links.new(g.outputs['Position'],t.inputs['Vector'])
        u=nt.nodes.new('ShaderNodeBump'); u.inputs['Distance'].default_value=bump; nt.links.new(t.outputs[0],u.inputs['Height']); 
        if fino:
            t2=nt.nodes.new('ShaderNodeTexNoise'); t2.inputs['Scale'].default_value=bescala*5; t2.inputs['Detail'].default_value=10; t2.inputs['Roughness'].default_value=.68; nt.links.new(g.outputs['Position'],t2.inputs['Vector'])
            u2=nt.nodes.new('ShaderNodeBump'); u2.inputs['Distance'].default_value=fino; nt.links.new(t2.outputs[0],u2.inputs['Height']); nt.links.new(u.outputs[0],u2.inputs['Normal']); u=u2
        nt.links.new(u.outputs[0],b.inputs['Normal'])
    o=nt.nodes.new('ShaderNodeOutputMaterial'); s=b.outputs[0]
    if nieb and NIEBLA:
        n=guion(nt,'niebla.osl',**NIEBLA); nt.links.new(s,n.inputs['S']); s=n.outputs['C']
    nt.links.new(s,o.inputs['Surface']); return m
def malla(nombre,V,F,mat,suave=True,color=None):
    V=np.asarray(V,np.float32);F=np.asarray(F,np.int32); me=bpy.data.meshes.new(nombre); me.vertices.add(len(V)); me.vertices.foreach_set('co',V.ravel())
    k=F.shape[1]; me.loops.add(F.size); me.loops.foreach_set('vertex_index',F.ravel()); me.polygons.add(len(F)); me.polygons.foreach_set('loop_start',np.arange(len(F),dtype=np.int32)*k)
    me.update(calc_edges=True)
    if suave: me.polygons.foreach_set('use_smooth',np.ones(len(F),bool))
    if color is not None:
        c=me.attributes.new('col','FLOAT_COLOR','POINT'); c.data.foreach_set('color',np.c_[color,np.ones(len(V))].astype(np.float32).ravel())
    o=bpy.data.objects.new(nombre,me); esc.collection.objects.link(o)
    if mat: me.materials.append(mat)
    return o
def rejilla(X,Y,Z,mat,col=None):
    n,m=Z.shape; i=np.arange(n*m).reshape(n,m); F=np.stack([i[:-1,:-1],i[:-1,1:],i[1:,1:],i[1:,:-1]],-1).reshape(-1,4)
    return malla('t',np.stack([X,Y,Z],-1).reshape(-1,3),F,mat,color=None if col is None else col.reshape(-1,3))
def reparte(objeto,P,tam,r):
    """Una copia del objeto en cada punto, con giro y tamaño propios"""
    n=len(P); a=r.uniform(0,6.28,n); s=np.sqrt(tam**2/2)   # cuadrado de area tam^2
    s=tam*.5*math.sqrt(2); V=np.zeros((n,4,3),np.float32)
    for k in range(4): V[:,k]=P+np.stack([np.cos(a+k*math.pi/2)*s,np.sin(a+k*math.pi/2)*s,np.zeros(n)],-1)
    o=malla('puntos',V.reshape(-1,3),np.arange(4*n).reshape(-1,4),None,False); objeto.parent=o; o.instance_type='FACES'; o.use_instance_faces_scale=True; o.show_instancer_for_render=False; return o
def abeto(mat,s,pisos=13,ramas=9):
    """Un abeto de altura 1: pisos de ramas caídas con flecos"""
    r=np.random.default_rng(s); V=[];F=[]
    def tri(a,b,c): F.append((len(V),len(V)+1,len(V)+2)); V.extend((a,b,c))
    for k in range(5):
        a,b=k*1.2566,(k+1)*1.2566; tri((.013*math.cos(a),.013*math.sin(a),0),(.013*math.cos(b),.013*math.sin(b),0),(0,0,.95))
    for i in range(pisos):
        t=i/pisos; z=.10+.86*t**.92; L=(.19*(1-t)**.85+.012)*r.uniform(.85,1.15)
        for j in range(ramas if t<.75 else 6):
            a=j/ramas*6.283+r.uniform(-.3,.3)+i; l=L*r.uniform(.7,1.2); c,q=math.cos(a),math.sin(a); cae=.32*l+.02
            p0=np.array((0,0,z+.035)); p1=np.array((c*l,q*l,z-cae)); lat=np.array((-q,c,0))*l*.30; pm=p0*.45+p1*.55+(0,0,.012)
            tri(p0,pm+lat-(0,0,.02),pm); tri(p0,pm,pm-lat-(0,0,.02)); tri(pm+lat*1.0-(0,0,.03),p1,pm); tri(pm,p1,pm-lat-(0,0,.03))
            for u in (.35,.7):
                m=p0*(1-u)+p1*u; tri(m,m+lat*.55*(1.2-u)-(0,0,.05*(1-t)+.012),m+(p1-p0)*.12)
                tri(m,m-lat*.55*(1.2-u)-(0,0,.05*(1-t)+.012),m+(p1-p0)*.12)
    return malla(f'abeto{s}',V,F,mat,False)
def camara(p,a,lente,shift=(0,0)):
    c=bpy.data.cameras.new('c'); c.lens=lente; c.clip_end=5000; c.shift_x,c.shift_y=shift; o=bpy.data.objects.new('c',c); esc.collection.objects.link(o); o.location=p
    o.rotation_euler=(Vector(a)-Vector(p)).to_track_quat('-Z','Y').to_euler(); esc.camera=o; return o
def luz(dirc,fuerza,color,ang=1.5):
    l=bpy.data.lights.new('s','SUN'); l.energy=fuerza; l.color=color; l.angle=math.radians(ang); o=bpy.data.objects.new('s',l); esc.collection.objects.link(o); o.rotation_euler=Vector(dirc).to_track_quat('Z','Y').to_euler()
def mundo(**k):
    w=bpy.data.worlds.new('w'); esc.world=w; w.use_nodes=True; nt=w.node_tree; nt.nodes.clear(); o=nt.nodes.new('ShaderNodeOutputWorld'); n=guion(nt,'cielo.osl',**k); b=nt.nodes.new('ShaderNodeBackground'); g=nt.nodes.new('ShaderNodeTexCoord'); nt.links.new(n.outputs['C'],b.inputs[0]); nt.links.new(b.outputs[0],o.inputs['Surface'])
def luna(cam,dirc,radio,dist=2000,fuerza=1.6):
    """Disco con la foto dibujada de la luna, mirando a la cámara"""
    im=bpy.data.images.load(D+'luna.png'); m=bpy.data.materials.new('luna'); m.use_nodes=True; nt=m.node_tree; nt.nodes.clear()
    t=nt.nodes.new('ShaderNodeTexImage'); t.image=im; e=nt.nodes.new('ShaderNodeEmission'); e.inputs[1].default_value=fuerza; tr=nt.nodes.new('ShaderNodeBsdfTransparent'); x=nt.nodes.new('ShaderNodeMixShader'); o=nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(t.outputs[0],e.inputs[0]); nt.links.new(t.outputs[1],x.inputs[0]); nt.links.new(tr.outputs[0],x.inputs[1]); nt.links.new(e.outputs[0],x.inputs[2]); nt.links.new(x.outputs[0],o.inputs[0])
    d=Vector(dirc).normalized(); p=cam.location+d*dist; q=d.to_track_quat('Z','Y').to_matrix(); R=math.tan(radio)*dist
    V=[p+q@Vector((a*R,b*R,0)) for a,b in ((-1,-1),(1,-1),(1,1),(-1,1))]; ob=malla('luna',[tuple(v) for v in V],[(0,1,2,3)],m,False)
    uv=ob.data.uv_layers.new(); uv.data.foreach_set('uv',[0,0,1,0,1,1,0,1]); ob.visible_diffuse=False; ob.visible_shadow=False
