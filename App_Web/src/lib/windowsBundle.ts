import { buildZipBlob, type ZipEntryInput } from "../../utils/zipBuilder";

const PYTHON_AUTOFARM_V5_1 = `#!/usr/bin/env python3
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
        elif resto > 0.0006:
            # Cede CPU a PPSSPP sin desperdiciar un núcleo completo antes del sub-ms final
            time.sleep(0)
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
        if self._guardar_fn:
            self._guardar_fn(self.ruta, self.snapshot_json())
        else:
            try:
                with open(self.ruta, "w", encoding="utf-8") as fh:
                    fh.write(self.snapshot_json())
            except OSError:
                pass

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
                            fh.write("hora,t_s,comandos,evento,fase_ms,bpm,velocidad,detalle\\n")
                        fh.write(f"{hora},{t:.1f},{cmds},{evento},{fase:+.1f},{bpm:.3f},{vel:.2f}x,{detalle}\\n")
                elif tipo == "golpes" and payload:
                    ruta = os.path.join(base_dir(), "golpes_autofarm.csv")
                    nuevo = not os.path.exists(ruta)
                    with open(ruta, "a", encoding="utf-8") as fh:
                        if nuevo:
                            fh.write("epoch_s,golpe,imprecision_ms,fase_ms,bpm,velocidad\\n")
                        for t, n, d, fa, b, vel in payload:
                            fh.write(f"{t:.4f},{n},{d},{fa},{b:.3f},{vel:.2f}x\\n")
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
    sp_ncmd = tk.Spinbox(
        fn, from_=1, to=3, width=4, bg=CAMPO, fg=TINTA, font=F_NUM,
        relief="flat", bd=0, justify="center", buttonbackground=TARJETA_CALIDA,
        highlightthickness=1, highlightbackground=BORDE_SUAVE, highlightcolor=DORADO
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
        texto.insert("end", f">>> Diario limpiado (Auto-farm Patapon 3 DXD v{VERSION}).\\n", "ok")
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
            audit_txt.insert("end", "Sin eventos registrados en esta categoría.\\n", "muted")
        else:
            for ev in vis_evs:
                ok = ev["estado"] == "validado"
                tag_st = "ok" if ok else "blk"
                est_lbl = "VALIDADO" if ok else "BLOQUEADO"
                audit_txt.insert(
                    "end",
                    f"{est_lbl} #{ev['cmd']} · {ev['hora']} · {ev['fuente']}\\n",
                    tag_st,
                )
                audit_txt.insert(
                    "end",
                    f"  Conf {ev['confianza_pct']}% (≥{ev['umbral_pct']}%) · "
                    f"ΔProg +{ev['delta_prog_pct']:.1f}% · Ventana {ev['cmds_ventana']}/{ev['min_cmds']}\\n",
                    "meta",
                )
                audit_txt.insert("end", f"  {ev['detalle']}\\n", "muted")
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
            var_sonido.set(bool(c.get("sonido", c.get("soundEnabled", False))) if c.get("sonido_opt_v2") else False)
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
            if c.get("e_ref_ms") is not None:
                f.e_ref = float(c["e_ref_ms"]) / 1000.0
            f.aguante_hist = [float(x) for x in c.get("aguante", [])][-5:]
        except Exception as e:
            cola.put(f"No se pudo leer la configuración guardada: {e}")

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
                    texto.insert("end", m + "\\n", etiqueta_log(m))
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
            _instancia.append(k.CreateMutexW(None, False, "Local\\\\AutoFarmPatapon3DXD_instancia"))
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
`;

const LAUNCHER_PYW = `# -*- coding: utf-8 -*-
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
                             "No se pudo abrir el programa.\\n\\n" + detalle[-1500:] +
                             "\\n(El detalle también está en error_autofarm.txt)")
    except Exception:
        pass
`;

