# Auto-farm Patapon 3 DXD (Windows `.exe` / `.pyw` + Simulador Web) — v5.3 (Edición Final)

Herramienta para farmear *class skills* en **Patapon 3 DXD** dentro de **PPSSPP (Windows)** mediante un **mando virtual Xbox 360 (`vgamepad` / ViGEmBus)**, manteniendo el Fever incluso en segundo plano y soportando **modo acelerado (`1x`–`4x`)**, acompañada de un **simulador y configurador web** para probar ritmos, derivas y exportar el paquete listo para Windows.

---

## Estructura del proyecto

El repositorio está dividido en dos carpetas principales y una raíz limpia para desarrollo y compilación automática:

### 1. `App_Windows/` — Programa de escritorio, instaladores y recursos de Windows
Contiene únicamente los archivos de Python, compilación, instaladores e icono necesarios para generar o ejecutar **`AutoFarm_Patapon.exe`**:

- **`autofarm_patapon.py`** *(v5.3 · Edición Final)*: aplicación principal en Python/Tkinter con modo gráfico de 3 columnas y modo consola (`--help`):
  - **Interfaz High-DPI renovada**: soporte nativo `SetProcessDpiAwareness`, cabecera panorámica con tarjeta en vivo de **Precisión IA (%)**, tarjetas con acentos dorados, selector segmentado verde de `Turbo PPSSPP` (`1x`–`4x`), advertencia visual para valores extremos de `Fase (ms)` (`±50 ms`), franja rápida de atajos, botón `Limpiar` en el diario y zona segura Fever resaltada en verde en la gráfica de deriva.
  - **Tambores en vivo interactivos**: aro de brillo, halo de pulso, clic manual de prueba sobre cada tambor, notificaciones sonoras (`winsound`) al perder o recuperar el Fever y leyenda Xbox/teclado (`X=Pata`, `B=Pon`, `Y=Chaka`, `A=Don`).
  - **Piloto IA autónomo**: observa el pulso visual de PPSSPP en segundo plano mediante captura GDI ligera (`48×27`), refuerza rachas en `autofarm_ia_memoria.json` y aplica un reajuste suave basado en la media móvil de las últimas 5 muestras para estabilizar el Fever.
  - **Sincronía WASAPI + PLL/FLL y gráfica de deriva**: mide el audio real del juego para sugerir/aplicar el BPM exacto y mostrar la estabilidad del ritmo en tiempo real.
  - **Vinculación directa con PPSSPP** (`PPSSPPWnd`): detecta ventana activa o minimizada y permite traerla al frente con un clic.
- **`Instalador_Patapon.pyw`**: asistente gráfico de instalación (doble clic, sin consola `.bat`) que verifica ViGEmBus, instala dependencias con barra de progreso, compila en carpeta temporal dejando solo **`AutoFarm_Patapon.exe`** (con compresión UPX opcional) y crea accesos directos en Escritorio/Menú Inicio.
- **`Instalador_Patapon.iss`**: script de **Inno Setup 6** para empaquetar `Setup_AutoFarm_Patapon3_v5.3.exe` en español con desinstalador e icono propio.
- **`crear_exe.bat`**: compilador directo con PyInstaller (`--onefile --windowed --optimize 2`, `--icon patapon_icon.ico`, `--collect-all vgamepad`, `--collect-binaries vgamepad`, `--collect-all pywin32`, `--collect-all pyaudiowpatch` y exclusión de librerías pesadas como `matplotlib`, `numpy`, `pandas`, `scipy`, `PIL`, `PyQt5`, `PySide6`).
- **`AutoFarm_Patapon.pyw`** y **`instalar_dependencias.bat`**: lanzador sin consola y script auxiliar si prefieres ejecutar el código Python directamente.
- **`patapon_icon.ico`**: icono multi-resolución (`16px` a `256px`) incrustado en el `.exe`, en el instalador y en la barra/ventana de Tkinter.
- **`LEEME.txt`**: guía rápida offline incluida al descargar el paquete.

### 2. `App_Web/` — Simulador y configurador web (React + TypeScript + Vite)
Contiene el código fuente de la aplicación web:

