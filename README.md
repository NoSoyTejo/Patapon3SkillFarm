# Auto-farm Patapon 3 DXD (Windows · PPSSPP) — v5.3

Automatizador de *class skills* para **Patapon 3 DXD** en **PPSSPP (Windows)** mediante un **mando virtual Xbox 360 (`ViGEmBus` / `vgamepad`)**. Mantiene el estado *Fever* estable dentro del margen de **`±12 ms`** incluso con el emulador en segundo plano o en modo acelerado (`1×`–`4×`).

---

## Características clave

- **Auto-farm para Patapon 3 DXD en PPSSPP Windows:** envía secuencias rítmicas configurables de hasta 3 comandos (*Ataque*, *Marcha*, *Defensa*, *Carga*, *Retirada*) tras detectar tus golpes iniciales.
- **Mando virtual Xbox 360 (`ViGEmBus` / `vgamepad`) + modo ventana directa:** inyecta pulsaciones directamente a PPSSPP sin secuestrar tu teclado, desconecta automáticamente el mando virtual al pausar/detener o al abrir otro juego para no interferir con él, y ofrece el modo **Solo ventana PPSSPP** (teclas directas sin mando Xbox) para jugar otra cosa al mismo tiempo.
- **Mantiene el *Fever* en segundo plano:** sigue ejecutando el compás estable incluso con la ventana del emulador en segundo plano o minimizada (con detección automática de `PPSSPPWnd`).
- **Turbo PPSSPP `1×`–`4×`:** escalado rítmico preciso para jugar con velocidad alternativa fija (`100%`–`400%`, evitando `0%` ilimitado).
- **Piloto IA autónomo:** captura visual GDI ligera (`48×27`), aprendizaje persistente en memoria JSON (`autofarm_ia_memoria.json`) y reajuste suave mediante media móvil de 5 muestras.
- **Sincronía WASAPI loopback + PLL/FLL:** auto-calibración automática al iniciar (detecta el BPM real y alinea el compás con el emulador sin botones extra), detector adaptativo de transientes con interpolación sub-hop y cálculo de BPM por ventana deslizante EMA para filtrar ruido WASAPI y responder rápido ante variaciones de latencia en `4×` turbo, manteniendo el margen *Fever* (`±12 ms`).
- **Interfaz Tkinter de 3 columnas High-DPI + modo CLI:** soporte nativo DPI en Windows, perfiles guardables por clase o unidad (*Yarida*, *Taterazay*, *Yumiyacha*, *Pingrek*, *Tondenga*, *Piekron* o personalizados) con auto-detección y cambio automático leyendo memoria y píxeles de PPSSPP, cronómetro de sesión, minimizado a la bandeja del sistema junto al reloj con menú contextual rápido, auditoría de subidas de habilidad (Madwig QoL + audio), notificaciones emergentes nativas en Windows al subir habilidad, aviso automático de nuevas versiones en GitHub Releases al iniciar, gráfica de progreso vs. tiempo y ejecución por consola (`python autofarm_patapon.py --help`).
- **Atajos globales en Windows:** `Ctrl+Alt+S` (iniciar/pausar), `Ctrl+Alt+Q` (detener), `Ctrl+Alt+F` (marcar *Fever* perdido) y `Ctrl+Alt+G` (confirmar *Fever* estable).
- **Instalador profesional:** empaquetado con **PyInstaller** (`--onefile --windowed`), compresión **UPX** e instalador gráfico con **Inno Setup 6**.

---

## Novedades y mejoras v5.3

