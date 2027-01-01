"""MCP stdio server for local, read-only calculations."""

from typing import Any
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from src.orchestrator import executar_ciclo_completo
from src.benchmarks import avaliar_semaforo
from src.recovery.engine import build_plan, check_in
from src.recovery.models import CheckIn, RecoveryInput
from src.validation import Gastos, Margin, Money, Perfil, SignedMoney, Transactions

mcp = FastMCP("openfinance-ai-economist")

# Both exposed tools are now pure calculations. Optional local persistence and
# direct Pluggy access are separate modules and are not called by either tool.
@mcp.tool(annotations=ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
))
def diagnostico_financeiro_completo(
    perfil: Perfil,
    saldo_atual: SignedMoney,
    receita_mensal: Money,
    gastos_principais: Gastos,
    custos_fixos: Money,
    margem_contrib_pct: Margin = 0.40,
    transacoes: Transactions | None = None,
    entradas_30d: Money | None = None,
    saidas_30d: Money | None = None,
) -> dict[str, Any]:
    """Calcula diagnóstico PF/PJ, indícios de vazamentos, mistura patrimonial,
    ponto de equilíbrio e projeção de caixa usando apenas os dados fornecidos.
    Não grava dados, não consulta bancos nem executa transações.
    Use exemplos sintéticos ou dados minimizados, sem identificadores pessoais.
    """
    return executar_ciclo_completo(
        client_id="", account_id="", perfil=perfil, saldo_atual=saldo_atual,
        receita_mensal=receita_mensal, gastos_principais=gastos_principais,
        custos_fixos=custos_fixos, margem_contrib_pct=margem_contrib_pct,
        transacoes=transacoes, entradas_30d=entradas_30d, saidas_30d=saidas_30d,
    )


@mcp.tool(annotations=ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
))
def avaliar_parametros_mercado(
    perfil: Perfil, receita_mensal: Money, gastos: Gastos,
) -> dict[str, Any]:
    """Compara gastos com referências locais ilustrativas para PF, PJ_COMERCIO
    e PJ_SERVICOS. Não consulta mercado ao vivo, não grava nem altera dados.
    """
    return avaliar_semaforo(perfil, receita_mensal, gastos)


@mcp.tool(annotations=ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False,
))
def planejar_reestruturacao_financeira(case: RecoveryInput) -> dict[str, Any]:
    """Cria plano de recuperação 30/60/90 dias, despesa, empréstimos e consórcios
    com premissas explícitas. Apenas calcula com os dados informados; não grava,
    consulta banco, contrata, cancela nem envia notificações.
    """
    return build_plan(case)


@mcp.tool(annotations=ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False,
))
def acompanhar_reestruturacao_financeira(check: CheckIn) -> dict[str, Any]:
    """Recalcula o plano, registra no resultado o progresso informado e gera
    prévias de alertas. Não grava, consulta banco nem envia mensagens.
    """
    return check_in(check)


if __name__ == "__main__":
    mcp.run(transport="stdio")
