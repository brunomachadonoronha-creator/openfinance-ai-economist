"""Revisao de dividas de pessoas e empresas: cobrancas a contestar, excessos e ordem de pagamento.

Calculo sem gravacao e sem chamadas externas. Aponta indicios com a regra usada; nao e parecer juridico.
"""
from decimal import Decimal
from typing import Annotated, Any, Literal
from pydantic import Field, model_validator
from src.pii_masker import mascarar_pii
from src.recovery.engine import estimated_effective_rate
from src.recovery.models import Label, Months, PaymentOffer, StrictModel
from src.validation import Money, moeda

Taxa = Annotated[float, Field(strict=True, gt=0, le=100, allow_inf_nan=False)]  # % ao mes
Tipo = Literal["cartao", "cheque_especial", "consignado", "pessoal", "veiculo", "imovel",
               "capital_giro", "imposto", "conta_essencial", "fornecedor", "outro"]
BANCARIAS = {"cartao", "cheque_especial", "consignado", "pessoal", "veiculo", "imovel", "capital_giro"}
COM_GARANTIA = {"veiculo", "imovel"}
FORA_DA_REPACTUACAO = {"imovel", "imposto"}
FOLGA_CONTA = Decimal("1.02")  # diferenca de ate 2% pode ser arredondamento ou dias do primeiro vencimento
MINIMO_EXISTENCIAL = 600
MAX_MESES = 600
# O que escrever ao credor em cada achado, na voz de quem deve.
PEDIDOS = {
    "Juros do cartão acima do teto": "Peço o recálculo da dívida pelo teto legal de juros e encargos.",
    "Juros do cheque especial acima de 8% ao mês": "Peço a devolução dos juros cobrados acima de 8% ao mês.",
    "Multa por atraso acima de 2%": "Peço a redução da multa para 2% da parcela em atraso.",
    "Juros de atraso acima de 1% ao mês": "Peço a memória de cálculo dos juros de atraso e a retirada do que passar do limite.",
    "Comissão de permanência junto com multa ou juros": "Peço a retirada da multa e dos juros de atraso cobrados junto com a comissão de permanência.",
    "Tarifa de abertura de crédito ou de emissão de carnê": "Peço a devolução da tarifa e dos juros cobrados sobre ela.",
    "Tarifa de cadastro": "Peço a comprovação de que a tarifa foi cobrada no início do relacionamento ou a sua devolução.",
    "Seguro embutido no contrato": "Peço a comprovação de que pude escolher a seguradora ou recusar o seguro. Sem ela, peço o cancelamento e a devolução.",
    "Avaliação do bem ou registro do contrato": "Peço o laudo de avaliação e o comprovante do registro. Sem eles, peço a devolução.",
    "Parcela maior que a taxa do contrato": "Peço a explicação da diferença entre a parcela cobrada e a taxa contratada, com cada valor incluído no financiamento.",
    "Juros bem acima da média do mercado": "Peço a redução da taxa para um valor próximo da média divulgada pelo Banco Central.",
    "Desconto pequeno para quitar antes": "Peço o cálculo da quitação com a redução proporcional dos juros futuros.",
    "Parece a mesma dívida repetida": "Peço a confirmação de que não há cobrança repetida do mesmo contrato.",
}


class Divida(StrictModel):
    credor: Label
    tipo: Tipo
    saldo: Money
    parcela: Money = 0
    parcelas_restantes: Months | None = None
    taxa_mes: Taxa | None = None
    taxa_media_mes: Taxa | None = None
    dias_atraso: Annotated[int, Field(strict=True, ge=0, le=36500)] = 0
    valor_liberado: Money | None = None
    parcelas_total: Months | None = None
    valor_original: Money | None = None
    valor_quitacao: Money | None = None
    parcela_atrasada: Money | None = None
    multa: Money = 0
    juros_atraso: Money = 0
    comissao_permanencia: Money = 0
    seguro: Money = 0
    tarifa_abertura: Money = 0
    tarifa_cadastro: Money = 0
    avaliacao_registro: Money = 0

    @model_validator(mode="after")
    def conferir(self):
        if self.saldo <= 0:
            raise ValueError("Informe quanto falta pagar em cada dívida.")
        return self


