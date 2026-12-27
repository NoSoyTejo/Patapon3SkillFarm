# -*- coding: utf-8 -*-
"""
Constantes globales del proyecto Auto-farm Patapon 3 DXD.
Extraído de autofarm_patapon.py para mejorar la mantenibilidad.
"""
import os
import subprocess
import sys
from typing import Dict, List, Optional

VERSION_FALLBACK = "5.3"
GITHUB_REPO_DEFAULT = "NoSoyTejo/Patapon3SkillFarm"

WIN = sys.platform == "win32"

BOTONES: Dict[str, str] = {"pata": "X", "pon": "B", "chaka": "Y", "don": "A"}
TECLAS: Dict[str, str] = {"pata": "a", "pon": "x", "chaka": "s", "don": "z"}

COMANDOS: Dict[str, List[str]] = {
    "ataque":   ["pon", "pon", "pata", "pon"],
    "marcha":   ["pata", "pata", "pata", "pon"],
    "defensa":  ["chaka", "chaka", "pata", "pon"],
    "carga":    ["pon", "pon", "chaka", "chaka"],
    "retirada": ["pon", "pata", "pon", "pata"],
}


def obtener_version() -> str:
    """Devuelve la versión actual leyendo el tag de git más reciente si está disponible,
    o el valor por defecto VERSION_FALLBACK en caso contrario."""
    try:
        raiz = os.path.dirname(os.path.abspath(__file__))
        resultado = subprocess.run(
            ["git", "describe", "--tags", "--always", "--dirty"],
            cwd=raiz,
            capture_output=True,
            text=True,
            timeout=3,
            creationflags=0x08000000 if sys.platform == "win32" else 0,  # CREATE_NO_WINDOW
        )
        if resultado.returncode == 0:
            tag = resultado.stdout.strip()
            if tag:
                # Normalizar: quitar 'v' inicial si existe
                return tag[1:] if tag.startswith("v") else tag
    except (OSError, subprocess.SubprocessError, FileNotFoundError):
        pass
    return VERSION_FALLBACK


# Para compatibilidad hacia atrás, VERSION apunta al fallback estático.
# Se recomienda usar obtener_version() cuando se necesite la versión real del entorno.
VERSION = VERSION_FALLBACK
