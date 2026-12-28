from typing import Dict, Any, List
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from src.orchestrator import executar_ciclo_completo
from src.benchmarks import avaliar_semaforo

app = FastAPI(
    title="Open Finance AI Economist API",
    description="API open source para diagnóstico financeiro PF/PJ, auditoria de vazamentos, confusão patrimonial e previsão de caixa.",
    version="0.1.0",
)

# Permite chamadas do seu site (Sinergia AI)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class AnaliseRequest(BaseModel):
    client_id: str = "cliente_01"
    account_id: str = "conta_01"
    perfil: str = "PJ_COMERCIO"  # PF, PJ_COMERCIO ou PJ_SERVICOS
    saldo_atual: float
    receita_mensal: float
    gastos_principais: Dict[str, float]
    custos_fixos: float
    margem_contrib_pct: float = 0.40
    transacoes: List[Dict[str, Any]] = []

@app.get("/health")
def health():
    return {"status": "ok", "service": "openfinance-ai-economist"}

@app.post("/analisar")
def analisar_financas(req: AnaliseRequest):
    """Roda o Esquadrão da Conta, Semáforo, Previsibilidade e Agente Auditor Global."""
    return executar_ciclo_completo(
        client_id=req.client_id,
        account_id=req.account_id,
        perfil=req.perfil,
        saldo_atual=req.saldo_atual,
        receita_mensal=req.receita_mensal,
        gastos_principais=req.gastos_principais,
        custos_fixos=req.custos_fixos,
        margem_contrib_pct=req.margem_contrib_pct,
        transacoes=req.transacoes,
    )

@app.post("/semaforo")
def checar_semaforo(perfil: str, receita_mensal: float, gastos: Dict[str, float]):
    """Avalia aluguel, folha, marketing e dívidas em semáforo Verde/Amarelo/Vermelho."""
    return avaliar_semaforo(perfil, receita_mensal, gastos)
