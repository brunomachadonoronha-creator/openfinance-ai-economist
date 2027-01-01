"""Bounded inputs for financial recovery plans; no credentials or account IDs."""
from datetime import date
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from src.validation import Money, SignedMoney, Perfil

Label = Annotated[str, Field(min_length=1, max_length=80)]
Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")]
Percent = Annotated[float, Field(strict=True, ge=0, le=10000, allow_inf_nan=False)]
Months = Annotated[int, Field(strict=True, ge=1, le=600)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Expense(StrictModel):
    id: Identifier
    label: Label
    monthly: Money
    category: Literal["essencial", "operacional", "ajustavel", "opcional"]
    target_monthly: Money | None = None

    @model_validator(mode="after")
    def check_target(self):
        if self.target_monthly is not None and self.target_monthly > self.monthly:
            raise ValueError("A meta de despesa não pode exceder a despesa atual.")
        if self.category == "essencial" and self.target_monthly is not None and self.target_monthly < self.monthly:
            raise ValueError("Despesas essenciais devem ser protegidas neste modelo; revise o orçamento manualmente.")
        return self


class PaymentOffer(StrictModel):
    label: Label
    net_credit: Annotated[float, Field(strict=True, gt=0, le=10**12, allow_inf_nan=False)]
    monthly_payment: Money
    months: Months
    cash_upfront_cost: Money = 0
    official_cet_annual_pct: Percent | None = None
    fixed_payments: bool = True

    @model_validator(mode="after")
    def check_payment(self):
        if self.monthly_payment <= 0:
            raise ValueError("Prestação da proposta deve ser positiva.")
        if self.cash_upfront_cost >= self.net_credit:
            raise ValueError("O custo antecipado deve ser menor que o crédito líquido.")
        return self


class Loan(StrictModel):
    id: Identifier
    label: Label
    monthly_payment: Money
    remaining_months: Months
    next_due: date
    outstanding_principal: Money | None = None
    settlement_quote: Money | None = None
    official_cet_annual_pct: Percent | None = None
    variable_payment: bool = False
    alternatives: Annotated[list[PaymentOffer], Field(max_length=8)] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_payment(self):
        if self.monthly_payment <= 0:
            raise ValueError("Prestação do empréstimo deve ser positiva.")
        return self


class Consortium(StrictModel):
    id: Identifier
    label: Label
    credit_value: Money
    monthly_payment: Money  # total all-in current contractual payment
    total_months: Months
    remaining_months: Months
    next_due: date
    administration_pct_total: Percent | None = None
    reserve_pct_total: Percent | None = None
    insurance_monthly: Money | None = None
    adjustment_index: Label | None = None
    contemplated: bool | None = None
    cancellation_terms_known: bool = False

    @model_validator(mode="after")
    def check_remaining(self):
        if self.remaining_months > self.total_months or not self.credit_value or not self.monthly_payment:
            raise ValueError("Informe crédito, prestação e prazo coerentes.")
        for item in (self.administration_pct_total, self.reserve_pct_total):
            if item is not None and item > 100:
                raise ValueError("Percentual do consórcio fora do intervalo de 0 a 100.")
        return self


class RecoveryInput(StrictModel):
    profile: Perfil
    as_of: date
    monthly_income: Money
    opening_cash: SignedMoney
    minimum_cash: Money = 0
    expenses: Annotated[list[Expense], Field(max_length=64)]
    loans: Annotated[list[Loan], Field(max_length=40)] = Field(default_factory=list)
    consortia: Annotated[list[Consortium], Field(max_length=40)] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_ids_and_shape(self):
        ids = [i.id for i in (*self.expenses, *self.loans, *self.consortia)]
        if len(ids) != len(set(ids)):
            raise ValueError("Cada despesa e contrato precisa de identificador exclusivo.")
        if any(c.next_due.year < 2000 or c.next_due.year > 2099 for c in (*self.loans, *self.consortia)):
            raise ValueError("Data de vencimento fora do intervalo suportado.")
        if 0 < self.monthly_income < 0.01:
            raise ValueError("Receita mensal positiva precisa ser de pelo menos um centavo.")
        if not 2000 <= self.as_of.year <= 2099:
            raise ValueError("Data de referência fora do intervalo suportado.")
        return self


class Progress(StrictModel):
    action_id: Identifier
    status: Literal["pendente", "em_andamento", "concluida", "recusada"]
    realized_monthly_savings: Money | None = None

    @model_validator(mode="after")
    def check_result(self):
        if self.realized_monthly_savings is not None and self.status != "concluida":
            raise ValueError("Economia realizada só pode ser informada em uma ação concluída.")
        return self


class CheckIn(StrictModel):
    case: RecoveryInput
    today: date
    progress: Annotated[list[Progress], Field(max_length=200)] = Field(default_factory=list)
    current_cash: SignedMoney | None = None
    actual_monthly_income: Money | None = None
    actual_monthly_expenses: Money | None = None  # total including contracts

    @model_validator(mode="after")
    def unique_progress(self):
        if self.today < self.case.as_of:
            raise ValueError("A revisão não pode anteceder a criação do plano.")
        ids = [p.action_id for p in self.progress]
        if len(ids) != len(set(ids)):
            raise ValueError("Cada ação só pode ter um status atual.")
        return self
