import base64
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import ValidationError
from src.recovery.examples import example_case
from src.recovery.notifications import NotificationPreferences, PushSubscription, DispatchRecord, generic_payload, select_notifications
from src.recovery.private_store import PrivateStore
from src.recovery.private_api import create_private_app
from src.recovery.push_worker import dispatch_once, webpush_sender


def sub(endpoint="https://fcm.googleapis.com/fcm/send/synthetic-fixture-endpoint"):
    return PushSubscription(endpoint=endpoint,keys={"p256dh":base64.urlsafe_b64encode(b"\x04"+b"x"*64).decode().rstrip("="),
                                                    "auth":base64.urlsafe_b64encode(b"x"*16).decode().rstrip("=")})


def test_quiet_hours_opt_in_daily_limit_and_dedupe():
    alerts=[{"id":"one","priority":"normal"},{"id":"two","priority":"critica"},{"id":"three","priority":"alta"},{"id":"two","priority":"critica"}]
    daytime=datetime(2027,1,1,15,tzinfo=timezone.utc) # noon BRT
    night=datetime(2027,1,1,3,tzinfo=timezone.utc)
    prefs=NotificationPreferences(enabled=True,daily_limit=2)
    assert select_notifications(alerts,NotificationPreferences(),[],daytime)==[]
    assert select_notifications(alerts,prefs,[],night)==[]
    assert [x["id"] for x in select_notifications(alerts,prefs,[],daytime)]==["two","three"]
    journal=[DispatchRecord(alert_id="two",day="2027-01-01",status="sent")]
    assert [x["id"] for x in select_notifications(alerts,prefs,journal,daytime)]==["three"]
    assert select_notifications(alerts,prefs,journal+[DispatchRecord(alert_id="three",day="2027-01-01",status="failed")],daytime)==[]


@pytest.mark.parametrize("url",["http://fcm.googleapis.com/pathlongenough","https://127.0.0.1/private/path","https://fcm.googleapis.com.evil.invalid/longpath",
                                "https://fcm.googleapis.com:8443/pathlongenough","https://user@fcm.googleapis.com/pathlongenough","https://fcm.googleapis.com/pathlongenough#x"])
def test_push_endpoint_strict(url):
    with pytest.raises(ValidationError):
        sub(url)


def test_encryption_and_worker_single_dispatch(tmp_path):
    path=tmp_path/"private.db";key=Fernet.generate_key();store=PrivateStore(path,key)
    now=datetime(2027,1,1,15,tzinfo=timezone.utc)
    called=[]
    def sender(subscription,payload):
        called.append((subscription,payload))
        assert "R$" not in str(payload) and "Cota" not in str(payload)
        return "sent"
    def set_case(s):
        s.case=example_case("PF",date(2027,1,1));s.preferences=NotificationPreferences(enabled=False)
        s.subscription=sub();return s
    store.update(set_case)
    assert dispatch_once(store,now,sender)["sent"]==0
    def enable(s):
        s.preferences.enabled=True;s.preferences.daily_limit=2;return s
    store.update(enable)
    assert dispatch_once(store,now,sender)["sent"]==2
    assert dispatch_once(store,now,sender)["sent"]==0
    assert len(called)==2
    with sqlite3.connect(path) as c:
        encrypted=c.execute("SELECT encrypted FROM recovery_private_v1").fetchone()[0]
    assert b"Cr" not in encrypted[:4] # ciphertext, not JSON
    assert b"synthetic-fixture-endpoint" not in encrypted
    assert b"Moradia" not in encrypted
    assert len(PrivateStore(path,key).read().journal)==2
    with pytest.raises(RuntimeError):
        PrivateStore(path,Fernet.generate_key()).read()


def test_expired_subscription_turns_off(tmp_path):
    store=PrivateStore(tmp_path/"private.db",Fernet.generate_key())
    def enable(s):
        s.case=example_case("PF",date(2027,1,1))
        s.subscription=sub();s.preferences=NotificationPreferences(enabled=True,daily_limit=2);return s
    store.update(enable)
    now=datetime(2027,1,1,15,tzinfo=timezone.utc)
    count=[]
    r=dispatch_once(store,now,lambda *_:(count.append(1) or "gone"))
    assert r["expired_subscription"]==1
    assert len(count)==1
    assert store.read().subscription is None and not store.read().preferences.enabled


def test_webpush_adapter_mock_no_network(monkeypatch):
    captured=[]
    def mock(**kw):
        captured.append(kw)
        assert kw["requests_session"].max_redirects==0
        assert kw["requests_session"].trust_env is False
        assert kw["vapid_claims"]["aud"]=="https://fcm.googleapis.com"
        assert "Saldo" not in kw["data"]
    monkeypatch.setattr("pywebpush.webpush",mock)
    assert webpush_sender(sub(),generic_payload("synthetic-id"),"/synthetic/key","mailto:fake@example.invalid")=="sent"
    assert len(captured)==1


def test_private_local_auth_opt_in_and_revocation(tmp_path):
    store=PrivateStore(tmp_path/"private.db",Fernet.generate_key())
    token="synthetic-local-fixture-token-only-123"
    app=create_private_app(store,local_token=token,enable_push=True,vapid_public_key=sub().keys.p256dh)
    h={"X-Local-Key":token}
    with TestClient(app,base_url="http://localhost") as c:
        assert c.get("/private/state").status_code==401
        assert c.get("/private/state",headers=h).status_code==200
        assert c.get("/sw.js").status_code==200
        case=example_case("PF",date(2027,1,1)).model_dump(mode="json")
        assert c.put("/private/case",headers=h,json=case).status_code==200
        assert c.post("/private/review",headers=h,json={"today":"2027-01-09","current_cash":0}).json()["alerts"]
        p={"subscription":sub().model_dump(),"preferences":{"enabled":True}}
        assert c.post("/private/subscription",headers=h,json=p).status_code==200
        assert c.get("/private/config",headers=h).json()["subscribed"] is True
        assert c.delete("/private/subscription",headers=h).status_code==200
        assert not store.read().preferences.enabled
        assert c.delete("/private/case",headers=h).status_code==200
        assert store.read().case is None and store.read().last_check_in is None
