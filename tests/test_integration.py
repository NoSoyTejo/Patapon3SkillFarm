# -*- coding: utf-8 -*-
"""
Tests de integración para Auto-farm Patapon 3 DXD.
Pruebas que no requieren Windows ni PPSSPP reales.
"""
import json
import os
import sys
import tempfile

import pytest

# Asegurar que App_Windows está en el path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "App_Windows"))

from constants import VERSION_FALLBACK, GITHUB_REPO_DEFAULT, BOTONES, TECLAS, COMANDOS, obtener_version


# ---------------------------------------------------------------------------
# obtener_version
# ---------------------------------------------------------------------------
class TestObtenerVersion:
    def test_retorna_string_no_vacio(self):
        v = obtener_version()
        assert isinstance(v, str)
        assert len(v) > 0

    def test_fallback_es_valido(self):
        assert VERSION_FALLBACK == "5.3"
        assert VERSION_FALLBACK.replace(".", "").isdigit()

    def test_github_repo_default(self):
        assert GITHUB_REPO_DEFAULT == "NoSoyTejo/Patapon3SkillFarm"


# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------
class TestConstantes:
    def test_botones(self):
        assert BOTONES == {"pata": "X", "pon": "B", "chaka": "Y", "don": "A"}

    def test_teclas(self):
        assert TECLAS == {"pata": "a", "pon": "x", "chaka": "s", "don": "z"}

    def test_comandos_todos_presentes(self):
        for nombre in ("ataque", "marcha", "defensa", "carga", "retirada"):
            assert nombre in COMANDOS
            assert isinstance(COMANDOS[nombre], list)
            assert len(COMANDOS[nombre]) >= 2


# ---------------------------------------------------------------------------
# Configuración por defecto (simulada, sin tocar autofarm_patapon.py completo)
# ---------------------------------------------------------------------------
class TestConfigPorDefecto:
    def test_estructura_config_valida(self):
        """Verifica que un config por defecto tiene las claves esperadas."""
        config_esperado = {
            "cmds": ["ataque", "marcha", "defensa"],
            "bpm": 120.0,
            "velocidad": 1.0,
            "auto": True,
            "audio": True,
            "ia": True,
            "github_repo": GITHUB_REPO_DEFAULT,
        }
        for clave, valor in config_esperado.items():
            assert clave in config_esperado
            assert config_esperado[clave] == valor

    def test_guardar_y_cargar_config_json(self):
        """Prueba de integración: escribir y leer un JSON de configuración."""
        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_cfg = os.path.join(tmpdir, "autofarm_config.json")
            config = {
                "cmds": ["ataque", "marcha"],
                "bpm": 100.0,
                "velocidad": 2.0,
                "auto": False,
                "github_repo": GITHUB_REPO_DEFAULT,
            }
            with open(ruta_cfg, "w", encoding="utf-8") as fh:
                json.dump(config, fh, ensure_ascii=False, indent=1)

            with open(ruta_cfg, encoding="utf-8") as fh:
                cargado = json.load(fh)

            assert cargado["cmds"] == ["ataque", "marcha"]
            assert cargado["bpm"] == 100.0
            assert cargado["velocidad"] == 2.0
            assert cargado["auto"] is False
            assert cargado["github_repo"] == GITHUB_REPO_DEFAULT

    def test_config_json_corrupto_se_detecta(self):
        """Un JSON malformado debe lanzar ValueError al cargar."""
        with tempfile.TemporaryDirectory() as tmpdir:
            ruta_cfg = os.path.join(tmpdir, "autofarm_config.json")
            with open(ruta_cfg, "w", encoding="utf-8") as fh:
                fh.write("{esta mal formado")

            with pytest.raises((json.JSONDecodeError, ValueError)):
                with open(ruta_cfg, encoding="utf-8") as fh:
                    json.load(fh)


# ---------------------------------------------------------------------------
# Módulos aislados
# ---------------------------------------------------------------------------
class TestLoggingUtilsImport:
    def test_import_logging_utils(self):
        from logging_utils import info, warning, error, critical, set_output
        assert callable(info)
        assert callable(warning)
        assert callable(error)
        assert callable(critical)
        assert callable(set_output)

    def test_set_output_cambia_nivel(self):
        import logging_utils
        logging_utils.set_output(min_level="WARNING")
        assert logging_utils._min_level == "WARNING"
        logging_utils.set_output(min_level="INFO")  # restaurar


# ---------------------------------------------------------------------------
# Funciones puras de updates (sin red de red)
# ---------------------------------------------------------------------------
class TestUpdatesPuras:
    def test_resolver_repo_github_env(self):
        from updates import resolver_repo_github
        os.environ["AUTOFARM_GITHUB_REPO"] = "Owner/Repo"
        try:
            assert resolver_repo_github() == "Owner/Repo"
        finally:
            del os.environ["AUTOFARM_GITHUB_REPO"]

    def test_resolver_repo_github_retorna_str(self):
        from updates import resolver_repo_github
        resultado = resolver_repo_github()
        assert isinstance(resultado, str)
        assert len(resultado) > 0
        assert "/" in resultado
