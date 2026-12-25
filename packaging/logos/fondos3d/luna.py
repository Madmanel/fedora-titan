import numpy as np
from PIL import Image, ImageFilter
from terreno import fbm
N=1400; r=np.random.default_rng(12)
y,x=np.mgrid[-1.02:1.02:N*1j,-1.02:1.02:N*1j]; R=np.hypot(x,y); z=np.sqrt(np.clip(1-R*R,0,1)); 
P=np.stack([x,y,z],-1); h=fbm(x*6+3,y*6,9,6)*.012
mar=np.clip((fbm(x*1.5+4.2,y*1.5+.7,30,5)+.10)*3.2,0,1)
alb=.92-.34*mar+fbm(x*9,y*9,50,5)*.10
for i in range(520):
    v=r.normal(size=3); v[2]=abs(v[2]); v/=np.linalg.norm(v); a=min(.17,.0085*r.pareto(1.25)+.008)
    if mar[int((v[1]+1.02)/2.04*N),int((v[0]+1.02)/2.04*N)]>.5 and r.random()<.7: continue
    d=np.arccos(np.clip(P@v,-1,1))/a
    m=d<2.6; q=d[m]; f=np.where(q<1,(q*q-1)*.9+.32,.32*np.exp(-(q-1)*3.2)); h[m]+=f*a*.17
    alb[m]+=np.where(q<1,.03,.09*np.exp(-(q-1)*1.8))*(a<.06)
gy,gx=np.gradient(h,x[0,1]-x[0,0]); n=np.stack([x-gx,y-gy,z+.02],-1); n/=np.linalg.norm(n,axis=-1,keepdims=True)
L=np.array([-.50,-.38,.78]); L/=np.linalg.norm(L); s=np.clip(n@L,0,1)**.75
c=np.clip(alb*s*1.12+.015,0,1); a=np.clip((1-R)*N/2.04,0,1)
rgb=c[...,None]*np.array([1,.965,.89])
Image.fromarray((np.dstack([rgb**(1/1.6),a])*255).clip(0,255).astype('uint8')).save('luna.png')
