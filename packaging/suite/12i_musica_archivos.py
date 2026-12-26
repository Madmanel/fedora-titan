#!/usr/bin/python3
"""Música abre los archivos y carpetas que se le pasan (doble clic en Archivos, «Abrir con»), también si ya
estaba abierta. Lo que no está en la biblioteca suena igual, sin añadirse a ella."""
import os
from rutas import SISTEMA

APP = os.path.join(SISTEMA, "Apps/Music/app")


def cambiar(rel, pares):
    p = os.path.join(APP, rel)
    s = open(p, encoding="utf-8").read()
    for viejo, nuevo, veces in pares:
        if s.count(viejo) != veces:
            raise SystemExit(f"Music/{rel}: {viejo[:70]!r} aparece {s.count(viejo)} veces y se esperaban {veces}")
        s = s.replace(viejo, nuevo)
    open(p, "w", encoding="utf-8").write(s)


cambiar("main.py", [
    ("        self.pistas = self.biblioteca.cargar_cache()\n",
     "        self.pistas = self.biblioteca.cargar_cache()\n"
     "        self.externas = {}             # abiertas desde fuera y que no están en la biblioteca\n", 1),
    ("self.cola = [x for x in self.cola if x in self.pistas or x == r]",
     "self.cola = [x for x in self.cola if self._pista(x) or x == r]", 1),
    ("validas = [r for r in self.cola if r in self.pistas]", "validas = [r for r in self.cola if self._pista(r)]", 1),
    ("            self.tocar(self.pistas[elegida])\n", "            self.tocar(self._pista(elegida))\n", 1),
    ("            if r in self.pistas:\n                self.cola_idx = idx\n                self.tocar(self.pistas[r])\n",
     "            if self._pista(r):\n                self.cola_idx = idx\n                self.tocar(self._pista(r))\n", 1),
    ("    def _resolver(self, pista):\n", '''    def _pista(self, ruta):
        return self.pistas.get(ruta) or self.externas.get(ruta)

    def abrir_archivos(self, args):
        """Pone en cola lo que se ha abierto desde fuera y empieza a sonar la primera canción."""
        rutas = []
        for a in args:
            a = QUrl(a).toLocalFile() if str(a).startswith("file:") else str(a)
            if os.path.isdir(a):
                rutas += self.biblioteca._archivos([a])
            elif os.path.isfile(a) and os.path.splitext(a)[1].lower() in biblioteca.EXTENSIONES:
                rutas.append(os.path.abspath(a))
        cola = []
        for ruta in rutas:
            clave = a_portable(ruta)
            if clave in cola:
                continue
            if not self._pista(clave):
                try:
                    self.externas[clave] = self.biblioteca._pista(ruta, clave, os.stat(ruta))
                except Exception as e:  # noqa: BLE001 - un archivo dañado no impide abrir los demás
                    print(f"abrir {ruta}: {e}", file=sys.stderr)
                    continue
                self.biblioteca.conservar.add(self.externas[clave].get("portada"))
            cola.append(clave)
        if cola:
            self.cola, self.cola_idx = cola, 0
            self.tocar(self._pista(cola[0]))

    def _resolver(self, pista):
''', 1),
    ("    sesion.lista(ventana)\n",
     "    sesion.lista(ventana, ventana.abrir_archivos)\n    ventana.abrir_archivos(sys.argv[1:])\n", 1),
])
cambiar("biblioteca.py", [
    ("        self.actualizado = None\n        os.makedirs",
     "        self.actualizado = None\n        self.conservar = set()      # portadas de canciones de fuera de la biblioteca\n"
     "        os.makedirs", 1),
    ('usadas = {p.get("portada") for p in pistas.values() if p.get("portada")}\n',
     'usadas = {p.get("portada") for p in pistas.values() if p.get("portada")} | self.conservar\n', 1),
])
