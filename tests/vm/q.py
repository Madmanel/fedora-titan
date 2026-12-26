"""q.py ACCIÓN… : maneja la máquina. pulsa=x,y (0 a 1) · texto=abc · tecla=ret · espera=s · foto=a.png · fin"""
import json,os,socket,sys,time
os.chdir(os.environ.get("OLIBA_VM") or os.path.expanduser("~/.cache/oliba-vm"))
s=socket.socket(socket.AF_UNIX); s.connect("qmp.sock"); f=s.makefile("rw"); f.readline()
def c(x,**a):
    f.write(json.dumps({"execute":x,"arguments":a})+"\n"); f.flush()
    while True:
        r=json.loads(f.readline())
        if "event" not in r: return r
c("qmp_capabilities")
def tecla(*k): c("send-key",keys=[{"type":"qcode","data":x} for x in k])
def pulsa(x,y):     # fracciones de pantalla
    for ev in ([{"type":"abs","data":{"axis":"x","value":int(x*32767)}},{"type":"abs","data":{"axis":"y","value":int(y*32767)}}],
               [{"type":"btn","data":{"button":"left","down":True}}],[{"type":"btn","data":{"button":"left","down":False}}]):
        r=c("input-send-event",events=ev); time.sleep(.15)
for a in sys.argv[1:]:
    k,_,v=a.partition("=")
    if k=="foto": print(c("screendump",filename=os.path.abspath(v),format="png"))
    elif k=="espera": time.sleep(float(v))
    elif k=="tecla": tecla(*v.split("+"))
    elif k=="texto":
        for ch in v: tecla({"ñ":"semicolon"," ":"spc"}.get(ch,ch)); time.sleep(.06)
    elif k=="pulsa": pulsa(*map(float,v.split(",")))
    elif k=="ve":        # mover poco a poco, en píxeles de 1280x800
        x,y=map(float,v.split(","))
        X,Y=map(float,open(".raton").read().split()) if os.path.exists(".raton") else (640,400)
        for i in range(1,9):
            a,b=X+(x-X)*i/8,Y+(y-Y)*i/8
            c("input-send-event",events=[{"type":"abs","data":{"axis":"x","value":round((a+.5)/1280*32767)}},{"type":"abs","data":{"axis":"y","value":round((b+.5)/800*32767)}}]); time.sleep(.03)
        open(".raton","w").write(f"{x} {y}"); time.sleep(.25)
    elif k in("baja","sube"): c("input-send-event",events=[{"type":"btn","data":{"button":"left","down":k=="baja"}}]); time.sleep(.2)
    elif k=="fin": c("quit")
