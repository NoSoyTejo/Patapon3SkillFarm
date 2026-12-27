# -*- coding: utf-8 -*-
"""
Sistema de logging estructurado para Auto-farm Patapon 3 DXD.
Escritura dual: archivo de log (autofarm.log) y salida a cola/consola si se provee.
"""
import datetime
import os
import sys
import threading
from typing import Any, Callable, Optional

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
