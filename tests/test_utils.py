# -*- coding: utf-8 -*-
"""
Tests unitarios para funciones puras de Auto-farm Patapon 3 DXD.
"""
import os
import sys

# Asegurar que App_Windows está en el path para importar directamente
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "App_Windows"))

import pytest

from app_core import VERSION, GITHUB_REPO_DEFAULT, BOTONES, TECLAS, COMANDOS, WIN
from app_core import parsear_version, es_version_mas_nueva, resolver_repo_github

# Importar funciones de autofarm_patapon (maneja import relativo o directo)
try:
    from autofarm_patapon import (
        sanear_bpm,
        sanear_velocidad,
        sanear_fase,
        formatear_cronometro,
        parsear_secuencia,
        calcular_precision_ia,
        evaluar_estabilidad_pulso,
        sanear_umbral_precision,
        _envolver_periodo,
        comparar_firmas_pixel,
    )
except ImportError:
    import autofarm_patapon
    sanear_bpm = autofarm_patapon.sanear_bpm
    sanear_velocidad = autofarm_patapon.sanear_velocidad
    sanear_fase = autofarm_patapon.sanear_fase
    formatear_cronometro = autofarm_patapon.formatear_cronometro
    parsear_secuencia = autofarm_patapon.parsear_secuencia
    calcular_precision_ia = autofarm_patapon.calcular_precision_ia
    evaluar_estabilidad_pulso = autofarm_patapon.evaluar_estabilidad_pulso
    sanear_umbral_precision = autofarm_patapon.sanear_umbral_precision
    _envolver_periodo = autofarm_patapon._envolver_periodo
    comparar_firmas_pixel = autofarm_patapon.comparar_firmas_pixel


# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------
def test_version():
    assert VERSION == "5.3"


def test_github_repo_default():
    assert GITHUB_REPO_DEFAULT == "NoSoyTejo/Patapon3SkillFarm"


def test_botones():
    assert BOTONES == {"pata": "X", "pon": "B", "chaka": "Y", "don": "A"}


def test_teclas():
    assert TECLAS == {"pata": "a", "pon": "x", "chaka": "s", "don": "z"}


def test_comandos():
    assert "ataque" in COMANDOS
    assert "marcha" in COMANDOS
    assert "defensa" in COMANDOS
    assert "carga" in COMANDOS
    assert "retirada" in COMANDOS
    assert len(COMANDOS["ataque"]) == 4


# ---------------------------------------------------------------------------
# sanear_bpm
# ---------------------------------------------------------------------------
class TestSanearBpm:
    def test_valor_valido(self):
        assert sanear_bpm(120) == 120.0
        assert sanear_bpm("120") == 120.0
        assert sanear_bpm("120,5") == 120.5

    def test_valor_con_coma_decimal(self):
        assert sanear_bpm("100,5") == 100.5

    def test_valor_inf(self):
        import math
        assert sanear_bpm(float("inf")) == 120.0
        assert sanear_bpm(float("-inf")) == 120.0
        assert sanear_bpm(float("nan")) == 120.0

    def test_valor_texto_invalido(self):
        assert sanear_bpm("abc") == 120.0
        assert sanear_bpm("") == 120.0

    def test_rango_minimo(self):
        assert sanear_bpm(10) == 40.0
        assert sanear_bpm(0) == 40.0
        assert sanear_bpm(-50) == 40.0

    def test_rango_maximo(self):
        assert sanear_bpm(300) == 240.0
        assert sanear_bpm(1000) == 240.0

    def test_defecto_personalizado(self):
        assert sanear_bpm("invalido", defecto=60.0) == 60.0

    def test_redondeo(self):
        assert sanear_bpm(120.4567) == 120.457


