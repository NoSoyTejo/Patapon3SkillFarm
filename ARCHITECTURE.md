# Documentación Técnica — Auto-farm Patapon 3 DXD

## Visión general

Auto-farm Patapon 3 DXD es un automatizador de *class skills* para Patapon 3 DXD ejecutándose en PPSSPP (Windows). Envía secuencias rítmicas de tambores (Pata/Pon/Chaka/Don) mediante un mando virtual Xbox 360 (ViGEmBus) o teclas directas a la ventana de PPSSPP, manteniendo el estado *Fever* estable dentro de ±12 ms.

## Arquitectura de software

```
AutoFarm_Patapon/
├── autofarm_patapon.py   # Punto de entrada (GUI + CLI + Farmer)
├── constants.py          # Constantes globales (versión, repo, comandos, botones)
├── windows_api.py        # Bindings ctypes para Windows API
├── updates.py            # Auto-actualización desde GitHub Releases
├── logging_utils.py      # Logging estructurado (archivo + cola de UI)
├── AutoFarm_Patapon.pyw  # Lanzador GUI sin consola
├── Instalador_Patapon.pyw # Asistente gráfico de instalación/compilar
├── crear_exe.bat         # Compilación con PyInstaller
├── requirements.txt      # Dependencias Python
└── tests/                # Tests unitarios
```

## Clases principales

| Clase | Responsabilidad | Archivo |
|-------|----------------|---------|
| `Farmer` | Motor central: secuencias, tempo, Fever, envío de comandos | `autofarm_patapon.py` |
| `CerebroIA` | Piloto autónomo con aprendizaje persistente y re-sincronización | `autofarm_patapon.py` |
| `AudioSync` | Sincronía WASAPI loopback + PLL/FLL, estimador BPM por EMA | `autofarm_patapon.py` |
| `VisionSensor` | Captura visual GDI 48×27 de PPSSPP en segundo plano | `autofarm_patapon.py` |
| `MonitorMemoriaPPSSPP` | Lectura de memoria de PPSSPP para detectar unidad/clase | `autofarm_patapon.py` |
| `AutoDetectorPerfil` | Detección automática de unidad activa (Yarida, Taterazay, etc.) | `autofarm_patapon.py` |
| `DetectorHabilidad` | Detección de subida de habilidad de clase | `autofarm_patapon.py` |
| `BandejaWindows` | Icono en bandeja del sistema y menú contextual | `autofarm_patapon.py` |
| `NotificadorWindows` | Notificaciones nativas de Windows (toasts, globos) | `autofarm_patapon.py` |
| `EstimadorBpmEMA` | Estimador de BPM con ventana deslizante y filtro MAD | `autofarm_patapon.py` |

## Flujo de ejecución

1. **Iniciar GUI**: `gui()` crea la ventana Tkinter, inicializa `Farmer`, `AudioSync`, `VisionSensor`, `BandejaWindows`.
2. **Cargar configuración**: `cargar_config()` lee `autofarm_config.json` (o crea uno por defecto si no existe).
3. **Empezar farming**: El usuario pulsa ¡EMPEZAR! → `arrancar()` valida que PPSSPP esté abierto → `f.iniciar()` inicia el loop principal.
4. **Loop principal**: `Farmer` envía comandos rítmicos, ajusta tempo con PLL/FLL, y el `CerebroIA` re-sincroniza si la precisión cae.
5. **Cerrar**: `cerrar()` guarda configuración, limpia recursos, cierra la ventana.

## Auto-actualización

La aplicación consulta `https://api.github.com/repos/{repo}/releases/latest` en segundo plano cada 30 minutos. Si hay una versión nueva, ofrece instalarla mediante:
- **git pull** (si se ejecuta desde código clonado con .git)
- **Setup.exe** (si se instaló con Inno Setup)
- **.exe portable** (reemplaza el ejecutable actual)
- **ZIP de código fuente** (extrae y reemplaza archivos)

## Variables de entorno

| Variable | Descripción | Valor por defecto |
|----------|-------------|-------------------|
| `AUTOFARM_GITHUB_REPO` | Repositorio de GitHub para auto-actualización (`owner/repo`) | `NoSoyTejo/Patapon3SkillFarm` |

## Dependencias principales

| Paquete | Uso |
|---------|-----|
| `keyboard` | Envío de teclas directas a ventana de PPSSPP |
| `vgamepad` | Mando virtual Xbox 360 (ViGEmBus) |
| `pyaudiowpatch` | Captura de audio WASAPI loopback |
| `pywin32` | API de Windows (bandeja, notificaciones, scancodes) |
| `pyinstaller` | Compilación de ejecutable portable (`--onefile --windowed`) |

## Requisitos del sistema

- **Windows 10/11** (ctypes, Win32 API)
- **Python 3.10+** con tkinter (tcl/tk)
- **ViGEmBus driver** (solo modo mando virtual Xbox)
- **PPSSPP** con Patapon 3 DXD cargado
- **Inno Setup 6** (solo para generar Setup.exe clásico)

## Archivos generados en runtime (ignorados por git)

- `autofarm_config.json` — Configuración de usuario
- `autofarm_ia_memoria.json` — Memoria de aprendizaje del piloto IA
- `registro_autofarm.csv` — Registro de subidas de habilidad
- `golpes_autofarm.csv` — Registro de golpes detectados
- `autofarm.log` — Archivo de logging estructurado
- `error_autofarm.txt` — Último error de inicio (si falla el GUI)
