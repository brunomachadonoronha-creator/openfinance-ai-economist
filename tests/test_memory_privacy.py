import json
import sqlite3
import pytest
from src.memory import FinanceMemory
from src.orchestrator import executar_ciclo_completo
from src.pii_masker import mascarar_pii


def test_mascaramento_basico():
    r = mascarar_pii("CPF 000.000.000-00 CNPJ 00.000.000/0000-00 e-mail teste@example.invalid telefone +55 86 99999-0000 conta: 12345-6 cartão 0000 0000 0000 0000")
    for texto in ("000.000.000-00", "00.000.000/0000-00", "teste@example.invalid", "99999-0000", "12345-6", "0000 0000 0000 0000"):
        assert texto not in r


def test_local_store_whitelist_idempotency_and_isolation(tmp_path, entrada):
    path = tmp_path / "local.db"
    memory = FinanceMemory(path, identity_key=b"k"*32)
    report = executar_ciclo_completo("", "", **entrada)
    # Even if a caller adds sensitive unexpected fields, they are never stored.
    report["extra"] = "DADO-PRIVADO-FICTICIO"
    report["auditoria"]["plano_aprovado"].append("CPF FICTICIO 000.000.000-00")
    assert memory.save_report("tenant-ficticio1", "account-ficticia", "request-1", report)
    assert not memory.save_report("tenant-ficticio1", "account-ficticia", "request-1", report)
    assert memory.save_report("tenant-ficticio2", "account-ficticia", "request-1", report)
    assert len(memory.list_reports("tenant-ficticio1", "account-ficticia")) == 1
    assert not memory.list_reports("tenant-ficticio1", "outra")
    assert not memory.list_reports("tenant-ficticio3", "account-ficticia")
    with sqlite3.connect(path) as conn:
        raw = json.dumps(conn.execute("SELECT * FROM finance_audits_v2").fetchall())
        raw += json.dumps(conn.execute("SELECT * FROM finance_alerts_v2").fetchall())
    for private in ("DADO-PRIVADO-FICTICIO", "000.000.000-00", "example.invalid", "tenant-ficticio1", "account-ficticia", "request-1"):
        assert private not in raw
    assert memory.delete_account("tenant-ficticio1", "account-ficticia") == 1
    assert not memory.list_reports("tenant-ficticio1", "account-ficticia")
    assert len(memory.list_reports("tenant-ficticio2", "account-ficticia")) == 1


def test_retencao_explicita_e_legado_intacto(tmp_path, entrada):
    path = tmp_path / "local.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE audit_logs (payload_json TEXT)")
        conn.execute("INSERT INTO audit_logs VALUES ('legacy-placeholder')")
    memory = FinanceMemory(path, identity_key=b"k"*32, retention_days=1)
    report = executar_ciclo_completo("", "", **entrada)
    memory.save_report("a", "b", "r", report)
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE finance_audits_v2 SET created_at='2000-01-01T00:00:00+00:00'")
        conn.execute("UPDATE finance_alerts_v2 SET created_at='2000-01-01T00:00:00+00:00'")
    assert memory.list_reports("a", "b") == []
    assert memory.purge_expired() == 1
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT count(*) FROM finance_alerts_v2").fetchone()[0] == 0
        assert conn.execute("SELECT payload_json FROM audit_logs").fetchone()[0] == "legacy-placeholder"


def test_explicit_key_required(tmp_path):
    with pytest.raises(ValueError):
        FinanceMemory(tmp_path / "no.db", identity_key=b"small")
    assert not (tmp_path / "no.db").exists()
