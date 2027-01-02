"""Illustrative, local budgeting heuristics; not market feeds or financial advice."""

from decimal import Decimal
import unicodedata
from typing import Any

from src.validation import moeda, validar_gastos, validar_numero, validar_perfil


LIMITES = {
    "PF": {
        "aluguel": (0.30, 0.35),
        "dividas": (0.20, 0.30),
        "fixas_essenciais": (0.60, 0.75),
    },
    "PJ_COMERCIO": {
        "aluguel": (0.10, 0.15),
        "marketing": (0.05, 0.12),
        "folha": (0.25, 0.35),
        "dividas": (0.10, 0.20),
    },
    "PJ_SERVICOS": {
        "aluguel": (0.05, 0.15),
        "marketing": (0.05, 0.12),
        "folha": (0.40, 0.50),
        "dividas": (0.10, 0.20),
    },
}


def _categoria(nome: str) -> str:
    """ "Dívidas", "DIVIDAS" e "dividas" são a mesma categoria."""
    sem_acentos = "".join(c for c in unicodedata.normalize("NFKD", nome) if not unicodedata.combining(c))
    return "_".join(sem_acentos.casefold().replace("-", " ").replace("_", " ").split())


def avaliar_semaforo(perfil: str, receita_mensal: float, gastos: dict[str, float]) -> dict[str, Any]:
    regras = LIMITES[validar_perfil(perfil)]
    receita = Decimal(str(validar_numero(receita_mensal, "Receita mensal")))
    informados: dict[str, Decimal] = {}
    for nome, valor in validar_gastos(gastos).items():
        chave = _categoria(nome)
        informados[chave] = informados.get(chave, Decimal("0")) + Decimal(str(valor))
    if receita == 0:
        return {"erro": "Receita mensal igual a zero: percentual não calculável."}
    resultado = {}
    for item, (verde_max, amarelo_max) in regras.items():
        # Missing input is unknown, not a verified zero expense.
        if item not in informados:
            resultado[item] = {"status": "SEM_DADOS", "resumo_simples": "Gasto não informado."}
            continue
        valor = informados[item]
        pct = valor / receita
        ideal = receita * Decimal(str(verde_max))
        excesso = max(Decimal("0"), valor - ideal)
        status = (
            "VERDE" if pct <= Decimal(str(verde_max))
            else "AMARELO" if pct <= Decimal(str(amarelo_max))
            else "VERMELHO"
        )
        percentual = float(round(pct * 100, 1))
        resultado[item] = {
            "status": status,
            "valor_atual": moeda(valor),
            "percentual": percentual,
            "limite_ideal_reais": moeda(ideal),
            "excesso_mensal": moeda(excesso),
            "resumo_simples": (
                f"De cada R$ 100 que entram, R$ {percentual} vão para {item}. "
                + (f"Está R$ {moeda(excesso)} acima do parâmetro de referência."
                   if excesso > 0 else "Dentro do parâmetro de referência.")
            ),
        }
    return resultado
