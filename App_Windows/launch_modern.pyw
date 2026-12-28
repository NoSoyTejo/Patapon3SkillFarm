# -*- coding: utf-8 -*-
"""
Lanzador de la interfaz moderna de Auto-farm Patapon 3 DXD.
Doble clic para abrir la interfaz profesional (edición moderna).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from modern_gui import lanzar_gui_moderna
    lanzar_gui_moderna(dry_run=False)
except Exception as e:
    import traceback
    detalle = traceback.format_exc()
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "error_modern.txt"), "w", encoding="utf-8") as fh:
            fh.write(detalle)
    except OSError:
        pass
    try:
        import tkinter
        from tkinter import messagebox
        raiz = tkinter.Tk()
        raiz.withdraw()
        messagebox.showerror("Auto-farm Patapon - Interfaz Moderna",
                             "No se pudo abrir la interfaz moderna.\n\n" + detalle[-1500:] +
                             "\n(El detalle también está en error_modern.txt)")
    except Exception:
        pass
