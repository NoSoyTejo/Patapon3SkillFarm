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
import bisect
import collections
import ctypes
import datetime
import json
import math
import os
import queue
import sys
import threading
import time

VERSION = "5.3"

BOTONES = {"pata": "X", "pon": "B", "chaka": "Y", "don": "A"}
TECLAS = {"pata": "a", "pon": "x", "chaka": "s", "don": "z"}

COMANDOS = {
    "ataque":   ["pon", "pon", "pata", "pon"],
    "marcha":   ["pata", "pata", "pata", "pon"],
    "defensa":  ["chaka", "chaka", "pata", "pon"],
    "carga":    ["pon", "pon", "chaka", "chaka"],
    "retirada": ["pon", "pata", "pon", "pata"],
}

WIN = sys.platform == "win32"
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


def base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def aplicar_icono_ventana(root):
    """Aplica el icono Patapon (.ico) a la ventana y barra de tareas en Windows."""
    if not WIN:
        return False
    candidatas = [
        os.path.join(getattr(sys, "_MEIPASS", ""), "patapon_icon.ico") if getattr(sys, "_MEIPASS", None) else "",
        os.path.join(base_dir(), "patapon_icon.ico"),
    ]
    for ico in candidatas:
        if ico and os.path.isfile(ico):
            try:
                root.iconbitmap(ico)
                return True
            except Exception:
                pass
    return False


_ppsspp_cache = [None, "", 0.0]


def buscar_ppsspp_info():
    """Devuelve (hwnd, titulo, minimizada) de PPSSPP o (None, '', False)."""
    if not WIN:
        return None, "", False
    hwnd_c, tit_c, t_c = _ppsspp_cache
    ahora = time.monotonic()
    if hwnd_c and user32.IsWindow(hwnd_c) and user32.IsWindowVisible(hwnd_c):
        if ahora - t_c < 2.5:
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
    encontrados.sort(reverse=True)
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


class _PowerThrottling(ctypes.Structure):
    _fields_ = [("Version", ctypes.c_ulong), ("ControlMask", ctypes.c_ulong), ("StateMask", ctypes.c_ulong)]


def modo_alto_rendimiento():
    sys.setswitchinterval(0.0005)
    if not WIN:
        return
    kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), 0x00000080)
    kernel32.SetThreadPriority(kernel32.GetCurrentThread(), 2)
    ctypes.windll.winmm.timeBeginPeriod(1)
    try:
        st = _PowerThrottling(1, 0x1 | 0x4, 0)
        kernel32.SetProcessInformation(kernel32.GetCurrentProcess(), 4, ctypes.byref(st), ctypes.sizeof(st))
    except Exception:
        pass
    try:
        kernel32.SetThreadExecutionState(0x80000000 | 0x00000001 | 0x00000002)
    except Exception:
        pass


def fin_alto_rendimiento():
    if WIN:
        try:
            kernel32.SetThreadExecutionState(0x80000000)
            ctypes.windll.winmm.timeEndPeriod(1)
        except Exception:
            pass

import atexit
atexit.register(fin_alto_rendimiento)


_margen = [0.0025]


def esperar_hasta(objetivo, stop_ev=None):
    while True:
        if stop_ev is not None and stop_ev.is_set():
            break
        resto = objetivo - time.perf_counter()
        if resto <= 0:
            break
        if resto > _margen[0] + 0.0008:
            time.sleep(min(0.05, resto - _margen[0]))
        elif resto > 0.0002:
            # Busy-wait final para precision sub-ms (sleep(0) no garantiza retorno rapido en Windows)
            time.sleep(0.0001)
        else:
            # Spin-wait ultimos ~200us para precision de compas
            pass
    if (stop_ev is None or not stop_ev.is_set()) and (time.perf_counter() - objetivo > 0.0018 and _margen[0] < 0.012):
        _margen[0] = min(0.012, round(_margen[0] * 1.5, 5))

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


def construir_muestra_deriva(cmd, audio_err_ms=None, jitter_ms=0.0, correccion_ms=0.0, fever_prob=None):
    """Genera un punto normalizado de estabilidad del ritmo y deriva para el gráfico en vivo."""
    if audio_err_ms is not None:
        deriva = float(audio_err_ms)
    elif fever_prob is not None:
        if fever_prob >= 0.45:
            deriva = (0.65 - float(fever_prob)) * 10.0 + float(jitter_ms) * 0.4
        else:
            deriva = (1.0 - float(fever_prob)) * 16.0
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
    """Calcula el porcentaje de precisión rítmica desde la deriva promedio absoluta."""
    if not ia_activa:
        return None
    activas = [m for m in muestras if m.get("cmd", 0) > 0]
    usar = activas if activas else list(muestras)
    if not usar:
        return 100, 0.0
    media_abs = round(sum(abs(float(m.get("deriva_ms", 0.0))) for m in usar) / len(usar), 1)
    pct = max(0, min(100, int(round(100.0 - media_abs * 3.2))))
    return pct, media_abs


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


