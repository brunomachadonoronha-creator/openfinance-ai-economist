"""Optional local-only aggregate storage, NOT exposed by REST or MCP.

Opt in with an explicit path and a caller-owned key. v2 tables are separate
from legacy raw-payload tables: this module never reads or deletes legacy data.
"""

from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import sqlite3
from typing import Any

from src.validation import validar_numero

_KNOWN_TYPES = frozenset(("DUPLICIDADE", "TARIFA_OU_SEGURO"))
_KNOWN_STATUS = frozenset(("AUDITADO_E_APROVADO", "AUDITADO_COM_CORRECOES"))


class FinanceMemory:
    def __init__(self, db_path: str | Path, *, identity_key: bytes, retention_days: int = 30):
        if not isinstance(identity_key, bytes) or len(identity_key) < 32:
            raise ValueError("Uma chave local de identidade de ao menos 32 bytes é obrigatória.")
        if not isinstance(retention_days, int) or not 1 <= retention_days <= 365:
            raise ValueError("Defina retenção entre 1 e 365 dias.")
        self.db_path = Path(db_path)
        self._key = identity_key
        self.retention_days = retention_days
        # New local files are created with owner-only permission where supported.
        try:
            fd = os.open(self.db_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        except FileExistsError:
            pass
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS finance_alerts_v2 (
                    tenant_key TEXT NOT NULL,
                    account_key TEXT NOT NULL,
                    request_key TEXT NOT NULL,
                    alert_type TEXT NOT NULL,
                    count INTEGER NOT NULL,
                    total REAL NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (tenant_key, account_key, request_key, alert_type)
                );
                CREATE TABLE IF NOT EXISTS finance_audits_v2 (
                    tenant_key TEXT NOT NULL,
                    account_key TEXT NOT NULL,
                    request_key TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (tenant_key, account_key, request_key)
                );
            """)

    def _hash(self, *values: str) -> str:
        if any(not isinstance(v, str) or not v or len(v) > 256 for v in values):
            raise ValueError("Identificadores opacos inválidos.")
        framed = json.dumps(values, ensure_ascii=True, separators=(",", ":"))
        return hmac.new(self._key, framed.encode(), hashlib.sha256).hexdigest()

    def _keys(self, client_id: str, account_id: str) -> tuple[str, str]:
        return self._hash("tenant", client_id), self._hash("account", client_id, account_id)

    def save_report(self, client_id: str, account_id: str, request_id: str, report: dict[str, Any]) -> bool:
        """Store only known aggregate fields, keyed per client/account/request.

        Returns False on an identical idempotency key. Reusing a key intentionally
        represents the same request; no raw identifiers or transaction text stored.
        Only call when the local operator explicitly opts in.
        """
        tenant, account = self._keys(client_id, account_id)
        request = self._hash("request", client_id, account_id, request_id)
        esquadrao = report["esquadrao"]
        counts = {tipo: (0, 0.0) for tipo in _KNOWN_TYPES}
        for alert in esquadrao.get("vazamentos", []):
            tipo = alert.get("tipo")
            if tipo in counts:
                n, total = counts[tipo]
                counts[tipo] = (n + 1, total + validar_numero(alert["valor"], "Valor de alerta"))
        status = report.get("auditoria", {}).get("status_auditoria")
        if status not in _KNOWN_STATUS:
            raise ValueError("Status de auditoria inválido.")
        # Whitelist aggregate fields only; do not recursively serialize the report.
        minimized = {
            "status_auditoria": status,
            "total_vazamentos": validar_numero(esquadrao.get("total_vazamentos", 0), "Total de vazamentos"),
            "total_mistura_pf_pj": validar_numero(esquadrao.get("total_mistura_pf_pj", 0), "Total mistura PF/PJ"),
            "alerta_quebra_caixa": bool(report.get("previsibilidade", {}).get("alerta_quebra_caixa")),
        }
        timestamp = datetime.now(timezone.utc).isoformat()
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            cur = conn.execute(
                """INSERT OR IGNORE INTO finance_audits_v2
                (tenant_key, account_key, request_key, payload_json, created_at) VALUES (?, ?, ?, ?, ?)""",
                (tenant, account, request, json.dumps(minimized), timestamp),
            )
            if cur.rowcount == 0:
                return False
            conn.executemany(
                """INSERT INTO finance_alerts_v2
                (tenant_key, account_key, request_key, alert_type, count, total, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [(tenant, account, request, tipo, n, round(total, 2), timestamp)
                 for tipo, (n, total) in counts.items() if n],
            )
        return True

    def list_reports(self, client_id: str, account_id: str) -> list[dict[str, Any]]:
        tenant, account = self._keys(client_id, account_id)
        limit = (datetime.now(timezone.utc) - timedelta(days=self.retention_days)).isoformat()
        with closing(sqlite3.connect(self.db_path)) as conn:
            rows = conn.execute(
                """SELECT payload_json FROM finance_audits_v2
                WHERE tenant_key=? AND account_key=? AND created_at>=? ORDER BY created_at""",
                (tenant, account, limit),
            ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def purge_expired(self) -> int:
        """Explicit local maintenance action; only v2 records beyond retention."""
        cutoff = (datetime.now(timezone.utc) - timedelta(days=self.retention_days)).isoformat()
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("DELETE FROM finance_alerts_v2 WHERE created_at < ?", (cutoff,))
            cur = conn.execute("DELETE FROM finance_audits_v2 WHERE created_at < ?", (cutoff,))
            return cur.rowcount

    def delete_account(self, client_id: str, account_id: str) -> int:
        """Explicit local deletion of v2 summaries for precisely one account."""
        tenant, account = self._keys(client_id, account_id)
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("DELETE FROM finance_alerts_v2 WHERE tenant_key=? AND account_key=?", (tenant, account))
            cur = conn.execute("DELETE FROM finance_audits_v2 WHERE tenant_key=? AND account_key=?", (tenant, account))
            return cur.rowcount
