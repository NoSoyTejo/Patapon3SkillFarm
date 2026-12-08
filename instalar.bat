@echo off
chcp 65001 >nul
setlocal
set "SCRIPT_DIR=%~dp0"
set "IS_SILENT=0"
echo %* | findstr /I "\-Silent" >nul && set "IS_SILENT=1"

powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%instalar.ps1" %*
set "ERR=%ERRORLEVEL%"

if not "%ERR%"=="0" (
    echo.
    echo [ERROR] La instalacion termino con codigo %ERR%.
    if "%IS_SILENT%"=="0" pause
    exit /b %ERR%
)

if "%IS_SILENT%"=="0" (
    echo.
    pause
)
exit /b 0
