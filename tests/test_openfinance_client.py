import json
import httpx
import pytest
from src.openfinance_client import MeuPluggyClient, PluggyError


@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setenv("PLUGGY_CLIENT_ID", "fake-id-not-real")
    monkeypatch.setenv("PLUGGY_CLIENT_SECRET", "fake-secret-not-real")


def test_missing_credentials(monkeypatch):
    monkeypatch.delenv("PLUGGY_CLIENT_ID", raising=False)
    monkeypatch.delenv("PLUGGY_CLIENT_SECRET", raising=False)
    with pytest.raises(ValueError):
        MeuPluggyClient()


def test_mocked_account_and_transaction_pagination(keys):
    seen = []
    def handler(request):
        seen.append(request)
        assert request.url.host == "api.pluggy.ai"
        if request.url.path == "/auth":
            assert json.loads(request.content)["clientSecret"] == "fake-secret-not-real"
            return httpx.Response(200, json={"apiKey": "synthetic-key"})
        assert request.headers["X-API-KEY"] == "synthetic-key"
        if request.url.path == "/accounts":
            page = int(request.url.params["page"])
            return httpx.Response(200, json={"totalPages": 2, "results": [{"id": str(page)}]})
        assert request.url.path == "/v2/transactions"
        assert request.url.params["accountId"] == "account-fixture"
        if "after" not in request.url.params:
            return httpx.Response(200, json={"next": "?accountId=untrusted-other&after=a%2Bb", "results": [{"id": "t1"}]})
        assert request.url.params["after"] == "a+b"
        return httpx.Response(200, json={"next": None, "results": [{"id": "t2"}]})
    with httpx.Client(transport=httpx.MockTransport(handler)) as mock:
        with MeuPluggyClient(http_client=mock) as c:
            assert c.listar_contas("item-fixture") == [{"id": "1"}, {"id": "2"}]
            assert c.listar_transacoes("account-fixture") == [{"id": "t1"}, {"id": "t2"}]
    assert len([r for r in seen if r.url.path == "/auth"]) == 1


@pytest.mark.parametrize("next_value", ["https://unknown.example.invalid/?after=abc", "?after=", "?after=a&after=b"])
def test_untrusted_next_rejected(keys, next_value):
    def handler(request):
        if request.url.path == "/auth":
            return httpx.Response(200, json={"apiKey": "synthetic-key"})
        return httpx.Response(200, json={"next": next_value, "results": []})
    with httpx.Client(transport=httpx.MockTransport(handler)) as mock:
        with MeuPluggyClient(http_client=mock) as c:
            with pytest.raises(PluggyError, match="Cursor"):
                c.listar_transacoes("account-fixture")


def test_http_failure_and_timeout_without_secret(keys):
    def fail(request):
        return httpx.Response(403, text="server echoed fake-secret-not-real")
    def timeout(request):
        raise httpx.ReadTimeout("fake-secret-not-real", request=request)
    for handler, match in ((fail, "HTTP 403"), (timeout, "Tempo limite")):
        with httpx.Client(transport=httpx.MockTransport(handler)) as mock:
            with MeuPluggyClient(http_client=mock) as c:
                with pytest.raises(PluggyError, match=match) as e:
                    c.listar_contas("item-fixture")
                assert "fake-secret-not-real" not in str(e.value)


def test_repeated_cursor_and_page_size(keys):
    def handler(request):
        if request.url.path == "/auth":
            return httpx.Response(200, json={"apiKey": "synthetic-key"})
        return httpx.Response(200, json={"next": "?after=repeat", "results": []})
    with httpx.Client(transport=httpx.MockTransport(handler)) as mock:
        with MeuPluggyClient(http_client=mock) as c:
            with pytest.raises(PluggyError, match="repetido"):
                c.listar_transacoes("account")
            with pytest.raises(ValueError):
                c.listar_contas("item", page_size=501)
