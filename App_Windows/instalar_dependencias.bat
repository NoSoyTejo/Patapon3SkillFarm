@echo off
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
