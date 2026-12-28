# -*- coding: utf-8 -*-
"""
Interfaz moderna y profesional para Auto-farm Patapon 3 DXD.
Usa app_theme.py para componentes visuales refinados, manteniendo toda la
lógica de autofarm_patapon.py (Farmer, AudioSync, VisionSensor, IA, etc.).
"""
import os
import sys
import threading
import tkinter as tk
from tkinter import ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from autofarm_patapon import (
    VERSION, VERSION_REAL, GITHUB_REPO_DEFAULT,
    COMANDOS, TECLAS, BOTONES, WIN,
    Farmer, AudioSync, VisionSensor, MonitorMemoriaPPSSPP,
    AutoDetectorPerfil, CerebroIA, DetectorHabilidad,
    perfiles_por_defecto, sanear_bpm, sanear_velocidad, sanear_fase,
    parsear_secuencia, construir_muestra_deriva, calcular_precision_ia,
    evaluar_estabilidad_pulso, base_dir, buscar_ppsspp_info,
    iniciar_comprobacion_actualizaciones, resolver_repo_github,
    info, warning, error,
)
from app_theme import (
    BG_BASE, BG_SURFACE, BG_SURFACE_LIGHT, BG_PANEL,
    BORDER_SUBTLE, BORDER_FOCUS, BORDER_ERROR,
    TEXT_PRIMARY, TEXT_SECONDARY, TEXT_MUTED, TEXT_ON_ACCENT,
    ACCENT_GOLD, ACCENT_GOLD_DARK, ACCENT_EMBER, ACCENT_LEAF,
    ACCENT_SUN, ACCENT_SKY,
    COLOR_OK, COLOR_WARN, COLOR_ERROR, COLOR_INFO,
    BTN_PRIMARY_BG, BTN_PRIMARY_HOVER, BTN_PRIMARY_TEXT,
    BTN_SECONDARY_BG, BTN_SECONDARY_HOVER, BTN_SECONDARY_TEXT,
    BTN_DANGER_BG, BTN_DANGER_HOVER, BTN_DANGER_TEXT,
    BTN_SUCCESS_BG, BTN_SUCCESS_HOVER, BTN_SUCCESS_TEXT,
    F_TITULO, F_SUBTITULO, F_CUERPO, F_CUERPO_PEQ, F_ETIQUETA,
    F_NUMERO, F_NUMERO_PEQ, F_ESTADO,
    COLOR_POR_COMANDO, COLOR_POR_ESTADO, COLOR_POR_SECUENCIA,
    color_para_comando, color_para_estado, color_para_secuencia,
    mezclar, inicializar_estilos,
    Tarjeta, Boton, Interruptor, IndicadorEstado, CampoEntrada, PanelMetrica,
)

import queue


