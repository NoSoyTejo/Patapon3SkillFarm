# -*- coding: utf-8 -*-
"""
Lanzador de la interfaz moderna de Auto-farm Patapon 3 DXD.
Doble clic para abrir la interfaz profesional (edición moderna).
"""
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from modern_gui import lanzar_gui_moderna
    lanzar_gui_moderna(dry_run=False)
except SystemExit:
    # Salida normal (ya se mostró un mensaje de error)
    pass
except Exception as e:
    detalle = traceback.format_exc()
    # Escribir a archivo para que el usuario pueda verlo
    try:
        ruta_log = os.path.join(os.path.dirname(os.path.abspath(__file__)), "error_modern.log")
        with open(ruta_log, "w", encoding="utf-8") as fh:
            fh.write(detalle)
    except OSError:
        pass
    # Mostrar diálogo de error
    try:
        import tkinter
        from tkinter import messagebox
        raiz = tkinter.Tk()
        raiz.withdraw()
        messagebox.showerror(
            "Auto-farm Patapon - Interfaz Moderna",
            "No se pudo abrir la interfaz moderna.\n\n"
            f"Error: {e}\n\n"
            "Consulta el archivo error_modern.log para más detalles."
        )
    except Exception:
        print("ERROR CRÍTICO:", detalle)
