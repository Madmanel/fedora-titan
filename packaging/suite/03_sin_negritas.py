#!/usr/bin/python3
import os, re, glob
S = "/tmp/opencode/titan-suite-stage/usr/share/titan/suite/Sistema"
files = glob.glob(os.path.join(S, "Apps", "**", "*.py"), recursive=True) + glob.glob(os.path.join(S, "Python", "**", "*.py"), recursive=True)
changed = 0
for f in files:
    try:
        t = open(f, encoding="utf-8").read()
    except Exception:
        continue
    o = t
    # pesos de fuente en hojas de estilo -> normal (Titan no usa negritas con Adwaita Sans)
    t = re.sub(r'font-weight:\s*(?:500|600|700|800|900|bold|bolder|semibold|demibold)\b', 'font-weight: 400', t)
    # QFont::setBold(True) -> False
    t = re.sub(r'\.setBold\(\s*True\s*\)', '.setBold(False)', t)
    # QFont.Weight.Bold/DemiBold/Black/ExtraBold -> Normal
    t = re.sub(r'\.setWeight\(\s*(?:QFont\.)?Weight\.(?:DemiBold|Bold|ExtraBold|Black)\s*\)', '.setWeight(QFont.Weight.Normal)', t)
    t = re.sub(r'\.setWeight\(\s*(?:600|700|800|900)\s*\)', '.setWeight(QFont.Weight.Normal)', t)
    # Tkinter
    t = t.replace('weight="bold"', 'weight="normal"').replace("weight='bold'", "weight='normal'")
    # Mail estilo.py: pesos base
    t = t.replace('w_fuerte = 700 if 700 in PESOS_BASE else (600 if 600 in PESOS_BASE else 500 if 500 in PESOS_BASE else 400)',
                  'w_fuerte = 400')
    t = t.replace('w_medio = 600 if 600 in PESOS_BASE else (500 if 500 in PESOS_BASE else 400)',
                  'w_medio = 400')
    t = t.replace('w_suave = 500 if 500 in PESOS_BASE else 400', 'w_suave = 400')
    # ConnorAi: peso de markdown
    t = t.replace('peso = "700" if "bold" in nombre else "400"', 'peso = "400"')
    if t != o:
        open(f, "w", encoding="utf-8").write(t)
        changed += 1
print("archivos modificados:", changed)
