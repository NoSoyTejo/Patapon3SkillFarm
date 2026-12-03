# -*- coding: utf-8 -*-
# Doble clic en este archivo: abre SOLO la ventana del Auto-farm (sin consola de Python).
# Debe estar en la misma carpeta que autofarm_patapon.py
import os
import sys
import traceback

CARPETA = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, CARPETA)

try:
    import autofarm_patapon
    autofarm_patapon.lanzar_gui()
except Exception:
    detalle = traceback.format_exc()
    try:
        with open(os.path.join(CARPETA, "error_autofarm.txt"), "w", encoding="utf-8") as fh:
            fh.write(detalle)
    except OSError:
        pass
    try:
        import tkinter
        from tkinter import messagebox
        raiz = tkinter.Tk()
        raiz.withdraw()
        messagebox.showerror("Auto-farm Patapon",
                             "No se pudo abrir el programa.\n\n" + detalle[-1500:] +
                             "\n(El detalle también está en error_autofarm.txt)")
    except Exception:
        pass
