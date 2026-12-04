"""
Fear & Greed em FALHA de API — fail-closed (PREPARACAO_MODO_REAL §3 #6).

Antes, qualquer erro virava `valor=50 / pode_operar=True`, e 50 cai na zona
ideal do score (100 pontos no componente): a API fora do ar dava pontos de
graca e desligava os vetos de Medo/Ganancia Extremos. Herméticos: sem rede.
"""

import os
import sys
from datetime import datetime, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fear_greed as fg  # noqa: E402
import score  # noqa: E402


@pytest.fixture(autouse=True)
def _api_fora_do_ar(monkeypatch):
    def _boom(*a, **k):
        raise ConnectionError("alternative.me fora do ar")

    monkeypatch.setattr(fg.requests, "get", _boom)
    original = dict(fg._cache)
    fg._cache = {"valor": None, "classificacao": None, "timestamp": None, "historico": []}
    yield
    fg._cache = original


def _leitura_boa(valor, idade_s, pode_operar=True):
    return {
        "valor": valor,
        "classificacao": "Greed",
        "classificacao_pt": "Ganancia",
        "pode_operar": pode_operar,
        "reducao_alvo": False,
        "motivo": f"Fear & Greed {valor}",
        "historico": [],
        "timestamp": datetime.now() - timedelta(seconds=idade_s),
    }


def _score(fear_info):
    return score.calcular(
        regime_info={"regime_final": "TENDENCIA_ALTA", "score": 80},
        fear_info=fear_info,
        tend_4h="ALTA",
        ml_prob=0.7,
        preco=101.0,
        ema20=100.0,
        ema50=99.0,
        rsi=52,
        vwap_val=100.0,
        vol_rel=1.5,
        atr_atual=100.0,
        atr_media=100.0,
        historico_ticks=None,
    )


def test_sem_leitura_previa_fica_indisponivel_e_nao_opera():
    r = fg.obter()
    assert r["indisponivel"] is True
    assert r["pode_operar"] is False


def test_indisponivel_nao_ganha_pontos_e_bloqueia_no_score():
    res = _score(fg.obter())
    assert res["scores"]["fear_greed"] == 0  # antes: 100 (o "neutro" 50)
    assert res["decisao"] == "AGUARDAR"
    assert any("indisponivel" in b for b in res["bloqueios"])


def test_leitura_recente_em_cache_continua_valendo():
    """Indice e diario: uma leitura de horas atras ainda e informacao real."""
    fg._cache = _leitura_boa(85, idade_s=2 * 3600, pode_operar=False)
    r = fg.obter()
    assert r.get("indisponivel") is not True
    assert r["desatualizado"] is True
    assert r["valor"] == 85
    assert r["pode_operar"] is False  # o veto de Ganancia Extrema segue valendo
    res = _score(r)
    assert any("Ganancia Extrema" in b for b in res["bloqueios"])


def test_leitura_velha_demais_nao_serve():
    fg._cache = _leitura_boa(50, idade_s=fg.STALE_MAX_S + 60)
    r = fg.obter()
    assert r["indisponivel"] is True
    assert r["pode_operar"] is False


def test_falha_nao_envenena_o_cache():
    """A resposta de falha nao pode ser cacheada como se fosse leitura boa."""
    fg.obter()
    assert fg._cache["timestamp"] is None