# ============================================================ audio del juego -> compás real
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
        try:
            if self._p is not None:
                self._p.terminate()
        except Exception:
            pass
        self._flujo = None
        self._p = None

    def _callback(self, datos, frames, info, estado):
        try:
            self.procesar(datos, time.perf_counter())
        except Exception:
            pass
        return (None, self._pa.paContinue)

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
                nov = le - sum(self._hist) / len(self._hist)
                if nov > 0.4:
                    nuevos_ev.append(((self._hops + 0.5) * dur, nov))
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
    def _buscar(T, W, sw, p_lo, p_hi, paso_rel):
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
            if R > mejor[0]:
                mejor = (R, P, c, s)
            P *= (1.0 + paso_rel)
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
        ev = []
        vent_hit = min(0.20, 0.42 * p0)
        for ta, w in eventos_snap:
            t = off + ta
            if t < ahora - ventana:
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
        # Ponderación exponencial por recencia (tau=14 s) para reaccionar rápido a cambios de PPSSPP
        W = [w * w * math.exp(-max(0.0, ahora - t) / 14.0) for t, w in ev]
        sw = sum(W)
        sw2 = sum(x * x for x in W)
        neff = sw * sw / sw2
        if neff < 10:
            return None
        R, P, c, s = self._buscar(T, W, sw, p0 * (1 - ancho), p0 * (1 + ancho), 0.0004 if ancho > 0.01 else 0.0005)
        R, P, c, s = self._buscar(T, W, sw, P * 0.9992, P * 1.0008, 0.00004)
        base = 1.0 / math.sqrt(neff)
        conf = max(0.0, (R - base) / (1.0 - base))
        fase = (math.atan2(s, c) / 6.283185307179586) * P
        return {"periodo": P, "fase": fase, "conf": conf, "n": len(ev), "t": ahora}

    def _bucle(self):
        while not self._parar.wait(2.0 if self.ultimo else 1.2):
            try:
                minimo_est = 12 if (self.ultimo is None and time.perf_counter() - self._t_iniciado >= 4.0) else 18
                est = self.estimar(self.p0, minimo=minimo_est)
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

        # Ancla de referencia Fever: sube rápido en Fever saludable y cae muy lento si se pierde el Fever
        if self.frames <= 35:
            self._base_mov = max(self._base_mov, m_avg)
            self._base_chroma = max(self._base_chroma, c_avg)
            self._pico_chroma = max(self._pico_chroma, c_avg)
        else:
            self._pico_chroma = max(self._pico_chroma * 0.9995, c_avg)
            est_score = (
                0.45 * min(1.0, c_avg / max(0.06, self._base_chroma))
                + 0.35 * min(1.0, m_avg / max(0.02, self._base_mov))
                + 0.20 * pulso
            )
            if est_score >= 0.55 or c_avg >= self._base_chroma:
                self._base_mov = 0.985 * self._base_mov + 0.015 * max(m_avg, 0.02)
                self._base_chroma = 0.985 * self._base_chroma + 0.015 * max(c_avg, 0.06)
            else:
                self._base_mov = 0.998 * self._base_mov + 0.002 * max(m_avg, 0.02)
                self._base_chroma = max(self._pico_chroma * 0.72, 0.998 * self._base_chroma + 0.002 * max(c_avg, 0.06))

        mov_ref = max(0.02, self._base_mov)
        chr_ref = max(0.06, self._base_chroma)
        score = (0.45 * min(1.0, chroma / chr_ref)
                 + 0.35 * min(1.0, m_avg / mov_ref)
                 + 0.20 * pulso)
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
        self._tendencia_ms_s = 0.0
        # Debounce para guardado JSON (evita I/O en bucle caliente)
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
                self.datos = raw
        except (OSError, ValueError):
            self.datos = {"perfiles": {}}

    def snapshot_json(self):
        return json.dumps(self.datos, ensure_ascii=False, indent=1)

    def _programar_guardado(self):
        # Debounce: guardar cada 5s maximo, no en cada comando
        self._guardar_pendiente = True
        if self._guardar_timer is None:
            self._guardar_timer = threading.Timer(5.0, self._guardar_ahora)
            self._guardar_timer.daemon = True
            self._guardar_timer.start()

    def _guardar_ahora(self):
        self._guardar_timer = None
        if not self._guardar_pendiente:
            return
        self._guardar_pendiente = False
        if self._guardar_fn:
            self._guardar_fn(self.ruta, self.snapshot_json())
        else:
            try:
                with open(self.ruta, "w", encoding="utf-8") as fh:
                    fh.write(self.snapshot_json())
            except OSError:
                pass

    def forzar_guardado(self):
        """Guardar inmediatamente (al parar farm)."""
        if self._guardar_timer:
            self._guardar_timer.cancel()
            self._guardar_timer = None
        self._guardar_ahora()

    def perfil(self, vel):
        return self.datos.get("perfiles", {}).get(self._clave(vel))

    def reiniciar(self, vel=None):
        if vel is None:
            self.datos = {"perfiles": {}}
        else:
            self.datos.get("perfiles", {}).pop(self._clave(vel), None)
        self.racha_actual = 0
        self._caidas_consecutivas = 0
        self._comp_acum_ms = 0.0
        self._fase_acum_ia_ms = 0.0
        self._en_recuperacion = False
        self._tendencia_ms_s = 0.0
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
        self._tendencia_ms_s = 0.0
        p = self.perfil(farmer.velocidad)
        if not p or p.get("experiencias", 0) < 1 or p.get("mejor_racha", 0) < 8:
            farmer.ia_estado = "IA: aprendiendo desde cero"
            return
        bpm_ap = sanear_bpm(p.get("bpm_optimo", farmer.bpm), farmer.bpm)
        self._tendencia_ms_s = float(p.get("tendencia_ms_s", 0.0) or 0.0)
        if abs(farmer.bpm - 120.0) < 0.15 and abs(bpm_ap - farmer.bpm) <= 0.8:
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
        self._programar_guardado()
        return perfiles[clave]

    def registrar_episodio(self, vel, tipo, racha, bpm, fase_ms):
        clave = self._clave(vel)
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
        if not fuerza and (abs(self._fase_acum_ia_ms) < 3.5 or dt_s < 12.0 or cmds_desde < 4):
            return 0.0
        pend_ms_s = self._fase_acum_ia_ms / dt_s
        delta_bpm = max(-0.080, min(0.080, -farmer.bpm * (pend_ms_s / 1000.0) * 0.85))
        if abs(delta_bpm) < 0.002:
            return 0.0
        nuevo_bpm = sanear_bpm(farmer.bpm + delta_bpm, farmer.bpm)
        if abs(nuevo_bpm - farmer.B0) > 1.2:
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
        activas_4 = [m for m in farmer.obtener_deriva_hist() if m.get("cmd", 0) > 0][-4:]
        media_4 = (sum(m.get("deriva_ms", 0.0) for m in activas_4) / len(activas_4)) if len(activas_4) >= 4 else 0.0

        # 2. Compensación proactiva por tendencia aprendida cuando no hay audio bloqueado (evita caída en cmd 25-35)
        if not audio_ok and abs(self._tendencia_ms_s) >= 0.06:
            dur_cmd = farmer.tiempos_por_ciclo * farmer.periodo_efectivo()
            self._comp_acum_ms += max(-1.2, min(1.2, -self._tendencia_ms_s * dur_cmd))
            if abs(self._comp_acum_ms) >= 1.0:
                paso_p = round(self._comp_acum_ms)
                delta_p = farmer._aplicar_ajuste_ia_fase(paso_p)
                self._comp_acum_ms -= paso_p
                self._fase_acum_ia_ms += delta_p
                corr_ia_cmd += delta_p

        # 3. Auto-calibración continua de BPM desde pendiente real de WASAPI (antes de que rompa Fever)
        if audio_ok and farmer.auto_bpm and cmd_num % 3 == 0 and len(farmer.e_hist) >= 8:
            ult_a = list(farmer.e_hist)[-12:]
            t0_a = ult_a[0][0]
            P_a = farmer.periodo_efectivo()
            pts_a = [(t - t0_a, farmer._envolver_fase(e - farmer.e_ref, P_a) * 1000.0) for t, e in ult_a]
            if pts_a[-1][0] >= 8.0:
                reg_a = farmer._regresion(pts_a)
                if reg_a and abs(reg_a[0]) >= 0.08:
                    pend_a = reg_a[0]
                    db = max(-0.035, min(0.035, -farmer.bpm * (pend_a / 1000.0) * 0.62))
                    if abs(db) >= 0.002:
                        nuevo_b = sanear_bpm(farmer.bpm + db, farmer.bpm)
                        if abs(nuevo_b - farmer.B0) <= 1.2:
                            farmer.bpm = nuevo_b
                            farmer.bpm_segs.append((ahora - (farmer.t_inicio or ahora), nuevo_b))
                            if farmer.audio is not None:
                                farmer.audio.p0 = farmer.periodo_efectivo()
                            self._tendencia_ms_s = round(0.6 * self._tendencia_ms_s + 0.4 * pend_a, 3)

        # 4. Vigilancia y recuperación rápida autónoma (barrido inteligente + recalibración automática de BPM)
        if self._en_recuperacion:
            fever_recuperado = (
                (vis_ok and fever_v >= 0.56)
                or (audio_alineado and (not vis_ok or fever_v >= 0.48))
            )
            if fever_recuperado:
                self._rec_salud_streak += 1
                if self._rec_salud_streak >= 2:
                    self._en_recuperacion = False
                    self._rec_salud_streak = 0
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
                if (cmd_num - self._ultimo_ajuste_cmd) >= 2:
                    self._ultimo_ajuste_cmd = cmd_num
                    self._rec_paso += 1
                    espiral = (4, -8, 12, -16, 20, -24, 14, -14)
                    if audio_ok and audio_err_ms is not None and abs(audio_err_ms) >= 4.0:
                        paso_rec = round(max(-8.0, min(8.0, 0.55 * audio_err_ms)))
                    else:
                        idx_e = (self._rec_paso - 1) % len(espiral)
                        paso_rec = espiral[idx_e] * self._dir_exploracion
                    delta_ap = farmer._aplicar_ajuste_ia_fase(paso_rec)
                    self._rec_delta_total_ms += delta_ap
                    self._fase_acum_ia_ms += delta_ap
                    corr_ia_cmd += delta_ap
                    if self._rec_paso <= 4:
                        self.log(f">>> IA buscando punto Fever (paso {self._rec_paso}): ajuste {delta_ap:+.0f} ms "
                                 f"(fase total {farmer.fase_ms:+.0f} ms).")
        elif (vis_ok and cmd_num >= 10) or (audio_err_ms is not None and cmd_num >= 10):
            caida_ahora = (vis_ok and fever_v < 0.42) or (audio_err_ms is not None and abs(audio_err_ms) > 22.0)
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
                # Elegir dirección inicial más probable según error WASAPI o tendencia acumulada
                if audio_err_ms is not None and abs(audio_err_ms) >= 4.0:
                    paso_init = round(max(-8.0, min(8.0, 0.55 * audio_err_ms)))
                    self._dir_exploracion = 1 if paso_init >= 0 else -1
                elif len(activas_4) >= 4 and abs(media_4) >= 1.5:
                    paso_init = round(max(-4.0, min(4.0, -0.45 * media_4)))
                    self._dir_exploracion = 1 if paso_init >= 0 else -1
                else:
                    if abs(self._tendencia_ms_s) >= 0.05:
                        self._dir_exploracion = -1 if self._tendencia_ms_s > 0 else 1
                    else:
                        self._dir_exploracion *= -1
                    paso_init = 4 * self._dir_exploracion
                delta_ap = farmer._aplicar_ajuste_ia_fase(paso_init)
                self._rec_delta_total_ms += delta_ap
                self._fase_acum_ia_ms += delta_ap
                corr_ia_cmd += delta_ap
                self.registrar_episodio(farmer.velocidad, "auto_vision", self._rec_racha_antes, farmer.bpm, farmer.fase_ms)
                if getattr(farmer, "sonido_fever", False) and not farmer.dry_run:
                    tocar_tono_fever("perdido")
                self.log(f">>> IA detectó pérdida de Fever (mov {mov_pct}% · pulso {int((fever_v or 0.5) * 100)}%): "
                         f"iniciando auto-recuperación ({delta_ap:+.0f} ms).")
        elif (not audio_ok and len(activas_4) >= 4
              and abs(media_4) >= 1.1 and (not vis_ok or fever_v < 0.78)):
            paso_suave = round(max(-2.0, min(2.0, -0.42 * media_4)))
            if paso_suave == 0 and abs(media_4) >= 1.1:
                paso_suave = -1 if media_4 > 0 else 1
            if paso_suave != 0:
                delta_s = farmer._aplicar_ajuste_ia_fase(paso_suave)
                self._fase_acum_ia_ms += delta_s
                corr_ia_cmd += delta_s
                self._auto_calibrar_bpm_desde_deriva(farmer, cmd_num, ahora)

        # Auto-calibrar BPM siempre que la IA acumule deriva sostenida
        if not self._en_recuperacion and abs(self._fase_acum_ia_ms) >= 3.5:
            self._auto_calibrar_bpm_desde_deriva(farmer, cmd_num, ahora)

        if hasattr(farmer, "_ultima_corr_ia_ms"):
            farmer._ultima_corr_ia_ms = round(corr_ia_cmd, 2)

        p_act = self.perfil(farmer.velocidad)
        rec = p_act.get("mejor_racha", 0) if p_act else 0
        if self._en_recuperacion:
            farmer.ia_estado = f"IA auto-recuperando Fever (paso {self._rec_paso}, ajuste {self._rec_delta_total_ms:+.0f} ms)"
        elif vis_ok:
            farmer.ia_estado = f"IA visión activa · mov {mov_pct}% · Fever {int(fever_v * 100)}% · racha {self.racha_actual} (récord {rec})"
        elif audio_ok:
            farmer.ia_estado = f"IA + WASAPI activos · {farmer.bpm:.3f} BPM · racha {self.racha_actual} cmd (récord {rec})"
        else:
            farmer.ia_estado = f"IA activa · {farmer.bpm:.3f} BPM · racha {self.racha_actual} cmd (récord {rec})"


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
        self.golpes_buf = []
        self.cmd_actual = ""
        self.tiempo_actual = 0
        self.on_golpe = None
        self.pad = None
        self.pad_mapa = None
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
        self.e_ms = None
        self.e_hist = collections.deque(maxlen=60)
        self._id_est_aplicado = 0
        self._audio_fll_streak = 0
        self.ia_activa = True
        self.sonido_fever = False
        self.detectar_habilidad = True
        self.accion_habilidad = "pausar"
        self.slots_cola = ["ataque"]
        self.slot_cola_idx = 0
        self.habilidades_subidas = 0
        self._ultimo_hab_cmd = 0
        self.progreso_cs_pct = 0.0
        self._ultimo_hab_prog_pct = 0.0
        self._fever_manual_perdido = False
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
        self._io_q = queue.Queue()
        self.ia = CerebroIA(self.log, guardar_fn=self._encolar_ia)
        self._io_hilo = threading.Thread(target=self._io_worker, daemon=True)
        self._io_hilo.start()

    def _aplicar_ajuste_ia_fase(self, ms):
        if not ms:
            return 0.0
        min_ia = sanear_fase(self._fase_inicial_ms - 120.0)
        max_ia = sanear_fase(self._fase_inicial_ms + 120.0)
        nueva = max(min_ia, min(max_ia, sanear_fase(self.fase_ms + ms, self.fase_ms)))
        delta = nueva - self.fase_ms
        if delta != 0:
            self.fase_ms = nueva
            if self.e_ref is not None:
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

    def _crear_golpe(self):
        if self.dry_run:
            return lambda n: None
        if not WIN:
            raise RuntimeError("El mando virtual solo funciona en Windows (usa --dry-run para probar el ritmo).")
        self.cargar_teclado()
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
        if self.pad is None:
            try:
                self.pad = vg.VX360Gamepad()
            except Exception as e:
                raise RuntimeError(f"No se pudo crear el mando virtual: {e}. ¿Está instalado el driver ViGEmBus?")
            self.pad_mapa = {
                "X": vg.XUSB_BUTTON.XUSB_GAMEPAD_X,
                "B": vg.XUSB_BUTTON.XUSB_GAMEPAD_B,
                "Y": vg.XUSB_BUTTON.XUSB_GAMEPAD_Y,
                "A": vg.XUSB_BUTTON.XUSB_GAMEPAD_A,
            }

        def golpe(n):
            mantener = self.mantener_efectivo_s()
            b = self.pad_mapa[BOTONES[n]]
            self.pad.press_button(button=b)
            self.pad.update()
            time.sleep(mantener)
            self.pad.release_button(button=b)
            self.pad.update()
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
        self.reiniciar_grafica_deriva()
        self.e_ref = None
        self.e_hist.clear()
        self._id_est_aplicado = 0
        self._audio_fll_streak = 0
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
        if self.ia_activa:
            self.ia.aplicar_memoria_inicial(self)
        if (self.ia_activa or self.detectar_habilidad) and WIN and not self.dry_run:
            self.vision.iniciar(beat_fn=lambda: self.tiempo_actual)
        self.hilo = threading.Thread(target=self._run, args=(golpe,), daemon=True)
        self.hilo.start()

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
            estancado = bool(
                prev and not es_subida and prog < 100.0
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
        span_min = max(0.05, (pts[-1]["t_s"] - pts[0]["t_s"]) / 60.0)
        delta_tot = max(0.0, pts[-1]["prog"] - pts[0]["prog"])
        ritmo = round(delta_tot / span_min, 1)
        estancs = sum(1 for p in pts if p["estancado"])
        if self.pausado:
            return ("pausado", "En pausa", ritmo, estancs)
        win = pts[-4:]
        w_delta = max(0.0, win[-1]["prog"] - win[0]["prog"])
        if any(p["estancado"] for p in pts[-2:]) or (len(pts) >= 3 and w_delta < 0.3 and pts[-1]["prog"] < 100.0):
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
                return "continuar"
            self._ultimo_hab_prog_pct = self.progreso_cs_pct
            self.pausado = True
            self.pausar_cronometro()
            self.estado = "en pausa"
            self.log(f">>> ¡SUBIDA DE HABILIDAD ({fuente}{conf_txt})! Todas las habilidades de la cola completadas ({prev_cmd.upper()}). Auto-farm en pausa.")
            return "pausar"
        if accion == "detener":
            self.progreso_cs_pct = 0.0
            self._ultimo_hab_prog_pct = 0.0
            self.pausado = True
            self.detener_cronometro()
            self.estado = "parado"
            self.stop.set()
            self.go.set()
            self.log(f">>> ¡SUBIDA DE HABILIDAD ({fuente}{conf_txt})! Auto-farm detenido automáticamente.")
            return "detener"
        if accion == "avisar":
            self._ultimo_hab_prog_pct = self.progreso_cs_pct
            self.log(f">>> ¡SUBIDA DE HABILIDAD ({fuente}{conf_txt})! Aviso emitido (el farm continúa).")
            return "continuar"
        self._ultimo_hab_prog_pct = self.progreso_cs_pct
        self.pausado = True
        self.pausar_cronometro()
        self.estado = "en pausa"
        self.log(f">>> ¡SUBIDA DE HABILIDAD ({fuente}{conf_txt})! Auto-farm en pausa para revisar en PPSSPP.")
        return "pausar"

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
        # Forzar guardado de memoria IA al parar
        try:
            self.ia.forzar_guardado()
        except Exception:
            pass

    def alternar_pausa(self):
        if not self.activo():
            return
        if self.estado.startswith(("esperando", "tocando")):
            self.go.set()
            return
        self.pausado = not self.pausado
        self.estado = "en pausa" if self.pausado else "farmeando"
        if self.pausado:
            self.pausar_cronometro()
        else:
            self.reanudar_cronometro()
        self._limpiar_sensores_habilidad()
        if not self.pausado:
            self._idx_log = len(self.desvios)
        self.log(">>> EN PAUSA (el ritmo se mantiene)" if self.pausado else ">>> REANUDADO")

    def probar(self):
        golpe = self._crear_golpe()
        self.log("Probando el mando virtual en PPSSPP: Pata, Pon, Chaka, Don (1 s entre cada uno)...")
        for n in ("pata", "pon", "chaka", "don"):
            golpe(n)
            self.log(f"  {n.upper()} enviado")
            time.sleep(1)

    def _io_worker(self):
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
        teclas = set(self.teclas.values())
        p = self.periodo_efectivo()
        ncmd = max(1, int(self.inicio_comandos))
        tomas = []
        ev = threading.Event()

        def cb(e):
            if e.event_type == "down" and e.name in teclas:
                t = time.perf_counter()
                if tomas and e.name == tomas[-1][1] and t - tomas[-1][0] < min(0.15, 0.4 * p):
                    return
                tomas.append((t, e.name))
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
        bpm_medido = round(60.0 / (P * vel), 3)
        self.audio_bpm_est = bpm_medido
        if est["id"] == self._id_est_aplicado:
            return 0.0
        self._id_est_aplicado = est["id"]
        self.e_hist.append((ahora, e))
        if self.auto_bpm and est["conf"] >= 0.32 and abs(bpm_medido - self.B0) <= 0.8:
            self._audio_fll_streak += 1
            if self._audio_fll_streak >= 2:
                paso = max(-0.040, min(0.040, 0.32 * (bpm_medido - self.bpm)))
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
        if abs(err) <= 0.050:
            corr_s = max(-0.006, min(0.006, 0.55 * err))
        else:
            corr_s = max(-0.008, min(0.008, 0.35 * err))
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

    def _calidad(self, desvio_ms):
        if desvio_ms > 6:
            return "gris"
        if self._audio_ok():
            err = abs(self._envolver_fase((self.e_ms / 1000.0) - self.e_ref, self.periodo_efectivo())) * 1000.0
            return "arcoiris" if err <= 12 else ("amarillo" if err <= 25 else "gris")
        fr = self.fraccion_aguante()
        if fr is not None:
            if fr >= 1.0:
                return "gris"
            if fr >= 0.8:
                return "amarillo"
        return "arcoiris"

    def _run(self, golpe):
        try:
            modo_alto_rendimiento()
            anchor, ncmd_mios = self._sincronizar()
            if anchor is None:
                self.estado = "parado"
                return
            self.t_inicio = time.perf_counter()
            self._idx_log = 0
            self._reiniciar_referencia()
            objetivo = anchor + self.tiempos_por_ciclo * ncmd_mios * self.periodo_efectivo()
            tiempo = 0
            idx = ncmd_mios
            self.estado = "farmeando"
            self._csv("inicio", f"secuencia={'+'.join(self.secuencia)};vel={self.velocidad:.2f}x;audio={self.audio is not None}")
            aviso_min = False
            aviso_audio_silencio = False
            while not self.stop.is_set():
                p_actual = self.periodo_efectivo()
                obj_real = objetivo + self.fase_ms / 1000.0
                ahora_pre = time.perf_counter()
                if ahora_pre - obj_real > 1.0:
                    saltos = int((ahora_pre - obj_real) / p_actual)
                    objetivo += saltos * p_actual
                    obj_real = objetivo + self.fase_ms / 1000.0
                esperar_hasta(obj_real, self.stop)
                if self.stop.is_set():
                    break
                if self.pausado:
                    self.estado = "en pausa"
                    tiempo = (tiempo + 1) % self.tiempos_por_ciclo
                    objetivo += p_actual
                    continue
                real = time.perf_counter()
                self.tiempo_actual = tiempo
                if self.detectar_habilidad and self.accion_habilidad == "siguiente" and self.slots_cola:
                    self.cmd_actual = self.slots_cola[min(self.slot_cola_idx, len(self.slots_cola) - 1)]
                else:
                    self.cmd_actual = self.secuencia[idx % len(self.secuencia)]
                if self.auto_bpm and self.ev_activo and self.t_ultimo_click and real - self.t_ultimo_click >= 8:
                    self._cerrar_evento(True)

                if tiempo < 4:
                    self.estado = "farmeando"
                    nombre = COMANDOS[self.cmd_actual][tiempo]
                    desvio = (real - obj_real) * 1000.0
                    self.desvios.append(desvio)
                    if self.on_golpe:
                        self.on_golpe(nombre, self._calidad(desvio))
                    if self.audio is not None:
                        self.audio.registrar_hit(real)
                    golpe(nombre)
                    self.golpes_buf.append((time.time(), nombre, round(desvio, 2), round(self.fase_ms, 1), self.bpm, self.velocidad))
                elif tiempo == 5 and WIN and not self.dry_run:
                    hwnd, _, minimizada = buscar_ppsspp_info()
                    if hwnd and minimizada:
                        self.pausado = True
                        self.pausar_cronometro()
                        self.estado = "en pausa"
                        self.log("!!! PPSSPP está MINIMIZADO: el emulador pierde el ritmo al minimizarse. "
                                 "Pausé el auto-farm. Restaura la ventana y reanuda o vuelve a empezar.")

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
                objetivo += self.periodo_efectivo()
                if not self.pausado and not self.stop.is_set():
                    objetivo += self._pll(objetivo + self.fase_ms / 1000.0)
        except Exception as e:
            self.log(f"ERROR: {e}")
        finally:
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
                self.log(f"Listo: {self.comandos_hechos} comandos · tiempo {formatear_cronometro(self.obtener_tiempo_sesion_s())}. "
                         f"Imprecisión del script: media {sum(self.desvios) / len(self.desvios):.2f} ms, máx {max(self.desvios):.2f} ms")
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
    ap.add_argument("--accion-habilidad", choices=["pausar", "siguiente", "detener", "avisar"], default="pausar",
                    help="qué hacer al detectar subida de habilidad (default: pausar)")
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
        sys.exit(str(e))
    f.inicio, f.bpm, f.velocidad, f.fase_ms = a.inicio, sanear_bpm(a.bpm), sanear_velocidad(a.velocidad), sanear_fase(a.fase_ms)
    f.inicio_comandos = max(1, min(3, a.inicio_comandos))
    f.mantener_ms, f.ciclos, f.horas = a.mantener_ms, a.ciclos, a.horas
    f.usar_audio = a.audio
    f.ia_activa = not a.sin_ia
    f.detectar_habilidad = not a.sin_habilidad
    f.accion_habilidad = a.accion_habilidad
    if a.accion_habilidad == "siguiente":
        unicos = list(dict.fromkeys(f.secuencia))
        f.slots_cola = unicos if unicos else ["ataque"]
        f.slot_cola_idx = 0
        f.secuencia = [f.slots_cola[0]]
    f.dry_run = a.dry_run
    f.teclas = {k: getattr(a, f"tecla_{k}") for k in TECLAS}
    try:
        if a.probar:
            time.sleep(2)
            f.probar()
            return
        registrar_atajos(f)
        print(f"Auto-farm Patapon 3 DXD v{VERSION} | secuencia: {','.join(f.secuencia)} | vel: {f.velocidad:.2f}x | "
              f"{f.tiempos_por_ciclo * f.periodo_efectivo():.2f} s/cmd")
        f.iniciar()
    except RuntimeError as e:
        sys.exit(str(e))
    try:
        while f.activo():
            time.sleep(0.2)
    except KeyboardInterrupt:
        f.detener()
        time.sleep(0.5)


# ============================================================ ventana tribal completa (Edición Final v5.3)
def gui(dry_run=False):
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
    root.title(f"Auto-farm Patapon 3 DXD  v{VERSION} · Edición Final")
    aplicar_icono_ventana(root)
    root.configure(bg=FONDO)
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
    lbl_prec_sub = tk.Label(box_prec, text="deriva media ±0.0 ms", bg="#240b08", fg="#ffe8b8", font=("Consolas", 8), anchor="e")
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

    vis.bind("<Configure>", lambda _e: refrescar_primero())
    for c in combos:
        c.bind("<<ComboboxSelected>>", refrescar_primero)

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

    def animar_aros():
        activos = [nombre for nombre, est in aro_estado.items() if est == "arcoiris"]
        if activos:
            angulo[0] = (angulo[0] + 14) % 360
            for nombre in activos:
                for k, a in enumerate(arcos[nombre]):
                    tambores.itemconfig(a, start=(k * 60 + angulo[0]) % 360)
            root.after(95, animar_aros)
        else:
            root.after(350, animar_aros)

    box_vivo = tk.Frame(p4, bg=TARJETA_CLARA, highlightthickness=1, highlightbackground="#d5be87", bd=0)
    box_vivo.pack(fill="x", pady=(4, 6))
    ind_vivo = tk.Frame(box_vivo, bg=ROJO, width=5)
    ind_vivo.pack(side="left", fill="y")
    lbl_vivo = tk.Label(box_vivo, text="En espera", bg=TARJETA_CLARA, fg=ROJO, font=("Consolas", 9, "bold"),
                        anchor="center", justify="center", pady=5)
    lbl_vivo.pack(side="left", fill="x", expand=True)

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
    f.usar_audio = bool(var_audio.get())
    f.auto_bpm = bool(var_auto.get())
    f.ia_activa = bool(var_ia.get())
    f.sonido_fever = bool(var_sonido.get())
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
    row_hab_acc.pack(fill="x", padx=8, pady=(0, 6))
    lbl_hab_acc = tk.Label(row_hab_acc, text="Al subir:", bg=TARJETA_CLARA, fg=BORDE, font=F_MINI)
    lbl_hab_acc.pack(side="left", padx=(0, 5))

    def _hover_hab(encima):
        bg_h = "#fffdf4" if encima else TARJETA_CLARA
        bd_h = DORADO if encima else "#cbb47d"
        box_hab.config(bg=bg_h, highlightbackground=bd_h)
        row_hab_top.config(bg=bg_h)
        cv_hab_chk.config(bg=bg_h)
        lbl_hab_chk.config(bg=bg_h)
        row_hab_acc.config(bg=bg_h)
        lbl_hab_acc.config(bg=bg_h)

    for _w in (box_hab, row_hab_top, cv_hab_chk, lbl_hab_chk, row_hab_acc, lbl_hab_acc):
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
        f.accion_habilidad = ACCION_LABEL_A_CLAVE.get(var_accion_hab.get(), "pausar")

    def arrancar(inicio):
        if f.activo():
            cola.put("Ya está en marcha. Pulsa ¡Detener! primero.")
            return
        aplicar_config(inicio)
        guardar_config()
        for n in aro_estado:
            poner_aro(n, "neutro")
        try:
            f.iniciar()
        except Exception as e:
            cola.put(f"ERROR: {e}")

    def probar():
        def tarea():
            try:
                f.probar()
            except Exception as e:
                cola.put(f"ERROR: {e}")
        threading.Thread(target=tarea, daemon=True).start()

    ruta_cfg = os.path.join(base_dir(), "autofarm_config.json")

    def guardar_config(avisar=False):
        try:
            cfg = {"cmds": [c.get() for c in combos], "veces": [1 for _ in combos],
                   "bpm": f.bpm if f.activo() else sanear_bpm(num(e_bpm, float, 120.0)),
                   "velocidad": f.velocidad if f.activo() else sanear_velocidad(vel_var.get()),
                   "fase": f.fase_ms if f.activo() else sanear_fase(num(e_fase, float, 0.0)),
                   "ciclos": e_ciclos.get(), "horas": e_horas.get(), "auto": bool(var_auto.get()),
                   "ncmd": sp_ncmd.get(), "audio": bool(var_audio.get()), "ia": bool(var_ia.get()),
                   "sonido": bool(var_sonido.get()), "sonido_opt_v2": True,
                   "habilidad": bool(var_hab.get()),
                   "accion_habilidad": ACCION_LABEL_A_CLAVE.get(var_accion_hab.get(), "pausar"),
                   "e_ref_ms": None if f.e_ref is None else f.e_ref * 1000.0, "aguante": f.aguante_hist}
            with open(ruta_cfg, "w", encoding="utf-8") as fh:
                json.dump(cfg, fh, ensure_ascii=False, indent=1)
            if avisar:
                cola.put(">>> Configuración guardada en autofarm_config.json.")
        except Exception as e:
            cola.put(f"No se pudo guardar la configuración: {e}")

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
    lbl_estab_val.pack(side="left", padx=(4, 0))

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

    def cargar_config():
        try:
            with open(ruta_cfg, encoding="utf-8") as fh:
                c = json.load(fh)
        except (OSError, ValueError):
            return
        try:
            for i, cb in enumerate(combos):
                if i < len(c.get("cmds", [])) and (c["cmds"][i] in COMANDOS or (i > 0 and c["cmds"][i] == "(ninguno)")):
                    cb.set(c["cmds"][i])
            poner(e_bpm, f"{sanear_bpm(c.get('bpm', 120.0)):.3f}")
            poner(e_fase, f"{sanear_fase(c.get('fase', 0)):.0f}")
            validar_fase_visual()
            poner_vel(c.get("velocidad", 1.0))
            poner(e_ciclos, c.get("ciclos", 0))
            poner(e_horas, c.get("horas", 0))
            var_auto.set(bool(c.get("auto", True)))
            var_audio.set(bool(c.get("audio", True)))
            var_ia.set(bool(c.get("ia", True)))
            # Unificar clave: usar solo "sonido" (soundEnabled era legacy)
            sonido_val = c.get("sonido", False)
            var_sonido.set(bool(sonido_val) if c.get("sonido_opt_v2") else False)
            var_hab.set(bool(c.get("habilidad", True)))
            var_accion_hab.set(ACCION_CLAVE_A_LABEL.get(c.get("accion_habilidad", "pausar"), "Pausar y avisar"))
            f.auto_bpm = bool(var_auto.get())
            f.usar_audio = bool(var_audio.get())
            f.ia_activa = bool(var_ia.get())
            f.sonido_fever = bool(var_sonido.get())
            actualizar_hab_cfg()
            f.slots_cola = leer_slots_cola()
            sp_ncmd.delete(0, "end")
            sp_ncmd.insert(0, str(c.get("ncmd", 2)))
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
        except Exception as e:
            cola.put(f"No se pudo leer la configuracion guardada: {e}")
    def poll_golpes():
        try:
            while True:
                nombre, calidad = golpes.get_nowait()
                destello(nombre)
                poner_aro(nombre, calidad)
        except queue.Empty:
            pass
        root.after(30, poll_golpes)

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

    def refrescar():
        try:
            while True:
                acc = acciones.get_nowait()
                if acc == "ya":
                    arrancar("ya")
        except queue.Empty:
            pass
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
        if hwnd:
            ui_cfg("dot_ppsspp", lbl_dot_ppsspp, fg=ROJO if minz else VERDE)
            ui_cfg("ppsspp", lbl_ppsspp,
                   text=f"Enlace PPSSPP: {tit[:36]}" + (" (MINIMIZADO)" if minz else ""),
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
        color = VERDE if f.estado == "farmeando" else (DORADO if (f.estado == "en pausa" or f.estado.startswith(("esperando", "tocando"))) else "#53341a")
        dot_col = "#7ee787" if f.estado == "farmeando" else ("#fff4d4" if color == DORADO else "#ffd27a")
        ui_cfg("barra_frm", barra_frm, bg=color)
        ui_cfg("barra_dot", barra_dot, bg=color, fg=dot_col)
        ui_cfg("barra", barra, text=f"Estado: {f.estado}{extra}", bg=color)
        ui_cfg("barra_ver", barra_ver, bg=color)

        prec_res = calcular_precision_ia(f.obtener_deriva_hist(), bool(var_ia.get()))
        if prec_res is None:
            ui_cfg("prec_tit", lbl_prec_tit, text="PILOTO IA")
            ui_cfg("prec_val", lbl_prec_val, text="MANUAL", fg="#ffd27a")
            ui_cfg("prec_sub", lbl_prec_sub, text="IA en pausa")
        else:
            pct_ia, med_ia = prec_res
            col_prec = "#7ee787" if pct_ia >= 85 else ("#ffd27a" if pct_ia >= 65 else "#ff9b85")
            ui_cfg("prec_tit", lbl_prec_tit, text="PRECISIÓN IA")
            ui_cfg("prec_val", lbl_prec_val, text=f"{pct_ia}%", fg=col_prec)
            ui_cfg("prec_sub", lbl_prec_sub, text=f"deriva media ±{med_ia:.1f} ms")

        if activo and f.ia_activa:
            if f.vision.activo:
                snap = f.vision.resumen()
                if snap.get("senial_ok"):
                    perf_ia = f.ia.perfil(f.velocidad)
                    rec_ia = perf_ia.get("mejor_racha", 0) if perf_ia else 0
                    ui_cfg("ia", lbl_ia,
                           text=f"IA visual y memoria: mov {int(round(snap['mov'] * 100))}% · Fever {int(round(snap['fever_prob'] * 100))}% · racha {f.ia.racha_actual} (récord {rec_ia})",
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
        dibujar_grafica_deriva()
        dibujar_grafica_progreso()
        refrescar_auditoria()
        root.after(220 if activo else 350, refrescar)

    def cerrar():
        guardar_config()
        f.detener()
        # Cerrar handle del mutex de instancia unica
        global _instancia
        if WIN and _instancia:
            try:
                kernel32.CloseHandle(_instancia[0])
            except Exception:
                pass
            _instancia.clear()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", cerrar)
    try:
        registrar_atajos(f, al_iniciar=lambda: acciones.put("ya"))
    except RuntimeError as e:
        cola.put(f"AVISO: {e}")
    cargar_config()
    refrescar_primero()
    refrescar_auditoria(forzar=True)
    cola.put(f">>> Auto-farm Patapon 3 DXD v{VERSION} (Edición Final) listo.")
    cola.put("Elige comandos y velocidad de PPSSPP, pulsa ¡EMPEZAR! y toca tú los primeros comandos.")
    cola.put("En modo acelerado fija 'Velocidad alternativa' en PPSSPP (ej. 200%, NO 0% ilimitado).")
    refrescar()
    poll_golpes()
    animar_aros()
    root.update_idletasks()
    ah = min(max(VH, root.winfo_reqheight()), sh - 52)
    aw = min(max(VW, root.winfo_reqwidth()), sw - 16)
    root.geometry(f"{aw}x{ah}+{max(0, (sw - aw) // 2)}+{max(0, (sh - ah) // 2 - 12)}")
    root.mainloop()


_instancia = []


def lanzar_gui():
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
    gui()


if __name__ == "__main__":
    if len(sys.argv) == 1:
        try:
            lanzar_gui()
        except ImportError as e:
            sys.exit(f"No se pudo abrir la ventana ({e}). Usa la consola:  python autofarm_patapon.py --help")
    else:
        cli(sys.argv[1:])
