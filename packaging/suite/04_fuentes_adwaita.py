#!/usr/bin/python3
import os, re, glob
S = "/tmp/opencode/titan-suite-stage/usr/share/titan/suite/Sistema"
files = glob.glob(os.path.join(S, "Apps", "**", "*.py"), recursive=True) + glob.glob(os.path.join(S, "Python", "**", "*.py"), recursive=True)
for f in files:
    try:
        t = open(f, encoding="utf-8").read()
    except Exception:
        continue
    o = t
    # familia UI de Titan
    t = t.replace('"Inter"', '"Adwaita Sans"')
    # pesos restantes
    t = re.sub(r'QFont\.Weight\.(?:DemiBold|Bold|ExtraBold|Black)', 'QFont.Weight.Normal', t)
    t = re.sub(r'QFont\.(?:DemiBold|Bold|ExtraBold|Black)\b', 'QFont.Normal', t)
    t = re.sub(r'setFontWeight\(\s*QFont\.Weight\.Normal\s*\)', 'setFontWeight(QFont.Weight.Normal)', t)
    if t != o:
        open(f, "w", encoding="utf-8").write(t)

def patch(path, old, new):
    p = os.path.join(S, "Apps", path)
    s = open(p, encoding="utf-8").read()
    if old not in s:
        print("NO", path, old[:50]); return
    open(p, "w", encoding="utf-8").write(s.replace(old, new, 1))

patch("Chat/app/estilo.py",
      '''def cargar_fuentes():
    familia = "Adwaita Sans"
    for nombre in ("Inter-Regular.ttf", "Inter-Medium.ttf", "Inter-SemiBold.ttf", "Inter-Bold.ttf"):
        ruta = os.path.join(FUENTES, nombre)
        if os.path.exists(ruta):
            ident = QFontDatabase.addApplicationFont(ruta)
            if ident >= 0 and QFontDatabase.applicationFontFamilies(ident):
                familia = QFontDatabase.applicationFontFamilies(ident)[0]
    return familia''',
      '''def cargar_fuentes():
    app = QApplication.instance()
    if app is not None and app.font().family():
        return app.font().family()
    return "Adwaita Sans"''')

patch("Tube/app/estilo.py",
      '''def cargar_fuentes():
    """Registra Inter (licencia OFL incluida en recursos/fuentes) y devuelve el nombre de familia."""
    familia = "Adwaita Sans"
    for nombre in ("Inter-Regular.ttf", "Inter-Medium.ttf", "Inter-SemiBold.ttf", "Inter-Bold.ttf"):
        ruta = os.path.join(FUENTES, nombre)
        if os.path.exists(ruta):
            ident = QFontDatabase.addApplicationFont(ruta)
            if ident >= 0:
                familias = QFontDatabase.applicationFontFamilies(ident)
                if familias:
                    familia = familias[0]
    return familia''',
      '''def cargar_fuentes():
    """Titan usa Adwaita Sans, la misma letra del escritorio."""
    app = QApplication.instance()
    if app is not None and app.font().family():
        return app.font().family()
    return "Adwaita Sans"''')

# Mail: no cargar Inter; usar la familia de la app y solo peso normal
p = os.path.join(S, "Apps/Mail/app/estilo.py")
s = open(p, encoding="utf-8").read()
a = s.index("def cargar_fuentes():")
b = s.index("\n\ndef con_peso(", a)
new = '''def cargar_fuentes():
    """Titan usa Adwaita Sans y pesos normales (sin negritas)."""
    global FAMILIA, POR_PESO, PESOS_BASE, PESOS
    app = QApplication.instance()
    FAMILIA = (app.font().family() if app is not None and app.font().family() else "Adwaita Sans")
    POR_PESO, PESOS_BASE, PESOS = {}, {400}, {400}
    return FAMILIA'''
s = s[:a] + new + s[b:]
open(p, "w", encoding="utf-8").write(s)
print("fuentes ajustadas")
