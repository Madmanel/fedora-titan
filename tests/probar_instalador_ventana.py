#!/usr/bin/python3
"""Pruebas de la ventana del instalador con discos inventados: no lee ni escribe en ninguno.
Con una carpeta como argumento, guarda además una captura de cada paso."""
import json
import os
import sys
import tempfile
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["HOME"] = tempfile.mkdtemp(prefix="prueba-instalador-")
MODO = os.environ.get("MODO", "light")
os.makedirs(os.environ["HOME"] + "/.config/qt-shell")
with open(os.environ["HOME"] + "/.config/qt-shell/theme.json", "w", encoding="utf-8") as fh:
    json.dump({"mode": MODO, "accent": "#007aff"}, fh)
sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "desktop", "bin"))
_carga = SourceFileLoader("ventana", os.path.join(AQUI, "..", "desktop", "bin", "titan-instalador"))
mod = module_from_spec(spec_from_loader("ventana", _carga))
_carga.exec_module(mod)
GB = 10 ** 9
SALIDA = sys.argv[1] if len(sys.argv) > 1 else ""


def parte(num, inicio, tamano, fs, nombre=""):
    return {"ruta": f"/x{num}", "num": num, "inicio": inicio, "tamano": tamano, "fs": fs, "nombre": nombre, "tipo": "",
            "usos": []}


def disco(ruta, nombre, tamano, partes=(), **k):
    d = {"ruta": ruta, "nombre": nombre, "tamano": tamano, "tipo": "SSD", "externo": False, "partes": list(partes),
         "sin_tabla": "", "huella": "h" + ruta, "motivo": "", "windows": False, "junto": {"motivo": ""},
         "manual": {"motivo": "", "sitios": [], "casas": []}}
    d.update(k)
    return d