# ---------------------------------------------------------------------------
# sanear_velocidad
# ---------------------------------------------------------------------------
class TestSanearVelocidad:
    def test_valor_valido(self):
        assert sanear_velocidad(1.0) == 1.0
        assert sanear_velocidad("2.5") == 2.5

    def test_rango_minimo(self):
        assert sanear_velocidad(0.1) == 0.5
        assert sanear_velocidad(0) == 0.5

    def test_rango_maximo(self):
        assert sanear_velocidad(10.0) == 6.0

    def test_valor_invalido(self):
        assert sanear_velocidad("abc") == 1.0
        import math
        assert sanear_velocidad(float("nan")) == 1.0

    def test_defecto_personalizado(self):
        assert sanear_velocidad("invalido", defecto=2.0) == 2.0


# ---------------------------------------------------------------------------
# sanear_fase
# ---------------------------------------------------------------------------
class TestSanearFase:
    def test_valor_valido(self):
        assert sanear_fase(0.0) == 0.0
        assert sanear_fase(100.0) == 100.0

    def test_rango(self):
        assert sanear_fase(-3000) == -2000.0
        assert sanear_fase(3000) == 2000.0

    def test_valor_invalido(self):
        assert sanear_fase("abc") == 0.0


# ---------------------------------------------------------------------------
# formatear_cronometro
# ---------------------------------------------------------------------------
class TestFormatearCronometro:
    def test_cero(self):
        assert formatear_cronometro(0) == "00:00:00"

    def test_segundos(self):
        assert formatear_cronometro(45) == "00:00:45"

    def test_minutos(self):
        assert formatear_cronometro(125) == "00:02:05"

    def test_horas(self):
        assert formatear_cronometro(3661) == "01:01:01"

    def test_valor_invalido(self):
        assert formatear_cronometro("abc") == "00:00:00"
        assert formatear_cronometro(None) == "00:00:00"


# ---------------------------------------------------------------------------
# parsear_secuencia
# ---------------------------------------------------------------------------
class TestParsearSecuencia:
    def test_secuencia_simple(self):
        assert parsear_secuencia("ataque,marcha,defensa,carga") == [
            "ataque", "marcha", "defensa", "carga",
        ]

    def test_con_repeticion(self):
        assert parsear_secuencia("ataque*2,marcha") == ["ataque", "ataque", "marcha"]

    def test_espacios(self):
        assert parsear_secuencia(" ataque , marcha , defensa ") == ["ataque", "marcha", "defensa"]

    def test_mayusculas(self):
        assert parsear_secuencia("ATAQUE,MARCHA,DEFENSA,CARGA") == [
            "ataque", "marcha", "defensa", "carga",
        ]

    def test_vacio(self):
        with pytest.raises(ValueError, match="vacía"):
            parsear_secuencia("")

    def test_comando_desconocido(self):
        with pytest.raises(ValueError, match="desconocido"):
            parsear_secuencia("foo,bar")

    def test_partes_vacías(self):
        assert parsear_secuencia("ataque,,marcha") == ["ataque", "marcha"]


# ---------------------------------------------------------------------------
# parsear_version / es_version_mas_nueva
# ---------------------------------------------------------------------------
class TestParsearVersion:
    def test_version_simple(self):
        assert parsear_version("5.3") == ((5, 3), True)

    def test_version_con_v(self):
        assert parsear_version("v5.4.0") == ((5, 4), True)

    def test_version_prerelase(self):
        result = parsear_version("5.4-beta")
        assert result[0] == (5, 4)
        assert result[1] is False

    def test_version_invalida(self):
        assert parsear_version("abc") is None
        assert parsear_version(123) is None


class TestEsVersionMasNueva:
    def test_mayor(self):
        assert es_version_mas_nueva("5.2", "5.3") is True

    def test_igual(self):
        assert es_version_mas_nueva("5.3", "5.3") is False

    def test_menor(self):
        assert es_version_mas_nueva("5.4", "5.3") is False

    def test_con_v(self):
        assert es_version_mas_nueva("v5.2", "v5.3") is True

    def test_prerelate_es_menor_que_final(self):
        # 5.3 final < 5.3-beta (no, beta es menor)
        assert es_version_mas_nueva("5.3", "5.3-beta") is False