- **`App.tsx`**, **`main.tsx`**, **`index.css`**: punto de entrada, estilos Tailwind CSS y estado principal con callbacks estabilizados.
- **`components/`**: interfaz modular optimizada con **`React.memo`** (incluyendo renderizado granular de los anillos y gradientes en `LiveDrums.tsx` y campos individuales de `BattleSettingsPanel.tsx`, `CommandSelectorPanel.tsx`, `LiveDrumsPanel.tsx`, `TunerPanel.tsx`, `FarmControlPanel.tsx`, `PataponLogPanel.tsx`, `DriftChartPanel.tsx`, `HeaderBanner.tsx` y `Panel.tsx`) para reducir el uso de CPU mientras los tambores animan continuamente.
- **`src/lib/`**: módulos compartidos y definiciones de tipos centralizadas:
  - `patapon.ts`: tipos de estado, comandos, velocidades y configuraciones.
  - `rhythmMath.ts`: lógica pura de ritmo, FLL/PLL, regresión lineal, IA visual/memoria y escalado `1x`–`4x`.
  - `windowsBundle.ts`: empaquetador sincronizado 1:1 con `App_Windows/` (incluye `patapon_icon.ico` en binario) para descargar `Patapon3_AutoFarm_Windows_EXE.zip` desde el navegador junto con tu `autofarm_config.json`.
- **`engine/rhythmMath.test.ts`**: suite de 17 pruebas unitarias (`node:test`) para validar ritmo, FLL/PLL, reajuste suave IA y generación de paquetes.
- **`utils/zipBuilder.ts`**: constructor ZIP sin dependencias externas con soporte de entradas binarias (`Uint8Array`) y CRC32 estándar.
- **`public/`**: recursos estáticos de la web.

### 3. Raíz y automatización (`.github/`, `.gitignore`, Vite/TS)
- **`.github/workflows/build-exe.yml`**: flujo de **GitHub Actions** que compila automáticamente `AutoFarm_Patapon.exe` en `windows-latest` con PyInstaller en cada *push* a `main`/`master` (o ejecución manual `workflow_dispatch`) y lo publica como artefacto **`AutoFarm_Patapon_EXE`**.
- **`.gitignore`**: optimizado para ignorar cachés web (`node_modules/`, `dist/`, `.vite/`), temporales de Python (`__pycache__/`, `*.py[cod]`), salidas de compilación (`build/`, `Output/`, `*.spec`, `*.exe`) y configuraciones o registros locales (`autofarm_config.json`, `autofarm_ia_memoria.json`, `error_autofarm.txt`, `*.log`, `*.csv`, `.env*`).

---

## Cómo obtener o compilar `AutoFarm_Patapon.exe`

1. **Desde GitHub Actions (sin instalar Python ni compilar en tu PC):**
   - Entra a la pestaña **Actions → Compilar AutoFarm_Patapon.exe (Windows)** y descarga el artefacto **`AutoFarm_Patapon_EXE`**.
2. **En tu PC con el instalador visual (recomendado):**
   - Abre **`App_Windows/Instalador_Patapon.pyw`** con doble clic y sigue el asistente.
3. **Por consola `.bat` o instalador clásico:**
   - Ejecuta **`App_Windows/crear_exe.bat`** para generar `App_Windows/AutoFarm_Patapon.exe`.
   - Opcionalmente, abre **`App_Windows/Instalador_Patapon.iss`** con **Inno Setup 6** para generar `Setup_AutoFarm_Patapon3_v5.3.exe`.

---

## Requisitos y configuración en Windows + PPSSPP

1. Instala el driver **ViGEmBus** una sola vez en Windows (imprescindible para el mando virtual Xbox 360).
2. Si compilas o usas `.pyw` en local, instala **Python 3.10+** marcando **Add Python to PATH** y la opción **tcl/tk and IDLE**.
3. Configura **PPSSPP**:
   - **Controles → Mapeo de botones**: asigna mando Xbox (`X` = Pata, `B` = Pon, `Y` = Chaka, `A` = Don).
   - Desactiva **Pausar cuando no esté enfocado**.
   - Si activas **Modo Acelerado** en PPSSPP, define una **Velocidad alternativa fija** (`200%` para `2x`, `300%` para `3x`, `400%` para `4x`; **nunca `0%` ilimitado**) y selecciona el mismo multiplicador en `Turbo PPSSPP`.
4. **Consejo para el Fever (`±12 ms`):** tras unos comandos con **WASAPI + FLL** y **Piloto IA** activos, pulsa **"Aplicar BPM sugerido"** si notas desfase constante respecto a tu `BPM base`.
5. **Atajos globales en Windows:**
   - `Ctrl+Alt+S`: Empezar ya / Pausar o Reanudar
   - `Ctrl+Alt+Q`: Detener farm
   - `Ctrl+Alt+F`: Marcar que se perdió el Fever
   - `Ctrl+Alt+G`: Confirmar que el Fever sigue bien

---

## Desarrollo local de `App_Web`

```bash
npm install
npm run dev       # Servidor de desarrollo en http://localhost:3000
npm run lint      # Verificación de tipos TypeScript (tsc --noEmit)
npm run build     # Compilación de producción (dist/)
npx tsx --test App_Web/engine/rhythmMath.test.ts   # Pruebas unitarias (17 tests)
```