P = [parte(1, 1, GB // 10, "vfat"), parte(3, GB, 238 * GB, "ntfs", "Windows"), parte(4, 240 * GB, 200 * GB, "ext4", "Datos")]
SITIOS = [{"parte": p["num"], "inicio": p["inicio"], "tamano": p["tamano"], "fs": p["fs"], "nombre": p["nombre"]}
          for p in P[1:]]
DISCOS = [
    disco("/w", "Samsung SSD 870 EVO", 500 * GB, P, windows=True,
          junto={"motivo": "", "clase": "reducir", "parte": 3, "actual": 238 * GB, "ocupado": 90 * GB, "min": 25 * GB,
                 "max": 138 * GB, "propuesto": 119 * GB},
          manual={"motivo": "", "sitios": SITIOS, "casas": [SITIOS[1]]}),
    disco("/v", "WD Blue SN570", 1000 * GB),
    disco("/p", "TOSHIBA", 16 * GB, motivo="Es demasiado pequeño: hacen falta 20 GB.", tipo="Disco USB", externo=True)]


def main():
    app = mod.QApplication([])
    mod.init_app(app, "titan-instalador", "titan-instalador")
    pedidos = []
    mod.Ventana.pedir = lambda self, orden, fn: pedidos.append((orden, fn))
    v = mod.Ventana()
    v.show()

    def foto(n):
        app.processEvents()
        app.processEvents()
        if SALIDA:
            v.grab().save(os.path.join(SALIDA, f"{n}-{'oscuro' if MODO == 'dark' else 'claro'}.png"))
    foto("1-idioma")
    # El país propone teclado y hora
    v.c_idioma.setCurrentIndex(max(0, v.c_idioma.findData("es_MX")))
    if v.c_idioma.currentData() == "es_MX":
        v.cambiar_idioma()
        assert v.c_teclado.currentData() == "latam" and v.c_zona.currentData() == "America/Mexico_City"
        v.c_idioma.setCurrentIndex(v.c_idioma.findData("es_ES"))
        v.cambiar_idioma()
    assert (v.c_teclado.currentData(), v.c_zona.currentData()) == ("es", "Europe/Madrid")
    v.b_sigue.click()
    assert not v.b_sigue.isEnabled(), "sin discos no se sigue"
    pedidos[0][1]({"discos": DISCOS, "reservados": ["root", "bin"]})
    # Dos discos internos posibles: no se elige por la persona
    assert v.sel is None and not v.b_sigue.isEnabled() and not v.filas["/p"].isEnabled()
    v.filas["/v"].pulsada.emit()
    assert v.modo == "todo" and v.modos["junto"].isHidden() and v.b_sigue.isEnabled()
    v.filas["/w"].pulsada.emit()
    foto("2-disco")
    v.modos["junto"].pulsada.emit()
    v.desliza.setValue(150)
    assert v.reparto() == (150 * GB, 88 * GB)
    foto("3-junto-a-windows")
    v.modos["manual"].pulsada.emit()
    assert v.sitio() is None and not v.b_sigue.isEnabled(), "no se propone borrar ninguna partición"
    v.c_sitio.setCurrentIndex(1)
    assert v.c_casa.count() == 2 and v.b_sigue.isEnabled(), "se puede conservar «Datos»"
    v.c_sitio.setCurrentIndex(2)
    assert v.c_casa.count() == 1, "la que se borra no se puede conservar"
    v.c_sitio.setCurrentIndex(1)
    v.c_casa.setCurrentIndex(1)
    foto("4-particion")
    v.b_sigue.click()

    # Cuenta: propuestas y errores
    assert not v.b_sigue.isEnabled()
    v.e_nombre.setText("Ángel Núñez")
    v.proponer("Ángel Núñez")
    assert v.e_usuario.text() == "angel" and v.e_equipo.text().endswith("-de-angel")
    for malo in ("root", "Angel", "1a", "a b"):
        v.e_usuario.setText(malo)
        assert v.fallo_cuenta(), malo
    v.e_usuario.setText("angel")
    v.e_clave.setText("abc123")
    v.e_clave2.setText("abc124")
    assert v.fallo_cuenta() and not v.b_sigue.isEnabled()
    v.e_clave2.setText("abc123")
    assert v.fallo_cuenta() is None and v.b_sigue.isEnabled()
    foto("5-cuenta")
    v.i_directo.click()
    assert "entra solo" in v.e_para.text()
    foto("5b-sin-contrasena")
    v.b_sigue.click()
    assert v.b_sigue.text() == "Borrar e instalar" and "Windows" in v.e_aviso.text()
    assert not v.b_sigue.hasFocus()
    v.atras()
    v.atras()
    v.modos["junto"].pulsada.emit()
    v.b_sigue.click()
    v.b_sigue.click()
    assert v.b_sigue.text() == "Instalar"
    foto("6-resumen-junto")
    v.atras()
    v.atras()
    v.modos["todo"].pulsada.emit()
    v.b_sigue.click()
    v.b_sigue.click()
    foto("7-resumen-todo")
    n = len(pedidos)
    v.b_sigue.click()
    orden, fin = pedidos[n]
    assert orden["disco"] == "/w" and orden["modo"] == "todo" and orden["huella"] == "h/w" and "tamano" not in orden
    assert orden["cuenta"]["directo"] is True
    v.avanzar({"fase": "copiar", "avance": 48})
    v.inicio -= 130
    v.pintar_tiempo()
    foto("8-instalando")
    v.close()
    assert v.isVisible(), "a medias no se cierra"
    fin({"fin": True, "avisos": []})
    assert v.b_sigue.text() == "Reiniciar" and not v.e_clave.text()
    foto("9-final")
    v.acabar({"error": "El disco no devuelve lo mismo que se ha escrito. Puede estar estropeado.", "empezado": True})
    foto("10-error")
    v.close()
    assert not v.isVisible()
    print("Ventana del instalador: bien")


if __name__ == "__main__":
    main()