const BUILD_EXE_BAT = `@echo off
chcp 65001 >nul
echo ========================================================
echo   COMPILAR AutoFarm_Patapon.exe (Windows + PPSSPP)
echo ========================================================
python -m pip install --upgrade pip
python -m pip install --upgrade keyboard vgamepad pyaudiowpatch pywin32 pyinstaller
echo.
set "VG_DIR="
set "VG_X64="
set "VG_X86="
for /f "delims=" %%I in ('python -c "import os, vgamepad; print(os.path.dirname(vgamepad.__file__))"') do set "VG_DIR=%%I"
if exist "%VG_DIR%\\win\\vigem\\client\\x64\\ViGEmClient.dll" set VG_X64=--add-binary "%VG_DIR%\\win\\vigem\\client\\x64\\ViGEmClient.dll;vgamepad\\win\\vigem\\client\\x64"
if exist "%VG_DIR%\\win\\vigem\\client\\x86\\ViGEmClient.dll" set VG_X86=--add-binary "%VG_DIR%\\win\\vigem\\client\\x86\\ViGEmClient.dll;vgamepad\\win\\vigem\\client\\x86"
set "ICON_ARGS="
if exist "patapon_icon.ico" set ICON_ARGS=--icon patapon_icon.ico --add-data "patapon_icon.ico;."
set "UPX_DIR="
set "UPX_ARGS="
for /f "delims=" %%U in ('where upx 2^>nul') do if not defined UPX_DIR set "UPX_DIR=%%~dpU"
if not defined UPX_DIR if exist "%~dp0upx\\upx.exe" set "UPX_DIR=%~dp0upx"
if not defined UPX_DIR if exist "%ProgramFiles%\\upx\\upx.exe" set "UPX_DIR=%ProgramFiles%\\upx"
if not defined UPX_DIR if exist "C:\\upx\\upx.exe" set "UPX_DIR=C:\\upx"
if defined UPX_DIR (
    if "%UPX_DIR:~-1%"=="\\" set "UPX_DIR=%UPX_DIR:~0,-1%"
    echo UPX detectado en "%UPX_DIR%": se activara compresion adicional del .exe.
    set UPX_ARGS=--upx-dir "%UPX_DIR%"
) else (
    echo UPX no detectado ^(opcional: instala UPX en PATH o en .\\upx\\ para reducir mas el tamano^).
)
echo Limpiando compilaciones anteriores...
if exist "build" rmdir /s /q "build"
if exist "AutoFarm_Patapon.spec" del /f /q "AutoFarm_Patapon.spec"
echo Generando AutoFarm_Patapon.exe ligero (incluyendo icono Patapon, DLLs de vgamepad, pywin32 y audio)...
python -m PyInstaller --noconfirm --clean --onefile --windowed --optimize 2 %ICON_ARGS% %UPX_ARGS% --collect-all vgamepad --collect-binaries vgamepad --collect-all pywin32 --collect-all pyaudiowpatch --hidden-import keyboard --exclude-module matplotlib --exclude-module numpy --exclude-module pandas --exclude-module scipy --exclude-module PIL --exclude-module PyQt5 --exclude-module PySide6 --exclude-module IPython --exclude-module pytest %VG_X64% %VG_X86% --name AutoFarm_Patapon autofarm_patapon.py
echo.
if exist "dist\\AutoFarm_Patapon.exe" (
    copy /Y "dist\\AutoFarm_Patapon.exe" ".\\AutoFarm_Patapon.exe" >nul
    echo LISTO: Se creo AutoFarm_Patapon.exe en esta carpeta.
    echo Incluye: Piloto IA autonomo, vision GDI y ViGEmClient.dll.
    echo Recuerda tener instalado el driver ViGEmBus para el mando virtual.
) else (
    echo ERROR: Revisa los mensajes anteriores para ver que fallo.
)
pause
`;

const INSTALL_DEPS_BAT = `@echo off
chcp 65001 >nul
echo ========================================================
echo   INSTALAR DEPENDENCIAS - Auto-farm Patapon 3 DXD v5.3
echo ========================================================
python -m pip install --upgrade pip
python -m pip install --upgrade keyboard vgamepad pyaudiowpatch
echo.
echo Listo. Ya puedes abrir AutoFarm_Patapon.pyw (o usar crear_exe.bat para generar el .exe).
echo Recuerda instalar tambien el driver ViGEmBus para el mando virtual Xbox.
pause
`;