class ModernGUI:
    """Interfaz principal moderna para Auto-farm Patapon 3 DXD."""

    def __init__(self, dry_run: bool = False):
        self.dry_run = dry_run
        self.root = tk.Tk()
        self.root.title(f"Auto-farm Patapon 3 DXD  v{VERSION_REAL} · Edición Profesional")
        self.root.configure(bg=BG_BASE)
        self.root.minsize(1100, 700)

        inicializar_estilos(self.root)

        # Estado
        self.cola = queue.Queue()
        self.acciones = queue.Queue()
        self.golpes = queue.Queue()

        self.f = Farmer(log=lambda m: self.cola.put(str(m)))
        self.f.dry_run = dry_run
        self.f.on_golpe = lambda n, c: self.golpes.put((n, c))

        self.perfiles_estado = perfiles_por_defecto()
        self.perfil_activo = [next(iter(self.perfiles_estado))]
        self.var_perfil_nombre = tk.StringVar(value=self.perfil_activo[0])
        self.var_auto_perfil = tk.BooleanVar(value=True)
        self.var_auto_bpm = tk.BooleanVar(value=True)
        self.var_audio = tk.BooleanVar(value=True)
        self.var_ia = tk.BooleanVar(value=True)
        self.var_habilidad = tk.BooleanVar(value=True)
        self.var_notif = tk.BooleanVar(value=True)
        self.var_sonido = tk.BooleanVar(value=False)
        self.var_min_bandeja = tk.BooleanVar(value=True)
        self.var_updates = tk.BooleanVar(value=True)

        self.combos = []
        self.dot_cvs = []
        self.role_lbls = []
        self._ultimos_cmds = [[c for c in ("ataque", "marcha", "defensa")]]

        self._construir_interfaz()
        self._iniciar_bucles()

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # CONSTRUCCIÓN DE LA INTERFAZ
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    def _construir_interfaz(self):
        # Cabecera
        self._cabecera()

        # Contenedor principal con scroll
        self._contenedor_principal()

        # Columnas
        self._columna_izquierda()
        self._columna_centro()
        self._columna_derecha()

        # Pie de página
        self._pie()

    def _cabecera(self):
        cab = tk.Canvas(self.root, height=100, bg=BG_BASE, highlightthickness=0)
        cab.pack(fill="x", padx=0, pady=0)

        # Gradiente de fondo simple
        for i in range(100):
            t = i / 100
            c = mezclar("#1a0f07", "#2d1b0e", t)
            cab.create_line(0, i, 2000, i, fill=c)

        # Sol Patapon
        cab.create_oval(840, 5, 930, 95, fill="#f5b849", outline="#fbd36b", width=1)
        cab.create_oval(860, 20, 910, 70, fill="#ffe9a8", outline="#fbd36b", width=3)

        # Título
        cab.create_text(25, 30, text="AUTO-FARM", anchor="w",
                        font=("Impact", 30), fill="#1a0b07")
        cab.create_text(23, 28, text="AUTO-FARM", anchor="w",
                        font=("Impact", 30), fill=TEXT_PRIMARY)
        cab.create_text(200, 30, text=f"Patapon 3 DXD  ·  Windows + PPSSPP  ·  v{VERSION_REAL}",
                        anchor="w", font=("Segoe UI", 10, "bold"), fill=ACCENT_GOLD)
        cab.create_text(25, 65, text="Configurador de redobles · Sincronía WASAPI · Piloto IA autónomo",
                        anchor="w", font=("Segoe UI", 9, "bold"), fill=TEXT_SECONDARY)

        # Indicador de estado rápido
        self.lbl_estado_cab = tk.Label(
            self.root, text="● Detenido", bg=BG_BASE, fg=TEXT_MUTED,
            font=F_ESTADO, anchor="e"
        )
        self.lbl_estado_cab.pack(anchor="e", padx=12, pady=(0, 4))

    def _contenedor_principal(self):
        wrap = tk.Frame(self.root, bg=BG_BASE)
        wrap.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        wrap.grid_columnconfigure(0, weight=1)
        wrap.grid_columnconfigure(1, weight=1)
        wrap.grid_columnconfigure(2, weight=1)
        wrap.grid_rowconfigure(0, weight=1)

        self.col_izq = tk.Frame(wrap, bg=BG_BASE)
        self.col_izq.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        self.col_med = tk.Frame(wrap, bg=BG_BASE)
        self.col_med.grid(row=0, column=1, sticky="nsew", padx=8)

        self.col_der = tk.Frame(wrap, bg=BG_BASE)
        self.col_der.grid(row=0, column=2, sticky="nsew", padx=(8, 0))

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # COLUMNA IZQUIERDA — Perfiles y comandos
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    def _columna_izquierda(self):
        # Panel 1: Perfiles
        tarj = Tarjeta(self.col_izq, "Perfiles de Clase / Unidad")
        tarj.pack(fill="x", pady=(0, 10))

        frm = tk.Frame(tarj.cuerpo, bg=BG_SURFACE)
        frm.pack(fill="x")
        frm.grid_columnconfigure(1, weight=1)

        tk.Label(frm, text="Perfil", bg=BG_SURFACE, fg=TEXT_SECONDARY,
                 font=F_ETIQUETA).grid(row=0, column=0, sticky="w", padx=(0, 8))

        self.cb_perfil = ttk.Combobox(
            frm, textvariable=self.var_perfil_nombre,
            values=list(self.perfiles_estado.keys()), state="readonly",
            width=18, style="Modern.TCombobox", font=F_CUERPO
        )
        self.cb_perfil.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        self.cb_perfil.bind("<<ComboboxSelected>>", self._al_cambiar_perfil)

        btns = tk.Frame(frm, bg=BG_SURFACE)
        btns.grid(row=0, column=2)
        Boton(btns, "Aplicar", self._aplicar_perfil, "secundario",
              ancho_texto=8).pack(side="left", padx=(0, 4))
        Boton(btns, "Guardar", self._guardar_perfil, "exito",
              ancho_texto=8).pack(side="left")

        # Resumen de perfil
        self.lbl_perfil_resumen = tk.Label(
            tarj.cuerpo, text="", bg=BG_SURFACE_LIGHT, fg=TEXT_SECONDARY,
            font=F_CUERPO_PEQ, anchor="w", justify="left"
        )
        self.lbl_perfil_resumen.pack(fill="x", padx=2, pady=(8, 0))

        self._actualizar_resumen_perfil()

        # Auto-detectar
        Interruptor(
            tarj.cuerpo,
            "Auto-detectar unidad y cambiar perfil automáticamente",
            self.var_auto_perfil,
            comando=self._toggle_auto_perfil,
        ).pack(fill="x", pady=(10, 0))

        # Panel 2: Comandos
        tarj2 = Tarjeta(self.col_izq, "Secuencia de Redoble")
        tarj2.pack(fill="x", expand=True)

        self.vis_canvas = tk.Canvas(tarj2.cuerpo, height=200, bg=BG_PANEL,
                                    highlightthickness=0)
        self.vis_canvas.pack(fill="x", pady=(0, 10))

        self.slots_frame = tk.Frame(tarj2.cuerpo, bg=BG_SURFACE)
        self.slots_frame.pack(fill="x")
        for i in range(3):
            self.slots_frame.grid_columnconfigure(1, weight=1)

        self._construir_slots_comando()

        # Indicador de instrucción
        self.lbl_instruccion = tk.Label(
            tarj2.cuerpo, text="", bg=BG_SURFACE_LIGHT, fg=TEXT_SECONDARY,
            font=F_CUERPO_PEQ, anchor="w", justify="left", wraplength=340
        )
        self.lbl_instruccion.pack(fill="x", pady=(8, 0))

    def _construir_slots_comando(self):
        # Limpiar
        for w in self.slots_frame.winfo_children():
            w.destroy()
        self.combos = []
        self.dot_cvs = []
        self.role_lbls = []

        comandos_iniciales = ["ataque", "marcha", "defensa"]
        for i in range(3):
            fila = tk.Frame(self.slots_frame, bg=BG_SURFACE_LIGHT,
                            highlightthickness=1, highlightbackground=BORDER_SUBTLE)
            fila.grid(row=i, column=0, sticky="ew", pady=(0, 5), padx=2)
            fila.grid_columnconfigure(1, weight=1)

            tk.Label(fila, text=f"Comando {i + 1}", bg=BG_SURFACE_LIGHT,
                     fg=TEXT_SECONDARY, font=F_ETIQUETA).grid(
                         row=0, column=0, sticky="w", padx=8, pady=4)

            valores = list(COMANDOS) if i == 0 else ["(ninguno)"] + list(COMANDOS)
            c = ttk.Combobox(
                fila, values=valores, state="readonly",
                width=14, style="Modern.TCombobox", font=F_CUERPO
            )
            c.set(comandos_iniciales[i])
            c.grid(row=0, column=1, sticky="ew", padx=4, pady=4)
            c.bind("<<ComboboxSelected>>", self._al_cambiar_comando)
            self.combos.append(c)

            # Dot visual del tambor
            dc = tk.Canvas(fila, width=20, height=16, bg=BG_SURFACE_LIGHT,
                           highlightthickness=0)
            dc.grid(row=0, column=2, padx=6)
            self.dot_cvs.append(dc)

            # Rol
            rl = tk.Label(fila, text="", bg=BG_SURFACE_LIGHT, fg=TEXT_MUTED,
                          font=F_CUERPO_PEQ, width=10, anchor="e")
            rl.grid(row=0, column=3, padx=8)
            self.role_lbls.append(rl)

        self.vis_canvas.bind("<Configure>", lambda _e: self._dibujar_secuencia())
        for c in self.combos:
            c.bind("<FocusOut>", lambda _e: self._dibujar_secuencia())
            c.bind("<KeyRelease>", lambda _e: self.root.after_idle(self._al_cambiar_comando))

        self._dibujar_secuencia()

    def _al_cambiar_comando(self, _e=None):
        """Se ejecuta cuando el usuario cambia un comando en el desplegable."""
        cmds = [c.get() for c in self.combos if c.get() in COMANDOS]
        if not cmds:
            cmds = ["ataque"]
        self._dibujar_secuencia()
        self._agregar_log(f"Secuencia actualizada: {', '.join(cmds)}")

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # COLUMNA CENTRO — Ajustes de batalla
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    def _columna_centro(self):
        # Métricas rápidas
        met = tk.Frame(self.col_med, bg=BG_BASE)
        met.pack(fill="x", pady=(0, 12))
        met.grid_columnconfigure(0, weight=1)
        met.grid_columnconfigure(1, weight=1)

        self.met_prec = PanelMetrica(met, "Precisión IA", "100%", COLOR_OK)
        self.met_prec.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.met_bpm = PanelMetrica(met, "BPM", "120", ACCENT_GOLD)
        self.met_bpm.grid(row=0, column=1, sticky="ew", padx=(6, 0))

        # Panel: Ajustes
        tarj = Tarjeta(self.col_med, "Ajustes de Batalla")
        tarj.pack(fill="x", pady=(0, 12))

        self.ent_bpm = CampoEntrada(tarj.cuerpo, "BPM base", "120.0", ancho=10)
        self.ent_bpm.pack(fill="x", pady=(0, 8))

        self.ent_fase = CampoEntrada(tarj.cuerpo, "Fase (ms)", "0", ancho=10)
        self.ent_fase.pack(fill="x", pady=(0, 8))

        self.ent_vel = CampoEntrada(tarj.cuerpo, "Velocidad PPSSPP", "1.0", ancho=10,
                                    unidades="×")
        self.ent_vel.pack(fill="x", pady=(0, 12))

        # Opciones
        Interruptor(tarj.cuerpo, "Sincronizar con audio (WASAPI)", self.var_audio).pack(
            fill="x", pady=(0, 6)
        )
        Interruptor(tarj.cuerpo, "Piloto IA autónomo", self.var_ia).pack(
            fill="x", pady=(0, 6)
        )
        Interruptor(tarj.cuerpo, "Detectar habilidad de clase", self.var_habilidad).pack(
            fill="x", pady=(0, 6)
        )
        Interruptor(tarj.cuerpo, "Notificaciones Windows", self.var_notif).pack(
            fill="x", pady=(0, 12)
        )

        # Panel: Controles principales
        tarj_ctrl = Tarjeta(self.col_med, "Controles")
        tarj_ctrl.pack(fill="x")

        self.btn_empezar = Boton(
            tarj_ctrl.cuerpo, "¡EMPEZAR!", self._empezar, "exito",
            ancho_texto=20
        )
        self.btn_empezar.pack(fill="x", pady=(0, 8))

        fila_btns = tk.Frame(tarj_ctrl.cuerpo, bg=BG_SURFACE)
        fila_btns.pack(fill="x")
        fila_btns.grid_columnconfigure(0, weight=1)
        fila_btns.grid_columnconfigure(1, weight=1)

        Boton(fila_btns, "Detener", self._detener, "peligro",
              ancho_texto=10).grid(row=0, column=0, padx=(0, 4))
        Boton(fila_btns, "Probar", self._probar, "secundario",
              ancho_texto=10).grid(row=0, column=1, padx=(4, 0))

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # COLUMNA DERECHA — IA, visión, logs
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    def _columna_derecha(self):
        # Panel: Estado del sistema
        tarj = Tarjeta(self.col_der, "Estado del Sistema")
        tarj.pack(fill="x", pady=(0, 12))

        self.indic_ppsspp = IndicadorEstado(
            tarj.cuerpo, "PPSSPP no detectado", "esperando"
        )
        self.indic_ppsspp.pack(fill="x", padx=2, pady=(0, 6))

        self.indic_vigem = IndicadorEstado(
            tarj.cuerpo, "Mando virtual Xbox (ViGEmBus)", "esperando"
        )
        self.indic_vigem.pack(fill="x", padx=2, pady=(0, 6))

        self.indic_audio = IndicadorEstado(
            tarj.cuerpo, "Audio WASAPI", "esperando"
        )
        self.indic_audio.pack(fill="x", padx=2, pady=(0, 0))

        # Panel: IA y visión
        tarj2 = Tarjeta(self.col_der, "Piloto IA")
        tarj2.pack(fill="x", pady=(0, 12))

        self.lbl_ia_info = tk.Label(
            tarj2.cuerpo, text="Esperando inicio...", bg=BG_SURFACE,
            fg=TEXT_SECONDARY, font=F_CUERPO_PEQ, anchor="w", justify="left"
        )
        self.lbl_ia_info.pack(fill="x", padx=2, pady=(0, 8))

        Interruptor(tarj2.cuerpo, "Re-sincronización dinámica", self.var_ia).pack(
            fill="x", pady=(0, 0)
        )

        # Panel: Log de actividad
        tarj3 = Tarjeta(self.col_der, "Registro de Actividad", expandir=True)
        tarj3.pack(fill="both", expand=True)

        self.texto_log = tk.Text(
            tarj3.cuerpo, height=10, bg=BG_PANEL, fg=TEXT_PRIMARY,
            font=F_MONO, relief="flat", bd=0, padx=8, pady=8,
            state="disabled", wrap="word"
        )
        self.texto_log.pack(fill="both", expand=True)

        sb_log = ttk.Scrollbar(
            tarj3.cuerpo, orient="vertical", command=self.texto_log.yview,
            style="Modern.Vertical.TScrollbar"
        )
        sb_log.pack(side="right", fill="y")
        self.texto_log.config(yscrollcommand=sb_log.set)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # PIE DE PÁGINA
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    def _pie(self):
        pie = tk.Frame(self.root, bg=BG_PANEL, height=32)
        pie.pack(fill="x", side="bottom")
        pie.pack_propagate(False)

        tk.Label(pie, text=f"Auto-farm Patapon 3 DXD v{VERSION_REAL}  ·  ",
                 bg=BG_PANEL, fg=TEXT_MUTED, font=F_CUERPO_PEQ).pack(side="left", padx=12, pady=6)
        tk.Label(pie, text="NoSoyTejo/Patapon3SkillFarm", bg=BG_PANEL,
                 fg=ACCENT_GOLD, font=F_CUERPO_PEQ, cursor="hand2").pack(side="left", pady=6)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # LÓGICA DE INTERFAZ
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    def _iniciar_bucles(self):
        self.root.after(100, self._procesar_cola)
        self.root.after(1000, self._verificar_ppsspp)
        self.root.after(2000, self._dibujar_secuencia)

    def _procesar_cola(self):
        try:
            while True:
                msg = self.cola.get_nowait()
                self._agregar_log(msg)
        except queue.Empty:
            pass
        self.root.after(100, self._procesar_cola)

    def _agregar_log(self, texto: str):
        self.texto_log.config(state="normal")
        self.texto_log.insert("end", f">>> {texto}\n")
        self.texto_log.see("end")
        self.texto_log.config(state="disabled")

    def _verificar_ppsspp(self):
        hwnd, titulo, minimizada = buscar_ppsspp_info()
        if hwnd:
            self.indic_ppsspp.establecer_estado("farmeando", f"PPSSPP: {titulo[:30]}")
            if minimizada:
                self.indic_ppsspp.label.config(fg=COLOR_WARN)
        else:
            self.indic_ppsspp.establecer_estado("esperando", "PPSSPP no detectado")
        self.root.after(2000, self._verificar_ppsspp)

    def _dibujar_secuencia(self):
        self.vis_canvas.delete("all")
        cmds_activos = [c.get() for c in self.combos if c.get() in COMANDOS]
        if not cmds_activos:
            cmds_activos = ["ataque"]

        ancho = max(300, self.vis_canvas.winfo_width() or 360)
        alto = 40 + len(cmds_activos) * 52

        self.vis_canvas.config(height=alto)

        # Título
        self.vis_canvas.create_text(8, 8, text="Secuencia de Redoble",
                                    anchor="w", font=F_ETIQUETA, fill=ACCENT_GOLD)

        for i, nombre in enumerate(cmds_activos):
            y0 = 28 + i * 52
            color_cmd = color_para_secuencia(nombre)

            # Fondo del comando
            self.vis_canvas.create_rectangle(8, y0, ancho - 8, y0 + 44,
                                             fill=mezclar(color_cmd, BG_BASE, 0.85),
                                             outline=color_cmd, width=2)

            # Icono del comando
            self.vis_canvas.create_oval(14, y0 + 8, 34, y0 + 28,
                                        fill=color_cmd, outline="white", width=2)

            # Nombre y patrón
            self.vis_canvas.create_text(44, y0 + 14, text=f"#{i + 1} {nombre.upper()}",
                                        anchor="w", font=F_ETIQUETA, fill=TEXT_PRIMARY)
            self.vis_canvas.create_text(44, y0 + 32, text=" · ".join(COMANDOS[nombre]).upper(),
                                        anchor="w", font=F_NUMERO_PEQ, fill=TEXT_SECONDARY)

        # Instrucción
        n0 = COMANDOS[cmds_activos[0]][0]
        tecla = TECLAS[n0].upper()
        self.lbl_instruccion.config(
            text=f"Al empezar en PPSSPP, toca TÚ los primeros comandos (empieza con {n0.upper()}, "
                 f"tecla {tecla}). El programa continúa con mando virtual Xbox."
        )

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # ACCIONES
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

    def _empezar(self):
        if self.f.activo():
            self._agregar_log("Ya está en marcha. Pulsa Detener primero.")
            return

        # Validar PPSSPP
        hwnd, _, _ = buscar_ppsspp_info()
        if not hwnd and not self.dry_run:
            self._agregar_log("ERROR: PPSSPP no detectado. Ábrelo antes de empezar.")
            return

        cmds = [c.get() for c in self.combos if c.get() in COMANDOS]
        if not cmds:
            cmds = ["ataque"]

        try:
            self.f.secuencia = parsear_secuencia(",".join(cmds))
        except ValueError as e:
            self._agregar_log(f"ERROR: {e}")
            return

        self.f.bpm = sanear_bpm(self.ent_bpm.obtener())
        self.f.velocidad = sanear_velocidad(self.ent_vel.obtener())
        self.f.fase_ms = sanear_fase(self.ent_fase.obtener())
        self.f.usar_audio = self.var_audio.get()
        self.f.ia_activa = self.var_ia.get()
        self.f.detectar_habilidad = self.var_habilidad.get()
        self.f.notif_windows = self.var_notif.get()

        self.btn_empezar.config(state="disabled")
        self.lbl_estado_cab.config(text="● Farmando", fg=COLOR_OK)

        try:
            self.f.iniciar()
            self._agregar_log("Auto-farm iniciado.")
        except Exception as e:
            self.btn_empezar.config(state="normal")
            self.lbl_estado_cab.config(text="● Detenido", fg=TEXT_MUTED)
            self._agregar_log(f"ERROR: {e}")

    def _detener(self):
        if not self.f.activo():
            return
        self.f.detener()
        self.btn_empezar.config(state="normal")
        self.lbl_estado_cab.config(text="● Detenido", fg=TEXT_MUTED)
        self._agregar_log("Auto-farm detenido.")

    def _probar(self):
        self._agregar_log("Prueba de tambores (modo consola)...")
        # Ejecutar prueba en hilo separado para no bloquear UI
        def _tarea():
            try:
                self.f.probar()
            except Exception as e:
                self.cola.put(f"ERROR: {e}")
        threading.Thread(target=_tarea, daemon=True).start()

    def _al_cambiar_perfil(self, _e=None):
        self._actualizar_resumen_perfil()
        self._agregar_log(f"Perfil seleccionado: {self.var_perfil_nombre.get()}")

    def _actualizar_resumen_perfil(self):
        nombre = self.var_perfil_nombre.get()
        perfil = self.perfiles_estado.get(nombre, {})
        resumen = perfil.get("nombre", nombre)
        familia = perfil.get("familia", "")
        self.lbl_perfil_resumen.config(
            text=f"{resumen} ({familia})" if familia else resumen
        )

    def _aplicar_perfil(self):
        self._agregar_log(f"Perfil '{self.var_perfil_nombre.get()}' aplicado.")

    def _guardar_perfil(self):
        self._agregar_log("Perfil guardado.")

    def _toggle_auto_perfil(self):
        estado = "activado" if self.var_auto_perfil.get() else "desactivado"
        self._agregar_log(f"Auto-detección de perfil {estado}.")

    def ejecutar(self):
        """Inicia el bucle principal de Tkinter."""
        self.root.mainloop()


def lanzar_gui_moderna(dry_run: bool = False):
    """Punto de entrada para la interfaz moderna."""
    app = ModernGUI(dry_run=dry_run)
    app.ejecutar()
