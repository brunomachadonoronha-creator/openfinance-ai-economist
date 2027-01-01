import json
import pytest
from fastapi.testclient import TestClient
from src.api import create_app


def test_routes_and_legacy(entrada, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with TestClient(create_app({})) as c:
        assert c.get("/health").json()["status"] == "ok"
        r = c.post("/analisar", json=entrada)
        assert r.status_code == 200 and r.json()["perfil"] == "PJ_COMERCIO"
        other = c.post("/analisar", json={**entrada, "client_id": "other", "account_id": "other"})
        assert other.json() == r.json()
        assert "000.000.000-00" not in r.text
        structured = c.post("/semaforo", json={"perfil": "PF", "receita_mensal": 1000, "gastos": {"aluguel": 300}})
        legacy = c.post("/semaforo?perfil=PF&receita_mensal=1000", json={"aluguel": 300})
        assert structured.status_code == legacy.status_code == 200
        assert structured.json() == legacy.json()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("extra", [
    {"perfil": "INVALIDO"}, {"receita_mensal": -1}, {"custos_fixos": -2},
    {"margem_contrib_pct": 0}, {"margem_contrib_pct": 1.5}, {"saldo_atual": True},
    {"gastos_principais": {"aluguel": -1}}, {"transacoes": [{"amount": "test-sensitive-value"}]},
])
def test_invalid_inputs_redacted(entrada, extra):
    with TestClient(create_app({})) as c:
        r = c.post("/analisar", json={**entrada, **extra})
        assert r.status_code == 422
        assert "test-sensitive-value" not in r.text


def test_authentication_and_cors(entrada):
    config = {"FINANCE_API_KEY": "synthetic-test-key-only", "FINANCE_ALLOWED_ORIGINS": "https://demo.example.invalid"}
    with TestClient(create_app(config)) as c:
        assert c.post("/analisar", json=entrada).status_code == 401
        assert c.post("/analisar", json=entrada, headers={"X-API-Key": "incorrect"}).status_code == 401
        assert c.post("/analisar", json=entrada, headers={"X-API-Key": config["FINANCE_API_KEY"]}).status_code == 200
        allowed = c.options("/analisar", headers={"Origin": "https://demo.example.invalid", "Access-Control-Request-Method": "POST"})
        assert allowed.headers.get("Access-Control-Allow-Origin") == "https://demo.example.invalid"
        denied = c.options("/analisar", headers={"Origin": "https://unknown.example.invalid", "Access-Control-Request-Method": "POST"})
        assert "access-control-allow-origin" not in denied.headers
    with pytest.raises(ValueError):
        create_app({"FINANCE_ALLOWED_ORIGINS": "*"})


def test_rate_and_size(entrada):
    with TestClient(create_app({"FINANCE_REQUESTS_PER_MINUTE": "1"})) as c:
        assert c.post("/analisar", json=entrada).status_code == 200
        assert c.post("/analisar", json=entrada).status_code == 429
    with TestClient(create_app({"FINANCE_MAX_BODY_BYTES": "128"})) as c:
        assert c.post("/analisar", content=json.dumps(entrada), headers={"Content-Type": "application/json"}).status_code == 413
        def chunks():
            yield b"x" * 100
            yield b"x" * 100
        assert c.post("/analisar", content=chunks(), headers={"Content-Type": "application/json"}).status_code == 413


def test_malformed_body_and_nan():
    with TestClient(create_app({})) as c:
        assert c.post("/analisar", content=b"{invalid-json", headers={"Content-Type": "application/json"}).status_code == 422
        assert c.post("/analisar", content=b'{"saldo_atual": NaN}', headers={"Content-Type": "application/json"}).status_code == 422