| Mejora / Fix | Impacto para el usuario |
|---|---|
| **`requirements.txt`** | Entorno e instalación reproducibles sin errores de módulos faltantes (`vgamepad`, `pyaudiowpatch`, `pywin32`, `Pillow`). |
| **Liberación de Mutex (`CloseHandle`)** | Evita la acumulación de *handles* del sistema al abrir y cerrar la aplicación repetidamente. |
| **Restauración de timer (`atexit`)** | Garantiza el cierre de `timeEndPeriod(1)` en Windows incluso ante salidas inesperadas o cierres forzosos. |
| **Temporización sub-milisegundo** | *Busy-wait* híbrido (`< 200 µs`) en lugar de `time.sleep(0)` para mantener el *Fever* estable (`±12 ms`) incluso en turbo `4×`. |
| **Validación en vivo de `sp_ncmd`** | Valida el rango (`1`–`3` comandos iniciales) mientras escribes para evitar fallos por entradas inválidas. |
| **Carga tolerante de configuración** | Sanitiza `e_ref_ms`, `aguante_hist` y claves heredadas para evitar errores con archivos antiguos o dañados. |
| **Debounce al guardar JSON de IA** | Agrupa escrituras a disco (`threading.Timer(5.0)`) con volcado inmediato al detener, reduciendo I/O y mejorando la fluidez. |
| **Codificación UTF-8 limpia** | Textos y acentos en español correctamente codificados en código fuente, consola y UI. |
| **Repositorio enfocado en Windows** | Estructura limpia y dedicada exclusivamente a la aplicación de escritorio, compilación e instalador de Windows. |

---

## Estructura del repositorio

```text
Patapon3SkillFarm/
├── .github/
│   └── workflows/
│       └── build-exe.yml            # CI/CD GitHub Actions (compila AutoFarm_Patapon.exe)
├── .gitignore
├── App_Windows/
│   ├── autofarm_patapon.py          # Aplicación principal (Tkinter High-DPI + modo CLI)
│   ├── AutoFarm_Patapon.pyw         # Lanzador directo en Windows sin ventana de consola
│   ├── Instalador_Patapon.pyw       # Asistente gráfico de instalación y compilación
│   ├── Instalador_Patapon.iss       # Script de Inno Setup 6 para Setup_AutoFarm_Patapon3
│   ├── crear_exe.bat                # Script PyInstaller (--onefile --windowed + UPX)
│   ├── instalar_dependencias.bat    # Instalador rápido de dependencias Python
│   ├── LEEME.txt                    # Guía rápida incluida con el paquete
│   ├── patapon_icon.ico             # Icono multi-resolución para .exe, UI e instalador
│   └── requirements.txt             # Dependencias Python exactas
└── README.md
```

---

## Cómo obtener o compilar `AutoFarm_Patapon.exe`

### Opción 1: Descargar desde GitHub Actions (sin instalar Python)
1. Abre la pestaña **Actions → `Compilar AutoFarm_Patapon.exe (Windows)`**.
2. Descarga el artefacto **`AutoFarm_Patapon_EXE`** generado automáticamente en `windows-latest`.

### Opción 2: Asistente gráfico local (recomendado)
1. Asegúrate de tener **Python 3.10+** (marcando *Add Python to PATH* y *tcl/tk and IDLE*).
2. Haz doble clic en **`App_Windows/Instalador_Patapon.pyw`** para comprobar ViGEmBus, instalar dependencias, compilar el `.exe` y crear accesos directos.

### Opción 3: Compilación manual o ejecución desde Python
```bat
pip install -r App_Windows\requirements.txt
cd App_Windows
crear_exe.bat
```
- Para ejecutar directamente sin consola: abre **`App_Windows/AutoFarm_Patapon.pyw`**.
- Para usar desde terminal: `python App_Windows/autofarm_patapon.py --help`.
- Para generar el instalador clásico de Windows: abre **`App_Windows/Instalador_Patapon.iss`** con **Inno Setup 6**.

---

## Requisitos y configuración en Windows + PPSSPP

1. **Driver ViGEmBus:** instálalo una sola vez en Windows para habilitar el mando virtual Xbox 360.
2. **Controles en PPSSPP:** mapea el mando Xbox (`X` = **Pata**, `B` = **Pon**, `Y` = **Chaka**, `A` = **Don**).
3. **Segundo plano:** en PPSSPP desactiva **Pausar cuando no esté enfocado**.
4. **Modo acelerado (`1×`–`4×`):** define una **Velocidad alternativa fija** en PPSSPP (`200%` para `2×`, `300%` para `3×`, `400%` para `4×`; **nunca `0%` ilimitado**) y selecciona el mismo multiplicador en **Turbo PPSSPP**.
5. **Atajos globales en Windows:**
   - `Ctrl + Alt + S` — Empezar ya / Pausar o Reanudar
   - `Ctrl + Alt + Q` — Detener auto-farm
   - `Ctrl + Alt + F` — Marcar que se perdió el *Fever*
   - `Ctrl + Alt + G` — Confirmar que el *Fever* sigue bien
