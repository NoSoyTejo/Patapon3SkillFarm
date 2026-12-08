# Changelog

## v5.3

### What's New

- **Instalador clásico y ejecutable portable listos para descargar:** Incluye `Setup_AutoFarm_Patapon3_v5.3.exe` (instalador con desinstalador y accesos directos) y `AutoFarm_Patapon.exe` (versión portable sin instalar Python).
- **Aislamiento multi-juego y modo Solo ventana PPSSPP:** Desconecta temporalmente el mando virtual Xbox al enfocarse en otro juego y corrige el envío y liberación garantizada de teclas (`PATA`, `PON`, `CHAKA`, `DON`) para evitar pulsaciones atascadas tras el primer comando.
- **Piloto IA con re-sincronización dinámica:** Ajusta dinámicamente el umbral de precisión (re-sincronizando el tempo automáticamente si baja del 50% para buscar `Perfect`) e incorpora un contador de `Perfect` seguidos en vivo y al resumen final.
- **Auto-detección de unidad y perfiles:** Detecta la clase activa leyendo memoria y HUD de PPSSPP sin sobrescribir tu secuencia manual de tambores.
- **Sincronía WASAPI + notificaciones nativas:** Mantiene el margen *Fever* (`±12 ms`) incluso en turbo `1×`–`4×` y notifica subidas de habilidad y nuevas versiones desde GitHub Releases.
