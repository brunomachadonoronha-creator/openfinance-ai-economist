import sqlite3
import json
from datetime import datetime
from typing import Dict, Any

class FinanceMemory:
    def __init__(self, db_path: str = "gestor_financeiro.db"):
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id TEXT,
                account_id TEXT,
                tipo_alerta TEXT,
                descricao TEXT,
                valor REAL,
                status TEXT DEFAULT 'ABERTO',
                created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id TEXT,
                status_auditoria TEXT,
                payload_json TEXT,
                created_at TEXT
            );
        """)
        self.conn.commit()

    def save_alert(self, client_id: str, account_id: str, tipo: str, desc: str, valor: float):
        cur = self.conn.execute(
            "SELECT 1 FROM alerts WHERE client_id=? AND account_id=? AND descricao=? AND status='ABERTO'",
            (client_id, account_id, desc),
        )
        if not cur.fetchone():
            self.conn.execute(
                "INSERT INTO alerts (client_id, account_id, tipo_alerta, descricao, valor, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (client_id, account_id, tipo, desc, valor, datetime.utcnow().isoformat()),
            )
            self.conn.commit()

    def save_audit(self, client_id: str, status: str, payload: Dict[str, Any]):
        self.conn.execute(
            "INSERT INTO audit_logs (client_id, status_auditoria, payload_json, created_at) VALUES (?, ?, ?, ?)",
            (client_id, status, json.dumps(payload, ensure_ascii=False), datetime.utcnow().isoformat()),
        )
        self.conn.commit()
