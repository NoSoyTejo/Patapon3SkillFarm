# -*- coding: utf-8 -*-
"""
Constantes globales del proyecto Auto-farm Patapon 3 DXD.
Extraído de autofarm_patapon.py para mejorar la mantenibilidad.
"""
import sys
from typing import Dict, List

VERSION = "5.3"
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