class Gasto(StrictModel):
    nome: Label
    valor: Money
    posso_baixar_para: Money | None = None

    @model_validator(mode="after")
    def conferir(self):
        if self.posso_baixar_para is not None and self.posso_baixar_para > self.valor:
            raise ValueError("O valor reduzido não pode ser maior que o gasto atual.")
        return self


class Caso(StrictModel):
    perfil: Literal["PF", "MEI", "PJ"]
    renda_mensal: Money
    gastos: Annotated[list[Gasto], Field(max_length=60)] = Field(default_factory=list)
    dividas: Annotated[list[Divida], Field(min_length=1, max_length=40)]


def _d(valor) -> Decimal:
    return Decimal(str(valor))


def _reais(valor) -> str:
    return "R$ " + f"{moeda(valor):,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _pct(valor) -> str:
    return f"{valor:.2f}".replace(".", ",") + "%"


def _prestacao(valor: float, taxa: float, meses: int) -> float:
    i = taxa / 100
    return valor * i / (1 - (1 + i) ** -meses)


def _valor_hoje(parcela: float, taxa: float, meses: int) -> float:
    i = taxa / 100
    return parcela * (1 - (1 + i) ** -meses) / i


def taxa_embutida(d: Divida) -> float | None:
    """Taxa mensal que o valor recebido e as parcelas realmente cobram."""
    if not (d.valor_liberado and d.parcela and d.parcelas_total):
        return None
    return estimated_effective_rate(PaymentOffer(
        label="x", net_credit=d.valor_liberado, monthly_payment=d.parcela, months=d.parcelas_total
    ))["estimated_monthly_pct"]


def _achado(grau, grupo, titulo, explicacao, fazer, base, valor=None, mensal=False):
    return {"grau": grau, "grupo": grupo, "titulo": titulo, "explicacao": explicacao, "o_que_fazer": fazer,
            "base": base, "valor": moeda(valor) if valor else None, "por_mes": mensal}


