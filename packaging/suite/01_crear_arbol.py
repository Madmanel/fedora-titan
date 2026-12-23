#!/usr/bin/python3
import os, shutil, re, json, sys
D = "/run/media/manel/SuitKey/Sistema"
STAGE = "/tmp/opencode/titan-suite-stage"
ROOT = os.path.join(STAGE, "usr/share/titan/suite/Sistema")
if os.path.isdir(STAGE):
    shutil.rmtree(STAGE)

def ignore_for(src_name):
    ig = {"__pycache__", "datos", "windows", "runtime", "ai", "capturas", "legado", ".hidden", "desktop.ini",
          "data", "Mis programas", "Taskora.exe", "PdfParade.exe", "ConnorAi-android.apk", "connorai.log",
          "datos (copia de seguridad 2026-12-16)", "mejoras.txt", "LEEME.txt", "LEEME.md", "iniciar.bat",
          "iniciar.sh", "setup.bat", "setup.ps1", "setup.sh", "requirements.txt", "comprobar.py",
          "preparar_diccionarios.py", "suite.json", "PythonKey.bat", "PythonKey.ico", "pythonkey.ico",
          "taskora-linux-arm64", "Taskora.exe", "taskora.ico"}
    return ig

def copytree(src, dst, extra_ignore=()):
    if not os.path.isdir(src):
        print("NO EXISTE", src); return
    ig = ignore_for(os.path.basename(src)) | set(extra_ignore)
    shutil.copytree(src, dst, dirs_exist_ok=True,
                    ignore=lambda d, names: [n for n in names if n in ig])

# 1) common
copytree(os.path.join(D, "Python/comun"), os.path.join(ROOT, "Python/comun"))

# 2) apps Python
python_apps = {
    "Music": "MusicKey", "Radio": "RadioKey", "Podcast": "PodcastKey", "Tube": "TubeKey",
    "Agenda": "AgendaKey", "Fotos": "FotosKey", "Mail": "MailKey", "Chat": "ChatKey",
    "Git": "GitKey", "Torrent": "TorrentKey", "VisorSTL": "VisorSTL",
}
for dst_name, src_name in python_apps.items():
    src = os.path.join(D, "Apps", src_name)
    dst = os.path.join(ROOT, "Apps", dst_name)
    copytree(src, dst)
# ConnorAi (root file + nucleo + recursos)
ca_src = os.path.join(D, "Apps", "ConnorAi"); ca_dst = os.path.join(ROOT, "Apps", "ConnorAi")
copytree(ca_src, ca_dst, extra_ignore=("datos", "windows", "runtime", "ai"))
# PythonKey: solo app/pythonkey
pk_src = os.path.join(D, "Apps", "PythonKey", "app")
copytree(pk_src, os.path.join(ROOT, "Apps", "Python", "app"), extra_ignore=())

# 3) binarios
for src_rel, dst_rel, mode in [
    ("Apps/MediaNAS/linux/medianas-cliente", "Apps/MediaNAS/medianas-cliente", 0o755),
    ("Apps/MediaNAS/medianas.png", "Apps/MediaNAS/medianas.png", 0o644),
    ("Apps/PdfParade/PdfParade", "Apps/PdfParade/PdfParade", 0o755),
    ("Apps/PdfParade/pdfparade.png", "Apps/PdfParade/pdfparade.png", 0o644),
    ("Apps/Taskora/taskora-linux-amd64", "Apps/Taskora/taskora-linux-amd64", 0o755),
    ("Apps/Taskora/taskora.png", "Apps/Taskora/taskora.png", 0o644),
]:
    s = os.path.join(D, src_rel); d = os.path.join(ROOT, dst_rel)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copy2(s, d); os.chmod(d, mode)

print("copiado stage")
