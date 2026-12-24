"""Rutas y lista de paquetes comunes a todos los pasos."""
import os

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
CONSTRUCCION = os.path.join(os.path.dirname(REPO), "fedora-titan-build")
# Carpeta de trabajo (se puede cambiar con SUITE_TRABAJO). Fuera del repo.
TRABAJO = os.environ.get("SUITE_TRABAJO") or os.path.join(CONSTRUCCION, "suite")
STAGE = os.path.join(TRABAJO, "arbol")
SPECS = os.path.join(TRABAJO, "specs")
RPMS = os.path.join(TRABAJO, "rpms")
SISTEMA = os.path.join(STAGE, "usr/share/titan/suite/Sistema")
# De aquí los coge packaging/iso/aplicar_seleccion.sh
LOCALES = os.path.join(CONSTRUCCION, "rpms-locales")

COMUN = "suitekey-comun"
# slug -> nombre del paquete. Son los nombres originales de las apps: sin la marca del
# escritorio y sin chocar con paquetes de Fedora («git», «python»…).
PAQUETES = {
    "music": "musickey", "radio": "radiokey", "podcast": "podcastkey", "tube": "tubekey",
    "agenda": "agendakey", "visor-imagenes": "fotoskey", "mail": "mailkey", "chat": "chatkey",
    "git": "gitkey", "torrent": "torrentkey", "visorstl": "visorstl", "python": "pythonkey",
    "medianas": "medianas", "pdfparade": "pdfparade", "taskora": "taskora",
}
# Las que se construyen si no se pide otra cosa (SUITE_APPS="music radio…" o "todas").
# ConnorAi no está: tiene su propio RPM (Proyectos/ConnorAi/packaging/rpm).
ELEGIDAS = ["music", "radio", "podcast", "agenda", "pdfparade", "torrent", "git",
            "visorstl", "python", "taskora", "medianas"]
_pedidas = os.environ.get("SUITE_APPS", "").split()
if _pedidas:
    ELEGIDAS = list(PAQUETES) if _pedidas == ["todas"] else _pedidas
