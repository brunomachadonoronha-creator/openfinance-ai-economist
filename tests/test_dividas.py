import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from src.api import create_app
from src.recovery.dividas import Caso, analisar


def caso(*dividas, perfil="PF", renda=5000, gastos=()):
    return analisar(Caso(perfil=perfil, renda_mensal=renda, gastos=list(gastos), dividas=list(dividas)))


def divida(**k):
    return {"credor": "Banco A", "tipo": "pessoal", "saldo": 1000, "parcela": 100, **k}


def achado(r, trecho, n=0):
    return next((x for x in r["dividas"][n]["achados"] if trecho in x["titulo"]), None)


def test_teto_do_cartao():
    r = caso(divida(tipo="cartao", saldo=2600, valor_original=1000))
    assert achado(r, "teto")["valor"] == 600 and r["resumo"]["a_contestar"] == 600
    assert not caso(divida(tipo="cartao", saldo=2000, valor_original=1000))["dividas"][0]["achados"]


def test_cheque_especial_so_para_pf_e_mei():
    d = divida(tipo="cheque_especial", taxa_mes=10.0)
    assert achado(caso(d), "8%")["valor"] == 20 and caso(d)["resumo"]["a_contestar_por_mes"] == 20
    assert achado(caso(d, perfil="MEI"), "8%") and not achado(caso(d, perfil="PJ"), "8%")


def test_multa_e_comissao_nao_contam_duas_vezes():
    r = caso(divida(parcela_atrasada=500, dias_atraso=30, multa=50, juros_atraso=5, comissao_permanencia=40))
    assert achado(r, "Multa")["valor"] == 40 and achado(r, "Comissão")["valor"] == 55
    assert r["resumo"]["a_contestar"] == 55
    assert not caso(divida(parcela_atrasada=500, dias_atraso=30, multa=10, juros_atraso=5))["dividas"][0]["achados"]


def test_parcela_acima_da_taxa_do_contrato():
    # 10.000 em 24x a 2% ao mes: parcela correta 528,71
    certo = divida(valor_liberado=10000, parcelas_total=24, taxa_mes=2.0, parcela=528.71, saldo=10000)
    assert not caso(certo)["dividas"][0]["achados"]
    x = achado(caso({**certo, "parcela": 600}), "Parcela maior")
    assert x["grau"] == "conferir" and x["valor"] == pytest.approx((600 - 528.71) * 24, abs=0.3)


def test_taxa_embutida_e_quitacao():
    d = divida(valor_liberado=10000, parcelas_total=24, parcela=528.71, parcelas_restantes=12, valor_quitacao=6344.52, saldo=5600)
    r = caso(d)
    assert r["dividas"][0]["taxa_mes"] == 2.0 and r["dividas"][0]["taxa_calculada"]
    assert achado(r, "quitar")["valor"] == pytest.approx(6344.52 - 5591.24, abs=1)


def test_valores_sobrepostos_nao_se_somam():
    d = divida(valor_liberado=10000, parcelas_total=24, taxa_mes=2.0, parcela=600, saldo=10000, seguro=900)
    r = caso(d)
    assert r["resumo"]["a_conferir"] == achado(r, "Parcela maior")["valor"]


def test_poe_em_dia_o_urgente_e_ataca_o_juro_mais_caro():
    r = caso(divida(credor="Loja", tipo="outro", saldo=900, parcela=100, taxa_mes=1.0),
             divida(credor="Cartão", tipo="cartao", saldo=3000, parcela=450, taxa_mes=12.0),
             divida(credor="Carro", tipo="veiculo", saldo=8000, parcela=600, taxa_mes=1.5, dias_atraso=40),
             renda=3000, gastos=[{"nome": "Aluguel", "valor": 1500}, {"nome": "TV", "valor": 200, "posso_baixar_para": 50}])
    assert [o["credor"] for o in r["ordem"]] == ["Cartão", "Carro", "Loja"]
    assert r["urgencias"] == [{"credor": "Carro", "atrasado": None}]
    assert r["resumo"]["sobra_hoje"] == 150 and r["resumo"]["sobra_com_cortes"] == 300
    p = r["prazo"]
    assert p["com_plano"]["meses"] < p["como_hoje"]["meses"] and p["com_plano"]["juros"] < p["como_hoje"]["juros"]


def test_simulacao_confere_com_conta_simples():
    r = caso(divida(saldo=1000, parcela=100), renda=100)
    assert r["prazo"]["como_hoje"] == {"meses": 10, "juros": 0} and r["prazo"]["taxas_faltando"] == ["Banco A"]


def test_divida_que_nunca_acaba_e_mes_que_nao_fecha():
    r = caso(divida(tipo="cartao", saldo=5000, parcela=300, taxa_mes=14.0), renda=1000, gastos=[{"nome": "Casa", "valor": 900}])
    assert r["dividas"][0]["cresce_mesmo_pagando"] and r["prazo"]["como_hoje"] is None and r["prazo"]["com_plano"] is None
    assert r["prazo"]["maximo_para_parcelas"] == 100 and "renegociação" in r["ajuda"][0]["titulo"]
    assert "11.101" in caso(divida(parcela=2000), perfil="PJ", renda=100)["ajuda"][0]["base"]


def test_repetida_antiga_e_carta():
    d = divida(dias_atraso=2000, tarifa_abertura=300)
    r = caso(d, d)
    assert achado(r, "repetida", 1) and achado(r, "5 anos")
    assert "Peço a devolução da tarifa" in r["dividas"][0]["carta"] and "você" not in r["dividas"][0]["carta"].lower()
    assert "Súmula 565" in r["dividas"][0]["carta"] and caso(divida())["dividas"][0]["carta"] is None


def test_rotas_e_validacao():
    with TestClient(create_app({})) as c:
        assert c.get("/dividas").status_code == 200 and c.get("/dividas.js").status_code == 200
        corpo = {"perfil": "PF", "renda_mensal": 1000, "dividas": [divida()]}
        assert c.post("/dividas/analisar", json=corpo).json()["resumo"]["total_devido"] == 1000
        assert c.post("/dividas/analisar", json={**corpo, "dividas": []}).status_code == 422
    with pytest.raises(ValidationError):
        caso(divida(saldo=0))


def test_todo_achado_com_valor_tem_pedido_ao_credor():
    from src.recovery import dividas
    cheia = divida(tipo="veiculo", saldo=10000, parcela=600, valor_liberado=10000, parcelas_total=24, parcelas_restantes=20,
                   taxa_mes=2.0, taxa_media_mes=1.0, valor_quitacao=12000, dias_atraso=30, parcela_atrasada=600, multa=60,
                   juros_atraso=50, comissao_permanencia=10, seguro=1, tarifa_abertura=1, tarifa_cadastro=1, avaliacao_registro=1)
    achados = caso(cheia, cheia)["dividas"][1]["achados"]
    assert len(achados) == 11 and all(x["titulo"] in dividas.PEDIDOS for x in achados)
