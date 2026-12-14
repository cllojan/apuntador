#!/usr/bin/env python3
"""Lanzador del teleprompter (el código está en el paquete ``app``).

    python teleprompter.py [guion.txt]
    python teleprompter.py --cmd toggle     # controla la app ya abierta (atajos del sistema)
"""
from app.main import main

if __name__ == "__main__":
    main()
