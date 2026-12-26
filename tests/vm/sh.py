#!/usr/bin/python3
"""Ejecuta una orden como root en la VM por la consola serie. uso: sh.py [-t seg] 'orden'"""
import socket,sys,time,os,re,base64
a=sys.argv[1:]; t=60
if a[0]=='-t': t=float(a[1]); a=a[2:]
s=socket.socket(socket.AF_UNIX); s.connect(os.path.join(os.environ.get("OLIBA_VM") or os.path.expanduser("~/.cache/oliba-vm"),'consola.sock'))
m='FIN%d'%(time.time()*1000%1e9)
cmd=base64.b64encode(a[0].encode()).decode()
s.sendall(b'\x15stty -echo cols 400 2>/dev/null; PS1=; PS2=\n'); time.sleep(.2)
for i in range(0,len(cmd),900): s.sendall(('B%s"%s"\n'%('=' if i==0 else '+=',cmd[i:i+900])).encode()); time.sleep(.02)
s.sendall(('echo "$B"|base64 -d >/tmp/.o; echo INI%s; bash /tmp/.o </dev/null 2>&1; echo %s:$?:\n'%(m,m)).encode())
b=b''; fin=time.time()+t; s.settimeout(1)
while time.time()<fin:
    try: b+=s.recv(65536)
    except TimeoutError: continue
    r=re.search((m+r':(\d+):').encode(),b)
    if r:
        o=b[:r.start()].decode(errors='replace').replace('\r','')
        i=o.rfind('INI'+m+'\n'); print(o[i+len('INI'+m)+1:] if i>=0 else o,end=''); sys.exit(int(r[1]))
print(b.decode(errors='replace')[-2000:]); print('TIEMPO AGOTADO'); sys.exit(99)
