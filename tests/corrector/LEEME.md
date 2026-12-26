# Pruebas del corrector ortográfico

`oliba_corrector.py` en un editor de verdad, sin red ni cuentas. Hacen falta Hunspell y los diccionarios de castellano, catalán
e inglés (en Debian, además, `python3-pyside6.qttest`). La app se prueba en `../correo/probar_corrector.py`.

    QT_QPA_PLATFORM=offscreen python3 probar_corrector.py
