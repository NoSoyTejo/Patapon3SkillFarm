#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Auto-farm de class skills para Patapon 3 DXD en PPSSPP (PC, Windows).  v5.3 (Edición Final)

 - Ventana única con temática tribal de Patapon (3 columnas): eliges hasta 3 comandos,
   velocidad acelerada de PPSSPP (1x..4x), pulsas ¡EMPEZAR!, tocas los primeros comandos
   y el programa sigue solo con un mando virtual Xbox (ViGEmBus).
 - Vinculación en vivo con la ventana de PPSSPP (detecta si está abierto o minimizado).
 - Sincronía opcional con el audio real del juego (WASAPI loopback + PLL/FLL), Piloto IA
   con reajuste suave de 5 muestras y alertas sonoras al perder/recuperar el Fever.
 - Con argumentos funciona por consola (python autofarm_patapon.py --help).
"""
import argparse
import array
import base64
import bisect
import collections
import ctypes
import datetime
import gc
import json
import math
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import zipfile
from xml.sax.saxutils import escape as _xml_escape

try:
    # Ejecutado como paquete (import autofarm_patapon)
    from .constants import (
    VERSION, GITHUB_REPO_DEFAULT, BOTONES, TECLAS, COMANDOS, WIN, obtener_version,
)
    from .windows_api import (
        base_dir, ruta_icono_patapon, habilitar_dpi_windows,
        user32, kernel32, gdi32, shell32,
        _RECT, _BITMAPINFOHEADER, _GUID, _NOTIFYICONDATAW, _FLASHWINFO,
        _POINT, _MSG, _WNDPROC, _WNDCLASSEXW, _MEMORY_BASIC_INFORMATION,
    )
    from .updates import (
        parsear_version, es_version_mas_nueva, resolver_repo_github,
        _url_actualizacion_segura, seleccionar_assets_release,
        buscar_actualizacion_github, planificar_estrategia_actualizacion,
        descargar_archivo_actualizacion, _validar_cabecera_pe_exe,
        _ps_quote, _lanzar_script_reemplazo_windows, _extraer_zip_actualizacion,
        ejecutar_auto_actualizacion, iniciar_comprobacion_actualizaciones,
    )
    from .logging_utils import info, warning, error, critical, set_output, LogRedirector, exception
except ImportError:
    # Ejecutado directamente: python autofarm_patapon.py
    import os as _os, sys as _sys
    _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
    _modulos_faltantes = []
    for _m in ("constants", "windows_api", "updates", "logging_utils"):
        try:
            __import__(_m)
        except ImportError:
            _modulos_faltantes.append(_m + ".py")
    if _modulos_faltantes:
        _lista = "\n  - ".join(_modulos_faltantes)
        raise ImportError(
            f"Faltan los siguientes archivos obligatorios junto a autofarm_patapon.py:\n  - {_lista}\n"
            "Copia todos los archivos de la carpeta App_Windows/ al mismo directorio."
        )
    from constants import (
        VERSION, GITHUB_REPO_DEFAULT, BOTONES, TECLAS, COMANDOS, WIN, obtener_version,
    )
    from windows_api import (
        base_dir, ruta_icono_patapon, habilitar_dpi_windows,
        user32, kernel32, gdi32, shell32,
        _RECT, _BITMAPINFOHEADER, _GUID, _NOTIFYICONDATAW, _FLASHWINFO,
        _POINT, _MSG, _WNDPROC, _WNDCLASSEXW, _MEMORY_BASIC_INFORMATION,
    )
    from updates import (
        parsear_version, es_version_mas_nueva, resolver_repo_github,
        _url_actualizacion_segura, seleccionar_assets_release,
        buscar_actualizacion_github, planificar_estrategia_actualizacion,
        descargar_archivo_actualizacion, _validar_cabecera_pe_exe,
        _ps_quote, _lanzar_script_reemplazo_windows, _extraer_zip_actualizacion,
        ejecutar_auto_actualizacion, iniciar_comprobacion_actualizaciones,
    )
    from logging_utils import info, warning, error, critical, set_output, LogRedirector, exception

# --- Inicialización de logging estructurado --------------------------------
VERSION_REAL = obtener_version()
info(f"=== Auto-farm Patapon 3 DXD v{VERSION_REAL} iniciado ===")
info(f"Directorio base: {base_dir()}")
info(f"Plataforma: {sys.platform} | Python: {sys.version.split()[0]}")

# Redirigir stdout/stderr al logger para capturar prints no intencionados
sys.stdout = LogRedirector("INFO")
sys.stderr = LogRedirector("ERROR")

if WIN:
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    gdi32 = ctypes.windll.gdi32
    user32.IsWindow.argtypes = [ctypes.c_void_p]
    user32.IsIconic.argtypes = [ctypes.c_void_p]
    user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
    user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
    user32.GetDC.argtypes = [ctypes.c_void_p]
    user32.GetDC.restype = ctypes.c_void_p
    user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    user32.ReleaseDC.restype = ctypes.c_int

    class _RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    class _BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", ctypes.c_uint32),
            ("biWidth", ctypes.c_int32),
            ("biHeight", ctypes.c_int32),
            ("biPlanes", ctypes.c_uint16),
            ("biBitCount", ctypes.c_uint16),
            ("biCompression", ctypes.c_uint32),
            ("biSizeImage", ctypes.c_uint32),
            ("biXPelsPerMeter", ctypes.c_int32),
            ("biYPelsPerMeter", ctypes.c_int32),
            ("biClrUsed", ctypes.c_uint32),
            ("biClrImportant", ctypes.c_uint32),
        ]

    user32.GetClientRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(_RECT)]
    user32.GetClientRect.restype = ctypes.c_bool
    gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
    gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
    gdi32.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
    gdi32.CreateCompatibleBitmap.restype = ctypes.c_void_p
    gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    gdi32.SelectObject.restype = ctypes.c_void_p
    gdi32.SetStretchBltMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
    gdi32.SetStretchBltMode.restype = ctypes.c_int
    gdi32.StretchBlt.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint32]
    gdi32.StretchBlt.restype = ctypes.c_bool
    gdi32.GetDIBits.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint,
                                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
    gdi32.GetDIBits.restype = ctypes.c_int
    gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
    gdi32.DeleteObject.restype = ctypes.c_bool
    gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
    gdi32.DeleteDC.restype = ctypes.c_bool

    shell32 = ctypes.windll.shell32

    class _GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", ctypes.c_uint32),
            ("Data2", ctypes.c_uint16),
            ("Data3", ctypes.c_uint16),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    class _NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.c_uint32),
            ("hWnd", ctypes.c_void_p),
            ("uID", ctypes.c_uint32),
            ("uFlags", ctypes.c_uint32),
            ("uCallbackMessage", ctypes.c_uint32),
            ("hIcon", ctypes.c_void_p),
            ("szTip", ctypes.c_wchar * 128),
            ("dwState", ctypes.c_uint32),
            ("dwStateMask", ctypes.c_uint32),
            ("szInfo", ctypes.c_wchar * 256),
            ("uTimeoutOrVersion", ctypes.c_uint32),
            ("szInfoTitle", ctypes.c_wchar * 64),
            ("dwInfoFlags", ctypes.c_uint32),
            ("guidItem", _GUID),
            ("hBalloonIcon", ctypes.c_void_p),
        ]

    class _FLASHWINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.c_uint32),
            ("hwnd", ctypes.c_void_p),
            ("dwFlags", ctypes.c_uint32),
            ("uCount", ctypes.c_uint32),
            ("dwTimeout", ctypes.c_uint32),
        ]

    shell32.Shell_NotifyIconW.argtypes = [ctypes.c_uint32, ctypes.POINTER(_NOTIFYICONDATAW)]
    shell32.Shell_NotifyIconW.restype = ctypes.c_bool
    user32.LoadImageW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
    user32.LoadImageW.restype = ctypes.c_void_p
    user32.DestroyIcon.argtypes = [ctypes.c_void_p]
    user32.DestroyIcon.restype = ctypes.c_bool
    user32.CreateWindowExW.argtypes = [
        ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
    ]
    user32.CreateWindowExW.restype = ctypes.c_void_p
    user32.DestroyWindow.argtypes = [ctypes.c_void_p]
    user32.DestroyWindow.restype = ctypes.c_bool
    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    user32.FlashWindowEx.argtypes = [ctypes.POINTER(_FLASHWINFO)]
    user32.FlashWindowEx.restype = ctypes.c_bool

    class _POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    class _MSG(ctypes.Structure):
        _fields_ = [
            ("hwnd", ctypes.c_void_p),
            ("message", ctypes.c_uint),
            ("wParam", ctypes.c_size_t),
            ("lParam", ctypes.c_ssize_t),
            ("time", ctypes.c_uint32),
            ("pt", _POINT),
        ]

    _WNDPROC = ctypes.WINFUNCTYPE(
        ctypes.c_ssize_t, ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t
    )

    class _WNDCLASSEXW(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.c_uint),
            ("style", ctypes.c_uint),
            ("lpfnWndProc", _WNDPROC),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", ctypes.c_void_p),
            ("hIcon", ctypes.c_void_p),
            ("hCursor", ctypes.c_void_p),
            ("hbrBackground", ctypes.c_void_p),
            ("lpszMenuName", ctypes.c_wchar_p),
            ("lpszClassName", ctypes.c_wchar_p),
            ("hIconSm", ctypes.c_void_p),
        ]

    kernel32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
    kernel32.GetModuleHandleW.restype = ctypes.c_void_p
    user32.RegisterClassExW.argtypes = [ctypes.POINTER(_WNDCLASSEXW)]
    user32.RegisterClassExW.restype = ctypes.c_uint16
    user32.UnregisterClassW.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p]
    user32.UnregisterClassW.restype = ctypes.c_bool
    user32.DefWindowProcW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
    user32.DefWindowProcW.restype = ctypes.c_ssize_t
    user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
    user32.PostMessageW.restype = ctypes.c_bool
    user32.PostQuitMessage.argtypes = [ctypes.c_int]
    user32.PostQuitMessage.restype = None
    user32.GetMessageW.argtypes = [ctypes.POINTER(_MSG), ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint]
    user32.GetMessageW.restype = ctypes.c_int
    user32.TranslateMessage.argtypes = [ctypes.POINTER(_MSG)]
    user32.TranslateMessage.restype = ctypes.c_bool
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(_MSG)]
    user32.DispatchMessageW.restype = ctypes.c_ssize_t
    user32.CreatePopupMenu.argtypes = []
    user32.CreatePopupMenu.restype = ctypes.c_void_p
    user32.AppendMenuW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_wchar_p]
    user32.AppendMenuW.restype = ctypes.c_bool
    user32.SetMenuDefaultItem.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint]
    user32.SetMenuDefaultItem.restype = ctypes.c_bool
    user32.TrackPopupMenu.argtypes = [
        ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
    ]
    user32.TrackPopupMenu.restype = ctypes.c_int
    user32.DestroyMenu.argtypes = [ctypes.c_void_p]
    user32.DestroyMenu.restype = ctypes.c_bool
    user32.GetCursorPos.argtypes = [ctypes.POINTER(_POINT)]
    user32.GetCursorPos.restype = ctypes.c_bool
    user32.RegisterWindowMessageW.argtypes = [ctypes.c_wchar_p]
    user32.RegisterWindowMessageW.restype = ctypes.c_uint
    user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    user32.GetWindowThreadProcessId.restype = ctypes.c_uint32
    user32.MapVirtualKeyW.argtypes = [ctypes.c_uint, ctypes.c_uint]
    user32.MapVirtualKeyW.restype = ctypes.c_uint
    user32.VkKeyScanW.argtypes = [ctypes.c_wchar]
    user32.VkKeyScanW.restype = ctypes.c_short
    user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(_RECT)]
    user32.GetWindowRect.restype = ctypes.c_bool

    class _MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.c_uint32),
            ("rcMonitor", _RECT),
            ("rcWork", _RECT),
            ("dwFlags", ctypes.c_uint32),
        ]

    user32.MonitorFromWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    user32.MonitorFromWindow.restype = ctypes.c_void_p
    user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MONITORINFO)]
    user32.GetMonitorInfoW.restype = ctypes.c_bool

    class _MEMORY_BASIC_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BaseAddress", ctypes.c_void_p),
            ("AllocationBase", ctypes.c_void_p),
            ("AllocationProtect", ctypes.c_uint32),
            ("RegionSize", ctypes.c_size_t),
            ("State", ctypes.c_uint32),
            ("Protect", ctypes.c_uint32),
            ("Type", ctypes.c_uint32),
        ]

    kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_uint32]
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_bool
    kernel32.VirtualQueryEx.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(_MEMORY_BASIC_INFORMATION), ctypes.c_size_t
    ]
    kernel32.VirtualQueryEx.restype = ctypes.c_size_t
    kernel32.ReadProcessMemory.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)
    ]
    kernel32.ReadProcessMemory.restype = ctypes.c_bool
    kernel32.QueryFullProcessImageNameW.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_uint32)
    ]
    kernel32.QueryFullProcessImageNameW.restype = ctypes.c_bool
    kernel32.CreateWaitableTimerExW.argtypes = [
        ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32
    ]
    kernel32.CreateWaitableTimerExW.restype = ctypes.c_void_p
    kernel32.CreateWaitableTimerW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    kernel32.CreateWaitableTimerW.restype = ctypes.c_void_p
    kernel32.SetWaitableTimer.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_int64), ctypes.c_long,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool,
    ]
    kernel32.SetWaitableTimer.restype = ctypes.c_bool
    kernel32.CancelWaitableTimer.argtypes = [ctypes.c_void_p]
    kernel32.CancelWaitableTimer.restype = ctypes.c_bool
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel32.WaitForSingleObject.restype = ctypes.c_uint32


def base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def ruta_icono_patapon():
    """Devuelve la ruta existente de patapon_icon.ico o None."""
    candidatas = [
        os.path.join(getattr(sys, "_MEIPASS", ""), "patapon_icon.ico") if getattr(sys, "_MEIPASS", None) else "",
        os.path.join(base_dir(), "patapon_icon.ico"),
    ]
    for ico in candidatas:
        if ico and os.path.isfile(ico):
            return ico
    return None


def aplicar_icono_ventana(root):
    """Aplica el icono Patapon (.ico) a la ventana y barra de tareas en Windows."""
    if not WIN:
        return False
    ico = ruta_icono_patapon()
    if ico:
        try:
            root.iconbitmap(ico)
            return True
        except Exception:
            pass
    return False


_ppsspp_cache = [None, "", 0.0]
_ppsspp_cache_lock = threading.Lock()


def buscar_ppsspp_info():
    """Devuelve (hwnd, titulo, minimizada) de PPSSPP o (None, '', False)."""
    if not WIN:
        return None, "", False
    ahora = time.monotonic()
    with _ppsspp_cache_lock:
        hwnd_c, tit_c, t_c = _ppsspp_cache
        if hwnd_c and user32.IsWindow(hwnd_c) and user32.IsWindowVisible(hwnd_c):
            if ahora - t_c < 10.0:
                return hwnd_c, tit_c, bool(user32.IsIconic(hwnd_c))
    encontrados = []
    PROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            cls = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, cls, 256)
            n = user32.GetWindowTextLengthW(hwnd)
            tit = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, tit, n + 1)
            es_clase = cls.value == "PPSSPPWnd"
            if es_clase or tit.value.lower().startswith("ppsspp"):
                encontrados.append((es_clase, hwnd, tit.value))
        return True

    user32.EnumWindows(PROC(cb), 0)
    encontrados.sort(key=lambda x: (bool(x[0]), int(x[1] or 0)), reverse=True)
    with _ppsspp_cache_lock:
        if not encontrados:
            _ppsspp_cache[:] = [None, "", ahora]
            return None, "", False
        _, hwnd, titulo = encontrados[0]
        _ppsspp_cache[:] = [hwnd, titulo, ahora]
    return hwnd, titulo, bool(user32.IsIconic(hwnd))


def buscar_ppsspp():
    hwnd, _, _ = buscar_ppsspp_info()
    return hwnd


def enfocar_ppsspp():
    hwnd, titulo, minimizada = buscar_ppsspp_info()
    if not hwnd:
        return False, "No se detectó PPSSPP abierto."
    if minimizada:
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    try:
        user32.SetForegroundWindow(hwnd)
    except Exception:
        pass
    return True, titulo


_VK_ESPECIALES = {
    "space": (0x20, False),
    "espacio": (0x20, False),
    "enter": (0x0D, False),
    "return": (0x0D, False),
    "tab": (0x09, False),
    "esc": (0x1B, False),
    "escape": (0x1B, False),
    "backspace": (0x08, False),
    "shift": (0x10, False),
    "ctrl": (0x11, False),
    "alt": (0x12, False),
    "left": (0x25, True),
    "izquierda": (0x25, True),
    "up": (0x26, True),
    "arriba": (0x26, True),
    "right": (0x27, True),
    "derecha": (0x27, True),
    "down": (0x28, True),
    "abajo": (0x28, True),
    "-": (0xBD, False),
    "=": (0xBB, False),
    ",": (0xBC, False),
    ".": (0xBE, False),
    "/": (0xBF, False),
    ";": (0xBA, False),
    "'": (0xDE, False),
    "[": (0xDB, False),
    "]": (0xDD, False),
    "\\": (0xDC, False),
    "`": (0xC0, False),
}
for _fn_i in range(1, 13):
    _VK_ESPECIALES[f"f{_fn_i}"] = (0x6F + _fn_i, False)

_SCAN_FALLBACK = {
    "a": 0x1E, "b": 0x30, "c": 0x2E, "d": 0x20, "e": 0x12, "f": 0x21,
    "g": 0x22, "h": 0x23, "i": 0x17, "j": 0x24, "k": 0x25, "l": 0x26,
    "m": 0x32, "n": 0x31, "o": 0x18, "p": 0x19, "q": 0x10, "r": 0x13,
    "s": 0x1F, "t": 0x14, "u": 0x16, "v": 0x2F, "w": 0x11, "x": 0x2D,
    "y": 0x15, "z": 0x2C,
    "0": 0x0B, "1": 0x02, "2": 0x03, "3": 0x04, "4": 0x05,
    "5": 0x06, "6": 0x07, "7": 0x08, "8": 0x09, "9": 0x0A,
    "-": 0x0C, "=": 0x0D, ",": 0x33, ".": 0x34, "/": 0x35,
    ";": 0x27, "'": 0x28, "[": 0x1A, "]": 0x1B, "\\": 0x2B, "`": 0x29,
    "space": 0x39, "espacio": 0x39, "enter": 0x1C, "return": 0x1C,
    "tab": 0x0F, "esc": 0x01, "escape": 0x01, "backspace": 0x0E,
    "up": 0x48, "arriba": 0x48, "left": 0x4B, "izquierda": 0x4B,
    "right": 0x4D, "derecha": 0x4D, "down": 0x50, "abajo": 0x50,
}

_PROCESOS_IGNORAR_SIEMPRE = {
    "ppssppwindows.exe", "ppssppwindows64.exe", "ppsspp.exe", "ppssppqt.exe", "ppssppsdl.exe",
    "autofarm_patapon.exe", "autofarm_patapon3.exe", "python.exe", "pythonw.exe", "py.exe",
    "explorer.exe", "dwm.exe", "taskmgr.exe", "shellexperiencehost.exe", "searchhost.exe",
    "startmenuexperiencehost.exe", "applicationframehost.exe", "lockapp.exe", "snippingtool.exe",
    "screenclippinghost.exe", "systemsettings.exe", "textinputhost.exe",
    "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "opera_gx.exe",
    "vivaldi.exe", "arc.exe", "waterfox.exe",
    "vlc.exe", "mpv.exe", "mpc-hc64.exe", "mpc-hc.exe", "potplayermini64.exe", "obs64.exe", "obs32.exe",
}

_PROCESOS_ESCRITORIO_VENTANA = {
    "discord.exe", "spotify.exe", "slack.exe", "telegram.exe", "whatsapp.exe",
    "code.exe", "notepad.exe", "notepad++.exe", "windowsterminal.exe", "cmd.exe",
    "powershell.exe", "pwsh.exe", "steam.exe", "steamwebhelper.exe", "epicgameslauncher.exe",
    "winword.exe", "excel.exe", "powerpnt.exe", "onenote.exe",
}

_PREFIJOS_JUEGOS_CONOCIDOS = (
    "retroarch", "dolphin", "pcsx2", "rpcs3", "yuzu", "ryujinx", "cemu", "duckstation",
    "xenia", "citra", "azahar", "melonds", "desmume", "mgba", "vita3k", "shadps4",
    "robloxplayer", "minecraft", "javaw", "osu!", "terraria", "stardew", "genshinimpact",
    "starrail", "zenlesszonezero", "wuthering", "valorant", "league of legends",
    "rocketleague", "eldenring", "darksouls", "sekiro", "armoredcore6", "monsterhunter",
    "hollow_knight", "silksong", "balatro", "hades", "deadcells", "slaythespire",
    "factorio", "rimworld", "cs2", "dota2", "r5apex", "fortnite", "overwatch",
    "warframe", "pathofexile", "diablo", "cyberpunk2077", "witcher3", "gta5", "gtav",
    "rdr2", "palworld", "helldivers2",
)


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_int32),
        ("dy", ctypes.c_int32),
        ("mouseData", ctypes.c_uint32),
        ("dwFlags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_uint16),
        ("wScan", ctypes.c_uint16),
        ("dwFlags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", ctypes.c_uint32),
        ("wParamL", ctypes.c_uint16),
        ("wParamH", ctypes.c_uint16),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", _MOUSEINPUT),
        ("ki", _KEYBDINPUT),
        ("hi", _HARDWAREINPUT),
    ]


class _INPUT(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_uint32),
        ("union", _INPUT_UNION),
    ]


if WIN:
    user32.SendInput.argtypes = [ctypes.c_uint, ctypes.POINTER(_INPUT), ctypes.c_int]
    user32.SendInput.restype = ctypes.c_uint


def construir_lparam_tecla(scan, key_up=False, extendida=False):
    """Construye el parámetro lParam Win32 para WM_KEYDOWN/WM_KEYUP compatible con c_ssize_t."""
    lp = 1 | ((int(scan) & 0xFF) << 16)
    if extendida:
        lp |= (1 << 24)
    if key_up:
        lp |= (1 << 30) | (1 << 31)
    if ctypes.sizeof(ctypes.c_void_p) == 4 and lp >= 0x80000000:
        lp -= 0x100000000
    return lp


_VK_SCAN_CACHE = {}


def resolver_vk_scan(tecla):
    """Devuelve (vk, scan, extendida) para enviar teclas por mensaje directo de ventana."""
    t = str(tecla or "a").strip().lower()
    if not t:
        t = "a"
    cached = _VK_SCAN_CACHE.get(t)
    if cached is not None:
        return cached
    extendida = False
    if t in _VK_ESPECIALES:
        vk, extendida = _VK_ESPECIALES[t]
    elif len(t) == 1:
        vk = 0
        if WIN:
            try:
                res = int(user32.VkKeyScanW(t))
                if res != -1:
                    vk = res & 0xFF
            except Exception:
                vk = 0
        if not vk:
            ch = t.upper()
            vk = ord(ch) if ("A" <= ch <= "Z" or "0" <= ch <= "9") else ord("A")
    else:
        vk = ord(t[0].upper()) if ("a" <= t[0] <= "z" or "0" <= t[0] <= "9") else 0x41

    scan = 0
    if WIN:
        try:
            scan = int(user32.MapVirtualKeyW(vk, 0)) & 0xFF
        except Exception:
            scan = 0
    if not scan:
        scan = _SCAN_FALLBACK.get(t, _SCAN_FALLBACK.get(chr(vk).lower() if 0x20 <= vk <= 0x7A else "", 0))
    res_tup = (vk, scan, extendida)
    if len(_VK_SCAN_CACHE) < 128:
        _VK_SCAN_CACHE[t] = res_tup
    return res_tup


def es_ventana_ppsspp_en_foco(hwnd):
    """Devuelve True solo si la ventana en primer plano pertenece a PPSSPP y no está minimizada."""
    if not WIN or not hwnd:
        return False
    try:
        if not user32.IsWindow(hwnd) or user32.IsIconic(hwnd):
            return False
        fg = user32.GetForegroundWindow()
        if not fg:
            return False
        if int(fg) == int(hwnd):
            return True
        pid_fg = ctypes.c_uint32(0)
        pid_pp = ctypes.c_uint32(0)
        user32.GetWindowThreadProcessId(fg, ctypes.byref(pid_fg))
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_pp))
        return bool(pid_fg.value and pid_pp.value and pid_fg.value == pid_pp.value and int(pid_fg.value) != os.getpid())
    except Exception:
        return False


def _enviar_scancode_sendinput(vk, scan, key_up=False, extendida=False):
    """Emite una pulsación o suelta hardware (Raw Input compatible) vía Win32 SendInput."""
    if not WIN:
        return False
    flags = 0x0008  # KEYEVENTF_SCANCODE
    if not scan:
        flags = 0
    if extendida:
        flags |= 0x0001  # KEYEVENTF_EXTENDEDKEY
    if key_up:
        flags |= 0x0002  # KEYEVENTF_KEYUP
    inp = _INPUT()
    inp.type = 1  # INPUT_KEYBOARD
    inp.union.ki = _KEYBDINPUT(
        wVk=0 if scan else (int(vk) & 0xFFFF),
        wScan=int(scan) & 0xFF,
        dwFlags=flags,
        time=0,
        dwExtraInfo=0,
    )
    return user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT)) == 1


def liberar_teclas_ventana(hwnd, teclas, post_fn=None):
    """Envía WM_KEYUP directo al HWND de PPSSPP para todas las teclas indicadas (aislado de otras apps)."""
    if not hwnd or not teclas:
        return False
    if post_fn is None:
        if not WIN or not user32.IsWindow(hwnd):
            return False
        post_fn = user32.PostMessageW
    ok_all = True
    vistos = set()
    for t in teclas:
        k = str(t or "").strip().lower()
        if not k or k in vistos:
            continue
        vistos.add(k)
        vk, scan, ext = resolver_vk_scan(k)
        lp_up = construir_lparam_tecla(scan, key_up=True, extendida=ext)
        try:
            if not bool(post_fn(hwnd, 0x0101, vk, lp_up)):
                ok_all = False
        except Exception:
            ok_all = False
    return ok_all


def enviar_tecla_ventana(hwnd, tecla, mantener_s=0.04, post_fn=None, sleep_fn=time.sleep):
    """Envía pulsación y suelta garantizada a PPSSPP sin afectar otras ventanas/juegos en foco."""
    if not hwnd:
        return False
    vk, scan, ext = resolver_vk_scan(tecla)
    lp_down = construir_lparam_tecla(scan, key_up=False, extendida=ext)
    lp_up = construir_lparam_tecla(scan, key_up=True, extendida=ext)
    dur = max(0.008, float(mantener_s))

    if post_fn is not None:
        ok_down = bool(post_fn(hwnd, 0x0100, vk, lp_down))
        if not ok_down:
            with _ppsspp_cache_lock:
                if _ppsspp_cache[0] == hwnd:
                    _ppsspp_cache[:] = [None, "", 0.0]
            return False
        try:
            sleep_fn(dur)
        finally:
            ok_up = bool(post_fn(hwnd, 0x0101, vk, lp_up))
            if not ok_up:
                with _ppsspp_cache_lock:
                    if _ppsspp_cache[0] == hwnd:
                        _ppsspp_cache[:] = [None, "", 0.0]
        return ok_up

    if not WIN:
        return False
    if not user32.IsWindow(hwnd):
        with _ppsspp_cache_lock:
            if _ppsspp_cache[0] == hwnd:
                _ppsspp_cache[:] = [None, "", 0.0]
        return False

    # Raw Input / DirectInput en PPSSPP cuando está en primer plano; jamás usar SendInput si otro juego tiene el foco
    if es_ventana_ppsspp_en_foco(hwnd) and _enviar_scancode_sendinput(vk, scan, key_up=False, extendida=ext):
        try:
            sleep_fn(dur)
        finally:
            ok_up_si = _enviar_scancode_sendinput(vk, scan, key_up=True, extendida=ext)
            try:
                user32.PostMessageW(hwnd, 0x0101, vk, lp_up)
            except Exception:
                pass
        return bool(ok_up_si)

    ok_down = bool(user32.PostMessageW(hwnd, 0x0100, vk, lp_down))
    if not ok_down:
        with _ppsspp_cache_lock:
            if _ppsspp_cache[0] == hwnd:
                _ppsspp_cache[:] = [None, "", 0.0]
        return False
    try:
        sleep_fn(dur)
    finally:
        ok_up = bool(user32.PostMessageW(hwnd, 0x0101, vk, lp_up))
        if not ok_up:
            with _ppsspp_cache_lock:
                if _ppsspp_cache[0] == hwnd:
                    _ppsspp_cache[:] = [None, "", 0.0]
    return ok_up


def es_ventana_otro_juego(nombre_exe, titulo="", rect=None, mon_rect=None):
    """Determina si la ventana enfocada pertenece a otro juego o app a pantalla completa."""
    exe = os.path.basename(str(nombre_exe or "")).strip().lower()
    tit = str(titulo or "").strip().lower()
    if not exe and not tit:
        return False
    if "ppsspp" in exe or tit.startswith("ppsspp") or "auto-farm patapon" in tit:
        return False
    if exe in _PROCESOS_IGNORAR_SIEMPRE:
        return False
    base = exe[:-4] if exe.endswith(".exe") else exe
    for pref in _PREFIJOS_JUEGOS_CONOCIDOS:
        if base == pref or base.startswith(pref):
            return True
    es_fullscreen = False
    if rect is not None and mon_rect is not None and len(rect) == 4 and len(mon_rect) == 4:
        rw = max(0, int(rect[2]) - int(rect[0]))
        rh = max(0, int(rect[3]) - int(rect[1]))
        mw = max(1, int(mon_rect[2]) - int(mon_rect[0]))
        mh = max(1, int(mon_rect[3]) - int(mon_rect[1]))
        if rw >= mw * 0.96 and rh >= mh * 0.96:
            es_fullscreen = True
    if es_fullscreen:
        return True
    if exe in _PROCESOS_ESCRITORIO_VENTANA:
        return False
    return False


def detectar_otro_juego_en_foco():
    """Inspecciona la ventana activa de Windows para detectar si estás jugando otro título.
    Devuelve True si hay otro juego en foco, False si es PPSSPP/escritorio normal,
    o None si el foco es neutro/transitorio (p. ej. la propia ventana de Auto-farm)."""
    if not WIN:
        return False, "", ""
    try:
        fg = user32.GetForegroundWindow()
        if not fg:
            return None, "", ""
        hwnd_pp, _, _ = buscar_ppsspp_info()
        if hwnd_pp and int(fg) == int(hwnd_pp):
            return False, "ppsspp", ""
        pid = ctypes.c_uint32(0)
        user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
        if not pid.value:
            return None, "", ""
        if int(pid.value) == os.getpid():
            return None, "autofarm", ""
        n = user32.GetWindowTextLengthW(fg)
        tit = ""
        if n > 0:
            buf_t = ctypes.create_unicode_buffer(min(256, n + 1))
            user32.GetWindowTextW(fg, buf_t, len(buf_t))
            tit = buf_t.value
        exe = ""
        hproc = kernel32.OpenProcess(0x1000, False, pid.value)
        if hproc:
            try:
                sz = ctypes.c_uint32(512)
                buf_p = ctypes.create_unicode_buffer(512)
                if kernel32.QueryFullProcessImageNameW(hproc, 0, buf_p, ctypes.byref(sz)):
                    exe = os.path.basename(buf_p.value)
            finally:
                kernel32.CloseHandle(hproc)
        rect_tup = None
        mon_tup = None
        rc = _RECT()
        if user32.GetWindowRect(fg, ctypes.byref(rc)):
            rect_tup = (rc.left, rc.top, rc.right, rc.bottom)
            hmon = user32.MonitorFromWindow(fg, 2)
            if hmon:
                mi = _MONITORINFO()
                mi.cbSize = ctypes.sizeof(_MONITORINFO)
                if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                    mr = mi.rcMonitor
                    mon_tup = (mr.left, mr.top, mr.right, mr.bottom)
        return es_ventana_otro_juego(exe, tit, rect_tup, mon_tup), exe, tit
    except Exception:
        return None, "", ""


class _PowerThrottling(ctypes.Structure):
    _fields_ = [("Version", ctypes.c_ulong), ("ControlMask", ctypes.c_ulong), ("StateMask", ctypes.c_ulong)]


def configurar_prioridad_hilo(nivel=-1):
    """Ajusta la prioridad Win32 del hilo actual (-2=LOWEST, -1=BELOW_NORMAL, 1=ABOVE_NORMAL, 15=TIME_CRITICAL)."""
    if not WIN:
        return False
    try:
        return bool(kernel32.SetThreadPriority(kernel32.GetCurrentThread(), int(nivel)))
    except Exception:
        return False


def modo_alto_rendimiento():
    sys.setswitchinterval(0.0005)
    if not WIN:
        return
    kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), 0x00000080)
    configurar_prioridad_hilo(15)  # THREAD_PRIORITY_TIME_CRITICAL solo en el hilo del ritmo
    ctypes.windll.winmm.timeBeginPeriod(1)
    try:
        cur_res = ctypes.c_ulong(0)
        ctypes.windll.ntdll.NtSetTimerResolution(5000, True, ctypes.byref(cur_res))  # 0.5 ms
    except Exception:
        pass
    try:
        st = _PowerThrottling(1, 0x1 | 0x4, 0)
        kernel32.SetProcessInformation(kernel32.GetCurrentProcess(), 4, ctypes.byref(st), ctypes.sizeof(st))
    except Exception:
        pass
    try:
        kernel32.SetThreadExecutionState(0x80000000 | 0x00000001 | 0x00000002)
    except Exception:
        pass


class TemporizadorAltoRendimiento:
    """Temporizador de espera sub-milisegundo con WaitableTimer de Windows y perf_counter_ns."""

    CREATE_WAITABLE_TIMER_MANUAL_RESET = 0x00000001
    CREATE_WAITABLE_TIMER_HIGH_RESOLUTION = 0x00000002
    TIMER_ALL_ACCESS = 0x001F0003

    def __init__(self):
        self._tl = threading.local()
        self._handles = []
        self._handles_lock = threading.Lock()
        self.margen_ns = 2_500_000  # 2.5 ms iniciales, adaptativos hasta 12 ms

    def _obtener_handle(self):
        if not WIN:
            return None
        h = getattr(self._tl, "handle", 0)
        if h:
            return h
        if h == -1:
            return None
        handle = None
        try:
            # Windows 10 1803+: reloj hardware de alta resolución sin depender solo del tick global
            handle = kernel32.CreateWaitableTimerExW(
                None,
                None,
                self.CREATE_WAITABLE_TIMER_MANUAL_RESET | self.CREATE_WAITABLE_TIMER_HIGH_RESOLUTION,
                self.TIMER_ALL_ACCESS,
            )
        except Exception:
            handle = None
        if not handle:
            try:
                handle = kernel32.CreateWaitableTimerW(None, True, None)
            except Exception:
                handle = None
        if handle:
            self._tl.handle = handle
            with self._handles_lock:
                self._handles.append(handle)
            return handle
        self._tl.handle = -1
        return None

    def _dormir_ns(self, dur_ns):
        if dur_ns <= 0:
            return
        h = self._obtener_handle()
        if h and dur_ns >= 100_000:
            due = ctypes.c_int64(-max(1, int(dur_ns // 100)))
            try:
                if kernel32.SetWaitableTimer(h, ctypes.byref(due), 0, None, None, False):
                    ms_lim = max(5, int(dur_ns // 1_000_000) + 25)
                    kernel32.WaitForSingleObject(h, ms_lim)
                    return
            except Exception:
                pass
        time.sleep(dur_ns / 1_000_000_000.0)

    def esperar_ns(self, objetivo_ns, stop_ev=None):
        margen = self.margen_ns
        while True:
            if stop_ev is not None and stop_ev.is_set():
                return time.perf_counter_ns()
            resto_ns = objetivo_ns - time.perf_counter_ns()
            if resto_ns <= 0:
                break
            if resto_ns > margen + 800_000:
                tramo_ns = resto_ns - margen
                if stop_ev is not None and tramo_ns > 40_000_000:
                    tramo_ns = 40_000_000
                self._dormir_ns(tramo_ns)
            elif resto_ns > 450_000:
                self._dormir_ns(120_000)
            else:
                # Spin-wait final con perf_counter_ns para precisión sub-50 µs
                pass
        t_fin_ns = time.perf_counter_ns()
        if stop_ev is None or not stop_ev.is_set():
            retraso_ns = t_fin_ns - objetivo_ns
            if retraso_ns > 1_800_000 and self.margen_ns < 12_000_000:
                self.margen_ns = min(12_000_000, int(self.margen_ns * 1.5))
            elif retraso_ns < 400_000 and self.margen_ns > 2_500_000:
                self.margen_ns = max(2_500_000, int(self.margen_ns * 0.995))
        return t_fin_ns

    def cerrar_handles(self):
        with self._handles_lock:
            handles = list(self._handles)
            self._handles.clear()
        self._tl = threading.local()
        if WIN:
            for h in handles:
                try:
                    kernel32.CancelWaitableTimer(h)
                except Exception:
                    pass
                try:
                    kernel32.CloseHandle(h)
                except Exception:
                    pass


_TEMPORIZADOR_HR = TemporizadorAltoRendimiento()


def fin_alto_rendimiento():
    _TEMPORIZADOR_HR.cerrar_handles()
    if WIN:
        try:
            kernel32.SetThreadExecutionState(0x80000000)
            ctypes.windll.winmm.timeEndPeriod(1)
        except Exception:
            pass
        try:
            cur_res = ctypes.c_ulong(0)
            ctypes.windll.ntdll.NtSetTimerResolution(5000, False, ctypes.byref(cur_res))
        except Exception:
            pass

import atexit
atexit.register(fin_alto_rendimiento)


def esperar_hasta_ns(objetivo_ns, stop_ev=None):
    return _TEMPORIZADOR_HR.esperar_ns(int(objetivo_ns), stop_ev=stop_ev)


def esperar_hasta(objetivo, stop_ev=None):
    return _TEMPORIZADOR_HR.esperar_ns(int(round(float(objetivo) * 1_000_000_000)), stop_ev=stop_ev) / 1_000_000_000.0


def esperar_duracion(segundos, stop_ev=None):
    dur_ns = max(0, int(round(float(segundos) * 1_000_000_000)))
    if dur_ns <= 0:
        return
    _TEMPORIZADOR_HR.esperar_ns(time.perf_counter_ns() + dur_ns, stop_ev=stop_ev)

def sanear_bpm(valor, defecto=120.0):
    try:
        v = float(str(valor).replace(",", "."))
    except ValueError:
        return defecto
    if not math.isfinite(v):
        return defecto
    return round(max(40.0, min(240.0, v)), 3)


def sanear_velocidad(valor, defecto=1.0):
    try:
        v = float(str(valor).replace(",", "."))
    except ValueError:
        return defecto
    if not math.isfinite(v):
        return defecto
    return round(max(0.5, min(6.0, v)), 2)


def sanear_fase(valor, defecto=0.0):
    try:
        v = float(str(valor).replace(",", "."))
    except ValueError:
        return defecto
    if not math.isfinite(v):
        return defecto
    return round(max(-2000.0, min(2000.0, v)), 0)


def formatear_cronometro(segundos):
    try:
        s = max(0, int(float(segundos)))
    except (TypeError, ValueError):
        s = 0
    horas, resto = divmod(s, 3600)
    mins, segs = divmod(resto, 60)
    return f"{horas:02d}:{mins:02d}:{segs:02d}"


def parsear_secuencia(texto):
    res = []
    for parte in texto.split(","):
        parte = parte.strip().lower()
        if not parte:
            continue
        veces = 1
        if "*" in parte:
            parte, v = parte.split("*", 1)
            veces = max(1, int(v))
        if parte not in COMANDOS:
            raise ValueError(f"Comando desconocido: {parte}. Opciones: {', '.join(COMANDOS)}")
        res += [parte] * veces
    if not res:
        raise ValueError("La secuencia está vacía")
    return res


UNIDADES_PATAPON = {
    "yarida": {
        "nombre": "Yarida",
        "familia": "lanza",
        "claves": ("yarida", "pyokorider", "cannassault", "charibasa", "wooyari", "sonarchy", "spear", "lanza"),
    },
    "taterazay": {
        "nombre": "Taterazay",
        "familia": "escudo",
        "claves": ("taterazay", "guardira", "shield", "escudo"),
    },
    "yumiyacha": {
        "nombre": "Yumiyacha",
        "familia": "arco",
        "claves": ("yumiyacha", "alosson", "bowmunk", "cannogabang", "wondabarappa", "bow", "arco", "archer"),
    },
    "pingrek": {
        "nombre": "Pingrek / Mago",
        "familia": "mago",
        "claves": ("pingrek", "oohoroc", "jamsch", "mago", "mage", "staff", "vara", "healer", "curandero"),
    },
    "tondenga": {
        "nombre": "Tondenga",
        "familia": "pesado",
        "claves": ("tondenga", "destrobo", "grenburr", "myamsar", "axe", "hacha", "club", "heavy", "pesado"),
    },
    "piekron": {
        "nombre": "Piekron",
        "familia": "pica",
        "claves": ("piekron", "kibadda", "pike", "pica", "caballero", "knight", "lancer"),
    },
}

_UNIDAD_ALIAS_A_CANONICA = {}
for _u_key, _u_meta in UNIDADES_PATAPON.items():
    _UNIDAD_ALIAS_A_CANONICA[_u_key] = _u_key
    for _u_kw in _u_meta["claves"]:
        _UNIDAD_ALIAS_A_CANONICA[_u_kw] = _u_key

# Firmas cromáticas heurísticas por clase [rojo, ámbar, verde, cian_azul, violeta, neutro]
_FIRMAS_CLASE_DEFECTO = {
    "yarida":    {"bins": [0.44, 0.16, 0.05, 0.07, 0.06, 0.22], "sat": 0.48, "lum": 0.48, "crest_ratio": 0.58},
    "taterazay": {"bins": [0.06, 0.08, 0.08, 0.48, 0.08, 0.22], "sat": 0.46, "lum": 0.45, "crest_ratio": 0.56},
    "yumiyacha": {"bins": [0.06, 0.12, 0.48, 0.09, 0.04, 0.21], "sat": 0.46, "lum": 0.47, "crest_ratio": 0.55},
    "pingrek":   {"bins": [0.06, 0.08, 0.07, 0.21, 0.38, 0.20], "sat": 0.45, "lum": 0.46, "crest_ratio": 0.57},
    "tondenga":  {"bins": [0.18, 0.44, 0.07, 0.06, 0.04, 0.21], "sat": 0.50, "lum": 0.50, "crest_ratio": 0.54},
    "piekron":   {"bins": [0.09, 0.24, 0.20, 0.23, 0.04, 0.20], "sat": 0.44, "lum": 0.54, "crest_ratio": 0.58},
}


def _normalizar_texto_unidad(texto):
    s = unicodedata.normalize("NFKD", str(texto or ""))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def inferir_unidad_de_nombre(nombre):
    """Infiere la clase canónica de Patapon a partir del nombre del perfil o unidad."""
    norm = _normalizar_texto_unidad(nombre)
    if not norm:
        return ""
    tokens = norm.split()
    for tok in tokens:
        if tok in _UNIDAD_ALIAS_A_CANONICA:
            return _UNIDAD_ALIAS_A_CANONICA[tok]
    mejor = ""
    mejor_len = 0
    padded = f" {norm} "
    for kw, canon in _UNIDAD_ALIAS_A_CANONICA.items():
        if len(kw) >= 4 and f" {kw} " in padded and len(kw) > mejor_len:
            mejor = canon
            mejor_len = len(kw)
    if mejor:
        return mejor
    for kw, canon in _UNIDAD_ALIAS_A_CANONICA.items():
        if len(kw) >= 5 and kw in norm and len(kw) > mejor_len:
            mejor = canon
            mejor_len = len(kw)
    return mejor


def sanear_firma_pixel(raw):
    """Valida una firma visual compacta para auto-detección por píxeles."""
    if not isinstance(raw, dict):
        return None
    bins_raw = raw.get("bins")
    if not isinstance(bins_raw, (list, tuple)) or len(bins_raw) != 6:
        return None
    try:
        bins = [max(0.0, float(x)) for x in bins_raw]
        s = sum(bins)
        if not math.isfinite(s) or s <= 1e-6:
            return None
        bins = [round(x / s, 4) for x in bins]
        sat = max(0.0, min(1.0, float(raw.get("sat", 0.35))))
        lum = max(0.0, min(1.0, float(raw.get("lum", 0.5))))
        crest = max(0.0, min(1.0, float(raw.get("crest_ratio", 0.5))))
        if not (math.isfinite(sat) and math.isfinite(lum) and math.isfinite(crest)):
            return None
    except (TypeError, ValueError):
        return None
    return {
        "bins": bins,
        "sat": round(sat, 4),
        "lum": round(lum, 4),
        "crest_ratio": round(crest, 4),
    }


def perfiles_por_defecto():
    """Devuelve los presets iniciales recomendados por clase o unidad de Patapon 3."""
    return {
        "Yarida · Ataque (2x)": {
            "cmds": ["ataque", "(ninguno)", "(ninguno)"],
            "velocidad": 2.0,
            "bpm": 120.0,
            "fase": 0.0,
            "ncmd": 2,
            "accion_habilidad": "pausar",
            "unidad_clave": "yarida",
        },
        "Taterazay · Defensa (1x)": {
            "cmds": ["defensa", "(ninguno)", "(ninguno)"],
            "velocidad": 1.0,
            "bpm": 120.0,
            "fase": 0.0,
            "ncmd": 2,
            "accion_habilidad": "pausar",
            "unidad_clave": "taterazay",
        },
        "Yumiyacha · Ataque + Def (2x)": {
            "cmds": ["ataque", "defensa", "(ninguno)"],
            "velocidad": 2.0,
            "bpm": 120.0,
            "fase": 0.0,
            "ncmd": 2,
            "accion_habilidad": "siguiente",
            "unidad_clave": "yumiyacha",
        },
        "Pingrek / Mago · Carga (2x)": {
            "cmds": ["carga", "(ninguno)", "(ninguno)"],
            "velocidad": 2.0,
            "bpm": 120.0,
            "fase": 0.0,
            "ncmd": 2,
            "accion_habilidad": "pausar",
            "unidad_clave": "pingrek",
        },
        "Tondenga · Turbo (4x)": {
            "cmds": ["ataque", "(ninguno)", "(ninguno)"],
            "velocidad": 4.0,
            "bpm": 120.0,
            "fase": 0.0,
            "ncmd": 2,
            "accion_habilidad": "pausar",
            "unidad_clave": "tondenga",
        },
        "Piekron · Marcha (2x)": {
            "cmds": ["marcha", "(ninguno)", "(ninguno)"],
            "velocidad": 2.0,
            "bpm": 120.0,
            "fase": 0.0,
            "ncmd": 2,
            "accion_habilidad": "pausar",
            "unidad_clave": "piekron",
        },
    }


def sanear_cmds_perfil(cmds):
    """Normaliza una secuencia de hasta 3 ranuras para perfiles."""
    if isinstance(cmds, str):
        lista = [x.strip().lower() for x in cmds.split(",") if x.strip()]
    elif isinstance(cmds, (list, tuple)):
        lista = [str(x).strip().lower() for x in cmds]
    else:
        lista = []
    out = []
    for i in range(3):
        val = lista[i] if i < len(lista) else "(ninguno)"
        if i == 0:
            out.append(val if val in COMANDOS else "ataque")
        else:
            out.append(val if val in COMANDOS else "(ninguno)")
    return out


def sanear_perfil(raw):
    """Sanitiza un diccionario de perfil de clase o unidad."""
    datos = raw if isinstance(raw, dict) else {}
    try:
        ncmd_v = max(1, min(3, int(float(datos.get("ncmd", 2) or 2))))
    except (TypeError, ValueError):
        ncmd_v = 2
    acc = str(datos.get("accion_habilidad", "pausar") or "pausar").strip().lower()
    if acc not in ("pausar", "siguiente", "detener", "avisar"):
        acc = "pausar"
    u_clave = inferir_unidad_de_nombre(datos.get("unidad_clave", ""))
    firma = sanear_firma_pixel(datos.get("firma_pixel"))
    res = {
        "cmds": sanear_cmds_perfil(datos.get("cmds")),
        "bpm": sanear_bpm(datos.get("bpm", 120.0)),
        "velocidad": sanear_velocidad(datos.get("velocidad", 1.0)),
        "fase": float(sanear_fase(datos.get("fase", 0.0))),
        "ncmd": ncmd_v,
        "accion_habilidad": acc,
    }
    if u_clave:
        res["unidad_clave"] = u_clave
    if firma is not None:
        res["firma_pixel"] = firma
    return res


def cargar_perfiles_desde_config(cfg):
    """Carga y sanea los perfiles desde autofarm_config.json (sembrando base si faltan)."""
    raw_map = cfg.get("perfiles") if isinstance(cfg, dict) else None
    perfiles = {}
    if isinstance(raw_map, dict):
        for nombre, val in raw_map.items():
            nom = str(nombre or "").strip()[:48]
            if nom and isinstance(val, dict):
                p = sanear_perfil(val)
                if not p.get("unidad_clave"):
                    inf = inferir_unidad_de_nombre(nom)
                    if inf:
                        p["unidad_clave"] = inf
                perfiles[nom] = p
    if not perfiles:
        perfiles = perfiles_por_defecto()
    activo = str(cfg.get("perfil_activo", "") if isinstance(cfg, dict) else "").strip()
    if activo not in perfiles:
        activo = next(iter(perfiles))
    return perfiles, activo


def guardar_perfil_en_diccionario(perfiles, nombre, raw_datos):
    """Guarda o actualiza un perfil sanitizado en el diccionario y devuelve su nombre."""
    nom = str(nombre or "").strip()[:48]
    if not nom:
        raise ValueError("Escribe un nombre para el perfil antes de guardarlo.")
    p = sanear_perfil(raw_datos)
    if not p.get("unidad_clave"):
        inf = inferir_unidad_de_nombre(nom)
        if inf:
            p["unidad_clave"] = inf
    perfiles[nom] = p
    return nom


def eliminar_perfil_de_diccionario(perfiles, nombre):
    """Elimina un perfil si existe y queda al menos uno. Devuelve (ok, nuevo_activo_o_error)."""
    nom = str(nombre or "").strip()
    if nom not in perfiles:
        return False, "El perfil indicado no existe en la lista guardada."
    if len(perfiles) <= 1:
        return False, "Debe permanecer al menos un perfil guardado."
    del perfiles[nom]
    return True, next(iter(perfiles))


def restaurar_perfiles_base(perfiles):
    """Añade los presets base que falten sin sobrescribir perfiles personalizados."""
    agregados = 0
    for nom, datos in perfiles_por_defecto().items():
        if nom not in perfiles:
            perfiles[nom] = sanear_perfil(datos)
            agregados += 1
    return agregados


def resolver_unidad_perfil(nombre, perfil=None):
    """Obtiene la unidad canónica asociada a un perfil guardado."""
    if isinstance(perfil, dict):
        u = inferir_unidad_de_nombre(perfil.get("unidad_clave", ""))
        if u:
            return u
    return inferir_unidad_de_nombre(nombre)


def resolver_perfil_por_unidad(unidad_detectada, perfiles, perfil_activo=None):
    """Busca el mejor preset guardado para la unidad detectada respetando variantes activas."""
    if not perfiles or not unidad_detectada:
        return None
    objetivo = inferir_unidad_de_nombre(unidad_detectada) or _normalizar_texto_unidad(unidad_detectada)
    if not objetivo:
        return None
    if perfil_activo and perfil_activo in perfiles:
        u_act = resolver_unidad_perfil(perfil_activo, perfiles.get(perfil_activo))
        if u_act == objetivo:
            return perfil_activo
    coincidencias = []
    for nom, datos in perfiles.items():
        if resolver_unidad_perfil(nom, datos) == objetivo:
            coincidencias.append(nom)
    if coincidencias:
        return coincidencias[0]
    fam_obj = UNIDADES_PATAPON.get(objetivo, {}).get("familia")
    if fam_obj:
        for nom, datos in perfiles.items():
            u = resolver_unidad_perfil(nom, datos)
            if u and UNIDADES_PATAPON.get(u, {}).get("familia") == fam_obj:
                return nom
    return None


def resumen_perfil_texto(perfil):
    """Genera un resumen corto legible para mostrar debajo del selector de perfiles."""
    p = sanear_perfil(perfil)
    cmds = [c.capitalize() for c in p["cmds"] if c in COMANDOS]
    cmd_txt = " + ".join(cmds) if cmds else "Ataque"
    return f"{cmd_txt} · {p['velocidad']:g}x · {p['bpm']:.3f} BPM · fase {p['fase']:+.0f} ms"


def construir_muestra_deriva(cmd, audio_err_ms=None, jitter_ms=0.0, correccion_ms=0.0, fever_prob=None):
    """Genera un punto normalizado de estabilidad del ritmo y deriva para el gráfico en vivo."""
    if audio_err_ms is not None:
        deriva = float(audio_err_ms)
    elif fever_prob is not None:
        fp = max(0.0, min(1.0, float(fever_prob)))
        if fp >= 0.62:
            deriva = float(jitter_ms) * 0.35
        else:
            # Curva continua y monótona cuando baja el indicador visual de Fever
            deriva = (0.62 - fp) * 31.0 + abs(float(jitter_ms)) * 0.35
    else:
        deriva = float(jitter_ms)
    deriva_clamp = round(max(-20.0, min(20.0, deriva)), 2)
    corr_clamp = round(max(-15.0, min(15.0, float(correccion_ms))), 2)
    estabilidad = max(0, min(100, int(round(100.0 - abs(deriva_clamp) * 3.2))))
    return {
        "cmd": int(cmd),
        "etiqueta": f"#{int(cmd)}",
        "deriva_ms": deriva_clamp,
        "correccion_ms": corr_clamp,
        "estabilidad_pct": estabilidad,
    }


def calcular_precision_ia(muestras, ia_activa=True):
    """Calcula el porcentaje de precisión rítmica ponderando más los comandos recientes."""
    if not ia_activa:
        return None
    activas = [m for m in muestras if m.get("cmd", 0) > 0]
    usar = activas if activas else list(muestras)
    if not usar:
        return 100, 0.0
    if len(usar) == 1:
        media_abs = round(abs(float(usar[0].get("deriva_ms", 0.0))), 1)
    else:
        decay = 0.78
        w_sum = 0.0
        err_sum = 0.0
        n_u = len(usar)
        for idx, m in enumerate(usar):
            edad = (n_u - 1) - idx
            w = decay ** edad
            w_sum += w
            err_sum += w * abs(float(m.get("deriva_ms", 0.0)))
        media_abs = round(err_sum / max(1e-9, w_sum), 1)
    pct = max(0, min(100, int(round(100.0 - media_abs * 3.2))))
    return pct, media_abs


def evaluar_estabilidad_pulso(muestras, umbral_stutter_ms=4.0, limite=32):
    """Calcula RMS de jitter, pico absoluto y cantidad de micro-stutters en muestras recientes."""
    ventana = list(muestras)[-max(1, int(limite or 32)):] if muestras else []
    if not ventana:
        return {"n": 0, "rms_ms": 0.0, "pico_ms": 0.0, "saltos": 0, "estado": "esperando"}
    umbral = max(0.5, float(umbral_stutter_ms))
    sq = 0.0
    pico = 0.0
    saltos = 0
    for m in ventana:
        d = float(m.get("desvio_ms", 0.0) if isinstance(m, dict) else m)
        ad = abs(d)
        sq += d * d
        if ad > pico:
            pico = ad
        if ad >= umbral:
            saltos += 1
    rms = round((sq / len(ventana)) ** 0.5, 2)
    pico_r = round(pico, 2)
    estado = "stutter" if (saltos > 0 or pico_r >= umbral) else ("aviso" if pico_r > 1.8 else "estable")
    return {"n": len(ventana), "rms_ms": rms, "pico_ms": pico_r, "saltos": saltos, "estado": estado}


def sanear_umbral_precision(valor, defecto=50):
    """Normaliza el umbral base de precisión IA dentro de un rango seguro (mínimo 50%)."""
    try:
        v = int(round(float(valor)))
    except (TypeError, ValueError):
        return defecto
    return max(50, min(75, v))


def calcular_umbral_precision_dinamico(
    precision_pct,
    racha_estable=0,
    velocidad=1.0,
    fever_prob=None,
    jitter_med_ms=0.0,
    resincro_reciente=False,
    umbral_base=50,
    umbral_prev=None,
):
    """Ajusta dinámicamente el umbral de precisión IA (suelo 50%) según racha, Fever, velocidad y deriva."""
    base = sanear_umbral_precision(umbral_base, 50)
    prec = max(0, min(100, int(round(float(precision_pct))))) if precision_pct is not None else 100
    vel = sanear_velocidad(velocidad, 1.0)
    racha = max(0, int(racha_estable or 0))
    j_abs = abs(float(jitter_med_ms or 0.0))

    bonus_racha = min(10.0, racha * 0.45) if racha >= 4 else 0.0
    bonus_fever = 4.0 if (fever_prob is not None and float(fever_prob) >= 0.72) else 0.0
    penal_vel = min(5.0, max(0.0, (vel - 1.5) * 2.0))
    penal_ruido = min(6.0, max(0.0, (j_abs - 3.5) * 1.1))
    penal_reciente = 8.0 if resincro_reciente else 0.0

    objetivo = max(float(base), min(68.0, base + bonus_racha + bonus_fever - penal_vel - penal_ruido - penal_reciente))
    if prec < base:
        umbral_eff = int(base)
    elif umbral_prev is not None:
        prev = max(float(base), min(68.0, float(umbral_prev)))
        umbral_eff = int(round(0.65 * prev + 0.35 * objetivo))
    else:
        umbral_eff = int(round(objetivo))

    umbral_eff = max(base, min(68, umbral_eff))
    critico_50 = prec < 50
    disparar = critico_50 or (prec < umbral_eff)
    return {
        "umbral_pct": umbral_eff,
        "precision_pct": prec,
        "critico_50": critico_50,
        "disparar": disparar,
    }


def evaluar_golpe_perfect(
    desvio_ms,
    audio_ok=False,
    audio_err_ms=None,
    vis_ok=False,
    fever_prob=None,
    fraccion_aguante=None,
):
    """Evalúa si un toque de tambor cae en la ventana 'Perfect' (aro arcoíris)."""
    try:
        d_abs = abs(float(desvio_ms))
    except (TypeError, ValueError):
        return False
    if not math.isfinite(d_abs) or d_abs > 6.0:
        return False
    if audio_ok and audio_err_ms is not None:
        err_a = abs(float(audio_err_ms))
        if not math.isfinite(err_a) or err_a > 12.0:
            return False
        if vis_ok and fever_prob is not None and float(fever_prob) < 0.35:
            return False
        return True
    if vis_ok and fever_prob is not None:
        return float(fever_prob) >= 0.62
    if fraccion_aguante is not None and float(fraccion_aguante) >= 0.8:
        return False
    return True


def tocar_tono_fever(tipo="perdido"):
    """Emite un breve aviso sonoro opcional en Windows sin bloquear el hilo de ritmo."""
    if not WIN:
        return

    def _sonar():
        try:
            import winsound
            if tipo == "habilidad":
                winsound.Beep(880, 50)
                winsound.Beep(1175, 65)
            elif tipo == "recuperado":
                winsound.Beep(660, 45)
                winsound.Beep(880, 55)
            else:
                winsound.Beep(440, 55)
                winsound.Beep(330, 70)
        except Exception:
            pass

    threading.Thread(target=_sonar, daemon=True).start()


def construir_notificacion_habilidad(
    fuente="manual",
    confianza=1.0,
    prev_cmd="ataque",
    accion="pausar",
    nuevo_cmd=None,
    cmds_ventana=0,
    delta_prog=0.0,
    crono_s=0.0,
    habilidades_subidas=1,
):
    """Construye (titulo, mensaje) para la notificación nativa de Windows respetando límites Win32."""
    cmd_up = (str(prev_cmd or "habilidad")).upper()
    sim_tag = " [Prueba]" if fuente == "prueba" else ""
    titulo = f"¡Subida de habilidad! ({cmd_up}){sim_tag}"[:63]

    if accion == "siguiente":
        if nuevo_cmd:
            acc_txt = f"Cambiando a {str(nuevo_cmd).upper()} (sin cortar Fever)"
        else:
            acc_txt = "Cola completada · Auto-farm en pausa"
    elif accion == "detener":
        acc_txt = "Auto-farm detenido automáticamente"
    elif accion == "avisar":
        acc_txt = "Aviso emitido · El auto-farm continúa"
    else:
        acc_txt = "Auto-farm en pausa para revisar en PPSSPP"

    crono_txt = formatear_cronometro(crono_s)
    if fuente == "manual":
        origen_txt = "Manual"
    else:
        pct_c = max(0, min(100, int(round(float(confianza) * 100))))
        origen_txt = f"Conf. {pct_c}%"
    delta_v = max(0.0, float(delta_prog or 0.0))
    cmds_v = max(0, int(cmds_ventana or 0))
    n_sub = max(1, int(habilidades_subidas or 1))
    mensaje = f"{acc_txt}\n{origen_txt} · +{delta_v:.1f}% CS · {cmds_v} cmd · {crono_txt} (#{n_sub})"
    return titulo, mensaje[:255]


def construir_script_toast_ps(titulo, mensaje, app_id=r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"):
    """Genera el script PowerShell WinRT Toast y su comando codificado en UTF-16LE Base64."""
    t_esc = _xml_escape(str(titulo))
    m_esc = _xml_escape(str(mensaje)).replace("\n", "&#10;")
    app_esc = str(app_id).replace("'", "''")
    ps = (
        "$ErrorActionPreference = 'Stop';\n"
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;\n"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null;\n"
        "$xmlStr = @\"\n"
        "<toast duration=\"long\">\n"
        "  <visual>\n"
        "    <binding template=\"ToastGeneric\">\n"
        f"      <text>{t_esc}</text>\n"
        f"      <text>{m_esc}</text>\n"
        "    </binding>\n"
        "  </visual>\n"
        "</toast>\n"
        "\"@;\n"
        "$doc = New-Object Windows.Data.Xml.Dom.XmlDocument;\n"
        "$doc.LoadXml($xmlStr);\n"
        "$toast = [Windows.UI.Notifications.ToastNotification]::new($doc);\n"
        f"$notifier = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{app_esc}');\n"
        "$notifier.Show($toast);\n"
    )
    encoded = base64.b64encode(ps.encode("utf-16-le")).decode("ascii")
    return ps, encoded


class NotificadorWindows:
    """Despacha notificaciones nativas en Windows sin bloquear el hilo de ritmo.

    Usa Shell_NotifyIconW (banner nativo de Windows 10/11 con icono Patapon y entrada en
    el Centro de Notificaciones) y cae automáticamente a PowerShell WinRT Toast si falla.
    """

    UID_TRAY = 1001
    NIM_ADD = 0x00000000
    NIM_MODIFY = 0x00000001
    NIM_DELETE = 0x00000002
    NIM_SETVERSION = 0x00000004
    NOTIFYICON_VERSION_4 = 4
    NIF_ICON = 0x00000002
    NIF_TIP = 0x00000004
    NIF_INFO = 0x00000010
    NIF_SHOWTIP = 0x00000080
    NIIF_INFO = 0x00000001
    NIIF_USER = 0x00000004
    NIIF_LARGE_ICON = 0x00000020
    FLASHW_TRAY = 0x00000002
    FLASHW_TIMERNOFG = 0x0000000C
    CREATE_NO_WINDOW = 0x08000000

    def __init__(self, hwnd_fn=None, log_fn=None, bandeja=None):
        self.hwnd_fn = hwnd_fn
        self.log_fn = log_fn
        self.bandeja = bandeja
        self._lock = threading.Lock()
        self._tray_lock = threading.Lock()
        self._q = queue.Queue()
        self._hilo = None
        self._cerrado = False
        self._tray_registrado = False
        self._tray_hwnd = None
        self._hwnd_propio = None
        self._hicon = None
        self.enviadas = 0
        self.ultimo_envio = None

    def _asegurar_hilo(self):
        with self._lock:
            if self._cerrado:
                return False
            if self._hilo is None or not self._hilo.is_alive():
                self._hilo = threading.Thread(target=self._worker, daemon=True)
                self._hilo.start()
            return True

    def enviar(self, titulo, mensaje, flash=True):
        """Encola una notificación de Windows sin bloquear al llamador."""
        if self._cerrado:
            return False
        titulo_s = str(titulo)[:63]
        mensaje_s = str(mensaje)[:255]
        self.enviadas += 1
        self.ultimo_envio = (titulo_s, mensaje_s)
        if not WIN:
            return False
        if not self._asegurar_hilo():
            return False
        self._q.put((titulo_s, mensaje_s, bool(flash)))
        return True

    def _worker(self):
        while True:
            item = self._q.get()
            if item is None:
                break
            titulo, mensaje, flash = item
            try:
                self._despachar(titulo, mensaje, flash=flash)
            except Exception as e:
                if self.log_fn:
                    try:
                        self.log_fn(f"! Aviso Windows no disponible: {e}")
                    except Exception:
                        pass

    def _cargar_icono(self):
        if not WIN:
            return None
        if self._hicon:
            return self._hicon
        ico = ruta_icono_patapon()
        if ico:
            try:
                h = user32.LoadImageW(None, ico, 1, 0, 0, 0x0010 | 0x0040)
                if h:
                    self._hicon = h
            except Exception:
                self._hicon = None
        return self._hicon

    def _obtener_hwnd(self):
        if not WIN:
            return None
        if self.hwnd_fn is not None:
            try:
                hw = self.hwnd_fn()
                if hw and user32.IsWindow(hw):
                    return hw
            except Exception:
                pass
        if self._hwnd_propio and user32.IsWindow(self._hwnd_propio):
            return self._hwnd_propio
        try:
            hw = user32.CreateWindowExW(
                0, "STATIC", "AutoFarmPatapon3Notify", 0,
                0, 0, 0, 0, None, None, None, None
            )
            if hw:
                self._hwnd_propio = hw
                return hw
        except Exception:
            pass
        return None

    def _construir_nid(self, hwnd):
        nid = _NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
        nid.hWnd = hwnd
        nid.uID = self.UID_TRAY
        nid.szTip = "Auto-farm Patapon 3 DXD"[:127]
        return nid

    def retirar_icono_bandeja(self):
        """Retira el icono temporal de notificación si estaba registrado para evitar duplicados."""
        if not WIN:
            return
        with self._tray_lock:
            if self._tray_registrado and self._tray_hwnd:
                try:
                    nid_del = self._construir_nid(self._tray_hwnd)
                    shell32.Shell_NotifyIconW(self.NIM_DELETE, ctypes.byref(nid_del))
                except Exception:
                    pass
                self._tray_registrado = False
                self._tray_hwnd = None

    def _mostrar_shell_notify(self, titulo, mensaje):
        if not WIN:
            return False
        bandeja = self.bandeja
        if bandeja is not None and bandeja.visible:
            if bandeja.mostrar_notificacion(titulo, mensaje):
                return True
        with self._tray_lock:
            hwnd = self._obtener_hwnd()
            if not hwnd:
                return False
            hicon = self._cargar_icono()
            flags_base = self.NIF_TIP | self.NIF_SHOWTIP | (self.NIF_ICON if hicon else 0)

            if not self._tray_registrado or self._tray_hwnd != hwnd:
                if self._tray_registrado and self._tray_hwnd and self._tray_hwnd != hwnd:
                    try:
                        nid_old = self._construir_nid(self._tray_hwnd)
                        shell32.Shell_NotifyIconW(self.NIM_DELETE, ctypes.byref(nid_old))
                    except Exception:
                        pass
                    self._tray_registrado = False

                nid_add = self._construir_nid(hwnd)
                nid_add.uFlags = flags_base
                if hicon:
                    nid_add.hIcon = hicon
                if not shell32.Shell_NotifyIconW(self.NIM_ADD, ctypes.byref(nid_add)):
                    return False
                nid_add.uTimeoutOrVersion = self.NOTIFYICON_VERSION_4
                shell32.Shell_NotifyIconW(self.NIM_SETVERSION, ctypes.byref(nid_add))
                self._tray_registrado = True
                self._tray_hwnd = hwnd

            nid_mod = self._construir_nid(hwnd)
            nid_mod.uFlags = flags_base | self.NIF_INFO
            if hicon:
                nid_mod.hIcon = hicon
                nid_mod.hBalloonIcon = hicon
                nid_mod.dwInfoFlags = self.NIIF_USER | self.NIIF_LARGE_ICON
            else:
                nid_mod.dwInfoFlags = self.NIIF_INFO
            nid_mod.uTimeoutOrVersion = 10000
            nid_mod.szInfoTitle = titulo[:63]
            nid_mod.szInfo = mensaje[:255]

            if shell32.Shell_NotifyIconW(self.NIM_MODIFY, ctypes.byref(nid_mod)):
                return True

            # Reintento si Explorer reinició la bandeja del sistema
            self._tray_registrado = False
            nid_re = self._construir_nid(hwnd)
            nid_re.uFlags = flags_base
            if hicon:
                nid_re.hIcon = hicon
            if shell32.Shell_NotifyIconW(self.NIM_ADD, ctypes.byref(nid_re)):
                nid_re.uTimeoutOrVersion = self.NOTIFYICON_VERSION_4
                shell32.Shell_NotifyIconW(self.NIM_SETVERSION, ctypes.byref(nid_re))
                self._tray_registrado = True
                self._tray_hwnd = hwnd
                return bool(shell32.Shell_NotifyIconW(self.NIM_MODIFY, ctypes.byref(nid_mod)))
            return False

    def _mostrar_toast_powershell(self, titulo, mensaje):
        if not WIN:
            return False
        try:
            _, encoded = construir_script_toast_ps(titulo, mensaje)
            res = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-EncodedCommand", encoded],
                capture_output=True,
                timeout=8,
                creationflags=self.CREATE_NO_WINDOW,
            )
            return res.returncode == 0
        except Exception:
            return False

    def _destellar_barra_tareas(self):
        if not WIN or self.hwnd_fn is None:
            return
        bandeja = self.bandeja
        if bandeja is not None and bandeja.visible:
            return
        try:
            hwnd = self.hwnd_fn()
            if not hwnd or not user32.IsWindow(hwnd):
                return
            if user32.GetForegroundWindow() == hwnd:
                return
            fwi = _FLASHWINFO()
            fwi.cbSize = ctypes.sizeof(_FLASHWINFO)
            fwi.hwnd = hwnd
            fwi.dwFlags = self.FLASHW_TRAY | self.FLASHW_TIMERNOFG
            fwi.uCount = 3
            fwi.dwTimeout = 0
            user32.FlashWindowEx(ctypes.byref(fwi))
        except Exception:
            pass

    def _despachar(self, titulo, mensaje, flash=True):
        ok = self._mostrar_shell_notify(titulo, mensaje)
        if not ok:
            ok = self._mostrar_toast_powershell(titulo, mensaje)
        if flash:
            self._destellar_barra_tareas()
        return ok

    def cerrar(self):
        with self._lock:
            if self._cerrado:
                return
            self._cerrado = True
            hilo = self._hilo
        if hilo is not None and hilo.is_alive():
            try:
                self._q.put(None)
                hilo.join(timeout=1.2)
            except Exception:
                pass
        if WIN:
            self.retirar_icono_bandeja()
            if self._hicon:
                try:
                    user32.DestroyIcon(self._hicon)
                except Exception:
                    pass
                self._hicon = None
            if self._hwnd_propio:
                try:
                    user32.DestroyWindow(self._hwnd_propio)
                except Exception:
                    pass
                self._hwnd_propio = None


TRAY_CMD_RESTAURAR = 101
TRAY_CMD_INICIAR = 102
TRAY_CMD_PAUSAR = 103
TRAY_CMD_DETENER = 104
TRAY_CMD_SALIR = 105


def construir_tooltip_bandeja(estado="en espera", crono_txt="00:00:00", habilidades=0):
    """Construye un tooltip compacto para el icono de bandeja (máx. 127 caracteres)."""
    est_s = str(estado or "en espera").strip() or "en espera"
    crono_s = str(crono_txt or "00:00:00").strip() or "00:00:00"
    try:
        hab_n = max(0, int(habilidades or 0))
    except (TypeError, ValueError):
        hab_n = 0
    if hab_n > 0:
        txt = f"Auto-farm Patapon 3 · {est_s} · {crono_s} · +{hab_n} hab."
    else:
        txt = f"Auto-farm Patapon 3 · {est_s} · {crono_s}"
    return txt[:127]


def construir_items_menu_bandeja(activo=False, pausado=False):
    """Devuelve los elementos del menú contextual de bandeja según el estado actual."""
    items = [
        (TRAY_CMD_RESTAURAR, "Mostrar ventana"),
        (0, None),
    ]
    if activo:
        items.append((TRAY_CMD_PAUSAR, "Reanudar" if pausado else "Pausar"))
        items.append((TRAY_CMD_DETENER, "Detener auto-farm"))
    else:
        items.append((TRAY_CMD_INICIAR, "Empezar ya"))
    items.extend([
        (0, None),
        (TRAY_CMD_SALIR, "Salir"),
    ])
    return items


class BandejaWindows:
    """Gestiona el icono y menú contextual en la bandeja del sistema de Windows."""

    UID_TRAY = NotificadorWindows.UID_TRAY
    NIM_ADD = NotificadorWindows.NIM_ADD
    NIM_MODIFY = NotificadorWindows.NIM_MODIFY
    NIM_DELETE = NotificadorWindows.NIM_DELETE
    NIM_SETVERSION = NotificadorWindows.NIM_SETVERSION
    NOTIFYICON_VERSION_4 = NotificadorWindows.NOTIFYICON_VERSION_4
    NIF_MESSAGE = 0x00000001
    NIF_ICON = NotificadorWindows.NIF_ICON
    NIF_TIP = NotificadorWindows.NIF_TIP
    NIF_INFO = NotificadorWindows.NIF_INFO
    NIF_SHOWTIP = NotificadorWindows.NIF_SHOWTIP
    NIIF_INFO = NotificadorWindows.NIIF_INFO
    NIIF_USER = NotificadorWindows.NIIF_USER
    NIIF_LARGE_ICON = NotificadorWindows.NIIF_LARGE_ICON

    WM_DESTROY = 0x0002
    WM_CLOSE = 0x0010
    WM_CONTEXTMENU = 0x007B
    WM_LBUTTONUP = 0x0202
    WM_LBUTTONDBLCLK = 0x0203
    WM_RBUTTONUP = 0x0205
    NIN_SELECT = 0x0400
    NIN_KEYSELECT = 0x0401
    NIN_BALLOONUSERCLICK = 0x0405
    WM_TRAY = 0x8001
    WM_APP_SYNC = 0x8002
    WM_APP_NOTIFY = 0x8003

    MF_STRING = 0x0000
    MF_SEPARATOR = 0x0800
    TPM_LEFTALIGN = 0x0000
    TPM_RIGHTBUTTON = 0x0002
    TPM_RETURNCMD = 0x0100
    TPM_NONOTIFY = 0x0080

    def __init__(self, al_accion=None, log_fn=None):
        self.al_accion = al_accion
        self.log_fn = log_fn
        self._lock = threading.Lock()
        self._listo = threading.Event()
        self._notif_q = queue.Queue()
        self._hilo = None
        self._hwnd = None
        self._hicon = None
        self._clase_atom = None
        self._clase_nombre = None
        self._hinst = None
        self._wndproc_ref = None
        self._msg_taskbar = 0
        self._cerrado = False
        self._visible = False
        self._icono_activo = False
        self._activo = False
        self._pausado = False
        self._tooltip = construir_tooltip_bandeja()
        self._ultimo_menu_ts = 0.0

    @property
    def visible(self):
        return self._visible

    def _emitir_accion(self, token):
        if self.al_accion is None:
            return
        try:
            self.al_accion(token)
        except Exception:
            pass

    def _cargar_icono(self):
        if not WIN:
            return None
        if self._hicon:
            return self._hicon
        ico = ruta_icono_patapon()
        if ico:
            try:
                h = user32.LoadImageW(None, ico, 1, 0, 0, 0x0010 | 0x0040)
                if h:
                    self._hicon = h
            except Exception:
                self._hicon = None
        return self._hicon

    def _construir_nid(self, hwnd):
        nid = _NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
        nid.hWnd = hwnd
        nid.uID = self.UID_TRAY
        nid.uCallbackMessage = self.WM_TRAY
        nid.szTip = self._tooltip[:127]
        return nid

    def _eliminar_icono(self):
        if not WIN or not self._icono_activo or not self._hwnd:
            self._icono_activo = False
            return
        try:
            nid = self._construir_nid(self._hwnd)
            shell32.Shell_NotifyIconW(self.NIM_DELETE, ctypes.byref(nid))
        except Exception:
            pass
        self._icono_activo = False

    def _sincronizar_icono(self):
        if not WIN or not self._hwnd:
            return False
        if not self._visible:
            self._eliminar_icono()
            return True
        hicon = self._cargar_icono()
        flags = self.NIF_MESSAGE | self.NIF_TIP | self.NIF_SHOWTIP | (self.NIF_ICON if hicon else 0)
        nid = self._construir_nid(self._hwnd)
        nid.uFlags = flags
        if hicon:
            nid.hIcon = hicon
        if not self._icono_activo:
            if not shell32.Shell_NotifyIconW(self.NIM_ADD, ctypes.byref(nid)):
                return False
            nid.uTimeoutOrVersion = self.NOTIFYICON_VERSION_4
            shell32.Shell_NotifyIconW(self.NIM_SETVERSION, ctypes.byref(nid))
            self._icono_activo = True
            return True
        if shell32.Shell_NotifyIconW(self.NIM_MODIFY, ctypes.byref(nid)):
            return True
        self._icono_activo = False
        if shell32.Shell_NotifyIconW(self.NIM_ADD, ctypes.byref(nid)):
            nid.uTimeoutOrVersion = self.NOTIFYICON_VERSION_4
            shell32.Shell_NotifyIconW(self.NIM_SETVERSION, ctypes.byref(nid))
            self._icono_activo = True
            return True
        return False

    def _despachar_notificaciones_pendientes(self):
        if not WIN or not self._hwnd or not self._visible:
            while not self._notif_q.empty():
                try:
                    self._notif_q.get_nowait()
                except queue.Empty:
                    break
            return
        if not self._icono_activo and not self._sincronizar_icono():
            return
        hicon = self._cargar_icono()
        flags_base = self.NIF_MESSAGE | self.NIF_TIP | self.NIF_SHOWTIP | (self.NIF_ICON if hicon else 0)
        while True:
            try:
                titulo, mensaje = self._notif_q.get_nowait()
            except queue.Empty:
                break
            nid = self._construir_nid(self._hwnd)
            nid.uFlags = flags_base | self.NIF_INFO
            if hicon:
                nid.hIcon = hicon
                nid.hBalloonIcon = hicon
                nid.dwInfoFlags = self.NIIF_USER | self.NIIF_LARGE_ICON
            else:
                nid.dwInfoFlags = self.NIIF_INFO
            nid.uTimeoutOrVersion = 10000
            nid.szInfoTitle = titulo[:63]
            nid.szInfo = mensaje[:255]
            if not shell32.Shell_NotifyIconW(self.NIM_MODIFY, ctypes.byref(nid)):
                self._icono_activo = False
                if self._sincronizar_icono():
                    shell32.Shell_NotifyIconW(self.NIM_MODIFY, ctypes.byref(nid))

    def _mostrar_menu_contextual(self, hwnd):
        if not WIN:
            return
        pt = _POINT()
        if not user32.GetCursorPos(ctypes.byref(pt)):
            return
        hmenu = user32.CreatePopupMenu()
        if not hmenu:
            return
        try:
            for cmd_id, etiqueta in construir_items_menu_bandeja(self._activo, self._pausado):
                if cmd_id == 0 or etiqueta is None:
                    user32.AppendMenuW(hmenu, self.MF_SEPARATOR, 0, None)
                else:
                    user32.AppendMenuW(hmenu, self.MF_STRING, cmd_id, str(etiqueta))
            user32.SetMenuDefaultItem(hmenu, TRAY_CMD_RESTAURAR, 0)
            user32.SetForegroundWindow(hwnd)
            flags = self.TPM_LEFTALIGN | self.TPM_RIGHTBUTTON | self.TPM_RETURNCMD | self.TPM_NONOTIFY
            sel = int(user32.TrackPopupMenu(hmenu, flags, pt.x, pt.y, 0, hwnd, None) or 0)
            user32.PostMessageW(hwnd, 0, 0, 0)
            mapa = {
                TRAY_CMD_RESTAURAR: "tray_restaurar",
                TRAY_CMD_INICIAR: "tray_ya",
                TRAY_CMD_PAUSAR: "tray_pausa",
                TRAY_CMD_DETENER: "tray_detener",
                TRAY_CMD_SALIR: "tray_salir",
            }
            if sel in mapa:
                self._emitir_accion(mapa[sel])
        finally:
            user32.DestroyMenu(hmenu)

    def _bucle_mensajes(self):
        configurar_prioridad_hilo(-1)
        clase = f"AutoFarmPatapon3Tray_{id(self)}"
        hinst = kernel32.GetModuleHandleW(None)
        self._clase_nombre = clase
        self._hinst = hinst
        self._msg_taskbar = user32.RegisterWindowMessageW("TaskbarCreated")

        def wndproc(hwnd, msg, wParam, lParam):
            if msg == self.WM_TRAY:
                ev = lParam & 0xFFFF
                if ev in (
                    self.WM_LBUTTONUP,
                    self.WM_LBUTTONDBLCLK,
                    self.NIN_SELECT,
                    self.NIN_KEYSELECT,
                    self.NIN_BALLOONUSERCLICK,
                ):
                    self._emitir_accion("tray_restaurar")
                    return 0
                if ev in (self.WM_RBUTTONUP, self.WM_CONTEXTMENU):
                    ahora = time.monotonic()
                    if ahora - self._ultimo_menu_ts >= 0.2:
                        self._mostrar_menu_contextual(hwnd)
                        self._ultimo_menu_ts = time.monotonic()
                    return 0
                return 0
            if msg == self.WM_APP_SYNC:
                self._sincronizar_icono()
                return 0
            if msg == self.WM_APP_NOTIFY:
                self._despachar_notificaciones_pendientes()
                return 0
            if self._msg_taskbar and msg == self._msg_taskbar:
                if self._visible:
                    self._icono_activo = False
                    self._sincronizar_icono()
                return 0
            if msg == self.WM_CLOSE:
                self._eliminar_icono()
                user32.DestroyWindow(hwnd)
                return 0
            if msg == self.WM_DESTROY:
                self._eliminar_icono()
                user32.PostQuitMessage(0)
                return 0
            return user32.DefWindowProcW(hwnd, msg, wParam, lParam)

        self._wndproc_ref = _WNDPROC(wndproc)
        wc = _WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.lpszClassName = clase
        atom = user32.RegisterClassExW(ctypes.byref(wc))
        self._clase_atom = atom
        hwnd = None
        if atom:
            hwnd = user32.CreateWindowExW(
                0, clase, "AutoFarmPatapon3Tray", 0x80000000,
                0, 0, 0, 0, None, None, hinst, None
            )
        self._hwnd = hwnd
        self._listo.set()
        if not hwnd:
            return
        if self._visible:
            self._sincronizar_icono()
        msg = _MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        self._eliminar_icono()
        self._hwnd = None
        if self._clase_atom and self._clase_nombre:
            try:
                user32.UnregisterClassW(self._clase_nombre, self._hinst)
            except Exception:
                pass
            self._clase_atom = None

    def _asegurar_hilo(self):
        if not WIN or self._cerrado:
            return False
        with self._lock:
            if self._cerrado:
                return False
            if self._hilo is None or not self._hilo.is_alive():
                self._listo.clear()
                self._hilo = threading.Thread(target=self._bucle_mensajes, daemon=True)
                self._hilo.start()
        self._listo.wait(timeout=1.5)
        return bool(self._hwnd)

    def mostrar_icono(self, tooltip=None, activo=None, pausado=None):
        if tooltip is not None:
            self._tooltip = str(tooltip)[:127]
        if activo is not None:
            self._activo = bool(activo)
        if pausado is not None:
            self._pausado = bool(pausado)
        if not WIN:
            self._visible = False
            return False
        self._visible = True
        if not self._asegurar_hilo():
            self._visible = False
            return False
        user32.PostMessageW(self._hwnd, self.WM_APP_SYNC, 0, 0)
        return True

    def ocultar_icono(self):
        self._visible = False
        if WIN and self._hwnd:
            user32.PostMessageW(self._hwnd, self.WM_APP_SYNC, 0, 0)

    def actualizar_estado(self, activo=False, pausado=False, estado="en espera", crono_txt="00:00:00", habilidades=0):
        nuevo_tip = construir_tooltip_bandeja(estado=estado, crono_txt=crono_txt, habilidades=habilidades)
        nuevo_act = bool(activo)
        nuevo_pau = bool(pausado)
        cambio = (
            nuevo_tip != self._tooltip
            or nuevo_act != self._activo
            or nuevo_pau != self._pausado
        )
        self._tooltip = nuevo_tip
        self._activo = nuevo_act
        self._pausado = nuevo_pau
        if cambio and self._visible and WIN and self._hwnd:
            user32.PostMessageW(self._hwnd, self.WM_APP_SYNC, 0, 0)

    def mostrar_notificacion(self, titulo, mensaje):
        if not WIN or not self._visible or self._cerrado or not self._hwnd:
            return False
        self._notif_q.put((str(titulo)[:63], str(mensaje)[:255]))
        user32.PostMessageW(self._hwnd, self.WM_APP_NOTIFY, 0, 0)
        return True

    def cerrar(self):
        with self._lock:
            if self._cerrado:
                return
            self._cerrado = True
            self._visible = False
            hilo = self._hilo
            hwnd = self._hwnd
        if WIN and hwnd:
            try:
                user32.PostMessageW(hwnd, self.WM_CLOSE, 0, 0)
            except Exception:
                pass
        if hilo is not None and hilo.is_alive():
            try:
                hilo.join(timeout=1.5)
            except Exception:
                pass
        if WIN and self._hicon:
            try:
                user32.DestroyIcon(self._hicon)
            except Exception:
                pass
            self._hicon = None


def habilitar_dpi_windows():
    """Activa DPI Awareness en Windows 10/11 para fuentes y gráficos nítidos."""
    if not WIN:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


_RE_VERSION = re.compile(r"^\s*v?(\d+(?:\.\d+)*)(.*)$", re.IGNORECASE)
_RE_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_RE_GIT_REMOTE = re.compile(
    r"github\.com[:/]([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?\s*$"
)


def parsear_version(texto):
    """Convierte una etiqueta de versión (ej. 'v5.4.0') en ((5, 4), es_final) o None."""
    if not isinstance(texto, str):
        return None
    m = _RE_VERSION.match(texto)
    if not m:
        return None
    nums = [int(p) for p in m.group(1).split(".")]
    while len(nums) > 1 and nums[-1] == 0:
        nums.pop()
    sufijo = m.group(2).strip()
    es_final = (sufijo == "" or sufijo.startswith("+"))
    return (tuple(nums), es_final)


def es_version_mas_nueva(actual, remota):
    """Devuelve True si la versión remota es estrictamente superior a la actual."""
    p_act = parsear_version(actual)
    p_rem = parsear_version(remota)
    if p_act is None or p_rem is None:
        return False
    n_act, f_act = p_act
    n_rem, f_rem = p_rem
    if n_rem != n_act:
        return n_rem > n_act
    return (not f_act) and f_rem


def _repo_github_valido(texto):
    if not isinstance(texto, str):
        return None
    limpio = texto.strip().strip("/")
    if _RE_REPO.match(limpio):
        return limpio
    return None


def extraer_repo_git_local(inicio_dir=None):
    """Intenta leer el slug owner/repo de GitHub desde .git/config si existe localmente."""
    raices = []
    for base in (inicio_dir or base_dir(), os.getcwd()):
        if not base:
            continue
        cur = os.path.abspath(base)
        for _ in range(6):
            if cur not in raices:
                raices.append(cur)
            padre = os.path.dirname(cur)
            if padre == cur:
                break
            cur = padre

    for raiz in raices:
        git_cfg = os.path.join(raiz, ".git", "config")
        if not os.path.isfile(git_cfg):
            continue
        try:
            with open(git_cfg, encoding="utf-8", errors="ignore") as fh:
                lineas = fh.readlines()
        except OSError:
            continue
        en_origin = False
        candidato_fallback = None
        for linea in lineas:
            s = linea.strip()
            if s.startswith("["):
                en_origin = (s.lower() == '[remote "origin"]')
                continue
            if "=" not in s:
                continue
            k, v = s.split("=", 1)
            if k.strip().lower() != "url":
                continue
            m = _RE_GIT_REMOTE.search(v.strip())
            if not m:
                continue
            slug = _repo_github_valido(m.group(1))
            if not slug:
                continue
            if en_origin:
                return slug
            if candidato_fallback is None:
                candidato_fallback = slug
        if candidato_fallback:
            return candidato_fallback
    return None


def resolver_repo_github(repo_cfg=None, inicio_dir=None):
    """Resuelve 'owner/repo' usando env, config, .git local o valor por defecto."""
    env_repo = _repo_github_valido(os.environ.get("AUTOFARM_GITHUB_REPO", ""))
    if env_repo:
        return env_repo
    cfg_repo = _repo_github_valido(repo_cfg)
    if cfg_repo:
        return cfg_repo
    local_repo = extraer_repo_git_local(inicio_dir=inicio_dir)
    if local_repo:
        return local_repo
    return GITHUB_REPO_DEFAULT


_HOSTS_ACTUALIZACION_PERMITIDOS = (
    "github.com",
    "api.github.com",
    "objects.githubusercontent.com",
    "github-releases.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "codeload.github.com",
)


def _url_actualizacion_segura(url):
    """Valida que la URL sea HTTPS y pertenezca a dominios oficiales de GitHub."""
    u = str(url or "").strip()
    if not u:
        return False
    try:
        parsed = urllib.parse.urlparse(u)
    except Exception:
        return False
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    return any(host == h or host.endswith("." + h) for h in _HOSTS_ACTUALIZACION_PERMITIDOS)


def seleccionar_assets_release(data, repo_res=""):
    """Extrae URLs seguras de instalador Setup, ejecutable portable y ZIP de la Release."""
    setup_url = ""
    setup_nombre = ""
    setup_size = 0
    exe_url = ""
    exe_nombre = ""
    exe_size = 0
    zip_url = ""

    assets = data.get("assets") if isinstance(data, dict) else None
    if isinstance(assets, list):
        for asset in assets:
            if not isinstance(asset, dict):
                continue
            nombre = os.path.basename(str(asset.get("name") or "").strip())
            url_d = str(asset.get("browser_download_url") or "").strip()
            try:
                tam = max(0, int(asset.get("size") or 0))
            except (TypeError, ValueError):
                tam = 0
            if not nombre or not _url_actualizacion_segura(url_d):
                continue
            low = nombre.lower()
            if low.endswith(".exe"):
                if "setup" in low or "instalador" in low or "installer" in low:
                    if not setup_url:
                        setup_url, setup_nombre, setup_size = url_d, nombre, tam
                elif not exe_url:
                    exe_url, exe_nombre, exe_size = url_d, nombre, tam
            elif low.endswith(".zip") and not zip_url:
                zip_url = url_d

    zipball = str((data or {}).get("zipball_url") or "").strip()
    if not zip_url and _url_actualizacion_segura(zipball):
        zip_url = zipball
    tag_s = str((data or {}).get("tag_name") or "").strip()
    if not zip_url and repo_res and tag_s:
        cand_zip = f"https://github.com/{repo_res}/archive/refs/tags/{tag_s}.zip"
        if _url_actualizacion_segura(cand_zip):
            zip_url = cand_zip

    return {
        "setup_url": setup_url,
        "setup_nombre": setup_nombre,
        "setup_size": setup_size,
        "exe_url": exe_url,
        "exe_nombre": exe_nombre,
        "exe_size": exe_size,
        "zip_url": zip_url,
    }


def buscar_actualizacion_github(version_actual=VERSION, repo=None, timeout=4.0, opener=None):
    """Consulta GitHub Releases (/releases/latest) y devuelve info si hay nueva versión."""
    repo_res = resolver_repo_github(repo)
    api_url = f"https://api.github.com/repos/{repo_res}/releases/latest"
    req = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"AutoFarm-Patapon3/{version_actual}",
        },
    )
    abrir = opener or urllib.request.urlopen
    try:
        with abrir(req, timeout=timeout) as resp:
            raw = resp.read()
        data = json.loads(raw.decode("utf-8", errors="replace"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    if data.get("draft") or data.get("prerelease"):
        return None
    tag = str(data.get("tag_name") or "").strip()
    if not tag or not es_version_mas_nueva(version_actual, tag):
        return None
    ver_remota = tag[1:] if tag[:1].lower() == "v" else tag
    url_fallback = f"https://github.com/{repo_res}/releases/latest"
    html_url = str(data.get("html_url") or url_fallback).strip()
    if not _url_actualizacion_segura(html_url):
        html_url = url_fallback
    nombre = str(data.get("name") or tag).strip()
    notas = str(data.get("body") or "").strip()
    assets_info = seleccionar_assets_release(data, repo_res=repo_res)
    res = {
        "hay_nueva": True,
        "version": ver_remota,
        "tag": tag,
        "actual": str(version_actual),
        "url": html_url,
        "nombre": nombre,
        "repo": repo_res,
        "notas": notas,
    }
    res.update(assets_info)
    return res


def _detectar_raiz_git_actual(inicio_dir=None):
    """Devuelve la raíz del repositorio Git si la app corre desde código clonado con .git."""
    cur = os.path.abspath(inicio_dir or base_dir())
    for _ in range(4):
        if os.path.isdir(os.path.join(cur, ".git")):
            return cur
        padre = os.path.dirname(cur)
        if padre == cur:
            break
        cur = padre
    return None


def planificar_estrategia_actualizacion(info, frozen=None, tiene_unins=None, tiene_git=None):
    """Determina la estrategia óptima de auto-instalación según cómo se ejecuta la aplicación."""
    if not isinstance(info, dict):
        return "manual", "", ""
    es_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else bool(frozen)
    dir_app = base_dir()
    if tiene_unins is None:
        tiene_unins = any(
            os.path.isfile(os.path.join(dir_app, fn))
            for fn in ("unins000.exe", "unins001.exe")
        )
    if tiene_git is None:
        tiene_git = bool(_detectar_raiz_git_actual(dir_app))

    setup_url = info.get("setup_url") or ""
    setup_nom = info.get("setup_nombre") or f"Setup_AutoFarm_Patapon3_v{info.get('version', 'latest')}.exe"
    exe_url = info.get("exe_url") or ""
    exe_nom = info.get("exe_nombre") or "AutoFarm_Patapon.exe"
    zip_url = info.get("zip_url") or ""

    if es_frozen:
        if tiene_unins and _url_actualizacion_segura(setup_url):
            return "setup", setup_url, setup_nom
        if _url_actualizacion_segura(exe_url):
            return "exe_portable", exe_url, exe_nom
        if _url_actualizacion_segura(setup_url):
            return "setup", setup_url, setup_nom
    else:
        if tiene_git:
            return "git_pull", info.get("repo") or "", ""
        if _url_actualizacion_segura(zip_url):
            return "source_zip", zip_url, f"AutoFarm_Patapon3_{info.get('tag', 'latest')}.zip"
        if WIN and _url_actualizacion_segura(setup_url):
            return "setup", setup_url, setup_nom

    return "manual", str(info.get("url") or ""), ""


def descargar_archivo_actualizacion(url, destino, timeout=45.0, opener=None, progreso_fn=None):
    """Descarga un archivo de Release validando HTTPS y reportando progreso en bytes."""
    if not _url_actualizacion_segura(url):
        raise ValueError("URL de actualización no permitida (solo enlaces HTTPS oficiales de GitHub).")
    req = urllib.request.Request(
        url,
        headers={"User-Agent": f"AutoFarm-Patapon3/{VERSION}"},
    )
    abrir = opener or urllib.request.urlopen
    os.makedirs(os.path.dirname(os.path.abspath(destino)), exist_ok=True)
    descargado = 0
    with abrir(req, timeout=timeout) as resp:
        try:
            total = int(resp.headers.get("Content-Length") or 0)
        except Exception:
            total = 0
        with open(destino, "wb") as out:
            while True:
                bloque = resp.read(65536)
                if not bloque:
                    break
                out.write(bloque)
                descargado += len(bloque)
                if callable(progreso_fn):
                    try:
                        progreso_fn(descargado, total)
                    except Exception:
                        pass
    return descargado


def _validar_cabecera_pe_exe(ruta_exe, min_bytes=65536):
    try:
        if not os.path.isfile(ruta_exe) or os.path.getsize(ruta_exe) < int(min_bytes):
            return False
        with open(ruta_exe, "rb") as fh:
            return fh.read(2) == b"MZ"
    except OSError:
        return False


def _ps_quote(texto):
    return "'" + str(texto or "").replace("'", "''") + "'"


def _lanzar_script_reemplazo_windows(script_ps, work_dir=None):
    """Ejecuta un script PowerShell independiente sin ventana para aplicar la actualización tras cerrar."""
    flags = 0x08000000 | 0x00000008  # CREATE_NO_WINDOW | DETACHED_PROCESS
    fd, ruta_ps1 = tempfile.mkstemp(prefix="autofarm_upd_", suffix=".ps1")
    with os.fdopen(fd, "w", encoding="utf-8-sig") as fh:
        fh.write(script_ps)
    subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ruta_ps1],
        cwd=work_dir or tempfile.gettempdir(),
        creationflags=flags,
        close_fds=True,
    )
    return ruta_ps1


def _extraer_zip_actualizacion(ruta_zip, destino_app_dir):
    """Extrae App_Windows (o raíz equivalente) de un ZIP de GitHub preservando JSON de usuario."""
    preservar = {"autofarm_config.json", "autofarm_ia_memoria.json", "registro_autofarm.csv", "golpes_autofarm.csv"}
    conservar = {}
    for fn in preservar:
        p = os.path.join(destino_app_dir, fn)
        if os.path.isfile(p):
            try:
                with open(p, "rb") as fh:
                    conservar[fn] = fh.read()
            except OSError:
                pass

    os.makedirs(destino_app_dir, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="autofarm_zip_") as tmp_ext:
        tmp_abs = os.path.abspath(tmp_ext)
        with zipfile.ZipFile(ruta_zip, "r") as zf:
            for miembro in zf.infolist():
                if miembro.is_dir():
                    continue
                rel = os.path.normpath(miembro.filename).lstrip("\\/")
                if not rel or rel.startswith("..") or os.path.isabs(rel):
                    continue
                dest_m = os.path.abspath(os.path.join(tmp_abs, rel))
                if not dest_m.startswith(tmp_abs + os.sep) and dest_m != tmp_abs:
                    continue
                os.makedirs(os.path.dirname(dest_m), exist_ok=True)
                with zf.open(miembro, "r") as src_f, open(dest_m, "wb") as dst_f:
                    shutil.copyfileobj(src_f, dst_f)

        origen_app = None
        for root_d, dirs, files in os.walk(tmp_abs):
            if "autofarm_patapon.py" in files:
                origen_app = root_d
                break
        if not origen_app:
            raise RuntimeError("El paquete descargado no contiene los archivos esperados.")

        actualizados = 0
        for item in os.listdir(origen_app):
            src_i = os.path.join(origen_app, item)
            if not os.path.isfile(src_i):
                continue
            if item.lower() in preservar:
                continue
            shutil.copy2(src_i, os.path.join(destino_app_dir, item))
            actualizados += 1

    for fn, contenido in conservar.items():
        try:
            with open(os.path.join(destino_app_dir, fn), "wb") as fh:
                fh.write(contenido)
        except OSError:
            pass
    return actualizados


def ejecutar_auto_actualizacion(info, log_fn=None, progreso_fn=None, opener=None, base_dir_fn=base_dir):
    """Descarga e instala automáticamente la nueva versión según el entorno y prepara el reinicio."""
    modo, url_obj, nombre_obj = planificar_estrategia_actualizacion(info)
    if modo == "manual" or not url_obj:
        return {"ok": False, "modo": "manual", "error": "No se encontró instalador ni paquete compatible para auto-instalar."}

    dir_app = os.path.abspath(base_dir_fn())
    ver = str(info.get("version") or "nueva").strip()

    if modo == "setup":
        if not WIN:
            return {"ok": False, "modo": modo, "error": "El instalador automático (.exe) solo se ejecuta en Windows."}
        tmp_dir = tempfile.mkdtemp(prefix=f"autofarm_setup_{ver}_")
        ruta_setup = os.path.join(tmp_dir, nombre_obj or f"Setup_AutoFarm_Patapon3_v{ver}.exe")
        if callable(log_fn):
            log_fn(f">>> Descargando instalador v{ver} ({os.path.basename(ruta_setup)})...")
        descargar_archivo_actualizacion(url_obj, ruta_setup, opener=opener, progreso_fn=progreso_fn)
        if not _validar_cabecera_pe_exe(ruta_setup):
            raise RuntimeError("El instalador descargado no es un ejecutable válido de Windows.")
        exe_relaunch = sys.executable if getattr(sys, "frozen", False) else os.path.join(dir_app, "AutoFarm_Patapon.exe")
        script_ps = "\n".join([
            f"$pidApp = {os.getpid()}",
            "try { Wait-Process -Id $pidApp -Timeout 20 -ErrorAction SilentlyContinue } catch {}",
            "Start-Sleep -Milliseconds 350",
            f"$setup = {_ps_quote(ruta_setup)}",
            f"$dirInst = {_ps_quote(dir_app)}",
            "$args = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', ('/DIR=\"' + $dirInst + '\"'))",
            "Start-Process -FilePath $setup -ArgumentList $args -Wait",
            "Start-Sleep -Milliseconds 300",
            f"$appExe = {_ps_quote(exe_relaunch)}",
            "if (Test-Path $appExe) { Start-Process -FilePath $appExe -WorkingDirectory $dirInst }",
            f"try {{ Remove-Item -LiteralPath {_ps_quote(tmp_dir)} -Recurse -Force -ErrorAction SilentlyContinue }} catch {{}}",
            "Remove-Item -LiteralPath $MyInvocation.MyCommand.Path -Force -ErrorAction SilentlyContinue",
        ])
        _lanzar_script_reemplazo_windows(script_ps)
        return {"ok": True, "reiniciar": True, "modo": "setup", "archivo": ruta_setup}

    if modo == "exe_portable":
        if not WIN:
            return {"ok": False, "modo": modo, "error": "La auto-actualización de .exe solo funciona en Windows."}
        tmp_dir = tempfile.mkdtemp(prefix=f"autofarm_exe_{ver}_")
        ruta_nueva = os.path.join(tmp_dir, nombre_obj or "AutoFarm_Patapon.exe")
        if callable(log_fn):
            log_fn(f">>> Descargando actualización portable v{ver}...")
        descargar_archivo_actualizacion(url_obj, ruta_nueva, opener=opener, progreso_fn=progreso_fn)
        if not _validar_cabecera_pe_exe(ruta_nueva):
            raise RuntimeError("El ejecutable descargado está incompleto o dañado.")
        exe_actual = os.path.abspath(sys.executable)
        script_ps = "\n".join([
            f"$pidApp = {os.getpid()}",
            "try { Wait-Process -Id $pidApp -Timeout 20 -ErrorAction SilentlyContinue } catch {}",
            f"$src = {_ps_quote(ruta_nueva)}",
            f"$dst = {_ps_quote(exe_actual)}",
            "$ok = $false",
            "for ($i = 0; $i -lt 20; $i++) {",
            "  try { Move-Item -LiteralPath $src -Destination $dst -Force; $ok = $true; break } catch { Start-Sleep -Milliseconds 350 }",
            "}",
            f"if ($ok) {{ Start-Process -FilePath $dst -WorkingDirectory {_ps_quote(os.path.dirname(exe_actual))} }}",
            f"try {{ Remove-Item -LiteralPath {_ps_quote(tmp_dir)} -Recurse -Force -ErrorAction SilentlyContinue }} catch {{}}",
            "Remove-Item -LiteralPath $MyInvocation.MyCommand.Path -Force -ErrorAction SilentlyContinue",
        ])
        _lanzar_script_reemplazo_windows(script_ps)
        return {"ok": True, "reiniciar": True, "modo": "exe_portable", "archivo": ruta_nueva}

    if modo == "git_pull":
        raiz_git = _detectar_raiz_git_actual(dir_app)
        if not raiz_git:
            raise RuntimeError("No se encontró el directorio .git local.")
        if callable(log_fn):
            log_fn(f">>> Descargando actualización v{ver} desde Git...")
        nw = 0x08000000 if WIN else 0
        r = subprocess.run(
            ["git", "pull", "--ff-only"],
            cwd=raiz_git,
            capture_output=True,
            text=True,
            timeout=35,
            creationflags=nw,
        )
        if r.returncode != 0:
            err_g = (r.stderr or r.stdout or "git pull falló").strip()
            raise RuntimeError(f"No se pudo actualizar vía git: {err_g[:140]}")
        req_txt = os.path.join(dir_app, "requirements.txt")
        if os.path.isfile(req_txt):
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "--quiet", "--upgrade", "-r", req_txt],
                cwd=dir_app,
                capture_output=True,
                text=True,
                timeout=90,
                creationflags=nw,
            )
        script_pyw = os.path.join(dir_app, "AutoFarm_Patapon.pyw")
        objetivo_py = script_pyw if os.path.isfile(script_pyw) else os.path.join(dir_app, "autofarm_patapon.py")
        subprocess.Popen([sys.executable, objetivo_py], cwd=dir_app, creationflags=nw, close_fds=True)
        return {"ok": True, "reiniciar": True, "modo": "git_pull"}

    if modo == "source_zip":
        with tempfile.TemporaryDirectory(prefix=f"autofarm_src_{ver}_") as tmp_z:
            ruta_zip = os.path.join(tmp_z, nombre_obj or f"autofarm_{ver}.zip")
            if callable(log_fn):
                log_fn(f">>> Descargando paquete v{ver} desde GitHub...")
            descargar_archivo_actualizacion(url_obj, ruta_zip, opener=opener, progreso_fn=progreso_fn)
            n_arch = _extraer_zip_actualizacion(ruta_zip, dir_app)
            if n_arch <= 0:
                raise RuntimeError("No se actualizó ningún archivo del paquete.")
        nw = 0x08000000 if WIN else 0
        req_txt = os.path.join(dir_app, "requirements.txt")
        if os.path.isfile(req_txt):
            try:
                subprocess.run(
                    [sys.executable, "-m", "pip", "install", "--quiet", "--upgrade", "-r", req_txt],
                    cwd=dir_app,
                    capture_output=True,
                    text=True,
                    timeout=90,
                    creationflags=nw,
                )
            except Exception:
                pass
        script_pyw = os.path.join(dir_app, "AutoFarm_Patapon.pyw")
        objetivo_py = script_pyw if os.path.isfile(script_pyw) else os.path.join(dir_app, "autofarm_patapon.py")
        subprocess.Popen([sys.executable, objetivo_py], cwd=dir_app, creationflags=nw, close_fds=True)
        return {"ok": True, "reiniciar": True, "modo": "source_zip"}

    return {"ok": False, "modo": "manual", "error": "Modo de actualización no compatible."}


def iniciar_comprobacion_actualizaciones(al_encontrar, version_actual=VERSION, repo=None, timeout=4.0, opener=None):
    """Lanza la comprobación de GitHub Releases en segundo plano sin bloquear el arranque."""
    def _tarea():
        try:
            info = buscar_actualizacion_github(
                version_actual=version_actual,
                repo=repo,
                timeout=timeout,
                opener=opener,
            )
            if info and info.get("hay_nueva") and callable(al_encontrar):
                al_encontrar(info)
        except Exception:
            pass

    hilo = threading.Thread(target=_tarea, name="github-update-check", daemon=True)
    hilo.start()
    return hilo


# ============================================================ audio del juego -> compás real
class EstimadorBpmEMA:
    """Ventana deslizante con media ponderada exponencial (EMA) y filtro MAD para BPM."""

    def __init__(self, ventana=10, decay=0.78, alpha_base=0.28):
        self.ventana = max(3, int(ventana))
        self.decay = max(0.35, min(0.95, float(decay)))
        self.alpha_base = max(0.08, min(0.85, float(alpha_base)))
        self.muestras = collections.deque(maxlen=self.ventana)
        self.bpm_ema = None
        self._dir_racha = 0
        self._ultima_vel = 1.0

    def reiniciar(self):
        self.muestras.clear()
        self.bpm_ema = None
        self._dir_racha = 0

    def actualizar(self, bpm_inst, conf=0.5, vel=1.0, ahora=None):
        try:
            b = float(bpm_inst)
            c = float(conf)
            v = sanear_velocidad(vel, 1.0)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(b) or b < 40.0 or b > 240.0:
            return None
        c = max(0.0, min(1.0, c if math.isfinite(c) else 0.0))
        if c < 0.20:
            return None

        t_now = time.perf_counter() if ahora is None else float(ahora)
        self._ultima_vel = v

        aceptada = True
        peso_atipico = 1.0
        if len(self.muestras) >= 4:
            vals_ord = sorted(m["bpm"] for m in self.muestras)
            med = vals_ord[len(vals_ord) // 2]
            desvs = sorted(abs(x - med) for x in vals_ord)
            mad = desvs[len(desvs) // 2]
            umbral = max(0.35, 3.0 * max(0.08, mad))
            dif = abs(b - med)
            if dif > umbral:
                if c < 0.65:
                    aceptada = False
                    peso_atipico = 0.0
                else:
                    peso_atipico = max(0.25, umbral / max(dif, 1e-6))

        if aceptada:
            self.muestras.append({"t": t_now, "bpm": b, "conf": c, "peso_rob": peso_atipico})

        if not self.muestras:
            return None

        n = len(self.muestras)
        w_sum = 0.0
        bw_sum = 0.0
        for idx, m in enumerate(self.muestras):
            edad = (n - 1) - idx
            w = (self.decay ** edad) * max(0.15, m["conf"]) * m["peso_rob"]
            w_sum += w
            bw_sum += w * m["bpm"]
        bpm_vent = (bw_sum / w_sum) if w_sum > 0.0 else b

        if self.bpm_ema is None:
            self.bpm_ema = round(bpm_vent, 4)
        elif aceptada:
            diff_ema = bpm_vent - self.bpm_ema
            if abs(diff_ema) >= 0.015:
                signo = 1 if diff_ema > 0 else -1
                if (signo > 0 and self._dir_racha >= 0) or (signo < 0 and self._dir_racha <= 0):
                    self._dir_racha += signo
                else:
                    self._dir_racha = signo
            else:
                self._dir_racha = 0

            factor_conf = 0.65 + 0.70 * max(0.0, c - 0.25) / 0.75
            factor_turbo = 1.0 + max(0.0, min(0.55, (v - 1.5) * 0.22))
            factor_tendencia = 1.35 if abs(self._dir_racha) >= 2 else 1.0
            alpha = max(0.10, min(0.68, self.alpha_base * factor_conf * factor_turbo * factor_tendencia))
            self.bpm_ema = self.bpm_ema * (1.0 - alpha) + bpm_vent * alpha

        bpm_actual = round(sanear_bpm(self.bpm_ema, b), 3)
        desvs_fin = [abs(m["bpm"] - bpm_actual) for m in self.muestras]
        desvio_bpm = round(sum(desvs_fin) / len(desvs_fin), 3)
        return {
            "bpm_ema": bpm_actual,
            "bpm_ventana": round(bpm_vent, 3),
            "desvio_bpm": desvio_bpm,
            "n": n,
            "aceptada": aceptada,
        }


def _envolver_periodo(err, periodo):
    if periodo <= 0.0:
        return err
    return ((err + 0.5 * periodo) % periodo) - 0.5 * periodo


def calcular_autocalibracion_inicio(
    inicio_modo,
    obj_real,
    est,
    vel,
    bpm_actual,
    bpm_base,
    auto_bpm=True,
    ahora=None,
):
    """Calcula la auto-calibración automática de BPM y alineación de compás al iniciar."""
    if not est or est.get("conf", 0.0) < 0.30 or not est.get("periodo"):
        return None
    P = float(est["periodo"])
    if P <= 0.0:
        return None
    v = sanear_velocidad(vel, 1.0)
    bpm_med = sanear_bpm(60.0 / (P * v), bpm_actual)
    bpm_cal = None
    if auto_bpm and abs(bpm_med - bpm_base) <= 4.5 and abs(bpm_med - bpm_actual) >= 0.005:
        bpm_cal = bpm_med

    fase_bgm = float(est.get("fase", 0.0))
    B = fase_bgm + round((obj_real - fase_bgm) / P) * P
    err_s = _envolver_periodo(B - obj_real, P)

    offset_obj_s = 0.0
    e_ref_obj = None
    if inicio_modo == "ya":
        offset_obj_s = err_s
        if ahora is not None:
            t_min = float(ahora) + 0.008
            while (obj_real + offset_obj_s) < t_min:
                offset_obj_s += P
        e_ref_obj = 0.0

    return {
        "bpm_calibrado": bpm_cal,
        "bpm_medido": bpm_med,
        "err_ms": round(err_s * 1000.0, 2),
        "offset_objetivo_s": offset_obj_s,
        "e_ref_obj": e_ref_obj,
        "conf": float(est.get("conf", 0.0)),
    }


class AudioSync:
    HOP = 0.005

    def __init__(self, log=print):
        self.log = log
        self._lock = threading.Lock()
        self.eventos = collections.deque(maxlen=4000)
        self.chimes = collections.deque(maxlen=64)
        self.offsets = collections.deque(maxlen=160)
        self.hits = collections.deque(maxlen=250)
        self.ultimo = None
        self.id_est = 0
        self.tasa = 0
        self.canales = 2
        self.n_total = 0
        self._hop_n = 0
        self._hops = 0
        self._buf = array.array("h")
        self._hist = collections.deque(maxlen=4)
        self._nov_dev = 0.14
        self._nov_prev2 = 0.0
        self._nov_prev1 = 0.0
        self._ult_onset_hop = -100
        self._hf_hist = collections.deque(maxlen=16)
        self._hf_base = 0.0
        self._ratio_base = 0.04
        self._chime_streak = 0
        self._chime_burst_t0 = -99.0
        self._ult_chime_ts = -99.0
        self._pa = None
        self._p = None
        self._flujo = None
        self._parar = threading.Event()
        self._hilo = None
        self.p0 = 0.5
        self.activo = False
        self.dispositivo_nombre = ""
        self._t_iniciado = 0.0

    def limpiar_chimes(self):
        with self._lock:
            self.chimes.clear()
        self._chime_streak = 0
        self._chime_burst_t0 = -99.0

    def registrar_hit(self, t_s):
        with self._lock:
            self.hits.append(t_s)

    @staticmethod
    def _elegir_dispositivo_loopback(p, pa):
        fn_def = getattr(p, "get_default_wasapi_loopback", None)
        if callable(fn_def):
            try:
                dev = fn_def()
                if dev and int(dev.get("maxInputChannels", 0)) > 0:
                    return dev
            except Exception:
                pass
        wasapi = p.get_host_api_info_by_type(pa.paWASAPI)
        out_dev = p.get_device_info_by_index(wasapi["defaultOutputDevice"])
        if out_dev.get("isLoopbackDevice") and int(out_dev.get("maxInputChannels", 0)) > 0:
            return out_dev
        out_name = str(out_dev.get("name", ""))
        out_low = out_name.lower()
        out_pref = out_low[:20]
        out_rate = int(out_dev.get("defaultSampleRate", 0) or 0)
        lbs = [lb for lb in p.get_loopback_device_info_generator() if int(lb.get("maxInputChannels", 0)) > 0]
        for lb in lbs:
            lb_name = str(lb.get("name", ""))
            lb_base = lb_name.replace(" [Loopback]", "").strip()
            lb_low = lb_base.lower()
            if out_name in lb_name or (lb_base and lb_base in out_name) or (out_pref and out_pref in lb_low):
                return lb
        for lb in lbs:
            if out_rate and int(lb.get("defaultSampleRate", 0) or 0) == out_rate:
                return lb
        if lbs:
            return lbs[0]
        raise RuntimeError("No se encontró ningún dispositivo loopback WASAPI de entrada.")

    def iniciar(self):
        try:
            import pyaudiowpatch as pa
        except ImportError:
            return "Falta 'pyaudiowpatch'. Ejecuta crear_exe.bat o pip install pyaudiowpatch."
        try:
            self._pa = pa
            p = pa.PyAudio()
            self._p = p
            disp = self._elegir_dispositivo_loopback(p, pa)
            self.dispositivo_nombre = str(disp.get("name", "WASAPI Loopback"))
            self.canales = max(1, int(disp["maxInputChannels"]))
            self.tasa = int(disp["defaultSampleRate"])
            self._hop_n = max(8, int(self.tasa * self.HOP))
            self._parar.clear()
            self._t_iniciado = time.perf_counter()
            self._flujo = p.open(format=pa.paInt16, channels=self.canales, rate=self.tasa, input=True,
                                 input_device_index=disp["index"], frames_per_buffer=1024,
                                 stream_callback=self._callback)
            self.activo = True
            self._hilo = threading.Thread(target=self._bucle, daemon=True)
            self._hilo.start()
            return None
        except Exception as e:
            self.detener()
            return f"No se pudo escuchar el audio: {e}"

    def detener(self):
        self._parar.set()
        self.activo = False
        try:
            if self._flujo is not None:
                self._flujo.stop_stream()
                self._flujo.close()
        except Exception:
            pass
        hilo = self._hilo
        if hilo is not None and hilo.is_alive() and threading.current_thread() is not hilo:
            try:
                hilo.join(timeout=0.5)
            except Exception:
                pass
        try:
            if self._p is not None:
                self._p.terminate()
        except Exception:
            pass
        self._hilo = None
        self._flujo = None
        self._p = None

    def _callback(self, datos, frames, info, estado):
        if self._parar.is_set():
            pa = self._pa
            flag = getattr(pa, "paComplete", 1) if pa is not None else 1
            return (None, flag)
        try:
            self.procesar(datos, time.perf_counter())
        except Exception:
            pass
        pa = self._pa
        flag = getattr(pa, "paContinue", 0) if pa is not None else 0
        return (None, flag)

    def procesar(self, datos, ahora):
        m = array.array("h")
        m.frombytes(datos)
        c = self.canales
        if c >= 2:
            mono = array.array("h", ((l + r) >> 1 for l, r in zip(m[0::c], m[1::c])))
        else:
            mono = m
        self.n_total += len(mono)
        with self._lock:
            self.offsets.append(ahora - self.n_total / self.tasa)
        buf = self._buf
        buf.extend(mono)
        hop = self._hop_n
        dur = hop / self.tasa
        nuevos_ev = []
        nuevos_ch = []
        while len(buf) >= hop:
            bloque = buf[:hop]
            del buf[:hop]
            e = 0
            hf_e = 0
            low_e = 0
            ant = bloque[0]
            ant2 = ant
            for x in bloque[1:]:
                d = x - ant
                e += d * d
                d2 = x - 2 * ant + ant2
                hf_e += d2 * d2
                s2 = x + ant
                low_e += s2 * s2
                ant2 = ant
                ant = x
            le = math.log(1.0 + e / hop)
            le_hf = math.log(1.0 + hf_e / hop)
            hf_ratio = (hf_e * 40.0) / (low_e + 1.0)
            if len(self._hist) >= 4:
                nov_cur = le - sum(self._hist) / len(self._hist)
                self._nov_dev = 0.94 * self._nov_dev + 0.06 * min(0.45, max(0.06, abs(nov_cur)))
                umbral_nov = max(0.32, min(0.78, 0.24 + 1.20 * self._nov_dev))
                nov_mid = self._nov_prev1
                hop_mid = self._hops - 1
                min_gap_s = max(0.035, min(0.085, 0.36 * max(0.08, self.p0)))
                if (nov_mid > umbral_nov and nov_mid > self._nov_prev2 and nov_mid >= nov_cur
                        and ((hop_mid - self._ult_onset_hop) * dur) >= min_gap_s):
                    denom = self._nov_prev2 - 2.0 * nov_mid + nov_cur
                    delta_h = (max(-0.45, min(0.45, 0.5 * (self._nov_prev2 - nov_cur) / denom))
                               if denom < -1e-9 else 0.0)
                    nuevos_ev.append(((hop_mid + 0.5 + delta_h) * dur, nov_mid))
                    self._ult_onset_hop = hop_mid
                self._nov_prev2 = self._nov_prev1
                self._nov_prev1 = nov_cur
            self._hist.append(le)

            if self._hops < 2000:
                self._hf_base = le_hf if self._hops == 0 else (0.985 * self._hf_base + 0.015 * le_hf)
                self._ratio_base = 0.985 * self._ratio_base + 0.015 * hf_ratio
            else:
                hf_nov = le_hf - self._hf_base
                ratio_umbral = max(0.35, self._ratio_base * 3.1)
                if hf_nov > 1.85 and hf_ratio > ratio_umbral:
                    self._chime_streak += 1
                    if self._chime_streak >= 18:
                        if self._chime_streak == 18 and (ahora - self._ult_chime_ts) >= 2.5:
                            self._chime_burst_t0 = ahora
                        en_misma_rafaga = (ahora - self._chime_burst_t0) <= 1.2
                        if en_misma_rafaga and self._chime_streak in (18, 26, 34):
                            fuerza = min(
                                1.0,
                                0.52
                                + 0.025 * min(16, self._chime_streak - 17)
                                + min(0.18, max(0.0, hf_nov - 1.85) * 0.10),
                            )
                            nuevos_ch.append((ahora, round(fuerza, 3)))
                            if self._chime_streak >= 34:
                                self._ult_chime_ts = ahora
                else:
                    if self._chime_streak >= 18:
                        self._ult_chime_ts = ahora
                    self._chime_streak = 0
                    self._hf_base = 0.992 * self._hf_base + 0.008 * le_hf
                    self._ratio_base = 0.992 * self._ratio_base + 0.008 * min(hf_ratio, self._ratio_base * 2.2)

            self._hf_hist.append(le_hf)
            self._hops += 1
        if nuevos_ev or nuevos_ch:
            with self._lock:
                if nuevos_ev:
                    self.eventos.extend(nuevos_ev)
                if nuevos_ch:
                    self.chimes.extend(nuevos_ch)

    def ultimo_chime(self, ahora=None, ventana=4.0):
        t_ref = ahora if ahora is not None else time.perf_counter()
        with self._lock:
            rec = [f for t, f in self.chimes if (t_ref - t) <= ventana]
        return max(rec) if rec else 0.0

    @staticmethod
    def _buscar(T, W, sw, p_lo, p_hi, paso_rel, refinar=False):
        if sw <= 0.0:
            return (-1.0, p_lo, 0.0, 0.0)
        muestras = []
        mejor_idx = -1
        mejor = (-1.0, p_lo, 0.0, 0.0)
        P = p_lo
        while P <= p_hi:
            c = s = 0.0
            k = 6.283185307179586 / P
            for t, w in zip(T, W):
                a = k * t
                c += w * math.cos(a)
                s += w * math.sin(a)
            R = math.hypot(c, s) / sw
            cand = (R, P, c, s)
            if refinar:
                muestras.append(cand)
            if R > mejor[0]:
                mejor = cand
                mejor_idx = len(muestras) - 1
            P *= (1.0 + paso_rel)

        if refinar and 0 < mejor_idx < len(muestras) - 1:
            R_prev, P_prev, _, _ = muestras[mejor_idx - 1]
            R_best, P_best, _, _ = muestras[mejor_idx]
            R_next, P_next, _, _ = muestras[mejor_idx + 1]
            denom = R_prev - 2.0 * R_best + R_next
            if denom < -1e-12:
                delta = max(-0.5, min(0.5, 0.5 * (R_prev - R_next) / denom))
                P_ref = P_best + delta * 0.5 * (P_next - P_prev)
                if p_lo <= P_ref <= p_hi:
                    c = s = 0.0
                    k = 6.283185307179586 / P_ref
                    for t, w in zip(T, W):
                        a = k * t
                        c += w * math.cos(a)
                        s += w * math.sin(a)
                    R_ref = math.hypot(c, s) / sw
                    if R_ref >= mejor[0]:
                        mejor = (R_ref, P_ref, c, s)
        return mejor

    def estimar(self, p0, ancho=0.010, ventana=28.0, ahora=None, minimo=18):
        with self._lock:
            if not self.offsets or not self.tasa:
                return None
            offs = sorted(self.offsets)
            hits = sorted(self.hits)
            eventos_snap = list(self.eventos)
        ahora = ahora if ahora is not None else time.perf_counter()
        off = offs[len(offs) // 10]
        tau = max(2.6, min(7.5, 14.0 * max(0.08, p0)))
        vent_eff = min(ventana, max(6.5, tau * 2.0))
        ev = []
        vent_hit = min(0.20, 0.42 * p0)
        for ta, w in eventos_snap:
            t = off + ta
            if t < ahora - vent_eff:
                continue
            i = bisect.bisect_left(hits, t - vent_hit)
            if i < len(hits) and hits[i] <= t + 0.02:
                continue
            ev.append((t, w))
        if len(ev) < minimo:
            return None
        ws = sorted(w for _, w in ev)
        corte = ws[len(ws) // 2]
        ev = [(t, w) for t, w in ev if w >= corte]
        ev.sort(key=lambda x: -x[1])
        ev = ev[:160]
        T = [t for t, _ in ev]
        # Ponderación exponencial por recencia escalada a p0 para reaccionar rápido en 1x–4x
        W = [w * w * math.exp(-max(0.0, ahora - t) / tau) for t, w in ev]
        sw = sum(W)
        sw2 = sum(x * x for x in W)
        if sw <= 0.0 or sw2 <= 0.0:
            return None
        neff = sw * sw / sw2
        if neff < 10:
            return None
        R, P, c, s = self._buscar(T, W, sw, p0 * (1 - ancho), p0 * (1 + ancho), 0.0004 if ancho > 0.01 else 0.0005)
        R, P, c, s = self._buscar(T, W, sw, P * 0.9992, P * 1.0008, 0.00004, refinar=True)
        base = 1.0 / math.sqrt(neff)
        conf = max(0.0, (R - base) / (1.0 - base))
        fase = (math.atan2(s, c) / 6.283185307179586) * P
        return {"periodo": P, "fase": fase, "conf": conf, "n": len(ev), "t": ahora}

    def _bucle(self):
        configurar_prioridad_hilo(1)
        while True:
            cadencia = max(0.45, min(1.35, self.p0 * 3.5)) if self.ultimo else 0.55
            if self._parar.wait(cadencia):
                break
            try:
                es_inicial = self.ultimo is None
                minimo_est = 10 if (es_inicial and time.perf_counter() - self._t_iniciado >= 2.2) else 16
                ancho_est = 0.035 if es_inicial else 0.012
                est = self.estimar(self.p0, ancho=ancho_est, minimo=minimo_est)
                if est:
                    self.id_est += 1
                    est["id"] = self.id_est
                    self.ultimo = est
            except Exception:
                pass

    def probar(self, p0=0.5, segundos=12):
        self.p0 = p0
        err = self.iniciar()
        if err:
            return err
        try:
            time.sleep(segundos)
            est = self.estimar(p0, ancho=0.25, ventana=segundos + 2, minimo=12)
        finally:
            self.detener()
        dev_txt = f" [{self.dispositivo_nombre}]" if self.dispositivo_nombre else ""
        if not est:
            return (f"No se detectó un compás claro{dev_txt}. Pon un nivel de PPSSPP con sonido, sube el volumen, "
                    "asegúrate de que suene por los altavoces predeterminados y usa velocidad fija (no ilimitada).")
        bpm_eff = 60.0 / est["periodo"]
        return (f"WASAPI{dev_txt} · Compás detectado: {bpm_eff:.2f} BPM efectivos · confianza {est['conf']:.2f} "
                f"({'buena' if est['conf'] >= 0.28 else 'débil'}; con más de 0.28 ya sincroniza).")


# ============================================================ IA interna: visión de PPSSPP + aprendizaje continuo
class VisionSensor:
    """Captura ligera GDI (48x27) de PPSSPP + barra inferior QoL (240x56) para Fever y avisos (!) Madwig."""
    W = 48
    H = 27
    QOL_W = 240
    QOL_H = 56

    def __init__(self):
        self._lock = threading.Lock()
        self._parar = threading.Event()
        self._hilo = None
        self.activo = False
        self._prev = None
        self._hist = collections.deque(maxlen=28)
        self._base_mov = 0.0
        self._base_chroma = 0.0
        self._pico_chroma = 0.0
        self._base_banner = 0.06
        self._banner_streak = 0
        self._qol_prev_cx = -1
        self._qol_prev_cy = -1
        self._qol_prev_patch = None
        self._qol_streak = 0
        self._qol_frames = 0
        self._beat_fn = lambda: 0
        self.senial_ok = False
        self.mov = 0.0
        self.mov_canto = 0.0
        self.mov_resp = 0.0
        self.borde_chroma = 0.0
        self.pulso = 0.0
        self.fever_prob = 0.5
        self.banner_flash = 0.0
        self.ultimo_banner_t = 0.0
        self.qol_popup = 0.0
        self.ultimo_qol_t = 0.0
        self.frames = 0
        self._dib_buf = (ctypes.c_ubyte * (self.W * self.H * 4))() if WIN else None
        self._qol_dib_buf = (ctypes.c_ubyte * (self.QOL_W * self.QOL_H * 4))() if WIN else None
        if WIN:
            bmi = _BITMAPINFOHEADER()
            bmi.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
            bmi.biWidth = self.W
            bmi.biHeight = -self.H
            bmi.biPlanes = 1
            bmi.biBitCount = 32
            bmi.biCompression = 0
            self._bmi = bmi

            qbmi = _BITMAPINFOHEADER()
            qbmi.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
            qbmi.biWidth = self.QOL_W
            qbmi.biHeight = -self.QOL_H
            qbmi.biPlanes = 1
            qbmi.biBitCount = 32
            qbmi.biCompression = 0
            self._qol_bmi = qbmi
        else:
            self._bmi = None
            self._qol_bmi = None

    def limpiar_banner(self):
        with self._lock:
            self.banner_flash = 0.0
            self.ultimo_banner_t = 0.0
            self.qol_popup = 0.0
            self.ultimo_qol_t = 0.0
        self._banner_streak = 0
        self._qol_streak = 0
        self._qol_prev_cx = -1
        self._qol_prev_cy = -1
        self._qol_prev_patch = None

    def iniciar(self, beat_fn=None):
        if not WIN or self.activo:
            return
        self._beat_fn = beat_fn or (lambda: 0)
        self._parar.clear()
        self._prev = None
        self._hist.clear()
        self._base_mov = 0.0
        self._base_chroma = 0.0
        self._pico_chroma = 0.0
        self._base_banner = 0.06
        self._banner_streak = 0
        self._qol_prev_cx = -1
        self._qol_prev_cy = -1
        self._qol_prev_patch = None
        self._qol_streak = 0
        self._qol_frames = 0
        self.banner_flash = 0.0
        self.ultimo_banner_t = 0.0
        self.qol_popup = 0.0
        self.ultimo_qol_t = 0.0
        self.frames = 0
        self.senial_ok = False
        self.activo = True
        self._hilo = threading.Thread(target=self._bucle, daemon=True)
        self._hilo.start()

    def detener(self):
        self._parar.set()
        self.activo = False
        hilo = self._hilo
        if hilo is not None and hilo.is_alive() and threading.current_thread() is not hilo:
            try:
                hilo.join(timeout=0.5)
            except Exception:
                pass
        self._hilo = None
        self._prev = None
        self._hist.clear()
        self._qol_prev_patch = None
        self.limpiar_banner()

    def _capturar_ventana(self, hwnd, incluir_qol=False):
        rc = _RECT()
        if not user32.GetClientRect(hwnd, ctypes.byref(rc)):
            return (None, None) if incluir_qol else None
        cw, ch = rc.right - rc.left, rc.bottom - rc.top
        if cw < 120 or ch < 80:
            return (None, None) if incluir_qol else None
        hdc = user32.GetDC(hwnd)
        if not hdc:
            return (None, None) if incluir_qol else None
        mem_dc = hbmp = old = None
        q_dc = q_bmp = q_old = None
        buf_main = None
        buf_qol = None
        try:
            mem_dc = gdi32.CreateCompatibleDC(hdc)
            if not mem_dc:
                return (None, None) if incluir_qol else None
            hbmp = gdi32.CreateCompatibleBitmap(hdc, self.W, self.H)
            if not hbmp:
                return (None, None) if incluir_qol else None
            old = gdi32.SelectObject(mem_dc, hbmp)
            gdi32.SetStretchBltMode(mem_dc, 3)  # COLORONCOLOR
            if gdi32.StretchBlt(mem_dc, 0, 0, self.W, self.H, hdc, 0, 0, cw, ch, 0x00CC0020):
                rows = gdi32.GetDIBits(mem_dc, hbmp, 0, self.H, self._dib_buf, ctypes.byref(self._bmi), 0)
                if rows > 0:
                    buf_main = bytes(self._dib_buf)
            if incluir_qol and buf_main is not None:
                q_dc = gdi32.CreateCompatibleDC(hdc)
                if q_dc:
                    q_bmp = gdi32.CreateCompatibleBitmap(hdc, self.QOL_W, self.QOL_H)
                    if q_bmp:
                        q_old = gdi32.SelectObject(q_dc, q_bmp)
                        gdi32.SetStretchBltMode(q_dc, 3)
                        qx = int(cw * 0.02)
                        qy = int(ch * 0.74)
                        qw = max(96, int(cw * 0.96))
                        qh = max(28, int(ch * 0.26))
                        if gdi32.StretchBlt(q_dc, 0, 0, self.QOL_W, self.QOL_H, hdc, qx, qy, qw, qh, 0x00CC0020):
                            qrows = gdi32.GetDIBits(q_dc, q_bmp, 0, self.QOL_H, self._qol_dib_buf, ctypes.byref(self._qol_bmi), 0)
                            if qrows > 0:
                                buf_qol = bytes(self._qol_dib_buf)
            return (buf_main, buf_qol) if incluir_qol else buf_main
        finally:
            if mem_dc and old:
                gdi32.SelectObject(mem_dc, old)
            if hbmp:
                gdi32.DeleteObject(hbmp)
            if mem_dc:
                gdi32.DeleteDC(mem_dc)
            if q_dc and q_old:
                gdi32.SelectObject(q_dc, q_old)
            if q_bmp:
                gdi32.DeleteObject(q_bmp)
            if q_dc:
                gdi32.DeleteDC(q_dc)
            user32.ReleaseDC(hwnd, hdc)

    @staticmethod
    def _es_pixel_insignia_qol(r, g, b):
        return (
            g >= 170 and r >= 155 and b >= 95
            and (g - b) >= 14 and abs(r - g) <= 42 and g >= r - 12
        )

    def analizar_hud_qol(self, qol_buf, ahora):
        """Detecta la notificación de Habilidad de Clase QoL de Madwig en la barra negra inferior (círculo (!) + 2 líneas blancas)."""
        W, H = self.QOL_W, self.QOL_H
        if not qol_buf or len(qol_buf) < W * H * 4:
            return 0.0
        self._qol_frames += 1
        if self.frames < 45:
            return 0.0

        row_bytes = W * 4
        col_badge = [0] * W
        dark_bar_px = 0
        bar_total_px = 0
        y_scan_0, y_scan_1 = 8, H - 2
        for y in range(y_scan_0, y_scan_1):
            row_off = y * row_bytes
            in_bar = y >= 14
            for x in range(4, W - 4):
                i = row_off + x * 4
                b, g, r = qol_buf[i], qol_buf[i + 1], qol_buf[i + 2]
                lum = (r * 3 + g * 6 + b) // 10
                if in_bar:
                    bar_total_px += 1
                    if lum <= 42:
                        dark_bar_px += 1
                if self._es_pixel_insignia_qol(r, g, b):
                    col_badge[x] += 1

        dark_bar_ratio = dark_bar_px / max(1, bar_total_px)
        candidato = None
        if dark_bar_ratio >= 0.55:
            win = 16
            best_sum = 0
            best_x = -1
            for x0 in range(4, W - 70):
                s = sum(col_badge[x0:x0 + win])
                if s > best_sum:
                    best_sum = s
                    best_x = x0
            if best_sum >= 30:
                bx0, bx1 = best_x + win, best_x
                by0, by1 = H, 0
                badge_px = 0
                for x in range(best_x, min(W - 4, best_x + win)):
                    if col_badge[x] <= 0:
                        continue
                    for y in range(y_scan_0, y_scan_1):
                        i = y * row_bytes + x * 4
                        b, g, r = qol_buf[i], qol_buf[i + 1], qol_buf[i + 2]
                        if self._es_pixel_insignia_qol(r, g, b):
                            if x < bx0:
                                bx0 = x
                            if x > bx1:
                                bx1 = x
                            if y < by0:
                                by0 = y
                            if y > by1:
                                by1 = y
                            badge_px += 1
                bw = bx1 - bx0 + 1
                bh = by1 - by0 + 1
                if badge_px >= 32 and 3 <= bw <= 24 and 5 <= bh <= 28 and by0 >= 8:
                    # Comprobar el núcleo oscuro del signo '!' dentro del círculo amarillo-verdoso
                    excl_dark = 0
                    for y in range(max(by0 + 1, by0 + bh // 6), min(by1, by1 - bh // 7 + 1)):
                        row_off = y * row_bytes
                        for x in range(max(bx0 + 1, bx0 + bw // 4), min(bx1, bx1 - bw // 4 + 1)):
                            i = row_off + x * 4
                            b, g, r = qol_buf[i], qol_buf[i + 1], qol_buf[i + 2]
                            if (r * 3 + g * 6 + b) // 10 <= 95:
                                excl_dark += 1
                    sur_dk = sur_tot = 0
                    for y in list(range(max(6, by0 - 4), by0)) + list(range(by1 + 1, min(H - 1, by1 + 5))):
                        row_off = y * row_bytes
                        for x in range(max(4, bx0 - 4), min(W - 4, bx1 + 5)):
                            i = row_off + x * 4
                            b, g, r = qol_buf[i], qol_buf[i + 1], qol_buf[i + 2]
                            sur_tot += 1
                            if (r * 3 + g * 6 + b) // 10 <= 44:
                                sur_dk += 1
                    if excl_dark >= 3 and (sur_tot == 0 or (sur_dk / sur_tot) >= 0.55):
                        tx0 = min(W - 8, bx1 + 2)
                        tx1 = min(W - 4, bx1 + max(48, int(W * 0.54)))
                        ty0 = max(6, by0 - 5)
                        ty1 = min(H - 2, by1 + 5)
                        t_white = t_dark = t_edge = t_pix = 0
                        t_min_x, t_max_x = tx1, tx0
                        text_rows = 0
                        row_whites = []
                        for y in range(ty0, ty1 + 1):
                            row_off = y * row_bytes
                            prev_lum = None
                            rw_cnt = re_cnt = 0
                            for x in range(tx0, tx1):
                                i = row_off + x * 4
                                b, g, r = qol_buf[i], qol_buf[i + 1], qol_buf[i + 2]
                                lum = (r * 3 + g * 6 + b) // 10
                                t_pix += 1
                                if lum >= 155 and r >= 150 and g >= 150 and b >= 150 and abs(r - b) <= 48 and abs(r - g) <= 42:
                                    t_white += 1
                                    rw_cnt += 1
                                    if x < t_min_x:
                                        t_min_x = x
                                    if x > t_max_x:
                                        t_max_x = x
                                elif lum <= 44:
                                    t_dark += 1
                                if prev_lum is not None and abs(lum - prev_lum) >= 52 and (lum >= 140 or prev_lum >= 140):
                                    t_edge += 1
                                    re_cnt += 1
                                prev_lum = lum
                            row_whites.append(rw_cnt)
                            if rw_cnt >= 3 and re_cnt >= 2:
                                text_rows += 1
                        if t_pix > 0:
                            w_ratio = t_white / t_pix
                            d_ratio = t_dark / t_pix
                            e_ratio = t_edge / t_pix
                            span_x = max(0, t_max_x - t_min_x)
                            if 0.04 <= w_ratio <= 0.50 and d_ratio >= 0.40 and e_ratio >= 0.045 and text_rows >= 4 and span_x >= 18:
                                has_gap = any(
                                    row_whites[k] <= 2
                                    and max(row_whites[:k] or [0]) >= 5
                                    and max(row_whites[k + 1:] or [0]) >= 5
                                    for k in range(1, len(row_whites) - 1)
                                )
                                cx = (bx0 + bx1) // 2
                                cy = (by0 + by1) // 2
                                patch = []
                                for dy in range(-10, 12, 2):
                                    py = max(0, min(H - 1, cy + dy))
                                    row_off = py * row_bytes
                                    for dx in range(-8, 96, 3):
                                        px = max(0, min(W - 1, cx + dx))
                                        pi = row_off + px * 4
                                        patch.append((qol_buf[pi + 2] * 3 + qol_buf[pi + 1] * 6 + qol_buf[pi]) // 10)
                                candidato = (cx, cy, e_ratio, span_x, has_gap, patch)

        qol_now = 0.0
        if candidato is not None:
            cx, cy, e_ratio, span_x, has_gap, patch = candidato
            mismo_sitio = (
                self._qol_prev_cx < 0
                or (abs(cx - self._qol_prev_cx) <= 6 and abs(cy - self._qol_prev_cy) <= 5)
            )
            band_mov = 0.0
            if self._qol_prev_patch is not None and len(self._qol_prev_patch) == len(patch):
                band_mov = sum(abs(a - b) for a, b in zip(patch, self._qol_prev_patch)) / (255.0 * max(1, len(patch)))
            estable = self._qol_streak == 0 or band_mov <= 0.14
            self._qol_prev_patch = patch
            if mismo_sitio and estable:
                self._qol_streak += 1
                self._qol_prev_cx = cx
                self._qol_prev_cy = cy
                if self._qol_streak >= 8:
                    qol_now = min(
                        1.0,
                        0.80
                        + (0.08 if has_gap else 0.0)
                        + min(0.08, e_ratio)
                        + 0.02 * min(4, self._qol_streak - 8),
                    )
            else:
                self._qol_streak = 1
                self._qol_prev_cx = cx
                self._qol_prev_cy = cy
        else:
            self._qol_streak = max(0, self._qol_streak - 1)
            if self._qol_streak == 0:
                self._qol_prev_cx = -1
                self._qol_prev_cy = -1
                self._qol_prev_patch = None

        with self._lock:
            if qol_now > 0.0:
                self.qol_popup = max(self.qol_popup, qol_now)
                self.ultimo_qol_t = ahora
            elif (ahora - self.ultimo_qol_t) > 3.5:
                self.qol_popup = 0.0
        return qol_now

    def analizar_pixels(self, buf, ahora, beat_pos=0):
        n_pix = self.W * self.H
        if not buf or len(buf) < n_pix * 4:
            return None
        lum_min, lum_max = 255, 0
        c_sum = 0.0
        c_cnt = 0
        delta_sum = 0.0
        delta_cnt = 0
        ban_hits = 0
        ban_cnt = 0
        mid_hits = 0
        mid_cnt = 0
        prev = self._prev
        W, H = self.W, self.H
        row_bytes = W * 4
        for y in range(0, H, 2):
            row_off = y * row_bytes
            es_borde = (y < 4 or y >= H - 4)
            es_centro_y = (6 <= y < H - 5)
            es_banner_y = (3 <= y < 12)
            es_mid_y = (14 <= y < 22)
            for x in range(0, W, 2):
                i = row_off + x * 4
                b, g, r = buf[i], buf[i + 1], buf[i + 2]
                lum = (r * 3 + g * 6 + b) // 10
                if lum < lum_min:
                    lum_min = lum
                if lum > lum_max:
                    lum_max = lum
                if es_borde or x < 4 or x >= W - 4:
                    mx = r if r >= g and r >= b else (g if g >= b else b)
                    mn = r if r <= g and r <= b else (g if g <= b else b)
                    c_sum += (mx - mn) / 255.0
                    c_cnt += 1
                if es_banner_y and (10 <= x < W - 10):
                    ban_cnt += 1
                    if lum >= 190 and r >= b - 8:
                        ban_hits += 1
                elif es_mid_y and (10 <= x < W - 10):
                    mid_cnt += 1
                    if lum >= 190 and r >= b - 8:
                        mid_hits += 1
                if prev is not None and es_centro_y and (5 <= x < W - 5):
                    delta_sum += (abs(r - prev[i + 2]) + abs(g - prev[i + 1]) + abs(b - prev[i])) / 765.0
                    delta_cnt += 1
        self._prev = buf
        rango = lum_max - lum_min
        if rango < 14:
            with self._lock:
                self.senial_ok = False
            return False
        chroma = c_sum / max(1, c_cnt)
        mov = min(1.0, (delta_sum / max(1, delta_cnt)) * 4.5) if delta_cnt else 0.0
        banner_ratio = ban_hits / max(1, ban_cnt)
        mid_ratio = mid_hits / max(1, mid_cnt)
        contraste_banner = banner_ratio - mid_ratio
        if self.frames < 48:
            self._base_banner = 0.92 * self._base_banner + 0.08 * max(0.04, banner_ratio)
            banner_flash_now = 0.0
        else:
            salto_ban = banner_ratio - max(self._base_banner, mid_ratio)
            if banner_ratio >= max(0.32, self._base_banner + 0.24) and contraste_banner >= 0.22:
                self._banner_streak += 1
                banner_flash_now = min(1.0, max(0.0, salto_ban * 2.6)) if self._banner_streak >= 8 else 0.0
            else:
                self._banner_streak = 0
                self._base_banner = 0.988 * self._base_banner + 0.012 * max(0.03, banner_ratio)
                banner_flash_now = 0.0
        self._hist.append((ahora, mov, chroma, 1 if beat_pos >= 4 else 0))
        self.frames += 1

        hist_l = list(self._hist)
        m_avg = sum(x[1] for x in hist_l) / len(hist_l)
        c_avg = sum(x[2] for x in hist_l) / len(hist_l)
        if len(hist_l) >= 4:
            diffs = [abs(hist_l[k][2] - hist_l[k - 1][2]) + abs(hist_l[k][1] - hist_l[k - 1][1]) * 0.5
                     for k in range(1, len(hist_l))]
            pulso = min(1.0, (sum(diffs) / len(diffs)) * 8.0)
        else:
            pulso = 0.5

        canto = [x[1] for x in hist_l if x[3] == 0]
        resp = [x[1] for x in hist_l if x[3] == 1]
        m_canto = sum(canto) / len(canto) if canto else m_avg
        m_resp = sum(resp) / len(resp) if resp else m_avg

        # Ancla de referencia Fever: arranque suavizado (sin picos por menús/flashes) y adaptación equilibrada
        if self.frames <= 35:
            alpha_ini = 0.22 if self.frames <= 8 else 0.12
            if self.frames <= 1:
                self._base_mov = m_avg
                self._base_chroma = c_avg
            else:
                self._base_mov = (1.0 - alpha_ini) * self._base_mov + alpha_ini * m_avg
                self._base_chroma = (1.0 - alpha_ini) * self._base_chroma + alpha_ini * c_avg
            self._pico_chroma = self._base_chroma
        else:
            self._pico_chroma = max(self._pico_chroma * 0.996, c_avg)
            est_score = (
                0.48 * min(1.0, c_avg / max(0.05, self._base_chroma))
                + 0.28 * min(1.0, m_avg / max(0.015, self._base_mov))
                + 0.24 * pulso
            )
            if est_score >= 0.54 or c_avg >= self._base_chroma:
                self._base_mov = 0.980 * self._base_mov + 0.020 * max(m_avg, 0.015)
                self._base_chroma = 0.980 * self._base_chroma + 0.020 * max(c_avg, 0.05)
            else:
                self._base_mov = 0.990 * self._base_mov + 0.010 * max(m_avg, 0.015)
                self._base_chroma = max(self._pico_chroma * 0.58, 0.992 * self._base_chroma + 0.008 * max(c_avg, 0.05))

        mov_ref = max(0.015, self._base_mov)
        chr_ref = max(0.05, self._base_chroma)
        score = (0.48 * min(1.0, chroma / chr_ref)
                 + 0.28 * min(1.0, m_avg / mov_ref)
                 + 0.24 * pulso)
        with self._lock:
            self.senial_ok = len(hist_l) >= 5
            self.mov = m_avg
            self.mov_canto = m_canto
            self.mov_resp = m_resp
            self.borde_chroma = chroma
            self.pulso = pulso
            self.fever_prob = max(0.0, min(1.0, score))
            if banner_flash_now > 0.0:
                self.banner_flash = banner_flash_now
                self.ultimo_banner_t = ahora
            elif (ahora - self.ultimo_banner_t) > 3.5:
                self.banner_flash = 0.0
        return True

    def _bucle(self):
        configurar_prioridad_hilo(-1)
        while not self._parar.wait(0.11):
            try:
                hwnd, _, minz = buscar_ppsspp_info()
                if not hwnd or minz:
                    with self._lock:
                        self.senial_ok = False
                    continue
                buf, qol_buf = self._capturar_ventana(hwnd, incluir_qol=True)
                ahora = time.perf_counter()
                ok_pix = bool(self.analizar_pixels(buf, ahora, self._beat_fn())) if buf else False
                if qol_buf and ok_pix and self.frames >= 45:
                    self.analizar_hud_qol(qol_buf, ahora)
                elif not ok_pix:
                    self._qol_streak = 0
                    self._qol_prev_cx = -1
                    self._qol_prev_cy = -1
                    self._qol_prev_patch = None
                    with self._lock:
                        self.qol_popup = 0.0
            except Exception:
                pass

    def resumen(self):
        with self._lock:
            return {
                "senial_ok": self.senial_ok,
                "mov": self.mov,
                "mov_canto": self.mov_canto,
                "mov_resp": self.mov_resp,
                "chroma": self.borde_chroma,
                "pulso": self.pulso,
                "fever_prob": self.fever_prob,
                "banner_flash": self.banner_flash,
                "ultimo_banner_t": self.ultimo_banner_t,
                "qol_popup": self.qol_popup,
                "ultimo_qol_t": self.ultimo_qol_t,
                "frames": self.frames,
            }


class DetectorHabilidad:
    """Fusiona la notificación en pantalla del mod QoL de Madwig (DxD) y timbre WASAPI con umbral de confianza y ventana mínima."""

    def __init__(self, cooldown_s=25.0, min_cmds=12, min_elapsed_s=28.0, umbral_confianza=0.78):
        self.cooldown_s = float(cooldown_s)
        self.min_cmds = int(min_cmds)
        self.min_elapsed_s = float(min_elapsed_s)
        self.umbral_confianza = float(umbral_confianza)
        self.ultimo_evento_t = -999.0
        self.ultimo_evento_cmd = 0

    def reiniciar(self):
        self.ultimo_evento_t = -999.0
        self.ultimo_evento_cmd = 0

    def evaluar_puntuaciones(
        self, audio_score, vis_score, audio_activo, vision_activa, ahora, cmd_num,
        qol_score=0.0, segs_desde_inicio=None, velocidad=1.0, progreso_real=True
    ):
        vel = sanear_velocidad(velocidad, 1.0)
        cooldown_eff = max(6.0, self.cooldown_s / vel)
        elapsed_eff = max(6.0, self.min_elapsed_s / vel)
        cmds_ventana = cmd_num - self.ultimo_evento_cmd
        if (
            cmd_num < self.min_cmds
            or cmds_ventana < self.min_cmds
            or (ahora - self.ultimo_evento_t) < cooldown_eff
        ):
            return False, "ninguna", 0.0
        if segs_desde_inicio is not None and float(segs_desde_inicio) < elapsed_eff:
            return False, "ninguna", 0.0
        if not progreso_real:
            return False, "ninguna", 0.0
        a = max(0.0, min(1.0, float(audio_score))) if audio_activo else 0.0
        v = max(0.0, min(1.0, float(vis_score))) if vision_activa else 0.0
        q = max(0.0, min(1.0, float(qol_score))) if vision_activa else 0.0
        vis_eff = max(v, q)

        if audio_activo and vision_activa:
            if q >= 0.72 and a >= 0.48:
                conf = min(1.0, round(0.55 * q + 0.45 * a + 0.12, 2))
                if conf >= self.umbral_confianza:
                    self.ultimo_evento_t = ahora
                    self.ultimo_evento_cmd = cmd_num
                    return True, "Madwig QoL + audio", conf
                return False, "ninguna", conf
            if q >= 0.86:
                conf = round(q, 2)
                if conf >= self.umbral_confianza:
                    self.ultimo_evento_t = ahora
                    self.ultimo_evento_cmd = cmd_num
                    return True, "Madwig QoL (pantalla)", conf
                return False, "ninguna", conf
            if (a >= 0.74 and v >= 0.68) or (a >= 0.94 and v >= 0.45):
                conf = min(1.0, round(0.55 * a + 0.45 * v + 0.08, 2))
                if conf >= self.umbral_confianza:
                    self.ultimo_evento_t = ahora
                    self.ultimo_evento_cmd = cmd_num
                    return True, "audio + pantalla", conf
                return False, "ninguna", conf
            return False, "ninguna", round(max(q * 0.85, min(a, vis_eff)), 2)
        if audio_activo and not vision_activa and a >= 0.92:
            conf = round(a, 2)
            if conf >= self.umbral_confianza:
                self.ultimo_evento_t = ahora
                self.ultimo_evento_cmd = cmd_num
                return True, "audio WASAPI", conf
            return False, "ninguna", conf
        if not audio_activo and vision_activa and (q >= 0.84 or v >= 0.92):
            conf = round(vis_eff, 2)
            if conf >= self.umbral_confianza:
                self.ultimo_evento_t = ahora
                self.ultimo_evento_cmd = cmd_num
                return True, "Madwig QoL (pantalla)" if q >= 0.84 else "pantalla GDI", conf
            return False, "ninguna", conf
        return False, "ninguna", round(max(a, vis_eff), 2)

    def evaluar(self, audio, snap_vision, ahora, cmd_num, segs_desde_inicio=None, velocidad=1.0, progreso_real=True):
        audio_activo = audio is not None and getattr(audio, "activo", False)
        vision_activa = bool(snap_vision and snap_vision.get("senial_ok"))
        a_score = audio.ultimo_chime(ahora, ventana=3.0) if audio_activo else 0.0
        v_score = 0.0
        q_score = 0.0
        if vision_activa:
            if (ahora - float(snap_vision.get("ultimo_banner_t", 0.0))) <= 3.0:
                v_score = float(snap_vision.get("banner_flash", 0.0))
            if (ahora - float(snap_vision.get("ultimo_qol_t", 0.0))) <= 3.0:
                q_score = float(snap_vision.get("qol_popup", 0.0))
        return self.evaluar_puntuaciones(
            a_score, v_score, audio_activo, vision_activa, ahora, cmd_num,
            qol_score=q_score, segs_desde_inicio=segs_desde_inicio,
            velocidad=velocidad, progreso_real=progreso_real,
        )


def _rgb_a_hsv(r, g, b):
    rf, gf, bf = r / 255.0, g / 255.0, b / 255.0
    mx = max(rf, gf, bf)
    mn = min(rf, gf, bf)
    df = mx - mn
    if df <= 1e-6:
        h = 0.0
    elif mx == rf:
        h = (60.0 * ((gf - bf) / df) + 360.0) % 360.0
    elif mx == gf:
        h = (60.0 * ((bf - rf) / df) + 120.0) % 360.0
    else:
        h = (60.0 * ((rf - gf) / df) + 240.0) % 360.0
    s = 0.0 if mx <= 1e-6 else df / mx
    return h, s, mx


def _extraer_firma_region_bgra(buf, w, h):
    if not buf or w < 4 or h < 4 or len(buf) < w * h * 4:
        return None
    bins = [0.0] * 6  # [rojo, ambar, verde, cian_azul, violeta, neutro]
    sat_sum = 0.0
    lum_sum = 0.0
    lum_min = 1.0
    lum_max = 0.0
    crest_sat = 0.0
    low_sat = 0.0
    crest_n = 0
    low_n = 0
    cnt = 0
    row_bytes = w * 4
    half_h = h // 2
    for y in range(0, h, 2):
        row_off = y * row_bytes
        es_sup = y < half_h
        for x in range(0, w, 2):
            i = row_off + x * 4
            b, g, r = buf[i], buf[i + 1], buf[i + 2]
            hue, sat, val = _rgb_a_hsv(r, g, b)
            lum = (0.3 * r + 0.6 * g + 0.1 * b) / 255.0
            lum_sum += lum
            sat_sum += sat
            if lum < lum_min:
                lum_min = lum
            if lum > lum_max:
                lum_max = lum
            if es_sup:
                crest_sat += sat
                crest_n += 1
            else:
                low_sat += sat
                low_n += 1
            if sat < 0.18 or val < 0.10:
                bins[5] += 1.0
            elif hue < 22.0 or hue >= 332.0:
                bins[0] += 1.0
            elif hue < 68.0:
                bins[1] += 1.0
            elif hue < 162.0:
                bins[2] += 1.0
            elif hue < 248.0:
                bins[3] += 1.0
            else:
                bins[4] += 1.0
            cnt += 1
    if cnt <= 0:
        return None
    lum_avg = lum_sum / cnt
    sat_avg = sat_sum / cnt
    if lum_avg < 0.055 or lum_avg > 0.94 or (sat_avg < 0.08 and (lum_max - lum_min) < 0.08):
        return None
    sup_m = crest_sat / max(1, crest_n)
    inf_m = low_sat / max(1, low_n)
    crest_ratio = sup_m / max(1e-4, sup_m + inf_m) if (sup_m + inf_m) > 0.02 else 0.5
    return {
        "bins": [round(x / cnt, 4) for x in bins],
        "sat": round(sat_avg, 4),
        "lum": round(lum_avg, 4),
        "crest_ratio": round(crest_ratio, 4),
    }


def extraer_firma_pixel_unidad(emblema_buf, w_emb=32, h_emb=24, unidad_buf=None, w_uni=32, h_uni=24):
    """Extrae una firma cromática y estructural de la unidad Patapon desde recortes BGRA."""
    f_emb = _extraer_firma_region_bgra(emblema_buf, w_emb, h_emb)
    f_uni = _extraer_firma_region_bgra(unidad_buf, w_uni, h_uni) if unidad_buf else None
    if f_emb is None and f_uni is None:
        return None
    if f_emb is not None and f_uni is not None:
        w1, w2 = 0.65, 0.35
        bins = [round(w1 * a + w2 * b, 4) for a, b in zip(f_emb["bins"], f_uni["bins"])]
        s = sum(bins) or 1.0
        return {
            "bins": [round(x / s, 4) for x in bins],
            "sat": round(w1 * f_emb["sat"] + w2 * f_uni["sat"], 4),
            "lum": round(w1 * f_emb["lum"] + w2 * f_uni["lum"], 4),
            "crest_ratio": round(w1 * f_emb["crest_ratio"] + w2 * f_uni["crest_ratio"], 4),
        }
    return f_emb if f_emb is not None else f_uni


def comparar_firmas_pixel(f1, f2, solo_croma=False):
    """Calcula la similitud [0..1] entre dos firmas visuales de unidad."""
    a = sanear_firma_pixel(f1)
    b = sanear_firma_pixel(f2)
    if a is None or b is None:
        return 0.0
    ba, bb = a["bins"], b["bins"]
    ca, cb = ba[:5], bb[:5]
    sca = sum(ca) or 1.0
    scb = sum(cb) or 1.0
    ca_n = [x / sca for x in ca]
    cb_n = [y / scb for y in cb]
    dot_c = sum(x * y for x, y in zip(ca_n, cb_n))
    na_c = math.sqrt(sum(x * x for x in ca_n))
    nb_c = math.sqrt(sum(y * y for y in cb_n))
    cos_c = dot_c / max(1e-6, na_c * nb_c)
    l1_c = 1.0 - 0.5 * sum(abs(x - y) for x, y in zip(ca_n, cb_n))
    crest_sim = 1.0 - min(1.0, abs(a["crest_ratio"] - b["crest_ratio"]) * 1.5)
    if solo_croma:
        sim = 0.58 * cos_c + 0.34 * l1_c + 0.08 * crest_sim
        return max(0.0, min(1.0, round(sim, 4)))

    dot = sum(x * y for x, y in zip(ba, bb))
    na = math.sqrt(sum(x * x for x in ba))
    nb = math.sqrt(sum(y * y for y in bb))
    cos = dot / max(1e-6, na * nb)
    l1_sim = 1.0 - 0.5 * sum(abs(x - y) for x, y in zip(ba, bb))
    sat_sim = 1.0 - min(1.0, abs(a["sat"] - b["sat"]) * 1.4)
    sim = 0.42 * cos + 0.28 * l1_sim + 0.14 * cos_c + 0.08 * sat_sim + 0.08 * crest_sim
    return max(0.0, min(1.0, round(sim, 4)))


def analizar_pixels_unidad(emblema_buf, w_emb=32, h_emb=24, unidad_buf=None, w_uni=32, h_uni=24, perfiles=None):
    """Identifica la clase Patapon a partir de firmas personalizadas o heurísticas de color HUD."""
    firma = extraer_firma_pixel_unidad(emblema_buf, w_emb, h_emb, unidad_buf, w_uni, h_uni)
    if firma is None:
        return None
    if max(firma["bins"][:5]) < 0.20 and firma["sat"] < 0.18:
        return None

    # 1. Prioridad: firmas visuales guardadas explícitamente en los perfiles del usuario
    if isinstance(perfiles, dict):
        puntuados_p = []
        for nom, datos in perfiles.items():
            f_guard = sanear_firma_pixel(datos.get("firma_pixel") if isinstance(datos, dict) else None)
            if f_guard is None:
                continue
            sim = comparar_firmas_pixel(firma, f_guard, solo_croma=False)
            puntuados_p.append((sim, nom, resolver_unidad_perfil(nom, datos)))
        puntuados_p.sort(reverse=True)
        if puntuados_p:
            top_sim, top_nom, top_u = puntuados_p[0]
            seg_sim = puntuados_p[1][0] if len(puntuados_p) > 1 else 0.0
            if top_sim >= 0.80 and (len(puntuados_p) == 1 or (top_sim - seg_sim) >= 0.05):
                return {
                    "unidad": top_u or top_nom,
                    "perfil_sugerido": top_nom,
                    "conf": round(min(0.95, 0.55 + (top_sim - 0.72) * 1.6), 3),
                    "sim": top_sim,
                    "firma": firma,
                    "fuente": "pantalla (firma)",
                }

    # 2. Heurística cromática por clase estándar de Patapon 3 (invariante al fondo neutro)
    scores = []
    for u_clave, f_ref in _FIRMAS_CLASE_DEFECTO.items():
        scores.append((comparar_firmas_pixel(firma, f_ref, solo_croma=True), u_clave))
    scores.sort(reverse=True)
    if not scores:
        return None
    best_sim, best_u = scores[0]
    seg_sim = scores[1][0] if len(scores) > 1 else 0.0
    margen = best_sim - seg_sim
    if best_sim >= 0.80 and margen >= 0.08:
        conf = min(0.88, 0.42 + (best_sim - 0.76) * 1.5 + margen * 0.9)
        return {
            "unidad": best_u,
            "perfil_sugerido": None,
            "conf": round(conf, 3),
            "sim": best_sim,
            "firma": firma,
            "fuente": "pantalla",
        }
    return None


def capturar_hud_unidad(hwnd):
    """Captura el emblema superior izquierdo y la zona de unidad activa desde PPSSPP."""
    if not WIN or not hwnd:
        return None, 0, 0, None, 0, 0
    rc = _RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(rc)):
        return None, 0, 0, None, 0, 0
    cw, ch = rc.right - rc.left, rc.bottom - rc.top
    if cw < 160 or ch < 100:
        return None, 0, 0, None, 0, 0
    hdc = user32.GetDC(hwnd)
    if not hdc:
        return None, 0, 0, None, 0, 0

    w_dst, h_dst = 32, 24
    bmi = _BITMAPINFOHEADER()
    bmi.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
    bmi.biWidth = w_dst
    bmi.biHeight = -h_dst
    bmi.biPlanes = 1
    bmi.biBitCount = 32
    bmi.biCompression = 0

    def _recortar(rx, ry, rw, rh):
        mdc = hbmp = old = None
        try:
            mdc = gdi32.CreateCompatibleDC(hdc)
            if not mdc:
                return None
            hbmp = gdi32.CreateCompatibleBitmap(hdc, w_dst, h_dst)
            if not hbmp:
                return None
            old = gdi32.SelectObject(mdc, hbmp)
            gdi32.SetStretchBltMode(mdc, 3)
            if not gdi32.StretchBlt(mdc, 0, 0, w_dst, h_dst, hdc, rx, ry, rw, rh, 0x00CC0020):
                return None
            dib = (ctypes.c_ubyte * (w_dst * h_dst * 4))()
            rows = gdi32.GetDIBits(mdc, hbmp, 0, h_dst, dib, ctypes.byref(bmi), 0)
            return bytes(dib) if rows > 0 else None
        finally:
            if mdc and old:
                gdi32.SelectObject(mdc, old)
            if hbmp:
                gdi32.DeleteObject(hbmp)
            if mdc:
                gdi32.DeleteDC(mdc)

    try:
        emb = _recortar(int(cw * 0.01), int(ch * 0.02), max(24, int(cw * 0.16)), max(20, int(ch * 0.22)))
        uni = _recortar(int(cw * 0.15), int(ch * 0.28), max(48, int(cw * 0.31)), max(36, int(ch * 0.48)))
        return emb, w_dst, h_dst, uni, w_dst, h_dst
    finally:
        user32.ReleaseDC(hwnd, hdc)


_MEM_CONTEXTO_TOKENS = (
    b"uberhero", b"hero", b"class", b"skill", b"setskill", b"set_skill",
    b"cs_", b"armory", b"barracks", b"hideout", b"party", b"unit",
    b"equip", b"clase", b"habilidad", b"lv.", b"lv ", b"fever", b".gmo", b".gim",
)


def analizar_buffer_memoria_unidad(buf, baseline=None, unidades=None):
    """Escanea un bloque de RAM de PPSSPP buscando la unidad activa con filtrado anti-tablas."""
    if not buf or len(buf) < 16:
        return None
    catalogo = unidades or UNIDADES_PATAPON
    try:
        data = bytes(buf).lower()
    except Exception:
        return None
    n_len = len(data)

    # Mapeo único keyword -> clase canónica (ASCII y UTF-16LE)
    kw_list = []
    for canon, meta in catalogo.items():
        vistos = set()
        for kw in (canon,) + tuple(meta.get("claves", ())):
            if len(kw) >= 5 and kw not in vistos:
                vistos.add(kw)
                asc = kw.encode("ascii")
                kw_list.append((asc, canon, False))
                if kw == canon:
                    kw_list.append((asc.decode("ascii").encode("utf-16-le"), canon, True))

    conteos = {k: 0 for k in catalogo}
    scores = {k: 0.0 for k in catalogo}
    ctx_hits = {k: 0 for k in catalogo}
    all_raw_hits = []

    for pat, canon, es_u16 in kw_list:
        start = 0
        hits_pat = 0
        while hits_pat < 64:
            idx = data.find(pat, start)
            if idx < 0:
                break
            all_raw_hits.append((idx, canon, pat, es_u16))
            start = idx + len(pat)
            hits_pat += 1

    if not all_raw_hits:
        return None

    otros_pares = [
        (k, k.encode("ascii"), k.encode("utf-16-le"))
        for k in catalogo
    ]

    for idx, canon, pat, es_u16 in all_raw_hits:
        margen_v = 144 if es_u16 else 72
        v_ini = max(0, idx - margen_v)
        v_fin = min(n_len, idx + len(pat) + margen_v)
        vecindad = data[v_ini:v_fin]
        # Filtrar tablas estáticas donde coexisten varias clases distintas juntas
        otras = 0
        for other_canon, other_asc, other_u16 in otros_pares:
            if other_canon == canon:
                continue
            if other_asc in vecindad or other_u16 in vecindad:
                otras += 1
                break
        if otras >= 1:
            continue

        conteos[canon] += 1
        margen_c = 160 if es_u16 else 96
        c_ini = max(0, idx - margen_c)
        c_fin = min(n_len, idx + len(pat) + margen_c)
        ctx_win = data[c_ini:c_fin]
        ctx_eval = ctx_win.replace(b"\x00", b"") if es_u16 else ctx_win
        n_ctx = sum(1 for tok in _MEM_CONTEXTO_TOKENS if tok in ctx_eval)
        if n_ctx > 0:
            ctx_hits[canon] += 1
            scores[canon] += 2.2 + min(1.5, 0.5 * (n_ctx - 1))
        else:
            scores[canon] += 0.65 if conteos[canon] <= 4 else 0.25

    if isinstance(baseline, dict):
        for canon in catalogo:
            delta = conteos[canon] - int(baseline.get(canon, 0))
            if delta > 0:
                scores[canon] += min(4.5, delta * 1.45)

    orden = sorted(scores.items(), key=lambda x: (x[1], ctx_hits[x[0]], conteos[x[0]]), reverse=True)
    if not orden:
        return None
    best_u, best_s = orden[0]
    seg_s = orden[1][1] if len(orden) > 1 else 0.0
    if best_s < 2.2 or best_s < (seg_s * 1.35 + 0.55):
        return None
    margen_rel = (best_s - seg_s) / max(1.0, best_s)
    conf = min(0.96, 0.44 + min(0.32, best_s * 0.06) + 0.22 * margen_rel)
    return {
        "unidad": best_u,
        "conf": round(conf, 3),
        "score": round(best_s, 2),
        "conteos": conteos,
        "fuente": "memoria",
    }


class MonitorMemoriaPPSSPP:
    """Lee regiones de RAM comprometida de PPSSPP (ReadProcessMemory) sin bloquear el ritmo."""

    PROCESS_VM_READ = 0x0010
    PROCESS_QUERY_INFORMATION = 0x0400
    MEM_COMMIT = 0x1000
    PAGE_READWRITE = 0x04
    PAGE_EXECUTE_READWRITE = 0x40

    def __init__(self, max_bytes_por_escaneo=48 * 1024 * 1024):
        self.max_bytes_por_escaneo = int(max_bytes_por_escaneo)
        self._pid_actual = 0
        self._regiones = []
        self._baseline = {}
        self._ult_regiones_t = 0.0

    def reiniciar_baseline(self):
        self._baseline = {}
        self._regiones = []

    def _obtener_pid(self, hwnd):
        if not WIN or not hwnd:
            return 0
        pid = ctypes.c_uint32(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value or 0)

    def _listar_regiones_psp(self, hproc):
        mbi = _MEMORY_BASIC_INFORMATION()
        mbi_size = ctypes.sizeof(mbi)
        addr = 0x10000
        limite = 0x7FFFFFFF0000 if ctypes.sizeof(ctypes.c_void_p) == 8 else 0x7FFF0000
        candidatas = []
        while addr < limite:
            res = kernel32.VirtualQueryEx(hproc, ctypes.c_void_p(addr), ctypes.byref(mbi), mbi_size)
            if not res:
                break
            base = int(mbi.BaseAddress or 0)
            size = int(mbi.RegionSize or 0)
            if size <= 0:
                break
            es_commit = (mbi.State == self.MEM_COMMIT)
            es_rw = (mbi.Protect in (self.PAGE_READWRITE, self.PAGE_EXECUTE_READWRITE))
            # Bloques principales de RAM de usuario de PSP (8 MB .. 128 MB)
            if es_commit and es_rw and (8 * 1024 * 1024) <= size <= (128 * 1024 * 1024):
                candidatas.append((base, size))
            nxt = base + size
            if nxt <= addr:
                break
            addr = nxt
        return candidatas

    def escanear(self, hwnd):
        if not WIN or not hwnd:
            return None
        pid = self._obtener_pid(hwnd)
        if not pid:
            return None
        if pid != self._pid_actual:
            self._pid_actual = pid
            self._regiones = []
            self._baseline = {}
            self._ult_regiones_t = 0.0

        hproc = kernel32.OpenProcess(self.PROCESS_VM_READ | self.PROCESS_QUERY_INFORMATION, False, pid)
        if not hproc:
            return None
        try:
            ahora = time.monotonic()
            if not self._regiones or (ahora - self._ult_regiones_t) > 15.0:
                self._regiones = self._listar_regiones_psp(hproc)
                self._ult_regiones_t = ahora
            if not self._regiones:
                return None

            chunk_sz = 2 * 1024 * 1024
            buf_c = (ctypes.c_ubyte * chunk_sz)()
            leidos_c = ctypes.c_size_t(0)
            total_leido = 0
            conteos_tot = {k: 0 for k in UNIDADES_PATAPON}
            mejor_res = None

            for base, size in self._regiones:
                offset = 0
                while offset < size and total_leido < self.max_bytes_por_escaneo:
                    to_read = min(chunk_sz, size - offset, self.max_bytes_por_escaneo - total_leido)
                    ok = kernel32.ReadProcessMemory(
                        hproc,
                        ctypes.c_void_p(base + offset),
                        buf_c,
                        to_read,
                        ctypes.byref(leidos_c),
                    )
                    n_got = int(leidos_c.value)
                    if ok and n_got > 0:
                        total_leido += n_got
                        parcial = analizar_buffer_memoria_unidad(
                            memoryview(buf_c)[:n_got],
                            baseline=self._baseline,
                        )
                        if parcial:
                            for k, v in parcial["conteos"].items():
                                conteos_tot[k] += v
                            if mejor_res is None or (parcial["score"], parcial["conf"]) > (mejor_res["score"], mejor_res["conf"]):
                                mejor_res = parcial
                    offset += to_read

            if not self._baseline and any(conteos_tot.values()):
                self._baseline = dict(conteos_tot)
            elif mejor_res is None and any(conteos_tot.values()):
                for k, v in conteos_tot.items():
                    self._baseline[k] = min(self._baseline.get(k, v), v)
            return mejor_res
        except Exception:
            return None
        finally:
            try:
                kernel32.CloseHandle(hproc)
            except Exception:
                pass


class AutoDetectorPerfil:
    """Coordina lectura de memoria PPSSPP y píxeles HUD para cambiar el perfil sin falsos positivos."""

    def __init__(self, al_cambiar=None, log_fn=None):
        self.al_cambiar = al_cambiar
        self.log_fn = log_fn
        self.monitor_mem = MonitorMemoriaPPSSPP()
        self.habilitado = True
        self._lock = threading.Lock()
        self._parar = threading.Event()
        self._hilo = None
        self._candidato = None
        self._racha = 0
        self._ultimo_cambio_t = -999.0
        self._silenciar_hasta = -999.0
        self.ultima_unidad = ""
        self.ultima_fuente = ""
        self.ultima_conf = 0.0
        self._get_perfiles_fn = None
        self._get_activo_fn = None
        self._get_activo_farm_fn = None
        self._get_vel_fn = None

    def marcar_manual(self, segundos=12.0, ahora=None):
        t = time.monotonic() if ahora is None else float(ahora)
        with self._lock:
            self._silenciar_hasta = max(self._silenciar_hasta, t + float(segundos))
            self._candidato = None
            self._racha = 0

    def reiniciar_estado(self):
        with self._lock:
            self._candidato = None
            self._racha = 0
            self.ultima_unidad = ""
            self.ultima_fuente = ""
            self.ultima_conf = 0.0
        self.monitor_mem.reiniciar_baseline()

    def evaluar_muestra(self, mem_res, pix_res, perfiles, perfil_activo=None, ahora=None):
        """Fusiona detección de memoria y pantalla con histéresis para decidir cambio de perfil."""
        t = time.monotonic() if ahora is None else float(ahora)
        with self._lock:
            if not self.habilitado:
                return None

            candidata_u = None
            perfil_obj = None
            conf = 0.0
            fuente = ""
            req_racha = 2

            if mem_res and pix_res:
                u_mem = inferir_unidad_de_nombre(mem_res.get("unidad", ""))
                u_pix = inferir_unidad_de_nombre(pix_res.get("unidad", ""))
                if u_mem and u_pix and u_mem == u_pix:
                    candidata_u = u_mem
                    conf = min(0.99, round(mem_res["conf"] * 0.62 + pix_res["conf"] * 0.48, 3))
                    fuente = "memoria + pantalla"
                    perfil_obj = pix_res.get("perfil_sugerido")
                    req_racha = 2
                elif mem_res.get("conf", 0.0) >= 0.68 and mem_res.get("conf", 0.0) >= pix_res.get("conf", 0.0) + 0.14:
                    candidata_u = u_mem
                    conf = float(mem_res["conf"])
                    fuente = mem_res.get("fuente", "memoria")
                    req_racha = 2
                elif pix_res.get("perfil_sugerido") and pix_res.get("conf", 0.0) >= 0.70 and mem_res.get("conf", 0.0) < 0.72:
                    candidata_u = u_pix or pix_res.get("unidad")
                    conf = float(pix_res["conf"])
                    fuente = pix_res.get("fuente", "pantalla")
                    perfil_obj = pix_res.get("perfil_sugerido")
                    req_racha = 2
                else:
                    self._candidato = None
                    self._racha = 0
                    return None
            elif mem_res and mem_res.get("conf", 0.0) >= 0.50:
                candidata_u = inferir_unidad_de_nombre(mem_res.get("unidad", "")) or mem_res.get("unidad")
                conf = float(mem_res["conf"])
                fuente = mem_res.get("fuente", "memoria")
                req_racha = 2
            elif pix_res and pix_res.get("conf", 0.0) >= 0.60:
                candidata_u = inferir_unidad_de_nombre(pix_res.get("unidad", "")) or pix_res.get("unidad")
                conf = float(pix_res["conf"])
                fuente = pix_res.get("fuente", "pantalla")
                perfil_obj = pix_res.get("perfil_sugerido")
                req_racha = 2 if perfil_obj else 3
            else:
                self._candidato = None
                self._racha = 0
                return None

            if not perfil_obj or perfil_obj not in (perfiles or {}):
                perfil_obj = resolver_perfil_por_unidad(candidata_u, perfiles, perfil_activo=perfil_activo)

            if not candidata_u or not perfil_obj:
                return None

            self.ultima_unidad = UNIDADES_PATAPON.get(candidata_u, {}).get("nombre", str(candidata_u))
            self.ultima_fuente = fuente
            self.ultima_conf = conf

            if perfil_obj == perfil_activo:
                self._candidato = None
                self._racha = 0
                return None
            if t < self._silenciar_hasta or (t - self._ultimo_cambio_t) < 4.0:
                self._candidato = None
                self._racha = 0
                return None

            if self._candidato == perfil_obj:
                self._racha += 1
            else:
                self._candidato = perfil_obj
                self._racha = 1

            if self._racha < req_racha:
                return None

            self._ultimo_cambio_t = t
            self._racha = 0
            return {
                "perfil": perfil_obj,
                "unidad": self.ultima_unidad,
                "unidad_clave": candidata_u,
                "fuente": fuente,
                "conf": conf,
            }

    def iniciar(self, get_perfiles_fn, get_activo_fn, get_activo_farm_fn=None, get_vel_fn=None):
        if self._hilo is not None and self._hilo.is_alive():
            return
        self._get_perfiles_fn = get_perfiles_fn
        self._get_activo_fn = get_activo_fn
        self._get_activo_farm_fn = get_activo_farm_fn
        self._get_vel_fn = get_vel_fn
        self._parar.clear()
        self._hilo = threading.Thread(target=self._bucle, name="profile-autodetect", daemon=True)
        self._hilo.start()

    def detener(self):
        self._parar.set()
        h = self._hilo
        if h is not None and h.is_alive() and threading.current_thread() is not h:
            try:
                h.join(timeout=0.4)
            except Exception:
                pass
        self._hilo = None

    def _bucle(self):
        configurar_prioridad_hilo(-1)
        while not self._parar.is_set():
            farm_on = bool(self._get_activo_farm_fn()) if callable(self._get_activo_farm_fn) else False
            vel_act = float(self._get_vel_fn()) if callable(self._get_vel_fn) else 1.0
            espera = 3.2 if (farm_on and vel_act >= 2.5) else 1.6
            if self._parar.wait(espera):
                break
            if not self.habilitado or not WIN:
                continue
            try:
                hwnd, _, minz = buscar_ppsspp_info()
                if not hwnd or minz:
                    continue
                perfiles = dict(self._get_perfiles_fn()) if callable(self._get_perfiles_fn) else {}
                activo = self._get_activo_fn() if callable(self._get_activo_fn) else None
                mem_res = self.monitor_mem.escanear(hwnd)
                emb, we, he, uni, wu, hu = capturar_hud_unidad(hwnd)
                pix_res = analizar_pixels_unidad(emb, we, he, uni, wu, hu, perfiles=perfiles) if emb else None
                decision = self.evaluar_muestra(mem_res, pix_res, perfiles, perfil_activo=activo)
                if decision and callable(self.al_cambiar):
                    self.al_cambiar(decision)
            except Exception:
                pass


class CerebroIA:
    """IA interna adaptativa: aprende BPM, fase y tendencia de deriva por velocidad para mantener el Fever."""

    def __init__(self, log=print, guardar_fn=None):
        self.log = log
        self._guardar_fn = guardar_fn
        self.ruta = os.path.join(base_dir(), "autofarm_ia_memoria.json")
        self.datos = {"perfiles": {}}
        self.racha_actual = 0
        self._caidas_consecutivas = 0
        self._ultimo_ajuste_cmd = -20
        self._dir_exploracion = 1
        self._ultimo_log_racha = 0
        self._comp_acum_ms = 0.0
        self._fase_acum_ia_ms = 0.0
        self._cmd_ult_cal = 0
        self._t_ult_cal = 0.0
        self._en_recuperacion = False
        self._rec_paso = 0
        self._rec_delta_total_ms = 0.0
        self._rec_racha_antes = 0
        self._rec_salud_streak = 0
        self._rec_anchor_fase_ms = 0.0
        self._rec_mejor_fase_ms = 0.0
        self._rec_mejor_fever = -1.0
        self._micro_dir = 1
        self._micro_offset_ms = 0.0
        self._micro_prev_fever = None
        self._ultimo_micro_cmd = -10
        self._err_audio_persist = 0
        self._tendencia_ms_s = 0.0
        self.umbral_precision_base = 50
        self.umbral_precision_pct = 50
        self.precision_actual_pct = 100
        self._resincro_activa = False
        self._resincro_intentos = 0
        self._ultimo_resincro_cmd = -10
        self._mejor_perfect_bpm = None
        self._mejor_perfect_fase_ms = None
        self._mejor_perfect_score = -1.0
        # Debounce para guardado JSON (evita I/O en bucle caliente)
        self._lock = threading.RLock()
        self._guardar_timer = None
        self._guardar_pendiente = False
        self.cargar()

    def _clave(self, vel):
        return f"{sanear_velocidad(vel):.2f}"

    def cargar(self):
        try:
            with open(self.ruta, encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict) and isinstance(raw.get("perfiles"), dict):
                with self._lock:
                    self.datos = raw
        except (OSError, ValueError):
            with self._lock:
                self.datos = {"perfiles": {}}

    def snapshot_json(self):
        with self._lock:
            return json.dumps(self.datos, ensure_ascii=False, indent=1)

    def _programar_guardado(self):
        # Debounce: guardar cada 5s maximo, no en cada comando
        with self._lock:
            self._guardar_pendiente = True
            if self._guardar_timer is None:
                self._guardar_timer = threading.Timer(5.0, self._guardar_ahora)
                self._guardar_timer.daemon = True
                self._guardar_timer.start()

    def _guardar_ahora(self):
        with self._lock:
            self._guardar_timer = None
            if not self._guardar_pendiente:
                return
            self._guardar_pendiente = False
            contenido = json.dumps(self.datos, ensure_ascii=False, indent=1)
        if self._guardar_fn:
            self._guardar_fn(self.ruta, contenido)
        else:
            try:
                with open(self.ruta, "w", encoding="utf-8") as fh:
                    fh.write(contenido)
            except OSError:
                pass

    def forzar_guardado(self):
        """Guardar inmediatamente (al parar farm)."""
        with self._lock:
            if self._guardar_timer is not None:
                self._guardar_timer.cancel()
                self._guardar_timer = None
        self._guardar_ahora()

    def perfil(self, vel):
        with self._lock:
            p = self.datos.get("perfiles", {}).get(self._clave(vel))
            return dict(p) if isinstance(p, dict) else p

    def reiniciar(self, vel=None):
        with self._lock:
            if vel is None:
                self.datos = {"perfiles": {}}
            else:
                self.datos.get("perfiles", {}).pop(self._clave(vel), None)
            self.racha_actual = 0
            self._caidas_consecutivas = 0
            self._comp_acum_ms = 0.0
            self._fase_acum_ia_ms = 0.0
            self._en_recuperacion = False
            self._micro_offset_ms = 0.0
            self._micro_prev_fever = None
            self._err_audio_persist = 0
            self._tendencia_ms_s = 0.0
            self.umbral_precision_pct = self.umbral_precision_base
            self.precision_actual_pct = 100
            self._resincro_activa = False
            self._resincro_intentos = 0
            self._ultimo_resincro_cmd = -10
            self._mejor_perfect_bpm = None
            self._mejor_perfect_fase_ms = None
            self._mejor_perfect_score = -1.0
        self._programar_guardado()
        msg = "toda la memoria IA" if vel is None else f"la memoria IA de {self._clave(vel)}x"
        self.log(f">>> Reiniciada {msg} (autofarm_ia_memoria.json).")

    def aplicar_memoria_inicial(self, farmer):
        self.racha_actual = 0
        self._caidas_consecutivas = 0
        self._ultimo_ajuste_cmd = -20
        self._ultimo_log_racha = 0
        self._comp_acum_ms = 0.0
        self._fase_acum_ia_ms = 0.0
        self._cmd_ult_cal = 0
        self._t_ult_cal = time.perf_counter()
        self._en_recuperacion = False
        self._rec_paso = 0
        self._rec_delta_total_ms = 0.0
        self._rec_racha_antes = 0
        self._rec_salud_streak = 0
        self._rec_anchor_fase_ms = farmer.fase_ms
        self._rec_mejor_fase_ms = farmer.fase_ms
        self._rec_mejor_fever = -1.0
        self._micro_dir = 1
        self._micro_offset_ms = 0.0
        self._micro_prev_fever = None
        self._ultimo_micro_cmd = -10
        self._err_audio_persist = 0
        self._tendencia_ms_s = 0.0
        self.umbral_precision_pct = sanear_umbral_precision(self.umbral_precision_base, 50)
        self.precision_actual_pct = 100
        self._resincro_activa = False
        self._resincro_intentos = 0
        self._ultimo_resincro_cmd = -10
        self._mejor_perfect_bpm = farmer.bpm
        self._mejor_perfect_fase_ms = farmer.fase_ms
        self._mejor_perfect_score = -1.0
        p = self.perfil(farmer.velocidad)
        if not p or p.get("experiencias", 0) < 1 or p.get("mejor_racha", 0) < 8:
            farmer.ia_estado = "IA: aprendiendo desde cero"
            return
        bpm_ap = sanear_bpm(p.get("bpm_optimo", farmer.bpm), farmer.bpm)
        self._tendencia_ms_s = float(p.get("tendencia_ms_s", 0.0) or 0.0)
        if abs(farmer.bpm - 120.0) < 0.15 and abs(bpm_ap - farmer.bpm) <= 1.2:
            farmer.bpm = bpm_ap
            farmer.B0 = bpm_ap
            farmer.bpm_segs = [(0.0, bpm_ap)]
            if farmer.audio is not None:
                farmer.audio.p0 = farmer.periodo_efectivo()
            self.log(f">>> IA memoria ({self._clave(farmer.velocidad)}x): aplicando {bpm_ap:.3f} BPM aprendido "
                     f"(récord {p.get('mejor_racha', 0)} cmd).")
        else:
            self.log(f">>> IA memoria ({self._clave(farmer.velocidad)}x): perfil guardado {bpm_ap:.3f} BPM "
                     f"(récord {p.get('mejor_racha', 0)} cmd).")
        farmer.ia_estado = f"IA lista · récord {p.get('mejor_racha', 0)} cmd ({bpm_ap:.3f} BPM)"

    def reforzar(self, vel, bpm, fase_ms, racha, tendencia_ms_s=None):
        clave = self._clave(vel)
        with self._lock:
            perfiles = self.datos.setdefault("perfiles", {})
            act = perfiles.get(clave)
            r = max(1, int(racha))
            bpm_c = sanear_bpm(bpm, 120.0)
            fase_c = sanear_fase(fase_ms, 0.0)
            if not act or act.get("experiencias", 0) == 0:
                perfiles[clave] = {
                    "bpm_optimo": bpm_c,
                    "fase_optima_ms": fase_c,
                    "tendencia_ms_s": round(float(tendencia_ms_s or 0.0), 3),
                    "mejor_racha": r,
                    "experiencias": 1,
                    "episodios": [],
                }
            else:
                peso = min(0.45, max(0.08, r / (r + 35.0)))
                bonus = 1.25 if r >= act.get("mejor_racha", 0) else 0.75
                alpha = min(0.55, peso * bonus)
                act["bpm_optimo"] = round(act["bpm_optimo"] * (1.0 - alpha) + bpm_c * alpha, 3)
                act["fase_optima_ms"] = round(act["fase_optima_ms"] * (1.0 - alpha) + fase_c * alpha)
                if tendencia_ms_s is not None:
                    act["tendencia_ms_s"] = round(act.get("tendencia_ms_s", 0.0) * (1.0 - alpha) + float(tendencia_ms_s) * alpha, 3)
                act["mejor_racha"] = max(act.get("mejor_racha", 0), r)
                act["experiencias"] = act.get("experiencias", 0) + 1
            res = dict(perfiles[clave])
        self._programar_guardado()
        return res

    def registrar_episodio(self, vel, tipo, racha, bpm, fase_ms):
        clave = self._clave(vel)
        with self._lock:
            perfiles = self.datos.setdefault("perfiles", {})
            act = perfiles.setdefault(clave, {
                "bpm_optimo": sanear_bpm(bpm, 120.0),
                "fase_optima_ms": sanear_fase(fase_ms, 0.0),
                "tendencia_ms_s": 0.0,
                "mejor_racha": max(0, int(racha)),
                "experiencias": 1,
                "episodios": [],
            })
            eps = act.setdefault("episodios", [])
            eps.append({"t": f"{datetime.datetime.now():%m-%d %H:%M}", "tipo": tipo, "racha": int(racha),
                        "bpm": round(bpm, 3), "fase": round(fase_ms, 0)})
            if len(eps) > 20:
                del eps[:-20]
        self._programar_guardado()

    def _auto_calibrar_bpm_desde_deriva(self, farmer, cmd_num, ahora, fuerza=False):
        if not farmer.auto_bpm:
            return 0.0
        dt_s = max(1.0, ahora - (self._t_ult_cal or farmer.t_inicio or ahora))
        cmds_desde = cmd_num - self._cmd_ult_cal
        if not fuerza and (abs(self._fase_acum_ia_ms) < 2.5 or dt_s < 10.0 or cmds_desde < 3):
            return 0.0
        pend_ms_s = self._fase_acum_ia_ms / dt_s
        delta_bpm = max(-0.100, min(0.100, -farmer.bpm * (pend_ms_s / 1000.0) * 0.85))
        if abs(delta_bpm) < 0.002:
            return 0.0
        nuevo_bpm = sanear_bpm(farmer.bpm + delta_bpm, farmer.bpm)
        if abs(nuevo_bpm - farmer.B0) > 2.5:
            return 0.0
        farmer.bpm = nuevo_bpm
        farmer.bpm_segs.append((ahora - (farmer.t_inicio or ahora), nuevo_bpm))
        if farmer.audio is not None:
            farmer.audio.p0 = farmer.periodo_efectivo()
        self._fase_acum_ia_ms *= 0.2
        self._cmd_ult_cal = cmd_num
        self._t_ult_cal = ahora
        self._tendencia_ms_s = round(0.5 * self._tendencia_ms_s + 0.5 * pend_ms_s, 3)
        self.reforzar(farmer.velocidad, farmer.bpm, farmer.fase_ms, max(10, self.racha_actual), self._tendencia_ms_s)
        self.log(f">>> IA auto-calibró BPM a {nuevo_bpm:.3f} (compensando deriva de {pend_ms_s:+.2f} ms/s en cmd #{cmd_num}).")
        return delta_bpm

    def resincronizar_tempo(self, farmer, cmd_num, pct_ia, snap_vision=None, audio_err_ms=None, ahora=None):
        """Re-sincroniza tempo (BPM) y fase de compás cuando la precisión cae del umbral para forzar un 'Perfect'."""
        t_now = time.perf_counter() if ahora is None else float(ahora)
        self._resincro_activa = True
        self._resincro_intentos += 1
        self._ultimo_resincro_cmd = cmd_num
        intento = self._resincro_intentos
        vel = sanear_velocidad(farmer.velocidad, 1.0)
        vis_ok = bool(snap_vision and snap_vision.get("senial_ok"))
        fever_v = float(snap_vision.get("fever_prob", 0.5)) if vis_ok else None

        delta_fase_ms = 0.0
        shift_reloj_ms = 0.0
        bpm_antes = farmer.bpm

        # 1. Re-enganche de banda ancha con WASAPI para detectar derivas reales del emulador (±5.5%)
        audio_reenganchado = False
        if farmer.audio is not None:
            est_w = None
            try:
                ancho_w = 0.055 if intento <= 1 else 0.075
                est_w = farmer.audio.estimar(farmer.periodo_efectivo(), ancho=ancho_w, ventana=18.0, ahora=t_now, minimo=10)
            except Exception:
                est_w = None
            if est_w is None and getattr(farmer.audio, "ultimo", None):
                ult_est = farmer.audio.ultimo
                if ult_est and (t_now - ult_est.get("t", t_now)) <= 8.0 and ult_est.get("conf", 0.0) >= 0.28:
                    est_w = ult_est

            if est_w and est_w.get("conf", 0.0) >= 0.28 and est_w.get("periodo", 0.0) > 0.0:
                P_w = float(est_w["periodo"])
                bpm_med = sanear_bpm(60.0 / (P_w * vel), farmer.bpm)
                if farmer.auto_bpm and abs(bpm_med - farmer.B0) <= 5.0:
                    gain_bpm = 0.85 if intento >= 2 else 0.72
                    nuevo_b = sanear_bpm(farmer.bpm + gain_bpm * (bpm_med - farmer.bpm), farmer.bpm)
                    if abs(nuevo_b - farmer.bpm) >= 0.004:
                        farmer.bpm = nuevo_b
                        farmer.bpm_segs.append((t_now - (farmer.t_inicio or t_now), nuevo_b))
                        farmer.audio.p0 = farmer.periodo_efectivo()
                        if getattr(farmer, "bpm_ema", None) is not None:
                            farmer.bpm_ema.reiniciar()
                            farmer.bpm_ema.actualizar(bpm_med, conf=est_w["conf"], vel=vel, ahora=t_now)

                prox_obj = getattr(farmer, "_prox_obj_real_s", None)
                if prox_obj is not None:
                    B_w = float(est_w.get("fase", 0.0)) + round((prox_obj - float(est_w.get("fase", 0.0))) / P_w) * P_w
                    e_w = farmer._envolver_fase(B_w - prox_obj, P_w)
                    # En intento >= 2 con Fever visual bajo, soltamos e_ref viciada hacia el pulso real 0.0
                    if farmer.e_ref is None or (intento >= 2 and vis_ok and fever_v < 0.48):
                        farmer.e_ref = 0.0
                    err_w_s = farmer._envolver_fase(e_w - farmer.e_ref, P_w)
                    max_salto_s = min(0.060, 0.35 * P_w)
                    salto_s = max(-max_salto_s, min(max_salto_s, 0.90 * err_w_s))
                    if abs(salto_s) >= 0.001:
                        farmer.programar_resincro_tempo(salto_s)
                        shift_reloj_ms = round(salto_s * 1000.0, 2)
                        audio_reenganchado = True

        # 2. Si WASAPI no pudo cerrar la deriva o seguimos atascados sin audio bloqueado, recalibrar desde deriva + ancla Perfect
        if not audio_reenganchado:
            activas_6 = [m for m in farmer.obtener_deriva_hist() if m.get("cmd", 0) > 0][-6:]
            if len(activas_6) >= 3:
                vals_d = [float(m.get("deriva_ms", 0.0)) for m in activas_6]
                med_d = sorted(vals_d)[len(vals_d) // 2]
                if len(activas_6) >= 4:
                    pend_d = (sum(vals_d[-2:]) / 2.0 - sum(vals_d[:2]) / 2.0) / max(1.0, (len(activas_6) - 2) * farmer.tiempos_por_ciclo * farmer.periodo_efectivo())
                else:
                    pend_d = 0.0
            else:
                med_d = float(audio_err_ms) if audio_err_ms is not None else 0.0
                pend_d = 0.0

            if intento >= 2 and self._mejor_perfect_bpm is not None and self._mejor_perfect_fase_ms is not None and intento % 2 == 0:
                if farmer.auto_bpm and abs(self._mejor_perfect_bpm - farmer.B0) <= 5.0:
                    farmer.bpm = sanear_bpm(0.5 * farmer.bpm + 0.5 * self._mejor_perfect_bpm, farmer.bpm)
                    farmer.bpm_segs.append((t_now - (farmer.t_inicio or t_now), farmer.bpm))
                    if farmer.audio is not None:
                        farmer.audio.p0 = farmer.periodo_efectivo()
                paso_ancla = round(max(-16.0, min(16.0, self._mejor_perfect_fase_ms - farmer.fase_ms)))
                if paso_ancla == 0:
                    paso_ancla = 6 if (intento % 4 == 2) else -6
                delta_fase_ms = farmer._aplicar_ajuste_ia_fase(paso_ancla, ajustar_ref_audio=True)
            else:
                if farmer.auto_bpm and abs(pend_d) >= 0.05:
                    db = max(-0.280, min(0.280, -farmer.bpm * (pend_d / 1000.0) * 0.90))
                    nuevo_b = sanear_bpm(farmer.bpm + db, farmer.bpm)
                    if abs(nuevo_b - farmer.B0) <= 5.0 and abs(nuevo_b - farmer.bpm) >= 0.003:
                        farmer.bpm = nuevo_b
                        farmer.bpm_segs.append((t_now - (farmer.t_inicio or t_now), nuevo_b))
                        if farmer.audio is not None:
                            farmer.audio.p0 = farmer.periodo_efectivo()
                        self._tendencia_ms_s = round(0.5 * self._tendencia_ms_s + 0.5 * pend_d, 3)

                if audio_err_ms is not None and abs(audio_err_ms) >= 3.0:
                    paso_f = round(max(-18.0, min(18.0, 0.78 * float(audio_err_ms))))
                    delta_fase_ms = farmer._aplicar_ajuste_ia_fase(paso_f, ajustar_ref_audio=False)
                elif abs(med_d) >= 2.5:
                    signo_inv = -1 if med_d > 0 else 1
                    # Alternar signo en reintentos altos para evitar estancarse si el error es unipolar visual
                    if intento >= 3 and intento % 2 == 1:
                        signo_inv *= -1
                    paso_f = round(max(-16.0, min(16.0, signo_inv * max(4.0, min(14.0, abs(med_d) * 0.72)))))
                    delta_fase_ms = farmer._aplicar_ajuste_ia_fase(paso_f, ajustar_ref_audio=True)
                else:
                    signo_alt = 1 if (intento % 2 == 1) else -1
                    delta_fase_ms = farmer._aplicar_ajuste_ia_fase(6 * signo_alt, ajustar_ref_audio=True)

            # Si el ajuste de fase topó contra el límite de fase (±120 ms), usar desplazamiento directo de compás
            if abs(delta_fase_ms) < 1.0:
                salto_aux_ms = 6.0 if (intento % 2 == 1) else -6.0
                farmer.programar_resincro_tempo(salto_aux_ms / 1000.0)
                shift_reloj_ms = salto_aux_ms

        # Limpiar acumuladores viciados y alinear recuperación para no pelear contra el nuevo tempo
        self._comp_acum_ms = 0.0
        self._caidas_consecutivas = 0
        self._err_audio_persist = 0
        self._rec_salud_streak = 0
        self._ultimo_ajuste_cmd = cmd_num
        if self._en_recuperacion:
            self._rec_anchor_fase_ms = farmer.fase_ms
            self._rec_paso = 0

        if hasattr(farmer, "notificar_resincro_tempo"):
            farmer.notificar_resincro_tempo()

        ajuste_total_ms = round(shift_reloj_ms + delta_fase_ms, 1)
        self.registrar_episodio(farmer.velocidad, "resincro_tempo", self.racha_actual, farmer.bpm, farmer.fase_ms)
        self.log(
            f">>> IA ({pct_ia}% < umbral {self.umbral_precision_pct}%): re-sincronización de tempo #{intento} -> "
            f"{farmer.bpm:.3f} BPM · compás {ajuste_total_ms:+.1f} ms (buscando 'Perfect')."
        )
        return ajuste_total_ms

    def observar_comando(self, farmer, cmd_num, snap_vision):
        if farmer.pausado or not farmer.ia_activa:
            return
        ahora = time.perf_counter()
        self.racha_actual += 1
        vis_ok = bool(snap_vision and snap_vision.get("senial_ok"))
        fever_v = snap_vision.get("fever_prob", 0.5) if vis_ok else None
        mov_pct = int(round((snap_vision.get("mov", 0.0) if vis_ok else 0.0) * 100))

        # 1. Refuerzo positivo periódico y aprendizaje continuo del BPM óptimo
        audio_ok = farmer._audio_ok()
        audio_err_ms = None
        audio_alineado = False
        if audio_ok and farmer.e_ms is not None and farmer.e_ref is not None:
            audio_err_ms = farmer._envolver_fase((farmer.e_ms / 1000.0) - farmer.e_ref, farmer.periodo_efectivo()) * 1000.0
            audio_alineado = abs(audio_err_ms) <= 14.0
            # Si hay Fever sólido visualmente pero e_ref quedó anclado lejos, re-anclar suavemente
            if vis_ok and fever_v >= 0.70 and abs(audio_err_ms) >= 12.0:
                self._err_audio_persist += 1
                if self._err_audio_persist >= 4:
                    self._err_audio_persist = 0
                    P_cur = farmer.periodo_efectivo()
                    farmer.e_ref = farmer._envolver_fase(
                        farmer.e_ref + 0.5 * (audio_err_ms / 1000.0), P_cur
                    )
                    audio_err_ms = farmer._envolver_fase((farmer.e_ms / 1000.0) - farmer.e_ref, P_cur) * 1000.0
                    audio_alineado = abs(audio_err_ms) <= 14.0
            else:
                self._err_audio_persist = 0
        else:
            self._err_audio_persist = 0

        prec_res = calcular_precision_ia(farmer.obtener_deriva_hist(), True)
        pct_ia, med_ia = prec_res if prec_res else (100, 0.0)
        self.precision_actual_pct = pct_ia

        # Guardar mejor ancla 'Perfect' observada cuando el ritmo es sólido
        score_perf = (fever_v if vis_ok else (0.75 if audio_alineado else 0.0)) + (pct_ia / 250.0)
        if ((vis_ok and fever_v >= 0.72) or (audio_alineado and pct_ia >= 80)) and score_perf >= self._mejor_perfect_score:
            self._mejor_perfect_score = score_perf
            self._mejor_perfect_bpm = farmer.bpm
            self._mejor_perfect_fase_ms = farmer.fase_ms

        dyn_umbral = calcular_umbral_precision_dinamico(
            precision_pct=pct_ia,
            racha_estable=self.racha_actual,
            velocidad=farmer.velocidad,
            fever_prob=fever_v,
            jitter_med_ms=med_ia,
            resincro_reciente=(cmd_num - self._ultimo_resincro_cmd) <= 5,
            umbral_base=self.umbral_precision_base,
            umbral_prev=self.umbral_precision_pct,
        )
        self.umbral_precision_pct = dyn_umbral["umbral_pct"]

        if self._resincro_activa and (pct_ia >= max(self.umbral_precision_pct, 58) or (vis_ok and fever_v >= 0.68 and pct_ia >= 52)):
            self._resincro_activa = False
            self._resincro_intentos = 0
            self.log(
                f">>> IA completó re-sincronización de tempo (precisión {pct_ia}% · "
                f"umbral {self.umbral_precision_pct}% · {farmer.bpm:.3f} BPM)."
            )

        bueno = (audio_alineado or (vis_ok and fever_v >= 0.52)) and not self._en_recuperacion
        if self.racha_actual >= 10 and self.racha_actual % 10 == 0 and (bueno or (not vis_ok and not audio_ok and self.racha_actual >= 20)):
            pend = None
            ajustes = [p for p in farmer.pts if p[2] == "ajuste"]
            if len(ajustes) >= 1 and len(farmer.pts) >= 2:
                r = farmer._regresion(farmer.pts)
                if r:
                    pend = r[0]
            perf = self.reforzar(farmer.velocidad, farmer.bpm, farmer.fase_ms, self.racha_actual, pend)
            if self.racha_actual - self._ultimo_log_racha >= 20:
                self._ultimo_log_racha = self.racha_actual
                self.log(f">>> IA aprendiendo: racha {self.racha_actual} cmd estables ({perf['bpm_optimo']:.3f} BPM · récord {perf['mejor_racha']}).")

        corr_ia_cmd = 0.0

        # 1b. Re-sincronización automática del tempo cuando precisión < 50% (o < umbral dinámico)
        if cmd_num >= 4 and dyn_umbral["disparar"] and (cmd_num - self._ultimo_resincro_cmd) >= 3:
            corr_res = self.resincronizar_tempo(farmer, cmd_num, pct_ia, snap_vision, audio_err_ms, ahora)
            corr_ia_cmd += corr_res
            if hasattr(farmer, "_ultima_corr_ia_ms"):
                farmer._ultima_corr_ia_ms = round(corr_ia_cmd, 2)
            farmer.ia_estado = (
                f"IA re-sincronizando tempo #{self._resincro_intentos} "
                f"({pct_ia}% < {self.umbral_precision_pct}% · {farmer.bpm:.3f} BPM)"
            )
            return

        activas_5 = [m for m in farmer.obtener_deriva_hist() if m.get("cmd", 0) > 0][-5:]
        if len(activas_5) >= 5:
            vals_5 = [float(m.get("deriva_ms", 0.0)) for m in activas_5]
            med_5 = sorted(vals_5)[2]
            idx_max = max(range(5), key=lambda k: abs(vals_5[k] - med_5))
            vals_trim = [vals_5[k] for k in range(5) if k != idx_max]
            media_5 = sum(vals_trim) / 4.0
        elif len(activas_5) >= 4:
            media_5 = sum(float(m.get("deriva_ms", 0.0)) for m in activas_5) / len(activas_5)
        else:
            media_5 = 0.0

        # 2. Compensación proactiva por tendencia aprendida cuando no hay audio bloqueado
        if not audio_ok and abs(self._tendencia_ms_s) >= 0.06:
            dur_cmd = farmer.tiempos_por_ciclo * farmer.periodo_efectivo()
            self._comp_acum_ms += max(-1.2, min(1.2, -self._tendencia_ms_s * dur_cmd))
            if abs(self._comp_acum_ms) >= 1.0:
                paso_p = round(self._comp_acum_ms)
                delta_p = farmer._aplicar_ajuste_ia_fase(paso_p)
                self._comp_acum_ms -= paso_p
                self._fase_acum_ia_ms += delta_p
                corr_ia_cmd += delta_p

        # 3. Auto-calibración continua de BPM desde pendiente robusta de WASAPI (antes de que rompa Fever)
        if audio_ok and farmer.auto_bpm and cmd_num % 3 == 0 and len(farmer.e_hist) >= 8:
            ult_a = list(farmer.e_hist)[-16:]
            t0_a = ult_a[0][0]
            P_a = farmer.periodo_efectivo()
            pts_a = [(t - t0_a, farmer._envolver_fase(e - farmer.e_ref, P_a) * 1000.0) for t, e in ult_a]
            if pts_a[-1][0] >= 7.0:
                reg_a = farmer._regresion_robusta(pts_a)
                if reg_a and abs(reg_a[0]) >= 0.05 and reg_a[3] <= 12.0 and (len(pts_a) < 5 or reg_a[2] >= 0.25):
                    pend_a = reg_a[0]
                    db = max(-0.060, min(0.060, -farmer.bpm * (pend_a / 1000.0) * 0.72))
                    if getattr(farmer, "bpm_ema", None) is not None and farmer.bpm_ema.bpm_ema is not None and len(farmer.bpm_ema.muestras) >= 3:
                        db_ema = max(-0.060, min(0.060, 0.50 * (farmer.bpm_ema.bpm_ema - farmer.bpm)))
                        db = 0.60 * db + 0.40 * db_ema
                    if abs(db) >= 0.002:
                        nuevo_b = sanear_bpm(farmer.bpm + db, farmer.bpm)
                        if abs(nuevo_b - farmer.B0) <= 4.5:
                            farmer.bpm = nuevo_b
                            farmer.bpm_segs.append((ahora - (farmer.t_inicio or ahora), nuevo_b))
                            if farmer.audio is not None:
                                farmer.audio.p0 = farmer.periodo_efectivo()
                            self._tendencia_ms_s = round(0.6 * self._tendencia_ms_s + 0.4 * pend_a, 3)

        # 4. Vigilancia y recuperación rápida autónoma (barrido simétrico acotado + anti-estancamiento)
        if self._en_recuperacion:
            if vis_ok and fever_v > self._rec_mejor_fever:
                self._rec_mejor_fever = float(fever_v)
                self._rec_mejor_fase_ms = farmer.fase_ms
            fever_recuperado = (
                (vis_ok and fever_v >= 0.56)
                or (audio_alineado and (not vis_ok or fever_v >= 0.48))
            )
            if fever_recuperado:
                self._rec_salud_streak += 1
                if self._rec_salud_streak >= 2:
                    self._en_recuperacion = False
                    self._rec_salud_streak = 0
                    self._micro_offset_ms = 0.0
                    self._micro_prev_fever = fever_v if vis_ok else None
                    dt_rec = max(15.0, self._rec_racha_antes * farmer.tiempos_por_ciclo * farmer.periodo_efectivo())
                    if abs(self._rec_delta_total_ms) >= 3.0 and farmer.auto_bpm:
                        self._fase_acum_ia_ms += self._rec_delta_total_ms
                        self._t_ult_cal = ahora - dt_rec
                        self._auto_calibrar_bpm_desde_deriva(farmer, cmd_num, ahora, fuerza=True)
                    if getattr(farmer, "sonido_fever", False) and not farmer.dry_run:
                        tocar_tono_fever("recuperado")
                    self.log(f">>> IA recuperó el Fever automáticamente en cmd #{cmd_num} "
                             f"(ajuste neto {self._rec_delta_total_ms:+.0f} ms · BPM {farmer.bpm:.3f}).")
            else:
                self._rec_salud_streak = 0
                cad_rec = 1 if farmer.periodo_efectivo() >= 0.35 else 2
                if (cmd_num - self._ultimo_ajuste_cmd) >= cad_rec:
                    self._ultimo_ajuste_cmd = cmd_num
                    objetivos_base = (5, -5, 10, -10, 16, -16, 22, -22, 30, -30, 38, -38)
                    if self._rec_paso >= len(objetivos_base):
                        # Cierre seguro del barrido: vuelve al mejor punto observado y evita quedar bloqueado
                        meta_fase = (
                            self._rec_mejor_fase_ms
                            if self._rec_mejor_fever >= 0.36
                            else self._rec_anchor_fase_ms
                        )
                        paso_cierre = round(meta_fase - farmer.fase_ms)
                        delta_ap = farmer._aplicar_ajuste_ia_fase(paso_cierre, ajustar_ref_audio=True)
                        corr_ia_cmd += delta_ap
                        self._en_recuperacion = False
                        self._caidas_consecutivas = 0
                        self._rec_paso = 0
                        self._ultimo_ajuste_cmd = cmd_num + 4
                        self.log(
                            f">>> IA completó barrido de fase sin estancarse (mejor punto {farmer.fase_ms:+.0f} ms)."
                        )
                    else:
                        self._rec_paso += 1
                        guiado_audio = (
                            self._rec_paso <= 2
                            and self._rec_racha_antes >= 8
                            and audio_ok
                            and audio_err_ms is not None
                            and abs(audio_err_ms) >= 4.0
                        )
                        if guiado_audio:
                            paso_rec = round(max(-10.0, min(10.0, 0.65 * audio_err_ms)))
                            delta_ap = farmer._aplicar_ajuste_ia_fase(paso_rec, ajustar_ref_audio=False)
                        else:
                            escala = max(0.50, min(1.30, farmer.periodo_efectivo() / 0.32))
                            val_rel = max(2, int(round(abs(objetivos_base[self._rec_paso - 1]) * escala)))
                            signo_rel = (1 if objetivos_base[self._rec_paso - 1] >= 0 else -1) * self._dir_exploracion
                            objetivo_fase = self._rec_anchor_fase_ms + val_rel * signo_rel
                            paso_rec = round(objetivo_fase - farmer.fase_ms)
                            if paso_rec == 0:
                                paso_rec = signo_rel * 2
                            delta_ap = farmer._aplicar_ajuste_ia_fase(paso_rec, ajustar_ref_audio=True)
                        self._rec_delta_total_ms += delta_ap
                        self._fase_acum_ia_ms += delta_ap
                        corr_ia_cmd += delta_ap
                        if self._rec_paso <= 4:
                            self.log(f">>> IA buscando punto Fever (paso {self._rec_paso}): ajuste {delta_ap:+.0f} ms "
                                     f"(fase total {farmer.fase_ms:+.0f} ms).")
        elif (vis_ok and cmd_num >= 10) or (audio_err_ms is not None and cmd_num >= 10):
            if audio_ok and audio_err_ms is not None and abs(audio_err_ms) <= 9.0:
                caida_ahora = (vis_ok and fever_v < 0.28)
            else:
                caida_ahora = (vis_ok and fever_v < 0.40) or (audio_err_ms is not None and abs(audio_err_ms) > 22.0)
            if caida_ahora:
                self._caidas_consecutivas += 1
            else:
                self._caidas_consecutivas = 0

            if self._caidas_consecutivas >= 2 and (cmd_num - self._ultimo_ajuste_cmd) >= 6:
                self._ultimo_ajuste_cmd = cmd_num
                self._caidas_consecutivas = 0
                self._rec_racha_antes = self.racha_actual
                self.racha_actual = 0
                self._en_recuperacion = True
                self._rec_paso = 0
                self._rec_delta_total_ms = 0.0
                self._rec_salud_streak = 0
                self._rec_anchor_fase_ms = farmer.fase_ms
                self._rec_mejor_fase_ms = farmer.fase_ms
                self._rec_mejor_fever = float(fever_v) if vis_ok else -1.0
                self._micro_offset_ms = 0.0
                self._micro_prev_fever = None
                # Elegir dirección inicial más probable según error WASAPI o tendencia acumulada
                guiado_audio_init = (
                    self._rec_racha_antes >= 8
                    and audio_err_ms is not None
                    and abs(audio_err_ms) >= 4.0
                )
                if guiado_audio_init:
                    paso_init = round(max(-10.0, min(10.0, 0.65 * audio_err_ms)))
                    self._dir_exploracion = 1 if paso_init >= 0 else -1
                elif len(activas_5) >= 4 and abs(media_5) >= 1.5:
                    paso_init = round(max(-5.0, min(5.0, -0.50 * media_5)))
                    self._dir_exploracion = 1 if paso_init >= 0 else -1
                else:
                    if abs(self._tendencia_ms_s) >= 0.05:
                        self._dir_exploracion = -1 if self._tendencia_ms_s > 0 else 1
                    else:
                        self._dir_exploracion *= -1
                    paso_init = 4 * self._dir_exploracion
                delta_ap = farmer._aplicar_ajuste_ia_fase(paso_init, ajustar_ref_audio=not guiado_audio_init)
                self._rec_delta_total_ms += delta_ap
                self._fase_acum_ia_ms += delta_ap
                corr_ia_cmd += delta_ap
                self.registrar_episodio(farmer.velocidad, "auto_vision", self._rec_racha_antes, farmer.bpm, farmer.fase_ms)
                if getattr(farmer, "sonido_fever", False) and not farmer.dry_run:
                    tocar_tono_fever("perdido")
                self.log(f">>> IA detectó pérdida de Fever (mov {mov_pct}% · pulso {int((fever_v or 0.5) * 100)}%): "
                         f"iniciando auto-recuperación ({delta_ap:+.0f} ms).")
        # 5. Micro-centrado fino hacia golpes 'Perfect' cuando el Fever es tibio o hay residual suave
        if (not self._en_recuperacion and cmd_num >= 8
                and (cmd_num - self._ultimo_ajuste_cmd) >= 4
                and (cmd_num - self._ultimo_micro_cmd) >= 4):
            if audio_ok and audio_err_ms is not None and 2.2 <= abs(audio_err_ms) <= 16.0 and (not vis_ok or fever_v < 0.86):
                paso_m = round(max(-3.0, min(3.0, 0.50 * audio_err_ms)))
                if paso_m != 0:
                    delta_m = farmer._aplicar_ajuste_ia_fase(paso_m, ajustar_ref_audio=False)
                    self._fase_acum_ia_ms += delta_m
                    corr_ia_cmd += delta_m
                    self._ultimo_micro_cmd = cmd_num
            elif vis_ok and 0.42 <= fever_v < 0.78 and (not audio_ok or abs(audio_err_ms or 0.0) < 2.2):
                paso_mag = 1 if sanear_velocidad(farmer.velocidad) >= 2.5 else 2
                if self._micro_prev_fever is not None and (self._micro_prev_fever - fever_v) >= 0.035:
                    self._micro_dir *= -1
                cand_m = paso_mag * self._micro_dir
                paso_m = cand_m if abs(self._micro_offset_ms + cand_m) <= 12.0 else 0
                if paso_m != 0:
                    delta_m = farmer._aplicar_ajuste_ia_fase(paso_m, ajustar_ref_audio=True)
                    self._micro_offset_ms += delta_m
                    self._fase_acum_ia_ms += delta_m
                    corr_ia_cmd += delta_m
                    self._micro_prev_fever = fever_v
                    self._ultimo_micro_cmd = cmd_num
            elif vis_ok and fever_v >= 0.80:
                self._micro_prev_fever = fever_v
        if (corr_ia_cmd == 0.0 and not self._en_recuperacion and not audio_ok
                and len(activas_5) >= 4 and abs(media_5) >= 1.1 and (not vis_ok or fever_v < 0.78)):
            paso_suave = round(max(-2.0, min(2.0, -0.45 * media_5)))
            if paso_suave == 0 and abs(media_5) >= 1.1:
                paso_suave = -1 if media_5 > 0 else 1
            if paso_suave != 0:
                delta_s = farmer._aplicar_ajuste_ia_fase(paso_suave)
                self._fase_acum_ia_ms += delta_s
                corr_ia_cmd += delta_s
                self._auto_calibrar_bpm_desde_deriva(farmer, cmd_num, ahora)

        # Auto-calibrar BPM siempre que la IA acumule deriva sostenida
        if not self._en_recuperacion and abs(self._fase_acum_ia_ms) >= 2.5:
            self._auto_calibrar_bpm_desde_deriva(farmer, cmd_num, ahora)

        if hasattr(farmer, "_ultima_corr_ia_ms"):
            farmer._ultima_corr_ia_ms = round(corr_ia_cmd, 2)

        p_act = self.perfil(farmer.velocidad)
        rec = p_act.get("mejor_racha", 0) if p_act else 0
        if self._en_recuperacion:
            farmer.ia_estado = f"IA auto-recuperando Fever (paso {self._rec_paso}, ajuste {self._rec_delta_total_ms:+.0f} ms)"
        elif self._resincro_activa:
            farmer.ia_estado = f"IA re-sincronizando tempo ({pct_ia}% · umbral {self.umbral_precision_pct}% · {farmer.bpm:.3f} BPM)"
        elif vis_ok:
            farmer.ia_estado = f"IA visión · mov {mov_pct}% · Fever {int(fever_v * 100)}% · umbral {self.umbral_precision_pct}% · racha {self.racha_actual}"
        elif audio_ok:
            farmer.ia_estado = f"IA + WASAPI · {farmer.bpm:.3f} BPM · umbral {self.umbral_precision_pct}% · racha {self.racha_actual} (récord {rec})"
        else:
            farmer.ia_estado = f"IA activa · {farmer.bpm:.3f} BPM · umbral {self.umbral_precision_pct}% · racha {self.racha_actual} (récord {rec})"


# ============================================================ el motor
class Farmer:
    def __init__(self, log=print):
        self.log = log
        self.kb = None
        self.hilo = None
        self.stop = threading.Event()
        self.go = threading.Event()
        self.pausado = False
        self.secuencia = ["ataque"]
        self.bpm = 120.0
        self.velocidad = 1.0
        self.fase_ms = 0.0
        self.mantener_ms = 40.0
        self.tiempos_por_ciclo = 8
        self.ciclos = 0
        self.horas = 0.0
        self.inicio = "tecla"
        self.inicio_comandos = 2
        self.teclas = dict(TECLAS)
        self.dry_run = False
        self.auto_bpm = True
        self.usar_audio = False
        self.e_ref = None
        self.estado = "parado"
        self.comandos_hechos = 0
        self.t_inicio = 0.0
        self._crono_lock = threading.Lock()
        self.crono_acum_s = 0.0
        self._crono_tramo_t0 = None
        self.crono_ha_iniciado = False
        self.desvios = []
        self._pulso_lock = threading.Lock()
        self._pulso_ring = collections.deque(maxlen=36)
        self._pulso_seq = 0
        self.golpes_buf = []
        self.cmd_actual = ""
        self.tiempo_actual = 0
        self.on_golpe = None
        self.pad = None
        self.pad_mapa = None
        self.modo_mando = "xbox"
        self.aislar_mando_juego = True
        self._pausa_por_juego = False
        self._pad_lock = threading.Lock()
        self._t_ult_aviso_ventana = 0.0
        self._t_ult_check_juego = 0.0
        self._detectar_otro_juego_fn = detectar_otro_juego_en_foco
        self._buscar_ppsspp_fn = buscar_ppsspp_info
        self._enviar_tecla_fn = enviar_tecla_ventana
        self._idx_log = 0
        self.aguante_hist = []
        self._perdido_marcado = False
        self.t_alineado = None
        self.ev_activo = False
        self.ev_D = 0.0
        self.t_ultimo_click = None
        self.B0 = self.bpm
        self.bpm_segs = [(0.0, self.bpm)]
        self.pts = []
        self.audio = None
        self.audio_estado = "audio apagado"
        self.audio_bpm_est = None
        self.bpm_ema = EstimadorBpmEMA()
        self.e_ms = None
        self.e_hist = collections.deque(maxlen=60)
        self._id_est_aplicado = 0
        self._audio_fll_streak = 0
        self._autocal_aplicada = False
        self.ia_activa = True
        self.sonido_fever = False
        self.detectar_habilidad = True
        self.notif_windows = True
        self.accion_habilidad = "pausar"
        self.slots_cola = ["ataque"]
        self.slot_cola_idx = 0
        self.habilidades_subidas = 0
        self._ultimo_hab_cmd = 0
        self.progreso_cs_pct = 0.0
        self._ultimo_hab_prog_pct = 0.0
        self._fever_manual_perdido = False
        self.notificador = NotificadorWindows(log_fn=self.log)
        self._progreso_lock = threading.Lock()
        self.progreso_hist = collections.deque(maxlen=64)
        self.progreso_hist.append({"t_s": 0.0, "prog": 0.0, "cmd": 0, "estancado": False, "subida": False})
        self._skill_eventos_lock = threading.Lock()
        self.skill_eventos = collections.deque(maxlen=50)
        self._hab_evt_id = 0
        self.detector_hab = DetectorHabilidad()
        self.ia_estado = "IA lista (visión + aprendizaje)"
        self.vision = VisionSensor()
        self._deriva_lock = threading.Lock()
        self.deriva_hist = collections.deque(maxlen=40)
        self.deriva_hist.append(construir_muestra_deriva(0, 0.0, 0.0, 0.0))
        self._ultima_corr_pll_ms = 0.0
        self._ultima_corr_ia_ms = 0.0
        self._fase_inicial_ms = 0.0
        self._idx_deriva_desvios = 0
        self._resincro_tempo_pendiente_s = 0.0
        self._prox_obj_real_s = None
        self._perfect_lock = threading.Lock()
        self.perfect_consecutivos = 0
        self.mejor_racha_perfect = 0
        self.perfect_totales = 0
        self.golpes_totales = 0
        self.perfect_post_resincro = 0
        self.mejor_racha_post_resincro = 0
        self.resincros_totales = 0
        self.resincros_exitosas = 0
        self._esperando_resincro_perfect = False
        self._io_q = queue.Queue()
        self.ia = CerebroIA(self.log, guardar_fn=self._encolar_ia)
        self._io_hilo = threading.Thread(target=self._io_worker, daemon=True)
        self._io_hilo.start()

    def reiniciar_stats_perfect(self):
        with self._perfect_lock:
            self.perfect_consecutivos = 0
            self.mejor_racha_perfect = 0
            self.perfect_totales = 0
            self.golpes_totales = 0
            self.perfect_post_resincro = 0
            self.mejor_racha_post_resincro = 0
            self.resincros_totales = 0
            self.resincros_exitosas = 0
            self._esperando_resincro_perfect = False
        with self._pulso_lock:
            self._pulso_ring.clear()
            self._pulso_seq = 0

    def registrar_pulso_ritmo(self, nombre, desvio_ms, cal, es_perf):
        d = float(desvio_ms)
        with self._pulso_lock:
            self._pulso_seq += 1
            self._pulso_ring.append({
                "idx": self._pulso_seq,
                "n": str(nombre or ""),
                "desvio_ms": round(d, 3),
                "cal": str(cal or "amarillo"),
                "perfect": bool(es_perf),
                "stutter": abs(d) >= 4.0,
            })

    def obtener_pulso_ritmo(self):
        with self._pulso_lock:
            return list(self._pulso_ring)

    def notificar_resincro_tempo(self):
        with self._perfect_lock:
            self.perfect_consecutivos = 0
            self.perfect_post_resincro = 0
            self.resincros_totales += 1
            self._esperando_resincro_perfect = True

    def registrar_golpe_perfect(self, es_perfect):
        hito_resincro = None
        with self._perfect_lock:
            self.golpes_totales += 1
            if es_perfect:
                self.perfect_totales += 1
                self.perfect_consecutivos += 1
                if self.perfect_consecutivos > self.mejor_racha_perfect:
                    self.mejor_racha_perfect = self.perfect_consecutivos
                if self.resincros_totales > 0:
                    self.perfect_post_resincro += 1
                    if self.perfect_post_resincro > self.mejor_racha_post_resincro:
                        self.mejor_racha_post_resincro = self.perfect_post_resincro
                    if self._esperando_resincro_perfect and self.perfect_post_resincro >= 4:
                        self._esperando_resincro_perfect = False
                        self.resincros_exitosas += 1
                        hito_resincro = (self.resincros_exitosas, self.resincros_totales)
            else:
                self.perfect_consecutivos = 0
                if self.resincros_totales > 0:
                    self.perfect_post_resincro = 0
        return hito_resincro

    def obtener_stats_perfect(self):
        with self._perfect_lock:
            golpes = self.golpes_totales
            tots = self.perfect_totales
            pct = int(round((tots * 100.0) / golpes)) if golpes > 0 else 100
            return {
                "consecutivos": self.perfect_consecutivos,
                "mejor_racha": self.mejor_racha_perfect,
                "totales": tots,
                "golpes": golpes,
                "pct_perfect": pct,
                "post_resincro": self.perfect_post_resincro,
                "mejor_post_resincro": self.mejor_racha_post_resincro,
                "resincros_totales": self.resincros_totales,
                "resincros_exitosas": self.resincros_exitosas,
                "esperando_resincro": self._esperando_resincro_perfect,
            }

    def programar_resincro_tempo(self, delta_s):
        """Programa un desplazamiento seguro del reloj de compás para aplicar al inicio de la siguiente barra."""
        p = max(0.08, self.periodo_efectivo())
        lim = min(0.080, 0.38 * p)
        d = max(-lim, min(lim, float(delta_s or 0.0)))
        self._resincro_tempo_pendiente_s = d
        return d

    def _consumir_resincro_tempo(self):
        d = float(getattr(self, "_resincro_tempo_pendiente_s", 0.0) or 0.0)
        self._resincro_tempo_pendiente_s = 0.0
        return d

    def _aplicar_ajuste_ia_fase(self, ms, ajustar_ref_audio=True):
        if not ms:
            return 0.0
        min_ia = sanear_fase(self._fase_inicial_ms - 120.0)
        max_ia = sanear_fase(self._fase_inicial_ms + 120.0)
        nueva = max(min_ia, min(max_ia, sanear_fase(self.fase_ms + ms, self.fase_ms)))
        delta = nueva - self.fase_ms
        if delta != 0:
            self.fase_ms = nueva
            if ajustar_ref_audio and self.e_ref is not None:
                self.e_ref -= delta / 1000.0
        return float(delta)

    def obtener_deriva_hist(self):
        with self._deriva_lock:
            return list(self.deriva_hist)

    def reiniciar_grafica_deriva(self):
        with self._deriva_lock:
            self.deriva_hist.clear()
            self.deriva_hist.append(construir_muestra_deriva(0, 0.0, 0.0, 0.0))

    def registrar_muestra_deriva(self, muestra):
        with self._deriva_lock:
            m = dict(muestra)
            if self.deriva_hist and m["cmd"] <= self.deriva_hist[-1]["cmd"]:
                m["cmd"] = self.deriva_hist[-1]["cmd"] + 1
                m["etiqueta"] = f"#{m['cmd']}"
            self.deriva_hist.append(m)

    def _encolar_ia(self, ruta, contenido):
        try:
            self._io_q.put(("ia_save", (ruta, contenido)))
        except Exception:
            pass

    def periodo_efectivo(self):
        return 60.0 / (sanear_bpm(self.bpm) * sanear_velocidad(self.velocidad))

    def mantener_efectivo_s(self):
        p_ms = self.periodo_efectivo() * 1000.0
        ms = max(12.0, min(self.mantener_ms, p_ms * 0.30))
        return ms / 1000.0

    def cargar_teclado(self):
        if self.kb or self.dry_run:
            return
        try:
            import keyboard
        except ImportError:
            raise RuntimeError("Falta la librería 'keyboard'. Ejecuta crear_exe.bat o pip install keyboard.")
        self.kb = keyboard

    def desconectar_pad(self):
        """Suelta botones y desconecta el mando virtual Xbox para no interferir con otros juegos."""
        with self._pad_lock:
            pad = self.pad
            self.pad = None
            self.pad_mapa = None
            if pad is not None:
                try:
                    pad.reset()
                    pad.update()
                except Exception:
                    pass
        if pad is not None:
            del pad

    def _liberar_teclas_ventana_actual(self):
        if self.dry_run or self.modo_mando != "ventana":
            return
        try:
            hwnd, _, _ = self._buscar_ppsspp_fn()
            if hwnd:
                liberar_teclas_ventana(hwnd, self.teclas.values())
        except Exception:
            pass

    def _asegurar_pad(self):
        with self._pad_lock:
            if self.pad is not None and self.pad_mapa:
                return self.pad, self.pad_mapa
            try:
                import vgamepad as vg
            except ImportError:
                raise RuntimeError("Falta 'vgamepad'. Ejecuta crear_exe.bat (y verifica el driver ViGEmBus).")
            except Exception as e:
                msg = str(e)
                if "ViGEmClient.dll" in msg or "frozen" in msg:
                    raise RuntimeError(
                        "Falta ViGEmClient.dll dentro del .exe. Vuelve a compilar con el crear_exe.bat actualizado "
                        "(--collect-all vgamepad) o abre AutoFarm_Patapon.pyw."
                    )
                raise RuntimeError(f"No se pudo cargar 'vgamepad': {e}")
            try:
                pad = vg.VX360Gamepad()
            except Exception as e:
                raise RuntimeError(f"No se pudo crear el mando virtual: {e}. ¿Está instalado el driver ViGEmBus?")
            mapa = {
                "X": vg.XUSB_BUTTON.XUSB_GAMEPAD_X,
                "B": vg.XUSB_BUTTON.XUSB_GAMEPAD_B,
                "Y": vg.XUSB_BUTTON.XUSB_GAMEPAD_Y,
                "A": vg.XUSB_BUTTON.XUSB_GAMEPAD_A,
            }
            self.pad = pad
            self.pad_mapa = mapa
            return pad, mapa

    def configurar_mando(self, modo_mando=None, aislar_mando_juego=None):
        if modo_mando is not None:
            self.modo_mando = "ventana" if str(modo_mando).strip().lower() == "ventana" else "xbox"
        if aislar_mando_juego is not None:
            self.aislar_mando_juego = bool(aislar_mando_juego)
        if self.modo_mando == "ventana":
            self.desconectar_pad()
            if self._pausa_por_juego and self.pausado:
                self._pausa_por_juego = False
                self.pausado = False
                self.reanudar_cronometro()
                self._idx_log = len(self.desvios)
                self.estado = "farmeando"
                self.log(">>> Modo 'Solo ventana PPSSPP' activo: mando Xbox desconectado y ritmo reanudado.")
        elif not self.aislar_mando_juego and self._pausa_por_juego and self.pausado:
            self._pausa_por_juego = False
            self.pausado = False
            self.reanudar_cronometro()
            self._idx_log = len(self.desvios)
            self.estado = "farmeando"
            self.log(">>> Aislamiento desactivado: reanudando mando Xbox.")

    def _verificar_aislamiento_juego(self, ahora=None):
        """En modo Xbox, desconecta temporalmente el mando virtual si enfocas otro juego.
        También detiene el farming si PPSSPP se cierra completamente."""
        if self.dry_run:
            return
        if ahora is None:
            ahora = time.monotonic()
        if ahora - self._t_ult_check_juego < 0.45:
            return
        self._t_ult_check_juego = ahora

        # Verificar que PPSSPP siga abierto
        hwnd_ppsspp, _, _ = self._buscar_ppsspp_fn()
        if not hwnd_ppsspp and self.activo() and not self.pausado:
            self.stop.set()
            self.estado = "parado"
            self.desconectar_pad()
            self._liberar_teclas_ventana_actual()
            self.detener_cronometro()
            self.log("!!! PPSSPP se cerró. El auto-farm se ha detenido.")
            return

        if self.modo_mando != "xbox" or not self.aislar_mando_juego:
            return
        otro, exe_j, tit_j = self._detectar_otro_juego_fn()
        if otro is True and not self.pausado:
            self.pausado = True
            self._pausa_por_juego = True
            self.desconectar_pad()
            self.pausar_cronometro()
            self._limpiar_sensores_habilidad()
            self.estado = "en pausa (otro juego)"
            desc = exe_j or (tit_j[:28] if tit_j else "otro juego")
            self.log(f">>> Mando Xbox liberado temporalmente ({desc} en primer plano). Se reanudará al volver.")
        elif (otro is False) and self.pausado and self._pausa_por_juego:
            _, _, minz = self._buscar_ppsspp_fn()
            if minz:
                return
            self._pausa_por_juego = False
            self.pausado = False
            self.reanudar_cronometro()
            self._idx_log = len(self.desvios)
            self.estado = "farmeando"
            self.log(">>> Volviste de otro juego: mando Xbox reconectado y ritmo reanudado.")

    def _crear_golpe(self):
        if self.dry_run:
            return lambda n: None
        if self.modo_mando != "ventana":
            if not WIN:
                raise RuntimeError("El mando virtual solo funciona en Windows (usa --dry-run para probar el ritmo).")
            self.cargar_teclado()
            self._asegurar_pad()
        else:
            self.desconectar_pad()

        def golpe(n):
            if self.stop.is_set() or self.pausado:
                return
            mantener = self.mantener_efectivo_s()
            if self.modo_mando == "ventana":
                hwnd, _, minimizada = self._buscar_ppsspp_fn()
                if not hwnd or minimizada:
                    ahora_av = time.monotonic()
                    if ahora_av - self._t_ult_aviso_ventana >= 10.0:
                        self._t_ult_aviso_ventana = ahora_av
                        self.log(
                            "! Modo 'Solo ventana PPSSPP': PPSSPP está minimizado; restaura la ventana para enviar teclas."
                            if hwnd else "! Modo 'Solo ventana PPSSPP': abre PPSSPP para enviar los tambores."
                        )
                    return
                if self.stop.is_set() or self.pausado:
                    return
                tecla = self.teclas.get(n, TECLAS[n])
                if self._enviar_tecla_fn is enviar_tecla_ventana:
                    enviar_tecla_ventana(hwnd, tecla, mantener, sleep_fn=lambda d: esperar_duracion(d, self.stop))
                else:
                    self._enviar_tecla_fn(hwnd, tecla, mantener)
                return
            if not WIN:
                raise RuntimeError("El mando virtual solo funciona en Windows.")
            pad, mapa = self._asegurar_pad()
            b = mapa[BOTONES[n]]
            presionado = False
            try:
                with self._pad_lock:
                    if self.pad is not pad or self.stop.is_set() or self.pausado:
                        return
                    pad.press_button(button=b)
                    pad.update()
                    presionado = True
                esperar_duracion(mantener, self.stop)
            finally:
                if presionado:
                    with self._pad_lock:
                        if self.pad is pad:
                            try:
                                pad.release_button(button=b)
                                pad.update()
                            except Exception:
                                pass
        return golpe

    def primer_golpe(self):
        n = COMANDOS[self.secuencia[0]][0]
        return n, self.teclas[n]

    def activo(self):
        return self.hilo is not None and self.hilo.is_alive()

    def iniciar(self):
        if self.activo():
            return
        self.bpm = sanear_bpm(self.bpm)
        self.velocidad = sanear_velocidad(self.velocidad)
        self.fase_ms = sanear_fase(self.fase_ms)
        self._fase_inicial_ms = self.fase_ms
        golpe = self._crear_golpe()
        self.stop.clear()
        self.go.clear()
        self.pausado = False
        self._pausa_por_juego = False
        self._t_ult_check_juego = 0.0
        self._t_ult_aviso_ventana = 0.0
        self.comandos_hechos = 0
        self.slot_cola_idx = 0
        self.habilidades_subidas = 0
        self._ultimo_hab_cmd = 0
        self.progreso_cs_pct = 0.0
        self._ultimo_hab_prog_pct = 0.0
        self._fever_manual_perdido = False
        self.iniciar_cronometro()
        self.limpiar_progreso_hist(reiniciar=True)
        self.detector_hab.reiniciar()
        if not self.slots_cola:
            self.slots_cola = list(dict.fromkeys(self.secuencia)) or ["ataque"]
        self.desvios = []
        self._idx_deriva_desvios = 0
        self._ultima_corr_pll_ms = 0.0
        self._ultima_corr_ia_ms = 0.0
        self._resincro_tempo_pendiente_s = 0.0
        self._prox_obj_real_s = None
        self.reiniciar_stats_perfect()
        self.reiniciar_grafica_deriva()
        self.e_ref = None
        self.e_hist.clear()
        self.bpm_ema.reiniciar()
        self._id_est_aplicado = 0
        self._audio_fll_streak = 0
        self._autocal_aplicada = False
        self.audio_bpm_est = None
        self.e_ms = None
        self.audio = None
        self.audio_estado = "audio apagado"
        if self.usar_audio and not self.dry_run:
            a = AudioSync(self.log)
            a.p0 = self.periodo_efectivo()
            err = a.iniciar()
            if err:
                self.log("!!! " + err + "  (sigo sin audio)")
                self.audio_estado = "audio no disponible"
            else:
                self.audio = a
                self.audio_estado = "buscando compás..."
                self.log(f">>> Audio WASAPI conectado: {a.dispositivo_nombre} ({a.tasa} Hz, {a.canales} ch).")
        try:
            if self.ia_activa:
                self.ia.aplicar_memoria_inicial(self)
            if (self.ia_activa or self.detectar_habilidad) and WIN and not self.dry_run:
                self.vision.iniciar(beat_fn=lambda: self.tiempo_actual)
            self.hilo = threading.Thread(target=self._run, args=(golpe,), daemon=True)
            self.hilo.start()
        except Exception:
            if self.vision.activo:
                self.vision.detener()
            if self.audio is not None:
                self.audio.detener()
                self.audio = None
            self.desconectar_pad()
            self.detener_cronometro()
            raise

    def _limpiar_sensores_habilidad(self):
        if self.audio is not None:
            self.audio.limpiar_chimes()
        if hasattr(self, "vision") and self.vision is not None:
            self.vision.limpiar_banner()

    def registrar_evento_habilidad(self, estado, fuente, confianza, delta_prog, cmds_ventana, motivo, detalle):
        with self._skill_eventos_lock:
            self._hab_evt_id += 1
            self.skill_eventos.appendleft({
                "id": self._hab_evt_id,
                "hora": datetime.datetime.now().strftime("%H:%M:%S"),
                "cmd": int(self.comandos_hechos),
                "estado": estado,
                "fuente": fuente,
                "confianza_pct": int(round(float(confianza) * 100)),
                "umbral_pct": int(round(self.detector_hab.umbral_confianza * 100)),
                "delta_prog_pct": round(float(delta_prog), 1),
                "cmds_ventana": int(cmds_ventana),
                "min_cmds": int(self.detector_hab.min_cmds),
                "motivo": motivo,
                "detalle": detalle,
            })

    def obtener_skill_eventos(self):
        with self._skill_eventos_lock:
            return list(self.skill_eventos)

    def limpiar_skill_eventos(self):
        with self._skill_eventos_lock:
            self.skill_eventos.clear()

    def iniciar_cronometro(self):
        with self._crono_lock:
            self.crono_acum_s = 0.0
            self._crono_tramo_t0 = time.perf_counter()
            self.crono_ha_iniciado = True

    def pausar_cronometro(self):
        with self._crono_lock:
            if self._crono_tramo_t0 is not None:
                self.crono_acum_s += max(0.0, time.perf_counter() - self._crono_tramo_t0)
                self._crono_tramo_t0 = None

    def reanudar_cronometro(self):
        with self._crono_lock:
            if self._crono_tramo_t0 is None:
                self._crono_tramo_t0 = time.perf_counter()

    def detener_cronometro(self):
        self.pausar_cronometro()

    def obtener_tiempo_sesion_s(self):
        with self._crono_lock:
            extra = max(0.0, time.perf_counter() - self._crono_tramo_t0) if self._crono_tramo_t0 is not None else 0.0
            return self.crono_acum_s + extra

    def registrar_muestra_progreso(self, es_subida=False):
        t_s = round(max(0.0, self.obtener_tiempo_sesion_s()), 1)
        prog = round(max(0.0, min(100.0, float(self.progreso_cs_pct))), 1)
        cmd = int(self.comandos_hechos)
        with self._progreso_lock:
            prev = self.progreso_hist[-1] if self.progreso_hist else None
            t_mono = max(prev["t_s"], t_s) if prev else t_s
            dt_s = max(0.0, t_mono - prev["t_s"]) if prev else 0.0
            d_prog = prog - prev["prog"] if prev else 0.0
            reinicio_subida = bool(prev and prev.get("subida") and prog < prev["prog"])
            estancado = bool(
                prev and not es_subida and not reinicio_subida and prog < 100.0
                and (dt_s >= 1.5 or cmd > prev["cmd"]) and d_prog < 0.2
            )
            self.progreso_hist.append({
                "t_s": t_mono, "prog": prog, "cmd": cmd,
                "estancado": estancado, "subida": bool(es_subida),
            })

    def obtener_progreso_hist(self):
        with self._progreso_lock:
            return list(self.progreso_hist)

    def limpiar_progreso_hist(self, reiniciar=False):
        t_s = 0.0 if reiniciar else round(max(0.0, self.obtener_tiempo_sesion_s()), 1)
        prog = 0.0 if reiniciar else round(float(self.progreso_cs_pct), 1)
        cmd = 0 if reiniciar else int(self.comandos_hechos)
        with self._progreso_lock:
            self.progreso_hist.clear()
            self.progreso_hist.append({
                "t_s": t_s, "prog": prog, "cmd": cmd,
                "estancado": False, "subida": False,
            })

    def evaluar_tendencia_progreso(self):
        pts = self.obtener_progreso_hist()
        if len(pts) < 2:
            if self.pausado:
                return ("pausado", "En pausa", 0.0, 0)
            return ("inicial", "Esperando datos", 0.0, 0)
        estancs = sum(1 for p in pts if p["estancado"])
        tramo = pts
        for idx_p in range(len(pts) - 1, 0, -1):
            if pts[idx_p]["prog"] < pts[idx_p - 1]["prog"]:
                tramo = pts[idx_p:]
                break
        if len(tramo) < 2:
            tramo = pts[-2:]
        span_min = max(0.05, (tramo[-1]["t_s"] - tramo[0]["t_s"]) / 60.0)
        delta_tot = max(0.0, tramo[-1]["prog"] - tramo[0]["prog"])
        ritmo = round(delta_tot / span_min, 1)
        if self.pausado:
            return ("pausado", "En pausa", ritmo, estancs)
        win = tramo[-4:]
        w_delta = max(0.0, win[-1]["prog"] - win[0]["prog"])
        if any(p["estancado"] for p in tramo[-2:]) or (len(tramo) >= 3 and w_delta < 0.3 and tramo[-1]["prog"] < 100.0):
            return ("estancado", "Estancamiento detectado", ritmo, estancs)
        return ("lineal", "Ritmo lineal", ritmo, estancs)

    def procesar_subida_habilidad(self, fuente="manual", confianza=1.0, progreso_real=True):
        cmds_ventana = max(0, self.comandos_hechos - self._ultimo_hab_cmd)
        min_cmds = self.detector_hab.min_cmds
        delta_prog = round(max(0.0, self.progreso_cs_pct - self._ultimo_hab_prog_pct), 1)
        if not progreso_real:
            delta_prog = 0.0
        elif fuente != "manual" and delta_prog < 1.5:
            delta_prog = round(max(1.5, cmds_ventana * 2.4), 1)

        if fuente != "manual":
            if fuente == "prueba" and (not self.activo() or self.estado != "farmeando"):
                msg_b = f"La misión está en «{self.estado}» (requiere farmeo activo)."
                self.registrar_evento_habilidad("bloqueado", fuente, 0.0, delta_prog, cmds_ventana, "mision_inactiva", msg_b)
                self.log(f"! Simulación bloqueada: {msg_b}")
                return "ignorado"
            if cmds_ventana < min_cmds:
                msg_b = f"Ventana mínima insuficiente ({cmds_ventana}/{min_cmds} cmd)."
                self.registrar_evento_habilidad("bloqueado", fuente, float(confianza), delta_prog, cmds_ventana, "ventana_comandos", msg_b)
                self.log(f"! Subida ignorada ({fuente}): {msg_b}")
                return "ignorado"
            if not progreso_real:
                msg_b = f"Sin progreso real de habilidad (+{delta_prog:.1f}% < 1.5%)."
                self.registrar_evento_habilidad("bloqueado", fuente, float(confianza), delta_prog, cmds_ventana, "sin_progreso_real", msg_b)
                self.log(f"! Subida ignorada ({fuente}): {msg_b}")
                return "ignorado"
            if float(confianza) < self.detector_hab.umbral_confianza:
                msg_b = f"Confianza insuficiente ({float(confianza):.0%} < {self.detector_hab.umbral_confianza:.0%})."
                self.registrar_evento_habilidad("bloqueado", fuente, float(confianza), delta_prog, cmds_ventana, "baja_confianza", msg_b)
                self.log(f"! Subida ignorada ({fuente}): {msg_b}")
                return "ignorado"

        self.habilidades_subidas += 1
        self._ultimo_hab_cmd = self.comandos_hechos
        self.detector_hab.ultimo_evento_cmd = self._ultimo_hab_cmd
        self.detector_hab.ultimo_evento_t = time.perf_counter()
        self._limpiar_sensores_habilidad()
        self.registrar_muestra_progreso(es_subida=True)
        if self.sonido_fever and not self.dry_run:
            tocar_tono_fever("habilidad")
        cola_cmds = self.slots_cola or list(dict.fromkeys(self.secuencia)) or ["ataque"]
        idx = min(self.slot_cola_idx, len(cola_cmds) - 1)
        prev_cmd = cola_cmds[idx]
        accion = self.accion_habilidad
        conf_txt = f" · {float(confianza):.0%}" if fuente != "manual" else ""
        self.registrar_evento_habilidad(
            "validado", fuente, float(confianza), delta_prog, cmds_ventana, "ok",
            f"Validado ({accion}) tras {cmds_ventana} cmd (+{delta_prog:.1f}% CS)."
        )
        self._csv("habilidad_subida", f"fuente={fuente};conf={confianza:.2f};delta={delta_prog:.1f};accion={accion};cmd={prev_cmd}")

        if accion == "siguiente":
            if idx + 1 < len(cola_cmds):
                self.slot_cola_idx = idx + 1
                self.progreso_cs_pct = 0.0
                self._ultimo_hab_prog_pct = 0.0
                nuevo_cmd = cola_cmds[self.slot_cola_idx]
                self.log(f">>> ¡SUBIDA DE HABILIDAD ({fuente}{conf_txt})! Cambiando de {prev_cmd.upper()} -> {nuevo_cmd.upper()} sin cortar el Fever.")
                res_accion = "continuar"
            else:
                nuevo_cmd = None
                self._ultimo_hab_prog_pct = self.progreso_cs_pct
                self.pausado = True
                self.pausar_cronometro()
                self.estado = "en pausa"
                self.log(f">>> ¡SUBIDA DE HABILIDAD ({fuente}{conf_txt})! Todas las habilidades de la cola completadas ({prev_cmd.upper()}). Auto-farm en pausa.")
                res_accion = "pausar"
        elif accion == "detener":
            nuevo_cmd = None
            self.progreso_cs_pct = 0.0
            self._ultimo_hab_prog_pct = 0.0
            self.pausado = True
            self.detener_cronometro()
            self.estado = "parado"
            self.stop.set()
            self.go.set()
            self.log(f">>> ¡SUBIDA DE HABILIDAD ({fuente}{conf_txt})! Auto-farm detenido automáticamente.")
            res_accion = "detener"
        elif accion == "avisar":
            nuevo_cmd = None
            self._ultimo_hab_prog_pct = self.progreso_cs_pct
            self.log(f">>> ¡SUBIDA DE HABILIDAD ({fuente}{conf_txt})! Aviso emitido (el farm continúa).")
            res_accion = "continuar"
        else:
            nuevo_cmd = None
            self._ultimo_hab_prog_pct = self.progreso_cs_pct
            self.pausado = True
            self.pausar_cronometro()
            self.estado = "en pausa"
            self.log(f">>> ¡SUBIDA DE HABILIDAD ({fuente}{conf_txt})! Auto-farm en pausa para revisar en PPSSPP.")
            res_accion = "pausar"

        if self.notif_windows and not self.dry_run:
            tit_w, msg_w = construir_notificacion_habilidad(
                fuente=fuente,
                confianza=confianza,
                prev_cmd=prev_cmd,
                accion=accion,
                nuevo_cmd=nuevo_cmd,
                cmds_ventana=cmds_ventana,
                delta_prog=delta_prog,
                crono_s=self.obtener_tiempo_sesion_s(),
                habilidades_subidas=self.habilidades_subidas,
            )
            self.notificador.enviar(tit_w, msg_w)

        return res_accion

    def probar_notificacion_windows(self):
        cola_cmds = self.slots_cola or list(dict.fromkeys(self.secuencia)) or ["ataque"]
        idx = min(self.slot_cola_idx, len(cola_cmds) - 1) if cola_cmds else 0
        cmd_act = cola_cmds[idx] if cola_cmds else "ataque"
        nuevo_cmd = cola_cmds[idx + 1] if (self.accion_habilidad == "siguiente" and idx + 1 < len(cola_cmds)) else None
        tit, msg = construir_notificacion_habilidad(
            fuente="prueba",
            confianza=0.95,
            prev_cmd=cmd_act,
            accion=self.accion_habilidad,
            nuevo_cmd=nuevo_cmd,
            cmds_ventana=max(self.detector_hab.min_cmds, self.comandos_hechos - self._ultimo_hab_cmd),
            delta_prog=max(12.0, self.progreso_cs_pct),
            crono_s=self.obtener_tiempo_sesion_s(),
            habilidades_subidas=max(1, self.habilidades_subidas + 1),
        )
        self.notificador.enviar(tit, msg)
        self.log(f">>> Notificación de Windows de prueba enviada: {tit}")

    def activar_audio(self, activo):
        self.usar_audio = bool(activo)
        if not self.usar_audio:
            if self.audio is not None:
                self.audio.detener()
                self.audio = None
            self.audio_estado = "audio apagado"
            self.audio_bpm_est = None
            self.e_ms = None
            return
        if self.activo() and not self.dry_run and self.audio is None:
            a = AudioSync(self.log)
            a.p0 = self.periodo_efectivo()
            err = a.iniciar()
            if err:
                self.log("!!! " + err + "  (sigo sin audio)")
                self.audio_estado = "audio no disponible"
            else:
                self.audio = a
                self.e_hist.clear()
                self._id_est_aplicado = 0
                self._audio_fll_streak = 0
                self.audio_estado = "buscando compás..."
                self.log(f">>> Audio WASAPI activado en caliente: {a.dispositivo_nombre} ({a.tasa} Hz).")

    def activar_ia(self, activa):
        self.ia_activa = bool(activa)
        if not self.ia_activa:
            if not self.detectar_habilidad and self.vision.activo:
                self.vision.detener()
        elif self.activo() and WIN and not self.dry_run and not self.vision.activo:
            self.vision.iniciar(beat_fn=lambda: self.tiempo_actual)

    def activar_detectar_habilidad(self, activo, accion=None):
        self.detectar_habilidad = bool(activo)
        if accion is not None:
            self.accion_habilidad = accion
        if not self.detectar_habilidad:
            self._limpiar_sensores_habilidad()
            if not self.ia_activa and self.vision.activo:
                self.vision.detener()
        elif self.activo() and WIN and not self.dry_run and not self.vision.activo:
            self.vision.iniciar(beat_fn=lambda: self.tiempo_actual)

    def detener(self):
        self.stop.set()
        self.go.set()
        self._pausa_por_juego = False
        self.desconectar_pad()
        self._liberar_teclas_ventana_actual()
        # Forzar guardado de memoria IA al parar
        try:
            self.ia.forzar_guardado()
        except Exception:
            pass

    def cerrar_recursos(self):
        """Detiene hilos, guarda estado pendiente y libera hooks, mando virtual y notificador."""
        self.detener()
        if self.hilo is not None and self.hilo.is_alive():
            try:
                self.hilo.join(timeout=0.8)
            except Exception:
                pass
        if self.kb is not None:
            try:
                self.kb.unhook_all_hotkeys()
            except Exception:
                pass
        try:
            self.ia.forzar_guardado()
        except Exception:
            pass
        if self._io_hilo is not None and self._io_hilo.is_alive():
            try:
                self._io_q.put(None)
                self._io_hilo.join(timeout=0.8)
            except Exception:
                pass
        try:
            self.notificador.cerrar()
        except Exception:
            pass
        self.desconectar_pad()
        self._liberar_teclas_ventana_actual()

    def alternar_pausa(self):
        if not self.activo():
            return
        if self.estado.startswith(("esperando", "tocando")):
            self.go.set()
            return
        self._pausa_por_juego = False
        self.pausado = not self.pausado
        self.estado = "en pausa" if self.pausado else "farmeando"
        if self.pausado:
            self.desconectar_pad()
            self._liberar_teclas_ventana_actual()
            self.pausar_cronometro()
        else:
            self.reanudar_cronometro()
        self._limpiar_sensores_habilidad()
        if not self.pausado:
            self._idx_log = len(self.desvios)
        if self.pausado and self.modo_mando == "xbox":
            self.log(">>> EN PAUSA (mando Xbox desconectado; el ritmo se mantiene)")
        else:
            self.log(">>> EN PAUSA (el ritmo se mantiene)" if self.pausado else ">>> REANUDADO")

    def probar(self):
        golpe = self._crear_golpe()
        modo_txt = ("teclas directas a ventana PPSSPP (sin mando Xbox)"
                    if self.modo_mando == "ventana" else "mando virtual Xbox 360 en PPSSPP")
        self.log(f"Probando {modo_txt}: Pata, Pon, Chaka, Don (1 s entre cada uno)...")
        try:
            for n in ("pata", "pon", "chaka", "don"):
                golpe(n)
                self.log(f"  {n.upper()} enviado")
                time.sleep(1)
        finally:
            if not self.activo():
                self.desconectar_pad()

    def _io_worker(self):
        configurar_prioridad_hilo(-2)
        while True:
            item = self._io_q.get()
            if item is None:
                break
            tipo, payload = item
            try:
                if tipo == "reg":
                    hora, t, cmds, evento, fase, bpm, vel, detalle = payload
                    ruta = os.path.join(base_dir(), "registro_autofarm.csv")
                    nuevo = not os.path.exists(ruta)
                    with open(ruta, "a", encoding="utf-8") as fh:
                        if nuevo:
                            fh.write("hora,t_s,comandos,evento,fase_ms,bpm,velocidad,detalle\n")
                        fh.write(f"{hora},{t:.1f},{cmds},{evento},{fase:+.1f},{bpm:.3f},{vel:.2f}x,{detalle}\n")
                elif tipo == "golpes" and payload:
                    ruta = os.path.join(base_dir(), "golpes_autofarm.csv")
                    nuevo = not os.path.exists(ruta)
                    with open(ruta, "a", encoding="utf-8") as fh:
                        if nuevo:
                            fh.write("epoch_s,golpe,imprecision_ms,fase_ms,bpm,velocidad\n")
                        for t, n, d, fa, b, vel in payload:
                            fh.write(f"{t:.4f},{n},{d},{fa},{b:.3f},{vel:.2f}x\n")
                elif tipo == "ia_save":
                    ruta_ia, contenido = payload
                    with open(ruta_ia, "w", encoding="utf-8") as fh:
                        fh.write(contenido)
            except Exception:
                pass

    def _csv(self, evento, detalle=""):
        if self.dry_run:
            return
        try:
            t = time.perf_counter() - self.t_inicio if self.t_inicio else 0.0
            hora = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}"
            self._io_q.put(("reg", (hora, t, self.comandos_hechos, evento, self.fase_ms, self.bpm, self.velocidad, detalle)))
        except Exception:
            pass

    def _volcar_golpes(self):
        if self.dry_run:
            return
        try:
            if not self.golpes_buf:
                return
            lote = self.golpes_buf
            self.golpes_buf = []
            self._io_q.put(("golpes", lote))
        except Exception:
            pass

    def _sincronizar(self):
        if self.inicio == "ya" or self.dry_run:
            return time.perf_counter(), 0
        self.cargar_teclado()
        n, tecla = self.primer_golpe()
        teclas = {str(v).strip().lower() for v in self.teclas.values() if str(v).strip()}
        p = self.periodo_efectivo()
        ncmd = max(1, int(self.inicio_comandos))
        tomas = []
        teclas_abajo = set()
        vio_up = [False]
        ev = threading.Event()

        def cb(e):
            nom_k = str(getattr(e, "name", "") or "").strip().lower()
            ev_t = getattr(e, "event_type", "")
            if ev_t == "up":
                vio_up[0] = True
                teclas_abajo.discard(nom_k)
                return
            if ev_t == "down" and nom_k in teclas:
                if vio_up[0] and nom_k in teclas_abajo:
                    return
                teclas_abajo.add(nom_k)
                t = time.perf_counter()
                if tomas and nom_k == tomas[-1][1] and t - tomas[-1][0] < min(0.15, 0.4 * p):
                    return
                tomas.append((t, nom_k))
                if self.audio is not None:
                    self.audio.registrar_hit(t)
                ev.set()

        h = self.kb.hook(cb)
        self.estado = f"esperando tu primer golpe ({n.upper()} = tecla {tecla.upper()})"
        self.log(f"Toca TÚ los primeros {ncmd} comando(s) en PPSSPP (vel {self.velocidad:.2f}x), empezando por {n.upper()} "
                 f"(tecla {tecla.upper()}). Yo sigo después.")
        try:
            while not self.stop.is_set():
                if ev.wait(0.05):
                    break
                if self.go.is_set():
                    return time.perf_counter(), 0
            else:
                return None, 0
            t_first = tomas[0][0]
            ventana = t_first + (self.tiempos_por_ciclo * (ncmd - 1) + 3.6) * p
            self.estado = "tocando tus primeros comandos..."
            while time.perf_counter() < ventana and not self.stop.is_set():
                time.sleep(0.01)
        finally:
            self.kb.unhook(h)
            self._liberar_teclas_ventana_actual()
        if self.stop.is_set():
            return None, 0
        ofs = []
        for t, _ in tomas:
            if t > ventana:
                continue
            k = round((t - t_first) / p)
            if k % self.tiempos_por_ciclo < 4:
                ofs.append(t - k * p)
        if not ofs:
            return time.perf_counter(), 0
        med = sorted(ofs)[len(ofs) // 2]
        buenos = [o for o in ofs if abs(o - med) < 0.100] or ofs
        ancla = sum(buenos) / len(buenos)
        sd = (sum((o - ancla) ** 2 for o in buenos) / len(buenos)) ** 0.5 * 1000
        self.log(f"Detecté {len(buenos)} golpes tuyos: tu ritmo varió ±{sd:.0f} ms; el error del inicio queda en "
                 f"≈ ±{sd / max(1, len(buenos)) ** 0.5:.0f} ms (con 1 solo golpe sería ±{sd:.0f} ms).")
        if self.audio is not None and self.audio.activo:
            try:
                est_ini = self.audio.estimar(p, ancho=0.035, ventana=10.0, minimo=8)
            except Exception:
                est_ini = None
            if est_ini and est_ini.get("conf", 0.0) >= 0.32:
                vel = sanear_velocidad(self.velocidad)
                autocal = calcular_autocalibracion_inicio(
                    inicio_modo="tecla",
                    obj_real=ancla,
                    est=est_ini,
                    vel=vel,
                    bpm_actual=self.bpm,
                    bpm_base=self.bpm,
                    auto_bpm=self.auto_bpm,
                )
                if autocal:
                    self.bpm_ema.actualizar(autocal["bpm_medido"], conf=est_ini["conf"], vel=vel)
                    if autocal["bpm_calibrado"] is not None:
                        self.bpm = autocal["bpm_calibrado"]
                        self.B0 = self.bpm
                        self.audio.p0 = self.periodo_efectivo()
                    lat_s = autocal["err_ms"] / 1000.0
                    if abs(lat_s) <= 0.045:
                        ancla += lat_s * 0.30
                        self.e_ref = self._envolver_fase(lat_s * 0.70, est_ini["periodo"])
                    self._autocal_aplicada = True
                    self.log(f">>> Auto-calibración automática: {self.bpm:.3f} BPM · latencia inicio {autocal['err_ms']:+.0f} ms ({vel:g}x).")
                    self._csv("autocal_ini", f"bpm={self.bpm:.3f};err_ms={autocal['err_ms']:+.1f};conf={est_ini['conf']:.2f}")
        self._csv("ancla", f"golpes={len(buenos)};sd_ms={sd:.0f}")
        return ancla, ncmd

    @staticmethod
    def _envolver_fase(err, periodo):
        if periodo <= 0:
            return err
        return ((err + 0.5 * periodo) % periodo) - 0.5 * periodo

    def _audio_ok(self):
        return (self.audio is not None and self.e_ref is not None and self.e_ms is not None
                and self.audio_estado.startswith("bloqueado"))

    def _pll(self, obj_real):
        a = self.audio
        if a is None:
            return 0.0
        est = a.ultimo
        ahora = time.perf_counter()
        if est is None:
            self.audio_estado = "buscando compás..."
            self.audio_bpm_est = None
            self.e_ms = None
            return 0.0
        if ahora - est["t"] > 10.0 or est["conf"] < 0.28 or (est["conf"] < 0.34 and est.get("n", 0) < 14):
            self.audio_estado = "señal débil (sigo con mi ritmo)"
            self.audio_bpm_est = None
            self._audio_fll_streak = 0
            self.e_ms = None
            return 0.0
        P = est["periodo"]
        B = est["fase"] + round((obj_real - est["fase"]) / P) * P
        e = B - obj_real
        self.e_ms = e * 1000.0
        self.audio_estado = f"bloqueado (confianza {est['conf']:.2f})"
        vel = sanear_velocidad(self.velocidad)
        bpm_inst = 60.0 / (P * vel)
        if est["id"] == self._id_est_aplicado:
            if self.bpm_ema.bpm_ema is not None:
                self.audio_bpm_est = round(self.bpm_ema.bpm_ema, 3)
            else:
                self.audio_bpm_est = round(bpm_inst, 3)
            return 0.0
        self._id_est_aplicado = est["id"]
        res_ema = self.bpm_ema.actualizar(bpm_inst, conf=est["conf"], vel=vel, ahora=ahora)
        bpm_medido = res_ema["bpm_ema"] if res_ema else round(bpm_inst, 3)
        self.audio_bpm_est = bpm_medido
        self.e_hist.append((ahora, e))

        # Auto-calibración automática integrada al recibir el primer compás WASAPI fiable
        if not self._autocal_aplicada and self.e_ref is None and est["conf"] >= 0.34:
            autocal = calcular_autocalibracion_inicio(
                inicio_modo=self.inicio,
                obj_real=obj_real,
                est=est,
                vel=vel,
                bpm_actual=self.bpm,
                bpm_base=self.B0,
                auto_bpm=self.auto_bpm,
                ahora=ahora,
            )
            self._autocal_aplicada = True
            if autocal:
                if autocal["bpm_calibrado"] is not None:
                    self._poner_bpm(autocal["bpm_calibrado"], "autocal")
                    self.B0 = self.bpm
                if self.inicio == "ya" and autocal["e_ref_obj"] is not None:
                    self.e_ref = autocal["e_ref_obj"]
                    corr_ini = autocal["offset_objetivo_s"]
                    self.log(f">>> Auto-calibración automática: {self.bpm:.3f} BPM · compás alineado ({autocal['err_ms']:+.0f} ms en {vel:g}x).")
                    self._csv("autocal_ya", f"bpm={self.bpm:.3f};err_ms={autocal['err_ms']:+.1f};conf={est['conf']:.2f}")
                    self._ultima_corr_pll_ms = round(corr_ini * 1000.0, 2)
                    return corr_ini
                elif autocal["bpm_calibrado"] is not None:
                    self.log(f">>> Auto-calibración automática: BPM ajustado a {self.bpm:.3f} ({vel:g}x).")

        if self.auto_bpm and est["conf"] >= 0.30 and abs(bpm_medido - self.B0) <= 4.5:
            self._audio_fll_streak += 1
            if self._audio_fll_streak >= 2:
                ganancia_fll = 0.45 if (vel >= 2.5 and est["conf"] >= 0.38) else 0.36
                paso = max(-0.080, min(0.080, ganancia_fll * (bpm_medido - self.bpm)))
                if abs(paso) >= 0.002:
                    self._poner_bpm(self.bpm + paso, "audio")
        else:
            self._audio_fll_streak = 0
        if self.e_ref is None:
            if len(self.e_hist) >= 4:
                ult = [v for _, v in list(self.e_hist)[-4:]]
                base = ult[0]
                vals = sorted(base + self._envolver_fase(v - base, P) for v in ult)
                self.e_ref = self._envolver_fase(vals[len(vals) // 2], P)
                self.log(f">>> Referencia de audio fijada ({self.e_ref * 1000:+.0f} ms): WASAPI bloqueado, la IA mantiene compás y BPM sola.")
                self._csv("ref_audio", f"{self.e_ref * 1000:+.1f}ms")
            return 0.0
        err = self._envolver_fase(e - self.e_ref, P)
        if abs(err) > 0.120:
            self._ultima_corr_pll_ms = 0.0
            return 0.0
        if abs(err) <= 0.0004:
            self._ultima_corr_pll_ms = 0.0
            return 0.0
        if abs(err) <= 0.055:
            lim = 0.012 if vel >= 2.5 else 0.010
            gain = 0.76 if vel >= 2.5 else 0.70
            corr_s = max(-lim, min(lim, gain * err))
        else:
            lim = 0.014 if vel >= 2.5 else 0.012
            corr_s = max(-lim, min(lim, 0.48 * err))
        self._ultima_corr_pll_ms = round(corr_s * 1000.0, 2)
        return corr_s

    def _t_rel(self, t_abs):
        return t_abs - self.t_inicio

    def _offset_bpm_ms(self, t_rel):
        total = 0.0
        segs = self.bpm_segs
        for i, (t0, b) in enumerate(segs):
            fin = segs[i + 1][0] if i + 1 < len(segs) else t_rel
            dur = max(0.0, min(fin, t_rel) - t0)
            total += (self.B0 / b - 1.0) * dur
        return total * 1000.0

    @staticmethod
    def _regresion(pts):
        n = len(pts)
        mt = sum(p[0] for p in pts) / n
        mg = sum(p[1] for p in pts) / n
        sxx = sum((p[0] - mt) ** 2 for p in pts)
        if sxx == 0:
            return None
        pend = sum((p[0] - mt) * (p[1] - mg) for p in pts) / sxx
        inter = mg - pend * mt
        res = [p[1] - (inter + pend * p[0]) for p in pts]
        sst = sum((p[1] - mg) ** 2 for p in pts)
        r2 = 1 - sum(r * r for r in res) / sst if sst > 0 else 1.0
        desv = (sum(r * r for r in res) / n) ** 0.5
        return pend, inter, r2, desv

    @classmethod
    def _regresion_robusta(cls, pts):
        reg = cls._regresion(pts)
        if not reg or len(pts) < 6:
            return reg
        pend, inter, _, _ = reg
        res = [abs(p[1] - (inter + pend * p[0])) for p in pts]
        mad = sorted(res)[len(res) // 2]
        umbral = max(5.5, 2.2 * mad)
        filtrados = [p for p, r in zip(pts, res) if r <= umbral]
        if len(filtrados) >= max(4, len(pts) // 2) and len(filtrados) < len(pts):
            reg2 = cls._regresion(filtrados)
            if reg2:
                return reg2
        return reg

    def _bpm_equilibrio(self, pts):
        ajustes = [p for p in pts if p[2] == "ajuste"]
        vel = sanear_velocidad(self.velocidad)
        if len(ajustes) >= 2:
            usar = ajustes
            if (usar[-1][0] - usar[0][0]) * vel < 30:
                return None
        elif len(ajustes) == 1 and ajustes[0][0] * vel >= 90:
            usar = [p for p in pts if p[2] == "inicio"] + ajustes
        else:
            return None
        r = self._regresion(usar)
        if not r:
            return None
        b = round(self.B0 / (1.0 + r[0] / 1000.0), 3)
        if abs(b - self.B0) > 0.6:
            return None
        return b

    def _poner_bpm(self, nuevo, origen):
        self.bpm = sanear_bpm(nuevo, self.bpm)
        self.bpm_segs.append((time.perf_counter() - self.t_inicio, self.bpm))
        self.ia._comp_acum_ms = 0.0
        if self.audio is not None:
            self.audio.p0 = self.periodo_efectivo()
        ult_log = getattr(self, "_ult_bpm_log", None)
        if origen != "audio" or ult_log is None or abs(self.bpm - ult_log) >= 0.012:
            self._ult_bpm_log = self.bpm
            self.log(f">>> BPM {origen}: {self.bpm:.3f}")
        self._csv("bpm_" + origen, f"{self.bpm:.3f}")

    def set_velocidad(self, nueva):
        previa = self.velocidad
        self.velocidad = sanear_velocidad(nueva, self.velocidad)
        if abs(self.velocidad - previa) > 0.01:
            self.e_ref = None
            self._audio_fll_streak = 0
            self.e_hist.clear()
            self.bpm_ema.reiniciar()
            self.ia._comp_acum_ms = 0.0
            self.ia._fase_acum_ia_ms = 0.0
            p_vel = self.ia.perfil(self.velocidad)
            self.ia._tendencia_ms_s = float(p_vel.get("tendencia_ms_s", 0.0) or 0.0) if p_vel else 0.0
        if self.audio is not None:
            self.audio.p0 = self.periodo_efectivo()
        if self.activo():
            self.log(f">>> Velocidad PPSSPP: {self.velocidad:.2f}x ({self.bpm * self.velocidad:.1f} BPM efectivos)")
            self._csv("velocidad", f"{self.velocidad:.2f}x")

    def mover_fase(self, ms):
        nueva = sanear_fase(self.fase_ms + ms, self.fase_ms)
        delta = nueva - self.fase_ms
        self.fase_ms = nueva
        if self.e_ref is not None and delta != 0:
            self.e_ref -= delta / 1000.0
        if self.activo() and self.t_alineado is not None:
            ahora = time.perf_counter()
            if self.ev_activo and ahora - self.t_ultimo_click > 15:
                self._cerrar_evento(False)
            if not self.ev_activo:
                self.ev_activo = True
                self.ev_D = 0.0
                if not self._perdido_marcado:
                    self._registrar_aguante(ahora - self.t_alineado)
                self._perdido_marcado = False
            self.ev_D += ms
            self.t_ultimo_click = ahora
            self._csv("fase", f"{ms:+.0f}")
        self.log(f">>> Fase: {self.fase_ms:+.0f} ms")
        sug = self.bpm_sugerido()
        if sug:
            if self.auto_bpm:
                self.log(f"    BPM sugerido: {sug:.3f} (se aplica solo cuando dejas de ajustar unos segundos)")
            else:
                self.log(f"    BPM sugerido: {sug:.3f} (botón 'Aplicar BPM sugerido')")

    def mover_bpm(self, d):
        self._poner_bpm(self.bpm + d, "manual")

    def _reiniciar_referencia(self):
        self.t_alineado = time.perf_counter()
        self.ev_activo = False
        self.ev_D = 0.0
        self.t_ultimo_click = None
        self.B0 = self.bpm
        self.bpm_segs = [(0.0, self.bpm)]
        self.pts = [(0.0, self.fase_ms, "inicio")]

    def bpm_sugerido(self):
        if self._audio_ok():
            return None
        pts = list(self.pts)
        if self.ev_activo and self.t_ultimo_click is not None:
            t_fin = self._t_rel(self.t_ultimo_click)
            pts.append((t_fin, self.fase_ms + self._offset_bpm_ms(t_fin), "ajuste"))
        b = self._bpm_equilibrio(pts)
        if b is None or abs(b - self.bpm) < 0.001:
            return None
        return b

    def _cerrar_evento(self, aplicar):
        if not self.ev_activo:
            return
        if self.t_ultimo_click is not None:
            t_fin = self._t_rel(self.t_ultimo_click)
            self.pts.append((t_fin, self.fase_ms + self._offset_bpm_ms(t_fin), "ajuste"))
            self._csv("ajuste_cerrado", f"D={self.ev_D:+.0f}ms")
        if aplicar and not self._audio_ok():
            sug = self._bpm_equilibrio(self.pts)
            if sug is not None and abs(sug - self.bpm) >= 0.001:
                self._poner_bpm(sug, "auto")
        if self.t_ultimo_click is not None:
            self.t_alineado = self.t_ultimo_click
        self.ev_activo = False
        self.ev_D = 0.0

    def aplicar_bpm_sugerido(self):
        sug = self.bpm_sugerido()
        if not sug:
            self.log("Aún no hay sugerencia: cuando pierdas el Fever, mueve la fase (±2 / ±10) hasta recuperarlo. "
                     "Hace falta al menos un ajuste después de 90 s de farmeo, o dos ajustes separados por 30 s.")
            return False
        if self.ev_activo:
            self._cerrar_evento(True)
        else:
            self._poner_bpm(sug, "manual")
        return True

    def resumen_deriva(self):
        if self.e_hist:
            vals = [e for _, e in self.e_hist]
            ref = self.e_ref if self.e_ref is not None else sum(vals) / len(vals)
            dev = [abs(v - ref) * 1000 for v in vals]
            self.log(f"=== AUDIO: {len(vals)} mediciones, desvío medio respecto a la referencia "
                     f"{sum(dev) / len(dev):.1f} ms (máx {max(dev):.1f} ms) ===")
        ajustes = [p for p in self.pts if p[2] == "ajuste"]
        if len(self.pts) < 2 or not ajustes:
            self.log("Resumen de deriva: aún no hay ajustes de fase. Cuando pierdas el Fever, mueve la fase "
                     "hasta recuperarlo y vuelve a pulsar este botón.")
            return
        usar = ajustes if len(ajustes) >= 2 else [p for p in self.pts if p[2] == "inicio"] + ajustes
        r = self._regresion(usar)
        self.log(f"=== RESUMEN DE DERIVA ({len(ajustes)} ajustes en {(ajustes[-1][0]) / 60:.1f} min) ===")
        for t, g, _ in ajustes:
            self.log(f"  a los {t / 60:5.1f} min el ritmo necesitaba {g:+.0f} ms respecto al inicio")
        if not r:
            self.log("  Faltan datos para estimar la tendencia.")
            return
        pend, _, r2, desv = r
        b = self.B0 / (1.0 + pend / 1000.0)
        self.log(f"  Deriva: {pend:+.3f} ms por segundo ({pend * 60:+.1f} ms por minuto)")
        self.log(f"  BPM de equilibrio estimado: {b:.3f} (ahora: {self.bpm:.3f})")
        if len(usar) >= 3:
            if r2 >= 0.9:
                self.log(f"  La deriva es REGULAR (r²={r2:.2f}): el BPM automático la compensa.")
            elif self.usar_audio:
                self.log(f"  La deriva es IRREGULAR (r²={r2:.2f}, desviación {desv:.0f} ms): WASAPI está activado ({self.audio_estado}); "
                         "revisa en PPSSPP: VSync desactivado, 60 fps o velocidad alternativa fija (no 0%).")
            else:
                self.log(f"  La deriva es IRREGULAR (r²={r2:.2f}, desviación {desv:.0f} ms): activa 'Sincronizar con el audio del juego' "
                         "o revisa en PPSSPP: VSync desactivado, 60 fps o velocidad alternativa fija.")
        self._csv("resumen", f"pend={pend:+.3f}ms/s;bpm_eq={b:.3f}")

    def aguante_actual(self):
        return self.aguante_hist[-1] if self.aguante_hist else None

    def fraccion_aguante(self):
        a = self.aguante_actual()
        if not a or self.t_alineado is None:
            return None
        return (time.perf_counter() - self.t_alineado) / a

    def _registrar_aguante(self, segundos):
        if segundos >= 30:
            self.aguante_hist.append(round(segundos, 1))
            del self.aguante_hist[:-5]

    def marcar_fever_perdido(self):
        self._fever_manual_perdido = True
        with self._perfect_lock:
            self.perfect_consecutivos = 0
            self.perfect_post_resincro = 0
        with self._deriva_lock:
            last_c = self.deriva_hist[-1]["cmd"] if self.deriva_hist else self.comandos_hechos
        pt = max(self.comandos_hechos + 1, last_c + 1)
        self.registrar_muestra_deriva({
            "cmd": pt,
            "etiqueta": f"#{pt}",
            "deriva_ms": 14.5,
            "correccion_ms": -6.0 if self.ia_activa else 0.0,
            "estabilidad_pct": 54,
        })
        if self.activo():
            self.registrar_muestra_progreso(es_subida=False)
        if self.sonido_fever and not self.dry_run:
            tocar_tono_fever("perdido")
        if self.activo() and self.t_alineado is not None:
            seg = time.perf_counter() - self.t_alineado
            self._registrar_aguante(seg)
            self._perdido_marcado = True
            racha_prev = self.ia.racha_actual
            self.ia.registrar_episodio(self.velocidad, "manual_perdido", racha_prev, self.bpm, self.fase_ms)
            self.ia.racha_actual = 0
            if self.ia_activa and self.comandos_hechos >= 4:
                self.ia._en_recuperacion = True
                self.ia._rec_paso = 0
                self.ia._rec_delta_total_ms = 0.0
                self.ia._rec_racha_antes = racha_prev
                self.ia._rec_salud_streak = 0
                self.ia._ultimo_ajuste_cmd = self.comandos_hechos - 2
            self._csv("fever_perdido", f"aguanto_s={seg:.0f};e_ms={self.e_ms}")
            self.log(f">>> Fever perdido anotado (~{self.comandos_hechos} comandos, {seg / 60:.1f} min). "
                     + ("La IA inició barrido de auto-recuperación y recalibración de BPM."
                        if self.ia_activa else "Mueve la fase (±2 / ±10) hasta recuperarlo."))
        else:
            if self.usar_audio:
                self.log("! Fever perdido marcado en la gráfica de deriva. Ajusta Fase (±2 / ±10 ms) o usa 'Probar audio' (WASAPI ya está activo).")
            else:
                self.log("! Fever perdido marcado en la gráfica de deriva. Ajusta Fase (±2 / ±10 ms) o activa WASAPI.")

    def marcar_fever_bien(self):
        self._fever_manual_perdido = False
        with self._deriva_lock:
            last_c = self.deriva_hist[-1]["cmd"] if self.deriva_hist else self.comandos_hechos
        pt = max(self.comandos_hechos + 1, last_c + 1)
        self.registrar_muestra_deriva({
            "cmd": pt,
            "etiqueta": f"#{pt}",
            "deriva_ms": 0.4,
            "correccion_ms": -0.4 if self.ia_activa else 0.0,
            "estabilidad_pct": 98,
        })
        if self.sonido_fever and not self.dry_run:
            tocar_tono_fever("recuperado")
        if not (self.activo() and self.t_alineado is not None):
            self.log(">>> Fever confirmado bien en la gráfica de estabilidad.")
            return
        ahora = time.perf_counter()
        seg = (ahora - self.t_alineado) * 1.25
        if self.aguante_hist:
            self.aguante_hist[-1] = max(self.aguante_hist[-1], round(seg, 1))
        else:
            self.aguante_hist.append(round(seg, 1))
        if self.ia_activa and self.comandos_hechos >= 5:
            if self.ia._en_recuperacion:
                self.ia._en_recuperacion = False
                self.ia._rec_salud_streak = 0
                if abs(self.ia._rec_delta_total_ms) >= 3.0 and self.auto_bpm:
                    dt_rec = max(15.0, self.ia._rec_racha_antes * self.tiempos_por_ciclo * self.periodo_efectivo())
                    self.ia._fase_acum_ia_ms += self.ia._rec_delta_total_ms
                    self.ia._t_ult_cal = ahora - dt_rec
                    self.ia._auto_calibrar_bpm_desde_deriva(self, self.comandos_hechos, ahora, fuerza=True)
            self.ia.reforzar(self.velocidad, self.bpm, self.fase_ms, max(10, self.ia.racha_actual))
        self._csv("fever_bien", f"e_ms={self.e_ms}")
        if self.audio is not None and self.e_hist:
            rec = sorted(e for t, e in self.e_hist if ahora - t <= 25)
            if len(rec) >= 3:
                self.e_ref = rec[len(rec) // 2]
                self.log(f">>> Referencia de audio guardada: {self.e_ref * 1000:+.0f} ms (el Fever va bien con este desfase).")
                return
        self.log(">>> Anotado: el Fever sigue bien (IA reforzada).")

    def _calidad_y_perfect(self, desvio_ms, snap_vision=None):
        audio_ok = self._audio_ok()
        audio_err_ms = (
            self._envolver_fase((self.e_ms / 1000.0) - self.e_ref, self.periodo_efectivo()) * 1000.0
            if audio_ok else None
        )
        vis_ok = bool(snap_vision and snap_vision.get("senial_ok"))
        fever_prob = snap_vision.get("fever_prob") if vis_ok else None
        fr = None if (audio_ok or vis_ok) else self.fraccion_aguante()
        es_perf = evaluar_golpe_perfect(
            desvio_ms,
            audio_ok=audio_ok,
            audio_err_ms=audio_err_ms,
            vis_ok=vis_ok,
            fever_prob=fever_prob,
            fraccion_aguante=fr,
        )
        if es_perf:
            return "arcoiris", True
        if abs(desvio_ms) > 6:
            return "gris", False
        if audio_ok and audio_err_ms is not None:
            return ("amarillo" if abs(audio_err_ms) <= 25 else "gris"), False
        if vis_ok and fever_prob is not None:
            return ("amarillo" if float(fever_prob) >= 0.35 else "gris"), False
        if fr is not None:
            return ("gris" if fr >= 1.0 else "amarillo"), False
        return "amarillo", False

    def _calidad(self, desvio_ms):
        cal, _ = self._calidad_y_perfect(desvio_ms)
        return cal

    def _run(self, golpe):
        gc_estaba_activo = gc.isenabled()
        try:
            modo_alto_rendimiento()
            anchor, ncmd_mios = self._sincronizar()
            if anchor is None:
                self.estado = "parado"
                return
            if gc_estaba_activo:
                gc.collect()
                gc.disable()
            self.t_inicio = time.perf_counter()
            self._idx_log = 0
            self._reiniciar_referencia()
            p_ini_ns = int(round(self.periodo_efectivo() * 1_000_000_000))
            objetivo_ns = int(round(anchor * 1_000_000_000)) + (self.tiempos_por_ciclo * ncmd_mios * p_ini_ns)
            tiempo = 0
            idx = ncmd_mios
            self.estado = "farmeando"
            self._csv("inicio", f"secuencia={'+'.join(self.secuencia)};vel={self.velocidad:.2f}x;audio={self.audio is not None}")
            aviso_min = False
            aviso_audio_silencio = False
            while not self.stop.is_set():
                p_actual_s = self.periodo_efectivo()
                p_actual_ns = max(1, int(round(p_actual_s * 1_000_000_000)))
                fase_ns = int(round(self.fase_ms * 1_000_000))
                obj_real_ns = objetivo_ns + fase_ns
                ahora_pre_ns = time.perf_counter_ns()
                if ahora_pre_ns - obj_real_ns > 1_000_000_000:
                    saltos = int((ahora_pre_ns - obj_real_ns) // p_actual_ns)
                    if saltos > 0:
                        objetivo_ns += saltos * p_actual_ns
                        total_t = tiempo + saltos
                        idx += total_t // self.tiempos_por_ciclo
                        tiempo = total_t % self.tiempos_por_ciclo
                        obj_real_ns = objetivo_ns + fase_ns
                # Comprobar aislamiento solo con margen amplio o en pausas/silencios, nunca entre esperar_hasta y golpe()
                if self.pausado or tiempo >= 4 or (obj_real_ns - ahora_pre_ns) > 25_000_000:
                    self._verificar_aislamiento_juego()
                esperar_hasta_ns(obj_real_ns, self.stop)
                if self.stop.is_set():
                    break
                if self.pausado:
                    self.estado = "en pausa (otro juego)" if self._pausa_por_juego else "en pausa"
                    tiempo = (tiempo + 1) % self.tiempos_por_ciclo
                    objetivo_ns += p_actual_ns
                    continue
                real_ns = time.perf_counter_ns()
                self.tiempo_actual = tiempo
                if self.detectar_habilidad and self.accion_habilidad == "siguiente" and self.slots_cola:
                    self.cmd_actual = self.slots_cola[min(self.slot_cola_idx, len(self.slots_cola) - 1)]
                else:
                    self.cmd_actual = self.secuencia[idx % len(self.secuencia)]
                if tiempo < 4:
                    self.estado = "farmeando"
                    nombre = COMANDOS[self.cmd_actual][tiempo]
                    # Disparo inmediato del tambor con reloj en nanosegundos (mínimo input lag)
                    golpe(nombre)
                    real = real_ns / 1_000_000_000.0
                    if self.auto_bpm and self.ev_activo and self.t_ultimo_click and real - self.t_ultimo_click >= 8:
                        self._cerrar_evento(True)
                    desvio = (real_ns - obj_real_ns) / 1_000_000.0
                    self.desvios.append(desvio)
                    snap_p = self.vision.resumen() if self.vision.activo else None
                    cal_g, es_perf = self._calidad_y_perfect(desvio, snap_p)
                    self.registrar_pulso_ritmo(nombre, desvio, cal_g, es_perf)
                    if self.on_golpe:
                        self.on_golpe(nombre, cal_g)
                    if self.audio is not None:
                        self.audio.registrar_hit(real)
                    hito_res = self.registrar_golpe_perfect(es_perf)
                    if hito_res is not None and not self.dry_run:
                        ok_n, tot_n = hito_res
                        self.log(f">>> Re-sincronización efectiva ({ok_n}/{tot_n}): barra completa de 4 'Perfect' seguidos confirmada.")
                    self.golpes_buf.append((time.time(), nombre, round(desvio, 2), round(self.fase_ms, 1), self.bpm, self.velocidad))
                elif tiempo == 5 and WIN and not self.dry_run:
                    hwnd, _, minimizada = self._buscar_ppsspp_fn()
                    if hwnd and minimizada:
                        self.pausado = True
                        self._pausa_por_juego = False
                        self.desconectar_pad()
                        self.pausar_cronometro()
                        self.estado = "en pausa"
                        self.log("!!! PPSSPP está MINIMIZADO: el emulador pierde el ritmo al minimizarse. "
                                 "Pausé el auto-farm y liberé el mando. Restaura la ventana y reanuda o vuelve a empezar.")
                elif tiempo == 6 and gc_estaba_activo and self.comandos_hechos and (self.comandos_hechos % 20 == 0):
                    gc.collect(0)

                tiempo += 1
                if tiempo >= self.tiempos_por_ciclo:
                    tiempo = 0
                    idx += 1
                    if not self.pausado and not self.stop.is_set():
                        self.comandos_hechos += 1
                        if not self._fever_manual_perdido:
                            self.progreso_cs_pct = min(100.0, round(self.progreso_cs_pct + 2.4, 1))
                        self.registrar_muestra_progreso(es_subida=False)
                        c = self.comandos_hechos
                        snap_v = self.vision.resumen() if self.vision.activo else None
                        ult_d = self.desvios[self._idx_deriva_desvios:] or [0.0]
                        self._idx_deriva_desvios = len(self.desvios)
                        jitter_med = sum(ult_d) / len(ult_d)
                        audio_err = (self._envolver_fase((self.e_ms / 1000.0) - self.e_ref, self.periodo_efectivo()) * 1000.0
                                     if self._audio_ok() else None)
                        fever_v = snap_v.get("fever_prob") if (snap_v and snap_v.get("senial_ok")) else None
                        corr_cmd = self._ultima_corr_pll_ms + self._ultima_corr_ia_ms
                        self._ultima_corr_ia_ms = 0.0
                        self._prox_obj_real_s = (objetivo_ns / 1_000_000_000.0) + self.periodo_efectivo() + self.fase_ms / 1000.0
                        self.registrar_muestra_deriva(construir_muestra_deriva(c, audio_err, jitter_med, corr_cmd, fever_v))
                        if self.ia_activa and not self.dry_run:
                            self.ia.observar_comando(self, c, snap_v)
                        if self.detectar_habilidad and not self.dry_run:
                            ahora_det = time.perf_counter()
                            segs_det = max(0.0, ahora_det - (self.t_inicio or ahora_det))
                            det, fuente_h, conf_h = self.detector_hab.evaluar(
                                self.audio, snap_v, ahora_det, c,
                                segs_desde_inicio=segs_det, velocidad=self.velocidad,
                            )
                            if det:
                                self.procesar_subida_habilidad(fuente_h, confianza=conf_h, progreso_real=True)
                                if self.stop.is_set():
                                    break
                        if not self.pausado and not self.stop.is_set():
                            if c and c % 15 == 0 and not self.dry_run:
                                ult = self.desvios[self._idx_log:] or [0.0]
                                self._idx_log = len(self.desvios)
                                self._csv("tick", f"jitter_max_ms={max(ult):.1f};e_ms={self.e_ms};{self.audio_estado}")
                                self._volcar_golpes()
                                self.log(f"  {c} comandos | {(time.perf_counter() - self.t_inicio) / 60:.1f} min | "
                                         f"imprecisión del script: máx {max(ult):.1f} ms")
                                if max(ult) > 6 and not aviso_min:
                                    aviso_min = True
                                    self.log("  ! El script se retrasó: Windows lo está frenando (ventana minimizada o ahorro de energía).")
                                if len(self.desvios) > 600:
                                    recorte = len(self.desvios) - 200
                                    del self.desvios[:recorte]
                                    self._idx_log = max(0, self._idx_log - recorte)
                                    self._idx_deriva_desvios = max(0, self._idx_deriva_desvios - recorte)
                            if (self.usar_audio and not self.dry_run and not aviso_audio_silencio
                                    and c >= 10 and self.audio is not None and self.e_ref is None):
                                aviso_audio_silencio = True
                                self.log(
                                    f"! AVISO WASAPI: la sincronización está activada ({self.audio.dispositivo_nombre}), "
                                    "pero aún no capta el compás de PPSSPP. Comprueba que PPSSPP tenga sonido en el dispositivo "
                                    "predeterminado de Windows y velocidad fija."
                                )
                            if self.ciclos and c >= self.ciclos:
                                break
                            if self.horas and (time.perf_counter() - self.t_inicio) >= self.horas * 3600:
                                break
                p_sig_ns = max(1, int(round(self.periodo_efectivo() * 1_000_000_000)))
                objetivo_ns += p_sig_ns
                if not self.pausado and not self.stop.is_set():
                    resincro_s = self._consumir_resincro_tempo()
                    if resincro_s != 0.0:
                        objetivo_ns += int(round(resincro_s * 1_000_000_000))
                    else:
                        obj_pll_s = (objetivo_ns + int(round(self.fase_ms * 1_000_000))) / 1_000_000_000.0
                        objetivo_ns += int(round(self._pll(obj_pll_s) * 1_000_000_000))
        except Exception as e:
            msg = str(e)
            if "PPSSPP" in msg or "ppsspp" in msg:
                self.log(f"ERROR: PPSSPP se cerró o no responde: {msg}")
                self.log("AVISO: El auto-farm se ha detenido porque PPSSPP ya no está disponible.")
            elif "vgamepad" in msg.lower() or "vigem" in msg.lower():
                self.log(f"ERROR: Problema con el mando virtual Xbox (ViGEmBus): {msg}")
                self.log("AVISO: Verifica que el driver ViGEmBus esté instalado.")
            else:
                self.log(f"ERROR: {e}")
                self.log(f"AVISO: Se detuvo el auto-farm inesperadamente: {msg}")
        finally:
            if gc_estaba_activo and not gc.isenabled():
                gc.enable()
            self._pausa_por_juego = False
            self.desconectar_pad()
            self._liberar_teclas_ventana_actual()
            self.detener_cronometro()
            self.estado = "parado"
            if self.vision.activo:
                self.vision.detener()
            if self.audio is not None:
                self.audio.detener()
                self.audio = None
            self.audio_estado = "audio apagado"
            self.audio_bpm_est = None
            if self.ia_activa and self.ia.racha_actual >= 12 and not self.dry_run:
                self.ia.reforzar(self.velocidad, self.bpm, self.fase_ms, self.ia.racha_actual)
            self._volcar_golpes()
            if self.desvios:
                st_p = self.obtener_stats_perfect()
                res_txt = (
                    f" · post re-sincro: {st_p['resincros_exitosas']}/{st_p['resincros_totales']} ok (máx {st_p['mejor_post_resincro']})"
                    if st_p["resincros_totales"] > 0 else ""
                )
                self.log(
                    f"Listo: {self.comandos_hechos} comandos · tiempo {formatear_cronometro(self.obtener_tiempo_sesion_s())}. "
                    f"Perfect máx: {st_p['mejor_racha']} seguidos ({st_p['totales']}/{st_p['golpes']} · {st_p['pct_perfect']}%){res_txt}. "
                    f"Imprecisión: media {sum(self.desvios) / len(self.desvios):.2f} ms, máx {max(self.desvios):.2f} ms"
                )
            self._csv("fin")
            fin_alto_rendimiento()


def registrar_atajos(f, al_iniciar=None):
    f.cargar_teclado()
    if not f.kb:
        return
    kb = f.kb
    kb.add_hotkey("ctrl+alt+s", lambda: (al_iniciar or f.iniciar)() if not f.activo() else f.alternar_pausa())
    kb.add_hotkey("ctrl+alt+q", f.detener)
    kb.add_hotkey("ctrl+alt+f", f.marcar_fever_perdido)
    kb.add_hotkey("ctrl+alt+g", f.marcar_fever_bien)
    kb.add_hotkey("ctrl+alt+left", lambda: f.mover_fase(-10))
    kb.add_hotkey("ctrl+alt+right", lambda: f.mover_fase(+10))
    kb.add_hotkey("ctrl+alt+up", lambda: f.mover_bpm(+0.005))
    kb.add_hotkey("ctrl+alt+down", lambda: f.mover_bpm(-0.005))


# ============================================================ consola
def cli(argv):
    ap = argparse.ArgumentParser(description="Auto-farm de class skills en PPSSPP (sin argumentos: ventana)")
    ap.add_argument("--secuencia", default="ataque",
                    help=f"comandos separados por coma; '*N' repite. Opciones: {', '.join(COMANDOS)}. Ej: marcha,ataque*2")
    ap.add_argument("--inicio", choices=["tecla", "ya"], default="tecla")
    ap.add_argument("--inicio-comandos", type=int, default=2)
    ap.add_argument("--bpm", type=float, default=120.0)
    ap.add_argument("--velocidad", type=float, default=1.0, help="multiplicador de modo acelerado PPSSPP (ej. 2.0)")
    ap.add_argument("--fase-ms", type=float, default=0.0)
    ap.add_argument("--mantener-ms", type=float, default=40.0)
    ap.add_argument("--ciclos", type=int, default=0)
    ap.add_argument("--horas", type=float, default=0)
    ap.add_argument("--audio", action="store_true")
    ap.add_argument("--sin-ia", action="store_true", help="desactiva la IA interna de visión y aprendizaje")
    ap.add_argument("--sin-habilidad", action="store_true", help="desactiva la detección de subida de habilidad")
    ap.add_argument("--sin-notif-windows", action="store_true", help="desactiva la notificación emergente de Windows al subir habilidad")
    ap.add_argument("--sin-updates", action="store_true", help="desactiva la comprobación automática de actualizaciones en GitHub")
    ap.add_argument("--accion-habilidad", choices=["pausar", "siguiente", "detener", "avisar"], default="pausar",
                    help="qué hacer al detectar subida de habilidad (default: pausar)")
    ap.add_argument("--modo-mando", choices=["xbox", "ventana"], default="xbox",
                    help="xbox (ViGEmBus) o ventana (teclas directas a PPSSPP sin mando virtual)")
    ap.add_argument("--sin-aislar-juego", action="store_true",
                    help="no pausar ni desconectar el mando Xbox al abrir otro juego")
    ap.add_argument("--probar", action="store_true")
    ap.add_argument("--probar-audio", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    for k, v in TECLAS.items():
        ap.add_argument(f"--tecla-{k}", default=v)
    a = ap.parse_args(argv)

    if a.probar_audio:
        p0 = 60.0 / (sanear_bpm(a.bpm) * sanear_velocidad(a.velocidad))
        print(AudioSync().probar(p0, 12))
        return
    f = Farmer()
    try:
        f.secuencia = parsear_secuencia(a.secuencia)
    except ValueError as e:
        f.notificador.cerrar()
        sys.exit(str(e))
    f.inicio, f.bpm, f.velocidad, f.fase_ms = a.inicio, sanear_bpm(a.bpm), sanear_velocidad(a.velocidad), sanear_fase(a.fase_ms)
    f.inicio_comandos = max(1, min(3, a.inicio_comandos))
    f.mantener_ms, f.ciclos, f.horas = a.mantener_ms, a.ciclos, a.horas
    f.usar_audio = a.audio
    f.ia_activa = not a.sin_ia
    f.detectar_habilidad = not a.sin_habilidad
    f.notif_windows = not a.sin_notif_windows
    f.accion_habilidad = a.accion_habilidad
    if a.accion_habilidad == "siguiente":
        unicos = list(dict.fromkeys(f.secuencia))
        f.slots_cola = unicos if unicos else ["ataque"]
        f.slot_cola_idx = 0
        f.secuencia = [f.slots_cola[0]]
    f.dry_run = a.dry_run
    f.teclas = {k: getattr(a, f"tecla_{k}") for k in TECLAS}
    f.configurar_mando(a.modo_mando, not a.sin_aislar_juego)
    try:
        if a.probar:
            time.sleep(2)
            f.probar()
            return
        registrar_atajos(f)
        print(f"Auto-farm Patapon 3 DXD v{VERSION} | secuencia: {','.join(f.secuencia)} | vel: {f.velocidad:.2f}x | "
              f"{f.tiempos_por_ciclo * f.periodo_efectivo():.2f} s/cmd")
        if not a.sin_updates and not a.dry_run:
            def _avisar_update_cli(info):
                print(f">>> ¡Nueva versión disponible: v{info['version']} (tienes v{info['actual']})! Descarga: {info['url']}")
                if f.notif_windows:
                    f.notificador.enviar(
                        f"Auto-farm Patapon v{info['version']} disponible",
                        f"Versión actual: v{info['actual']}. Descarga en GitHub:\n{info['url']}",
                        flash=False,
                    )
            iniciar_comprobacion_actualizaciones(_avisar_update_cli)
        f.iniciar()
    except RuntimeError as e:
        f.notificador.cerrar()
        sys.exit(str(e))
    try:
        while f.activo():
            time.sleep(0.2)
    except KeyboardInterrupt:
        f.detener()
        time.sleep(0.5)
    finally:
        f.cerrar_recursos()


# ============================================================ ventana tribal completa (Edición Final v5.3)
def gui(dry_run=False):
    configurar_prioridad_hilo(-1)
    habilitar_dpi_windows()
    import tkinter as tk
    from tkinter import ttk

    FONDO, PERG, BORDE, TINTA = "#24160f", "#f3e3b8", "#6e4724", "#3a2210"
    BORDE_SUAVE = "#cbb47d"
    CREMA, CAMPO, NEGRO = "#fff4d4", "#fffaf0", "#120a06"
    TARJETA_CLARA, TARJETA_CALIDA = "#fff8e1", "#e8d29c"
    ROJO, VERDE, DORADO, AZUL, MARRON = "#b3261e", "#3f7d2a", "#c98a14", "#2f5f9f", "#7a4a22"
    HOVER_COLOR = {
        VERDE: "#498f32",
        ROJO: "#9c2019",
        DORADO: "#d89618",
        AZUL: "#386eb5",
        MARRON: "#8f5729",
        "#5a3a1e": "#6e4724",
    }
    BTN_BORDE = {
        VERDE: "#254d18",
        ROJO: "#7d1812",
        DORADO: "#96650a",
        AZUL: "#214575",
        MARRON: "#5a3a1e",
        "#5a3a1e": "#3a2210",
    }
    TAMBOR = {"pata": ("#e0562b", "#ffb08a"), "pon": ("#3fa34d", "#a8f0b0"),
              "chaka": ("#d9ad1c", "#fff09a"), "don": ("#3f78c8", "#a9cdf5")}
    ARCO = ["#ff3b30", "#ff9500", "#ffd60a", "#34c759", "#32ade6", "#af52de"]
    COLOR_ARO = {"amarillo": "#f5c518", "gris": "#8e8e93", "negro": "#000000", "neutro": "#8a6a44"}
    F_TEXTO = ("Segoe UI", 9, "bold")
    F_PEQ = ("Segoe UI", 9)
    F_MINI = ("Segoe UI", 8)
    F_TIT = ("Segoe UI", 10, "bold")
    F_BOT = ("Segoe UI", 9, "bold")
    F_NUM = ("Consolas", 10, "bold")
    F_NUM_PEQ = ("Consolas", 9, "bold")

    cola, acciones, golpes = queue.Queue(), queue.Queue(), queue.Queue()
    f = Farmer(log=lambda m: cola.put(str(m)))
    f.dry_run = dry_run
    f.on_golpe = lambda n, c: golpes.put((n, c))

    root = tk.Tk()
    root.title(f"Auto-farm Patapon 3 DXD  v{VERSION_REAL} · Edición Final")
    aplicar_icono_ventana(root)
    root.configure(bg=FONDO)
    info("GUI iniciado (modo dry_run=%s)" % dry_run)
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    VW, VH = min(1330, sw - 24), min(880, sh - 52)
    root.geometry(f"{VW}x{VH}+{max(0, (sw - VW) // 2)}+{max(0, (sh - VH) // 2 - 12)}")
    root.minsize(640, 480)
    root.grid_columnconfigure(0, weight=1)
    root.grid_rowconfigure(1, weight=1)

    estilo = ttk.Style()
    try:
        estilo.theme_use("clam")
        estilo.configure("Patapon.TCombobox", fieldbackground=CAMPO, background=TARJETA_CALIDA, foreground=TINTA,
                         arrowcolor=TINTA, bordercolor=BORDE, lightcolor=CAMPO, darkcolor=TARJETA_CALIDA,
                         selectbackground=CAMPO, selectforeground=TINTA, padding=4)
        estilo.map("Patapon.TCombobox",
                   fieldbackground=[("disabled", "#e5d5ad"), ("focus", "#fffdf6"), ("active", "#fffdf6"), ("readonly", CAMPO)],
                   background=[("disabled", "#e5d5ad"), ("active", "#f1dfae")],
                   bordercolor=[("focus", DORADO), ("hover", "#4a2e16")],
                   lightcolor=[("focus", DORADO)],
                   arrowcolor=[("disabled", "#8b6b45")])
        estilo.configure("Patapon.Vertical.TScrollbar", background="#7a4a22", troughcolor="#160d07",
                         bordercolor="#3a2210", arrowcolor=CREMA, lightcolor="#91592a", darkcolor="#4e3018",
                         width=13)
        estilo.map("Patapon.Vertical.TScrollbar", background=[("active", "#a36630")])
        estilo.configure("Patapon.Horizontal.TScrollbar", background="#7a4a22", troughcolor="#160d07",
                         bordercolor="#3a2210", arrowcolor=CREMA, lightcolor="#91592a", darkcolor="#4e3018",
                         width=13)
        estilo.map("Patapon.Horizontal.TScrollbar", background=[("active", "#a36630")])
        root.option_add("*TCombobox*Listbox.background", CAMPO)
        root.option_add("*TCombobox*Listbox.foreground", TINTA)
        root.option_add("*TCombobox*Listbox.selectBackground", DORADO)
        root.option_add("*TCombobox*Listbox.selectForeground", "white")
        root.option_add("*TCombobox*Listbox.font", F_TEXTO)
    except Exception:
        pass

    def round_rect(cv, x0, y0, x1, y1, r=7, **kw):
        r = max(2, min(r, abs(x1 - x0) / 2, abs(y1 - y0) / 2))
        pts = [
            x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r,
            x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
            x0, y1, x0, y1 - r, x0, y0 + r, x0, y0,
        ]
        return cv.create_polygon(pts, smooth=True, **kw)

    # Cabecera ilustrada responsiva + tarjeta en vivo Precisión IA
    ALTO_CAB = 96
    cab = tk.Canvas(root, width=VW, height=ALTO_CAB, highlightthickness=0, bg=FONDO)
    cab.grid(row=0, column=0, columnspan=3, sticky="ew")

    box_prec = tk.Frame(cab, bg="#240b08", highlightthickness=1, highlightbackground="#b88a44", bd=0)
    lbl_prec_tit = tk.Label(box_prec, text="PRECISIÓN IA", bg="#240b08", fg="#ffd27a", font=("Consolas", 8, "bold"), anchor="e")
    lbl_prec_tit.pack(fill="x", padx=12, pady=(5, 0))
    lbl_prec_val = tk.Label(box_prec, text="100%", bg="#240b08", fg="#7ee787", font=("Consolas", 16, "bold"), anchor="e")
    lbl_prec_val.pack(fill="x", padx=12, pady=0)
    lbl_prec_sub = tk.Label(box_prec, text="umbral 50% · ±0.0 ms", bg="#240b08", fg="#ffe8b8", font=("Consolas", 8), anchor="e")
    lbl_prec_sub.pack(fill="x", padx=12, pady=(0, 5))
    prec_win_id = [cab.create_window(VW - 18, ALTO_CAB // 2, window=box_prec, anchor="e")]

    def mezcla(c1, c2, t):
        a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
        b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
        return "#%02x%02x%02x" % tuple(int(a[k] + (b[k] - a[k]) * t) for k in range(3))

    def guerrero(cv, x, y, s):
        cv.create_line(x + 16 * s, y - 26 * s, x + 16 * s, y + 22 * s, fill=NEGRO, width=2.2, tags="bg")
        cv.create_polygon(x + 16 * s, y - 39 * s, x + 11.5 * s, y - 25 * s, x + 20.5 * s, y - 25 * s, fill=NEGRO, outline="", tags="bg")
        cv.create_oval(x - 14 * s, y - 14 * s, x + 14 * s, y + 14 * s, fill=NEGRO, outline="", tags="bg")
        cv.create_oval(x - 9 * s, y - 10 * s, x + 9 * s, y + 8 * s, fill=CREMA, outline="", tags="bg")
        cv.create_oval(x - 2.5 * s, y - 5 * s, x + 5.5 * s, y + 3 * s, fill=NEGRO, outline="", tags="bg")
        cv.create_rectangle(x - 8 * s, y + 14 * s, x - 3 * s, y + 25 * s, fill=NEGRO, outline="", tags="bg")
        cv.create_rectangle(x + 3 * s, y + 14 * s, x + 8 * s, y + 25 * s, fill=NEGRO, outline="", tags="bg")

    _cab_w = [0]

    def dibujar_cabecera(_ev=None):
        w = max(900, cab.winfo_width() if cab.winfo_width() > 50 else VW)
        if w == _cab_w[0]:
            return
        _cab_w[0] = w
        cab.delete("bg")
        h_sky = ALTO_CAB - 2
        for i in range(h_sky):
            t = i / h_sky
            base_c = mezcla("#521515", "#98421b", t / 0.56) if t < 0.56 else mezcla("#98421b", "#ee9f27", (t - 0.56) / 0.44)
            cab.create_line(0, i, w, i, fill=base_c, tags="bg")
        # Halo y sol cálido a la derecha + colinas en silueta
        sun_x = w - 210
        cab.create_oval(sun_x - 86, 4, sun_x + 86, 176, fill="#f5b849", outline="#fbd36b", width=1, stipple="gray25", tags="bg")
        cab.create_oval(sun_x - 64, 18, sun_x + 64, 146, fill="#ffe9a8", outline="#fbd36b", width=4, tags="bg")
        cab.create_polygon(
            0, h_sky, 0, h_sky - 18, int(w * 0.14), h_sky - 32, int(w * 0.28), h_sky - 17,
            int(w * 0.44), h_sky - 33, int(w * 0.58), h_sky - 20, int(w * 0.72), h_sky - 34,
            int(w * 0.85), h_sky - 21, int(w * 0.94), h_sky - 36, w, h_sky - 25, w, h_sky,
            fill=NEGRO, outline="", tags="bg"
        )
        # Sutil franja oscura izquierda para máximo contraste tipográfico
        cab.create_rectangle(0, 0, int(w * 0.45), h_sky, fill="#240b08", outline="", stipple="gray50", tags="bg")
        for dx in (520, 464, 408, 352, 296):
            guerrero(cab, w - dx, h_sky - 34, 0.68)
        cab.create_line(0, ALTO_CAB - 2, w, ALTO_CAB - 2, fill="#d49724", width=2, tags="bg")
        cab.create_text(25, 31, text="AUTO-FARM", anchor="w", font=("Impact", 28), fill=NEGRO, tags="bg")
        cab.create_text(23, 29, text="AUTO-FARM", anchor="w", font=("Impact", 28), fill=CREMA, tags="bg")
        cab.create_text(188, 31, text=f"PATAPON 3 DXD  ·  WINDOWS + PPSSPP  ·  v{VERSION}", anchor="w",
                        font=("Segoe UI", 10, "bold"), fill="#ffd27a", tags="bg")
        cab.create_text(23, 65, text="Configurador de redobles, sincronía WASAPI y Piloto IA autónomo (1x–4x)",
                        anchor="w", font=("Segoe UI", 9, "bold"), fill="#ffe8b8", tags="bg")
        cab.coords(prec_win_id[0], w - 18, ALTO_CAB // 2)
        cab.tag_raise(prec_win_id[0])

    cab.bind("<Configure>", dibujar_cabecera)
    dibujar_cabecera()

    # Área principal con barras de desplazamiento (vertical y horizontal al redimensionar)
    ws_wrap = tk.Frame(root, bg=FONDO)
    ws_wrap.grid(row=1, column=0, sticky="nsew")
    ws_wrap.grid_columnconfigure(0, weight=1)
    ws_wrap.grid_rowconfigure(0, weight=1)

    cv_ws = tk.Canvas(ws_wrap, bg=FONDO, highlightthickness=0, bd=0)
    cv_ws.grid(row=0, column=0, sticky="nsew")
    sb_ws_y = ttk.Scrollbar(ws_wrap, orient="vertical", command=cv_ws.yview, style="Patapon.Vertical.TScrollbar")
    sb_ws_x = ttk.Scrollbar(ws_wrap, orient="horizontal", command=cv_ws.xview, style="Patapon.Horizontal.TScrollbar")
    cv_ws.configure(yscrollcommand=sb_ws_y.set, xscrollcommand=sb_ws_x.set)

    frm_ws = tk.Frame(cv_ws, bg=FONDO)
    for _c in range(3):
        frm_ws.grid_columnconfigure(_c, weight=1, uniform="col")
    frm_ws.grid_rowconfigure(0, weight=1)
    ws_win_id = cv_ws.create_window((0, 0), window=frm_ws, anchor="nw")

    def _sync_ws_scroll(_ev=None):
        cw = max(cv_ws.winfo_width(), 1)
        ch = max(cv_ws.winfo_height(), 1)
        req_w = max(1080, cw)
        req_h = max(frm_ws.winfo_reqheight(), ch)
        cv_ws.itemconfig(ws_win_id, width=req_w)
        cv_ws.configure(scrollregion=(0, 0, req_w, req_h))
        if req_h > ch + 2:
            if not sb_ws_y.winfo_ismapped():
                sb_ws_y.grid(row=0, column=1, sticky="ns")
        elif sb_ws_y.winfo_ismapped():
            sb_ws_y.grid_remove()
        if req_w > cw + 2:
            if not sb_ws_x.winfo_ismapped():
                sb_ws_x.grid(row=1, column=0, sticky="ew")
        elif sb_ws_x.winfo_ismapped():
            sb_ws_x.grid_remove()

    frm_ws.bind("<Configure>", _sync_ws_scroll)
    cv_ws.bind("<Configure>", _sync_ws_scroll)

    def _on_ws_wheel(ev):
        # Evita robar el scroll del diario o del cuadro de auditoría si el cursor está sobre ellos
        w_cur = str(ev.widget)
        if w_cur in (str(texto), str(audit_txt)):
            return
        if getattr(ev, "num", None) == 4:
            pasos = -1
        elif getattr(ev, "num", None) == 5:
            pasos = 1
        else:
            pasos = -1 if ev.delta > 0 else 1
        if ev.state & 0x0001:
            if sb_ws_x.winfo_ismapped():
                cv_ws.xview_scroll(pasos, "units")
        elif sb_ws_y.winfo_ismapped():
            cv_ws.yview_scroll(pasos, "units")

    root.bind_all("<MouseWheel>", _on_ws_wheel)
    root.bind_all("<Button-4>", _on_ws_wheel)
    root.bind_all("<Button-5>", _on_ws_wheel)

    col_izq = tk.Frame(frm_ws, bg=FONDO)
    col_izq.grid(row=0, column=0, sticky="nsew", padx=(10, 5), pady=(6, 5))
    col_med = tk.Frame(frm_ws, bg=FONDO)
    col_med.grid(row=0, column=1, sticky="nsew", padx=5, pady=(6, 5))
    col_der = tk.Frame(frm_ws, bg=FONDO)
    col_der.grid(row=0, column=2, sticky="nsew", padx=(5, 10), pady=(6, 5))

    def panel(padre, titulo, expandir=False, boton_der=None):
        sombra = tk.Frame(padre, bg="#160c07", bd=0)
        sombra.pack(fill="both" if expandir else "x", expand=expandir, pady=(0, 7) if not expandir else (0, 0))
        ext = tk.Frame(sombra, bg=PERG, highlightthickness=1, highlightbackground="#7d522a", bd=0)
        ext.pack(fill="both", expand=True, padx=(0, 1), pady=(0, 2))
        cab_p = tk.Frame(ext, bg="#4e3018")
        cab_p.pack(fill="x")
        tk.Label(cab_p, text="◆", bg="#4e3018", fg="#f0b63a", font=("Segoe UI", 8, "bold")).pack(side="left", padx=(10, 4), pady=4)
        tk.Label(cab_p, text=titulo, bg="#4e3018", fg=CREMA, font=F_TIT, anchor="w").pack(side="left", padx=(0, 8), pady=4)
        if boton_der:
            t_b, cmd_b = boton_der
            bt_cab = tk.Button(
                cab_p, text=t_b, command=cmd_b, bg="#36200f", fg=CREMA,
                activebackground="#4d2f16", activeforeground=CREMA, relief="flat", bd=0,
                highlightthickness=1, highlightbackground="#9a7248",
                font=("Consolas", 8, "bold"), cursor="hand2", padx=8, pady=2
            )
            bt_cab.bind("<Enter>", lambda _e, w=bt_cab: w.config(bg="#4d2f16", highlightbackground="#d8b574"))
            bt_cab.bind("<Leave>", lambda _e, w=bt_cab: w.config(bg="#36200f", highlightbackground="#9a7248"))
            bt_cab.pack(side="right", padx=10, pady=3)
        tk.Frame(ext, bg="#c98a14", height=2).pack(fill="x")
        cuerpo = tk.Frame(ext, bg=PERG)
        cuerpo.pack(fill="both", expand=True, padx=10, pady=8)
        return cuerpo

    def lbl(p, t, fg=TINTA, fuente=F_TEXTO, wrap=0, bg_c=PERG):
        kw = dict(text=t, bg=bg_c, fg=fg, font=fuente, anchor="w", justify="left")
        if wrap:
            kw["wraplength"] = wrap
        return tk.Label(p, **kw)

    def btn(p, t, cmd, color, fuente=F_BOT, fg_col="white", padx=8, pady=5):
        hov = HOVER_COLOR.get(color, color)
        bd_col = BTN_BORDE.get(color, "#3a2210")
        b = tk.Button(
            p, text=t, command=cmd, bg=color, fg=fg_col,
            activebackground=hov, activeforeground=fg_col,
            disabledforeground="#e8d8b8",
            relief="flat", bd=0, highlightthickness=1, highlightbackground=bd_col,
            font=fuente, cursor="hand2", padx=padx, pady=pady
        )
        b.bind("<Enter>", lambda _e, w=b, h=hov: w.config(bg=h, highlightbackground="#ffd27a") if str(w.cget("state")) != "disabled" and w.cget("bg") == color else None)
        b.bind("<Leave>", lambda _e, w=b, c=color, bd=bd_col: w.config(bg=c, highlightbackground=bd))
        b.bind("<ButtonPress-1>", lambda _e, w=b, bd=bd_col: w.config(highlightbackground="#1e1108") if str(w.cget("state")) != "disabled" else None)
        b.bind("<ButtonRelease-1>", lambda _e, w=b, bd=bd_col: w.config(highlightbackground="#ffd27a" if w.cget("bg") == hov else bd))
        return b

    def toggle_card(parent, texto_chk, var_chk, cmd_chk=None, wrap=310, pack_kw=None):
        c_box = tk.Frame(parent, bg=TARJETA_CLARA, highlightthickness=1, highlightbackground="#cbb47d", bd=0, cursor="hand2")
        c_box.pack(**(pack_kw or {"fill": "x", "pady": (0, 4)}))
        fila = tk.Frame(c_box, bg=TARJETA_CLARA, cursor="hand2")
        fila.pack(fill="x", padx=8, pady=5)
        cv_chk = tk.Canvas(fila, width=16, height=16, bg=TARJETA_CLARA, highlightthickness=0, cursor="hand2")
        cv_chk.pack(side="left", padx=(0, 8), pady=1)
        lb_chk = tk.Label(fila, text=texto_chk, bg=TARJETA_CLARA, fg=TINTA, font=F_PEQ,
                          anchor="w", justify="left", wraplength=wrap, cursor="hand2")
        lb_chk.pack(side="left", fill="x", expand=True)

        def redibujar_chk(*_):
            activo_c = bool(var_chk.get())
            cv_chk.delete("all")
            if activo_c:
                round_rect(cv_chk, 1, 1, 15, 15, r=4, fill=VERDE, outline="#254d18", width=1.2)
                cv_chk.create_line(4, 8, 7, 11.5, 12.5, 4.5, fill="white", width=2.0, capstyle="round", joinstyle="round")
            else:
                round_rect(cv_chk, 1, 1, 15, 15, r=4, fill=CAMPO, outline="#8b6b45", width=1.2)

        def pulsar_chk(_ev=None):
            var_chk.set(not bool(var_chk.get()))
            if cmd_chk is not None:
                cmd_chk()

        def hover_chk(encima):
            bg_h = "#fffdf4" if encima else TARJETA_CLARA
            bd_h = DORADO if encima else "#cbb47d"
            c_box.config(bg=bg_h, highlightbackground=bd_h)
            fila.config(bg=bg_h)
            cv_chk.config(bg=bg_h)
            lb_chk.config(bg=bg_h)

        var_chk.trace_add("write", redibujar_chk)
        redibujar_chk()
        for w in (c_box, fila, cv_chk, lb_chk):
            w.bind("<Button-1>", pulsar_chk)
            w.bind("<Enter>", lambda _e: hover_chk(True))
            w.bind("<Leave>", lambda _e: hover_chk(False))
        return c_box

    def _vincular_feedback_entrada(w):
        def _en_hover(encima):
            if w.cget("fg") == ROJO:
                return
            tiene_foco = w.focus_get() == w
            if tiene_foco:
                w.config(bg="#fffdf6", highlightbackground=DORADO)
            elif encima:
                w.config(bg="#fffdf6", highlightbackground="#6e4724")
            else:
                w.config(bg=CAMPO, highlightbackground=BORDE_SUAVE)

        def _en_focus(activo):
            if w.cget("fg") == ROJO:
                return
            w.config(bg="#fffdf6" if activo else CAMPO, highlightbackground=DORADO if activo else BORDE_SUAVE)

        w.bind("<Enter>", lambda _e: _en_hover(True), add="+")
        w.bind("<Leave>", lambda _e: _en_hover(False), add="+")
        w.bind("<FocusIn>", lambda _e: _en_focus(True), add="+")
        w.bind("<FocusOut>", lambda _e: _en_focus(False), add="+")

    def entrada(p, ancho, valor):
        e = tk.Entry(
            p, width=ancho, bg=CAMPO, fg=TINTA, insertbackground=TINTA,
            font=F_NUM, relief="flat", bd=0, justify="center",
            highlightthickness=1, highlightbackground=BORDE_SUAVE, highlightcolor=DORADO
        )
        e.insert(0, str(valor))
        _vincular_feedback_entrada(e)
        return e

    def combo(p, valores, ancho):
        return ttk.Combobox(p, values=valores, state="readonly", width=ancho, style="Patapon.TCombobox", font=F_TEXTO)

    def poner(e, valor):
        e.delete(0, "end")
        e.insert(0, str(valor))

    def num(e, tipo, defecto):
        try:
            return tipo(e.get().replace(",", "."))
        except ValueError:
            return defecto

    # ======================================================= COLUMNA IZQUIERDA
    perfiles_estado = perfiles_por_defecto()
    perfil_activo_estado = [next(iter(perfiles_estado))]
    var_perfil_nombre = tk.StringVar(value=perfil_activo_estado[0])
    var_auto_perfil = tk.BooleanVar(value=True)
    _modo_manual_cmds = [False]
    auto_perfil_q = queue.Queue()

    def _vaciar_cola_auto_perfil():
        try:
            while True:
                auto_perfil_q.get_nowait()
        except queue.Empty:
            pass

    p0 = panel(col_izq, "PERFILES DE CLASE / UNIDAD", boton_der=("Restaurar base", lambda: _fn_restaurar_perfiles[0]()))
    _fn_aplicar_perfil = [lambda *_a: None]
    _fn_guardar_perfil = [lambda *_a: None]
    _fn_eliminar_perfil = [lambda *_a: None]
    _fn_restaurar_perfiles = [lambda *_a: None]
    _fn_toggle_auto_perfil = [lambda *_a: None]

    p0.grid_columnconfigure(1, weight=1)
    lbl(p0, "Perfil", fg="#4a2e16").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=(0, 5))
    cb_perfil = ttk.Combobox(
        p0, textvariable=var_perfil_nombre,
        values=list(perfiles_estado.keys()), state="normal",
        width=20, style="Patapon.TCombobox", font=F_TEXTO
    )
    cb_perfil.grid(row=0, column=1, sticky="ew", padx=(0, 6), pady=(0, 5))
    btn(p0, "Aplicar", lambda: _fn_aplicar_perfil[0](), AZUL, fuente=F_MINI, padx=9, pady=4).grid(row=0, column=2, sticky="e", pady=(0, 5))

    p0_btns = tk.Frame(p0, bg=PERG)
    p0_btns.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(0, 5))
    p0_btns.grid_columnconfigure(0, weight=1)
    p0_btns.grid_columnconfigure(1, weight=1)
    btn(p0_btns, "Guardar perfil", lambda: _fn_guardar_perfil[0](), VERDE, fuente=F_MINI, padx=8, pady=4).grid(row=0, column=0, sticky="ew", padx=(0, 3))
    btn(p0_btns, "Eliminar perfil", lambda: _fn_eliminar_perfil[0](), ROJO, fuente=F_MINI, padx=8, pady=4).grid(row=0, column=1, sticky="ew", padx=(3, 0))

    p0_info = tk.Frame(p0, bg=TARJETA_CLARA, highlightthickness=1, highlightbackground="#d5be87", bd=0)
    p0_info.grid(row=2, column=0, columnspan=3, sticky="ew")
    lbl_perfil_resumen = tk.Label(
        p0_info,
        text=f"Preset: {resumen_perfil_texto(perfiles_estado[perfil_activo_estado[0]])}",
        bg=TARJETA_CLARA, fg="#5a3a1e", font=F_MINI, anchor="w", justify="left", wraplength=355, padx=8, pady=4
    )
    lbl_perfil_resumen.pack(fill="x")
    lbl_perfil_autodet = tk.Label(
        p0_info,
        text="Auto-detectar: vigilando PPSSPP (memoria y píxeles)",
        bg=TARJETA_CLARA, fg="#6e4b28", font=F_MINI, anchor="w", justify="left", wraplength=355, padx=8, pady=2
    )
    lbl_perfil_autodet.pack(fill="x", pady=(0, 4))
    tk.Checkbutton(
        p0,
        text="Auto-detectar unidad y cambiar perfil automáticamente",
        variable=var_auto_perfil,
        command=lambda: _fn_toggle_auto_perfil[0](),
        bg=PERG, fg=TINTA, selectcolor=TARJETA_CALIDA,
        activebackground=PERG, activeforeground=TINTA, font=F_PEQ,
    ).grid(row=3, column=0, columnspan=3, sticky="w", pady=(5, 0))

    p1 = panel(col_izq, "01 · ELIGE TU REDOBLE")
    p1.grid_columnconfigure(0, weight=1)
    COMANDO_META = {
        "ataque":   ("Ofensiva",   "Pon · Pon · Pata · Pon",    "#e24a3b"),
        "marcha":   ("Avance",     "Pata · Pata · Pata · Pon",  "#53b847"),
        "defensa":  ("Guardia",    "Chaka · Chaka · Pata · Pon","#e5a922"),
        "carga":    ("Energía",    "Pon · Pon · Chaka · Chaka", "#4a8fe7"),
        "retirada": ("Evasión",    "Pon · Pata · Pon · Pata",   "#b874d8"),
    }
    opciones = ["(ninguno)"] + list(COMANDOS)
    combos, dot_cvs, role_lbls = [], [], []
    for i in range(3):
        slot_row = tk.Frame(p1, bg=TARJETA_CLARA, highlightthickness=1, highlightbackground="#d5be87", bd=0)
        slot_row.grid(row=i, column=0, sticky="ew", pady=(0, 5))
        slot_row.grid_columnconfigure(1, weight=1)
        tk.Label(slot_row, text=f"Comando {i + 1}", bg=TARJETA_CLARA, fg="#4a2e16",
                 font=F_TEXTO, anchor="w").grid(row=0, column=0, sticky="w", padx=(8, 8), pady=5)
        c = combo(slot_row, list(COMANDOS) if i == 0 else opciones, 13)
        c.set("ataque" if i == 0 else "(ninguno)")
        c.grid(row=0, column=1, padx=2, pady=4, sticky="ew")
        meta_wrap = tk.Frame(slot_row, bg=TARJETA_CLARA)
        meta_wrap.grid(row=0, column=2, sticky="e", padx=(6, 8))
        dc = tk.Canvas(meta_wrap, width=44, height=14, bg=TARJETA_CLARA, highlightthickness=0)
        dc.pack(side="left", padx=(0, 4))
        rl = tk.Label(meta_wrap, text="Ofensiva" if i == 0 else "Sin uso", bg=TARJETA_CLARA, fg=BORDE,
                      font=F_MINI, width=8, anchor="e")
        rl.pack(side="left")
        combos.append(c)
        dot_cvs.append(dc)
        role_lbls.append(rl)

    vis_box = tk.Frame(p1, bg="#1d0f08", highlightthickness=1, highlightbackground="#7d522a", bd=0)
    vis_box.grid(row=3, column=0, sticky="ew", pady=(4, 6))
    vis = tk.Canvas(vis_box, width=360, height=74, bg="#1d0f08", highlightthickness=0)
    vis.pack(fill="x", padx=7, pady=7)

    aviso_ini = tk.Frame(p1, bg="#f4ddd2", highlightthickness=1, highlightbackground="#d49e96", bd=0)
    aviso_ini.grid(row=4, column=0, sticky="ew", pady=(2, 0))
    lbl_primero = tk.Label(aviso_ini, text="", bg="#f4ddd2", fg="#8b1b15", font=F_PEQ,
                           anchor="w", justify="left", wraplength=355, padx=8, pady=6)
    lbl_primero.pack(fill="x")

    def leer_secuencia():
        seq = [c.get() for c in combos if c.get() in COMANDOS]
        return seq or ["ataque"]

    def _dibujar_simbolo_tambor(cv, cx, cy, d):
        if d == "pata":
            cv.create_rectangle(cx - 3.8, cy - 3.8, cx + 3.8, cy + 3.8, outline="white", width=1.6)
        elif d == "pon":
            cv.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, outline="white", width=1.6)
        elif d == "chaka":
            cv.create_polygon(cx, cy - 4.4, cx + 4.4, cy + 3.4, cx - 4.4, cy + 3.4,
                              fill="", outline="white", width=1.6)
        else:
            cv.create_line(cx - 3.6, cy - 3.6, cx + 3.6, cy + 3.6, fill="white", width=1.8)
            cv.create_line(cx + 3.6, cy - 3.6, cx - 3.6, cy + 3.6, fill="white", width=1.8)

    def _dibujar_emblema_comando(cv, x0, y0, cmd, acento):
        round_rect(cv, x0, y0, x0 + 28, y0 + 28, r=5, fill="#201109", outline="#7a5430", width=1.0)
        cx, cy = x0 + 14, y0 + 14
        if cmd == "ataque":
            cv.create_line(cx - 6, cy + 6, cx + 5, cy - 5, fill=acento, width=2.2, capstyle="round")
            cv.create_polygon(cx + 2, cy - 7, cx + 8, cy - 8, cx + 7, cy - 2, fill=acento, outline="")
            cv.create_line(cx - 7, cy + 2, cx - 2, cy + 7, fill=acento, width=2.0, capstyle="round")
            cv.create_oval(cx + 4, cy - 7, cx + 7, cy - 4, fill="#ffd27a", outline="")
        elif cmd == "marcha":
            cv.create_line(cx - 5, cy - 8, cx - 5, cy + 8, fill=acento, width=2.2, capstyle="round")
            cv.create_polygon(cx - 4, cy - 8, cx + 6, cy - 5, cx - 4, cy - 1, fill=acento, outline="")
            cv.create_oval(cx + 3, cy + 4, cx + 7, cy + 8, fill="#ffd27a", outline="")
        elif cmd == "defensa":
            cv.create_polygon(cx, cy - 8, cx + 7, cy - 5, cx + 6, cy + 2, cx, cy + 8,
                              cx - 6, cy + 2, cx - 7, cy - 5, fill="#2e2112", outline=acento, width=2.0)
        elif cmd == "carga":
            cv.create_polygon(cx + 2, cy - 8, cx - 5, cy + 1, cx, cy + 1,
                              cx - 2, cy + 8, cx + 5, cy - 1, cx, cy - 1,
                              fill=acento, outline="#ffd27a", width=0.8)
        else:
            cv.create_line(cx + 6, cy, cx - 5, cy, fill=acento, width=2.1, capstyle="round")
            cv.create_line(cx - 1, cy - 4, cx - 6, cy, cx - 1, cy + 4, fill=acento, width=2.1, capstyle="round")
            cv.create_line(cx + 6, cy - 5, cx + 6, cy + 5, fill=acento, width=2.0, capstyle="round")

    def refrescar_primero(*_):
        vis.delete("all")
        activos_cmd = []
        for idx_c, (c, dc, rl) in enumerate(zip(combos, dot_cvs, role_lbls)):
            nombre = c.get()
            dc.delete("all")
            if nombre in COMANDOS:
                meta = COMANDO_META[nombre]
                rl.config(text=meta[0], fg="#4a2e16" if idx_c == 0 else BORDE)
                for j_d, dm in enumerate(COMANDOS[nombre]):
                    dx = 4 + j_d * 10
                    dc.create_oval(dx - 4, 3, dx + 4, 11, fill=TAMBOR[dm][0], outline="#120a06", width=1.0)
                activos_cmd.append(nombre)
            else:
                rl.config(text="Sin uso", fg="#8b6b45")
        if not activos_cmd:
            activos_cmd = ["ataque"]

        card_h = 48
        gap = 5
        top_y = 18
        total_h = top_y + len(activos_cmd) * card_h + max(0, len(activos_cmd) - 1) * gap + 4
        if int(vis.cget("height")) != total_h:
            vis.config(height=total_h)
        vw = max(320, vis.winfo_width() if vis.winfo_width() > 50 else 360)

        vis.create_text(4, 8, text="Secuencia de redoble", anchor="w",
                        font=("Segoe UI", 8, "bold"), fill="#d8b574")
        vis.create_text(vw - 4, 8, text=f"{len(activos_cmd)} {'orden' if len(activos_cmd) == 1 else 'órdenes'} · 4 tiempos",
                        anchor="e", font=("Consolas", 8), fill="#d8b574")

        cola_activa = bool(f.detectar_habilidad and f.accion_habilidad == "siguiente")
        for i, nombre in enumerate(activos_cmd):
            role_txt, chant_txt, acento = COMANDO_META[nombre]
            y0 = top_y + i * (card_h + gap)
            y1 = y0 + card_h
            es_activo = cola_activa and i == min(f.slot_cola_idx, len(activos_cmd) - 1)
            bg_c = "#283b1b" if es_activo else "#331d10"
            bd_c = "#67c450" if es_activo else "#6e4724"
            round_rect(vis, 2, y0, vw - 2, y1, r=7, fill=bg_c, outline=bd_c, width=1.5 if es_activo else 1.0)
            _dibujar_emblema_comando(vis, 10, y0 + 10, nombre, acento)

            titulo = f"#{i + 1} {nombre.upper()}" if cola_activa else nombre.upper()
            if es_activo:
                titulo += " · ACTIVO"
            vis.create_text(45, y0 + 15, text=titulo, anchor="w",
                            font=("Segoe UI", 9, "bold"), fill="#8ce874" if es_activo else "#fff8e1")
            vis.create_text(45, y0 + 33, text=chant_txt, anchor="w",
                            font=("Segoe UI", 7), fill="#d8b574")

            # 4 tambores Patapon unidos por línea de compás
            start_x = vw - 116
            step_x = 30
            cy_d = y0 + 19
            vis.create_line(start_x, cy_d, start_x + 3 * step_x, cy_d, fill="#9a7248", width=2)
            for j, d in enumerate(COMANDOS[nombre]):
                cx = start_x + j * step_x
                vis.create_oval(cx - 11, cy_d - 10, cx + 11, cy_d + 12, fill="#120905", outline="")
                vis.create_oval(cx - 11, cy_d - 11, cx + 11, cy_d + 11, fill=TAMBOR[d][0], outline="#fff4d4", width=1.4)
                _dibujar_simbolo_tambor(vis, cx, cy_d, d)
                vis.create_text(cx, y0 + 38, text=f.teclas[d].upper(), font=("Consolas", 7, "bold"), fill="#ebd6a2")

        if cola_activa and len(activos_cmd) > 1:
            cmd_cola = activos_cmd[min(f.slot_cola_idx, len(activos_cmd) - 1)].upper()
            lbl_primero.config(text=f"Modo cola por habilidad: repetirá {cmd_cola} y pasará al siguiente comando cuando suba una habilidad.")
        else:
            n0 = COMANDOS[leer_secuencia()[0]][0]
            lbl_primero.config(text=f"Al empezar en PPSSPP, toca TÚ los primeros comandos (empieza con {n0.upper()}, "
                                    f"tecla {f.teclas[n0].upper()}). El programa sigue después con mando virtual Xbox.")

    _ultimos_cmds_ui = [[c.get() for c in combos]]

    def _al_cambiar_comando_manual(_e=None):
        _ultimos_cmds_ui[0] = [c.get() for c in combos]
        era_manual = _modo_manual_cmds[0]
        _modo_manual_cmds[0] = True
        auto_detector.marcar_manual(12.0)
        _vaciar_cola_auto_perfil()
        refrescar_primero()
        if not era_manual and bool(var_auto_perfil.get()):
            cola.put(">>> Redoble manual fijado: el auto-detector no cambiará tus comandos ni pondrá otro perfil encima.")
        if not f.activo():
            guardar_config(False)

    def _al_posible_cambio_combo(_e=None):
        act = [c.get() for c in combos]
        if act != _ultimos_cmds_ui[0]:
            _al_cambiar_comando_manual()

    vis.bind("<Configure>", lambda _e: refrescar_primero())
    for c in combos:
        c.bind("<<ComboboxSelected>>", _al_cambiar_comando_manual)
        c.bind("<KeyRelease>", lambda _e: root.after_idle(_al_posible_cambio_combo))
        c.bind("<FocusOut>", _al_posible_cambio_combo)

    p2 = panel(col_izq, "02 · AJUSTES DE BATALLA", expandir=True)
    p2.grid_columnconfigure(2, weight=1)
    p2.grid_rowconfigure(6, weight=1)

    lbl(p2, "BPM base", fg="#4a2e16").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=5)
    e_bpm = entrada(p2, 9, "120.000")
    e_bpm.grid(row=0, column=1, padx=(0, 6), pady=5, ipady=4, sticky="w")

    lbl(p2, "Fase (ms)", fg="#4a2e16").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=5)
    e_fase = entrada(p2, 9, "0")
    e_fase.grid(row=1, column=1, padx=(0, 6), pady=5, ipady=4, sticky="w")

    lbl_fase_aviso = tk.Label(
        p2, text="⚠ Valor extremo (fuera de ±50 ms): poco realista para latencia de audio.",
        bg="#fee2e2", fg=ROJO, font=("Segoe UI", 8, "bold"), anchor="w", justify="left",
        wraplength=280, padx=6, pady=3
    )
    lbl_fase_aviso.grid(row=2, column=1, columnspan=3, sticky="ew", pady=(0, 4))
    lbl_fase_aviso.grid_remove()

    vel_var = tk.DoubleVar(value=1.0)
    box_ritmo = tk.Frame(p2, bg=TARJETA_CALIDA, highlightthickness=1, highlightbackground="#d2bc86", bd=0)
    ritmo_top_row = tk.Frame(box_ritmo, bg=TARJETA_CALIDA)
    ritmo_top_row.pack(fill="x", padx=9, pady=(7, 5))
    lbl_ritmo_top = tk.Label(ritmo_top_row, text="", bg=TARJETA_CALIDA, fg=TINTA, font=F_NUM_PEQ, anchor="w")
    lbl_ritmo_top.pack(side="left")
    lbl_ritmo_scmd = tk.Label(ritmo_top_row, text="", bg=TARJETA_CALIDA, fg=TINTA, font=F_NUM_PEQ, anchor="e")
    lbl_ritmo_scmd.pack(side="right")
    tk.Frame(box_ritmo, bg="#d2bc86", height=1).pack(fill="x", padx=9)
    lbl_ritmo_eff = tk.Label(box_ritmo, text="", bg=TARJETA_CALIDA, fg="#5a3a1e", font=F_MINI,
                             anchor="w", justify="left", wraplength=355, padx=9, pady=6)
    lbl_ritmo_eff.pack(fill="x")

    def refrescar_ritmo_eff(*_):
        b = sanear_bpm(num(e_bpm, float, 120.0))
        v = sanear_velocidad(vel_var.get())
        eff = b * v
        scmd = (8 * 60.0) / eff
        lbl_ritmo_top.config(text=f"Ritmo efectivo: {eff:.1f} BPM")
        lbl_ritmo_scmd.config(text=f"{scmd:.2f} s/cmd")
        lbl_ritmo_eff.config(text=f"En PPSSPP fija Velocidad alternativa = {int(round(v * 100))}% (evita 0% ilimitado para mantener el Fever).")

    def validar_fase_visual(*_):
        val = num(e_fase, float, 0.0)
        extrema = val < -50.0 or val > 50.0
        e_fase.config(
            bg="#fee2e2" if extrema else CAMPO,
            fg=ROJO if extrema else TINTA,
            highlightbackground=ROJO if extrema else BORDE_SUAVE,
            highlightcolor=ROJO if extrema else DORADO,
        )
        if extrema:
            lbl_fase_aviso.grid()
        else:
            lbl_fase_aviso.grid_remove()

    e_bpm.bind("<FocusOut>", refrescar_ritmo_eff)
    e_bpm.bind("<Return>", refrescar_ritmo_eff)
    e_fase.bind("<KeyRelease>", validar_fase_visual)
    e_fase.bind("<FocusOut>", validar_fase_visual)
    e_fase.bind("<Return>", validar_fase_visual)

    def poner_vel(v):
        v = sanear_velocidad(v)
        vel_var.set(v)
        f.set_velocidad(v)
        for val, bt in botones_vel.items():
            es_activo = abs(val - v) < 0.01
            bt.config(
                bg=VERDE if es_activo else "#e5cc93",
                fg="white" if es_activo else TINTA,
                activebackground="#498f32" if es_activo else "#fff4d4",
                activeforeground="white" if es_activo else TINTA,
            )
        refrescar_ritmo_eff()

    def ajustar_fase(ms):
        if f.activo():
            f.mover_fase(ms)
            actual = f.fase_ms
        else:
            actual = sanear_fase(num(e_fase, float, 0.0) + ms)
        poner(e_fase, f"{actual:.0f}")
        validar_fase_visual()

    def ajustar_bpm(d):
        if f.activo():
            f.mover_bpm(d)
            actual = f.bpm
        else:
            actual = sanear_bpm(num(e_bpm, float, 120.0) + d)
        poner(e_bpm, f"{actual:.3f}")
        refrescar_ritmo_eff()

    fb = tk.Frame(p2, bg=PERG)
    fb.grid(row=0, column=2, columnspan=2, sticky="w")
    for d in (-0.01, -0.001, 0.001, 0.01):
        btn(fb, f"{d:+g}", lambda d=d: ajustar_bpm(d), MARRON, ("Consolas", 8, "bold"), padx=6, pady=4).pack(side="left", padx=(0, 3))

    fp = tk.Frame(p2, bg=PERG)
    fp.grid(row=1, column=2, columnspan=2, sticky="w")
    for d in (-10, -2, 2, 10):
        btn(fp, f"{d:+d}", lambda d=d: ajustar_fase(d), MARRON, ("Consolas", 8, "bold"), padx=6, pady=4).pack(side="left", padx=(0, 3))

    lbl(p2, "Toco al inicio", fg="#4a2e16").grid(row=3, column=0, sticky="w", padx=(0, 8), pady=5)
    fn = tk.Frame(p2, bg=PERG)
    fn.grid(row=3, column=1, columnspan=3, sticky="w", pady=5)
    def _validar_ncmd(val):
        if val == '':
            return True
        try:
            v = int(val)
            return 1 <= v <= 3
        except ValueError:
            return False
    vcmd_ncmd = root.register(_validar_ncmd)
    sp_ncmd = tk.Spinbox(
        fn, from_=1, to=3, width=4, bg=CAMPO, fg=TINTA, font=F_NUM,
        relief="flat", bd=0, justify="center", buttonbackground=TARJETA_CALIDA,
        highlightthickness=1, highlightbackground=BORDE_SUAVE, highlightcolor=DORADO,
        validate="key", validatecommand=(vcmd_ncmd, '%P')
    )
    sp_ncmd.delete(0, "end")
    sp_ncmd.insert(0, "2")
    _vincular_feedback_entrada(sp_ncmd)
    sp_ncmd.pack(side="left", ipady=2)
    lbl(fn, "  comando(s)", fuente=F_PEQ, fg=BORDE).pack(side="left")

    lbl(p2, "Parar tras", fg="#4a2e16").grid(row=4, column=0, sticky="w", padx=(0, 8), pady=5)
    fl = tk.Frame(p2, bg=PERG)
    fl.grid(row=4, column=1, columnspan=3, sticky="w", pady=5)
    e_ciclos = entrada(fl, 5, 0)
    e_ciclos.pack(side="left", ipady=4)
    lbl(fl, " cmd   ", fuente=F_PEQ, fg=BORDE).pack(side="left")
    e_horas = entrada(fl, 4, 0)
    e_horas.pack(side="left", ipady=4)
    lbl(fl, " h (0 = ∞)", fuente=F_PEQ, fg=BORDE).pack(side="left")

    lbl(p2, "Turbo PPSSPP", fg="#4a2e16").grid(row=5, column=0, sticky="w", padx=(0, 8), pady=6)
    fv_wrap = tk.Frame(p2, bg="#e5cc93", highlightthickness=1, highlightbackground="#b89862", bd=0)
    fv_wrap.grid(row=5, column=1, columnspan=3, sticky="w", pady=6)
    fv = tk.Frame(fv_wrap, bg="#e5cc93")
    fv.pack(padx=3, pady=3)
    botones_vel = {}
    for v in (1.0, 1.5, 2.0, 3.0, 4.0):
        es_def = (v == 1.0)
        bt = tk.Button(
            fv, text=f"{v:g}x", command=lambda v=v: poner_vel(v),
            bg=VERDE if es_def else "#e5cc93", fg="white" if es_def else TINTA,
            activebackground="#498f32" if es_def else "#fff4d4",
            activeforeground="white" if es_def else TINTA,
            relief="flat", bd=0, highlightthickness=0, font=("Consolas", 9, "bold"),
            cursor="hand2", padx=8, pady=2
        )
        bt.bind("<Enter>", lambda _e, w=bt, val=v: w.config(bg="#f5e6bf") if abs(vel_var.get() - val) >= 0.01 else None)
        bt.bind("<Leave>", lambda _e, w=bt, val=v: w.config(bg="#e5cc93") if abs(vel_var.get() - val) >= 0.01 else None)
        bt.pack(side="left", padx=1)
        botones_vel[v] = bt

    box_ritmo.grid(row=7, column=0, columnspan=4, sticky="sew", pady=(8, 0))
    refrescar_ritmo_eff()

    # ======================================================= COLUMNA CENTRAL
    p4 = panel(col_med, "TAMBORES EN VIVO (MANDO XBOX)")
    tambores = tk.Canvas(p4, height=116, bg=PERG, highlightthickness=0, cursor="hand2")
    tambores.pack(fill="x", pady=(0, 2))
    ovalos, halos, arcos, aro_estado = {}, {}, {}, {d: "neutro" for d in ("pata", "pon", "chaka", "don")}

    def destello(nombre):
        if nombre in ovalos:
            tambores.itemconfig(ovalos[nombre], fill=TAMBOR[nombre][1])
            tambores.itemconfig(halos[nombre], outline=TAMBOR[nombre][1], width=2.8)
            def _apagar(n=nombre):
                if n in ovalos:
                    tambores.itemconfig(ovalos[n], fill=TAMBOR[n][0])
                    tambores.itemconfig(halos[n], outline="", width=0)
            root.after(140, _apagar)

    def toque_manual_tambor(nombre):
        destello(nombre)
        cola.put(f"Tambor {nombre.upper()} (Xbox {BOTONES[nombre]} · tecla {f.teclas[nombre].upper()})")

    _tambores_w = [0]

    def dibujar_tambores(_ev=None):
        tw = max(320, tambores.winfo_width() if tambores.winfo_width() > 50 else 380)
        if tw == _tambores_w[0] and ovalos:
            return
        _tambores_w[0] = tw
        tambores.delete("all")
        ovalos.clear()
        halos.clear()
        arcos.clear()
        span = tw / 4.0
        cy = 46
        for i, nombre in enumerate(("pata", "pon", "chaka", "don")):
            cx = int(span * (i + 0.5))
            t_tag = f"drum_{nombre}"
            est = aro_estado.get(nombre, "neutro")
            halos[nombre] = tambores.create_oval(cx - 42, cy - 42, cx + 42, cy + 42, fill="", outline="", tags=t_tag)
            tambores.create_oval(cx - 25, cy - 23, cx + 27, cy + 29, fill="#c4ae7c", outline="", tags=t_tag)
            arcos[nombre] = [tambores.create_arc(cx - 36, cy - 36, cx + 36, cy + 36, start=k * 60, extent=55,
                                                 style="arc", outline=ARCO[k] if est == "arcoiris" else COLOR_ARO.get(est, COLOR_ARO["neutro"]),
                                                 width=5.5, tags=t_tag) for k in range(6)]
            ovalos[nombre] = tambores.create_oval(cx - 25, cy - 25, cx + 25, cy + 25, fill=TAMBOR[nombre][0], outline=NEGRO, width=2.4, tags=t_tag)
            tambores.create_oval(cx - 22, cy - 22, cx + 22, cy + 22, fill="", outline="#f6ead0", width=1.2, tags=t_tag)
            tambores.create_arc(cx - 18, cy - 19, cx + 18, cy + 15, start=35, extent=110, style="arc", outline="#fff9eb", width=1.3, tags=t_tag)
            if nombre == "pata":
                tambores.create_rectangle(cx - 9, cy - 9, cx + 9, cy + 9, outline="white", width=3.4, tags=t_tag)
            elif nombre == "pon":
                tambores.create_oval(cx - 10, cy - 10, cx + 10, cy + 10, outline="white", width=3.4, tags=t_tag)
            elif nombre == "chaka":
                tambores.create_polygon(cx, cy - 11, cx - 11, cy + 9, cx + 11, cy + 9, outline="white", fill="", width=3.4, tags=t_tag)
            else:
                tambores.create_line(cx - 9, cy - 9, cx + 9, cy + 9, fill="white", width=3.8, tags=t_tag)
                tambores.create_line(cx - 9, cy + 9, cx + 9, cy - 9, fill="white", width=3.8, tags=t_tag)
            tambores.create_text(cx, 100, text=f"{nombre.upper()} · {TECLAS[nombre].upper()}", font=("Segoe UI", 9, "bold"), fill=TINTA, tags=t_tag)
            tambores.tag_bind(t_tag, "<Button-1>", lambda _e, n=nombre: toque_manual_tambor(n))

    tambores.bind("<Configure>", dibujar_tambores)
    dibujar_tambores()

    def poner_aro(nombre, estado):
        if nombre not in arcos:
            return
        aro_estado[nombre] = estado
        for k, a in enumerate(arcos[nombre]):
            tambores.itemconfig(a, outline=ARCO[k] if estado == "arcoiris" else COLOR_ARO.get(estado, COLOR_ARO["neutro"]))

    angulo = [0]

    def _ui_oculta():
        if _en_bandeja[0]:
            return True
        try:
            return str(root.state()) in ("iconic", "withdrawn")
        except Exception:
            return False

    def animar_aros():
        if _ui_oculta():
            root.after(450, animar_aros)
            return
        activos = [nombre for nombre, est in aro_estado.items() if est == "arcoiris"]
        if activos:
            angulo[0] = (angulo[0] + 14) % 360
            for nombre in activos:
                for k, a in enumerate(arcos[nombre]):
                    tambores.itemconfig(a, start=(k * 60 + angulo[0]) % 360)
            root.after(100, animar_aros)
        else:
            root.after(350, animar_aros)

    box_vivo = tk.Frame(p4, bg=TARJETA_CLARA, highlightthickness=1, highlightbackground="#d5be87", bd=0)
    box_vivo.pack(fill="x", pady=(4, 4))
    ind_vivo = tk.Frame(box_vivo, bg=ROJO, width=5)
    ind_vivo.pack(side="left", fill="y")
    lbl_vivo = tk.Label(box_vivo, text="En espera", bg=TARJETA_CLARA, fg=ROJO, font=("Consolas", 9, "bold"),
                        anchor="center", justify="center", pady=5)
    lbl_vivo.pack(side="left", fill="x", expand=True)

    box_perf = tk.Frame(p4, bg=TARJETA_CLARA, highlightthickness=1, highlightbackground="#d5be87", bd=0)
    box_perf.pack(fill="x", pady=(0, 5))
    lbl_perf_tit = tk.Label(box_perf, text="Perfect seguidos:", bg=TARJETA_CLARA, fg=TINTA, font=F_MINI, anchor="w")
    lbl_perf_tit.pack(side="left", padx=(8, 4), pady=3)
    lbl_perf_val = tk.Label(box_perf, text="0", bg=TARJETA_CLARA, fg=TINTA, font=("Consolas", 10, "bold"), anchor="w")
    lbl_perf_val.pack(side="left", pady=3)
    lbl_perf_meta = tk.Label(box_perf, text="Récord: 0 · Tasa: 100%", bg=TARJETA_CLARA, fg=BORDE,
                             font=("Consolas", 8, "bold"), anchor="e")
    lbl_perf_meta.pack(side="right", padx=(4, 8), pady=3)

    box_onda = tk.Frame(p4, bg="#160d07", highlightthickness=1, highlightbackground="#8b5d2c", bd=0)
    box_onda.pack(fill="x", pady=(0, 5))
    onda_top = tk.Frame(box_onda, bg="#22140b")
    onda_top.pack(fill="x")
    tk.Label(onda_top, text="Pulso en vivo (±8 ms)", bg="#22140b", fg="#ffd27a",
             font=("Consolas", 8, "bold"), anchor="w").pack(side="left", padx=(6, 4), pady=2)
    lbl_onda_meta = tk.Label(onda_top, text="Jitter 0.0ms · Pico 0.0ms · 0 saltos", bg="#22140b", fg="#8ae896",
                             font=("Consolas", 8, "bold"), anchor="e")
    lbl_onda_meta.pack(side="right", padx=(4, 6), pady=2)
    cv_onda = tk.Canvas(box_onda, height=38, bg="#160d07", highlightthickness=0, bd=0)
    cv_onda.pack(fill="x", padx=2, pady=(1, 2))
    _onda_firma = [None]

    def dibujar_onda_ritmo(forzar=False):
        muestras = f.obtener_pulso_ritmo()
        w = cv_onda.winfo_width()
        h = cv_onda.winfo_height()
        if w < 80 or h < 20:
            return
        ult_idx = muestras[-1]["idx"] if muestras else 0
        firma = (w, h, len(muestras), ult_idx, bool(f.activo()))
        if not forzar and firma == _onda_firma[0]:
            return
        _onda_firma[0] = firma
        cv_onda.delete("all")
        cy = h * 0.5
        escala = (h * 0.42) / 8.0  # ±8 ms a escala completa

        def py_o(ms_val):
            v = max(-8.0, min(8.0, float(ms_val)))
            return cy - v * escala

        # Zona estable ±2 ms y umbral de micro-stutter ±4 ms
        cv_onda.create_rectangle(0, py_o(2.0), w, py_o(-2.0), fill="#1b2b18", outline="")
        for lim in (4.0, -4.0):
            yl = py_o(lim)
            cv_onda.create_line(0, yl, w, yl, fill="#6b4418", width=1, dash=(3, 3))
        cv_onda.create_line(0, cy, w, cy, fill="#7c5b34", width=1)

        if not muestras:
            cv_onda.create_text(w * 0.5, cy, text="Esperando pulsos de compás...", fill="#8f724d", font=("Consolas", 8))
            lbl_onda_meta.config(text="Jitter 0.0ms · Pico 0.0ms · 0 saltos", fg="#cbb47d")
            return

        slots = 32
        rec = muestras[-slots:]
        paso = max(4.0, (w - 14) / max(1, slots - 1))
        x_ini = w - 7 - (len(rec) - 1) * paso
        pts = []
        for i, m in enumerate(rec):
            d = float(m["desvio_ms"])
            ad = abs(d)
            x = x_ini + i * paso
            y = py_o(d)
            pts.extend((x, y))
            col = "#ff5a5f" if ad >= 4.0 else ("#facc15" if ad > 1.8 else "#5ce08a")
            cv_onda.create_line(x, cy, x, y, fill=col, width=3 if ad >= 4.0 else 2)
            if ad >= 4.0 or i == len(rec) - 1:
                r = 3.0 if ad >= 4.0 else 2.2
                cv_onda.create_oval(x - r, y - r, x + r, y + r, fill=col, outline="#fff8e1" if i == len(rec) - 1 else "", width=1)
        if len(pts) >= 4:
            cv_onda.create_line(*pts, fill="#ffe08a", width=1.2)

        est = evaluar_estabilidad_pulso(rec, umbral_stutter_ms=4.0, limite=slots)
        col_m = "#ff6b6b" if est["estado"] == "stutter" else ("#ffd27a" if est["estado"] == "aviso" else "#8ae896")
        lbl_onda_meta.config(
            text=f"Jitter {est['rms_ms']:.1f}ms · Pico {est['pico_ms']:.1f}ms · {est['saltos']} saltos",
            fg=col_m,
        )

    cv_onda.bind("<Configure>", lambda _e: dibujar_onda_ritmo(forzar=True))

    med_wrap = tk.Frame(p4, bg="#d8c690", highlightthickness=1, highlightbackground="#b89862", bd=0)
    med_wrap.pack(fill="x", pady=(2, 2))
    medidor = tk.Canvas(med_wrap, height=11, bg="#d8c690", highlightthickness=0)
    medidor.pack(fill="x")
    relleno_med = medidor.create_rectangle(0, 0, 320, 13, fill=VERDE, outline="")

    margen_row = tk.Frame(p4, bg=PERG)
    margen_row.pack(fill="x", pady=(2, 5))
    lbl_margen = tk.Label(margen_row, text="Margen de sincronía estimado", bg=PERG, fg=BORDE, font=F_MINI, anchor="w")
    lbl_margen.pack(side="left")
    lbl_margen_pct = tk.Label(margen_row, text="88%", bg=PERG, fg=BORDE, font=("Consolas", 8, "bold"), anchor="e")
    lbl_margen_pct.pack(side="right")

    fm = tk.Frame(p4, bg=PERG)
    fm.pack(fill="x", pady=(0, 6))
    fm.grid_columnconfigure(0, weight=1)
    fm.grid_columnconfigure(1, weight=1)
    btn(fm, "Fever sigue bien", f.marcar_fever_bien, VERDE, pady=5).grid(row=0, column=0, sticky="ew", padx=(0, 3))
    btn(fm, "Se perdió el Fever", f.marcar_fever_perdido, ROJO, pady=5).grid(row=0, column=1, sticky="ew", padx=(3, 0))

    mapa_xb = tk.Frame(p4, bg=PERG)
    mapa_xb.pack(fill="x")
    mapa_xb.grid_columnconfigure(0, weight=1)
    mapa_xb.grid_columnconfigure(1, weight=1)
    for idx_m, d_m in enumerate(("pata", "pon", "chaka", "don")):
        cel = tk.Frame(mapa_xb, bg=TARJETA_CLARA, highlightthickness=1, highlightbackground="#d5be87", bd=0)
        cel.grid(row=idx_m // 2, column=idx_m % 2, sticky="ew",
                 padx=(0, 3) if idx_m % 2 == 0 else (3, 0), pady=2)
        tk.Label(cel, text="●", bg=TARJETA_CLARA, fg=TAMBOR[d_m][0], font=("Segoe UI", 9, "bold")).pack(side="left", padx=(7, 3), pady=3)
        tk.Label(cel, text=d_m.upper(), bg=TARJETA_CLARA, fg=TINTA, font=("Segoe UI", 8, "bold")).pack(side="left")
        tk.Label(cel, text=f"Xbox {BOTONES[d_m]} · {TECLAS[d_m].upper()}", bg=TARJETA_CLARA, fg=BORDE,
                 font=("Consolas", 8, "bold")).pack(side="right", padx=(2, 7))

    p5 = panel(col_med, "AFINADOR DE RITMO Y PPSSPP", expandir=True)
    var_audio = tk.BooleanVar(value=True)
    var_auto = tk.BooleanVar(value=True)
    var_ia = tk.BooleanVar(value=True)
    var_sonido = tk.BooleanVar(value=False)
    var_hab = tk.BooleanVar(value=True)
    var_notif_win = tk.BooleanVar(value=True)
    f.usar_audio = bool(var_audio.get())
    f.auto_bpm = bool(var_auto.get())
    f.ia_activa = bool(var_ia.get())
    f.sonido_fever = bool(var_sonido.get())
    f.notif_windows = bool(var_notif_win.get())
    ACCION_HAB_OPCIONES = [
        ("Pausar y avisar", "pausar"),
        ("Siguiente comando (cola)", "siguiente"),
        ("Detener auto-farm", "detener"),
        ("Solo avisar (seguir)", "avisar"),
    ]
    ACCION_LABEL_A_CLAVE = dict(ACCION_HAB_OPCIONES)
    ACCION_CLAVE_A_LABEL = {k: lbl_h for lbl_h, k in ACCION_HAB_OPCIONES}
    var_accion_hab = tk.StringVar(value="Pausar y avisar")

    toggle_card(p5, "Sincronizar con el audio del juego (WASAPI anti-deriva)", var_audio,
                lambda: f.activar_audio(var_audio.get()))
    toggle_card(p5, "Aplicar el BPM automático / FLL (recomendado)", var_auto,
                lambda: setattr(f, "auto_bpm", bool(var_auto.get())))
    toggle_card(p5, "Piloto IA autónomo (visión de movimientos + aprendizaje)", var_ia,
                lambda: f.activar_ia(var_ia.get()))
    toggle_card(p5, "Notificaciones sonoras al perder o recuperar el Fever", var_sonido,
                lambda: setattr(f, "sonido_fever", bool(var_sonido.get())))

    box_hab = tk.Frame(p5, bg=TARJETA_CLARA, highlightthickness=1, highlightbackground="#cbb47d", bd=0)
    box_hab.pack(fill="x", pady=(0, 5))

    def actualizar_hab_cfg(*_):
        f.activar_detectar_habilidad(var_hab.get(), ACCION_LABEL_A_CLAVE.get(var_accion_hab.get(), "pausar"))
        f.notif_windows = bool(var_notif_win.get())
        estado_w = "readonly" if f.detectar_habilidad else "disabled"
        cb_accion_hab.config(state=estado_w)
        bt_sim_hab.config(state="normal" if f.detectar_habilidad else "disabled")
        refrescar_primero()

    row_hab_top = tk.Frame(box_hab, bg=TARJETA_CLARA, cursor="hand2")
    row_hab_top.pack(fill="x", padx=8, pady=(5, 4))
    cv_hab_chk = tk.Canvas(row_hab_top, width=16, height=16, bg=TARJETA_CLARA, highlightthickness=0, cursor="hand2")
    cv_hab_chk.pack(side="left", padx=(0, 8), pady=1)
    lbl_hab_chk = tk.Label(
        row_hab_top, text="Detectar subida de habilidad (Madwig QoL en pantalla + audio)",
        bg=TARJETA_CLARA, fg=TINTA, font=F_PEQ, anchor="w", justify="left", cursor="hand2"
    )
    lbl_hab_chk.pack(side="left", fill="x", expand=True)

    def _redibujar_hab_chk(*_):
        cv_hab_chk.delete("all")
        if bool(var_hab.get()):
            round_rect(cv_hab_chk, 1, 1, 15, 15, r=4, fill=VERDE, outline="#254d18", width=1.2)
            cv_hab_chk.create_line(4, 8, 7, 11.5, 12.5, 4.5, fill="white", width=2.0, capstyle="round", joinstyle="round")
        else:
            round_rect(cv_hab_chk, 1, 1, 15, 15, r=4, fill=CAMPO, outline="#8b6b45", width=1.2)

    def _pulsar_hab_chk(_ev=None):
        var_hab.set(not bool(var_hab.get()))
        actualizar_hab_cfg()

    var_hab.trace_add("write", _redibujar_hab_chk)
    _redibujar_hab_chk()
    for _w in (row_hab_top, cv_hab_chk, lbl_hab_chk):
        _w.bind("<Button-1>", _pulsar_hab_chk)

    row_hab_acc = tk.Frame(box_hab, bg=TARJETA_CLARA)
    row_hab_acc.pack(fill="x", padx=8, pady=(0, 4))
    lbl_hab_acc = tk.Label(row_hab_acc, text="Al subir:", bg=TARJETA_CLARA, fg=BORDE, font=F_MINI)
    lbl_hab_acc.pack(side="left", padx=(0, 5))

    row_hab_win = tk.Frame(box_hab, bg=TARJETA_CLARA)
    row_hab_win.pack(fill="x", padx=8, pady=(0, 6))
    cv_nw_chk = tk.Canvas(row_hab_win, width=15, height=15, bg=TARJETA_CLARA, highlightthickness=0, cursor="hand2")
    cv_nw_chk.pack(side="left", padx=(0, 6), pady=1)
    lbl_nw_chk = tk.Label(
        row_hab_win, text="Notificación de Windows al subir habilidad",
        bg=TARJETA_CLARA, fg=TINTA, font=F_MINI, anchor="w", justify="left", cursor="hand2"
    )
    lbl_nw_chk.pack(side="left", fill="x", expand=True)

    def _redibujar_nw_chk(*_):
        cv_nw_chk.delete("all")
        if bool(var_notif_win.get()):
            round_rect(cv_nw_chk, 1, 1, 14, 14, r=3.5, fill=VERDE, outline="#254d18", width=1.1)
            cv_nw_chk.create_line(3.5, 7.5, 6.5, 10.5, 11.5, 4.2, fill="white", width=1.8, capstyle="round", joinstyle="round")
        else:
            round_rect(cv_nw_chk, 1, 1, 14, 14, r=3.5, fill=CAMPO, outline="#8b6b45", width=1.1)

    def _pulsar_nw_chk(_ev=None):
        var_notif_win.set(not bool(var_notif_win.get()))
        actualizar_hab_cfg()

    var_notif_win.trace_add("write", _redibujar_nw_chk)
    _redibujar_nw_chk()
    for _w in (cv_nw_chk, lbl_nw_chk):
        _w.bind("<Button-1>", _pulsar_nw_chk)

    bt_test_nw = btn(
        row_hab_win, "Probar aviso",
        lambda: (actualizar_hab_cfg(), f.probar_notificacion_windows()),
        AZUL, ("Segoe UI", 8, "bold"), padx=8, pady=1
    )
    bt_test_nw.pack(side="right")

    def _hover_hab(encima):
        bg_h = "#fffdf4" if encima else TARJETA_CLARA
        bd_h = DORADO if encima else "#cbb47d"
        box_hab.config(bg=bg_h, highlightbackground=bd_h)
        row_hab_top.config(bg=bg_h)
        cv_hab_chk.config(bg=bg_h)
        lbl_hab_chk.config(bg=bg_h)
        row_hab_acc.config(bg=bg_h)
        lbl_hab_acc.config(bg=bg_h)
        row_hab_win.config(bg=bg_h)
        cv_nw_chk.config(bg=bg_h)
        lbl_nw_chk.config(bg=bg_h)

    for _w in (box_hab, row_hab_top, cv_hab_chk, lbl_hab_chk, row_hab_acc, lbl_hab_acc, row_hab_win, cv_nw_chk, lbl_nw_chk):
        _w.bind("<Enter>", lambda _e: _hover_hab(True), add="+")
        _w.bind("<Leave>", lambda _e: _hover_hab(False), add="+")

    cb_accion_hab = ttk.Combobox(
        row_hab_acc, textvariable=var_accion_hab,
        values=[lbl_h for lbl_h, _ in ACCION_HAB_OPCIONES],
        state="readonly", width=20, style="Patapon.TCombobox", font=F_MINI
    )
    cb_accion_hab.pack(side="left", fill="x", expand=True, padx=(0, 5))
    cb_accion_hab.bind("<<ComboboxSelected>>", actualizar_hab_cfg)
    bt_sim_hab = btn(
        row_hab_acc, "Simular subida",
        lambda: (actualizar_hab_cfg(), f.procesar_subida_habilidad("prueba", confianza=0.92, progreso_real=(f.comandos_hechos - f._ultimo_hab_cmd) >= f.detector_hab.min_cmds) if f.detectar_habilidad else None),
        DORADO, ("Segoe UI", 8, "bold"), padx=8, pady=2
    )
    bt_sim_hab.pack(side="right")

    MODO_MANDO_OPCIONES = [
        ("Mando Xbox (ViGEmBus · 2.º plano)", "xbox"),
        ("Solo ventana PPSSPP (teclas · cero mando)", "ventana"),
    ]
    MODO_LABEL_A_CLAVE = dict(MODO_MANDO_OPCIONES)
    MODO_CLAVE_A_LABEL = {k: lbl_m for lbl_m, k in MODO_MANDO_OPCIONES}
    var_modo_mando = tk.StringVar(value=MODO_MANDO_OPCIONES[0][0])
    var_aislar_juego = tk.BooleanVar(value=True)
    _mando_cfg_listo = [False]

    box_mando = tk.Frame(p5, bg=TARJETA_CLARA, highlightthickness=1, highlightbackground="#cbb47d", bd=0)
    box_mando.pack(fill="x", pady=(0, 5))

    row_mando_top = tk.Frame(box_mando, bg=TARJETA_CLARA)
    row_mando_top.pack(fill="x", padx=8, pady=(5, 3))
    lbl_mando_tit = tk.Label(row_mando_top, text="Control PPSSPP:", bg=TARJETA_CLARA, fg=TINTA, font=F_MINI)
    lbl_mando_tit.pack(side="left", padx=(0, 6))
    cb_modo_mando = ttk.Combobox(
        row_mando_top, textvariable=var_modo_mando,
        values=[lbl_m for lbl_m, _ in MODO_MANDO_OPCIONES],
        state="readonly", width=28, style="Patapon.TCombobox", font=F_MINI
    )
    cb_modo_mando.pack(side="left", fill="x", expand=True)

    row_mando_ais = tk.Frame(box_mando, bg=TARJETA_CLARA, cursor="hand2")
    row_mando_ais.pack(fill="x", padx=8, pady=(0, 5))
    cv_ais_chk = tk.Canvas(row_mando_ais, width=15, height=15, bg=TARJETA_CLARA, highlightthickness=0, cursor="hand2")
    cv_ais_chk.pack(side="left", padx=(0, 6), pady=1)
    lbl_ais_chk = tk.Label(
        row_mando_ais, text="Pausar y liberar mando Xbox si juego otra cosa",
        bg=TARJETA_CLARA, fg=TINTA, font=F_MINI, anchor="w", justify="left", cursor="hand2"
    )
    lbl_ais_chk.pack(side="left", fill="x", expand=True)

    def _redibujar_ais_chk(*_):
        cv_ais_chk.delete("all")
        es_xbox = MODO_LABEL_A_CLAVE.get(var_modo_mando.get(), "xbox") == "xbox"
        cur_ais = "hand2" if es_xbox else "arrow"
        row_mando_ais.config(cursor=cur_ais)
        cv_ais_chk.config(cursor=cur_ais)
        lbl_ais_chk.config(cursor=cur_ais)
        if not es_xbox:
            round_rect(cv_ais_chk, 1, 1, 14, 14, r=3.5, fill="#e4d6b5", outline="#9c835c", width=1.1)
            cv_ais_chk.create_line(3.5, 7.5, 6.5, 10.5, 11.5, 4.2, fill=VERDE, width=1.8, capstyle="round", joinstyle="round")
            lbl_ais_chk.config(text="Sin mando Xbox: no interfiere con otros juegos", fg=VERDE)
        elif bool(var_aislar_juego.get()):
            round_rect(cv_ais_chk, 1, 1, 14, 14, r=3.5, fill=VERDE, outline="#254d18", width=1.1)
            cv_ais_chk.create_line(3.5, 7.5, 6.5, 10.5, 11.5, 4.2, fill="white", width=1.8, capstyle="round", joinstyle="round")
            lbl_ais_chk.config(text="Pausar y liberar mando Xbox si juego otra cosa", fg=TINTA)
        else:
            round_rect(cv_ais_chk, 1, 1, 14, 14, r=3.5, fill=CAMPO, outline="#8b6b45", width=1.1)
            lbl_ais_chk.config(text="Pausar y liberar mando Xbox si juego otra cosa", fg=MARRON)

    def _hover_mando(encima):
        bg_h = "#fffdf4" if encima else TARJETA_CLARA
        bd_h = DORADO if encima else "#cbb47d"
        box_mando.config(bg=bg_h, highlightbackground=bd_h)
        row_mando_top.config(bg=bg_h)
        lbl_mando_tit.config(bg=bg_h)
        row_mando_ais.config(bg=bg_h)
        cv_ais_chk.config(bg=bg_h)
        lbl_ais_chk.config(bg=bg_h)

    for _w in (box_mando, row_mando_top, lbl_mando_tit, row_mando_ais, cv_ais_chk, lbl_ais_chk):
        _w.bind("<Enter>", lambda _e: _hover_mando(True), add="+")
        _w.bind("<Leave>", lambda _e: _hover_mando(False), add="+")

    def actualizar_mando_cfg(*_, avisar=False, guardar=True):
        modo_cl = MODO_LABEL_A_CLAVE.get(var_modo_mando.get(), "xbox")
        aislar = bool(var_aislar_juego.get())
        f.configurar_mando(modo_cl, aislar)
        _redibujar_ais_chk()
        if avisar:
            if modo_cl == "ventana":
                cola.put(">>> Control PPSSPP: modo ventana directa (teclas A/X/S/Z · sin mando Xbox).")
            else:
                cola.put(f">>> Control PPSSPP: mando Xbox ViGEmBus (aislar otros juegos: {'sí' if aislar else 'no'}).")
        if guardar and _mando_cfg_listo[0]:
            guardar_config(False)

    def _pulsar_ais_chk(_ev=None):
        if MODO_LABEL_A_CLAVE.get(var_modo_mando.get(), "xbox") != "xbox":
            return
        var_aislar_juego.set(not bool(var_aislar_juego.get()))
        actualizar_mando_cfg(avisar=True)

    var_aislar_juego.trace_add("write", _redibujar_ais_chk)
    cb_modo_mando.bind("<<ComboboxSelected>>", lambda _e: actualizar_mando_cfg(avisar=True))
    for _w in (row_mando_ais, cv_ais_chk, lbl_ais_chk):
        _w.bind("<Button-1>", _pulsar_ais_chk)
    _redibujar_ais_chk()

    box_ia = tk.Frame(p5, bg=TARJETA_CLARA, highlightthickness=1, highlightbackground="#d9c592", bd=0)
    box_ia.pack(fill="x", pady=(2, 4))
    lbl_ia = tk.Label(box_ia, text="IA visual y memoria: esperando inicio (autofarm_ia_memoria.json)",
                      bg=TARJETA_CLARA, fg=VERDE, font=("Consolas", 8, "bold"), anchor="w", justify="left",
                      wraplength=355, padx=8, pady=5)
    lbl_ia.pack(fill="x")

    box_enlace = tk.Frame(p5, bg=TARJETA_CALIDA, highlightthickness=1, highlightbackground="#d2bc86", bd=0)
    box_enlace.pack(fill="x", pady=(0, 5))
    row_ppsspp = tk.Frame(box_enlace, bg=TARJETA_CALIDA)
    row_ppsspp.pack(fill="x", padx=8, pady=(4, 1))
    lbl_dot_ppsspp = tk.Label(row_ppsspp, text="●", bg=TARJETA_CALIDA, fg=DORADO, font=("Segoe UI", 8, "bold"))
    lbl_dot_ppsspp.pack(side="left", padx=(0, 4))
    lbl_ppsspp = tk.Label(row_ppsspp, text="Buscando ventana de PPSSPP...", bg=TARJETA_CALIDA, fg=MARRON,
                          font=F_MINI, anchor="w", justify="left", wraplength=330)
    lbl_ppsspp.pack(side="left", fill="x", expand=True)

    row_audio = tk.Frame(box_enlace, bg=TARJETA_CALIDA)
    row_audio.pack(fill="x", padx=8, pady=1)
    lbl_dot_audio = tk.Label(row_audio, text="●", bg=TARJETA_CALIDA, fg=BORDE, font=("Segoe UI", 8, "bold"))
    lbl_dot_audio.pack(side="left", padx=(0, 4))
    lbl_audio = tk.Label(row_audio, text="WASAPI: listo (se activa al empezar)", bg=TARJETA_CALIDA, fg=MARRON,
                         font=F_MINI, anchor="w", justify="left", wraplength=330)
    lbl_audio.pack(side="left", fill="x", expand=True)

    lbl_sug = tk.Label(box_enlace, text="", bg=TARJETA_CALIDA, fg=TINTA,
                       font=F_MINI, anchor="w", justify="left", wraplength=350)
    lbl_sug.pack(fill="x", padx=8, pady=(1, 4))

    def aplicar_sug():
        if f.aplicar_bpm_sugerido():
            poner(e_bpm, f"{f.bpm:.3f}")
            refrescar_ritmo_eff()

    def probar_audio():
        if f.activo() and f.audio is not None:
            est = f.audio.ultimo
            dev_txt = f" [{f.audio.dispositivo_nombre}]" if f.audio.dispositivo_nombre else ""
            if est:
                bpm_eff = 60.0 / est["periodo"]
                cola.put(f"WASAPI en vivo{dev_txt}: {bpm_eff:.2f} BPM efectivos · confianza {est['conf']:.2f} ({f.audio_estado}).")
            else:
                cola.put(f"WASAPI en vivo{dev_txt}: escuchando aún ({f.audio_estado}). Asegúrate de que PPSSPP tenga sonido.")
            return
        p0 = 60.0 / (sanear_bpm(num(e_bpm, float, 120.0)) * sanear_velocidad(vel_var.get()))
        def tarea():
            cola.put("Escuchando el audio 12 s... deja sonar PPSSPP (con sonido, en una misión).")
            try:
                msg = AudioSync(lambda m: cola.put(str(m))).probar(p0, 12)
            except Exception as e:
                msg = f"ERROR: {e}"
            cola.put(msg)
        threading.Thread(target=tarea, daemon=True).start()

    fa = tk.Frame(p5, bg=PERG)
    fa.pack(fill="x", side="bottom", pady=(2, 0))
    fa.grid_columnconfigure(0, weight=1)
    fa.grid_columnconfigure(1, weight=1)
    btn(fa, "Probar audio", probar_audio, AZUL, pady=4).grid(row=0, column=0, sticky="ew", padx=(0, 3), pady=(0, 4))
    btn(fa, "Aplicar BPM sugerido", aplicar_sug, AZUL, pady=4).grid(row=0, column=1, sticky="ew", padx=(3, 0), pady=(0, 4))
    btn(fa, "Resumen de deriva", f.resumen_deriva, MARRON, pady=4).grid(row=1, column=0, sticky="ew", padx=(0, 3), pady=(0, 4))
    btn(fa, "Traer PPSSPP", lambda: cola.put(f"PPSSPP: {enfocar_ppsspp()[1]}"), MARRON, pady=4).grid(row=1, column=1, sticky="ew", padx=(3, 0), pady=(0, 4))
    btn(fa, "Reiniciar memoria IA (vel. actual)", lambda: f.ia.reiniciar(vel_var.get()), "#5a3a1e", pady=4).grid(row=2, column=0, columnspan=2, sticky="ew")

    # ======================================================= COLUMNA DERECHA
    def leer_slots_cola():
        activos = [c.get() for c in combos if c.get() in COMANDOS]
        return activos or ["ataque"]

    def aplicar_config(inicio):
        f.secuencia = leer_secuencia()
        f.slots_cola = leer_slots_cola()
        f.bpm = sanear_bpm(num(e_bpm, float, 120.0))
        f.velocidad = sanear_velocidad(vel_var.get())
        f.fase_ms = sanear_fase(num(e_fase, float, 0.0))
        f.ciclos = max(0, num(e_ciclos, int, 0))
        f.horas = max(0.0, num(e_horas, float, 0.0))
        f.inicio = inicio
        f.inicio_comandos = max(1, min(3, num(sp_ncmd, int, 2)))
        f.auto_bpm = bool(var_auto.get())
        f.usar_audio = bool(var_audio.get())
        f.ia_activa = bool(var_ia.get())
        f.sonido_fever = bool(var_sonido.get())
        f.detectar_habilidad = bool(var_hab.get())
        f.notif_windows = bool(var_notif_win.get())
        f.accion_habilidad = ACCION_LABEL_A_CLAVE.get(var_accion_hab.get(), "pausar")
        f.configurar_mando(
            MODO_LABEL_A_CLAVE.get(var_modo_mando.get(), "xbox"),
            bool(var_aislar_juego.get()),
        )

    def arrancar(inicio):
        if f.activo():
            cola.put("Ya está en marcha. Pulsa ¡Detener! primero.")
            return
        # --- Validaciones previas -------------------------------------------
        if not f.dry_run:
            hwnd_ppsspp = buscar_ppsspp()
            if not hwnd_ppsspp:
                msg = ("No se detectó PPSSPP abierto. "
                       "Abre PPSSPP con Patapon 3 DXD, desactiva 'Pausar cuando no esté enfocado', "
                       "y vuelve a pulsar ¡EMPEZAR!.")
                error(msg)
                cola.put("ERROR: " + msg)
                return
            info(f"PPSSPP detectado (hwnd={hwnd_ppsspp}).")

            if str(f.modo_mando).strip().lower() == "xbox":
                try:
                    import vgamepad  # noqa: F401
                except ImportError:
                    msg = ("Modo Xbox seleccionado pero falta la librería 'vgamepad'. "
                           "Instala las dependencias (instalar_dependencias.bat) o cambia a 'Solo ventana PPSSPP'.")
                    error(msg)
                    cola.put("ERROR: " + msg)
                    return
                info("Modo mando virtual Xbox (ViGEmBus) habilitado.")
        # --------------------------------------------------------------------
        _vaciar_cola_auto_perfil()
        cmds_ui = [c.get() for c in combos]
        cmds_perf = sanear_cmds_perfil((perfiles_estado.get(perfil_activo_estado[0]) or {}).get("cmds"))
        if cmds_ui != cmds_perf:
            _modo_manual_cmds[0] = True
            auto_detector.marcar_manual(12.0)
        aplicar_config(inicio)
        guardar_config()
        for n in aro_estado:
            poner_aro(n, "neutro")
        try:
            f.iniciar()
        except Exception as e:
            error(f"Error al iniciar el farming: {e}")
            cola.put(f"ERROR: {e}")

    def probar():
        actualizar_mando_cfg(avisar=False, guardar=False)
        def tarea():
            try:
                f.probar()
            except Exception as e:
                cola.put(f"ERROR: {e}")
        threading.Thread(target=tarea, daemon=True).start()

    ruta_cfg = os.path.join(base_dir(), "autofarm_config.json")
    cfg_updates = [True, "", True]
    var_min_bandeja = tk.BooleanVar(value=True)
    bandeja = BandejaWindows(al_accion=acciones.put, log_fn=lambda m: cola.put(str(m)))
    f.notificador.bandeja = bandeja
    _en_bandeja = [False]
    _tray_transicion = [False]
    gui_hwnd = [0]

    def _ocultar_a_bandeja():
        if _en_bandeja[0] or _tray_transicion[0]:
            return
        if not WIN:
            cola.put("La bandeja del sistema solo está disponible en Windows.")
            return
        _tray_transicion[0] = True
        try:
            f.notificador.retirar_icono_bandeja()
            crono_txt = formatear_cronometro(f.obtener_tiempo_sesion_s())
            est_txt = f.estado if f.activo() else "en espera"
            ok_tray = bandeja.mostrar_icono(
                tooltip=construir_tooltip_bandeja(est_txt, crono_txt, f.habilidades_subidas),
                activo=f.activo(),
                pausado=f.pausado,
            )
            if ok_tray:
                _en_bandeja[0] = True
                root.withdraw()
                cola.put(">>> Ventana oculta en la bandeja del sistema (clic en el icono junto al reloj para restaurar).")
            else:
                cola.put("! No se pudo crear el icono en la bandeja del sistema.")
        finally:
            root.after(180, lambda: _tray_transicion.__setitem__(0, False))

    def _restaurar_de_bandeja():
        _tray_transicion[0] = True
        try:
            bandeja.ocultar_icono()
            _en_bandeja[0] = False
            root.deiconify()
            try:
                root.state("normal")
            except Exception:
                pass
            root.lift()
            try:
                root.focus_force()
            except Exception:
                pass
            if WIN and gui_hwnd[0]:
                try:
                    user32.SetForegroundWindow(gui_hwnd[0])
                except Exception:
                    pass
        finally:
            root.after(220, lambda: _tray_transicion.__setitem__(0, False))

    def _verificar_minimizado():
        if _tray_transicion[0] or _en_bandeja[0] or dry_run or not var_min_bandeja.get():
            return
        try:
            if root.state() == "iconic":
                _ocultar_a_bandeja()
        except Exception:
            pass

    def _on_unmap(evt):
        if evt.widget is not root:
            return
        if WIN and not dry_run and not _tray_transicion[0] and not _en_bandeja[0] and var_min_bandeja.get():
            root.after(25, _verificar_minimizado)

    def guardar_config(avisar=False):
        try:
            cfg = {"cmds": [c.get() for c in combos], "veces": [1 for _ in combos],
                   "bpm": f.bpm if f.activo() else sanear_bpm(num(e_bpm, float, 120.0)),
                   "velocidad": f.velocidad if f.activo() else sanear_velocidad(vel_var.get()),
                   "fase": f.fase_ms if f.activo() else sanear_fase(num(e_fase, float, 0.0)),
                   "ciclos": max(0, num(e_ciclos, int, 0)),
                   "horas": max(0.0, num(e_horas, float, 0.0)), "auto": bool(var_auto.get()),
                   "ncmd": max(1, min(3, num(sp_ncmd, int, 2))), "audio": bool(var_audio.get()), "ia": bool(var_ia.get()),
                   "sonido": bool(var_sonido.get()), "sonido_opt_v2": True,
                   "habilidad": bool(var_hab.get()),
                   "notif_windows": bool(var_notif_win.get()),
                   "minimizar_bandeja": bool(var_min_bandeja.get()),
                   "accion_habilidad": ACCION_LABEL_A_CLAVE.get(var_accion_hab.get(), "pausar"),
                   "modo_mando": MODO_LABEL_A_CLAVE.get(var_modo_mando.get(), "xbox"),
                   "aislar_mando_juego": bool(var_aislar_juego.get()),
                   "buscar_actualizaciones": bool(cfg_updates[0]),
                   "auto_actualizar": bool(cfg_updates[2]),
                   "auto_perfil": bool(var_auto_perfil.get()),
                   "umbral_precision_base": int(getattr(f.ia, "umbral_precision_base", 50)),
                   "perfil_activo": perfil_activo_estado[0],
                   "perfiles": dict(perfiles_estado),
                   "e_ref_ms": None if f.e_ref is None else f.e_ref * 1000.0, "aguante": f.aguante_hist}
            if cfg_updates[1]:
                cfg["github_repo"] = cfg_updates[1]
            with open(ruta_cfg, "w", encoding="utf-8") as fh:
                json.dump(cfg, fh, ensure_ascii=False, indent=1)
            info("Configuración guardada en autofarm_config.json.")
            if avisar:
                cola.put(">>> Configuración guardada en autofarm_config.json.")
        except Exception as e:
            error(f"No se pudo guardar la configuración: {e}")
            cola.put(f"No se pudo guardar la configuración: {e}")

    auto_detector = AutoDetectorPerfil(
        al_cambiar=auto_perfil_q.put,
        log_fn=lambda m: cola.put(str(m)),
    )

    def _refrescar_lista_perfiles(nombre_sel=None):
        nombres = list(perfiles_estado.keys())
        cb_perfil.config(values=nombres)
        sel = nombre_sel if nombre_sel in perfiles_estado else perfil_activo_estado[0]
        if sel not in perfiles_estado and nombres:
            sel = nombres[0]
        perfil_activo_estado[0] = sel
        var_perfil_nombre.set(sel)
        if sel in perfiles_estado:
            lbl_perfil_resumen.config(text=f"Preset: {resumen_perfil_texto(perfiles_estado[sel])}")

    def aplicar_perfil_ui(nombre=None, manual=True):
        nom = str(nombre if nombre is not None else var_perfil_nombre.get()).strip()
        if nom not in perfiles_estado:
            cola.put(f"! Perfil '{nom}' no encontrado. Pulsa 'Guardar perfil' para crearlo.")
            return False
        if manual:
            _modo_manual_cmds[0] = False
            auto_detector.marcar_manual(60.0)
            _vaciar_cola_auto_perfil()
        p = sanear_perfil(perfiles_estado[nom])
        perfil_activo_estado[0] = nom
        var_perfil_nombre.set(nom)
        for idx_p, cb in enumerate(combos):
            cb.set(p["cmds"][idx_p])
        _ultimos_cmds_ui[0] = [cb.get() for cb in combos]
        en_marcha = f.activo()
        conservar_reloj = (not manual) and en_marcha and (f.e_ref is not None or f._audio_ok())
        vel_previa = f.velocidad
        if not conservar_reloj:
            poner(e_bpm, f"{p['bpm']:.3f}")
            poner(e_fase, f"{p['fase']:.0f}")
            validar_fase_visual()
        poner_vel(p["velocidad"])
        sp_ncmd.delete(0, "end")
        sp_ncmd.insert(0, str(p["ncmd"]))
        var_accion_hab.set(ACCION_CLAVE_A_LABEL.get(p["accion_habilidad"], "Pausar y avisar"))
        f.secuencia = leer_secuencia()
        f.slots_cola = leer_slots_cola()
        f.slot_cola_idx = 0
        if not conservar_reloj:
            f.bpm = p["bpm"]
            f.B0 = p["bpm"]
            f.fase_ms = p["fase"]
        if en_marcha and abs(vel_previa - p["velocidad"]) > 0.01:
            f._autocal_aplicada = False
        f.inicio_comandos = p["ncmd"]
        if f.audio is not None:
            f.audio.p0 = f.periodo_efectivo()
        actualizar_hab_cfg()
        lbl_perfil_resumen.config(text=f"Preset activo: {resumen_perfil_texto(p)}")
        guardar_config(False)
        if manual:
            cola.put(f">>> Perfil aplicado: {nom} ({resumen_perfil_texto(p)})")
        return True

    def guardar_perfil_ui():
        nom_in = var_perfil_nombre.get().strip()
        if not nom_in:
            cola.put("! Escribe un nombre en 'Perfil' antes de guardar.")
            try:
                cb_perfil.focus_set()
            except Exception:
                pass
            return False
        raw = {
            "cmds": [c.get() for c in combos],
            "bpm": f.bpm if f.activo() else sanear_bpm(num(e_bpm, float, 120.0)),
            "velocidad": f.velocidad if f.activo() else sanear_velocidad(vel_var.get()),
            "fase": f.fase_ms if f.activo() else sanear_fase(num(e_fase, float, 0.0)),
            "ncmd": max(1, min(3, num(sp_ncmd, int, 2))),
            "accion_habilidad": ACCION_LABEL_A_CLAVE.get(var_accion_hab.get(), "pausar"),
        }
        prev_p = perfiles_estado.get(nom_in)
        if isinstance(prev_p, dict) and prev_p.get("firma_pixel"):
            raw["firma_pixel"] = prev_p["firma_pixel"]
        if WIN:
            try:
                hwnd_cap, _, minz_cap = buscar_ppsspp_info()
                if hwnd_cap and not minz_cap:
                    emb_c, we_c, he_c, uni_c, wu_c, hu_c = capturar_hud_unidad(hwnd_cap)
                    firma_cap = extraer_firma_pixel_unidad(emb_c, we_c, he_c, uni_c, wu_c, hu_c) if emb_c else None
                    if firma_cap:
                        raw["firma_pixel"] = firma_cap
            except Exception:
                pass
        try:
            nom = guardar_perfil_en_diccionario(perfiles_estado, nom_in, raw)
        except ValueError as err:
            cola.put(f"! {err}")
            return False
        _modo_manual_cmds[0] = False
        auto_detector.marcar_manual(6.0)
        _vaciar_cola_auto_perfil()
        _refrescar_lista_perfiles(nom)
        guardar_config(False)
        extra_firma = " + firma visual PPSSPP" if perfiles_estado[nom].get("firma_pixel") else ""
        cola.put(f">>> Perfil guardado: {nom} ({resumen_perfil_texto(perfiles_estado[nom])}{extra_firma})")
        return True

    def eliminar_perfil_ui():
        nom = var_perfil_nombre.get().strip()
        ok, res_del = eliminar_perfil_de_diccionario(perfiles_estado, nom)
        if not ok:
            cola.put(f"! {res_del}")
            return False
        _refrescar_lista_perfiles(res_del)
        guardar_config(False)
        cola.put(f">>> Perfil eliminado: {nom}")
        return True

    def restaurar_perfiles_ui():
        n_add = restaurar_perfiles_base(perfiles_estado)
        _refrescar_lista_perfiles()
        guardar_config(False)
        if n_add > 0:
            cola.put(f">>> Se restauraron {n_add} perfiles base de Patapon 3.")
        else:
            cola.put("Todos los perfiles base ya estaban presentes.")

    def toggle_auto_perfil_ui():
        on = bool(var_auto_perfil.get())
        auto_detector.habilitado = on
        _vaciar_cola_auto_perfil()
        if on:
            _modo_manual_cmds[0] = False
            auto_detector.reiniciar_estado()
            cola.put(">>> Auto-detección de unidad activada (cambia de perfil solo cuando no estás farmeando ni editaste comandos a mano).")
        else:
            cola.put("Auto-detección de unidad desactivada.")
        guardar_config(False)

    _fn_aplicar_perfil[0] = lambda: aplicar_perfil_ui(manual=True)
    _fn_guardar_perfil[0] = guardar_perfil_ui
    _fn_eliminar_perfil[0] = eliminar_perfil_ui
    _fn_restaurar_perfiles[0] = restaurar_perfiles_ui
    _fn_toggle_auto_perfil[0] = toggle_auto_perfil_ui
    cb_perfil.bind("<<ComboboxSelected>>", lambda _e: aplicar_perfil_ui(manual=True))
    cb_perfil.bind("<Return>", lambda _e: aplicar_perfil_ui(manual=True) if var_perfil_nombre.get().strip() in perfiles_estado else guardar_perfil_ui())

    p3 = panel(col_der, "03 · ¡A FARMEAR!", boton_der=("Guardar .json", lambda: guardar_config(True)))
    p3.grid_columnconfigure(0, weight=1)
    p3.grid_columnconfigure(1, weight=1)
    btn(p3, "¡EMPEZAR!", lambda: arrancar("tecla"), VERDE, ("Impact", 16), pady=8).grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
    lbl(p3, "Luego toca TÚ los primeros comandos en PPSSPP: yo sigo después.", fg=BORDE, fuente=F_PEQ, wrap=350).grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 8))
    btn(p3, "Empezar ya", lambda: arrancar("ya"), DORADO, pady=6).grid(row=2, column=0, sticky="ew", padx=(0, 3), pady=(0, 6))
    btn(p3, "Pausa / Reanudar", f.alternar_pausa, AZUL, pady=6).grid(row=2, column=1, sticky="ew", padx=(3, 0), pady=(0, 6))
    btn(p3, "¡Detener!", f.detener, ROJO, pady=6).grid(row=3, column=0, sticky="ew", padx=(0, 3))
    btn(p3, "Probar tambores", probar, MARRON, pady=6).grid(row=3, column=1, sticky="ew", padx=(3, 0))

    crono_box = tk.Frame(p3, bg=TARJETA_CALIDA, highlightthickness=1, highlightbackground=BORDE_SUAVE, bd=0)
    crono_box.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(8, 0))
    crono_izq = tk.Frame(crono_box, bg=TARJETA_CALIDA)
    crono_izq.pack(side="left", padx=8, pady=4)
    tk.Label(crono_izq, text="CRONÓMETRO DE SESIÓN", bg=TARJETA_CALIDA, fg="#5a3a1e",
             font=("Consolas", 8, "bold"), anchor="w").pack(anchor="w")
    lbl_crono_est = tk.Label(crono_izq, text="Listo", bg=TARJETA_CALIDA, fg=TINTA,
                             font=("Segoe UI", 8, "bold"), anchor="w")
    lbl_crono_est.pack(anchor="w")
    lbl_crono_val = tk.Label(crono_box, text="00:00:00", bg=TARJETA_CALIDA, fg=TINTA,
                             font=("Consolas", 15, "bold"), anchor="e")
    lbl_crono_val.pack(side="right", padx=10, pady=4)

    atajos_box = tk.Frame(p3, bg=TARJETA_CALIDA, highlightthickness=1, highlightbackground="#d2bc86", bd=0)
    atajos_box.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(6, 0))
    tk.Label(
        atajos_box,
        text="Atajos: Ctrl+Alt+S Inicio/Pausa · Q Parar · F Sin Fever · G Fever OK",
        bg=TARJETA_CALIDA, fg="#5a3a1e", font=("Consolas", 8, "bold"), anchor="center", padx=6, pady=4
    ).pack(fill="x")

    tray_box = tk.Frame(p3, bg=TARJETA_CLARA, highlightthickness=1, highlightbackground=BORDE_SUAVE, bd=0)
    tray_box.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(6, 0))
    tray_chk_wrap = tk.Frame(tray_box, bg=TARJETA_CLARA)
    tray_chk_wrap.pack(side="left", fill="both", expand=True)
    toggle_card(
        tray_chk_wrap, "Al minimizar → bandeja", var_min_bandeja,
        cmd_chk=lambda: guardar_config(False), wrap=190,
        pack_kw={"fill": "both", "expand": True, "padx": 0, "pady": 0},
    ).config(highlightthickness=0)
    btn(tray_box, "Ocultar en bandeja", _ocultar_a_bandeja, "#5a3a1e", fuente=F_MINI, padx=8, pady=4).pack(side="right", padx=6, pady=4)

    def limpiar_log():
        texto.config(state="normal")
        texto.delete("1.0", "end")
        texto.insert("end", f">>> Diario limpiado (Auto-farm Patapon 3 DXD v{VERSION}).\n", "ok")
        texto.config(state="disabled")

    pd = panel(col_der, "DIARIO DEL PATAPON", expandir=True, boton_der=("Limpiar", limpiar_log))
    log_wrap = tk.Frame(pd, bg="#160d07", highlightthickness=1, highlightbackground="#3a2210", bd=0)
    log_wrap.pack(fill="both", expand=True)
    sb = ttk.Scrollbar(log_wrap, orient="vertical", style="Patapon.Vertical.TScrollbar")
    sb.pack(side="right", fill="y", padx=(0, 2), pady=2)
    texto = tk.Text(log_wrap, height=4, width=30, bg="#160d07", fg=CREMA, insertbackground=CREMA, state="disabled",
                    wrap="word", font=("Consolas", 9), relief="flat", bd=0, highlightthickness=0,
                    yscrollcommand=sb.set, padx=10, pady=6)
    texto.pack(side="left", fill="both", expand=True)
    sb.config(command=texto.yview)
    texto.tag_config("err", foreground="#ff8a7a")
    texto.tag_config("aviso", foreground="#ffd27a")
    texto.tag_config("ok", foreground="#9ce8a6")

    # Sub-sección Progreso de Habilidad vs Tiempo (Cronómetro)
    sec_prog = tk.Frame(pd, bg="#1b1009", highlightthickness=1, highlightbackground="#5a3a1e", bd=0)
    sec_prog.pack(fill="x", pady=(6, 0))
    prog_hdr = tk.Frame(sec_prog, bg="#1b1009")
    prog_hdr.pack(fill="x", padx=8, pady=(5, 2))
    tk.Label(prog_hdr, text="PROGRESO VS TIEMPO (CRONÓMETRO)", bg="#1b1009", fg="#ffd27a",
             font=("Segoe UI", 8, "bold"), anchor="w").pack(side="left")
    lbl_prog_meta = tk.Label(prog_hdr, text="0.0% · 0.0%/min", bg="#1b1009", fg="#d8c690",
                             font=("Consolas", 8), anchor="w")
    lbl_prog_meta.pack(side="left", padx=(6, 0))
    prog_hdr_r = tk.Frame(prog_hdr, bg="#1b1009")
    prog_hdr_r.pack(side="right")
    lbl_prog_badge = tk.Label(prog_hdr_r, text="Esperando datos", bg="#2c1a0e", fg="#d8c690",
                              font=("Consolas", 7, "bold"), padx=5, pady=1)
    lbl_prog_badge.pack(side="left", padx=(0, 3))
    tk.Button(
        prog_hdr_r, text="Limpiar",
        command=lambda: (f.limpiar_progreso_hist(reiniciar=False), dibujar_grafica_progreso(forzar=True)),
        bg="#2c1a0e", fg="#ffd27a", relief="flat", bd=0,
        font=("Consolas", 7, "bold"), cursor="hand2", padx=5, pady=1
    ).pack(side="left")
    cv_prog = tk.Canvas(sec_prog, height=84, bg="#160d07", highlightthickness=1, highlightbackground="#3a2210", bd=0)
    cv_prog.pack(fill="x", padx=6, pady=(2, 6))
    _prog_firma = [None]

    def dibujar_grafica_progreso(forzar=False):
        pts = f.obtener_progreso_hist()
        w = cv_prog.winfo_width()
        h = cv_prog.winfo_height()
        if w < 80 or h < 40:
            return
        est_t, etiq_t, ritmo_t, estancs_t = f.evaluar_tendencia_progreso()
        firma = (w, h, len(pts), pts[-1]["t_s"] if pts else 0, pts[-1]["prog"] if pts else 0, est_t, estancs_t)
        if not forzar and firma == _prog_firma[0]:
            return
        _prog_firma[0] = firma
        lbl_prog_meta.config(text=f"{pts[-1]['prog']:.1f}% · {ritmo_t:.1f}%/min · Est:{estancs_t}")
        bg_b, fg_b = (("#24441a", "#9ce8a6") if est_t == "lineal" else
                      ("#4a1b17", "#ff9b85") if est_t == "estancado" else
                      ("#443010", "#ffd27a") if est_t == "pausado" else ("#2c1a0e", "#d8c690"))
        lbl_prog_badge.config(text=etiq_t, bg=bg_b, fg=fg_b)
        cv_prog.delete("all")
        pl, pr, pt_, pb = 34, 10, 8, 16
        gw, gh = max(30, w - pl - pr), max(20, h - pt_ - pb)
        max_p = max((p["prog"] for p in pts), default=0.0)
        y_max = 25.0 if max_p <= 20.0 else (50.0 if max_p <= 45.0 else (80.0 if max_p <= 75.0 else 100.0))
        y_ticks = (0, 10, 25) if y_max == 25.0 else ((0, 25, 50) if y_max == 50.0 else (0, 40, 80) if y_max == 80.0 else (0, 50, 100))
        t_min, t_max = pts[0]["t_s"], max(pts[-1]["t_s"], pts[0]["t_s"] + 1.0)
        def pxx(ts): return pl + ((ts - t_min) / (t_max - t_min)) * gw
        def pyy(pr_): return pt_ + ((y_max - max(0.0, min(y_max, pr_))) / y_max) * gh
        for vy in y_ticks:
            yy = pyy(vy)
            cv_prog.create_line(pl, yy, pl + gw, yy, fill="#2e1b0f", dash=(2, 2))
            cv_prog.create_text(pl - 4, yy, text=f"{vy}%", anchor="e", font=("Consolas", 7), fill="#d8c690")
        if len(pts) >= 2:
            cv_prog.create_line(pxx(pts[0]["t_s"]), pyy(pts[0]["prog"]), pxx(pts[-1]["t_s"]), pyy(pts[-1]["prog"]),
                                fill="#7eb2ff", width=1.2, dash=(4, 3))
            coords = []
            for p in pts:
                coords.extend([pxx(p["t_s"]), pyy(p["prog"])])
            cv_prog.create_line(*coords, fill="#ffd27a", width=2)
        for p in pts:
            x, y = pxx(p["t_s"]), pyy(p["prog"])
            col_d = "#8ae896" if p.get("subida") else ("#ff8a7a" if p.get("estancado") else "#ffd27a")
            r_d = 3.5 if (p.get("subida") or p.get("estancado")) else 2.0
            cv_prog.create_oval(x - r_d, y - r_d, x + r_d, y + r_d, fill=col_d, outline="")
        for idx_t in (0, len(pts) - 1):
            p = pts[idx_t]
            s_tot = int(p["t_s"])
            cv_prog.create_text(pxx(p["t_s"]), pt_ + gh + 8, text=f"{s_tot // 60:02d}:{s_tot % 60:02d}",
                                anchor="center", font=("Consolas", 7), fill="#d8c690")

    # Sub-sección Eventos de Habilidad (auditoría de confianza y delta de progreso)
    sec_aud = tk.Frame(pd, bg="#1b1009", highlightthickness=1, highlightbackground="#5a3a1e", bd=0)
    sec_aud.pack(fill="x", pady=(6, 0))
    aud_hdr = tk.Frame(sec_aud, bg="#1b1009")
    aud_hdr.pack(fill="x", padx=8, pady=(5, 3))
    tk.Label(aud_hdr, text="EVENTOS DE HABILIDAD", bg="#1b1009", fg="#ffd27a",
             font=("Segoe UI", 8, "bold"), anchor="w").pack(side="left")
    lbl_aud_cnt = tk.Label(aud_hdr, text="0 reg.", bg="#1b1009", fg="#d8c690",
                           font=("Consolas", 8), anchor="w")
    lbl_aud_cnt.pack(side="left", padx=(6, 0))

    aud_filtro_var = tk.StringVar(value="todos")
    _audit_firma = [None]

    def refrescar_auditoria(forzar=False):
        evs = f.obtener_skill_eventos()
        flt = aud_filtro_var.get()
        firma = (flt, len(evs), evs[0]["id"] if evs else 0)
        if not forzar and firma == _audit_firma[0]:
            return
        _audit_firma[0] = firma
        tot_ok = sum(1 for e in evs if e["estado"] == "validado")
        tot_blq = len(evs) - tot_ok
        lbl_aud_cnt.config(text=f"{len(evs)} reg. · {tot_ok} ok · {tot_blq} blq")
        vis_evs = evs if flt == "todos" else [e for e in evs if e["estado"] == flt]
        audit_txt.config(state="normal")
        audit_txt.delete("1.0", "end")
        if not vis_evs:
            audit_txt.insert("end", "Sin eventos registrados en esta categoría.\n", "muted")
        else:
            for ev in vis_evs:
                ok = ev["estado"] == "validado"
                tag_st = "ok" if ok else "blk"
                est_lbl = "VALIDADO" if ok else "BLOQUEADO"
                audit_txt.insert(
                    "end",
                    f"{est_lbl} #{ev['cmd']} · {ev['hora']} · {ev['fuente']}\n",
                    tag_st,
                )
                audit_txt.insert(
                    "end",
                    f"  Conf {ev['confianza_pct']}% (≥{ev['umbral_pct']}%) · "
                    f"ΔProg +{ev['delta_prog_pct']:.1f}% · Ventana {ev['cmds_ventana']}/{ev['min_cmds']}\n",
                    "meta",
                )
                audit_txt.insert("end", f"  {ev['detalle']}\n", "muted")
        audit_txt.config(state="disabled")

    def cambiar_filtro_aud(nuevo):
        aud_filtro_var.set(nuevo)
        for k_f, b_f in _aud_btns.items():
            b_f.config(bg="#c98a14" if k_f == nuevo else "#2c1a0e", fg="white" if k_f == nuevo else "#e6d8ba")
        refrescar_auditoria(forzar=True)

    aud_btns_frm = tk.Frame(aud_hdr, bg="#1b1009")
    aud_btns_frm.pack(side="right")
    _aud_btns = {}
    for k_f, lbl_f in (("todos", "Todos"), ("validado", "Valid."), ("bloqueado", "Bloq.")):
        bf = tk.Button(
            aud_btns_frm, text=lbl_f, command=lambda kf=k_f: cambiar_filtro_aud(kf),
            bg="#c98a14" if k_f == "todos" else "#2c1a0e",
            fg="white" if k_f == "todos" else "#e6d8ba",
            relief="flat", bd=0, font=("Consolas", 7, "bold"), cursor="hand2", padx=5, pady=1
        )
        bf.pack(side="left", padx=1)
        _aud_btns[k_f] = bf
    tk.Button(
        aud_btns_frm, text="Limpiar",
        command=lambda: (f.limpiar_skill_eventos(), refrescar_auditoria(forzar=True)),
        bg="#2c1a0e", fg="#ffd27a", relief="flat", bd=0,
        font=("Consolas", 7, "bold"), cursor="hand2", padx=5, pady=1
    ).pack(side="left", padx=(3, 0))

    audit_body = tk.Frame(sec_aud, bg="#1b1009")
    audit_body.pack(fill="x", padx=6, pady=(0, 6))
    sb_aud = ttk.Scrollbar(audit_body, orient="vertical", style="Patapon.Vertical.TScrollbar")
    sb_aud.pack(side="right", fill="y")
    audit_txt = tk.Text(
        audit_body, height=4, width=30, bg="#160d07", fg=CREMA, state="disabled",
        wrap="word", font=("Consolas", 8), relief="flat", bd=0, highlightthickness=0,
        yscrollcommand=sb_aud.set, padx=6, pady=4
    )
    audit_txt.pack(side="left", fill="x", expand=True)
    sb_aud.config(command=audit_txt.yview)
    audit_txt.tag_config("ok", foreground="#8ae896", font=("Consolas", 8, "bold"))
    audit_txt.tag_config("blk", foreground="#ffba75", font=("Consolas", 8, "bold"))
    audit_txt.tag_config("meta", foreground="#fff1c9")
    audit_txt.tag_config("muted", foreground="#cbb47d")

    # ======================== PANEL INFERIOR: GRÁFICO DE DERIVA Y ESTABILIDAD (IA)
    row_graf = tk.Frame(frm_ws, bg=FONDO)
    row_graf.grid(row=1, column=0, columnspan=3, sticky="ew", padx=10, pady=(0, 6))

    def reiniciar_grafica():
        f.reiniciar_grafica_deriva()
        dibujar_grafica_deriva(forzar=True)

    p_graf = panel(row_graf, "ESTABILIDAD DEL RITMO Y DERIVA EN TIEMPO REAL (IA)",
                   boton_der=("Reiniciar gráfico", reiniciar_grafica))
    top_graf = tk.Frame(p_graf, bg=PERG)
    top_graf.pack(fill="x", pady=(0, 6))

    info_graf = tk.Frame(top_graf, bg=PERG)
    info_graf.pack(side="left")
    lbl(info_graf, "Deriva residual:", fg=TINTA, fuente=F_PEQ).pack(side="left")
    lbl_deriva_val = tk.Label(info_graf, text="+0.0 ms", bg=PERG, fg=VERDE, font=F_NUM)
    lbl_deriva_val.pack(side="left", padx=(4, 10))
    lbl(info_graf, "·   Corrección IA:", fg=TINTA, fuente=F_PEQ).pack(side="left")
    lbl_corr_val = tk.Label(info_graf, text="+0.0 ms", bg=PERG, fg=AZUL, font=F_NUM)
    lbl_corr_val.pack(side="left", padx=(4, 10))
    lbl(info_graf, "·   Estabilidad:", fg=TINTA, fuente=F_PEQ).pack(side="left")
    lbl_estab_val = tk.Label(info_graf, text="100%", bg=PERG, fg=VERDE, font=F_NUM)
    lbl_estab_val.pack(side="left", padx=(4, 10))
    lbl(info_graf, "·   Perfect seguidos:", fg=TINTA, fuente=F_PEQ).pack(side="left")
    lbl_perfect_graf_val = tk.Label(info_graf, text="0 (máx 0)", bg=PERG, fg=VERDE, font=F_NUM)
    lbl_perfect_graf_val.pack(side="left", padx=(4, 0))

    leg_graf = tk.Frame(top_graf, bg=PERG)
    leg_graf.pack(side="right")
    tk.Label(leg_graf, text="■ Deriva detectada (ms)", bg=PERG, fg=ROJO, font=("Segoe UI", 8, "bold")).pack(side="left", padx=8)
    tk.Label(leg_graf, text="■ Compensación IA (ms)", bg=PERG, fg=AZUL, font=("Segoe UI", 8, "bold")).pack(side="left", padx=8)
    tk.Label(leg_graf, text="--- Zona Fever (±12 ms)", bg=PERG, fg=VERDE, font=("Segoe UI", 8, "bold")).pack(side="left", padx=(8, 0))

    cv_graf = tk.Canvas(p_graf, height=126, bg="#fffdf6", highlightthickness=1, highlightbackground="#d8c690", bd=0)
    cv_graf.pack(fill="x", pady=(0, 5))
    lbl_graf_pie = tk.Label(
        p_graf,
        text="Pulsa «Empezar ya» o «¡EMPEZAR!» para ver en directo cómo la IA mantiene la deriva dentro de ±12 ms.",
        bg=PERG, fg=BORDE, font=F_MINI, anchor="w"
    )
    lbl_graf_pie.pack(fill="x")

    _graf_firma = [None]

    def dibujar_grafica_deriva(forzar=False):
        muestras = f.obtener_deriva_hist()
        w = cv_graf.winfo_width()
        h = cv_graf.winfo_height()
        if w < 120 or h < 60:
            return
        firma = (w, h, len(muestras), muestras[-1]["cmd"] if muestras else -1,
                 muestras[-1]["deriva_ms"] if muestras else 0.0,
                 muestras[-1]["correccion_ms"] if muestras else 0.0)
        if not forzar and firma == _graf_firma[0]:
            return
        _graf_firma[0] = firma

        cv_graf.delete("all")
        pad_l, pad_r, pad_t, pad_b = 48, 18, 12, 22
        gw = max(40, w - pad_l - pad_r)
        gh = max(24, h - pad_t - pad_b)

        def py(val):
            v = max(-20.0, min(20.0, float(val)))
            return pad_t + ((20.0 - v) / 40.0) * gh

        n = len(muestras)

        def px(i):
            if n <= 1:
                return pad_l + gw * 0.5
            return pad_l + (i / (n - 1)) * gw

        # Banda verde suave de zona segura Fever (-12 ms a +12 ms)
        cv_graf.create_rectangle(pad_l, py(12.0), pad_l + gw, py(-12.0), fill="#eef7ea", outline="")

        # Área sombreada suave de deriva respecto a 0 ms
        y0 = py(0.0)
        if n >= 2:
            poly = [px(0), y0]
            for i, m in enumerate(muestras):
                poly.extend([px(i), py(m["deriva_ms"])])
            poly.extend([px(n - 1), y0])
            cv_graf.create_polygon(*poly, fill="#fae2de", outline="")

        # Rejilla horizontal y etiquetas Y
        for val_y in (-20, -10, 0, 10, 20):
            yy = py(val_y)
            col_l = "#9d7b52" if val_y == 0 else "#e6d8ba"
            dash_l = () if val_y == 0 else (3, 3)
            cv_graf.create_line(pad_l, yy, pad_l + gw, yy, fill=col_l, width=1.2 if val_y == 0 else 1, dash=dash_l)
            cv_graf.create_text(pad_l - 7, yy, text=f"{val_y}ms", anchor="e", font=("Consolas", 8), fill=BORDE)

        # Líneas de límite Fever ±12 ms
        for lim in (12.0, -12.0):
            yy = py(lim)
            cv_graf.create_line(pad_l, yy, pad_l + gw, yy, fill=VERDE, width=1.3, dash=(5, 4))

        # Curva azul discontinua de compensación IA + curva roja de deriva neta
        if n >= 2:
            pts_corr = []
            for i, m in enumerate(muestras):
                pts_corr.extend([px(i), py(m["correccion_ms"])])
            cv_graf.create_line(*pts_corr, fill=AZUL, width=2, dash=(4, 3))

            pts_der = []
            for i, m in enumerate(muestras):
                pts_der.extend([px(i), py(m["deriva_ms"])])
            cv_graf.create_line(*pts_der, fill=ROJO, width=2.4)

        paso_x = max(1, (n + 11) // 12)
        for i, m in enumerate(muestras):
            x = px(i)
            y = py(m["deriva_ms"])
            if i == n - 1:
                cv_graf.create_oval(x - 5.5, y - 5.5, x + 5.5, y + 5.5, fill="", outline="#f59e0b", width=1.6)
            cv_graf.create_oval(x - 3, y - 3, x + 3, y + 3, fill=ROJO, outline="#fffdf6", width=1.2)
            if i == 0 or i == n - 1 or i % paso_x == 0:
                cv_graf.create_text(x, pad_t + gh + 11, text=m["etiqueta"], anchor="center", font=("Consolas", 8), fill=BORDE)

        ultimo = muestras[-1] if muestras else {"deriva_ms": 0.0, "correccion_ms": 0.0, "estabilidad_pct": 100}
        der_v = ultimo["deriva_ms"]
        cor_v = ultimo["correccion_ms"]
        est_v = ultimo["estabilidad_pct"]
        col_der = VERDE if abs(der_v) <= 6.0 else (DORADO if abs(der_v) <= 12.0 else ROJO)
        col_est = VERDE if est_v >= 85 else (DORADO if est_v >= 65 else ROJO)
        lbl_deriva_val.config(text=f"{der_v:+.1f} ms", fg=col_der)
        lbl_corr_val.config(text=f"{cor_v:+.1f} ms")
        lbl_estab_val.config(text=f"{est_v}%", fg=col_est)
        if n <= 1:
            lbl_graf_pie.config(
                text="Pulsa «Empezar ya» o «¡EMPEZAR!» para ver en directo cómo la IA detecta la deriva y la mantiene dentro de ±12 ms."
            )
        else:
            lbl_graf_pie.config(
                text=f"Mostrando los últimos {n} puntos medidos por comando · Zona segura de Fever entre -12 ms y +12 ms."
            )

    cv_graf.bind("<Configure>", lambda _e: dibujar_grafica_deriva(forzar=True))

    barra_frm = tk.Frame(root, bg="#53341a", highlightthickness=1, highlightbackground=BORDE, bd=0)
    barra_frm.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 8))
    barra_dot = tk.Label(barra_frm, text="●", bg="#53341a", fg="#ffd27a", font=("Segoe UI", 9, "bold"), padx=6, pady=6)
    barra_dot.pack(side="left", padx=(6, 0))
    barra = tk.Label(barra_frm, text="Estado: parado", bg="#53341a", fg=CREMA, font=F_NUM_PEQ, anchor="w", padx=4, pady=6)
    barra.pack(side="left", fill="x", expand=True)
    barra_ver = tk.Label(barra_frm, text=f"v{VERSION} · Edición Final", bg="#53341a", fg="#ffd27a", font=F_NUM_PEQ, anchor="e", padx=12, pady=6)
    barra_ver.pack(side="right")

    actualizacion_q = queue.Queue()
    actualizacion_info = [None]
    actualizacion_pendiente = [None]
    actualizacion_en_curso = [False]

    def _iniciar_auto_instalacion(info):
        if actualizacion_en_curso[0] or not info:
            return
        actualizacion_en_curso[0] = True
        ui_cfg(
            "barra_ver_upd",
            barra_ver,
            text=f"⬇ Descargando v{info['version']}...",
            fg="#ffd27a",
            cursor="watch",
        )

        def _prog_dl(hecho, total):
            if total > 0:
                pct = min(100, int(round((hecho * 100.0) / total)))
                ui_cfg("barra_ver_upd", barra_ver, text=f"⬇ Descargando v{info['version']} ({pct}%)...")

        def _worker_upd():
            try:
                res = ejecutar_auto_actualizacion(
                    info,
                    log_fn=cola.put,
                    progreso_fn=_prog_dl,
                )
                if res.get("ok") and res.get("reiniciar"):
                    cola.put(f">>> ¡Actualización v{info['version']} descargada e instalada! Reiniciando la aplicación...")
                    if f.notif_windows and not dry_run:
                        f.notificador.enviar(
                            f"Instalando Auto-farm v{info['version']}",
                            "La nueva versión se aplicará automáticamente y la ventana se reiniciará.",
                            flash=False,
                        )
                    acciones.put("auto_update_cerrar")
                else:
                    actualizacion_en_curso[0] = False
                    cola.put(f"! {res.get('error', 'No se pudo auto-instalar.')} Ábrelo desde: {info['url']}")
                    ui_cfg(
                        "barra_ver_upd",
                        barra_ver,
                        text=f"⬇ Nueva v{info['version']} disponible (clic)",
                        fg="#7ee787",
                        cursor="hand2",
                    )
                    barra_ver.bind("<Button-1>", _abrir_url_actualizacion)
            except Exception as exc_u:
                actualizacion_en_curso[0] = False
                cola.put(f"! Error al auto-instalar v{info['version']}: {exc_u}. Puedes bajarla manualmente: {info['url']}")
                ui_cfg(
                    "barra_ver_upd",
                    barra_ver,
                    text=f"⬇ Nueva v{info['version']} disponible (clic)",
                    fg="#7ee787",
                    cursor="hand2",
                )
                barra_ver.bind("<Button-1>", _abrir_url_actualizacion)

        threading.Thread(target=_worker_upd, name="github-auto-update", daemon=True).start()

    def _abrir_url_actualizacion(_evt=None):
        info = actualizacion_info[0]
        if not info:
            return
        if cfg_updates[2] and not f.activo() and not actualizacion_en_curso[0]:
            _iniciar_auto_instalacion(info)
            return
        if info.get("url"):
            try:
                webbrowser.open(info["url"])
            except Exception:
                pass

    def _config_por_defecto():
        """Devuelve un diccionario con valores por defecto para la configuración."""
        return {
            "cmds": ["ataque", "marcha", "defensa"],
            "veces": [1, 1, 1],
            "bpm": 120.0,
            "velocidad": 1.0,
            "fase": 0,
            "ciclos": 0,
            "horas": 0.0,
            "auto": True,
            "ncmd": 2,
            "audio": True,
            "ia": True,
            "sonido": False,
            "sonido_opt_v2": True,
            "habilidad": True,
            "notif_windows": True,
            "minimizar_bandeja": True,
            "accion_habilidad": "pausar",
            "modo_mando": "xbox",
            "aislar_mando_juego": True,
            "buscar_actualizaciones": True,
            "auto_actualizar": True,
            "github_repo": GITHUB_REPO_DEFAULT,
            "auto_perfil": True,
            "umbral_precision_base": 50,
            "perfil_activo": "yarida",
            "perfiles": {},
            "e_ref_ms": None,
            "aguante": [],
        }

    def cargar_config():
        cfg_existe = os.path.isfile(ruta_cfg)
        try:
            with open(ruta_cfg, encoding="utf-8") as fh:
                c = json.load(fh)
        except (OSError, ValueError) as exc:
            if not cfg_existe:
                info(f"No existe {ruta_cfg}; creando configuracion por defecto.")
                c = _config_por_defecto()
                try:
                    with open(ruta_cfg, "w", encoding="utf-8") as fh:
                        json.dump(c, fh, ensure_ascii=False, indent=1)
                    info(f"Configuracion por defecto creada en {ruta_cfg}.")
                except OSError as exc2:
                    error(f"No se pudo crear {ruta_cfg}: {exc2}")
                    return
            else:
                warning(f"Archivo de configuracion corrupto ({exc}); usando valores por defecto en memoria.")
                c = _config_por_defecto()
        try:
            for i, cb in enumerate(combos):
                if i < len(c.get("cmds", [])) and (c["cmds"][i] in COMANDOS or (i > 0 and c["cmds"][i] == "(ninguno)")):
                    cb.set(c["cmds"][i])
            poner(e_bpm, f"{sanear_bpm(c.get('bpm', 120.0)):.3f}")
            poner(e_fase, f"{sanear_fase(c.get('fase', 0)):.0f}")
            validar_fase_visual()
            poner_vel(c.get("velocidad", 1.0))
            try:
                cic_v = max(0, int(float(c.get("ciclos", 0) or 0)))
            except (TypeError, ValueError):
                cic_v = 0
            try:
                hor_v = max(0.0, float(str(c.get("horas", 0) or 0).replace(",", ".")))
            except (TypeError, ValueError):
                hor_v = 0.0
            try:
                ncmd_v = max(1, min(3, int(float(c.get("ncmd", 2) or 2))))
            except (TypeError, ValueError):
                ncmd_v = 2
            poner(e_ciclos, cic_v)
            poner(e_horas, int(hor_v) if hor_v == int(hor_v) else hor_v)
            var_auto.set(bool(c.get("auto", True)))
            var_audio.set(bool(c.get("audio", True)))
            var_ia.set(bool(c.get("ia", True)))
            # Unificar clave: usar solo "sonido" (soundEnabled era legacy)
            sonido_val = c.get("sonido", False)
            var_sonido.set(bool(sonido_val) if c.get("sonido_opt_v2") else False)
            var_hab.set(bool(c.get("habilidad", True)))
            var_notif_win.set(bool(c.get("notif_windows", True)))
            var_min_bandeja.set(bool(c.get("minimizar_bandeja", True)))
            var_accion_hab.set(ACCION_CLAVE_A_LABEL.get(c.get("accion_habilidad", "pausar"), "Pausar y avisar"))
            var_modo_mando.set(MODO_CLAVE_A_LABEL.get(str(c.get("modo_mando", "xbox")).strip().lower(), MODO_MANDO_OPCIONES[0][0]))
            var_aislar_juego.set(bool(c.get("aislar_mando_juego", True)))
            cfg_updates[0] = bool(c.get("buscar_actualizaciones", True))
            repo_c = c.get("github_repo", "")
            cfg_updates[1] = repo_c.strip() if isinstance(repo_c, str) else ""
            cfg_updates[2] = bool(c.get("auto_actualizar", True))
            f.auto_bpm = bool(var_auto.get())
            f.usar_audio = bool(var_audio.get())
            f.ia_activa = bool(var_ia.get())
            f.sonido_fever = bool(var_sonido.get())
            f.notif_windows = bool(var_notif_win.get())
            actualizar_hab_cfg()
            actualizar_mando_cfg(avisar=False, guardar=False)
            f.slots_cola = leer_slots_cola()
            sp_ncmd.delete(0, "end")
            sp_ncmd.insert(0, str(ncmd_v))
            # Validar e_ref_ms antes de asignar
            e_ref_ms = c.get("e_ref_ms")
            if e_ref_ms is not None:
                try:
                    f.e_ref = float(e_ref_ms) / 1000.0
                except (ValueError, TypeError):
                    pass  # Ignorar valor invalido
            # Validar aguante_hist
            aguante = c.get("aguante", [])
            if isinstance(aguante, list):
                f.aguante_hist = [float(x) for x in aguante if isinstance(x, (int, float))][-5:]
            else:
                f.aguante_hist = []
            var_auto_perfil.set(bool(c.get("auto_perfil", True)))
            f.ia.umbral_precision_base = sanear_umbral_precision(c.get("umbral_precision_base", 50), 50)
            f.ia.umbral_precision_pct = f.ia.umbral_precision_base
            auto_detector.habilitado = bool(var_auto_perfil.get())
            perfiles_c, activo_c = cargar_perfiles_desde_config(c)
            perfiles_estado.clear()
            perfiles_estado.update(perfiles_c)
            _refrescar_lista_perfiles(activo_c)
            cmds_carg = [cb.get() for cb in combos]
            _ultimos_cmds_ui[0] = list(cmds_carg)
            cmds_perf = sanear_cmds_perfil((perfiles_estado.get(activo_c) or {}).get("cmds"))
            _modo_manual_cmds[0] = (cmds_carg != cmds_perf)
        except Exception as e:
            cola.put(f"No se pudo leer la configuracion guardada: {e}")
    def poll_golpes():
        oculta = _ui_oculta()
        hubo = False
        try:
            while True:
                nombre, calidad = golpes.get_nowait()
                hubo = True
                if not oculta:
                    destello(nombre)
                    poner_aro(nombre, calidad)
        except queue.Empty:
            pass
        if (hubo or _onda_firma[0] is None) and not oculta:
            dibujar_onda_ritmo()
        root.after(120 if (oculta or not f.activo()) else 35, poll_golpes)

    def etiqueta_log(m):
        if m.startswith(("ERROR", "!!!", "No se pudo", "Falta")):
            return "err"
        if m.startswith(("!", "AVISO", "Ya está", "No se detectó")):
            return "aviso"
        if m.startswith((">>>", "Listo", "Compás detectado")):
            return "ok"
        return ""

    _ui_cache = {}

    def ui_cfg(clave, widget, **kw):
        firma = tuple(sorted(kw.items()))
        if _ui_cache.get(clave) != firma:
            _ui_cache[clave] = firma
            widget.config(**kw)

    def _actualizar_barra_medidor(pct, col_med):
        mw = max(120, medidor.winfo_width() if medidor.winfo_width() > 20 else 360)
        ancho_med = int(mw * max(0.0, min(1.0, pct / 100.0)))
        if _ui_cache.get("med") != (ancho_med, col_med):
            _ui_cache["med"] = (ancho_med, col_med)
            medidor.coords(relleno_med, 0, 0, ancho_med, 13)
            medidor.itemconfig(relleno_med, fill=col_med)
        ui_cfg("margen_pct", lbl_margen_pct, text=f"{int(round(pct))}%")

    _cerrando_gui = [False]

    def procesar_acciones():
        if _cerrando_gui[0]:
            return False
        try:
            while True:
                acc = acciones.get_nowait()
                if acc == "ya":
                    arrancar("ya")
                elif acc == "tray_restaurar":
                    _restaurar_de_bandeja()
                elif acc == "tray_ya":
                    if not f.activo():
                        arrancar("ya")
                elif acc == "tray_pausa":
                    f.alternar_pausa()
                elif acc == "tray_detener":
                    f.detener()
                elif acc in ("tray_salir", "auto_update_cerrar"):
                    cerrar()
                    return True
        except queue.Empty:
            pass
        return False

    def poll_acciones():
        if procesar_acciones() or _cerrando_gui[0]:
            return
        root.after(80, poll_acciones)

    def refrescar():
        if _cerrando_gui[0] or procesar_acciones():
            return
        try:
            while True:
                info = actualizacion_q.get_nowait()
                if info and info.get("hay_nueva"):
                    ya_vista = (actualizacion_info[0] and actualizacion_info[0].get("tag") == info.get("tag"))
                    actualizacion_info[0] = info
                    if not ya_vista:
                        if cfg_updates[2] and not dry_run:
                            if f.activo():
                                actualizacion_pendiente[0] = info
                                cola.put(
                                    f">>> ¡Actualización disponible: v{info['version']} (actual v{info['actual']})! "
                                    "Se descargará e instalará automáticamente en cuanto detengas el farmeo."
                                )
                                if f.notif_windows:
                                    f.notificador.enviar(
                                        f"Actualización v{info['version']} lista",
                                        "Se instalará automáticamente al finalizar el farmeo actual.",
                                        flash=False,
                                    )
                                ui_cfg(
                                    "barra_ver_upd",
                                    barra_ver,
                                    text=f"⬇ v{info['version']} lista (se instalará al parar)",
                                    fg="#7ee787",
                                    cursor="hand2",
                                )
                            else:
                                cola.put(
                                    f">>> ¡Nueva versión encontrada en el repositorio: v{info['version']} (actual v{info['actual']})! "
                                    "Avisando e instalando automáticamente..."
                                )
                                if f.notif_windows:
                                    f.notificador.enviar(
                                        f"Actualizando Auto-farm a v{info['version']}",
                                        f"Se detectó una nueva versión (actual v{info['actual']}). Instalando automáticamente...",
                                        flash=False,
                                    )
                                _iniciar_auto_instalacion(info)
                        else:
                            cola.put(f">>> ¡Nueva versión disponible: v{info['version']} (actual v{info['actual']})! Clic en la barra inferior o visita: {info['url']}")
                            if f.notif_windows and not dry_run:
                                f.notificador.enviar(
                                    f"Auto-farm Patapon v{info['version']} disponible",
                                    f"Tienes v{info['actual']}. Haz clic en 'Nueva v{info['version']}' en la app para instalar.",
                                    flash=False,
                                )
                            ui_cfg(
                                "barra_ver_upd",
                                barra_ver,
                                text=f"⬇ Nueva v{info['version']} disponible (clic)",
                                fg="#7ee787",
                                cursor="hand2",
                            )
                            barra_ver.bind("<Button-1>", _abrir_url_actualizacion)
        except queue.Empty:
            pass
        if actualizacion_pendiente[0] and not f.activo() and not actualizacion_en_curso[0]:
            pend_u = actualizacion_pendiente[0]
            actualizacion_pendiente[0] = None
            cola.put(f">>> Farmeo detenido: iniciando instalación automática de v{pend_u['version']}...")
            _iniciar_auto_instalacion(pend_u)
        if f.activo() or _modo_manual_cmds[0] or not bool(var_auto_perfil.get()):
            _vaciar_cola_auto_perfil()
        else:
            try:
                while True:
                    dec = auto_perfil_q.get_nowait()
                    if isinstance(dec, dict) and dec.get("perfil") in perfiles_estado:
                        if dec["perfil"] != perfil_activo_estado[0]:
                            if aplicar_perfil_ui(dec["perfil"], manual=False):
                                cola.put(
                                    f">>> Auto-perfil: detectado {dec['unidad']} ({dec['fuente']}, "
                                    f"conf {int(round(dec['conf'] * 100))}%) -> '{dec['perfil']}'."
                                )
            except queue.Empty:
                pass
        if not bool(var_auto_perfil.get()):
            ui_cfg("auto_perfil_lbl", lbl_perfil_autodet, text="Auto-detectar: desactivado", fg=MARRON)
        elif _modo_manual_cmds[0]:
            ui_cfg(
                "auto_perfil_lbl",
                lbl_perfil_autodet,
                text="Auto-detectar: en pausa (usando tu redoble manual)",
                fg=MARRON,
            )
        elif f.activo():
            ui_cfg(
                "auto_perfil_lbl",
                lbl_perfil_autodet,
                text="Auto-detectar: protegido durante el farmeo",
                fg=VERDE,
            )
        elif auto_detector.ultima_unidad:
            ui_cfg(
                "auto_perfil_lbl",
                lbl_perfil_autodet,
                text=f"Unidad detectada: {auto_detector.ultima_unidad} ({auto_detector.ultima_fuente})",
                fg=VERDE,
            )
        else:
            ui_cfg(
                "auto_perfil_lbl",
                lbl_perfil_autodet,
                text="Auto-detectar: vigilando PPSSPP (memoria y píxeles)",
                fg="#6e4b28",
            )
        if not cola.empty():
            texto.config(state="normal")
            try:
                while True:
                    m = cola.get_nowait()
                    texto.insert("end", m + "\n", etiqueta_log(m))
            except queue.Empty:
                pass
            if int(texto.index("end-1c").split(".")[0]) > 250:
                texto.delete("1.0", "60.0")
            texto.see("end")
            texto.config(state="disabled")

        hwnd, tit, minz = buscar_ppsspp_info()
        suf_m = " · solo ventana" if f.modo_mando == "ventana" else ""
        if hwnd:
            ui_cfg("dot_ppsspp", lbl_dot_ppsspp, fg=ROJO if minz else VERDE)
            ui_cfg("ppsspp", lbl_ppsspp,
                   text=f"Enlace PPSSPP: {tit[:32]}{suf_m}" + (" (MINIMIZADO)" if minz else ""),
                   fg=ROJO if minz else VERDE)
        else:
            ui_cfg("dot_ppsspp", lbl_dot_ppsspp, fg=DORADO)
            ui_cfg("ppsspp", lbl_ppsspp, text="Enlace PPSSPP: no detectado (abre PPSSPP para vincular)", fg=MARRON)

        if _ui_cache.get("cola_firma") != (f.slot_cola_idx, f.detectar_habilidad, f.accion_habilidad):
            _ui_cache["cola_firma"] = (f.slot_cola_idx, f.detectar_habilidad, f.accion_habilidad)
            refrescar_primero()

        activo = f.activo()
        crono_txt = formatear_cronometro(f.obtener_tiempo_sesion_s())
        crono_en_marcha = activo and not f.pausado
        crono_en_pausa = activo and f.pausado
        crono_est_txt = ("En marcha" if crono_en_marcha else
                         ("En pausa" if crono_en_pausa else
                          ("Finalizado" if f.crono_ha_iniciado else "Listo")))
        crono_col = (VERDE if crono_en_marcha else (DORADO if crono_en_pausa else TINTA))
        ui_cfg("crono_est", lbl_crono_est, text=crono_est_txt, fg=crono_col)
        ui_cfg("crono_val", lbl_crono_val, text=crono_txt, fg=crono_col)

        extra = f" · tiempo: {crono_txt} · vel: {f.velocidad if activo else vel_var.get():.2f}x"
        if activo:
            extra = (f" · tiempo: {crono_txt} · comandos: {f.comandos_hechos} · vel: {f.velocidad:.2f}x ({f.bpm * f.velocidad:.1f} BPM)"
                     f" · fase {f.fase_ms:+.0f} ms · BPM {f.bpm:.3f}")
            if e_bpm.get() != f"{f.bpm:.3f}":
                poner(e_bpm, f"{f.bpm:.3f}")
                refrescar_ritmo_eff()
            if e_fase.get() != f"{f.fase_ms:.0f}":
                poner(e_fase, f"{f.fase_ms:.0f}")
                validar_fase_visual()
            vivo_txt = (f"¡{f.cmd_actual.upper()}! · tiempo {f.tiempo_actual + 1}/{f.tiempos_por_ciclo}"
                        if (f.estado == "farmeando" and not f.pausado) else f.estado)
            vivo_col = VERDE if (f.estado == "farmeando" and not f.pausado) else DORADO
            ui_cfg("ind_vivo", ind_vivo, bg=vivo_col)
            ui_cfg("vivo", lbl_vivo, text=vivo_txt, fg=vivo_col)
        else:
            ui_cfg("ind_vivo", ind_vivo, bg=ROJO)
            ui_cfg("vivo", lbl_vivo, text="En espera", fg=ROJO)
        color = VERDE if f.estado == "farmeando" else (DORADO if (f.estado.startswith("en pausa") or f.estado.startswith(("esperando", "tocando"))) else "#53341a")
        dot_col = "#7ee787" if f.estado == "farmeando" else ("#fff4d4" if color == DORADO else "#ffd27a")
        ui_cfg("barra_frm", barra_frm, bg=color)
        ui_cfg("barra_dot", barra_dot, bg=color, fg=dot_col)
        ui_cfg("barra", barra, text=f"Estado: {f.estado}{extra}", bg=color)
        ui_cfg("barra_ver", barra_ver, bg=color)

        st_perf = f.obtener_stats_perfect()
        perf_con = st_perf["consecutivos"]
        col_perf = VERDE if perf_con >= 4 else (DORADO if perf_con >= 1 else TINTA)
        if st_perf["resincros_totales"] > 0:
            meta_perf = (
                f"Récord: {st_perf['mejor_racha']} · Post re-sincro: {st_perf['post_resincro']} "
                f"({st_perf['resincros_exitosas']}/{st_perf['resincros_totales']} ok)"
            )
        else:
            meta_perf = f"Récord: {st_perf['mejor_racha']} · Tasa: {st_perf['pct_perfect']}%"
        ui_cfg("perf_val", lbl_perf_val, text=f"{perf_con}", fg=col_perf)
        ui_cfg("perf_meta", lbl_perf_meta, text=meta_perf)
        ui_cfg("perf_graf", lbl_perfect_graf_val,
               text=f"{perf_con} (máx {st_perf['mejor_racha']})",
               fg=col_perf if activo else VERDE)

        prec_res = calcular_precision_ia(f.obtener_deriva_hist(), bool(var_ia.get()))
        if prec_res is None:
            ui_cfg("prec_tit", lbl_prec_tit, text="PILOTO IA")
            ui_cfg("prec_val", lbl_prec_val, text="MANUAL", fg="#ffd27a")
            ui_cfg("prec_sub", lbl_prec_sub, text="IA en pausa")
        else:
            pct_ia, med_ia = prec_res
            umbral_din = sanear_umbral_precision(getattr(f.ia, "umbral_precision_pct", 50), 50)
            resincro_act = bool(activo and getattr(f.ia, "_resincro_activa", False))
            col_prec = "#7ee787" if pct_ia >= 85 else ("#ffd27a" if pct_ia >= max(50, umbral_din) else "#ff9b85")
            tit_prec = "RE-SINCRO IA" if resincro_act else "PRECISIÓN IA"
            sub_prec = (
                f"re-sincro tempo · ±{med_ia:.1f} ms"
                if resincro_act
                else f"umbral {umbral_din}% · ±{med_ia:.1f} ms"
            )
            ui_cfg("prec_tit", lbl_prec_tit, text=tit_prec)
            ui_cfg("prec_val", lbl_prec_val, text=f"{pct_ia}%", fg=col_prec)
            ui_cfg("prec_sub", lbl_prec_sub, text=sub_prec)

        if activo and f.ia_activa:
            if getattr(f.ia, "_resincro_activa", False):
                ui_cfg("ia", lbl_ia, text=f.ia_estado, fg=DORADO)
            elif f.vision.activo:
                snap = f.vision.resumen()
                if snap.get("senial_ok"):
                    perf_ia = f.ia.perfil(f.velocidad)
                    rec_ia = perf_ia.get("mejor_racha", 0) if perf_ia else 0
                    ui_cfg("ia", lbl_ia,
                           text=f"IA visual · mov {int(round(snap['mov'] * 100))}% · Fever {int(round(snap['fever_prob'] * 100))}% · umbral {getattr(f.ia, 'umbral_precision_pct', 50)}% · racha {f.ia.racha_actual} (récord {rec_ia})",
                           fg=VERDE)
                else:
                    ui_cfg("ia", lbl_ia, text=f.ia_estado, fg=VERDE)
            else:
                ui_cfg("ia", lbl_ia, text=f.ia_estado, fg=VERDE)
        elif var_ia.get():
            perf_ia = f.ia.perfil(vel_var.get())
            if perf_ia:
                ui_cfg("ia", lbl_ia, text=f"IA visual y memoria ({vel_var.get():.2f}x): {perf_ia.get('bpm_optimo', 120):.3f} BPM · récord {perf_ia.get('mejor_racha', 0)} cmd", fg=VERDE)
            else:
                ui_cfg("ia", lbl_ia, text="IA visual y memoria: Esperando inicio · captura GDI + autofarm_ia_memoria.json", fg=TINTA)
        else:
            ui_cfg("ia", lbl_ia, text="IA visual y memoria: Desactivada (solo WASAPI + FLL manual)", fg=MARRON)

        if activo and f.audio is not None:
            t = f.audio_estado
            if f.audio_bpm_est is not None:
                t += f" · mide {f.audio_bpm_est:.3f} BPM"
            if f.e_ms is not None and f.e_ref is not None:
                diff_ms = f._envolver_fase((f.e_ms / 1000.0) - f.e_ref, f.periodo_efectivo()) * 1000.0
                t += f" · desfase {diff_ms:+.0f} ms"
            elif f.e_ms is not None:
                t += " · midiendo referencia..."
            ui_cfg("dot_audio", lbl_dot_audio, fg=VERDE if f._audio_ok() else DORADO)
            ui_cfg("audio", lbl_audio, text=f"WASAPI: {t}")
        else:
            ui_cfg("dot_audio", lbl_dot_audio, fg=BORDE)
            idle_audio = "listo (se activa al empezar)" if var_audio.get() else "desactivado"
            ui_cfg("audio", lbl_audio, text=f"WASAPI: {f.audio_estado if activo else idle_audio}")

        if activo and f._audio_ok():
            err = abs(f._envolver_fase((f.e_ms / 1000.0) - f.e_ref, f.periodo_efectivo()) * 1000.0)
            pct_med = max(6.0, min(100.0, 100.0 * (1.0 - err / 45.0)))
            col_med = VERDE if err <= 12 else (DORADO if err <= 25 else ROJO)
            _actualizar_barra_medidor(pct_med, col_med)
            ui_cfg("margen", lbl_margen, text=f"Alineación medida: {err:.0f} ms de desvío (verde ≤ 12 ms)")
        else:
            fr = f.fraccion_aguante() if activo else None
            if fr is None:
                _actualizar_barra_medidor(88.0, VERDE)
                ui_cfg("margen", lbl_margen,
                       text=("Margen estimado: aprendiendo (pulsa 'Se perdió el Fever' si cae)"
                             if activo else "Margen de sincronía estimado"))
            else:
                resto = max(0.08, 1.0 - fr)
                col_med = VERDE if fr < 0.8 else (DORADO if fr < 1.0 else ROJO)
                _actualizar_barra_medidor(resto * 100.0, col_med)
                seg = max(0.0, (f.aguante_actual() or 0) * (1.0 - fr))
                ui_cfg("margen", lbl_margen,
                       text=(f"Margen estimado: ≈ {int(seg // 60)} min {int(seg % 60)} s" if fr < 1.0 else
                             "Margen agotado: si el Fever sigue bien, pulsa 'Fever sigue bien'"))
        sug = f.bpm_sugerido()
        ui_cfg("sug", lbl_sug, text=(f"Sugerencia anti-deriva: BPM {sug:.3f}" if sug else
                                     "Aro: Arcoíris = alineado · Amarillo = casi fuera · Gris = impreciso"),
               fg=ROJO if sug else "#5a3a1e")
        if not _ui_oculta():
            dibujar_onda_ritmo()
            dibujar_grafica_deriva()
            dibujar_grafica_progreso()
            refrescar_auditoria()
        bandeja.actualizar_estado(
            activo=activo,
            pausado=f.pausado,
            estado=f.estado if activo else "en espera",
            crono_txt=crono_txt,
            habilidades=f.habilidades_subidas,
        )
        root.after(240 if activo else 380, refrescar)

    def cerrar():
        if _cerrando_gui[0]:
            return
        _cerrando_gui[0] = True
        _en_bandeja[0] = False
        try:
            auto_detector.detener()
        except Exception:
            pass
        try:
            bandeja.cerrar()
        except Exception:
            pass
        guardar_config()
        f.cerrar_recursos()
        # Cerrar handle del mutex de instancia unica
        global _instancia
        if WIN and _instancia:
            try:
                kernel32.CloseHandle(_instancia[0])
            except Exception:
                pass
            _instancia.clear()
        info("GUI cerrado")
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", cerrar)
    root.bind("<Unmap>", _on_unmap)
    try:
        registrar_atajos(f, al_iniciar=lambda: acciones.put("ya"))
    except RuntimeError as e:
        cola.put(f"AVISO: {e}")
    cargar_config()
    _mando_cfg_listo[0] = True
    refrescar_primero()
    refrescar_auditoria(forzar=True)
    if not dry_run:
        auto_detector.iniciar(
            get_perfiles_fn=perfiles_estado.copy,
            get_activo_fn=lambda: perfil_activo_estado[0],
            get_activo_farm_fn=f.activo,
            get_vel_fn=lambda: f.velocidad,
        )
    def _revisar_actualizaciones_periodico():
        if _cerrando_gui[0] or dry_run or not cfg_updates[0]:
            return
        if not actualizacion_en_curso[0]:
            iniciar_comprobacion_actualizaciones(
                actualizacion_q.put,
                version_actual=VERSION,
                repo=cfg_updates[1] or None,
            )
        root.after(1800000, _revisar_actualizaciones_periodico)

    if not dry_run and cfg_updates[0]:
        iniciar_comprobacion_actualizaciones(
            actualizacion_q.put,
            version_actual=VERSION,
            repo=cfg_updates[1] or None,
        )
        root.after(1800000, _revisar_actualizaciones_periodico)
    cola.put(f">>> Auto-farm Patapon 3 DXD v{VERSION} (Edición Final) listo.")
    cola.put("Elige comandos y velocidad de PPSSPP, pulsa ¡EMPEZAR! y toca tú los primeros comandos.")
    cola.put("En modo acelerado fija 'Velocidad alternativa' en PPSSPP (ej. 200%, NO 0% ilimitado).")
    refrescar()
    poll_acciones()
    poll_golpes()
    animar_aros()
    root.update_idletasks()
    if WIN:
        try:
            frm_hex = root.wm_frame()
            gui_hwnd[0] = int(frm_hex, 16) if isinstance(frm_hex, str) and frm_hex.startswith("0x") else int(root.winfo_id())
        except Exception:
            try:
                gui_hwnd[0] = int(root.winfo_id())
            except Exception:
                gui_hwnd[0] = 0
    f.notificador.hwnd_fn = lambda: gui_hwnd[0] or None
    ah = min(max(VH, root.winfo_reqheight()), sh - 52)
    aw = min(max(VW, root.winfo_reqwidth()), sw - 16)
    root.geometry(f"{aw}x{ah}+{max(0, (sw - aw) // 2)}+{max(0, (sh - ah) // 2 - 12)}")
    root.mainloop()


_instancia = []


def lanzar_gui(gui_fn=None):
    habilitar_dpi_windows()
    if WIN:
        try:
            kernel32.FreeConsole()
        except Exception:
            pass
        try:
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            k.CreateMutexW.restype = ctypes.c_void_p
            _instancia.append(k.CreateMutexW(None, False, "Local\\AutoFarmPatapon3DXD_instancia"))
            if ctypes.get_last_error() == 183:
                ctypes.windll.user32.MessageBoxW(0, "El Auto-farm ya está abierto. Búscalo en la barra de tareas.",
                                                 "Auto-farm Patapon", 0x40)
                return
        except Exception:
            pass
    ui_err = [None]
    objetivo_ui = gui_fn or gui

    def _ejecutar_ui_baja_prioridad():
        configurar_prioridad_hilo(-1)  # THREAD_PRIORITY_BELOW_NORMAL: UI fluida sin competir con el bucle rítmico
        try:
            objetivo_ui()
        except BaseException as exc:
            ui_err[0] = exc

    hilo_ui = threading.Thread(target=_ejecutar_ui_baja_prioridad, name="patapon-ui-thread", daemon=False)
    hilo_ui.start()
    while hilo_ui.is_alive():
        try:
            hilo_ui.join(timeout=0.5)
        except KeyboardInterrupt:
            break
    if ui_err[0] is not None:
        raise ui_err[0]


if __name__ == "__main__":
    if len(sys.argv) == 1:
        try:
            lanzar_gui()
        except ImportError as e:
            sys.exit(f"No se pudo abrir la ventana ({e}). Usa la consola:  python autofarm_patapon.py --help")
    else:
        cli(sys.argv[1:])
