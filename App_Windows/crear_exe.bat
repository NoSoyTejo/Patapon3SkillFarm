@echo off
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
if exist "%VG_DIR%\win\vigem\client\x64\ViGEmClient.dll" set VG_X64=--add-binary "%VG_DIR%\win\vigem\client\x64\ViGEmClient.dll;vgamepad\win\vigem\client\x64"
if exist "%VG_DIR%\win\vigem\client\x86\ViGEmClient.dll" set VG_X86=--add-binary "%VG_DIR%\win\vigem\client\x86\ViGEmClient.dll;vgamepad\win\vigem\client\x86"
set "ICON_ARGS="
if exist "patapon_icon.ico" set ICON_ARGS=--icon patapon_icon.ico --add-data "patapon_icon.ico;."
set "UPX_DIR="
set "UPX_ARGS="
for /f "delims=" %%U in ('where upx 2^>nul') do if not defined UPX_DIR set "UPX_DIR=%%~dpU"
if not defined UPX_DIR if exist "%~dp0upx\upx.exe" set "UPX_DIR=%~dp0upx"
if not defined UPX_DIR if exist "%ProgramFiles%\upx\upx.exe" set "UPX_DIR=%ProgramFiles%\upx"
if not defined UPX_DIR if exist "C:\upx\upx.exe" set "UPX_DIR=C:\upx"
if defined UPX_DIR (
    if "%UPX_DIR:~-1%"=="\" set "UPX_DIR=%UPX_DIR:~0,-1%"
    echo UPX detectado en "%UPX_DIR%": se activara compresion adicional del .exe.
    set UPX_ARGS=--upx-dir "%UPX_DIR%"
) else (
    echo UPX no detectado ^(opcional: instala UPX en PATH o en .\upx\ para reducir mas el tamano^).
)
echo Limpiando compilaciones anteriores...
if exist "build" rmdir /s /q "build"
if exist "AutoFarm_Patapon.spec" del /f /q "AutoFarm_Patapon.spec"
echo Generando AutoFarm_Patapon.exe ligero (incluyendo icono Patapon, DLLs de vgamepad, pywin32 y audio)...
python -m PyInstaller --noconfirm --clean --onefile --windowed --optimize 2 %ICON_ARGS% %UPX_ARGS% --collect-all vgamepad --collect-binaries vgamepad --collect-all pywin32 --collect-all pyaudiowpatch --hidden-import keyboard --exclude-module matplotlib --exclude-module numpy --exclude-module pandas --exclude-module scipy --exclude-module PIL --exclude-module PyQt5 --exclude-module PySide6 --exclude-module IPython --exclude-module pytest %VG_X64% %VG_X86% --name AutoFarm_Patapon autofarm_patapon.py
echo.
if exist "dist\AutoFarm_Patapon.exe" (
    copy /Y "dist\AutoFarm_Patapon.exe" ".\AutoFarm_Patapon.exe" >nul
    echo LISTO: Se creo AutoFarm_Patapon.exe en esta carpeta.
    echo Incluye: Piloto IA autonomo, vision GDI y ViGEmClient.dll.
    echo Recuerda tener instalado el driver ViGEmBus para el mando virtual.
) else (
    echo ERROR: Revisa los mensajes anteriores para ver que fallo.
)
pause
