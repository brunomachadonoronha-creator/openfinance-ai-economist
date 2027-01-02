import pytest
from fastapi.testclient import TestClient

from src.api import create_app
from src.benchmarks import avaliar_semaforo
from src.orchestrator import agente_esquadrao_conta


@pytest.mark.parametrize("descricao,tarifa", [
    ("CESTA BÁSICA FUNCIONÁRIOS", False), ("PAGSEGURO *LOJA", False), ("Cesta de Natal", False),
    ("CESTA DE SERVIÇOS", True), ("TARIFAS BANCÁRIAS", True), ("SEGURO PRESTAMISTA", True), ("TARIFA_PACOTE", True),
])
def test_tarifa_so_com_palavra_inteira(descricao, tarifa):
    r = agente_esquadrao_conta("PJ_COMERCIO", [{"description": descricao, "amount": -10}])
    assert bool(r["vazamentos"]) is tarifa


def test_autoescola_nao_e_escola():
    r = agente_esquadrao_conta("PJ_SERVICOS", [{"description": "AUTOESCOLA CENTRAL", "amount": -10}, {"description": "ESCOLA X", "amount": -10}])
    assert r["total_mistura_pf_pj"] == 10


def test_categoria_com_acento_ou_maiuscula():
    r = avaliar_semaforo("PF", 1000, {"Aluguel": 200, "ALUGUEL": 100, "Dívidas": 500, "Fixas essenciais": 100})
    assert r["aluguel"]["valor_atual"] == 300
    assert r["dividas"]["status"] == "VERMELHO" and r["fixas_essenciais"]["status"] == "VERDE"


def _respostas(env, ips):
    corpo = {"perfil": "PF", "receita_mensal": 1000, "gastos": {"aluguel": 100}}
    with TestClient(create_app({"FINANCE_REQUESTS_PER_MINUTE": "1", **env})) as c:
        return [c.post("/semaforo", json=corpo, headers={"CF-Connecting-IP": ip}).status_code for ip in ips]


def test_limite_por_visitante_atras_do_proxy():
    assert _respostas({"RENDER": "true"}, ["198.51.100.1", "198.51.100.2", "198.51.100.1"]) == [200, 200, 429]
    assert _respostas({"RENDER": "true"}, ["lixo", "outro lixo"]) == [200, 429]


def test_cabecalho_ignorado_fora_do_proxy():
    assert _respostas({}, ["198.51.100.1", "198.51.100.2"]) == [200, 429]