const INSTALADOR_PYW = `# -*- coding: utf-8 -*-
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
        os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\\Program Files (x86)"), "Inno Setup 6", "ISCC.exe"),
        os.path.join(os.environ.get("ProgramFiles", r"C:\\Program Files"), "Inno Setup 6", "ISCC.exe"),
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
    sys_drv = os.path.join(os.environ.get("SystemRoot", r"C:\\Windows"), "System32", "drivers", "ViGEmBus.sys")
    return os.path.isfile(sys_drv)


def detectar_upx(origen=""):
    """Busca UPX opcional en PATH o carpetas comunes para comprimir aún más el .exe."""
    where_upx = shutil.which("upx")
    candidatas = [
        os.path.dirname(where_upx) if where_upx else "",
        os.path.join(origen, "upx") if origen else "",
        os.path.join(os.environ.get("ProgramFiles", r"C:\\Program Files"), "upx"),
        r"C:\\upx",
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
            cmd.extend(["--add-binary", f"{x64};vgamepad\\\\win\\\\vigem\\\\client\\\\x64"])
        if os.path.isfile(x86):
            cmd.extend(["--add-binary", f"{x86};vgamepad\\\\win\\\\vigem\\\\client\\\\x86"])
    cmd.extend(["--name", nombre_exe, script_py])
    return cmd


def _crear_acceso_directo_windows(destino_lnk, target_exe, work_dir, descripcion):
    """Crea un acceso directo .lnk silencioso usando PowerShell COM WScript.Shell."""
    if sys.platform != "win32":
        return False
    ps = (
        f'$s=(New-Object -COM WScript.Shell).CreateShortcut("{destino_lnk}");'
        f'$s.TargetPath="{target_exe}";'
        f'$s.WorkingDirectory="{work_dir}";'
        f'$s.Description="{descripcion}";'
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
            txt_log.insert("end", linea.rstrip() + "\\n")
            txt_log.see("end")
            txt_log.config(state="disabled")
        root.after(0, _poner)

    def progreso_ui(pct, msg):
        def _act():
            barra["value"] = pct
            lbl_estado.config(text=msg)
        root.after(0, _act)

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
                for fname in ("autofarm_patapon.py", "AutoFarm_Patapon.pyw", ICONO_NOMBRE, "LEEME.txt"):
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
                progreso_ui(82, f"Generando Setup_AutoFarm_Patapon3_v{APP_VERSION}.exe con Inno Setup...")
                with tempfile.TemporaryDirectory() as tmp_inno:
                    shutil.copy2(exe_final, os.path.join(tmp_inno, EXE_NOMBRE))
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
            if var_atajos.get() and sys.platform == "win32":
                progreso_ui(92, "Creando accesos directos...")
                desk = os.path.join(os.environ.get("USERPROFILE", ""), "Desktop")
                start_menu = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs")
                for folder in (desk, start_menu):
                    if folder and os.path.isdir(folder):
                        lnk = os.path.join(folder, f"{APP_NOMBRE}.lnk")
                        ok_lnk = _crear_acceso_directo_windows(lnk, target_launch, dest, f"{APP_NOMBRE} v{APP_VERSION}")
                        if ok_lnk:
                            log_ui(f">>> Acceso directo creado: {lnk}")

            exe_generado[0] = target_launch
            progreso_ui(100, "¡Instalación completada con éxito!")
            root.after(0, lambda: btn_abrir.config(state="normal"))
        except Exception as exc:
            progreso_ui(0, f"Error: {exc}")
            log_ui(f"ERROR: {exc}")
            root.after(0, lambda: messagebox.showerror(APP_NOMBRE, str(exc)))
        finally:
            instalando[0] = False
            root.after(0, lambda: btn_instalar.config(state="normal"))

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
            msg = (f"No se pudo abrir el asistente visual ({exc}).\\n"
                   "Asegúrate de tener marcada la opción 'tcl/tk and IDLE' al instalar Python en Windows.")
            if sys.platform == "win32":
                import ctypes
                ctypes.windll.user32.MessageBoxW(0, msg, APP_NOMBRE, 0x10)
            sys.exit(msg)
`;

const INNO_SETUP_ISS = `; Script de Inno Setup 6 para generar el instalador clásico Windows:
;   Setup_AutoFarm_Patapon3_v5.3.exe
; Requisitos: Haber compilado AutoFarm_Patapon.exe (con Instalador_Patapon.pyw o crear_exe.bat)
; y tener instalado Inno Setup 6 (https://jrsoftware.org/isdl.php).

#define MyAppName "Auto-farm Patapon 3 DXD"
#define MyAppVersion "5.3"
#define MyAppExeName "AutoFarm_Patapon.exe"

[Setup]
AppId={{8D4F62C1-4B8E-4A9E-9F5A-7A1E6B2C3D52}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Patapon 3 DXD Auto-Farm
DefaultDirName={localappdata}\\AutoFarmPatapon3
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=Setup_AutoFarm_Patapon3_v5.3
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
SetupIconFile=patapon_icon.ico
UninstallDisplayIcon={app}\\{#MyAppExeName}

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\\{#MyAppName}"; Filename: "{app}\\{#MyAppExeName}"
Name: "{group}\\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\\{#MyAppName}"; Filename: "{app}\\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
`;

