# -*- coding: utf-8 -*-
"""
Sistema de diseño visual para Auto-farm Patapon 3 DXD.
Paleta profesional, tipografía y componentes reutilizables para una interfaz
más limpia, elegante y fácil de mantener.
"""
import sys
from typing import Dict, Tuple, Optional

WIN = sys.platform == "win32"

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# PALETA DE COLORES — Patapon refinado (más profesional y elegante)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

# Fondos
BG_BASE = "#160b07"        # Fondo principal (más profundo y elegante)
BG_SURFACE = "#24140d"     # Superficie de tarjetas
BG_SURFACE_LIGHT = "#2f1c14"  # Superficie ligeramente más clara
BG_PANEL = "#1e100b"       # Paneles secundarios

# Bordes y división
BORDER_SUBTLE = "#3d2a1e"      # Bordes suaves
BORDER_FOCUS = "#c98a14"       # Borde activo/en foco
BORDER_ERROR = "#6b2a2a"       # Borde de error

# Texto
TEXT_PRIMARY = "#f0e6d2"       # Texto principal (crema suave)
TEXT_SECONDARY = "#c9b491"     # Texto secundario
TEXT_MUTED = "#8a7355"         # Texto secundario atenuado
TEXT_ON_ACCENT = "#1a0b07"     # Texto sobre colores de acento

# Acentos Patapon (refinados)
ACCENT_GOLD = "#d4a34e"        # Dorado principal
ACCENT_GOLD_DARK = "#a67c37"   # Dorado oscuro para hover
ACCENT_EMBER = "#c45a2e"       # Rojo anaranjado (pata)
ACCENT_EMBER_DARK = "#9b4624"
ACCENT_LEAF = "#6ab04c"        # Verde (marcha)
ACCENT_LEAF_DARK = "#4f8d3a"
ACCENT_SUN = "#e8b84c"         # Amarillo sol (chaka)
ACCENT_SUN_DARK = "#b88a37"
ACCENT_SKY = "#5b8db8"         # Azul cielo (don)
ACCENT_SKY_DARK = "#436e8c"

# Semánticos
COLOR_OK = "#4dae60"           # Verde éxito
COLOR_WARN = "#d4a34e"         # Amarillo advertencia
COLOR_ERROR = "#c45a2e"        # Rojo error
COLOR_INFO = "#5b8db8"         # Azul info

# Estados de botones
BTN_PRIMARY_BG = ACCENT_GOLD
BTN_PRIMARY_HOVER = "#e2b466"
BTN_PRIMARY_TEXT = "#1a0b07"
BTN_SECONDARY_BG = BG_SURFACE
BTN_SECONDARY_HOVER = "#352217"
BTN_SECONDARY_TEXT = TEXT_PRIMARY
BTN_DANGER_BG = "#5a2a24"
BTN_DANGER_HOVER = "#7a3a32"
BTN_DANGER_TEXT = "#f0c6c0"
BTN_SUCCESS_BG = "#2d5a3d"
BTN_SUCCESS_HOVER = "#3e7a50"
BTN_SUCCESS_TEXT = "#e0f0e0"

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# TIPOGRAFÍA
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

F_TITULO = ("Segoe UI Semibold", 13, "bold")
F_SUBTITULO = ("Segoe UI", 10, "bold")
F_CUERPO = ("Segoe UI", 10)
F_CUERPO_PEQ = ("Segoe UI", 9)
F_ETIQUETA = ("Segoe UI", 9, "bold")
F_NUMERO = ("Consolas", 11)
F_NUMERO_PEQ = ("Consolas", 9)
F_ESTADO = ("Segoe UI", 9, "bold")
F_MONO = ("Consolas", 9)

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# MAPEOS SEMÁNTICOS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

COLOR_POR_COMANDO: Dict[str, Tuple[str, str]] = {
    "pata":   (ACCENT_EMBER, ACCENT_EMBER_DARK),
    "pon":    (ACCENT_LEAF, ACCENT_LEAF_DARK),
    "chaka":  (ACCENT_SUN, ACCENT_SUN_DARK),
    "don":    (ACCENT_SKY, ACCENT_SKY_DARK),
}

# Colores por comando de secuencia completa (usado en la UI de redobles)
COLOR_POR_SECUENCIA: Dict[str, str] = {
    "ataque":   ACCENT_EMBER,    # rojo-anaranjado (ofensiva)
    "marcha":   ACCENT_LEAF,     # verde (avance)
    "defensa":  ACCENT_SUN,      # amarillo sol (guardia)
    "carga":    ACCENT_SKY,      # azul cielo (energía)
    "retirada": "#b874d8",       # púrpura (evasión)
}

