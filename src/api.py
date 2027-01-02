"""HTTP demo for stateless calculations; does not expose storage or Pluggy."""

import asyncio
import hmac
import os
import time
from collections import OrderedDict
from ipaddress import ip_address
from typing import Annotated, Any, Mapping

from fastapi import Body, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.benchmarks import avaliar_semaforo
from src.orchestrator import executar_ciclo_completo
from src.recovery.routes import router as recovery_router
from src.validation import Gastos, Margin, Money, Perfil, SignedMoney, Transactions


class AnaliseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Compatibility only; these values are NEVER used for identity or storage.
    client_id: str | None = Field(default=None, max_length=128)
    account_id: str | None = Field(default=None, max_length=128)
    perfil: Perfil = "PJ_COMERCIO"
    saldo_atual: SignedMoney
    receita_mensal: Money
    gastos_principais: Gastos
    custos_fixos: Money
    margem_contrib_pct: Margin = 0.40
    transacoes: Transactions = Field(default_factory=list)
    entradas_30d: Money | None = None
    saidas_30d: Money | None = None


class SemaforoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    perfil: Perfil
    receita_mensal: Money
    gastos: Gastos


class DemoRequestGuard:
    """Bound POST bodies and per-process request rates; an edge limit is still needed."""

    def __init__(self, app, *, max_body_bytes: int, max_requests: int,
                 api_key: str | None, client_ip_header: str | None = None) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes
        self.max_requests = max_requests
        self.api_key_bytes = api_key.encode("utf-8") if api_key else None
        self.client_ip_header = client_ip_header.lower().encode("ascii") if client_ip_header else None
        self.clients: OrderedDict[str, tuple[float, int]] = OrderedDict()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("method") not in ("POST","PUT","PATCH"):
            await self.app(scope, receive, send)
            return
        async def deny(status, detail):
            await JSONResponse({"detail": detail}, status_code=status)(scope, receive, send)

        headers = dict(scope.get("headers", []))
        if self.api_key_bytes is not None and not hmac.compare_digest(
            headers.get(b"x-api-key", b""), self.api_key_bytes
        ):
            await deny(401, "Autenticação necessária.")
            return

        # Forwarding headers are ignored unless the deployment names one that its
        # own edge always overwrites; otherwise every visitor behind the proxy
        # would share a single allowance.
        peer = (scope.get("client") or ("unknown", 0))[0]
        if self.client_ip_header:
            try:
                peer = str(ip_address(headers.get(self.client_ip_header, b"").decode("ascii").strip()))
            except ValueError:
                pass  # missing or malformed: keep the connection peer
        now = time.monotonic()
        while self.clients and now - next(iter(self.clients.values()))[0] >= 60:
            self.clients.popitem(last=False)
        start, count = self.clients.get(peer, (now, 0))
        if count >= self.max_requests or (peer not in self.clients and len(self.clients) >= 4096):
            await deny(429, "Limite temporário de requisições atingido.")
            return
        self.clients[peer] = (start, count + 1)

        length = headers.get(b"content-length")
        if length is not None:
            try:
                valid_length = int(length)
                if valid_length < 0:
                    raise ValueError()
            except ValueError:
                await deny(400, "Content-Length inválido.")
                return
            if valid_length > self.max_body_bytes:
                await deny(413, "Corpo da requisição excede o limite.")
                return
        # Also measure chunked bodies; never buffer an unbounded stream.
        body = bytearray()
        try:
            async with asyncio.timeout(15):
                while True:
                    event = await receive()
                    if event["type"] == "http.disconnect":
                        return
                    chunk = event.get("body", b"")
                    if len(body) + len(chunk) > self.max_body_bytes:
                        await deny(413, "Corpo da requisição excede o limite.")
                        return
                    body.extend(chunk)
                    if not event.get("more_body"):
                        break
        except TimeoutError:
            await deny(408, "Tempo limite de leitura da requisição.")
            return
        sent = False

        async def replay():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


