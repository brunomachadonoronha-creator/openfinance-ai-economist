"""Bounded, reusable input validation for the REST and MCP entry points."""

from decimal import Decimal, ROUND_HALF_UP
from math import isfinite
from typing import Annotated, Any, Literal, Mapping

from pydantic import Field

Perfil = Literal["PF", "PJ_COMERCIO", "PJ_SERVICOS"]
PERFIS = frozenset(("PF", "PJ_COMERCIO", "PJ_SERVICOS"))
MAX_MONETARY_VALUE = 10**12
MAX_CATEGORIES = 64
MAX_TRANSACTIONS = 2000
MAX_DESCRIPTION = 512

# Shared strict JSON schemas for both network-facing and local protocol tools.
Money = Annotated[float, Field(strict=True, ge=0, le=MAX_MONETARY_VALUE, allow_inf_nan=False)]
SignedMoney = Annotated[float, Field(strict=True, ge=-MAX_MONETARY_VALUE, le=MAX_MONETARY_VALUE, allow_inf_nan=False)]
Margin = Annotated[float, Field(strict=True, gt=0, le=1, allow_inf_nan=False)]
Gastos = Annotated[dict[str, Money], Field(max_length=MAX_CATEGORIES)]
Transactions = Annotated[list[dict[str, Any]], Field(max_length=MAX_TRANSACTIONS)]



def validar_perfil(perfil: str) -> Perfil:
    if not isinstance(perfil, str) or perfil not in PERFIS:
        raise ValueError("Perfil inválido: use PF, PJ_COMERCIO ou PJ_SERVICOS.")
    return perfil  # type: ignore[return-value]


def validar_numero(valor: Any, nome: str, *, minimo: float | None = 0,
                   maximo: float = MAX_MONETARY_VALUE) -> float:
    if isinstance(valor, bool):
        raise ValueError(f"{nome} deve ser um número finito.")
    try:
        numero = float(valor)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{nome} deve ser um número finito.") from None
    if not isfinite(numero):
        raise ValueError(f"{nome} deve ser um número finito.")
    if abs(numero) > maximo or (minimo is not None and numero < minimo):
        raise ValueError(f"{nome} está fora do intervalo permitido.")
    return numero


def validar_margem(valor: Any) -> float:
    margem = validar_numero(valor, "Margem de contribuição", maximo=1)
    if margem <= 0:
        raise ValueError("Margem de contribuição deve ser uma fração maior que 0 e menor ou igual a 1.")
    return margem


def validar_gastos(gastos: Mapping[str, Any]) -> dict[str, float]:
    if not isinstance(gastos, Mapping) or len(gastos) > MAX_CATEGORIES:
        raise ValueError(f"Gastos devem conter até {MAX_CATEGORIES} categorias.")
    resultado = {}
    for chave, valor in gastos.items():
        if not isinstance(chave, str) or not chave.strip() or len(chave) > 64:
            raise ValueError("Categoria de gasto inválida.")
        resultado[chave] = validar_numero(valor, "Gasto")
    if sum(Decimal(str(v)) for v in resultado.values()) > MAX_MONETARY_VALUE:
        raise ValueError("Total de gastos está fora do intervalo permitido.")
    return resultado


def validar_transacoes(transacoes: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    if transacoes is None:
        return []
    if not isinstance(transacoes, list) or len(transacoes) > MAX_TRANSACTIONS:
        raise ValueError(f"Informe até {MAX_TRANSACTIONS} transações.")
    resultado = []
    for tx in transacoes:
        if not isinstance(tx, dict) or "amount" not in tx:
            raise ValueError("Cada transação deve conter amount.")
        desc = tx.get("description", "")
        if not isinstance(desc, str) or len(desc) > MAX_DESCRIPTION:
            raise ValueError("Descrição de transação inválida ou longa demais.")
        # Keep only fields used by the heuristics; discard account/payment metadata.
        campos = {"description": desc, "amount": validar_numero(tx["amount"], "Valor da transação", minimo=None)}
        for chave in ("id", "transactionId", "date", "transactionDateTime", "type", "direction"):
            valor = tx.get(chave)
            if valor is not None:
                if not isinstance(valor, str) or len(valor) > 128:
                    raise ValueError("Identificador, data ou direção de transação inválida.")
                campos[chave] = valor
        resultado.append(campos)
    return resultado


def moeda(valor: Decimal | int | float) -> float:
    return float(Decimal(str(valor)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
