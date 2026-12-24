"""Enseña la aplicación sin encender ninguna máquina: la que se llama como FIJA figura en marcha con la
imagen guardada IMAGEN. Solo para capturas.   muestra.py FIJA IMAGEN"""
import importlib.machinery, importlib.util, os, sys, shutil
aqui = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, aqui)
fija, imagen = sys.argv[1:3]; del sys.argv[1:]
l = importlib.machinery.SourceFileLoader("app_maquinas", os.path.join(aqui, "maquinas"))
A = importlib.util.module_from_spec(importlib.util.spec_from_loader("app_maquinas", l)); l.exec_module(A)
import maquinas_pantalla as P
from PySide6.QtGui import QImage
leer = A.mt.Maquina.leer
def leer2(m):
    leer(m)
    if m.nombre == fija:
        m.encendida = True; os.makedirs(A.mt.CACHE, exist_ok=True); shutil.copy(imagen, m.miniatura)
A.mt.Maquina.leer = leer2
def conectar(a):
    a.p.img = QImage(imagen); a.p._nuevo_tam(a.p.img.width(), a.p.img.height()); a.p.con = None
A.Abierta.conectar = conectar
rev = A.Abierta.revisar
A.Abierta.revisar = lambda a: None if a.m.nombre == fija else rev(a)
sys.exit(A.main())
