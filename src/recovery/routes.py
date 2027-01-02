"""Stateless public endpoints and fictional dashboard for review."""
from datetime import date
from pathlib import Path
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse, Response
from src.recovery.dividas import Caso, analisar
from src.recovery.engine import build_plan, check_in
from src.recovery.examples import example_case
from src.recovery.models import CheckIn, RecoveryInput
from src.validation import Perfil

router=APIRouter()
HERE=Path(__file__).parent


@router.get("/",response_class=HTMLResponse,include_in_schema=False)
@router.get("/comercial",response_class=HTMLResponse,include_in_schema=False)
def commercial_landing():
    return HTMLResponse((HERE/"commercial.html").read_text(encoding="utf-8"))


@router.get("/recuperacao",response_class=HTMLResponse,include_in_schema=False)
def demo_dashboard():
    return HTMLResponse((HERE/"dashboard.html").read_text(encoding="utf-8"),headers={"Cache-Control":"no-store"})


@router.get("/recuperacao.js",include_in_schema=False)
def demo_script():
    return Response((HERE/"dashboard.js").read_text(encoding="utf-8"),media_type="application/javascript")


@router.get("/reestruturar/exemplo")
def exemplo(perfil: Perfil="PF"):
    return example_case(perfil,date.today())


@router.post("/reestruturar/plano")
def planejar(case: RecoveryInput):
    try:
        return build_plan(case)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None


@router.post("/reestruturar/revisar")
def revisar(check: CheckIn):
    try:
        return check_in(check)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None


@router.get("/dividas",response_class=HTMLResponse,include_in_schema=False)
def pagina_dividas():
    return HTMLResponse((HERE/"dividas.html").read_text(encoding="utf-8"),headers={"Cache-Control":"no-store"})


@router.get("/dividas.js",include_in_schema=False)
def script_dividas():
    return Response((HERE/"dividas.js").read_text(encoding="utf-8"),media_type="application/javascript")


@router.post("/dividas/analisar")
def analisar_dividas(caso: Caso):
    return analisar(caso)