# ---------------------------------------------------------------------------
# calcular_precision_ia
# ---------------------------------------------------------------------------
class TestCalcularPrecisionIA:
    def test_ia_inactiva(self):
        assert calcular_precision_ia([], ia_activa=False) is None

    def test_lista_vacia(self):
        pct, media = calcular_precision_ia([])
        assert pct == 100
        assert media == 0.0

    def test_una_muestra(self):
        pct, media = calcular_precision_ia([{"cmd": 1, "deriva_ms": 0.0}])
        assert pct == 100
        assert media == 0.0

    def test_muestras_con_error(self):
        pct, media = calcular_precision_ia([
            {"cmd": 1, "deriva_ms": 10.0},
            {"cmd": 1, "deriva_ms": 10.0},
        ])
        assert pct < 100
        assert media > 0

    def test_filtra_cmd_cero(self):
        # Las muestras con cmd=0 no deberían contar si hay activas
        pct, media = calcular_precision_ia([
            {"cmd": 0, "deriva_ms": 100.0},
            {"cmd": 1, "deriva_ms": 0.0},
        ])
        assert pct == 100


# ---------------------------------------------------------------------------
# evaluar_estabilidad_pulso
# ---------------------------------------------------------------------------
class TestEvaluarEstabilidadPulso:
    def test_vacio(self):
        r = evaluar_estabilidad_pulso([])
        assert r["n"] == 0
        assert r["estado"] == "esperando"

    def test_estable(self):
        r = evaluar_estabilidad_pulso([{"desvio_ms": 0.5}, {"desvio_ms": -0.3}])
        assert r["estado"] == "estable"
        assert r["saltos"] == 0

    def test_stutter(self):
        r = evaluar_estabilidad_pulso([{"desvio_ms": 5.0}, {"desvio_ms": -5.0}])
        assert r["saltos"] == 2
        assert r["estado"] == "stutter"

    def test_valores_directos(self):
        r = evaluar_estabilidad_pulso([1.0, -1.0, 2.0])
        assert r["n"] == 3


# ---------------------------------------------------------------------------
# sanear_umbral_precision
# ---------------------------------------------------------------------------
class TestSanearUmbralPrecision:
    def test_valor_valido(self):
        assert sanear_umbral_precision(60) == 60

    def test_minimo(self):
        assert sanear_umbral_precision(10) == 50

    def test_maximo(self):
        assert sanear_umbral_precision(90) == 75

    def test_invalido(self):
        assert sanear_umbral_precision("abc") == 50


# ---------------------------------------------------------------------------
# _envolver_periodo
# ---------------------------------------------------------------------------
class TestEnvolverPeriodo:
    def test_periodo_cero(self):
        assert _envolver_periodo(5.0, 0.0) == 5.0

    def test_dentro_de_rango(self):
        assert _envolver_periodo(1.0, 10.0) == 1.0

    def test_fuera_de_rango_positivo(self):
        # 8 en periodo 10 -> envuelve a -2
        assert _envolver_periodo(8.0, 10.0) == -2.0

    def test_fuera_de_rango_negativo(self):
        # -8 en periodo 10 -> envuelve a 2
        assert _envolver_periodo(-8.0, 10.0) == 2.0


# ---------------------------------------------------------------------------
# comparar_firmas_pixel
# ---------------------------------------------------------------------------
class TestCompararFirmasPixel:
    def test_iguales(self):
        firma = {
            "bins": [0.2, 0.2, 0.2, 0.2, 0.1, 0.1],
            "sat": 0.5,
            "lum": 0.5,
            "crest_ratio": 1.0,
        }
        sim = comparar_firmas_pixel(firma, firma)
        assert sim == 1.0

    def test_none(self):
        assert comparar_firmas_pixel(None, None) == 0.0
        assert comparar_firmas_pixel(None, {"bins": [1]}) == 0.0

    def test_solo_croma(self):
        f1 = {"bins": [0.5, 0.5], "sat": 0.5, "lum": 0.5, "crest_ratio": 1.0}
        f2 = {"bins": [0.5, 0.5], "sat": 0.5, "lum": 0.5, "crest_ratio": 1.0}
        sim = comparar_firmas_pixel(f1, f2, solo_croma=True)
        assert 0.0 <= sim <= 1.0