const README_EXE = `AUTO-FARM PATAPON 3 DXD v5.3 (EDICIÓN FINAL) - WINDOWS (.EXE / .PYW) + PPSSPP
==============================================================================

1. REQUISITO PREVIO (una sola vez):
   - Instala Python 3.10+ (marca "Add Python to PATH") si vas a usar .pyw o compilar el .exe.
   - Instala el driver ViGEmBus (mando virtual Xbox 360 para PPSSPP en segundo plano).

2. INSTALADOR VISUAL (RECOMENDADO) O .EXE / .PYW:
   - Opción visual (sin consola .bat): haz doble clic en "Instalador_Patapon.pyw". Abre un asistente gráfico que revisa ViGEmBus, instala dependencias con barra de progreso, compila "AutoFarm_Patapon.exe" con ViGEmClient.dll (--collect-all vgamepad) y crea accesos directos en Escritorio/Menú Inicio.
   - Instalador clásico de Windows (Setup.exe): si tienes Inno Setup 6, compila "Instalador_Patapon.iss" (o márcalo dentro de Instalador_Patapon.pyw) para generar "Setup_AutoFarm_Patapon3_v5.3.exe" con desinstalador.
   - Ejecución rápida o alternativa .bat: abre "AutoFarm_Patapon.pyw" tras instalar dependencias, o usa "crear_exe.bat" (detecta UPX automáticamente si está instalado).

3. VINCULACIÓN CON PPSSPP:
   - Abre PPSSPP Gold dentro de una misión.
   - El panel "AFINADOR DE RITMO Y PPSSPP" muestra si PPSSPP está conectado o minimizado, y tiene botón "Traer PPSSPP".
   - En PPSSPP: Configuración > Controles > Mapeo de botones (Xbox: X=Pata, B=Pon, Y=Chaka, A=Don).
   - Desactiva "Pausar cuando no esté enfocado" en PPSSPP.

4. EVITAR PERDER EL FEVER (COMANDO ~30) Y PILOTO IA AUTÓNOMO:
   - Mantén activa la casilla "Piloto IA autónomo (visión de movimientos + aprendizaje)" junto con "Sincronizar con el audio del juego (WASAPI)" y las notificaciones sonoras de Fever.
   - La IA observa los movimientos y el pulso visual de PPSSPP (GDI 48x27 en segundo plano), refuerza automáticamente cada racha estable en "autofarm_ia_memoria.json" (por velocidad 1x..4x) y aplica un reajuste suave basado en la media móvil de las últimas 5 muestras de deriva para no romper el Fever.
   - Detección de habilidad (Patapon 3 DXD + Madwig QoL): combina audio y la notificación en pantalla de subida o dominio al 100% de Habilidad de Clase, pausando o cambiando al siguiente comando según lo que elijas.
   - Si usas Modo Acelerado en PPSSPP (Configuración > Velocidad alternativa): NO pongas "0% (ilimitado)", pon un porcentaje FIJO (ej. 200% = 2x, 300% = 3x) y elige la misma velocidad (1x..4x) en el programa.
   - Atajos globales: Ctrl+Alt+S (empezar ya / pausa) · Ctrl+Alt+Q (detener) · Ctrl+Alt+F (perdí el Fever) · Ctrl+Alt+G (Fever bien).
`;

