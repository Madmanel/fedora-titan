#!/usr/bin/python3
"""Quita cualquier FramelessWindowHint que quede en las apps (decoración nativa de Wayfire)."""
import os, re, glob
ROOT = "/tmp/opencode/titan-suite-stage/usr/share/titan/suite/Sistema"
for f in glob.glob(os.path.join(ROOT, "**", "*.py"), recursive=True):
    try: s = open(f, encoding="utf-8").read()
    except Exception: continue
    o = s
    s = re.sub(r'\.setWindowFlag\(\s*Qt\.(?:WindowType\.)?FramelessWindowHint\s*,\s*True\s*\)',
               '.setWindowFlag(Qt.WindowType.FramelessWindowHint, False)', s)
    s = re.sub(r'\.setWindowFlags\([^\n]*FramelessWindowHint[^\n]*\)',
               lambda m: m.group(0).replace(' | Qt.WindowType.FramelessWindowHint', '').replace(' | Qt.FramelessWindowHint', '')
                                     .replace('Qt.WindowType.FramelessWindowHint | ', '').replace('Qt.FramelessWindowHint | ', '')
                                     .replace('Qt.WindowType.FramelessWindowHint, ', '').replace('Qt.FramelessWindowHint, ', ''), s)
    if s != o:
        open(f, "w", encoding="utf-8").write(s)
        print("frameless corregido:", os.path.relpath(f, ROOT))
