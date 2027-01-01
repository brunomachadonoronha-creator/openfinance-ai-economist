import pytest
from src.benchmarks import avaliar_semaforo, LIMITES


@pytest.mark.parametrize("perfil", list(LIMITES))
def test_exatos_limites(perfil):
    regras = LIMITES[perfil]
    for categoria, (verde, amarelo) in regras.items():
        receita = 10000
        for valor, status in (
            (receita * verde, "VERDE"),
            (receita * verde + 0.01, "AMARELO"),
            (receita * amarelo, "AMARELO"),
            (receita * amarelo + 0.01, "VERMELHO"),
        ):
            assert avaliar_semaforo(perfil, receita, {categoria: valor})[categoria]["status"] == status


def test_sem_dados_e_receita_zero():
    assert avaliar_semaforo("PF", 1000, {})["aluguel"]["status"] == "SEM_DADOS"
    assert avaliar_semaforo("PF", 1000, {"aluguel": 0})["aluguel"]["status"] == "VERDE"
    assert "erro" in avaliar_semaforo("PF", 0, {})


@pytest.mark.parametrize("receita", [-1, float("nan"), float("inf"), True, 10**13, "x"])
def test_receita_invalida(receita):
    with pytest.raises(ValueError):
        avaliar_semaforo("PF", receita, {})


@pytest.mark.parametrize("gastos", [{"aluguel": -1}, {"aluguel": float("nan")}, {"aluguel": float("inf")}, {"aluguel": True}])
def test_gastos_invalidos(gastos):
    with pytest.raises(ValueError):
        avaliar_semaforo("PF", 1000, gastos)


def test_perfil_invalido_nao_vira_pf():
    with pytest.raises(ValueError, match="Perfil inválido"):
        avaliar_semaforo("OUTRO", 1000, {})