def _bounded_int(value: str, name: str, maximum: int) -> int:
    try:
        result = int(value)
    except (ValueError, TypeError):
        raise ValueError(f"Configuração inválida: {name}.") from None
    if not 1 <= result <= maximum:
        raise ValueError(f"Configuração inválida: {name}.")
    return result


def create_app(env: Mapping[str, str] | None = None) -> FastAPI:
    config = os.environ if env is None else env
    origins = [x.strip() for x in config.get(
        "FINANCE_ALLOWED_ORIGINS",
        "https://sinergiaai.dev.br,https://www.sinergiaai.dev.br",
    ).split(",") if x.strip()]
    if any(origin == "*" for origin in origins):
        raise ValueError("Configure origens CORS explícitas; curinga não é permitido.")
    max_body = _bounded_int(config.get("FINANCE_MAX_BODY_BYTES", "262144"), "FINANCE_MAX_BODY_BYTES", 2_000_000)
    max_requests = _bounded_int(config.get("FINANCE_REQUESTS_PER_MINUTE", "30"), "FINANCE_REQUESTS_PER_MINUTE", 1000)
    api_key = config.get("FINANCE_API_KEY") or None

    # Render sets RENDER=true and serves traffic through Cloudflare, which always
    # overwrites CF-Connecting-IP.
    ip_header = config.get("FINANCE_CLIENT_IP_HEADER") or ("cf-connecting-ip" if config.get("RENDER") == "true" else None)

    app = FastAPI(
        title="Open Finance AI Economist API",
        description="Demo stateless para diagnóstico financeiro com dados sintéticos/minimizados. Sem acesso bancário.",
        version="0.3.0",
    )
    app.add_middleware(DemoRequestGuard, max_body_bytes=max_body, max_requests=max_requests, api_key=api_key,
                       client_ip_header=ip_header)
    app.add_middleware(
        CORSMiddleware, allow_origins=origins, allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["Content-Type", "X-API-Key"],
    )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        # Do not echo raw request input, arbitrary object keys, or validation
        # context: these can carry banking identifiers and secrets.
        return JSONResponse(status_code=422, content={"detail": "Dados inválidos; confira o esquema e os limites."})

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "openfinance-ai-economist"}

    @app.post("/analisar")
    def analisar_financas(req: AnaliseRequest):
        """Executa cálculos apenas em memória; não há histórico por cliente."""
        try:
            return executar_ciclo_completo(
                client_id="", account_id="", perfil=req.perfil,
                saldo_atual=req.saldo_atual, receita_mensal=req.receita_mensal,
                gastos_principais=req.gastos_principais, custos_fixos=req.custos_fixos,
                margem_contrib_pct=req.margem_contrib_pct, transacoes=req.transacoes,
                entradas_30d=req.entradas_30d, saidas_30d=req.saidas_30d,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None

    @app.post("/semaforo")
    def checar_semaforo(
        payload: Annotated[SemaforoRequest | Gastos, Body()],
        perfil: Annotated[Perfil | None, Query()] = None,
        receita_mensal: Annotated[float | None, Query()] = None,
    ):
        """Aceita JSON estruturado ou formato legado com perfil/receita na query."""
        try:
            if isinstance(payload, SemaforoRequest):
                if perfil is not None or receita_mensal is not None:
                    raise ValueError("Use o JSON estruturado ou o formato legado, não ambos.")
                req = payload
            else:
                if perfil is None or receita_mensal is None:
                    raise ValueError("No formato legado, informe perfil e receita_mensal na query.")
                req = SemaforoRequest(perfil=perfil, receita_mensal=receita_mensal, gastos=payload)
            return avaliar_semaforo(req.perfil, req.receita_mensal, req.gastos)
        except ValidationError:
            raise HTTPException(status_code=422, detail="Dados inválidos; confira o esquema e os limites.") from None
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None

    app.include_router(recovery_router)
    return app


app = create_app()
