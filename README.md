# Auto-farm Patapon 3 DXD (Windows · PPSSPP) — v5.3

Automatizador de *class skills* para **Patapon 3 DXD** en **PPSSPP (Windows)** mediante un **mando virtual Xbox 360 (`ViGEmBus` / `vgamepad`)** o **teclas directas a la ventana de PPSSPP** (`Solo ventana PPSSPP`). Mantiene el estado *Fever* estable dentro del margen de **`±12 ms`** incluso con el emulador en segundo plano o en modo acelerado (`1×`–`4×`).

---

## Instalación

1. Descarga **`Setup_AutoFarm_Patapon3_v5.3.exe`** (instalador) o **`AutoFarm_Patapon.exe`** (portable) desde la [última release](../../releases/latest).
2. Ejecútalo en Windows y sigue el asistente (si usas mando virtual Xbox, instala [ViGEmBus](https://github.com/nefarius/ViGEmBus/releases/latest) una sola vez; en modo **Solo ventana PPSSPP** no hace falta driver).
3. Abre **PPSSPP** en Patapon 3 DXD, lanza **Auto-farm Patapon 3 DXD** y pulsa **¡EMPEZAR!**.

> **Si clonaste o descargaste el repositorio completo:** haz doble clic en **`instalar.bat`** (o ejecuta `powershell -ExecutionPolicy Bypass -File instalar.ps1`) para instalar Python/dependencias, verificar ViGEmBus, crear accesos directos y activar las actualizaciones automáticas en un solo paso.

---

## Características clave

- **Auto-farm para Patapon 3 DXD en PPSSPP Windows:** envía secuencias rítmicas configurables de hasta 3 comandos (*Ataque*, *Marcha*, *Defensa*, *Carga*, *Retirada*) tras detectar tus golpes iniciales.
- **Mando virtual Xbox 360 (`ViGEmBus` / `vgamepad`) + modo ventana directa:** inyecta pulsaciones directamente a PPSSPP sin secuestrar tu teclado, desconecta automáticamente el mando virtual al pausar/detener o al abrir otro juego para no interferir con él, y ofrece el modo **Solo ventana PPSSPP** (teclas directas sin mando Xbox) para jugar otra cosa al mismo tiempo.
- **Mantiene el *Fever* en segundo plano:** sigue ejecutando el compás estable incluso con la ventana del emulador en segundo plano o minimizada (con detección automática de `PPSSPPWnd`).
- **Turbo PPSSPP `1×`–`4×`:** escalado rítmico preciso para jugar con velocidad alternativa fija (`100%`–`400%`, evitando `0%` ilimitado).
- **Piloto IA autónomo y re-sincronización dinámica:** captura visual GDI ligera (`48×27`), aprendizaje persistente en memoria JSON (`autofarm_ia_memoria.json`), umbral dinámico de precisión (si cae por debajo del 50%, fuerza re-sincronización de tempo hacia `Perfect`) y contador de golpes `Perfect` seguidos.
- **Sincronía WASAPI loopback + PLL/FLL:** auto-calibración automática al iniciar (detecta el BPM real y alinea el compás con el emulador sin botones extra), detector adaptativo de transientes con interpolación sub-hop y cálculo de BPM por ventana deslizante EMA para mantener el margen *Fever* (`±12 ms`).
- **Interfaz Tkinter de 3 columnas High-DPI + modo CLI:** soporte nativo DPI en Windows, perfiles guardables por clase o unidad (*Yarida*, *Taterazay*, *Yumiyacha*, *Pingrek*, *Tondenga*, *Piekron* o personalizados) con auto-detección leyendo memoria y píxeles de PPSSPP, cronómetro de sesión, minimizado a la bandeja del sistema con menú contextual, auditoría de subidas de habilidad, notificaciones nativas en Windows, **actualización automática desde GitHub Releases (avisa, descarga e instala la nueva versión al instante o al terminar el farmeo)**, gráfica de progreso vs. tiempo y ejecución por consola (`python autofarm_patapon.py --help`).
- **Atajos globales en Windows:** `Ctrl+Alt+S` (iniciar/pausar), `Ctrl+Alt+Q` (detener), `Ctrl+Alt+F` (marcar *Fever* perdido) y `Ctrl+Alt+G` (confirmar *Fever* estable).
- **Instalador automatizado y Releases:** `instalar.bat` / `instalar.ps1` automatizan el despliegue completo en Windows y cada publicación en **GitHub Releases** genera el ejecutable **PyInstaller** (`--onefile --windowed`) y el instalador gráfico **Inno Setup 6**.

---

## Estructura del repositorio

```text
Patapon3SkillFarm/
├── .github/
│   └── workflows/
│       └── build-exe.yml            # CI/CD GitHub Actions (compila .exe + Setup y publica Release)
├── .gitignore
├── CHANGELOG.md                     # Notas What's New publicadas en cada Release
├── instalar.bat                     # Lanzador en un clic del instalador automatizado
├── instalar.ps1                     # Script PowerShell de despliegue, compilación y accesos directos
├── README.md
└── App_Windows/
    ├── autofarm_patapon.py          # Aplicación principal (Tkinter High-DPI + modo CLI)
    ├── AutoFarm_Patapon.pyw         # Lanzador directo en Windows sin ventana de consola
    ├── Instalador_Patapon.pyw       # Asistente gráfico local de instalación y compilación
    ├── Instalador_Patapon.iss       # Script de Inno Setup 6 para Setup_AutoFarm_Patapon3
    ├── crear_exe.bat                # Script PyInstaller (--onefile --windowed + UPX)
    ├── instalar_dependencias.bat    # Instalador rápido de dependencias Python
    ├── LEEME.txt                    # Guía rápida incluida con el paquete
    ├── patapon_icon.ico             # Icono multi-resolución para .exe, UI e instalador
    └── requirements.txt             # Dependencias Python exactas
```

---

## Instalación o compilación desde el repositorio (opcional)

Si prefieres desplegar o compilar localmente en lugar de usar la descarga directa de [Releases](../../releases/latest):

### Script automatizado (recomendado desde repo)
- Haz doble clic en **`instalar.bat`** (instalación guiada paso a paso).
- Despliegue silencioso o compilación automática en `%LOCALAPPDATA%\AutoFarmPatapon3`:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\instalar.ps1 -BuildExe -Silent
```

### Asistente gráfico local
1. Instala **Python 3.10+** (marcando *Add Python to PATH* y *tcl/tk and IDLE*).
2. Haz doble clic en **`App_Windows/Instalador_Patapon.pyw`** para comprobar ViGEmBus, instalar dependencias, compilar el `.exe` y crear accesos directos.

### Línea de comandos manual
```bat
pip install -r App_Windows\requirements.txt
cd App_Windows
crear_exe.bat
```
- Para ejecutar directamente sin consola: abre **`App_Windows/AutoFarm_Patapon.pyw`** (interfaz clásica).
- **Interfaz moderna:** abre **`App_Windows/launch_modern.pyw`** para la interfaz profesional con diseño refinado, tarjetas modernas y componentes visuales mejorados.
- Para usar desde terminal: `python App_Windows/autofarm_patapon.py --help`.
- Para generar el instalador clásico manualmente: abre **`App_Windows/Instalador_Patapon.iss`** con **Inno Setup 6**.

---

## Requisitos y configuración en Windows + PPSSPP

1. **Driver ViGEmBus (solo modo Xbox):** instálalo una sola vez desde [ViGEmBus Releases](https://github.com/nefarius/ViGEmBus/releases/latest) para habilitar el mando virtual Xbox 360, o cambia a **Solo ventana PPSSPP** para usarlo sin driver.
2. **Controles en PPSSPP:**
   - **Modo Xbox:** `X` = **Pata**, `B` = **Pon**, `Y` = **Chaka**, `A` = **Don**.
   - **Modo ventana:** `A` = **Pata**, `X` = **Pon**, `S` = **Chaka**, `Z` = **Don**.
3. **Segundo plano:** en PPSSPP desactiva **Pausar cuando no esté enfocado**.
4. **Modo acelerado (`1×`–`4×`):** define una **Velocidad alternativa fija** en PPSSPP (`200%` para `2×`, `300%` para `3×`, `400%` para `4×`; **nunca `0%` ilimitado**) y selecciona el mismo multiplicador en **Turbo PPSSPP**.
5. **Atajos globales en Windows:**
   - `Ctrl + Alt + S` — Empezar ya / Pausar o Reanudar
   - `Ctrl + Alt + Q` — Detener auto-farm
   - `Ctrl + Alt + F` — Marcar que se perdió el *Fever*
   - `Ctrl + Alt + G` — Confirmar que el *Fever* sigue bien

---

## Desarrollo y pruebas

### Ejecutar desde el código fuente

```bash
# Instalar dependencias
pip install -r App_Windows/requirements.txt

# Ejecutar en modo consola
python App_Windows/autofarm_patapon.py --help

# Ejecutar interfaz gráfica
python App_Windows/AutoFarm_Patapon.pyw
```

### Ejecutar tests unitarios

```bash
pip install pytest
python -m pytest tests/ -v
```

### Variables de entorno

| Variable | Descripción | Valor por defecto |
|----------|-------------|-------------------|
| `AUTOFARM_GITHUB_REPO` | Repositorio de GitHub para auto-actualización (`owner/repo`) | `NoSoyTejo/Patapon3SkillFarm` |

### Estructura del código fuente

```
App_Windows/
├── autofarm_patapon.py   # Punto de entrada principal (GUI + CLI)
├── constants.py          # Constantes globales (versión, repo, comandos)
├── windows_api.py        # Estructuras y bindings de ctypes para Windows
├── updates.py            # Lógica de auto-actualización desde GitHub Releases
├── AutoFarm_Patapon.pyw  # Lanzador GUI sin consola
├── Instalador_Patapon.pyw # Asistente gráfico de instalación
├── Instalador_Patapon.iss # Script Inno Setup 6
├── crear_exe.bat         # Compilación con PyInstaller
├── instalar_dependencias.bat # Instalación rápida de dependencias
├── requirements.txt      # Dependencias Python
├── patapon_icon.ico      # Icono de la aplicación
└── LEEME.txt             # Guía rápida
```

---

## Solución de problemas

| Problema | Solución |
|----------|----------|
| `Python no se reconoce como comando` | Instala Python 3.10+ marcando **"Add Python to PATH"** durante la instalación. |
| `Falta el módulo tkinter` | Reinstala Python marcando la opción **"tcl/tk and IDLE"**. |
| `ViGEmBus no detectado` | Instala el driver desde [ViGEmBus Releases](https://github.com/nefarius/ViGEmBus/releases/latest) o usa el modo **Solo ventana PPSSPP**. |
| `PPSSPP no se detecta` | Abre PPSSPP antes de iniciar el programa y desactiva **"Pausar cuando no esté enfocado"** en la configuración del emulador. |
| `Teclas atascadas` | Pulsa `Ctrl + Alt + Q` para detener el auto-farm y liberar todas las teclas. |
| `Auto-actualización no funciona` | Verifica que `AUTOFARM_GITHUB_REPO` apunte al repositorio correcto o usa el modo `git_pull` si ejecutas desde código clonado. |
| `El .exe no inicia` | Asegúrate de tener instalado el driver ViGEmBus si usas modo mando virtual. |