def revisar_divida(d: Divida, perfil: str) -> list[dict[str, Any]]:
    a: list[dict[str, Any]] = []
    protegido = perfil in ("PF", "MEI")
    banco = d.tipo in BANCARIAS
    embutida = taxa_embutida(d)

    if d.tipo == "cartao" and d.valor_original and _d(d.saldo) > 2 * _d(d.valor_original):
        a.append(_achado("contestar", "teto", "Juros do cartão acima do teto",
            f"A dívida começou em {_reais(d.valor_original)}. Juros e encargos podem no máximo dobrar esse valor, "
            f"ou seja, {_reais(2 * d.valor_original)}.",
            "Peça o recálculo pelo teto. Se houve compras novas depois, separe-as antes de comparar.",
            "Lei 14.690/2023 e Resolução CMN 5.112/2023, para dívidas a partir de 3/1/2024",
            _d(d.saldo) - 2 * _d(d.valor_original)))
    if d.tipo == "cheque_especial" and protegido and d.taxa_mes and d.taxa_mes > 8:
        a.append(_achado("contestar", "mensal", "Juros do cheque especial acima de 8% ao mês",
            f"A taxa informada é {_pct(d.taxa_mes)} ao mês.",
            "Peça a devolução do que passou de 8% e troque essa dívida por uma mais barata.",
            "Resolução CMN 4.765/2019, art. 3º, para pessoa física e MEI",
            _d(d.saldo) * _d(d.taxa_mes - 8) / 100, True))
    if protegido and d.multa and d.parcela_atrasada and _d(d.multa) > _d(d.parcela_atrasada) * Decimal("0.02") + Decimal("0.01"):
        a.append(_achado("contestar", "atraso", "Multa por atraso acima de 2%",
            f"Sobre {_reais(d.parcela_atrasada)} em atraso, a multa máxima é {_reais(_d(d.parcela_atrasada) * Decimal('0.02'))}.",
            "Peça a correção da multa.", "Código de Defesa do Consumidor, art. 52, § 1º",
            _d(d.multa) - _d(d.parcela_atrasada) * Decimal("0.02")))
    if banco and d.juros_atraso and d.parcela_atrasada and d.dias_atraso:
        limite = _d(d.parcela_atrasada) * _d(d.dias_atraso) / 3000
        if _d(d.juros_atraso) > limite + Decimal("0.01"):
            a.append(_achado("conferir", "atraso", "Juros de atraso acima de 1% ao mês",
                f"Em {d.dias_atraso} dias, 1% ao mês daria {_reais(limite)}.",
                "Peça a memória de cálculo. O banco pode somar os juros normais do contrato no período.",
                "Súmula 379 do STJ", _d(d.juros_atraso) - limite))
    if d.comissao_permanencia and (d.multa or d.juros_atraso):
        a.append(_achado("contestar", "atraso", "Comissão de permanência junto com multa ou juros",
            "Quando há comissão de permanência, o banco não pode cobrar também multa e juros de atraso.",
            "Peça a retirada da multa e dos juros de atraso.", "Súmula 472 do STJ", _d(d.multa) + _d(d.juros_atraso)))
    if banco and protegido and d.tarifa_abertura:
        a.append(_achado("contestar", "tarifas", "Tarifa de abertura de crédito ou de emissão de carnê",
            "Essas tarifas não valem em contratos bancários assinados depois de 30/4/2008.",
            "Peça a devolução do valor e dos juros cobrados sobre ele.", "Súmula 565 do STJ", d.tarifa_abertura))
    if banco and d.tarifa_cadastro:
        a.append(_achado("conferir", "tarifas", "Tarifa de cadastro",
            "Só pode ser cobrada uma vez, no início do relacionamento com o banco.",
            "Se você já era cliente, peça a devolução.", "Súmula 566 do STJ", d.tarifa_cadastro))
    if banco and d.seguro:
        a.append(_achado("conferir", "tarifas", "Seguro embutido no contrato",
            "O banco não pode obrigar você a contratar seguro com ele ou com a seguradora que ele indicar.",
            "Se não teve escolha, peça o cancelamento e a devolução.", "Tema 972 do STJ", d.seguro))
    if banco and d.avaliacao_registro:
        a.append(_achado("conferir", "tarifas", "Avaliação do bem ou registro do contrato",
            "A cobrança só vale se o serviço foi feito de verdade e sem preço exagerado.",
            "Peça o laudo de avaliação e o comprovante do registro.", "Tema 958 do STJ", d.avaliacao_registro))

    if d.valor_liberado and d.parcela and d.parcelas_total:
        if _d(d.parcela) * d.parcelas_total < _d(d.valor_liberado):
            a.append(_achado("conferir", "dados", "As parcelas não cobrem o valor recebido",
                "A soma das parcelas ficou menor que o valor que você recebeu.",
                "Confira o valor da parcela e a quantidade informada.", "Conferência da conta"))
        elif d.taxa_mes:
            certa = _prestacao(d.valor_liberado, d.taxa_mes, d.parcelas_total)
            if _d(d.parcela) > _d(certa) * FOLGA_CONTA:
                real = f" Na prática, a taxa é {_pct(embutida)} ao mês." if embutida else ""
                a.append(_achado("conferir", "parcela", "Parcela maior que a taxa do contrato",
                    f"Com {_pct(d.taxa_mes)} ao mês, a parcela seria {_reais(certa)}, e não {_reais(d.parcela)}.{real}",
                    "Peça a planilha do contrato. A diferença pode ser IOF, seguro ou tarifa financiada, e isso precisa estar escrito.",
                    "Código de Defesa do Consumidor, art. 52 (informação de juros e acréscimos)" if protegido else "Conferência da conta do contrato",
                    (_d(d.parcela) - _d(certa)) * d.parcelas_total))
    taxa = d.taxa_mes or embutida
    if d.taxa_media_mes and taxa and taxa > 1.5 * d.taxa_media_mes:
        a.append(_achado("conferir", "taxa", "Juros bem acima da média do mercado",
            f"Você paga {_pct(taxa)} ao mês e a média informada é {_pct(d.taxa_media_mes)}.",
            "Use a média do Banco Central para pedir redução ou levar a dívida para outro banco.",
            "REsp 1.061.530 do STJ. Não existe limite fixo: cada caso é analisado"))
    if d.valor_quitacao and d.parcela and d.parcelas_restantes and taxa:
        justo = _valor_hoje(d.parcela, taxa, d.parcelas_restantes)
        if _d(d.valor_quitacao) > _d(justo) * FOLGA_CONTA:
            a.append(_achado("conferir", "quitacao", "Desconto pequeno para quitar antes",
                f"Tirando os juros futuros, a quitação ficaria perto de {_reais(justo)}. Pediram {_reais(d.valor_quitacao)}.",
                "Peça o cálculo da quitação com a redução dos juros.",
                "Código de Defesa do Consumidor, art. 52, § 2º" if protegido else "Conferência da conta do contrato",
                _d(d.valor_quitacao) - _d(justo)))
    if d.dias_atraso > 5 * 365:
        a.append(_achado("conferir", "prazo", "Dívida vencida há mais de 5 anos",
            "O nome não pode continuar negativado por ela, e a cobrança na Justiça pode ter perdido o prazo.",
            "Antes de pagar ou assinar acordo, confirme com um advogado ou a Defensoria: um acordo pode reabrir o prazo.",
            "Código de Defesa do Consumidor, art. 43, § 1º, e Código Civil, art. 206, § 5º"))
    return a


