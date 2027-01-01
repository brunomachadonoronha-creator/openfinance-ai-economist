import pytest


@pytest.fixture
def entrada():
    return {
        "perfil": "PJ_COMERCIO",
        "saldo_atual": 1000.0,
        "receita_mensal": 10000.0,
        "gastos_principais": {"aluguel": 1000.0, "folha": 3000.0, "marketing": 600.0},
        "custos_fixos": 4000.0,
        "margem_contrib_pct": 0.4,
        "transacoes": [
            {"id": "tx-ficticia-1", "description": "TARIFA BANCO 000.000.000-00",
             "amount": -50.0, "date": "2026-12-01"},
            {"description": "SUPERMERCADO teste@example.invalid", "amount": -25.0, "date": "2026-12-02"},
        ],
    }
