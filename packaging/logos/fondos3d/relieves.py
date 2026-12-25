from terreno import *
import scipy.ndimage as ndi
N=1400; t=time.time()
# lago: 14 x 14 km; y hacia el fondo. x,y en km
y,x=np.mgrid[0:14:N*1j,-7:7:N*1j]
wx=fbm(x*.35,y*.35,3,4)*.8; wy=fbm(x*.35+9,y*.35,5,4)*.8
c=crestas((x+wx)*.42,(y+wy)*.42,21)
# valle: eje curvado, abierto delante, cerrado al fondo por el macizo
eje=.5*np.sin(y*.55)-.2
d=np.abs(x-eje+.75*fbm(x*.55,y*.55,77,4))
lad=np.clip((d-1.0-.05*y)/2.6,0,1); lad=lad*lad*(3-2*lad)
fon=np.clip((y-7.6)/3.0,0,1); fon=fon*fon*(3-2*fon)
m=np.maximum(lad*(.55+.45*np.clip(y/6,0,1)),fon)
h=m*(.25+1.75*c)*1.35+fbm(x*1.1,y*1.1,40,5)*.10*(.3+m)-.06+.14*np.clip((d-.75)/1.2,0,1)
pico=np.exp(-((x-.75)**2/1.1+(y-10.6)**2/1.6)); h+=pico*1.05*(.6+.6*c)
e=(h*100).astype(np.float64); b=e.copy(); e=erosiona(e,1200000,1); e=np.maximum(e,b-25); e=ndi.median_filter(e,3); h=e/100
np.save('lago.npy',h.astype(np.float32)); print(h.min(),h.max(),time.time()-t)

N=1500; y,x=np.mgrid[0:24:N*1j,-12:12:N*1j]
wx=fbm(x*.25,y*.25,103,4)*1.0; wy=fbm(x*.25+9,y*.25,105,4)*1.0
c=crestas((x+wx)*.30,(y+wy)*.30,131); g=np.clip(fbm(x*.16+3,y*.16,140,3)*1.3+.62,.15,1.2)
h=c*g*1.75
for px,py,a,s in ((-2.9,7.2,1.25,1.3),(3.6,12.5,1.1,1.6),(-6.5,14,.9,1.5),(.6,18,1.0,2.0)):
    h+=a*np.exp(-((x-px)**2+(y-py)**2)/s**2)*(.35+.9*c)
h*=np.clip((np.hypot(x,y-0)-1.2)/2.5,.1,1)
e=h*62.5; b=e.copy(); e=erosiona(e,1300000,2); e=np.maximum(e,b-22); h=ndi.median_filter(e,3)/62.5
np.save('nubes.npy',h.astype('f4')); np.save('ruidonubes.npy',fbm(x*1.8,y*1.8,60,6).astype('f4')); print(h.max(),np.percentile(h,[50,80,95]))

N=1400; y,x=np.mgrid[0:14:N*1j,-7:7:N*1j]; np.save("ruidolago.npy",fbm(x*2.2,y*2.2,60,6).astype("f4"))