def _somar(achados) -> tuple[Decimal, Decimal]:
    """Totais por divida sem contar o mesmo dinheiro duas vezes."""
    contestar = {}
    for x in achados:
        if x["grau"] == "contestar" and x["valor"] and not x["por_mes"]:
            # Comissao de permanencia ja inclui a multa inteira.
            contestar[x["grupo"]] = max(contestar.get(x["grupo"], Decimal(0)), _d(x["valor"]))
    conferir: dict[str, Decimal] = {}
    for x in achados:
        if x["grau"] == "conferir" and x["valor"]:
            conferir[x["grupo"]] = conferir.get(x["grupo"], Decimal(0)) + _d(x["valor"])
    # Tarifa financiada, parcela maior e quitacao cara podem ser o mesmo valor visto de tres formas.
    sobrepostos = max((conferir.pop(g, Decimal(0)) for g in ("tarifas", "parcela", "quitacao")), default=Decimal(0))
    return sum(contestar.values(), Decimal(0)), sobrepostos + sum(conferir.values(), Decimal(0))


def _simular(dividas: list[dict[str, Any]], extra: float, juntar: bool) -> dict[str, Any] | None:
    """Meses e juros ate zerar. `juntar` usa a sobra e as parcelas ja liberadas na proxima divida da fila."""
    saldos = [d["saldo"] for d in dividas]
    fim = [0] * len(dividas)
    juros = 0.0
    for mes in range(1, MAX_MESES + 1):
        sobra = extra if juntar else 0.0
        for k, d in enumerate(dividas):
            if saldos[k] <= 0:
                sobra += d["parcela"] if juntar else 0.0
                continue
            j = saldos[k] * (d["taxa"] or 0) / 100
            juros += j
            pago = min(saldos[k] + j, d["parcela"])
            saldos[k] += j - pago
            if juntar:
                sobra += d["parcela"] - pago
        for k in range(len(dividas)):
            if juntar and saldos[k] > 0 and sobra > 0:
                pago = min(saldos[k], sobra)
                saldos[k] -= pago
                sobra -= pago
            if saldos[k] < 0.005 and not fim[k]:
                saldos[k], fim[k] = 0, mes
        if all(fim):
            return {"meses": mes, "juros": moeda(juros), "fim": fim}
        if sum(saldos) > 1e13:
            return None
    return None


