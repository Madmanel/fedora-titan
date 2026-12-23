#!/usr/bin/python3
import os, shutil
ROOT = "/tmp/opencode/titan-suite-stage/usr/share/titan/suite/Sistema"
APPS = os.path.join(ROOT, "Apps")
# Icono de la app antigua (Visor de imágenes) para la nueva app
old_icon = "/home/manel/Proyectos/Fedora-Titan/desktop/icons/titan-images.svg"
fotos_icon = os.path.join(APPS, "Fotos/app/recursos/fotoskey.svg")
shutil.copy2(old_icon, fotos_icon)

p = os.path.join(APPS, "Fotos/app/main.py")
s = open(p, encoding="utf-8").read()
s = s.replace('self.setWindowTitle("Fotos")', 'self.setWindowTitle("Visor de imágenes")')
s = s.replace('self.barra = tema_suite.preparar_ventana(self, "Fotos", icono=ICONO, con_min_max=True)',
              'self.barra = tema_suite.preparar_ventana(self, "Visor de imágenes", icono=ICONO, con_min_max=True)')
s = s.replace('self.setWindowTitle(f"Fotos — {os.path.basename(ruta)}")',
              'self.setWindowTitle(f"{os.path.basename(ruta)} — Visor de imágenes")')
s = s.replace('app.setApplicationName("Fotos")', 'app.setApplicationName("Visor de imágenes")')
s = s.replace('app.setDesktopFileName("fotos")', 'app.setDesktopFileName("visor-imagenes")')
s = s.replace('DATOS = os.environ.get("FOTOSKEY_DATOS") or os.path.join(os.path.expanduser("~/.local/share"), "fotos")',
              'DATOS = os.environ.get("FOTOSKEY_DATOS") or os.path.join(os.path.expanduser("~/.local/share"), "visor-imagenes")')
open(p, "w", encoding="utf-8").write(s)

# abrir.py: FotosKey -> visor-imagenes
p = os.path.join(ROOT, "Python/comun/abrir.py")
s = open(p, encoding="utf-8").read()
s = s.replace('mapa = {"FotosKey": "fotos", "VisorSTL": "visorstl", "TorrentKey": "torrent"}',
              'mapa = {"FotosKey": "visor-imagenes", "VisorSTL": "visorstl", "TorrentKey": "torrent"}')
open(p, "w", encoding="utf-8").write(s)
print("visor patch ok")
