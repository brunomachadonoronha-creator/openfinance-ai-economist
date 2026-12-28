from typing import Dict, Any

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

def avaliar_semaforo(perfil: str, receita_mensal: float, gastos: Dict[str, float]) -> Dict[str, Any]:
    regras = LIMITES.get(perfil, LIMITES["PF"])
    resultado = {}
    if receita_mensal <= 0:
        return {"erro": "Receita mensal precisa ser maior que zero."}

    for item, (verde_max, amarelo_max) in regras.items():
        valor = gastos.get(item, 0.0)
        pct = valor / receita_mensal
        ideal_reais = receita_mensal * verde_max
        excesso = max(0.0, valor - ideal_reais)
        status = "VERDE" if pct <= verde_max else ("AMARELO" if pct <= amarelo_max else "VERMELHO")

        resultado[item] = {
            "status": status,
            "valor_atual": round(valor, 2),
            "percentual": round(pct * 100, 1),
            "limite_ideal_reais": round(ideal_reais, 2),
            "excesso_mensal": round(excesso, 2),
            "resumo_simples": (
                f"De cada R$ 100 que entram, R$ {round(pct * 100, 1)} vão para {item}. "
                + (f"Está R$ {round(excesso, 2)} acima do ideal." if excesso > 0 else "Dentro do limite seguro.")
            ),
        }
    return resultado