def _carta(d: Divida, achados) -> str | None:
    itens = [x for x in achados if x["titulo"] in PEDIDOS]
    if not itens:
        return None
    linhas = "\n".join(
        f"{n}. {x['titulo']}{' (' + _reais(x['valor']) + (' por mês' if x['por_mes'] else '') + ')' if x['valor'] else ''}. "
        f"{PEDIDOS[x['titulo']]} Base: {x['base']}." for n, x in enumerate(itens, 1))
    return (f"Ao atendimento de {mascarar_pii(d.credor)}\n\n"
            "Assunto: revisão de cobrança\n\n"
            "Peço, por escrito e com número de protocolo:\n"
            "a) cópia do contrato;\n"
            "b) planilha com a evolução da dívida, as taxas e cada tarifa cobrada;\n"
            "c) valor atualizado para quitação.\n\n"
            f"Peço também a análise destes pontos:\n{linhas}\n\n"
            "Se não houver solução, vou procurar a ouvidoria, o consumidor.gov.br e o Banco Central, quando for o caso.\n\n"
            "Nome:\nContrato nº:\nData:")


def _ajuda(caso: Caso, folga: Decimal, parcelas_repactuaveis: Decimal) -> list[dict[str, str]]:
    avisos = []
    if caso.perfil == "PF" and (folga < 0 or _d(caso.renda_mensal) - parcelas_repactuaveis < MINIMO_EXISTENCIAL):
        avisos.append({"titulo": "Você pode pedir a renegociação de todas as dívidas juntas",
            "texto": "A Lei do Superendividamento permite reunir os credores em uma audiência e propor um plano de até 5 anos. "
                     "Não entram financiamento de imóvel e impostos. Procure o Procon, a Defensoria ou o Cejusc do Tribunal de Justiça da sua cidade.",
            "base": "Lei 14.181/2021"})
    if caso.perfil in ("PJ", "MEI") and folga < 0:
        avisos.append({"titulo": "A empresa não fecha o mês",
            "texto": "Negocie prazo com todos os credores ao mesmo tempo, antes de pegar crédito novo. "
                     "Se não bastar, converse com um advogado sobre recuperação extrajudicial ou judicial.",
            "base": "Lei 11.101/2005"})
    if any(d.tipo == "imposto" for d in caso.dividas):
        avisos.append({"titulo": "Imposto atrasado costuma ter parcelamento próprio",
            "texto": "Veja as opções no portal Regularize, da Procuradoria da Fazenda Nacional, e na prefeitura ou no estado.",
            "base": "Lei 13.988/2020, para dívidas com a União"})
    return avisos


