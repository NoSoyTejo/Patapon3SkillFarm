# -*- coding: utf-8 -*-
"""
Sistema de logging estructurado para Auto-farm Patapon 3 DXD.
Escritura dual: archivo de log (autofarm.log) y salida a cola/consola si se provee.
"""
import datetime
import os
import sys
import threading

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
_out_fn = None  # callback opcional: str -> None (ej. poner en cola de Tkinter)
_min_level = "INFO"


def set_output(fn=None, min_level="INFO"):
    """Configura un callback de salida (recibe str) y el nivel mínimo."""
    global _out_fn, _min_level
    _out_fn = fn
    if min_level in _LOG_LEVELS:
        _min_level = min_level


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _write(line):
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


def debug(msg):
    _emit("DEBUG", str(msg))


def info(msg):
    _emit("INFO", str(msg))


def warning(msg):
    _emit("WARNING", str(msg))


def error(msg):
    _emit("ERROR", str(msg))


def critical(msg):
    _emit("CRITICAL", str(msg))


def _emit(level, msg):
    if _LOG_LEVELS[level] < _LOG_LEVELS[_min_level]:
        return
    icon = _LEVEL_ICON.get(level, "")
    ts = _now()
    line = f"[{ts}] {level} {icon} {msg}"
    _write(line)


def exception(msg="Excepción no controlada"):
    """Registra un mensaje de error junto con el traceback actual."""
    import traceback
    _emit("ERROR", msg)
    tb = traceback.format_exc()
    for tb_line in tb.strip().splitlines():
        _emit("ERROR", f"   {tb_line}")


class LogRedirector:
    """Redirige stdout/stderr al logger para capturar prints no intencionados."""
    def __init__(self, level="INFO"):
        self.level = level

    def write(self, text):
        text = text.rstrip("\n\r")
        if text:
            _emit(self.level, text)

    def flush(self):
        pass
