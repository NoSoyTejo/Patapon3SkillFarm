# -*- coding: utf-8 -*-
"""
Asistente visual de instalación y compilación de Auto-farm Patapon 3 DXD v5.3.
Doble clic en Windows para instalar dependencias, compilar AutoFarm_Patapon.exe
(con ViGEmClient.dll + pywin32 + WASAPI) y crear accesos directos sin ventanas .bat.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import webbrowser

APP_NOMBRE = "Auto-farm Patapon 3 DXD"
APP_VERSION = "5.3"
EXE_NOMBRE = "AutoFarm_Patapon.exe"
ICONO_NOMBRE = "patapon_icon.ico"
VIGEM_RELEASES_URL = "https://github.com/nefarius/ViGEmBus/releases/latest"
INNO_URL = "https://jrsoftware.org/isdl.php"
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

EXCLUDES_PYINSTALLER = (
    "matplotlib", "numpy", "pandas", "scipy", "PIL",
    "PyQt5", "PySide6", "IPython", "pytest",
)


def carpeta_origen():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def detectar_inno_setup(rutas_extra=()):
    """Devuelve ruta a ISCC.exe si Inno Setup 6 está instalado, o None."""
    candidatas = list(rutas_extra) + [
        shutil.which("ISCC") or "",
        shutil.which("iscc") or "",
        os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Inno Setup 6", "ISCC.exe"),
        os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Inno Setup 6", "ISCC.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Inno Setup 6", "ISCC.exe"),
    ]
    for p in candidatas:
        if p and os.path.isfile(p):
            return p
    return None


def detectar_vigembus():
    """Comprueba en Windows si el servicio/driver ViGEmBus está registrado."""
    if sys.platform != "win32":
        return False
    try:
        r = subprocess.run(
            ["sc", "query", "ViGEmBus"],
            capture_output=True, text=True, timeout=4, creationflags=NO_WINDOW
        )
        if r.returncode == 0 and "ViGEmBus" in (r.stdout or ""):
            return True
    except Exception:
        pass
    sys_drv = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "drivers", "ViGEmBus.sys")
    return os.path.isfile(sys_drv)


def detectar_upx(origen=""):
    """Busca UPX opcional en PATH o carpetas comunes para comprimir aún más el .exe."""
    where_upx = shutil.which("upx")
    candidatas = [
        os.path.dirname(where_upx) if where_upx else "",
        os.path.join(origen, "upx") if origen else "",
        os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "upx"),
        r"C:\upx",
    ]
    for d in candidatas:
        if d and os.path.isfile(os.path.join(d, "upx.exe" if sys.platform == "win32" else "upx")):
            return d
    return ""


def construir_comando_pyinstaller(python_exe, vg_dir="", script_py="autofarm_patapon.py", nombre_exe="AutoFarm_Patapon", icon_ico=""):
    """Construye la línea de argumentos de PyInstaller con icono Patapon, DLLs ViGEm, UPX opcional y exclusiones ligeras."""
    cmd = [
        python_exe, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile", "--windowed", "--optimize", "2",
        "--collect-all", "vgamepad",
        "--collect-binaries", "vgamepad",
        "--collect-all", "pywin32",
        "--collect-all", "pyaudiowpatch",
        "--hidden-import", "keyboard",
    ]
    ico = icon_ico or os.path.join(os.path.dirname(os.path.abspath(script_py)), ICONO_NOMBRE)
    if ico and os.path.isfile(ico):
        sep = ";" if sys.platform == "win32" else ":"
        cmd.extend(["--icon", ico, "--add-data", f"{ico}{sep}."])
    upx_dir = detectar_upx(os.path.dirname(os.path.abspath(script_py)))
    if upx_dir:
        cmd.extend(["--upx-dir", upx_dir])
    for mod in EXCLUDES_PYINSTALLER:
        cmd.extend(["--exclude-module", mod])
    if vg_dir:
        x64 = os.path.join(vg_dir, "win", "vigem", "client", "x64", "ViGEmClient.dll")
        x86 = os.path.join(vg_dir, "win", "vigem", "client", "x86", "ViGEmClient.dll")
        if os.path.isfile(x64):
            cmd.extend(["--add-binary", f"{x64};vgamepad\\win\\vigem\\client\\x64"])
        if os.path.isfile(x86):
            cmd.extend(["--add-binary", f"{x86};vgamepad\\win\\vigem\\client\\x86"])
    cmd.extend(["--name", nombre_exe, script_py])
    return cmd


def _crear_acceso_directo_windows(destino_lnk, target_exe, work_dir, descripcion, icon_path=""):
    """Crea un acceso directo .lnk silencioso usando PowerShell COM WScript.Shell."""
    if sys.platform != "win32":
        return False
    esc = lambda s: "'" + str(s).replace("'", "''") + "'"
    icono_final = icon_path if (icon_path and os.path.isfile(icon_path)) else target_exe
    ps = (
        f'$s=(New-Object -COM WScript.Shell).CreateShortcut({esc(destino_lnk)});'
        f'$s.TargetPath={esc(target_exe)};'
        f'$s.WorkingDirectory={esc(work_dir)};'
        f'$s.Description={esc(descripcion)};'
        f'$s.IconLocation={esc(icono_final)};'
        f'$s.Save()'
    )
    r = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True, text=True, timeout=12, creationflags=NO_WINDOW
    )
    return r.returncode == 0


def abrir_asistente():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    FONDO, PERG, MARCO, ORO_BORDE, TINTA = "#24160f", "#f3e3b8", "#4e3018", "#c98a14", "#2a1608"
    CREMA, CAMPO, SUB, BTN_BORDE = "#fff8e1", "#fffdf6", "#6e4724", "#2b1608"
    VERDE, DORADO, ROJO, AZUL = "#3f7d2a", "#c98a14", "#b3261e", "#2f5f9f"

    origen = carpeta_origen()
    default_dest = (
        os.path.join(os.environ.get("LOCALAPPDATA", origen), "AutoFarmPatapon3")
        if sys.platform == "win32" else origen
    )

    root = tk.Tk()
    root.title(f"Instalador · {APP_NOMBRE} v{APP_VERSION} · Edición Final")
    ico_origen = os.path.join(origen, ICONO_NOMBRE)
    if sys.platform == "win32" and os.path.isfile(ico_origen):
        try:
            root.iconbitmap(ico_origen)
        except Exception:
            pass
    root.configure(bg=FONDO)
    root.resizable(True, True)
    W, H = 720, 690
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    root.minsize(680, 600)
    root.geometry(f"{W}x{min(H, max(580, sh - 56))}+{max(0, (sw - W) // 2)}+{max(0, (sh - H) // 2 - 20)}")

    def round_rect(cvs, x1, y1, x2, y2, r=8, **kw):
        pts = [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
        ]
        return cvs.create_polygon(pts, smooth=True, **kw)

    def mk_btn(parent, text, cmd, bg, fg="white", font=("Segoe UI", 9, "bold"), padx=12, pady=5, state="normal"):
        hov_map = {VERDE: "#498f32", DORADO: "#d89618", ROJO: "#9c2019", AZUL: "#386eb5", "#7a4a22": "#91592a", "#5e3619": "#754420"}
        hov = hov_map.get(bg, bg)
        b = tk.Button(
            parent, text=text, command=cmd, bg=bg, fg=fg,
            activebackground=hov, activeforeground=fg,
            font=font, relief="solid", bd=1,
            highlightthickness=1, highlightbackground=BTN_BORDE,
            cursor="hand2" if state == "normal" else "arrow",
            padx=padx, pady=pady, state=state,
        )
        b.bind("<Enter>", lambda _e, w=b, c=bg, h=hov: w.config(bg=h, highlightbackground="#ffd27a") if str(w.cget("state")) != "disabled" and w.cget("bg") == c else None)
        b.bind("<Leave>", lambda _e, w=b, c=bg: w.config(bg=c, highlightbackground=BTN_BORDE))
        return b

    # Cabecera Patapon con degradado atardecer, sol doble halo y siluetas guerreras
    cab = tk.Canvas(root, width=W, height=82, bg="#521515", highlightthickness=0)
    cab.pack(fill="x")

    def _mezcla(c1, c2, t):
        a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
        b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
        return "#%02x%02x%02x" % tuple(int(a[k] + (b[k] - a[k]) * t) for k in range(3))

    _cab_w = [0]

    def dibujar_cabecera(_ev=None):
        cw = max(cab.winfo_width() if cab.winfo_width() > 50 else W, W)
        if cw == _cab_w[0]:
            return
        _cab_w[0] = cw
        cab.delete("all")
        ch = 82
        h_sky = ch - 2
        for i in range(h_sky):
            t = i / h_sky
            base_c = _mezcla("#521515", "#98421b", t / 0.56) if t < 0.56 else _mezcla("#98421b", "#ee9f27", (t - 0.56) / 0.44)
            cab.create_line(0, i, cw, i, fill=base_c)
        # Sombra sutil izquierda para contraste tipográfico
        cab.create_rectangle(0, 0, int(cw * 0.55), h_sky, fill="#240b08", outline="", stipple="gray50")
        # Sol Patapon doble halo
        sx, sy = cw - 102, 46
        cab.create_oval(sx - 48, sy - 48, sx + 48, sy + 48, fill="#f5b849", outline="#fbd36b", width=1, stipple="gray25")
        cab.create_oval(sx - 32, sy - 32, sx + 32, sy + 32, fill="#ffe9a8", outline="#fbd36b", width=3)
        # Colinas y siluetas Patapon
        cab.create_polygon(0, h_sky, 0, h_sky - 14, int(cw * 0.35), h_sky - 18, int(cw * 0.62), h_sky - 12,
                           int(cw * 0.80), h_sky - 26, cw, h_sky - 15, cw, h_sky, fill="#1f0f08", outline="")
        for px, tiene_lanza in ((cw - 178, True), (cw - 134, False)):
            py = h_sky - 28
            if tiene_lanza:
                cab.create_line(px + 11, py - 20, px + 11, py + 15, fill="#1a0d06", width=2)
                cab.create_polygon(px + 11, py - 28, px + 8, py - 19, px + 14, py - 19, fill="#1a0d06", outline="")
            else:
                cab.create_line(px + 6, py + 2, px + 15, py - 7, fill="#f4b83f", width=2)
                cab.create_oval(px + 13, py - 10, px + 19, py - 4, fill="#ffe9a8", outline="")
            cab.create_oval(px - 9, py - 9, px + 9, py + 9, fill="#1a0d06", outline="#f7c85c", width=1)
            cab.create_oval(px - 6, py - 6, px + 6, py + 6, fill=CREMA, outline="")
            cab.create_oval(px - 2, py - 3, px + 3, py + 2, fill="#1a0d06", outline="")
            cab.create_rectangle(px - 5, py + 9, px - 2, py + 17, fill="#1a0d06", outline="")
            cab.create_rectangle(px + 2, py + 9, px + 5, py + 17, fill="#1a0d06", outline="")
        # Título y subtítulo
        cab.create_text(22, 28, text="INSTALADOR AUTO-FARM", anchor="w", font=("Impact", 22), fill="#1f0b06")
        cab.create_text(20, 26, text="INSTALADOR AUTO-FARM", anchor="w", font=("Impact", 22), fill=CREMA)
        cab.create_text(21, 56, text=f"{APP_NOMBRE} v{APP_VERSION} · Asistente de instalación y compilación (.exe)",
                        anchor="w", font=("Segoe UI", 9, "bold"), fill="#ffe39c")
        cab.create_line(0, ch - 1, cw, ch - 1, fill=ORO_BORDE, width=2)

    cab.bind("<Configure>", dibujar_cabecera)

    cuerpo = tk.Frame(root, bg=FONDO)
    cuerpo.pack(fill="both", expand=True, padx=10, pady=(8, 0))

    def sec_panel(parent, titulo, expand=False, pady=(0, 8)):
        ext = tk.Frame(parent, bg=MARCO, highlightthickness=1, highlightbackground=ORO_BORDE)
        ext.pack(fill="both" if expand else "x", expand=expand, pady=pady)
        top = tk.Frame(ext, bg="#3c2210", pady=4)
        top.pack(fill="x")
        tk.Label(top, text="◆", bg="#3c2210", fg="#f4b83f", font=("Segoe UI", 9, "bold")).pack(side="left", padx=(10, 4))
        tk.Label(top, text=titulo, bg="#3c2210", fg=CREMA, font=("Segoe UI", 9, "bold")).pack(side="left")
        tk.Frame(ext, bg=ORO_BORDE, height=2).pack(fill="x")
        body = tk.Frame(ext, bg=PERG, padx=10, pady=8)
        body.pack(fill="both", expand=True)
        return body

    # 1. Diagnóstico previo
    sec_diag = sec_panel(cuerpo, "1. ESTADO DEL EQUIPO", expand=False, pady=(0, 8))

    py_ok = sys.version_info >= (3, 9)
    vigem_ok = detectar_vigembus()
    inno_path = detectar_inno_setup()

    def mk_diag_card(ok, texto, extra="", btn_txt="", btn_cmd=None, btn_bg=DORADO, optional=False):
        card = tk.Frame(sec_diag, bg=CREMA, highlightthickness=1, highlightbackground="#d9c18a", padx=8, pady=4)
        card.pack(fill="x", pady=2)
        col = VERDE if ok else (SUB if optional else ROJO)
        simb = "●" if (ok or not optional) else "○"
        tk.Label(card, text=simb, bg=CREMA, fg=col, font=("Segoe UI", 10, "bold")).pack(side="left", padx=(0, 6))
        tk.Label(card, text=texto, bg=CREMA, fg=col if not optional or ok else TINTA,
                 font=("Segoe UI", 9, "bold" if (ok or not optional) else "normal")).pack(side="left")
        if btn_txt and btn_cmd:
            mk_btn(card, btn_txt, btn_cmd, btn_bg, fg="white", font=("Segoe UI", 8, "bold"), padx=8, pady=2).pack(side="right")
        elif extra:
            tk.Label(card, text=extra, bg=CREMA, fg=SUB, font=("Consolas", 8)).pack(side="right")
        return card

    mk_diag_card(py_ok, f"Python {sys.version.split()[0]} listo", extra=f"({sys.executable})")
    mk_diag_card(
        vigem_ok,
        "Driver ViGEmBus detectado (mando virtual Xbox listo)" if vigem_ok
        else "Driver ViGEmBus no detectado (necesario para mando Xbox virtual)",
        btn_txt="" if vigem_ok else "Descargar ViGEmBus",
        btn_cmd=None if vigem_ok else (lambda: webbrowser.open(VIGEM_RELEASES_URL)),
        btn_bg=DORADO,
    )
    mk_diag_card(
        bool(inno_path),
        "Inno Setup 6 detectado (puede crear Setup_AutoFarm_Patapon3.exe)" if inno_path
        else "Inno Setup 6 no detectado (opcional: solo para generar un Setup.exe clásico)",
        btn_txt="" if inno_path else "Ver Inno Setup",
        btn_cmd=None if inno_path else (lambda: webbrowser.open(INNO_URL)),
        btn_bg="#7a4a22",
        optional=True,
    )

    # 2. Carpeta destino y opciones
    sec_opc = sec_panel(cuerpo, "2. CARPETA DE DESTINO Y COMPONENTES", expand=False, pady=(0, 8))

    frm_dir = tk.Frame(sec_opc, bg=CREMA, highlightthickness=1, highlightbackground="#d9c18a", padx=8, pady=6)
    frm_dir.pack(fill="x", pady=(0, 6))
    tk.Label(frm_dir, text="Destino:", bg=CREMA, fg=TINTA, font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 6))
    var_dest = tk.StringVar(value=default_dest)
    ent_dest = tk.Entry(frm_dir, textvariable=var_dest, bg=CAMPO, fg=TINTA, font=("Consolas", 9),
                        relief="flat", bd=0, highlightthickness=1, highlightbackground="#b89862", highlightcolor=DORADO)
    ent_dest.pack(side="left", fill="x", expand=True, padx=(0, 6), ipady=4)

    def elegir_carpeta():
        sel = filedialog.askdirectory(initialdir=var_dest.get() or origen, title="Elige la carpeta de instalación")
        if sel:
            var_dest.set(os.path.normpath(sel))

    mk_btn(frm_dir, "Examinar...", elegir_carpeta, "#7a4a22", fg=CREMA, font=("Segoe UI", 8, "bold"), padx=8, pady=3).pack(side="left", padx=(0, 4))
    mk_btn(frm_dir, "Carpeta actual", lambda: var_dest.set(origen), "#5e3619", fg=CREMA, font=("Segoe UI", 8, "bold"), padx=8, pady=3).pack(side="left")

    var_deps = tk.BooleanVar(value=True)
    var_exe = tk.BooleanVar(value=True)
    var_atajos = tk.BooleanVar(value=(sys.platform == "win32"))
    var_inno = tk.BooleanVar(value=bool(inno_path))

    def toggle_opt(parent, var, texto, estado="normal"):
        habilitado = (estado == "normal")
        card = tk.Frame(
            parent,
            bg=CREMA if habilitado else "#ead9ae",
            highlightthickness=1,
            highlightbackground="#d9c18a" if habilitado else "#cbb78b",
            padx=8, pady=4,
            cursor="hand2" if habilitado else "arrow",
        )
        card.pack(fill="x", pady=2)
        cvs = tk.Canvas(card, width=20, height=20, bg=CREMA if habilitado else "#ead9ae", highlightthickness=0,
                        cursor="hand2" if habilitado else "arrow")
        cvs.pack(side="left", padx=(0, 8))
        lbl = tk.Label(
            card, text=texto,
            bg=CREMA if habilitado else "#ead9ae",
            fg=TINTA if habilitado else "#8a7355",
            font=("Segoe UI", 9, "bold" if habilitado else "normal"),
            anchor="w", cursor="hand2" if habilitado else "arrow",
        )
        lbl.pack(side="left", fill="x", expand=True)

        def pintar(*_):
            activo = bool(var.get())
            cvs.delete("all")
            if not habilitado:
                fondo_c, b_c = "#cbb994", "#a38d66"
                card.config(bg="#ead9ae", highlightbackground="#cbb78b")
                cvs.config(bg="#ead9ae")
                lbl.config(bg="#ead9ae", fg="#8a7355")
            elif activo:
                fondo_c, b_c = VERDE, "#29541b"
                card.config(bg=CREMA, highlightbackground=ORO_BORDE)
                cvs.config(bg=CREMA)
                lbl.config(bg=CREMA, fg=TINTA)
            else:
                fondo_c, b_c = CAMPO, "#b59b65"
                card.config(bg="#f8ecce", highlightbackground="#d5be87")
                cvs.config(bg="#f8ecce")
                lbl.config(bg="#f8ecce", fg=SUB)
            round_rect(cvs, 2, 2, 18, 18, r=4, fill=fondo_c, outline=b_c, width=1.5)
            if activo and habilitado:
                cvs.create_line(5, 10, 8.8, 14, 15, 6.2, fill="white", width=2.3, capstyle="round", joinstyle="round")

        def alternar(_ev=None):
            if habilitado:
                var.set(not var.get())

        def hover_card(encima):
            if not habilitado:
                return
            if encima:
                card.config(highlightbackground="#e3a72c")
            else:
                pintar()

        var.trace_add("write", pintar)
        for w in (card, cvs, lbl):
            w.bind("<Button-1>", alternar)
            w.bind("<Enter>", lambda _e: hover_card(True))
            w.bind("<Leave>", lambda _e: hover_card(False))
        pintar()
        return card

    for var, txt, estado in (
        (var_deps, "Instalar/actualizar librerías (keyboard, vgamepad, pyaudiowpatch, pywin32, pyinstaller)", "normal"),
        (var_exe, f"Compilar {EXE_NOMBRE} sin consola (incluye ViGEmClient.dll y modo optimizado)", "normal"),
        (var_atajos, "Crear acceso directo en el Escritorio y Menú Inicio", "normal" if sys.platform == "win32" else "disabled"),
        (var_inno, "Generar también instalador Setup_AutoFarm_Patapon3.exe (vía Inno Setup)", "normal" if inno_path else "disabled"),
    ):
        toggle_opt(sec_opc, var, txt, estado)

    # Botonera inferior fijada con side="bottom" antes de sec_prog para que NUNCA quede recortada por el DPI
    pie = tk.Frame(root, bg="#3c2210", padx=14, pady=9)
    pie.pack(side="bottom", fill="x")
    tk.Frame(root, bg=ORO_BORDE, height=2).pack(side="bottom", fill="x")

    # 3. Progreso y registro (ocupa solo el espacio restante entre opciones y botonera)
    sec_prog = sec_panel(cuerpo, "3. PROGRESO DE INSTALACIÓN", expand=True, pady=(0, 8))

    try:
        st_bar = ttk.Style(root)
        if "clam" in st_bar.theme_names():
            st_bar.theme_use("clam")
        st_bar.configure("Patapon.Horizontal.TProgressbar",
                         troughcolor="#dfd0a8", background=VERDE,
                         bordercolor="#b5985b", lightcolor="#55a638", darkcolor="#2e611e", thickness=16)
        estilo_barra = "Patapon.Horizontal.TProgressbar"
    except Exception:
        estilo_barra = "Horizontal.TProgressbar"

    lbl_estado = tk.Label(sec_prog, text="Listo para instalar. Pulsa «Instalar ahora» para comenzar.", bg=PERG, fg=TINTA,
                          font=("Segoe UI", 9, "bold"), anchor="w")
    lbl_estado.pack(fill="x", pady=(0, 4))

    barra = ttk.Progressbar(sec_prog, mode="determinate", maximum=100, value=0, style=estilo_barra)
    barra.pack(fill="x", pady=(0, 6))

    log_wrap = tk.Frame(sec_prog, bg="#160d07", highlightthickness=1, highlightbackground="#5e3d1e")
    log_wrap.pack(fill="both", expand=True)
    sb_log = ttk.Scrollbar(log_wrap, orient="vertical")
    sb_log.pack(side="right", fill="y")
    txt_log = tk.Text(log_wrap, height=6, bg="#160d07", fg=CREMA, font=("Consolas", 8),
                      state="disabled", wrap="word", relief="flat", padx=8, pady=6,
                      yscrollcommand=sb_log.set)
    txt_log.pack(side="left", fill="both", expand=True)
    sb_log.config(command=txt_log.yview)

    exe_generado = [None]
    instalando = [False]

    def log_ui(linea):
        def _poner():
            txt_log.config(state="normal")
            txt_log.insert("end", linea.rstrip() + "\n")
            txt_log.see("end")
            txt_log.config(state="disabled")
        try:
            root.after(0, _poner)
        except Exception:
            pass

    def progreso_ui(pct, msg):
        def _act():
            barra["value"] = pct
            lbl_estado.config(text=msg)
        try:
            root.after(0, _act)
        except Exception:
            pass

    def ejecutar_subproceso(cmd, cwd):
        proc = subprocess.Popen(
            cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW
        )
        assert proc.stdout is not None
        for linea in proc.stdout:
            s = linea.strip()
            if s:
                log_ui("  " + s)
        return proc.wait()

    def tarea_instalar():
        dest = os.path.abspath(var_dest.get().strip() or origen)
        try:
            os.makedirs(dest, exist_ok=True)
            solo_pyw = not var_exe.get()
            if solo_pyw:
                progreso_ui(8, "Copiando archivos para ejecución .pyw...")
                for fname in ("autofarm_patapon.py", "AutoFarm_Patapon.pyw", ICONO_NOMBRE, "LEEME.txt", "requirements.txt"):
                    src_f = os.path.join(origen, fname)
                    dst_f = os.path.join(dest, fname)
                    if os.path.isfile(src_f) and os.path.abspath(src_f) != os.path.abspath(dst_f):
                        shutil.copy2(src_f, dst_f)
                        log_ui(f"Copiado: {fname} -> {dest}")

            if var_deps.get():
                progreso_ui(24, "Instalando dependencias de Python...")
                log_ui(">>> Instalando keyboard, vgamepad, pyaudiowpatch, pywin32 y pyinstaller...")
                rc = ejecutar_subproceso(
                    [sys.executable, "-m", "pip", "install", "--upgrade",
                     "keyboard", "vgamepad", "pyaudiowpatch", "pywin32", "pyinstaller"],
                    dest
                )
                if rc != 0:
                    raise RuntimeError("Error instalando dependencias con pip. Revisa el registro superior.")

            exe_final = os.path.join(dest, EXE_NOMBRE)
            if var_exe.get():
                progreso_ui(52, f"Compilando {EXE_NOMBRE} (solo ejecutable, puede tardar 1-2 min)...")
                vg_dir = ""
                try:
                    import vgamepad
                    vg_dir = os.path.dirname(vgamepad.__file__)
                except Exception:
                    out = subprocess.check_output(
                        [sys.executable, "-c", "import os, vgamepad; print(os.path.dirname(vgamepad.__file__))"],
                        text=True, creationflags=NO_WINDOW
                    ).strip()
                    vg_dir = out
                script_src = os.path.join(origen, "autofarm_patapon.py")
                ico_src = os.path.join(origen, ICONO_NOMBRE)
                with tempfile.TemporaryDirectory() as tmp_comp:
                    cmd_pyi = construir_comando_pyinstaller(
                        sys.executable, vg_dir, script_src,
                        icon_ico=ico_src if os.path.isfile(ico_src) else ""
                    )
                    log_ui(">>> Compilando ejecutable único (icono Patapon + ViGEmClient.dll + pywin32) en temporal...")
                    rc = ejecutar_subproceso(cmd_pyi, tmp_comp)
                    dist_exe = os.path.join(tmp_comp, "dist", EXE_NOMBRE)
                    if rc != 0 or not os.path.isfile(dist_exe):
                        raise RuntimeError("PyInstaller no pudo generar el ejecutable. Revisa el registro.")
                    shutil.copy2(dist_exe, exe_final)
                log_ui(f">>> ¡Listo! Carpeta limpia con solo el .exe: {exe_final}")

            if var_inno.get() and inno_path and os.path.isfile(os.path.join(origen, "Instalador_Patapon.iss")):
                exe_inno_src = exe_final if os.path.isfile(exe_final) else os.path.join(origen, EXE_NOMBRE)
                if not os.path.isfile(exe_inno_src):
                    log_ui(f"! Aviso: no se encontró {EXE_NOMBRE}; se omitió la creación del Setup con Inno Setup.")
                else:
                    progreso_ui(82, f"Generando Setup_AutoFarm_Patapon3_v{APP_VERSION}.exe con Inno Setup...")
                    with tempfile.TemporaryDirectory() as tmp_inno:
                        shutil.copy2(exe_inno_src, os.path.join(tmp_inno, EXE_NOMBRE))
                        if os.path.isfile(os.path.join(origen, ICONO_NOMBRE)):
                            shutil.copy2(os.path.join(origen, ICONO_NOMBRE), os.path.join(tmp_inno, ICONO_NOMBRE))
                        shutil.copy2(os.path.join(origen, "Instalador_Patapon.iss"), os.path.join(tmp_inno, "Instalador_Patapon.iss"))
                        rc = ejecutar_subproceso([inno_path, os.path.join(tmp_inno, "Instalador_Patapon.iss")], tmp_inno)
                        setup_src = os.path.join(tmp_inno, "Output", f"Setup_AutoFarm_Patapon3_v{APP_VERSION}.exe")
                        if rc == 0 and os.path.isfile(setup_src):
                            setup_dst = os.path.join(dest, f"Setup_AutoFarm_Patapon3_v{APP_VERSION}.exe")
                            shutil.copy2(setup_src, setup_dst)
                            log_ui(f">>> Instalador clásico generado: {setup_dst}")
                        else:
                            log_ui("! Aviso: Inno Setup devolvió un error al compilar el Setup.exe.")

            target_launch = exe_final if os.path.isfile(exe_final) else os.path.join(dest, "AutoFarm_Patapon.pyw")
            ico_dest = os.path.join(dest, ICONO_NOMBRE)
            ico_lnk = ico_dest if os.path.isfile(ico_dest) else os.path.join(origen, ICONO_NOMBRE)
            if var_atajos.get() and sys.platform == "win32":
                progreso_ui(92, "Creando accesos directos...")
                desk = os.path.join(os.environ.get("USERPROFILE", ""), "Desktop")
                start_menu = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs")
                for folder in (desk, start_menu):
                    if folder and os.path.isdir(folder):
                        lnk = os.path.join(folder, f"{APP_NOMBRE}.lnk")
                        ok_lnk = _crear_acceso_directo_windows(
                            lnk, target_launch, dest, f"{APP_NOMBRE} v{APP_VERSION}", icon_path=ico_lnk
                        )
                        if ok_lnk:
                            log_ui(f">>> Acceso directo creado: {lnk}")

            exe_generado[0] = target_launch
            progreso_ui(100, "¡Instalación completada con éxito!")
            try:
                root.after(0, lambda: btn_abrir.config(state="normal"))
            except Exception:
                pass
        except Exception as exc:
            err_msg = str(exc)
            progreso_ui(0, f"Error: {err_msg}")
            log_ui(f"ERROR: {err_msg}")
            try:
                root.after(0, lambda m=err_msg: messagebox.showerror(APP_NOMBRE, m))
            except Exception:
                pass
        finally:
            instalando[0] = False
            try:
                root.after(0, lambda: btn_instalar.config(state="normal"))
            except Exception:
                pass

    def iniciar_instalacion():
        if instalando[0]:
            return
        instalando[0] = True
        btn_instalar.config(state="disabled")
        btn_abrir.config(state="disabled")
        threading.Thread(target=tarea_instalar, daemon=True).start()

    def abrir_programa():
        objetivo = exe_generado[0]
        if objetivo and os.path.isfile(objetivo):
            if objetivo.lower().endswith(".pyw"):
                subprocess.Popen([sys.executable, objetivo], cwd=os.path.dirname(objetivo), creationflags=NO_WINDOW)
            else:
                subprocess.Popen([objetivo], cwd=os.path.dirname(objetivo))
            root.destroy()

    btn_instalar = mk_btn(pie, "Instalar ahora", iniciar_instalacion, VERDE, fg="white",
                          font=("Segoe UI", 10, "bold"), padx=18, pady=6)
    btn_instalar.pack(side="left")

    btn_abrir = mk_btn(pie, "Abrir Auto-farm", abrir_programa, AZUL, fg="white",
                       font=("Segoe UI", 9, "bold"), padx=12, pady=6, state="disabled")
    btn_abrir.pack(side="left", padx=8)

    mk_btn(pie, "Salir", root.destroy, ROJO, fg="white",
           font=("Segoe UI", 9, "bold"), padx=12, pady=6).pack(side="right")

    dibujar_cabecera()
    root.update_idletasks()
    ah = min(max(H, root.winfo_reqheight() + 8), max(580, sh - 52))
    aw = min(max(W, root.winfo_reqwidth() + 8), max(680, sw - 24))
    root.geometry(f"{aw}x{ah}+{max(0, (sw - aw) // 2)}+{max(0, (sh - ah) // 2 - 14)}")
    root.mainloop()


if __name__ == "__main__":
    if "--check" in sys.argv:
        print("OK", APP_NOMBRE, APP_VERSION)
    else:
        try:
            abrir_asistente()
        except ImportError as exc:
            msg = (f"No se pudo abrir el asistente visual ({exc}).\n"
                   "Asegúrate de tener marcada la opción 'tcl/tk and IDLE' al instalar Python en Windows.")
            if sys.platform == "win32":
                import ctypes
                ctypes.windll.user32.MessageBoxW(0, msg, APP_NOMBRE, 0x10)
            sys.exit(msg)
