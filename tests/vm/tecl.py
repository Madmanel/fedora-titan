"""tecl.py texto : escribe con teclado español, y pulsa Intro."""
import json,socket,sys,time,os
os.chdir(os.environ.get("TITAN_VM") or os.path.expanduser("~/.cache/titan-vm"))
s=socket.socket(socket.AF_UNIX); s.connect("qmp.sock"); f=s.makefile("rw"); f.readline()
def c(x,**a):
    f.write(json.dumps({"execute":x,"arguments":a})+"\n"); f.flush()
    while "event" in (r:=json.loads(f.readline())): pass
    return r
c("qmp_capabilities"); E={" ":["spc"],"ñ":["semicolon"],".":["dot"],":":["shift","dot"],"/":["shift","7"],"-":["slash"]}
for ch in sys.argv[1]+"\n":
    k=["ret"] if ch=="\n" else E.get(ch,[ch]); c("send-key",keys=[{"type":"qcode","data":x} for x in k]); time.sleep(.08)
