"""Explicit, optional Pluggy client. Not used by the MCP or public demo.

Never pass the credentials to a model, the browser, or the public API. The
caller must be authorized for the selected item/account before calling.
"""

import os
from typing import Any
from urllib.parse import parse_qs, urlsplit
import httpx

PLUGGY_BASE_URL = "https://api.pluggy.ai"
MAX_PAGES = 100
MAX_PAGE_SIZE = 500


class PluggyError(RuntimeError):
    """Sanitized external-service failure; does not include upstream response data."""


class MeuPluggyClient:
    def __init__(self, *, http_client: httpx.Client | None = None) -> None:
        self.client_id = os.getenv("PLUGGY_CLIENT_ID")
        self.client_secret = os.getenv("PLUGGY_CLIENT_SECRET")
        if not self.client_id or not self.client_secret:
            raise ValueError("Configure PLUGGY_CLIENT_ID e PLUGGY_CLIENT_SECRET no ambiente local.")
        self._api_key: str | None = None
        self._http = http_client or httpx.Client(timeout=15.0, follow_redirects=False)
        self._owns_client = http_client is None

    def close(self) -> None:
        if self._owns_client:
            self._http.close()
        self._api_key = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def _request(self, method: str, path: str, **kwargs) -> dict[str, Any]:
        try:
            resp = self._http.request(method, f"{PLUGGY_BASE_URL}{path}",
                                      timeout=15.0, follow_redirects=False, **kwargs)
            resp.raise_for_status()
            data = resp.json()
            if not isinstance(data, dict):
                raise ValueError()
            return data
        except httpx.TimeoutException:
            raise PluggyError("Tempo limite do serviço Pluggy.") from None
        except httpx.HTTPStatusError as exc:
            raise PluggyError(f"Serviço Pluggy retornou HTTP {exc.response.status_code}.") from None
        except (httpx.RequestError, ValueError):
            raise PluggyError("Resposta inválida ou falha de conexão com Pluggy.") from None

    def _authenticate(self) -> str:
        if self._api_key:
            return self._api_key
        data = self._request("POST", "/auth",
                             json={"clientId": self.client_id, "clientSecret": self.client_secret})
        key = data.get("apiKey")
        if not isinstance(key, str) or not key:
            raise PluggyError("Resposta de autenticação inválida.")
        self._api_key = key
        return key

    def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        return self._request("GET", path, params=params, headers={"X-API-KEY": self._authenticate()})

    @staticmethod
    def _results(data: dict[str, Any]) -> list[dict[str, Any]]:
        results = data.get("results")
        if not isinstance(results, list) or any(not isinstance(item, dict) for item in results):
            raise PluggyError("Lista de resultados inválida.")
        return results

    @staticmethod
    def _page_size(size: int) -> int:
        if not isinstance(size, int) or isinstance(size, bool) or not 1 <= size <= MAX_PAGE_SIZE:
            raise ValueError("page_size deve estar entre 1 e 500.")
        return size

    @staticmethod
    def _validate_id(value: str):
        if not isinstance(value, str) or not value.strip() or len(value) > 128:
            raise ValueError("Identificador inválido.")

    def listar_contas(self, item_id: str, page_size: int = 500) -> list[dict[str, Any]]:
        self._validate_id(item_id)
        size = self._page_size(page_size)
        resultados = []
        for page in range(1, MAX_PAGES + 1):
            data = self._get("/accounts", {"itemId": item_id, "pageSize": size, "page": page})
            resultados.extend(self._results(data))
            total_pages = data.get("totalPages")
            if not isinstance(total_pages, int) or isinstance(total_pages, bool) or total_pages < 0:
                raise PluggyError("Paginação de contas inválida.")
            if page >= total_pages:
                return resultados
        raise PluggyError("Limite de páginas atingido; resultados possivelmente incompletos.")

    def listar_transacoes(self, account_id: str, page_size: int = 100) -> list[dict[str, Any]]:
        self._validate_id(account_id)
        size = self._page_size(page_size)
        resultados = []
        cursor = None
        vistos = set()
        for _ in range(MAX_PAGES):
            params = {"accountId": account_id, "pageSize": size}
            if cursor is not None:
                params["after"] = cursor
            data = self._get("/v2/transactions", params)
            resultados.extend(self._results(data))
            next_value = data.get("next")
            if next_value is None:
                return resultados
            # Only the documented after value is used; never follow an upstream
            # URL to another host or allow it to change the account parameter.
            if not isinstance(next_value, str) or not next_value.startswith("?"):
                raise PluggyError("Cursor de transações inválido.")
            parsed = urlsplit(next_value)
            after_values = parse_qs(parsed.query).get("after", [])
            if (parsed.scheme or parsed.netloc or parsed.path or parsed.fragment
                    or len(after_values) != 1 or not after_values[0]
                    or after_values[0] in vistos or len(after_values[0]) > 4096):
                raise PluggyError("Cursor de transações inválido ou repetido.")
            cursor = after_values[0]
            vistos.add(cursor)
        raise PluggyError("Limite de páginas atingido; resultados possivelmente incompletos.")