const PATAPON_ICON_ICO_BASE64 = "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AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAKChoDBhFcAggOgAMHEZYFCBGoBAgSuwQJEMsFCRDaBQkQ2QQJEMsECBC6BQgRqQMHEZUCCA6AAwYRXAAKChkAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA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WSD/5q0y/+atMv/mrTL/5q0y/+atMv+FZiP/BgoS/wwdOv8dWLT/HFez/x1YtP8cV7P/HVi0/xxXs/8dWLT/HFez/x1YtP8cV7P/HVi0/xxXs/8dWLT/HFez/x1YtP8cV7P/HVi0/xxXs/8dWLT/HFez/x1YtP8cV7P/HVi0/xxXs/8dWLT/HFez/x1YtP8cWbT/H165/x5fuf8OKlD/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/SWd1/6jp//+o6f//qOn//6jp//+o6f//qOn//5PM4f8GChL/BgoS/wYKEv8GChL/k8zh/5vk/v9r0/v/Zs34/0Wj4/8+mt7/PJbc/ziR2f83jtj/MojU/zGF0/8tf8//LHzO/yh3yf8odMj/JG/E/yRsw/8hZ7//IWS+/xxYtP8dWLT/HFez/wweO/8GChL/Aluc/wCV//8Alf//AJX//wCV//8Alf//AkqA/wYKEv8EBxCPAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAFCg/WBgoS/9CdLv/mrTL/5q0y/+atMv/mrTL/5q0y/0E0Gv8GChL/FDl2/xxWsf8cVrL/HFay/xxWsv8cVrL/HFay/xxWsv8cVrL/HFax/xxWsv8cVrL/HFay/xxWsv8cVrL/HFay/xxWsv8cVrH/HFay/xxWsv8cVrL/HFay/xxWsv8cVrL/HFay/xxWsf8cVrL/HFez/x1atv8eXbj/EjVm/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/V3mI/6jp//+o6f//qOn//6jp//+o6f//k8zh/wYKEv8GChL/BgoS/wYKEv+TzOH/qOn//5Ti/v9r0/v/Y8r2/0Sh4v8/mt7/PJbc/ziR2f82jNb/M4fU/zCD0f8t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9P//1PT//9T0///U9P//1PT//9T0///U9P//1PT//9T0///U9P//1PT//9T0///U9P//1PT//9T0///U9P//1PT//9T0///U9P//1PT//9T0///U9P//1PT//7DL1v8IDBT/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/2CHlv+TzOH/BgoS/wYKEv8GChL/BgoS/5PM4f+o6f//qOn//6jp//+o6f//qOn//6jp//+o6f//oOb//2vT+/9lzPb/Vrbo/1Gt4/9Ko9z/RZrX/z+Q0f87icz/NX/F/zF4wf8sb7r/Kmm1/yVgr/8jW6v/GT+U/wgPIf8GChL/AJP8/wCV//8Alf//AJX//wCV//8Alf//BQwV/wUIEfYAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAECRHlBgoS/9ukMP/mrTL/5q0y/+atMv/mrTL/5q0y/x8bFf8GChP/FC9//xUyiP8VMof/FTKH/xUyh/8VMoj/FTKH/xUyh/8VMof/FTKI/xUyh/8VMof/FTKH/xUyiP8VMof/FTKH/xUyh/8VMoj/FTKH/xUyh/8VMof/FTKI/xUziP8WOY3/GD6S/xpEmP8XP4b/BQoT/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8GChL/QExU/9T0///U9P//1PT//9T0///U9P//1PT//9T0///U9P//1PT//9T0///U9P//1PT//9T0///U9P//1PT//9T0///U9P//1PT//9T0///U9P//1PT//9T0///U9P//1PT//9T0///U9P//QExU/wYKEv8GChL/BgoS/wYKEv8GChL/BgoS/wYKEv8KEBj/jcPY/5PM4f8GChL/BgoS/wYKEv8GChL/k8zh/6jp//+o6f//qOn//6jp//+o6f//qOn//6jp//+N3/3/a9P7/2HF8v9Wtej/T6vh/0mi3P9DmNX/P5DQ/zmHyv81f8T/MHa+/yxvuv8oZ7P/JWCu/yFZqP8XOYj/BgoT/wUbMP8Alf//AJX//wCV//8Alf//AJX//wCK7f8GChL/BQkR4QAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAQJEccGChL/lXEm/+atMv/mrTL/5q0y/+atMv/mrTL/Szwb/wYKEv8QJWL/FTGF/xUxhv8UMYX/FTGG/xUxhf8VMYb/FDGF/xUxhv8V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AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD///////////////////////////////////////////////////8AAP/////////////////AAAAD///////////////8AAAAAD//////////////4AAAAAAH/////////////wAAAAAAAP////////////wAAAAAAAA////////////wAAAAAAAAD///////////wAAAAAAAAAP//////////wAAAAAAAAAA//////////4AAAAAAAAAAH/////////4AAAAAAAAAAAf////////8AAAAAAAAAAAD////////8AAAAAAAAAAAAP///////+AAAAAAAAAAAAB////////AAAAAAAAAAAAAP///////gAAAAAAAAAAAAB///////wAAAAAAAAAAAAAP//////4AAAAAAAAAAAAAB//////8AAAAAAAAAAAAAAP/////+AAAAAAAAAAAAAAB//////AAAAAAAAAAAAAAAP/////gAAAAAAAAAAAAAAB/////wAAAAAAAAAAAAAAAP////4AAAAAAAAAAAAAAAB////8AAAAAAAAAAAAAAAAP////AAAAAAAAAAAAAAAAD////gAAAAAAAAAAAAAAAAf///wAAAAAAAAAAAAAAAAD///4AAAAAAAAAAAAAAAAA///+AAAAAAAAAAAAAAAAAH///AAAAAAAAAAAAAAAAAA///wAAAAAAAAAAAAAAAAAP//4AAAAAAAAAAAAAAAAAB//+AAAAAAAAAAAAAAAAAAf//AAAAAAAAAAAAAAAAAAD//wAAAAAAAAAAAAAAAAAA//4AAAAAAAAAAAAAAAAAAH/+AAAAAAAAAAAAAAAAAAB//AAAAAAAAAAAAAAAAAAAP/wAAAAAAAAAAAAAAAAAAD/8AAAAAAAAAAAAAAAAAAA/+AAAAAAAAAAAAAAAAAAAH/gAAAAAAAAAAAAAAAAAAB/wAAAAAAAAAAAAAAAAAAAP8AAAAAAAAAAAAAAAAAAAD/AAAAAAAAAAAAAAAAAAAA/wAAAAAAAAAAAAAAAAAAAP4AAAAAAAAAAAAAAAAAAAD+AAAAAAAAAAAAAAAAAAAAfgAAAAAAAAAAAAAAAAAAAH4AAAAAAAAAAAAAAAAAAAB+AAAAAAAAAAAAAAAAAAAAfgAAAAAAAAAAAAAAAAAAAHwAAAAAAAAAAAAAAAAAAAA8AAAAAAAAAAAAAAAAAAAAPAAAAAAAAAAAAAAAAAAAADwAAAAAAAAAAAAAAAAAAAA8AAAAAAAAAAAAAAAAAAAAPAAAAAAAAAAAAAAAAAAAADwAAAAAAAAAAAAAAAAAAAA8AAAAAAAAAAAAAAAAAAAAPAAAAAAAAAAAAAAAAAAAADwAAAAAAAAAAAAAAAAAAAA8AAAAAAAAAAAAAAAAAAAAPAAAAAAAAAAAAAAAAAAAADwAAAAAAAAAAAAAAAAAAAA8AAAAAAAAAAAAAAAAAAAAPAAAAAAAAAAAAAAAAAAAADwAAAAAAAAAAAAAAAAAAAA8AAAAAAAAAAAAAAAAAAAAPAAAAAAAAAAAAAAAAAAAAD4AAAAAAAAAAAAAAAAAAAB+AAAAAAAAAAAAAAAAAAAAfgAAAAAAAAAAAAAAAAAAAH4AAAAAAAAAAAAAAAAAAAB+AAAAAAAAAAAAAAAAAAAAfgAAAAAAAAAAAAAAAAAAAP8AAAAAAAAAAAAAAAAAAAD/AAAAAAAAAAAAAAAAAAAA/wAAAAAAAAAAAAAAAAAAAP8AAAAAAAAAAAAAAAAAAAH/gAAAAAAAAAAAAAAAAAAB/4AAAAAAAAAAAAAAAAAAAf/AAAAAAAAAAAAAAAAAAAP/wAAAAAAAAAAAAAAAAAAD/8AAAAAAAAAAAAAAAAAAA//gAAAAAAAAAAAAAAAAAAf/4AAAAAAAAAAAAAAAAAAH//AAAAAAAAAAAAAAAAAAD//wAAAAAAAAAAAAAAAAAA//+AAAAAAAAAAAAAAAAAAf//gAAAAAAAAAAAAAAAAAH//8AAAAAAAAAAAAAAAAAD///AAAAAAAAAAAAAAAAAA///4AAAAAAAAAAAAAAAAAf///AAAAAAAAAAAAAAAAAP///wAAAAAAAAAAAAAAAAD///+AAAAAAAAAAAAAAAAB////wAAAAAAAAAAAAAAAA////8AAAAAAAAAAAAAAAAP////gAAAAAAAAAAAAAAAH////8AAAAAAAAAAAAAAAD/////gAAAAAAAAAAAAAAB/////8AAAAAAAAAAAAAAA//////gAAAAAAAAAAAAAAf/////8AAAAAAAAAAAAAAP//////gAAAAAAAAAAAAAH//////8AAAAAAAAAAAAAD///////gAAAAAAAAAAAAB///////8AAAAAAAAAAAAA////////gAAAAAAAAAAAAf///////8AAAAAAAAAAAAP////////gAAAAAAAAAAAH////////+AAAAAAAAAAAH/////////wAAAAAAAAAAD//////////AAAAAAAAAAD//////////8AAAAAAAAAD///////////gAAAAAAAAD///////////+AAAAAAAAB////////////8AAAAAAAD/////////////wAAAAAAD//////////////gAAAAAH///////////////gAAAAf////////////////4AAH///////////////////////////////////////////////////ygAAABAAAAAgAAAAAEAIAAAAAAAAEIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAKCjMECBB9BQgQnQQIEbYFCRLLBQkR3QUKEesFChHrBQkR3QUJEssECBG2BQgQnQQIEH0ABQoyAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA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AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAACQ42BAgQgAUIEJ8EChG3BQkRzAUJEd0FChHrBQoR6wUJEd0FCRHMBAgRtwUIEJ4ECBCAAAoONQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA//////////////+AAf///////AAAP//////gAAAH/////4AAAAH////+AAAAAH////wAAAAAP///+AAAAAAf///gAAAAAAf//8AAAAAAA///gAAAAAAB//8AAAAAAAD//wAAAAAAAP/+AAAAAAAAf/wAAAAAAAA/+AAAAAAAAB/4AAAAAAAAH/AAAAAAAAAP8AAAAAAAAA/gAAAAAAAAB+AAAAAAAAAH4AAAAAAAAAfAAAAAAAAAA8AAAAAAAAADwAAAAAAAAAOAAAAAAAAAAYAAAAAAAAABgAAAAAAAAAGAAAAAAAAAAYAAAAAAAAABgAAAAAAAAAGAAAAAAAAAAYAAAAAAAAABgAAAAAAAAAGAAAAAAAAAAYAAAAAAAAABgAAAAAAAAAGAAAAAAAAAAYAAAAAAAAABwAAAAAAAAAPAAAAAAAAAA8AAAAAAAAAD4AAAAAAAAAfgAAAAAAAAB+AAAAAAAAAH8AAAAAAAAA/wAAAAAAAAD/gAAAAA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";

