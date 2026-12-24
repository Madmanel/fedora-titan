"""Pruebas del motor de apt que no tocan el sistema."""
from __future__ import annotations

import gzip
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lxstore import apt_helper  # noqa: E402

HISTORIAL = """
Start-Date: 2026-12-24  10:00:00
Commandline: apt install gimp
Install: gimp:amd64 (3.2-1), libgimp:amd64 (3.2-1, automatic)
End-Date: 2026-12-24  10:00:09

Start-Date: 2026-12-24  11:00:00
Upgrade: vlc:amd64 (3.0.22-1, 3.0.23-1)
Remove: xterm:amd64 (400-1)
Error: Sub-process /usr/bin/dpkg returned an error code (1)
End-Date: 2026-12-24  11:00:05
"""


class Historial(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.carpeta = Path(self.tmp.name)
        (self.carpeta / "history.log").write_text(HISTORIAL)
        with gzip.open(self.carpeta / "history.log.1.gz", "wt") as fh:
            fh.write("\nStart-Date: 2026-11-01  09:00:00\nInstall: nano:amd64 (9-1)\nEnd-Date: 2026-11-01  09:00:01\n")
        with gzip.open(self.carpeta / "history.log.10.gz", "wt") as fh:
            fh.write("\nStart-Date: 2026-02-01  09:00:00\nInstall: ed:amd64 (1-1)\n")

    def test_orden_y_campos(self):
        filas = apt_helper.leer_historial(self.carpeta)
        self.assertEqual([f["id"] for f in filas], [1, 2, 3, 4])
        self.assertEqual([f["packages"][0]["name"] for f in filas], ["ed", "nano", "gimp", "vlc"])
        self.assertEqual([f["status"] for f in filas], ["Sin terminar", "Ok", "Ok", "Error"])
        self.assertEqual(filas[3]["actions"], ["Upgrade", "Remove"])
        self.assertEqual(filas[2]["packages"][1]["reason"], "dependencia")

    def test_deshacer(self):
        filas = apt_helper.leer_historial(self.carpeta)
        self.assertEqual(apt_helper.pasos_para_deshacer(filas[2]), ["gimp:amd64-", "libgimp:amd64-"])
        self.assertEqual(apt_helper.pasos_para_deshacer(filas[3]), ["vlc:amd64=3.0.22-1", "xterm:amd64=400-1"])
        for fila in filas:
            self.assertTrue(apt_helper._datos_validos("undo", apt_helper.pasos_para_deshacer(fila)))


class PeticionesDeAdministrador(unittest.TestCase):
    """La parte de administrador no se fía de lo que le llega."""

    def test_validas(self):
        for accion, datos in (("install", ["gimp", "libstdc++6", "libc6:i386"]), ("remove", ["g++-15"]),
                              ("upgrade-all", []), ("refresh", []), ("undo", ["a1-", "vlc:amd64=1:3.0~rc1+b2"])):
            self.assertTrue(apt_helper._datos_validos(accion, datos), (accion, datos))

    def test_rechazadas(self):
        for accion, datos in (("install", []), ("install", ["-o", "x"]), ("install", ["./malo.deb"]),
                              ("install", ["a b"]), ("install", ["gimp\n"]), ("remove", ["--purge"]),
                              ("upgrade-all", ["x"]), ("refresh", ["x"]), ("undo", ["gimp"]),
                              ("undo", ["gimp=$(id)"]), ("dist-upgrade", []), ("", [])):
            self.assertFalse(apt_helper._datos_validos(accion, datos), (accion, datos))

    def test_errores_claros(self):
        self.assertIn("Otro gestor", apt_helper.friendly_error("E:Could not get lock /var/lib/dpkg/lock-frontend"))
        self.assertIn("conexión", apt_helper.friendly_error("Could not resolve 'deb.debian.org'"))


if __name__ == "__main__":
    unittest.main()
