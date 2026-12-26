"""usb.py pon [bytes/s] | quita | bot : conecta y desconecta un disco USB simulado (usb.img); pon va por UAS, bot no."""
import socket,json,sys,os
os.chdir(os.environ.get("OLIBA_VM") or os.path.expanduser("~/.cache/oliba-vm"))
s=socket.socket(socket.AF_UNIX); s.connect("qmp.sock"); f=s.makefile("rw"); f.readline()
def c(x,**a):
    f.write(json.dumps({"execute":x,"arguments":a})+"\n"); f.flush()
    while True:
        r=json.loads(f.readline())
        if "event" not in r: print(x,r); return r
c("qmp_capabilities")
if sys.argv[1]=="bot": c("device_add",driver="usb-storage",id="b",bus="x.0",drive="d",serial="0123456789082")
elif sys.argv[1]=="pon":
    if len(sys.argv)>2:
        c("object-add",**{"qom-type":"throttle-group","id":"tg","limits":{"bps-total":int(sys.argv[2])}})
        c("blockdev-add",**{"driver":"throttle","node-name":"d","throttle-group":"tg","file":{"driver":"raw","file":{"driver":"file","filename":"usb.img"}}})
    c("device_add",driver="usb-uas",id="u",serial="0123456789082",bus="x.0",attached=False)
    c("device_add",driver="scsi-hd",id="h",bus="u.0",drive="d",serial="PRUEBA77",rotation_rate=5400)
    c("qom-set",path="/machine/peripheral/u",property="attached",value=True)
elif sys.argv[1]=="quita": c("device_del",id="u")