function base64ToBytes(b64: string): Uint8Array {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    bytes[i] = bin.charCodeAt(i);
  }
  return bytes;
}

export const PATAPON_ICON_ICO_BYTES = base64ToBytes(PATAPON_ICON_ICO_BASE64);

export const WINDOWS_BUNDLE_ENTRIES = [
  { name: "Instalador_Patapon.pyw", content: INSTALADOR_PYW },
  { name: "Instalador_Patapon.iss", content: INNO_SETUP_ISS },
  { name: "autofarm_patapon.py", content: PYTHON_AUTOFARM_V5_1 },
  { name: "AutoFarm_Patapon.pyw", content: LAUNCHER_PYW },
  { name: "crear_exe.bat", content: BUILD_EXE_BAT },
  { name: "instalar_dependencias.bat", content: INSTALL_DEPS_BAT },
  { name: "LEEME.txt", content: README_EXE },
] as const;

function triggerDownload(filename: string, blob: Blob): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export function downloadSingleFile(filename: string, content: string): void {
  triggerDownload(filename, new Blob([content], { type: "text/plain;charset=utf-8" }));
}

export function downloadWindowsExeBundle(configJson?: string): void {
  const entries: ZipEntryInput[] = [
    ...WINDOWS_BUNDLE_ENTRIES,
    { name: "patapon_icon.ico", content: PATAPON_ICON_ICO_BYTES },
  ];
  if (configJson) {
    entries.push({ name: "autofarm_config.json", content: configJson });
  }
  const blob = buildZipBlob(entries);
  triggerDownload("Patapon3_AutoFarm_Windows_EXE.zip", blob);
}
