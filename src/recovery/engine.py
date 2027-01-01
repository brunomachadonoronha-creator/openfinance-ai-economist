"""Financial recovery calculations. No external actions, IO or automatic credit decisions."""
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256
import math
from typing import Any
from src.pii_masker import mascarar_pii
from src.validation import moeda
from src.recovery.models import CheckIn, Consortium, Loan, PaymentOffer, RecoveryInput


def _d(value: int | float | Decimal) -> Decimal:
    return Decimal(str(value))


def _money(value) -> float:
    return moeda(value)


def _monthly_date(start: date, month: int) -> date:
    year = start.year + (start.month - 1 + month) // 12
    month_number = (start.month - 1 + month) % 12 + 1
    return date(year, month_number, min(start.day, monthrange(year, month_number)[1]))


def estimated_effective_rate(offer: PaymentOffer) -> dict[str, Any]:
    """Approximate annual IRR for equally-spaced fixed payments, not bank CET."""
    net = float(_d(offer.net_credit) - _d(offer.cash_upfront_cost))
    payment = offer.monthly_payment
    months = offer.months
    if not offer.fixed_payments or payment * months < net - 0.01:
        return {"estimated_monthly_pct": None, "estimated_annual_pct": None}
    if abs(payment * months - net) <= 0.01:
        return {"estimated_monthly_pct": 0.0, "estimated_annual_pct": 0.0}
    lo, hi = 0.0, 1.0
    def pv(rate: float) -> float:
        # Recurrence also handles rates approaching zero without cancellation.
        if rate == 0:
            return payment * months
        return payment * (-math.expm1(-months * math.log1p(rate))) / rate
    while pv(hi) > net and hi < 100:
        hi *= 2
    if pv(hi) > net:
        return {"estimated_monthly_pct": None, "estimated_annual_pct": None}
    for _ in range(90):
        mid = (lo + hi) / 2
        if pv(mid) > net:
            lo = mid
        else:
            hi = mid
    rate = (lo + hi) / 2
    return {"estimated_monthly_pct": round(rate * 100, 4),
            "estimated_annual_pct": round(((1 + rate) ** 12 - 1) * 100, 2)}


def analyze_loan(loan: Loan, monthly_income: float) -> dict[str, Any]:
    remaining_total = _d(loan.monthly_payment) * loan.remaining_months
    result = {
        "id": loan.id, "label": mascarar_pii(loan.label), "monthly_payment": loan.monthly_payment,
        "remaining_months": loan.remaining_months, "estimated_remaining_total": _money(remaining_total),
        "official_cet_annual_pct": loan.official_cet_annual_pct,
        "payment_income_pct": round(loan.monthly_payment / monthly_income * 100, 2) if monthly_income else None,
        "settlement_quote": loan.settlement_quote, "variable_payment": loan.variable_payment,
        "alternatives": [],
        "notes": ["Total nominal pressupõe a prestação atual sem mudanças; CET oficial deve ser obtido no contrato."],
    }
    if loan.settlement_quote is not None:
        result["nominal_difference_if_settled"] = _money(remaining_total - _d(loan.settlement_quote))
        result["notes"].append("Cotação de quitação precisa ser válida; não presume caixa disponível para quitar.")
    else:
        result["notes"].append("Solicitar cotação de quitação e CET antes de comparar portabilidade.")
    for offer in loan.alternatives:
        offer_total = _d(offer.cash_upfront_cost) + _d(offer.monthly_payment) * offer.months
        comparable = loan.settlement_quote is not None and abs(_d(offer.net_credit) - _d(loan.settlement_quote)) <= Decimal("0.01")
        row = {
            "label": mascarar_pii(offer.label),
            "net_credit": offer.net_credit, "cash_upfront_cost": offer.cash_upfront_cost,
            "monthly_payment": offer.monthly_payment, "months": offer.months,
            "estimated_nominal_total": _money(offer_total),
            "official_cet_annual_pct": offer.official_cet_annual_pct,
            **estimated_effective_rate(offer),
            "equivalent_principal": comparable,
            "monthly_relief": _money(_d(loan.monthly_payment) - _d(offer.monthly_payment)) if comparable else None,
            "nominal_cost_difference": _money(offer_total - remaining_total) if comparable else None,
            "term_change_months": offer.months - loan.remaining_months if comparable else None,
            "note": ("Comparação estimada, não contratação: confirmar CET oficial, encargos, garantia, prazo, quitação e caixa."
                     if comparable else "Crédito líquido diferente da cotação de quitação ou cotação ausente: não classificar como economia."),
        }
        if comparable and row["monthly_relief"] > 0 and row["nominal_cost_difference"] > 0:
            row["warning"] = "Parcela menor, mas custo nominal restante maior."
        if loan.variable_payment or not offer.fixed_payments:
            row["warning_variable"] = "Parcelas variáveis: total nominal não é garantia."
        result["alternatives"].append(row)
    return result


