"""Relieves: ruido con crestas y erosión por gotas. Guarda .npy"""
import numpy as np, sys, time
try: from numba import njit
except ImportError: njit=lambda **k:(lambda f:f)
@njit(cache=True)
def erosiona(h, n, semilla):
    np.random.seed(semilla); N=h.shape[0]
    R=3; pesos=[]; 
    for dy in range(-R,R+1):
        for dx in range(-R,R+1):
            d=(dx*dx+dy*dy)**.5
            if d<R: pesos.append((dy,dx,R-d))
    tot=0.
    for p in pesos: tot+=p[2]
    for _ in range(n):
        x=np.random.random()*(N-9)+4; y=np.random.random()*(N-9)+4; vx=0.;vy=0.;v=1.;agua=1.;sed=0.
        for paso in range(90):
            i=int(y);j=int(x);u=x-j;w=y-i
            a=h[i,j];b=h[i,j+1];c=h[i+1,j];d=h[i+1,j+1]
            gx=(b-a)*(1-w)+(d-c)*w; gy=(c-a)*(1-u)+(d-b)*u
            z=a*(1-u)*(1-w)+b*u*(1-w)+c*(1-u)*w+d*u*w
            vx=vx*.12-gx*.88; vy=vy*.12-gy*.88
            l=(vx*vx+vy*vy)**.5
            if l<1e-9: break
            vx/=l;vy/=l; x+=vx;y+=vy
            if x<4 or y<4 or x>N-5 or y>N-5: break
            i2=int(y);j2=int(x);u2=x-j2;w2=y-i2
            z2=h[i2,j2]*(1-u2)*(1-w2)+h[i2,j2+1]*u2*(1-w2)+h[i2+1,j2]*(1-u2)*w2+h[i2+1,j2+1]*u2*w2
            dz=z2-z; cap=max(-dz,.01)*v*agua*2.2
            if sed>cap or dz>0:
                q=min(dz,sed) if dz>0 else (sed-cap)*.1
                sed-=q; h[i,j]+=q*(1-u)*(1-w);h[i,j+1]+=q*u*(1-w);h[i+1,j]+=q*(1-u)*w;h[i+1,j+1]+=q*u*w
            else:
                q=min((cap-sed)*.12,-dz)
                for p in pesos: h[i+p[0],j+p[1]]-=q*p[2]/tot
                sed+=q
            v=max(.05,(v*v-dz*4.))**.5; v=min(v,2.5); agua*=.985
    return h
def ruido(X,Y,s):
    r=np.random.default_rng(s); T=r.uniform(0,2*np.pi,(256,256)); 
    xi=np.floor(X).astype(int);yi=np.floor(Y).astype(int);u=X-xi;v=Y-yi
    f=lambda a,b:np.cos(T[(yi+b)&255,(xi+a)&255])*(u-a)+np.sin(T[(yi+b)&255,(xi+a)&255])*(v-b)
    U=u**3*(u*(u*6-15)+10);V=v**3*(v*(v*6-15)+10)
    return ((f(0,0)*(1-U)+f(1,0)*U)*(1-V)+(f(0,1)*(1-U)+f(1,1)*U)*V)*1.5
def fbm(X,Y,s,o=6,g=.5):
    return sum(g**i*ruido(X*2**i+i*7.3,Y*2**i+i*3.1,s+i) for i in range(o))
def crestas(X,Y,s,o=8):
    t=0;p=1.;a=.5
    for i in range(o):
        n=1-np.abs(ruido(X*2.03**i+i*5.1,Y*2.03**i+i*9.7,s+i)); n=n**2*p; p=np.clip(n*1.6,0,1); t=t+a*n; a*=.5
    return t
