#!/usr/bin/python3
"""Mide la RAM en reposo y la reconcilia. Uso (root): medir.py [--largo]"""
import os,glob,sys,subprocess
m={l.split(':')[0]:int(l.split()[1])/1024 for l in open('/proc/meminfo')}
def cg(p):
    try: return open(f'/proc/{p}/cgroup').read().strip().split('/')[-1]
    except OSError: return ''
ps=[]
for d in glob.glob('/proc/[0-9]*'):
    p=int(d[6:])
    try:
        r={l.split(':')[0]:int(l.split()[1])/1024 for l in open(d+'/smaps_rollup').readlines()[1:]}
        c=open(d+'/cmdline').read().replace('\0',' ').strip()
    except (OSError,IndexError): continue
    if p==os.getpid() or not c: continue
    if '/tmp/.o' in c or c=='/usr/bin/bash' : continue
    ps.append((r['Pss'],r['Pss_Anon'],r['Pss_File'],r['Pss_Shmem'],p,c,cg(p)))
ps.sort(reverse=True)
S=[sum(x[i] for x in ps) for i in range(4)]
usado=m['MemTotal']-m['MemAvailable']
partes=[('Anónima (procesos)',m['AnonPages']),('Compartida/tmpfs (Shmem)',m['Shmem']),('Slab no recuperable',m['SUnreclaim']),
 ('Slab recuperable (la mitad cuenta como usada)',m['SReclaimable']/2),
 ('Pilas del kernel',m['KernelStack']),('Tablas de páginas',m['PageTables']+m.get('SecPageTables',0)),('Per-CPU',m['Percpu']),('Vmalloc',m['VmallocUsed'])]
print(f"USADO {usado:.0f} MB  (total {m['MemTotal']:.0f}, libre {m['MemFree']:.0f}, disponible {m['MemAvailable']:.0f}, caché {m['Cached']+m['Buffers']:.0f}, swap usado {m['SwapTotal']-m['SwapFree']:.0f}, zram {m.get('Zswapped',0):.0f})")
print(f"PSS procesos {S[0]:.0f} = anónima {S[1]:.0f} + ficheros {S[2]:.0f} + compartida {S[3]:.0f}   ({len(ps)} procesos)")
t=0
for n,v in partes: print(f"  {v:7.1f}  {n}"); t+=v
print(f"  {usado-t:7.1f}  Resto (reservas del kernel, búferes de vídeo, módulos, margen de free)")
if '--breve' in sys.argv: sys.exit()
for x in ps[:None if '--largo' in sys.argv else 32]: print(f"  {x[0]:6.1f} (anon {x[1]:6.1f} fich {x[2]:5.1f} shm {x[3]:5.1f}) {x[4]:5} {x[5][:70]}  [{x[6][:40]}]")
print(subprocess.run("df -m -t tmpfs -t devtmpfs -t overlay --output=target,used | awk '$2>0'; swapon --show; slabtop -o -s c | head -22 | tail -16; free -m",shell=True,capture_output=True,text=True).stdout)
