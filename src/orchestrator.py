from typing import Dict, Any, List
from src.benchmarks import avaliar_semaforo
from src.memory import FinanceMemory

TERMOS_PESSOAIS_EM_PJ = ["SUPERMERCADO", "NETFLIX", "SPOTIFY", "ACADEMIA", "FARMACIA", "IFOOD", "ESCOLA"]
TERMOS_BLOQUEADOS_CVM = ["COMPRE A ACAO", "INVISTA NO FUNDO", "RECOMENDO COMPRAR BITCOIN"]

def agente_esquadrao_conta(account_tipo: str, transacoes: List[Dict[str, Any]]) -> Dict[str, Any]:
    vazamentos, mistura_pf_pj = [], []
    vistos = set()

    for tx in transacoes:
        desc = tx.get("description", "").upper()
        val = abs(float(tx.get("amount", 0)))

        chave = (desc[:18], round(val, 2))
        if chave in vistos:
            vazamentos.append({"tipo": "DUPLICIDADE", "desc": desc, "valor": val})
        vistos.add(chave)

        if any(k in desc for k in ["TARIFA", "CESTA", "SEGURO", "PRESTAMISTA", "CAPITALIZACAO"]):
            vazamentos.append({"tipo": "TARIFA_OU_SEGURO", "desc": desc, "valor": val})

        if account_tipo.startswith("PJ") and any(k in desc for k in TERMOS_PESSOAIS_EM_PJ):
            mistura_pf_pj.append({"desc": desc, "valor": val, "alerta": "Despesa pessoal paga pela conta PJ"})

    return {
        "vazamentos": vazamentos,
        "mistura_pf_pj": mistura_pf_pj,
        "total_vazamentos": round(sum(x["valor"] for x in vazamentos), 2),
        "total_mistura_pf_pj": round(sum(x["valor"] for x in mistura_pf_pj), 2),
    }

def agente_previsibilidade(saldo_atual: float, custos_fixos: float, margem_contrib_pct: float, entradas_30d: float, saidas_30d: float) -> Dict[str, Any]:
    ponto_equilibrio = (custos_fixos / margem_contrib_pct) if margem_contrib_pct > 0 else 0.0
    saldo_projetado_30d = saldo_atual + entradas_30d - saidas_30d
    return {
        "ponto_equilibrio_mensal": round(ponto_equilibrio, 2),
        "saldo_projetado_30d": round(saldo_projetado_30d, 2),
        "alerta_quebra_caixa": saldo_projetado_30d < 0,
    }

def agente_auditor_global(relatorio_esquadrao: Dict, semaforo: Dict, previsao: Dict, plano_master: List[str]) -> Dict[str, Any]:
    erros = []
    soma_real = round(sum(x["valor"] for x in relatorio_esquadrao["vazamentos"]), 2)
    if soma_real != relatorio_esquadrao["total_vazamentos"]:
        erros.append("Divergência na soma de vazamentos — corrigido.")
        relatorio_esquadrao["total_vazamentos"] = soma_real

    plano_limpo = []
    for acao in plano_master:
        if any(termo in acao.upper() for termo in TERMOS_BLOQUEADOS_CVM):
            erros.append("Recomendação de ativo bloqueada pela trava CVM.")
        else:
            plano_limpo.append(acao)

    return {
        "status_auditoria": "AUDITADO_E_APROVADO" if not erros else "AUDITADO_COM_CORRECOES",
        "correcoes_aplicadas": erros,
        "plano_aprovado": plano_limpo,
    }

def executar_ciclo_completo(
    client_id: str, account_id: str, perfil: str, saldo_atual: float,
    receita_mensal: float, gastos_principais: Dict[str, float],
    custos_fixos: float, margem_contrib_pct: float, transacoes: List[Dict[str, Any]]
) -> Dict[str, Any]:
    memory = FinanceMemory()
    esquadrao = agente_esquadrao_conta(perfil, transacoes)
    semaforo = avaliar_semaforo(perfil, receita_mensal, gastos_principais)
    previsao = agente_previsibilidade(saldo_atual, custos_fixos, margem_contrib_pct, receita_mensal, sum(gastos_principais.values()))

    plano = []
    if esquadrao["total_vazamentos"] > 0:
        plano.append(f"Estancar vazamentos (tarifas/duplicidades/seguros): economia de R$ {esquadrao['total_vazamentos']}/mês.")
    if esquadrao["total_mistura_pf_pj"] > 0:
        plano.append(f"Separar PF e PJ: R$ {esquadrao['total_mistura_pf_pj']} saíram da PJ para gastos pessoais.")
    if previsao["alerta_quebra_caixa"]:
        plano.append(f"ALERTA DE CAIXA: saldo previsto em 30 dias é R$ {previsao['saldo_projetado_30d']}.")
    for item, dados in semaforo.items():
        if isinstance(dados, dict) and dados["status"] == "VERMELHO":
            plano.append(f"Reduzir {item}: {dados['resumo_simples']}")

    auditoria = agente_auditor_global(esquadrao, semaforo, previsao, plano)
    for v in esquadrao["vazamentos"]:
        memory.save_alert(client_id, account_id, v["tipo"], v["desc"], v["valor"])

    resultado = {
        "perfil": perfil,
        "esquadrao": esquadrao,
        "semaforo": semaforo,
        "previsibilidade": previsao,
        "auditoria": auditoria,
    }
    memory.save_audit(client_id, auditoria["status_auditoria"], resultado)
    return resultado
