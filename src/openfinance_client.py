import os
from typing import Dict, Any, List
import httpx
from dotenv import load_dotenv

load_dotenv()

PLUGGY_BASE_URL = "https://api.pluggy.ai"

class MeuPluggyClient:
    def __init__(self) -> None:
        self.client_id = os.getenv("PLUGGY_CLIENT_ID")
        self.client_secret = os.getenv("PLUGGY_CLIENT_SECRET")
        if not self.client_id or not self.client_secret:
            raise ValueError("Configure PLUGGY_CLIENT_ID e PLUGGY_CLIENT_SECRET.")
        self._api_key: str | None = None

    def _authenticate(self) -> str:
        if self._api_key:
            return self._api_key
        resp = httpx.post(
            f"{PLUGGY_BASE_URL}/auth",
            json={"clientId": self.client_id, "clientSecret": self.client_secret},
            timeout=15.0,
        )
        resp.raise_for_status()
        self._api_key = resp.json()["apiKey"]
        return self._api_key

    def _headers(self) -> Dict[str, str]:
        return {"X-API-KEY": self._authenticate()}

    def listar_contas(self, item_id: str) -> List[Dict[str, Any]]:
        resp = httpx.get(
            f"{PLUGGY_BASE_URL}/accounts",
            params={"itemId": item_id},
            headers=self._headers(),
            timeout=15.0,
        )
        resp.raise_for_status()
        return resp.json().get("results", [])

    def listar_transacoes(self, account_id: str, page_size: int = 100) -> List[Dict[str, Any]]:
        resp = httpx.get(
            f"{PLUGGY_BASE_URL}/transactions",
            params={"accountId": account_id, "pageSize": page_size},
            headers=self._headers(),
            timeout=15.0,
        )
        resp.raise_for_status()
        return resp.json().get("results", [])
