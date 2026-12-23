#!/usr/bin/python3
import os
ROOT = "/tmp/opencode/titan-suite-stage/usr/share/titan/suite/Sistema"
p = os.path.join(ROOT, "Apps/Python/app/pythonkey/app.py")
s = open(p, encoding="utf-8").read()
old = '''    def start(self):
        self.window.show()
        if not self.cfg["python_setup_done"]:
            self.cfg["python_setup_done"] = True
            InterpreterDialog(self, first_run=True).show()
        elif self.cfg["check_python_updates"]:
            self.check_python_updates()'''
new = '''    def start(self):
        self.window.show()
        if not self.cfg["python_setup_done"]:
            self.cfg["python_setup_done"] = True
            if self.portable and not self._sistema_instalado():
                InterpreterDialog(self, first_run=True).show()
        elif self.cfg["check_python_updates"]:
            self.check_python_updates()

    def _sistema_instalado(self):
        """En Titan (RPM) se usa el Python del sistema sin preguntar la primera vez."""
        return not self.portable'''
assert old in s
s = s.replace(old, new, 1)
open(p, "w", encoding="utf-8").write(s)

p = os.path.join(ROOT, "Apps/Python/app/pythonkey/interpreter_dialog.py")
s = open(p, encoding="utf-8").read()
s = s.replace('''        intro = ("Python trae su propio Python («incluido»). También puede descargar otras versiones "
                 "y mantenerlas actualizadas («integrado»), o usar cualquier Python del PC («externo»).")''',
              '''        intro = ("Titan usa el Python del sistema («externo»). También puede descargar otras versiones "
                 "y mantenerlas actualizadas («integrado»), o añadir cualquier Python del equipo.")''')
open(p, "w", encoding="utf-8").write(s)
print("titan4 ok")
