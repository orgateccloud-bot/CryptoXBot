"""
Entrada LIMIT (MAKER_FIRST=false) que nao preenche na hora NAO pode ficar viva.

Antes, `abrir_long` retornava False e deixava a LIMIT GTC no book: se
preenchesse depois, a moeda entrava na conta sem posicao e sem stop. E um
residuo executado abaixo do minimo saia calado. Herméticos: sem rede.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import executor as executor_mod  # noqa: E402
from executor import Executor  # noqa: E402


@pytest.fixture(autouse=True)
def _telegram_hermetico(monkeypatch):
    monkeypatch.setattr(executor_mod.telegram_bot, "_enviar", lambda *a, **k: True)


@pytest.fixture
def ex(monkeypatch):
    executor_mod._precisao_cache["BTCUSDT"] = {
        "qty_step": 0.00001,
        "min_qty": 0.001,
        "price_prec": 2,
        "tick_size": "0.01",
        "step_size": "0.00001",
    }
    monkeypatch.setattr(Executor, "_sincronizar_relogio", lambda self: None)
    e = Executor(simulacao=False, symbol="BTCUSDT")
    e._maker_first = False
    e._cancelados = []
    e._eventos = []
    e._stops = []
    monkeypatch.setattr(
        e, "_cancelar_ordem_exchange", lambda oid: e._cancelados.append(oid) or True
    )
    monkeypatch.setattr(
        e, "_enviar_ordem", lambda *a, **k: {"orderId": 42, "status": "NEW", "executedQty": 0}
    )
    monkeypatch.setattr(e, "_colocar_stop_exchange", lambda q, p: e._stops.append(q) or 777)
    monkeypatch.setattr(
        executor_mod.database,
        "salvar_bot_event",
        lambda tipo, msg, **k: e._eventos.append((tipo, k.get("severity"))),
    )
    monkeypatch.setattr(executor_mod.database, "salvar_posicao_aberta", lambda *a, **k: None)
    monkeypatch.setattr(executor_mod.gestao_risco, "get_saldo_usdt", lambda: 10000.0)
    monkeypatch.setattr(
        executor_mod.gestao_risco, "validar_trade", lambda *a, **k: {"pode": True, "motivo": "ok"}
    )
    monkeypatch.setattr(executor_mod.gestao_risco, "persistir_estado", lambda: None)
    monkeypatch.setattr(executor_mod.gestao_risco, "_estado_risco", {"posicoes_abertas": 0})
    e._monitorar = lambda: None
    yield e
    executor_mod._precisao_cache.clear()


def _abrir(e):
    return e.abrir_long(60000.0, 0.01, 59000.0, 61000.0)


def test_limit_nao_preenchida_e_cancelada(ex, monkeypatch):
    monkeypatch.setattr(ex, "_status_ordem", lambda oid: {"status": "CANCELED", "executedQty": 0})
    assert _abrir(ex) is False
    assert ex._cancelados == [42]  # antes: ficava viva no book
    assert ex.posicao is None
    assert ex._eventos == []  # nada executado, nada a escalar


def test_limit_parcial_vira_posicao_com_stop_do_executado(ex, monkeypatch):
    monkeypatch.setattr(
        ex,
        "_status_ordem",
        lambda oid: {"status": "CANCELED", "executedQty": 0.004, "cummulativeQuoteQty": 240.0},
    )
    assert _abrir(ex) is True
    assert ex._cancelados == [42]  # o restante nao fica pendurado
    assert ex.posicao["tamanho_btc"] == pytest.approx(0.004)
    assert ex._stops == [pytest.approx(0.004)]


def test_limit_preenchida_entre_envio_e_cancel(ex, monkeypatch):
    monkeypatch.setattr(
        ex,
        "_status_ordem",
        lambda oid: {"status": "FILLED", "executedQty": 0.01, "cummulativeQuoteQty": 600.0},
    )
    assert _abrir(ex) is True
    assert ex.posicao["tamanho_btc"] == pytest.approx(0.01)


def test_residuo_abaixo_do_minimo_escala(ex, monkeypatch):
    monkeypatch.setattr(
        ex,
        "_status_ordem",
        lambda oid: {"status": "CANCELED", "executedQty": 0.0005, "cummulativeQuoteQty": 30.0},
    )
    assert _abrir(ex) is False
    assert ("entrada_residuo_sem_stop", "CRITICAL") in ex._eventos


def test_cancel_nao_confirmado_escala(ex, monkeypatch):
    monkeypatch.setattr(ex, "_cancelar_ordem_exchange", lambda oid: False)
    monkeypatch.setattr(ex, "_status_ordem", lambda oid: {"status": "NEW", "executedQty": 0})
    assert _abrir(ex) is False
    assert ("limit_cancel_nao_confirmado", "CRITICAL") in ex._eventos


def test_residuo_do_maker_tambem_escala(ex, monkeypatch):
    """Mesmo buraco no caminho maker: erro com executedQty > 0 saia calado."""
    ex._maker_first = True
    monkeypatch.setattr(
        ex, "_entrar_maker", lambda q: {"erro": "nao preencheu", "executedQty": 0.0005}
    )
    assert _abrir(ex) is False
    assert ("entrada_residuo_sem_stop", "CRITICAL") in ex._eventos
