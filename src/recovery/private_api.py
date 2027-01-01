"""Separate single-operator local service. Do not expose publicly or use as multi-tenant auth."""
from datetime import date
import hmac
import os
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from src.api import DemoRequestGuard
from src.recovery.engine import build_plan, check_in
from src.recovery.examples import example_case
from src.recovery.models import CheckIn, Progress, RecoveryInput, StrictModel
from src.recovery.notifications import NotificationPreferences, PushSubscription
from src.recovery.private_store import PrivateStore
from src.validation import Money, Perfil, SignedMoney


class ReviewInput(StrictModel):
    today: date
    progress: Annotated[list[Progress],Field(max_length=200)] = Field(default_factory=list)
    current_cash: SignedMoney | None = None
    actual_monthly_income: Money | None = None
    actual_monthly_expenses: Money | None = None


class Enrollment(StrictModel):
    subscription: PushSubscription
    preferences: NotificationPreferences


def create_private_app(store: PrivateStore, *, local_token: str, enable_push: bool = False,
                       vapid_public_key: str | None = None) -> FastAPI:
    if len(local_token) < 32:
        raise ValueError("Defina token local aleatório com pelo menos 32 caracteres.")
    if enable_push and not vapid_public_key:
        raise ValueError("Configure a chave pública VAPID para habilitar Web Push.")
    app=FastAPI(title="Sinergia IA – recuperação privada local",docs_url=None,redoc_url=None,openapi_url=None)
    app.add_middleware(DemoRequestGuard,max_body_bytes=262144,max_requests=60,api_key=None)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=["localhost","127.0.0.1","[::1]"])
    here=Path(__file__).parent

    @app.middleware("http")
    async def no_cache(request: Request,call_next):
        response=await call_next(request)
        response.headers["Cache-Control"]="no-store"
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Referrer-Policy"]="no-referrer"
        response.headers["X-Frame-Options"]="DENY"
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request,exc: RequestValidationError):
        return JSONResponse({"detail":"Dados inválidos; confira o esquema."},status_code=422)

    def authorized(x_local_key: Annotated[str | None,Header()] = None):
        if x_local_key is None or not hmac.compare_digest(x_local_key.encode(),local_token.encode()):
            raise HTTPException(401,"Acesso local não autorizado.")

    @app.get("/",response_class=HTMLResponse)
    def home():
        return HTMLResponse((here/"private.html").read_text(encoding="utf-8"))

    @app.get("/private.js")
    def private_js():
        return Response((here/"private.js").read_text(encoding="utf-8"),media_type="application/javascript")

    @app.get("/sw.js")
    def service_worker():
        return Response((here/"sw.js").read_text(encoding="utf-8"),media_type="application/javascript",headers={"Service-Worker-Allowed":"/"})

    @app.get("/private/config",dependencies=[Depends(authorized)])
    def config():
        state=store.read()
        return {"push_available":enable_push,"vapid_public_key":vapid_public_key if enable_push else None,
                "subscribed":state.subscription is not None,"preferences":state.preferences,
                "journal_counts":{"sent":sum(x.status=="sent" for x in state.journal),
                                  "attempted":len(state.journal)}}

    @app.get("/private/example",dependencies=[Depends(authorized)])
    def example(perfil: Perfil="PF"):
        return example_case(perfil,date.today())

    @app.get("/private/state",dependencies=[Depends(authorized)])
    def state():
        s=store.read()
        return {"case":s.case,"last_check_in":s.last_check_in,
                "plan":build_plan(s.case) if s.case else None}

    @app.put("/private/case",dependencies=[Depends(authorized)])
    def save_case(case:RecoveryInput):
        # Explicit new case resets progress; keep the opted-in device
        # preferences, previous delivery journal and daily rate limits.
        result=build_plan(case)
        def replace(s):
            s.case=case
            s.last_check_in=None
            return s
        store.update(replace)
        return result

    @app.post("/private/review",dependencies=[Depends(authorized)])
    def review(measured:ReviewInput):
        result={}
        def mutate(s):
            if not s.case: raise HTTPException(409,"Crie um plano primeiro.")
            try:
                check=CheckIn(case=s.case,**measured.model_dump())
                calculated=check_in(check)
            except ValueError:
                raise HTTPException(422,"Revisão inválida; confira as ações e valores.") from None
            s.last_check_in=check
            result.update(calculated)
            return s
        store.update(mutate)
        return result

    @app.post("/private/subscription",dependencies=[Depends(authorized)])
    def subscribe(enrollment:Enrollment):
        if not enable_push:
            raise HTTPException(409,"Web Push não foi configurado pelo operador local.")
        if not enrollment.preferences.enabled:
            raise HTTPException(422,"Confirme a opção de receber Web Push.")
        def set_subscription(s):
            s.subscription=enrollment.subscription
            s.preferences=enrollment.preferences
            return s
        store.update(set_subscription)
        return {"subscribed":True,"note":"Nenhuma mensagem enviada no cadastro."}

    @app.delete("/private/subscription",dependencies=[Depends(authorized)])
    def unsubscribe():
        def remove(s):
            s.subscription=None
            s.preferences.enabled=False
            return s
        store.update(remove)
        return {"subscribed":False}

    @app.delete("/private/case",dependencies=[Depends(authorized)])
    def remove_case():
        # Explicit operator deletion of financial inputs. Disable future push.
        def purge(s):
            s.case=None
            s.last_check_in=None
            s.subscription=None
            s.preferences.enabled=False
            return s
        store.update(purge)
        return {"deleted":True,"push_disabled":True,"note":"Remova backups antigos localmente conforme retenção."}
    return app


def main():
    import uvicorn
    store=PrivateStore(os.environ["RECOVERY_DB_PATH"],os.environ["RECOVERY_STORAGE_KEY"].encode())
    app=create_private_app(store,local_token=os.environ["RECOVERY_LOCAL_TOKEN"],
                           enable_push=os.environ.get("RECOVERY_ENABLE_PUSH")=="1",
                           vapid_public_key=os.environ.get("RECOVERY_VAPID_PUBLIC_KEY"))
    uvicorn.run(app,host="127.0.0.1",port=8001,access_log=False)


if __name__=="__main__":
    main()
