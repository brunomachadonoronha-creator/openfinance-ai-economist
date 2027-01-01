from datetime import date, timedelta
import pytest
from pydantic import ValidationError
from src.recovery.engine import build_plan, check_in, estimated_effective_rate
from src.recovery.examples import example_case
from src.recovery.models import CheckIn, Expense, PaymentOffer, Progress, RecoveryInput

DAY=date(2027,1,1)


@pytest.mark.parametrize("profile,net,savings", [("PF",-250,430),("PJ_COMERCIO",-1000,4700),("PJ_SERVICOS",-1000,4700)])
def test_plan_baselines_and_scenarios(profile,net,savings):
    case=example_case(profile,DAY)
    plan=build_plan(case)
    assert plan==build_plan(case)
    assert plan["baseline"]["monthly_net"]==net
    assert plan["baseline"]["potential_monthly_savings"]==savings
    assert plan["baseline"]["net_if_savings_realized"]==net+savings
    assert [s["name"] for s in plan["scenarios"]]==["conservador","realista","otimista"]
    assert all([h["days"] for h in s["horizons"]]==[30,60,90] for s in plan["scenarios"])
    assert len(plan["weekly_forecast_13"])==13
    assert all(x["monthly_savings_target"]==0 for x in plan["expenses"] if x["protected"])


def test_cet_and_nominal_counterexample():
    plan=build_plan(example_case("PF",DAY))
    loan=plan["loans"][0]
    cheaper_month_more_total=loan["alternatives"][0]
    assert cheaper_month_more_total["monthly_relief"]==400
    assert cheaper_month_more_total["nominal_cost_difference"]==2600
    assert cheaper_month_more_total["estimated_nominal_total"]==14600
    assert "Parcela menor" in cheaper_month_more_total["warning"]
    assert cheaper_month_more_total["official_cet_annual_pct"]==72
    assert cheaper_month_more_total["estimated_annual_pct"]!=72
    assert not cheaper_month_more_total["upfront_fits_current_cash_buffer"]
    assert loan["alternatives"][1]["nominal_cost_difference"]==-2640


def test_equal_payment_irr_known():
    # 1000 loan repaid in one month at 10% -> 10% monthly, 213.84% annual effective.
    offer=PaymentOffer(label="Fictício",net_credit=1000,monthly_payment=1100,months=1)
    result=estimated_effective_rate(offer)
    assert result["estimated_monthly_pct"]==10
    assert result["estimated_annual_pct"]==pytest.approx(213.84,abs=.01)
    offer=PaymentOffer(label="Fictício",net_credit=1000,monthly_payment=1000,months=1)
    assert estimated_effective_rate(offer)["estimated_annual_pct"]==0
    offer=PaymentOffer(label="Fictício",net_credit=1000,monthly_payment=1100,months=1,fixed_payments=False)
    assert estimated_effective_rate(offer)["estimated_annual_pct"] is None


def test_noncomparable_principal():
    case=example_case("PF",DAY)
    case.loans[0].alternatives[0].net_credit=9000
    a=build_plan(case)["loans"][0]["alternatives"][0]
    assert a["equivalent_principal"] is False
    assert a["nominal_cost_difference"] is None
    assert a["monthly_relief"] is None


def test_consortium_no_double_count_and_no_cet():
    c=build_plan(example_case("PF",DAY))["consortia"][0]
    assert c["remaining_nominal_scenarios"][0]["remaining_total"]==650*36
    assert c["administration_reference_total"]==4000
    assert c["reserve_reference_total"]==500
    totals=[x["remaining_total"] for x in c["remaining_nominal_scenarios"]]
    assert totals[0]<totals[1]<totals[2]
    assert c["contemplated"] is False
    assert "official_cet_annual_pct" not in c


def test_category_hypothesis_and_explicit_min():
    c=example_case("PF",DAY)
    c.expenses.append(Expense(id="optional",label="Serviço opcional",monthly=100,category="opcional"))
    x=next(x for x in build_plan(c)["expenses"] if x["id"]=="optional")
    assert x["monthly_savings_target"]==25
    with pytest.raises(ValidationError):
        Expense(id="health",label="Saúde",monthly=100,category="essencial",target_monthly=0)


def test_review_action_status_and_measured_vs_estimated():
    c=example_case("PF",DAY);plan=build_plan(c)
    action=next(a for a in plan["actions"] if a["kind"]=="cut")
    check=CheckIn(case=c,today=DAY+timedelta(days=8),current_cash=100,
                  actual_monthly_income=6000,actual_monthly_expenses=6200,
                  progress=[Progress(action_id=action["id"],status="concluida",realized_monthly_savings=100)])
    r=check_in(check)
    assert r["progress"]["reported_monthly_savings"]==100
    assert r["progress"]["actual_monthly_net"]==-200
    assert r["progress"]["actual_cash"]==100
    assert r["progress"]["done"]==1
    assert "critica" in {a["priority"] for a in r["alerts"]}
    assert "over_spend" in {a["kind"] for a in r["alerts"]}
    assert not any(a["kind"].startswith("action") and a["detail"]==action["title"] for a in r["alerts"])
    assert r==check_in(check)


def test_stale_balance_not_reused_and_invalid_progress():
    case=example_case("PF",DAY)
    check=CheckIn(case=case,today=DAY+timedelta(days=9))
    kinds={a["kind"] for a in check_in(check)["alerts"]}
    assert "checkin" in kinds and "cash_low" not in kinds
    with pytest.raises(ValueError):
        check_in(CheckIn(case=case,today=DAY,progress=[Progress(action_id="not-my-action",status="pendente")]))
    with pytest.raises(ValidationError):
        Progress(action_id="abc",status="pendente",realized_monthly_savings=50)


def test_dedup_ids_and_validation():
    data=example_case("PF",DAY).model_dump()
    data["expenses"][1]["id"]=data["expenses"][0]["id"]
    with pytest.raises(ValidationError):
        RecoveryInput.model_validate(data)
    for income in (True,float("nan"),-1,0.00001):
        raw=example_case("PF",DAY).model_dump()
        raw["monthly_income"]=income
        with pytest.raises(ValidationError):
            RecoveryInput.model_validate(raw)
