import pytest
from src.orchestrator import (
    agente_auditor_global, agente_esquadrao_conta, agente_previsibilidade, executar_ciclo_completo,
)


def test_credito_nao_e_vazamento_e_valor_nao_duplica():
    txs = [
        {"id": "a", "description": "TARIFA", "amount": -20, "date": "2026-12-01"},
        {"id": "a", "description": "TARIFA", "amount": -20, "date": "2026-12-01"},
        {"id": "b", "description": "TARIFA", "amount": -20, "date": "2026-12-01"},
        {"id": "c", "description": "TARIFA", "amount": 20, "type": "CREDIT"},
        {"id": "d", "description": "TARIFA", "amount": -20, "type": "CREDIT"},
    ]
    r = agente_esquadrao_conta("PJ_COMERCIO", txs)
    assert [v["tipo"] for v in r["vazamentos"]] == ["TARIFA_OU_SEGURO", "DUPLICIDADE", "DUPLICIDADE"]
    assert r["vazamentos"][1]["valor"] == 0
    assert r["total_vazamentos"] == 40
    assert all(v["suspeita"] for v in r["vazamentos"])


def test_nao_mistura_compras_ou_estornos_e_sinaliza_pj():
    tx = [
        {"description": "COMPRA IGUAL", "amount": -15},
        {"description": "COMPRA IGUAL", "amount": -15},  # data ausente
        {"description": "SUPERMERCADO", "amount": 30, "direction": "DEBIT"},
        {"description": "SUPERMERCADO", "amount": -30, "direction": "CREDIT"},
    ]
    r = agente_esquadrao_conta("PJ_SERVICOS", tx)
    assert not r["vazamentos"]
    assert r["total_mistura_pf_pj"] == 30
    assert not agente_esquadrao_conta("PF", tx)["mistura_pf_pj"]


def test_previsibilidade_e_premissas(entrada):
    r = executar_ciclo_completo("legacy", "legacy", **entrada)["previsibilidade"]
    assert r["ponto_equilibrio_mensal"] == 10000
    assert r["saldo_projetado_30d"] == 6400  # fixed costs never added twice
    r = executar_ciclo_completo("legacy", "legacy", **entrada, entradas_30d=100, saidas_30d=3000)["previsibilidade"]
    assert r["saldo_projetado_30d"] == -1900 and r["alerta_quebra_caixa"] is True
    assert "informadas" in r["premissas"]["saidas"]


@pytest.mark.parametrize("margem", [0.0, -0.1, 1.1, float("inf"), float("nan"), 1e-300])
def test_margem_invalida(margem):
    with pytest.raises(ValueError):
        agente_previsibilidade(1000, 100, margem, 100, 100)


def test_auditor_corrige_soma_e_bloqueia_frases_com_acento():
    relatorio = {"vazamentos": [{"valor": 10.5}, {"valor": 20.0}], "total_vazamentos": 3}
    auditoria = agente_auditor_global(relatorio, {}, {}, ["Compre a ação X", "Recomendo vender Bitcoin", "Revisar aluguel"])
    assert relatorio["total_vazamentos"] == 30.5
    assert auditoria["plano_aprovado"] == ["Revisar aluguel"]
    assert auditoria["status_auditoria"] == "AUDITADO_COM_CORRECOES"
    assert "não é auditoria independente" in auditoria["escopo"]


def test_transacao_invalida():
    for tx in [[{}], [{"amount": float("inf")}], [{"amount": -1, "description": "x"*513}], [{"amount": -1, "id": 123}]]:
        with pytest.raises(ValueError):
            agente_esquadrao_conta("PF", tx)


def test_calculo_stateless_e_id_ignorado(entrada, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    a = executar_ciclo_completo("cliente1", "conta1", **entrada)
    b = executar_ciclo_completo("cliente2", "conta2", **entrada)
    assert a == b
    assert not list(tmp_path.iterdir())
    texto = str(a)
    assert "000.000.000-00" not in texto
    assert "TESTE@EXAMPLE.INVALID" not in texto
