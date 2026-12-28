# -*- coding: utf-8 -*-
"""
app_core.py - Núcleo central del proyecto Auto-farm Patapon 3 DXD.

Combina en un solo módulo los antiguos constants.py, logging_utils.py,
windows_api.py y updates.py para simplificar la estructura de archivos.
"""
import ctypes
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from typing import Any, Callable, Dict, List, Optional, Tuple

# ============================================================================
# 1) CONSTANTES (antes constants.py)
# ============================================================================

VERSION_FALLBACK = "5.3"
GITHUB_REPO_DEFAULT = "NoSoyTejo/Patapon3SkillFarm"

WIN = sys.platform == "win32"

BOTONES: Dict[str, str] = {"pata": "X", "pon": "B", "chaka": "Y", "don": "A"}
TECLAS: Dict[str, str] = {"pata": "a", "pon": "x", "chaka": "s", "don": "z"}

COMANDOS: Dict[str, List[str]] = {
    "ataque":   ["pon", "pon", "pata", "pon"],
    "marcha":   ["pata", "pata", "pata", "pon"],
    "defensa":  ["chaka", "chaka", "pata", "pon"],
    "carga":    ["pon", "pon", "chaka", "chaka"],
    "retirada": ["pon", "pata", "pon", "pata"],
}

_RE_VERSION = re.compile(r"^\s*v?(\d+(?:\.\d+)*)(.*)$", re.IGNORECASE)
_RE_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_RE_GIT_REMOTE = re.compile(
    r"github\.com[:/]([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?\s*$"
)

_HOSTS_ACTUALIZACION_PERMITIDOS = (
    "github.com",
    "api.github.com",
    "objects.githubusercontent.com",
    "github-releases.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "codeload.github.com",
)

# Para compatibilidad hacia atrás, VERSION apunta al fallback estático.
# Se recomienda usar obtener_version() cuando se necesite la versión real del entorno.
VERSION = VERSION_FALLBACK


def obtener_version() -> str:
    """Devuelve la versión actual leyendo el tag de git más reciente si está disponible,
    o el valor por defecto VERSION_FALLBACK en caso contrario."""
    try:
        raiz = os.path.dirname(os.path.abspath(__file__))
        resultado = subprocess.run(
            ["git", "describe", "--tags", "--always", "--dirty"],
            cwd=raiz,
            capture_output=True,
            text=True,
            timeout=3,
            creationflags=0x08000000 if sys.platform == "win32" else 0,  # CREATE_NO_WINDOW
        )
        if resultado.returncode == 0:
            tag = resultado.stdout.strip()
            if tag:
                return tag[1:] if tag.startswith("v") else tag
    except (OSError, subprocess.SubprocessError, FileNotFoundError):
        pass
    return VERSION_FALLBACK


# ============================================================================
# 2) LOGGING (antes logging_utils.py)
# ============================================================================

_LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "autofarm.log")
_LOG_LEVELS = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40, "CRITICAL": 50}
_LEVEL_ICON = {
    "DEBUG": "🔹",
    "INFO": "ℹ️",
    "WARNING": "⚠️",
    "ERROR": "❌",
    "CRITICAL": "🔥",
}

_lock = threading.Lock()
_out_fn: Optional[Callable[[str], None]] = None  # callback opcional: str -> None
_min_level = "INFO"


