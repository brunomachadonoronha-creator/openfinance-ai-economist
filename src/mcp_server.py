from typing import Dict, Any, List
from mcp.server.mcpserver import MCPServer
from src.orchestrator import executar_ciclo_completo
from src.benchmarks import avaliar_semaforo

mcp = MCPServer("openfinance-ai-economist")

@mcp.tool()
def diagnostico_financeiro_completo(
    perfil: str,
    saldo_atual: float,
    receita_mensal: float,
    gastos_principais: Dict[str, float],
    custos_fixos: float,
    margem_contrib_pct: float = 0.40,
    transacoes: List[Dict[str, Any]] = [],
) -> Dict[str, Any]:
    """
    Executa auditoria financeira completa (PF ou PJ): detecta duplicidades, tarifas,
    seguros não reembolsáveis, confusão patrimonial (PF/PJ), ponto de equilíbrio,
    risco de quebra de caixa e valida tudo pelo Agente Auditor Global.
    """
    return executar_ciclo_completo(
        client_id="mcp_user",
        account_id="conta_principal",
        perfil=perfil,
        saldo_atual=saldo_atual,
        receita_mensal=receita_mensal,
        gastos_principais=gastos_principais,
        custos_fixos=custos_fixos,
        margem_contrib_pct=margem_contrib_pct,
        transacoes=transacoes,
    )

@mcp.tool()
def avaliar_parametros_mercado(
    perfil: str,
    receita_mensal: float,
    gastos: Dict[str, float],
) -> Dict[str, Any]:
    """
    Compara aluguel, folha, marketing e dívidas com parâmetros de mercado (PF, PJ_COMERCIO, PJ_SERVICOS)
    e retorna semáforo Verde/Amarelo/Vermelho em reais.
    """
    return avaliar_semaforo(perfil, receita_mensal, gastos)

if __name__ == "__main__":
    mcp.run()
