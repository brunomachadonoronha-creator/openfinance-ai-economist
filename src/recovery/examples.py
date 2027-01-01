"""Fictional, reusable PF/PJ cases for the public demo and tests."""
from datetime import date, timedelta
from src.recovery.models import RecoveryInput


def example_case(profile: str, as_of: date) -> RecoveryInput:
    due = as_of + timedelta(days=3)
    if profile == "PF":
        data = {
            "profile":"PF","as_of":as_of,"monthly_income":6000,"opening_cash":300,"minimum_cash":500,
            "expenses":[
                {"id":"moradia","label":"Moradia e serviços básicos","monthly":2000,"category":"essencial"},
                {"id":"alimentacao","label":"Alimentação e saúde","monthly":1200,"category":"essencial"},
                {"id":"assinaturas","label":"Assinaturas opcionais","monthly":300,"category":"opcional","target_monthly":120},
                {"id":"delivery","label":"Refeições fora","monthly":600,"category":"ajustavel","target_monthly":350},
                {"id":"transporte","label":"Transporte","monthly":500,"category":"operacional"}],
            "loans":[{"id":"credito1","label":"Crédito fictício A","monthly_payment":1000,"remaining_months":12,
                      "next_due":due,"outstanding_principal":8000,"settlement_quote":8000,"official_cet_annual_pct":60,
                      "alternatives":[
                          {"label":"Proposta fictícia B","net_credit":8000,"monthly_payment":600,"months":24,
                           "cash_upfront_cost":200,"official_cet_annual_pct":72},
                          {"label":"Proposta fictícia C","net_credit":8000,"monthly_payment":780,"months":12,
                           "official_cet_annual_pct":35}]}],
            "consortia":[{"id":"cota1","label":"Cota fictícia","credit_value":25000,"monthly_payment":650,
                          "total_months":60,"remaining_months":36,"next_due":due+timedelta(days=6),
                          "administration_pct_total":16,"reserve_pct_total":2,"insurance_monthly":20,
                          "contemplated":False,"cancellation_terms_known":False,"adjustment_index":"Índice contratual a conferir"}],
        }
    elif profile in ("PJ_COMERCIO","PJ_SERVICOS"):
        data = {
            "profile":profile,"as_of":as_of,"monthly_income":120000,"opening_cash":12000,"minimum_cash":15000,
            "expenses":[
                {"id":"mercadoria","label":"Reposição e custo operacional essencial","monthly":58000,"category":"operacional"},
                {"id":"folha","label":"Folha e encargos","monthly":22000,"category":"essencial"},
                {"id":"aluguel","label":"Aluguel e serviços básicos","monthly":9500,"category":"essencial"},
                {"id":"marketing","label":"Marketing para revisão","monthly":8000,"category":"ajustavel","target_monthly":6000},
                {"id":"licencas","label":"Software e assinaturas redundantes","monthly":3500,"category":"opcional","target_monthly":1800},
                {"id":"logistica","label":"Logística","monthly":7500,"category":"ajustavel","target_monthly":6500}],
            "loans":[{"id":"capital","label":"Capital de giro fictício","monthly_payment":10000,"remaining_months":18,
                      "next_due":due,"outstanding_principal":120000,"settlement_quote":120000,
                      "official_cet_annual_pct":42,"alternatives":[
                          {"label":"Proposta fictícia de fluxo de caixa","net_credit":120000,"monthly_payment":6500,
                           "months":30,"cash_upfront_cost":1500}]}],
            "consortia":[{"id":"equip","label":"Cota equipamentos fictícia","credit_value":75000,"monthly_payment":2500,
                          "total_months":48,"remaining_months":24,"next_due":due+timedelta(days=6),
                          "administration_pct_total":18,"reserve_pct_total":3,"contemplated":False}],
        }
    else:
        raise ValueError("Perfil de exemplo inválido.")
    return RecoveryInput.model_validate(data)