def _now() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _write(line: str) -> None:
    with _lock:
        try:
            with open(_LOG_FILE, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass
        if _out_fn is not None:
            try:
                _out_fn(line)
            except Exception:
                pass


def set_output(fn: Optional[Callable[[str], None]] = None, min_level: str = "INFO") -> None:
    """Configura un callback de salida (recibe str) y el nivel mínimo."""
    global _out_fn, _min_level
    _out_fn = fn
    if min_level in _LOG_LEVELS:
        _min_level = min_level


def debug(msg: Any) -> None:
    _emit("DEBUG", str(msg))


def info(msg: Any) -> None:
    _emit("INFO", str(msg))


def warning(msg: Any) -> None:
    _emit("WARNING", str(msg))


def error(msg: Any) -> None:
    _emit("ERROR", str(msg))


def critical(msg: Any) -> None:
    _emit("CRITICAL", str(msg))


def _emit(level: str, msg: str) -> None:
    if _LOG_LEVELS[level] < _LOG_LEVELS[_min_level]:
        return
    icon = _LEVEL_ICON.get(level, "")
    ts = _now()
    line = f"[{ts}] {level} {icon} {msg}"
    _write(line)


def exception(msg: str = "Excepción no controlada") -> None:
    """Registra un mensaje de error junto con el traceback actual."""
    import traceback
    _emit("ERROR", msg)
    tb = traceback.format_exc()
    for tb_line in tb.strip().splitlines():
        _emit("ERROR", f"   {tb_line}")


class LogRedirector:
    """Redirige stdout/stderr al logger para capturar prints no intencionados."""
    def __init__(self, level: str = "INFO"):
        self.level = level

    def write(self, text: str) -> int:
        text = text.rstrip("\n\r")
        if text:
            _emit(self.level, text)
        return len(text)

    def flush(self) -> None:
        pass


# ============================================================================
# 3) API DE WINDOWS (antes windows_api.py)
# ============================================================================

if WIN:
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    gdi32 = ctypes.windll.gdi32
    shell32 = ctypes.windll.shell32

    # --- user32 ---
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
    gdi32.StretchBlt.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint32,
    ]
    gdi32.StretchBlt.restype = ctypes.c_bool
    gdi32.GetDIBits.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint,
    ]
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
    user32.UnregisterClassW.argtypes = [ctypes.c_void_p]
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


def base_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def ruta_icono_patapon() -> Optional[str]:
    """Devuelve la ruta existente de patapon_icon.ico o None."""
    candidatas = [
        os.path.join(getattr(sys, "_MEIPASS", ""), "patapon_icon.ico") if getattr(sys, "_MEIPASS", None) else "",
        os.path.join(base_dir(), "patapon_icon.ico"),
    ]
    for ico in candidatas:
        if ico and os.path.isfile(ico):
            return ico
    return None


def habilitar_dpi_windows() -> None:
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


# ============================================================================
# 4) ACTUALIZACIONES (antes updates.py)
# ============================================================================


def parsear_version(texto: str) -> Optional[Tuple[Tuple[int, ...], bool]]:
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


def es_version_mas_nueva(actual: str, remota: str) -> bool:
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


def _repo_github_valido(texto: str) -> Optional[str]:
    if not isinstance(texto, str):
        return None
    limpio = texto.strip().strip("/")
    if _RE_REPO.match(limpio):
        return limpio
    return None


def extraer_repo_git_local(inicio_dir: Optional[str] = None) -> Optional[str]:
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


def resolver_repo_github(repo_cfg: Optional[str] = None, inicio_dir: Optional[str] = None) -> str:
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


def _url_actualizacion_segura(url: str) -> bool:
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


def seleccionar_assets_release(data: Dict[str, Any], repo_res: str = "") -> Dict[str, Any]:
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


def buscar_actualizacion_github(version_actual: str = VERSION, repo: Optional[str] = None, timeout: float = 4.0, opener: Any = None) -> Optional[Dict[str, Any]]:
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


def planificar_estrategia_actualizacion(
    info: Dict[str, Any],
    frozen: Optional[bool] = None,
    tiene_unins: Optional[bool] = None,
    tiene_git: Optional[bool] = None,
) -> Tuple[str, str, str]:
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


def descargar_archivo_actualizacion(
    url: str,
    destino: str,
    timeout: float = 45.0,
    opener: Any = None,
    progreso_fn: Any = None,
) -> int:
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


def ejecutar_auto_actualizacion(
    info: Dict[str, Any],
    log_fn: Any = None,
    progreso_fn: Any = None,
    opener: Any = None,
    base_dir_fn: Any = base_dir,
) -> Dict[str, Any]:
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


def iniciar_comprobacion_actualizaciones(
    al_encontrar: Any,
    version_actual: str = VERSION,
    repo: Optional[str] = None,
    timeout: float = 4.0,
    opener: Any = None,
) -> threading.Thread:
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