def color_para_secuencia(nombre: str) -> str:
    """Devuelve el color asociado a un comando de secuencia completo."""
    return COLOR_POR_SECUENCIA.get(nombre, TEXT_SECONDARY)

COLOR_POR_ESTADO: Dict[str, str] = {
    "esperando": TEXT_MUTED,
    "farmeando": COLOR_OK,
    "en pausa": COLOR_WARN,
    "parado": TEXT_MUTED,
    "error": COLOR_ERROR,
}

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# HELPERS DE COLOR
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def mezclar(c1: str, c2: str, t: float) -> str:
    """Mezcla dos colores hexadecimales en proporción t (0..1)."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a[k] + (b[k] - a[k]) * t) for k in range(3))

def color_para_comando(nombre: str) -> str:
    """Devuelve el color principal asociado a un comando de tambor."""
    return COLOR_POR_COMANDO.get(nombre, (TEXT_SECONDARY,))[0]

def color_para_estado(estado: str) -> str:
    """Devuelve el color asociado a un estado de la aplicación."""
    return COLOR_POR_ESTADO.get(estado, TEXT_PRIMARY)

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# ESTILOS TTK
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def aplicar_estilos(estilo) -> None:
    """Configura estilos ttk modernos para Combobox y Scrollbar."""
    try:
        estilo.theme_use("clam")

        # Combobox
        estilo.configure("Modern.TCombobox",
                         fieldbackground=BG_SURFACE,
                         background=BG_SURFACE_LIGHT,
                         foreground=TEXT_PRIMARY,
                         arrowcolor=ACCENT_GOLD,
                         bordercolor=BORDER_SUBTLE,
                         lightcolor=BG_SURFACE,
                         darkcolor=BG_PANEL,
                         selectbackground=ACCENT_GOLD,
                         selectforeground=TEXT_ON_ACCENT,
                         padding=5)
        estilo.map("Modern.TCombobox",
                   fieldbackground=[("disabled", BG_PANEL), ("readonly", BG_SURFACE)],
                   background=[("disabled", BG_PANEL), ("active", BG_SURFACE_LIGHT)],
                   bordercolor=[("focus", BORDER_FOCUS), ("readonly", BORDER_SUBTLE)],
                   arrowcolor=[("disabled", TEXT_MUTED)])

        # Scrollbar vertical
        estilo.configure("Modern.Vertical.TScrollbar",
                         background=BG_SURFACE,
                         troughcolor=BG_BASE,
                         bordercolor=BORDER_SUBTLE,
                         arrowcolor=ACCENT_GOLD,
                         darkcolor=BG_PANEL,
                         lightcolor=BG_SURFACE_LIGHT,
                         width=12)
        estilo.map("Modern.Vertical.TScrollbar",
                   background=[("active", ACCENT_GOLD_DARK)])

        # Scrollbar horizontal
        estilo.configure("Modern.Horizontal.TScrollbar",
                         background=BG_SURFACE,
                         troughcolor=BG_BASE,
                         bordercolor=BORDER_SUBTLE,
                         arrowcolor=ACCENT_GOLD,
                         darkcolor=BG_PANEL,
                         lightcolor=BG_SURFACE_LIGHT,
                         width=12)
        estilo.map("Modern.Horizontal.TScrollbar",
                   background=[("active", ACCENT_GOLD_DARK)])
    except Exception:
        pass

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# COMPONENTES DE UI
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

import tkinter as tk
from tkinter import ttk


class Tarjeta(tk.Frame):
    """Tarjeta con borde sutil y sombra visual (border doble)."""

    def __init__(self, padre, titulo: Optional[str] = None, expandir: bool = False,
                 bg: str = BG_SURFACE, **kw):
        super().__init__(padre, bg=BG_BASE, **kw)
        self.pack(fill="both" if expandir else "x", expand=expandir,
                   pady=(0, 8), padx=1)

        self.ext = tk.Frame(self, bg=bg, highlightthickness=1,
                            highlightbackground=BORDER_SUBTLE, bd=0)
        self.ext.pack(fill="both", expand=True, padx=(0, 1), pady=(0, 2))

        self.cuerpo = tk.Frame(self.ext, bg=bg)
        self.cuerpo.pack(fill="both", expand=True, padx=12, pady=(10, 12))

        if titulo:
            self._agregar_titulo(titulo)

    def _agregar_titulo(self, texto: str) -> None:
        barra = tk.Frame(self.ext, bg=BG_PANEL, height=34)
        barra.pack(fill="x", side="top", before=self.cuerpo)
        barra.pack_propagate(False)

        tk.Label(barra, text="◆", bg=BG_PANEL, fg=ACCENT_GOLD,
                 font=("Segoe UI", 9, "bold")).pack(side="left", padx=(12, 6), pady=2)
        tk.Label(barra, text=texto, bg=BG_PANEL, fg=TEXT_PRIMARY,
                 font=F_ETIQUETA, anchor="w").pack(side="left", padx=(0, 12), pady=2)
        tk.Frame(barra, bg=BORDER_FOCUS, height=1).pack(side="bottom", fill="x")

    def pack_widget(self, widget, **kw):
        widget.pack(in_=self.cuerpo, **kw)
        return widget

    def grid_widget(self, widget, **kw):
        widget.grid(in_=self.cuerpo, **kw)
        return widget


class Boton(tk.Button):
    """Botón moderno con estados hover y colores semánticos."""

    def __init__(self, padre, texto: str, comando=None, estilo_boton: str = "primario",
                 ancho_texto: Optional[int] = None, **kw):
        temas = {
            "primario":   (BTN_PRIMARY_BG, BTN_PRIMARY_HOVER, BTN_PRIMARY_TEXT),
            "secundario": (BTN_SECONDARY_BG, BTN_SECONDARY_HOVER, BTN_SECONDARY_TEXT),
            "peligro":    (BTN_DANGER_BG, BTN_DANGER_HOVER, BTN_DANGER_TEXT),
            "exito":      (BTN_SUCCESS_BG, BTN_SUCCESS_HOVER, BTN_SUCCESS_TEXT),
        }
        bg, hover, fg = temas.get(estilo_boton, temas["primario"])

        super().__init__(
            padre, text=texto, command=comando,
            bg=bg, fg=fg, activebackground=hover, activeforeground=fg,
            disabledforeground=TEXT_MUTED,
            relief="flat", bd=0, highlightthickness=0,
            font=F_CUERPO, cursor="hand2",
            padx=14, pady=7, **kw
        )
        if ancho_texto:
            self.configure(width=ancho_texto)

        self._bg_normal = bg
        self._bg_hover = hover
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)

    def _on_enter(self, _e):
        if str(self.cget("state")) != "disabled":
            self.config(bg=self._bg_hover)

    def _on_leave(self, _e):
        if str(self.cget("state")) != "disabled":
            self.config(bg=self._bg_normal)

    def _on_press(self, _e):
        if str(self.cget("state")) != "disabled":
            self.config(bg=mezclar(self._bg_normal, "#000000", 0.25))

    def _on_release(self, _e):
        if str(self.cget("state")) != "disabled":
            self.config(bg=self._bg_hover)


class Interruptor(tk.Frame):
    """Toggle switch moderno con animación visual."""

    def __init__(self, padre, texto: str, variable, comando=None, **kw):
        super().__init__(padre, bg=BG_SURFACE, **kw)
        self.variable = variable
        self.comando = comando
        self.activo = bool(variable.get())

        self.canvas = tk.Canvas(self, width=44, height=22, bg=BG_SURFACE,
                                highlightthickness=0, cursor="hand2")
        self.canvas.pack(side="left", padx=(0, 10))

        self.label = tk.Label(self, text=texto, bg=BG_SURFACE, fg=TEXT_PRIMARY,
                              font=F_CUERPO, anchor="w", cursor="hand2")
        self.label.pack(side="left", fill="x", expand=True)

        self._dibujar()
        self._vincular_eventos()
        variable.trace_add("write", lambda *_: self._sincronizar())

    def _dibujar(self):
        self.canvas.delete("all")
        if self.activo:
            color_fondo = COLOR_OK
            color_borde = "#2d5a3d"
            x_circulo = 28
        else:
            color_fondo = "#3d2a1e"
            color_borde = BORDER_SUBTLE
            x_circulo = 16

        # Track
        self.canvas.create_rounded_rect = self._track
        self.canvas.create_rectangle(2, 7, 42, 15, fill=color_fondo,
                                     outline=color_borde, width=1, tags="track")
        # Círculo
        self.canvas.create_oval(x_circulo - 6, 3, x_circulo + 6, 19,
                                fill="white", outline="#e0d0b0", width=1, tags="circulo")

    def _track(self, *args):  # placeholder para compatibilidad
        pass

    def _sincronizar(self):
        self.activo = bool(self.variable.get())
        self._dibujar()

    def _alternar(self, _e=None):
        self.activo = not self.activo
        self.variable.set(self.activo)
        if self.comando:
            self.comando()

    def _vincular_eventos(self):
        for w in (self.canvas, self.label):
            w.bind("<Button-1>", self._alternar)
            w.bind("<Enter>", lambda _e: self.config(bg=mezclar(BG_SURFACE, "#ffffff", 0.05)))
            w.bind("<Leave>", lambda _e: self.config(bg=BG_SURFACE))


class IndicadorEstado(tk.Frame):
    """Indicador visual de estado con punto de color y texto."""

    def __init__(self, padre, texto: str = "", estado: str = "esperando", **kw):
        super().__init__(padre, bg=BG_BASE, **kw)
        self.punto = tk.Canvas(self, width=10, height=10, bg=BG_BASE,
                               highlightthickness=0)
        self.punto.pack(side="left", padx=(0, 8))
        self.label = tk.Label(self, text=texto, bg=BG_BASE, fg=TEXT_PRIMARY,
                              font=F_ESTADO, anchor="w")
        self.label.pack(side="left", fill="x", expand=True)
        self.establecer_estado(estado)

    def establecer_estado(self, estado: str, texto: Optional[str] = None):
        color = color_para_estado(estado)
        self.punto.delete("all")
        self.punto.create_oval(2, 2, 8, 8, fill=color, outline="#ffffff", width=1)
        self.punto.create_oval(4, 4, 6, 6, fill="white", outline="")
        if texto is not None:
            self.label.config(text=texto)

    def establecer_texto(self, texto: str):
        self.label.config(text=texto)


class CampoEntrada(tk.Frame):
    """Campo de entrada moderno con etiqueta y feedback visual."""

    def __init__(self, padre, etiqueta: str, valor: str = "", ancho: int = 10,
                 unidades: Optional[str] = None, **kw):
        super().__init__(padre, bg=BG_SURFACE, **kw)
        self.grid_columnconfigure(1, weight=1)

        self.lbl = tk.Label(self, text=etiqueta, bg=BG_SURFACE, fg=TEXT_SECONDARY,
                            font=F_ETIQUETA, anchor="w")
        self.lbl.grid(row=0, column=0, sticky="w", padx=(0, 8), pady=(0, 4))

        self.entrada = tk.Entry(self, width=ancho, bg=BG_SURFACE_LIGHT, fg=TEXT_PRIMARY,
                                insertbackground=ACCENT_GOLD, font=F_NUMERO,
                                relief="flat", bd=0, justify="center",
                                highlightthickness=1, highlightbackground=BORDER_SUBTLE,
                                highlightcolor=ACCENT_GOLD)
        self.entrada.insert(0, str(valor))
        self.entrada.grid(row=1, column=0, columnspan=2, sticky="ew",
                          padx=(0, 0), pady=(0, 6), ipady=5)

        if unidades:
            self.lbl_uni = tk.Label(self, text=unidades, bg=BG_SURFACE,
                                    fg=TEXT_MUTED, font=F_CUERPO_PEQ, anchor="e")
            self.lbl_uni.grid(row=1, column=2, sticky="e", padx=(8, 0))

    def obtener(self) -> str:
        return self.entrada.get()

    def establecer(self, valor: str):
        self.entrada.delete(0, "end")
        self.entrada.insert(0, str(valor))

    def establecer_error(self, activo: bool):
        color = BORDER_ERROR if activo else BORDER_SUBTLE
        self.entrada.config(highlightbackground=color, highlightcolor=color)


class PanelMetrica(tk.Frame):
    """Tarjeta métrica con valor grande y etiqueta pequeña."""

    def __init__(self, padre, titulo: str, valor: str = "0", color_valor: str = ACCENT_GOLD,
                 **kw):
        super().__init__(padre, bg=BG_SURFACE, highlightthickness=1,
                         highlightbackground=BORDER_SUBTLE, bd=0, **kw)
        self.pack(fill="x", pady=(0, 6))

        tk.Label(self, text=titulo, bg=BG_SURFACE, fg=TEXT_MUTED,
                 font=F_CUERPO_PEQ, anchor="w").pack(anchor="w", padx=12, pady=(10, 2))

        self.lbl_valor = tk.Label(self, text=valor, bg=BG_SURFACE, fg=color_valor,
                                  font=("Consolas", 20, "bold"), anchor="w")
        self.lbl_valor.pack(anchor="w", padx=12, pady=(0, 10))

    def actualizar(self, valor: str, color: Optional[str] = None):
        self.lbl_valor.config(text=valor)
        if color:
            self.lbl_valor.config(fg=color)


# Conveniencia: aplicar estilos al iniciar
def inicializar_estilos(root):
    """Aplica estilos ttk modernos a la aplicación."""
    estilo = ttk.Style(root)
    aplicar_estilos(estilo)
    return estilo