def analisar(caso: Caso) -> dict[str, Any]:
    fila, resultado = [], []
    contestar = conferir = contestar_mes = Decimal(0)
    vistos: dict[tuple, str] = {}
    for n, d in enumerate(caso.dividas):
        nome = mascarar_pii(d.credor)
        achados = revisar_divida(d, caso.perfil)
        chave = (d.credor.strip().casefold(), d.tipo, d.saldo, d.parcela)
        if chave in vistos:
            achados.append(_achado("conferir", "repetida", "Parece a mesma dívida repetida",
                "Há outra dívida com o mesmo credor, saldo e parcela.", "Compare os números dos contratos.",
                "Conferência dos dados", d.saldo))
        vistos[chave] = nome
        soma_contestar, soma_conferir = _somar(achados)
        contestar += soma_contestar
        conferir += soma_conferir
        contestar_mes += sum((_d(x["valor"]) for x in achados if x["por_mes"] and x["valor"]), Decimal(0))
        taxa = d.taxa_mes or taxa_embutida(d)
        cresce = bool(taxa and d.saldo * taxa / 100 >= d.parcela)
        urgente = (d.dias_atraso > 0 and d.tipo in COM_GARANTIA) or (d.dias_atraso > 0 and d.tipo == "conta_essencial")
        fila.append({"n": n, "nome": nome, "saldo": d.saldo, "parcela": d.parcela, "taxa": taxa, "urgente": urgente,
                     "atrasado": d.parcela_atrasada})
        resultado.append({"credor": nome, "tipo": d.tipo, "saldo": d.saldo, "parcela": d.parcela,
            "taxa_mes": round(taxa, 2) if taxa is not None else None, "taxa_calculada": d.taxa_mes is None and taxa is not None,
            "juros_por_mes": moeda(d.saldo * taxa / 100) if taxa is not None else None,
            "cresce_mesmo_pagando": cresce, "achados": achados, "carta": _carta(d, achados)})

    parcelas = sum((_d(d.parcela) for d in caso.dividas), Decimal(0))
    gastos = sum((_d(g.valor) for g in caso.gastos), Decimal(0))
    cortes = [{"nome": mascarar_pii(g.nome), "atual": g.valor, "novo": g.posso_baixar_para,
               "economia": moeda(_d(g.valor) - _d(g.posso_baixar_para))}
              for g in caso.gastos if g.posso_baixar_para is not None and g.posso_baixar_para < g.valor]
    economia = sum((_d(c["economia"]) for c in cortes), Decimal(0))
    sobra_hoje = _d(caso.renda_mensal) - gastos - parcelas
    folga = sobra_hoje + economia

    # Atraso que pode custar o bem ou o servico: basta por em dia. A sobra vai para o juro mais caro.
    urgencias = [{"credor": d["nome"], "atrasado": d["atrasado"]} for d in fila if d["urgente"]]
    fila.sort(key=lambda d: (-(d["taxa"] or 0), d["saldo"]))
    hoje = _simular(fila, 0, False)
    plano = _simular(fila, float(folga), True) if folga >= 0 else None
    ordem = []
    for pos, d in enumerate(fila):
        motivo = (f"Juros de {_pct(d['taxa'])} ao mês" if d["taxa"]
                  else "Taxa não informada: descubra no contrato para confirmar a posição")
        ordem.append({"posicao": pos + 1, "credor": d["nome"], "saldo": d["saldo"], "motivo": motivo,
                      "termina_no_mes": plano["fim"][pos] if plano else None})
    repactuaveis = sum((_d(d.parcela) for d in caso.dividas if d.tipo not in FORA_DA_REPACTUACAO), Decimal(0))
    return {
        "perfil": caso.perfil,
        "resumo": {
            "total_devido": moeda(sum((_d(d.saldo) for d in caso.dividas), Decimal(0))),
            "parcelas_mes": moeda(parcelas), "gastos_mes": moeda(gastos), "renda_mes": caso.renda_mensal,
            "parcelas_da_renda_pct": round(float(parcelas) / caso.renda_mensal * 100, 1) if caso.renda_mensal else None,
            "sobra_hoje": moeda(sobra_hoje), "economia_mes": moeda(economia), "sobra_com_cortes": moeda(folga),
            "a_contestar": moeda(contestar), "a_contestar_por_mes": moeda(contestar_mes), "a_conferir": moeda(conferir)},
        "dividas": resultado, "cortes": cortes, "urgencias": urgencias, "ordem": ordem,
        "prazo": {"como_hoje": {k: hoje[k] for k in ("meses", "juros")} if hoje else None,
                  "com_plano": {k: plano[k] for k in ("meses", "juros")} if plano else None,
                  "maximo_para_parcelas": moeda(max(Decimal(0), _d(caso.renda_mensal) - gastos + economia)),
                  "taxas_faltando": [d["nome"] for d in fila if d["taxa"] is None]},
        "ajuda": _ajuda(caso, folga, repactuaveis),
        "avisos": [
            "São indícios calculados com o que você informou. Confirme no contrato antes de contestar.",
            "As previsões consideram juros e renda iguais todo mês, sem multas novas.",
            "Não pare de pagar por conta própria: fale antes com o credor, o Procon, a Defensoria ou um advogado.",
        ],
    }
