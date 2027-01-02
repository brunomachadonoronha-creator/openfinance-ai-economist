"""Stateless financial diagnostic. No I/O, external calls or implicit storage."""

from decimal import Decimal
import re
import unicodedata
from typing import Any

from src.benchmarks import avaliar_semaforo
from src.pii_masker import mascarar_pii
from src.validation import (
    moeda, validar_gastos, validar_margem, validar_numero,
    validar_perfil, validar_transacoes,
)

TERMOS_PESSOAIS_EM_PJ = ("SUPERMERCADO", "NETFLIX", "SPOTIFY", "ACADEMIA", "FARMACIA", "IFOOD", "ESCOLA")
TERMOS_TARIFAS = ("TARIFA", "CESTA", "SEGURO", "PRESTAMISTA", "CAPITALIZACAO")
# "Cesta básica" é compra de alimento, não a cesta de serviços do banco.
_NAO_E_TARIFA = re.compile(r"CESTAS? (?:BASICAS?|DE (?:NATAL|CAFE|ALIMENTOS?))(?![A-Z0-9])")
TERMOS_BLOQUEADOS_CVM = ("COMPRE A ACAO", "INVISTA NO FUNDO", "RECOMENDO COMPRAR BITCOIN")


def _normalizar(texto: str) -> str:
    sem_acentos = "".join(c for c in unicodedata.normalize("NFKD", texto)
                         if not unicodedata.combining(c))
    return " ".join(sem_acentos.upper().split())


def _contem(desc: str, termos: tuple[str, ...]) -> bool:
    """Palavra inteira (com ou sem plural): SEGURO não pode casar com PAGSEGURO."""
    return any(re.search(rf"(?<![A-Z0-9]){t}S?(?![A-Z0-9])", desc) for t in termos)


def _direcao(tx: dict[str, Any], valor: Decimal) -> str:
    # Explicit transaction direction takes precedence over its sign.
    tipo = _normalizar(tx.get("direction") or tx.get("type") or "")
    if tipo in {"CREDIT", "CREDITO", "ENTRADA", "REFUND", "ESTORNO"}:
        return "CREDITO"
    if tipo in {"DEBIT", "DEBITO", "SAIDA", "DESPESA", "PURCHASE"}:
        return "DEBITO"
    return "DEBITO" if valor < 0 else "CREDITO"


def _total(registros: list[dict[str, Any]]) -> float:
    return moeda(sum((Decimal(str(reg["valor"])) for reg in registros), Decimal("0")))


def agente_esquadrao_conta(account_tipo: str, transacoes: list[dict[str, Any]]) -> dict[str, Any]:
    perfil = validar_perfil(account_tipo)
    transacoes = validar_transacoes(transacoes)
    vazamentos: list[dict[str, Any]] = []
    mistura_pf_pj: list[dict[str, Any]] = []
    vistos_ids: set[str] = set()
    vistos_data: set[tuple] = set()

    for tx in transacoes:
        desc = _normalizar(tx["description"])
        valor = Decimal(str(tx["amount"]))
        direcao = _direcao(tx, valor)
        if direcao != "DEBITO" or valor == 0:
            continue  # credits/refunds are not expense leakage
        val = moeda(abs(valor))
        identificador = tx.get("id") or tx.get("transactionId")
        data = tx.get("date") or tx.get("transactionDateTime")
        # A repeated provider ID means duplicate source records, not another
        # confirmed debit. Keep it visible but do not inflate the estimated sum.
        # Different/missing IDs with matching full description, date and amount
        # can still indicate two separate, possibly duplicated charges.
        data_chave = (desc, data, direcao, val) if desc and data else None
        repetido_id = bool(identificador and identificador in vistos_ids)
        repetido_data = bool(data_chave and data_chave in vistos_data)
        if identificador:
            vistos_ids.add(identificador)
        if data_chave:
            vistos_data.add(data_chave)
        descricao = mascarar_pii(desc)
        if repetido_id or repetido_data:
            motivo = ("Registro repetido na origem; valor excluído da soma."
                      if repetido_id else "Possível cobrança duplicada de descrição, data e valor.")
            vazamentos.append({"tipo": "DUPLICIDADE", "desc": descricao,
                               "valor": 0.0 if repetido_id else val,
                               "valor_lancamento": val, "suspeita": True, "motivo": motivo})
            continue  # same row is not counted twice as duplicate and fee/PF-PJ
        if _contem(_NAO_E_TARIFA.sub(" ", desc), TERMOS_TARIFAS):
            vazamentos.append({"tipo": "TARIFA_OU_SEGURO", "desc": descricao, "valor": val,
                               "suspeita": True, "motivo": "Revisar contrato e necessidade da cobrança."})
        if perfil.startswith("PJ") and _contem(desc, TERMOS_PESSOAIS_EM_PJ):
            mistura_pf_pj.append({"desc": descricao, "valor": val,
                                   "alerta": "Possível despesa pessoal paga pela conta PJ; revisar finalidade."})
    return {
        "vazamentos": vazamentos,
        "mistura_pf_pj": mistura_pf_pj,
        "total_vazamentos": _total(vazamentos),
        "total_mistura_pf_pj": _total(mistura_pf_pj),
        "observacao": "Valores são indícios para revisão, não economias confirmadas. Os dois grupos podem se sobrepor.",
    }