def _consortium_nominal(contract: Consortium, annual_adjustment: float) -> float:
    # Stress assumption: the current all-in payment rises annually;
    # no assertion about actual indexation or which components are indexed.
    rate = _d(annual_adjustment) / 100
    total = sum((_d(contract.monthly_payment) * (1 + rate) ** (m // 12)
                 for m in range(contract.remaining_months)), Decimal("0"))
    return _money(total)


def analyze_consortium(c: Consortium, income: float) -> dict[str, Any]:
    return {
        "id": c.id, "label": mascarar_pii(c.label), "credit_value": c.credit_value,
        "current_monthly_payment": c.monthly_payment, "remaining_months": c.remaining_months,
        "payment_income_pct": round(c.monthly_payment / income * 100, 2) if income else None,
        "contemplated": c.contemplated,
        "administration_pct_total": c.administration_pct_total,
        "administration_reference_total": _money(_d(c.credit_value)*_d(c.administration_pct_total)/100) if c.administration_pct_total is not None else None,
        "reserve_pct_total": c.reserve_pct_total,
        "reserve_reference_total": _money(_d(c.credit_value)*_d(c.reserve_pct_total)/100) if c.reserve_pct_total is not None else None,
        "insurance_monthly": c.insurance_monthly,
        "adjustment_index": mascarar_pii(c.adjustment_index) if c.adjustment_index else None,
        "remaining_nominal_scenarios": [
            {"annual_assumed_adjustment_pct": rate, "remaining_total": _consortium_nominal(c, rate)}
            for rate in (0, 5, 10)
        ],
        "cancellation_terms_known": c.cancellation_terms_known,
        "notes": [
            "Consórcio é autofinanciamento, não empréstimo; taxa de administração não equivale a CET.",
            "A prestação informada inclui componentes; valores de referência não são somados novamente.",
            "Cenários ilustrativos de reajuste anual da prestação inteira, não o índice real do contrato.",
            "Contemplação depende do contrato, sorteio/lance e recursos do grupo; não há data garantida neste cálculo."
            if c.contemplated is not True else "Cota informada como contemplada; confirmar obrigações e regras de utilização.",
            "Antes de desistir, transferir a cota ou ofertar lance, verificar prazo de restituição, penalidades e impacto no caixa.",
        ],
    }


def _id(kind: str, item: str) -> str:
    return f"{kind}-{sha256(item.encode()).hexdigest()[:14]}"


def _action(kind, item, title, due, priority, savings=0.0):
    return {"id": _id(kind, item), "kind": kind, "title": title, "due_on": due.isoformat(),
            "priority": priority, "estimated_monthly_savings": _money(savings),
            "status": "pendente", "requires_user_decision": True}


def _expense_target(expense):
    if expense.target_monthly is not None:
        return _d(expense.target_monthly), "meta informada pelo usuário"
    if expense.category in ("ajustavel", "opcional"):
        # Review candidates, not automatic cancellations. Preserve essentials
        # and don't infer a reduction for operational/essential items.
        rate = Decimal("0.10") if expense.category == "ajustavel" else Decimal("0.25")
        return _d(_money(_d(expense.monthly)*(1-rate))), "hipótese de revisão; confirmar viabilidade"
    return _d(expense.monthly), "protegida ou sem meta de revisão"


def _operating(case: RecoveryInput):
    expense_total = sum((_d(e.monthly) for e in case.expenses), Decimal("0"))
    debt_total = sum((_d(c.monthly_payment) for c in (*case.loans, *case.consortia)), Decimal("0"))
    savings = sum((_d(e.monthly) - _expense_target(e)[0] for e in case.expenses), Decimal("0"))
    return expense_total, debt_total, savings


def _payment_events(case: RecoveryInput, until: date) -> dict[date, Decimal]:
    events = {}
    for c in (*case.loans, *case.consortia):
        for m in range(c.remaining_months):
            due = _monthly_date(c.next_due, m)
            if due > until:
                break
            # Overdue next and other unpaid past dues are conservatively included
            # on day one; no late fees estimated without contract data.
            effective = max(case.as_of, due)
            events[effective] = events.get(effective, Decimal("0")) + _d(c.monthly_payment)
    return events


def _weekly_forecast(case: RecoveryInput) -> list[dict[str, Any]]:
    expenses, _, _ = _operating(case)
    events = _payment_events(case, case.as_of + timedelta(days=90))
    weekly_operating = (_d(case.monthly_income) - expenses) * 12 / 52
    cash = _d(case.opening_cash)
    weeks = []
    for i in range(13):
        start = case.as_of + timedelta(days=7*i)
        end = start + timedelta(days=6)
        obligations = sum((amount for day, amount in events.items() if start <= day <= end), Decimal("0"))
        cash += weekly_operating - obligations
        weeks.append({"week": i+1, "start": start.isoformat(), "end": end.isoformat(),
                      "scheduled_contract_payments": _money(obligations), "operating_net_approx": _money(weekly_operating),
                      "closing_cash": _money(cash), "below_minimum": cash < _d(case.minimum_cash)})
    return weeks


def build_plan(case: RecoveryInput) -> dict[str, Any]:
    expenses, debts, savings = _operating(case)
    income = _d(case.monthly_income)
    baseline = income - expenses - debts
    actions = []
    expense_options = []
    for e in case.expenses:
        target, source = _expense_target(e)
        potential = _d(e.monthly) - target
        expense_options.append({"id": e.id, "label": mascarar_pii(e.label), "category": e.category, "monthly": e.monthly,
                                "target_monthly": _money(target), "target_source":source,"monthly_savings_target": _money(potential),
                                "protected": e.category == "essencial"})
        if potential > 0:
            actions.append(_action("cut", e.id, f"Revisar e negociar: {mascarar_pii(e.label)}",
                                   case.as_of + timedelta(days=7), "alta" if baseline < 0 else "normal", potential))
    for loan in case.loans:
        actions.append(_action("loan", loan.id, f"Conferir CET, quitação e propostas: {mascarar_pii(loan.label)}",
                               min(max(case.as_of, loan.next_due), case.as_of + timedelta(days=7)), "alta" if baseline < 0 else "normal"))
    for c in case.consortia:
        actions.append(_action("consortium", c.id, f"Revisar componentes, reajustes e condições: {mascarar_pii(c.label)}",
                               min(max(case.as_of, c.next_due), case.as_of + timedelta(days=7)), "alta" if baseline < 0 else "normal"))
    if baseline < 0 or case.opening_cash < case.minimum_cash:
        actions.append(_action("cash", "minimum", "Proteger despesas essenciais; revisar vencimentos e negociar condições antes de assumir novo crédito.",
                               case.as_of + timedelta(days=1), "critica"))
    actions.extend(_action("review", f"day{day}", f"Revisar progresso e caixa aos {day} dias",
                           case.as_of + timedelta(days=day), "normal")
                   for day in (7, 14, 21, 30, 60, 90))
    actions.sort(key=lambda x: (x["due_on"], {"critica":0,"alta":1,"normal":2}[x["priority"]], x["id"]))
    scenarios = []
    # Scenario assumptions, not promised savings. Contract payments are booked
    # on estimated monthly dates rather than assumed to last forever.
    events = _payment_events(case, case.as_of + timedelta(days=90))
    for name, income_factor, savings_factor in (("conservador", "0.90", "0.25"),("realista", "1", "0.60"),("otimista", "1", "1")):
        monthly_operating = income * Decimal(income_factor) - expenses + savings * Decimal(savings_factor)
        period_results = []
        for days in (30, 60, 90):
            end = case.as_of + timedelta(days=days - 1)
            due = sum((amount for day,amount in events.items() if day <= end), Decimal("0"))
            projected = _d(case.opening_cash) + monthly_operating * days / 30 - due
            period_results.append({"days": days, "projected_cash": _money(projected),
                                   "below_minimum": projected < _d(case.minimum_cash)})
        scenarios.append({"name": name, "income_pct": float(Decimal(income_factor)*100),
                          "savings_realization_pct": float(Decimal(savings_factor)*100),
                          "monthly_operating_approx": _money(monthly_operating), "horizons": period_results})
    loan_results = [analyze_loan(l,case.monthly_income) for l in case.loans]
    for loan in loan_results:
        for option in loan["alternatives"]:
            option["upfront_fits_current_cash_buffer"] = (
                _d(case.opening_cash) - _d(option["cash_upfront_cost"]) >= _d(case.minimum_cash)
            )
    return {
        "profile": case.profile, "as_of": case.as_of.isoformat(),
        "baseline": {"monthly_income": case.monthly_income, "operating_expenses": _money(expenses),
                     "contract_payments": _money(debts), "monthly_net": _money(baseline),
                     "potential_monthly_savings": _money(savings),
                     "net_if_savings_realized": _money(baseline+savings),
                     "opening_cash": case.opening_cash, "minimum_cash": case.minimum_cash},
        "loans": loan_results,
        "consortia": [analyze_consortium(c, case.monthly_income) for c in case.consortia],
        "expenses": sorted(expense_options, key=lambda x: -x["monthly_savings_target"]),
        "scenarios": scenarios, "weekly_forecast_13": _weekly_forecast(case),
        "actions": actions,
        "assumptions": [
            "Gastos operacionais excluem parcelas dos empréstimos e consórcios informados separadamente.",
            "Ritmo de receitas/despesas é estimado; obrigações usam datas mensais projetadas e parcelas atuais. Não inclui mora futura nem receitas não informadas.",
            "Economias são metas hipotéticas; resultados reais só após confirmação em check-in. Não há aconselhamento sobre valores mobiliários, pagamentos, cancelamentos ou contratação automática.",
        ],
    }


def _alert(kind, key, priority, title, detail, today):
    return {"id": _id(kind, key), "kind": kind, "priority": priority, "title": title,
            "detail": detail, "date": today.isoformat()}


def check_in(check: CheckIn) -> dict[str, Any]:
    plan = build_plan(check.case)
    progress = {p.action_id:p for p in check.progress}
    valid = {a["id"] for a in plan["actions"]}
    if not set(progress) <= valid:
        raise ValueError("Ação não pertence a este plano.")
    alerts = []
    achieved = Decimal("0")
    updated = []
    for a in plan["actions"]:
        progress_item = progress.get(a["id"])
        status = progress_item.status if progress_item else "pendente"
        realized = progress_item.realized_monthly_savings if progress_item else None
        if realized is not None:
            expense = next((e for e in check.case.expenses if _id("cut",e.id)==a["id"]),None)
            if expense is None or _d(realized) > _d(expense.monthly):
                raise ValueError("Economia realizada deve corresponder a uma despesa e não exceder seu valor original.")
            achieved += _d(realized)
        updated.append({**a,"status":status,"reported_monthly_savings":realized})
        delta = (date.fromisoformat(a["due_on"]) - check.today).days
        if status in ("pendente","em_andamento") and delta <= 3:
            kind = "action_overdue" if delta < 0 else "action_due"
            alerts.append(_alert(kind, a["id"]+a["due_on"], "alta" if delta < 0 else a["priority"],
                                 "Tarefa do plano pendente" if delta < 0 else "Próxima tarefa do plano",
                                 a["title"],check.today))
    for c in (*check.case.loans,*check.case.consortia):
        # Next known contractual due; do not create automatic unpaid assumptions
        # for later dates. The user updates next_due after confirming payment.
        delta = (c.next_due - check.today).days
        if delta <= 3:
            alerts.append(_alert("contract_due", f"{c.id}:{c.next_due}", "alta",
                                 "Verificar parcela", f"Revisar situação do vencimento de {mascarar_pii(c.label)} em {c.next_due.isoformat()}.",check.today))
    actual_cash = check.current_cash if check.current_cash is not None else (check.case.opening_cash if check.today == check.case.as_of else None)
    if actual_cash is not None and actual_cash < check.case.minimum_cash:
        alerts.append(_alert("cash_low",check.today.isoformat(),"critica","Caixa abaixo da meta","Revisar plano e preservar despesas essenciais.",check.today))
    if actual_cash is None and (check.today-check.case.as_of).days >= 7:
        alerts.append(_alert("checkin",str(check.today.isocalendar()[:2]),"normal","Atualize seu saldo",
                             "Informe o caixa atual para comparar com a meta.",check.today))
    if check.actual_monthly_income is not None and check.actual_monthly_expenses is not None:
        actual_net = _money(_d(check.actual_monthly_income)-_d(check.actual_monthly_expenses))
        if actual_net < 0:
            alerts.append(_alert("deficit",check.today.isoformat(),"critica","Resultado mensal negativo","Revisar despesas e vencimentos com os valores realizados.",check.today))
        expected = _d(plan["baseline"]["operating_expenses"]) + _d(plan["baseline"]["contract_payments"]) - achieved
        if _d(check.actual_monthly_expenses) > expected + Decimal("0.01"):
            alerts.append(_alert("over_spend",check.today.isoformat(),"alta","Despesas acima da referência do plano",
                                 "Confira gastos realizados e as metas informadas.",check.today))
    else:
        actual_net = None
    # Project from the most recent known balance; still an estimate.
    if check.current_cash is not None:
        revised = check.case.model_copy(update={"as_of":check.today,"opening_cash":check.current_cash})
        first_week = _weekly_forecast(revised)[0]
        if first_week["below_minimum"]:
            alerts.append(_alert("forecast_low",first_week["end"],"alta","Risco de caixa na próxima semana",
                                 "A projeção indica caixa abaixo da meta; confirme as entradas e vencimentos.",check.today))
    alerts.sort(key=lambda a: ({"critica":0,"alta":1,"normal":2}[a["priority"]],a["id"]))
    return {"plan": {**plan,"actions":updated}, "today":check.today.isoformat(), "alerts":alerts,
            "progress":{"done":sum(a["status"]=="concluida" for a in updated),"total":len(updated),
                        "reported_monthly_savings":_money(achieved),"actual_monthly_net":actual_net,
                        "actual_cash":check.current_cash,
                        "note":"Economia autodeclarada, não confirmada por banco; não adicionada ao saldo real."}}
