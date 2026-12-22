"""Permite ejecutar la tienda con `python3 -m lxstore`."""
import sys

from .app import main

if __name__ == "__main__":
    sys.exit(main())