def agente_previsibilidade(saldo_atual: float, custos_fixos: float, margem_contrib_pct: float,
                           entradas_30d: float, saidas_30d: float) -> dict[str, Any]:
    saldo = Decimal(str(validar_numero(saldo_atual, "Saldo", minimo=None)))
    custos = Decimal(str(validar_numero(custos_fixos, "Custos fixos")))
    margem = Decimal(str(validar_margem(margem_contrib_pct)))
    entradas = Decimal(str(validar_numero(entradas_30d, "Entradas em 30 dias")))
    saidas = Decimal(str(validar_numero(saidas_30d, "Saídas em 30 dias")))
    ponto = custos / margem
    if ponto > Decimal('1000000000000'):
        raise ValueError('Ponto de equilíbrio fora do intervalo calculável; revise a margem.')
    projetado = saldo + entradas - saidas
    return {
        "ponto_equilibrio_mensal": moeda(ponto),
        "saldo_projetado_30d": moeda(projetado),
        "alerta_quebra_caixa": moeda(projetado) < 0,
        "entradas_30d": moeda(entradas),
        "saidas_30d": moeda(saidas),
    }


def agente_auditor_global(relatorio_esquadrao: dict, semaforo: dict, previsao: dict,
                           plano_master: list[str]) -> dict[str, Any]:
    erros = []
    soma_real = _total(relatorio_esquadrao["vazamentos"])
    if soma_real != relatorio_esquadrao["total_vazamentos"]:
        erros.append("Divergência na soma de vazamentos corrigida.")
        relatorio_esquadrao["total_vazamentos"] = soma_real
    plano_limpo = []
    # Limited lexical safeguard; the generator itself only emits budgeting steps.
    recomendacao_ativo = re.compile(
        r"\b(?:COMPRE|COMPRAR|VENDA|VENDER|INVISTA|INVESTIR|ADQUIRA|APLIQUE)\b.{0,35}"
        r"\b(?:ACAO|ACOES|FUNDO|FUNDOS|BITCOIN|CRIPTOMOEDA|TITULO|TITULOS|ATIVO|ATIVOS|ETF)\b"
    )
    for acao in plano_master:
        normalizado = _normalizar(acao)
        if any(termo in normalizado for termo in TERMOS_BLOQUEADOS_CVM) or recomendacao_ativo.search(normalizado):
            erros.append("Possível recomendação de ativo bloqueada pela salvaguarda.")
        else:
            plano_limpo.append(acao)
    return {
        "status_auditoria": "AUDITADO_E_APROVADO" if not erros else "AUDITADO_COM_CORRECOES",
        "correcoes_aplicadas": erros,
        "plano_aprovado": plano_limpo,
        "escopo": "Verificação interna de cálculos e filtro limitado; não é auditoria independente nem garantia regulatória.",
    }


def executar_ciclo_completo(
    client_id: str, account_id: str, perfil: str, saldo_atual: float,
    receita_mensal: float, gastos_principais: dict[str, float],
    custos_fixos: float, margem_contrib_pct: float, transacoes: list[dict[str, Any]] | None,
    entradas_30d: float | None = None, saidas_30d: float | None = None,
) -> dict[str, Any]:
    """Pure calculation. Legacy client/account IDs are accepted but ignored.

    No database, network calls, logs or bank integration. Explicit local storage,
    if desired, is a separate action under the caller's responsibility.
    """
    perfil = validar_perfil(perfil)
    gastos = validar_gastos(gastos_principais)
    receita = validar_numero(receita_mensal, "Receita mensal")
    esquadrao = agente_esquadrao_conta(perfil, [] if transacoes is None else transacoes)
    semaforo = avaliar_semaforo(perfil, receita, gastos)
    # Defaults assume that the supplied expenses include fixed costs already.
    gastos_total = sum((Decimal(str(v)) for v in gastos.values()), Decimal("0"))
    previsao = agente_previsibilidade(
        saldo_atual, custos_fixos, margem_contrib_pct,
        receita if entradas_30d is None else entradas_30d,
        float(gastos_total) if saidas_30d is None else saidas_30d,
    )
    previsao["premissas"] = {
        "entradas": "receita_mensal" if entradas_30d is None else "entradas_30d informadas",
        "saidas": "soma de gastos_principais; deve incluir custos fixos" if saidas_30d is None else "saidas_30d informadas",
        "aviso": "Projeção simplificada; não inclui automaticamente sazonalidade ou vencimentos não informados.",
    }
    plano = []
    if esquadrao["total_vazamentos"] > 0:
        plano.append(f"Revisar possíveis vazamentos: R$ {esquadrao['total_vazamentos']} em lançamentos sinalizados.")
    if esquadrao["total_mistura_pf_pj"] > 0:
        plano.append(f"Revisar separação PF/PJ: R$ {esquadrao['total_mistura_pf_pj']} em possíveis despesas pessoais.")
    if previsao["alerta_quebra_caixa"]:
        plano.append(f"ALERTA DE CAIXA: saldo previsto em 30 dias é R$ {previsao['saldo_projetado_30d']}.")
    for item, dados in semaforo.items():
        if isinstance(dados, dict) and dados.get("status") == "VERMELHO":
            plano.append(f"Revisar {item}: {dados['resumo_simples']}")
    auditoria = agente_auditor_global(esquadrao, semaforo, previsao, plano)
    return {"perfil": perfil, "esquadrao": esquadrao, "semaforo": semaforo,
            "previsibilidade": previsao, "auditoria": auditoria}
