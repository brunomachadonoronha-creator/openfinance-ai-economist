"""Optional Web Push dispatch. Requires local authorization, opt-in and VAPID setup."""
from datetime import datetime, timezone
import argparse
import json
import os
import time
from typing import Callable
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from src.recovery.engine import check_in
from src.recovery.models import CheckIn
from src.recovery.notifications import DispatchRecord, PushSubscription, generic_payload, select_notifications
from src.recovery.private_store import PrivateStore


def webpush_sender(subscription: PushSubscription, payload: dict, private_key_path: str, subject: str) -> str:
    """Actual protocol implementation; never run until explicitly configured.
    HTTP endpoint is validated at model entry and again before sending.
    """
    if not subject.startswith(("mailto:", "https://")):
        raise ValueError("RECOVERY_VAPID_SUBJECT inválido.")
    from pywebpush import WebPushException, webpush
    import requests
    subscription = PushSubscription.model_validate(subscription.model_dump())
    endpoint = urlsplit(subscription.endpoint)
    # Block redirects instead of sending push data to a different host.
    with requests.Session() as session:
        session.max_redirects = 0
        session.trust_env = False
        try:
            webpush(subscription_info=subscription.model_dump(),data=json.dumps(payload),
                    vapid_private_key=private_key_path,
                    vapid_claims={"sub":subject,"aud":f"https://{endpoint.hostname}"},
                    ttl=3600,timeout=10,requests_session=session)
            return "sent"
        except WebPushException as exc:
            status=getattr(exc.response,"status_code",None)
            return "gone" if status in (404,410) else "failed"
        except (requests.RequestException,ValueError,OSError):
            return "failed"  # never print endpoint, keys or server response


def dispatch_once(store: PrivateStore, now: datetime,
                  sender: Callable[[PushSubscription,dict],str]) -> dict:
    """Reserve only allowed events, then send once. No blind retries on failure."""
    reserved = []
    def reserve(state):
        if not state.case or not state.subscription or not state.preferences.enabled:
            return state
        local=now.astimezone(ZoneInfo(state.preferences.timezone))
        today=local.date()
        if today < state.case.as_of:
            return state
        last=state.last_check_in
        # Do not present stale balances as today's measurements.
        fresh=last is not None and last.today==today
        check=CheckIn(case=state.case,today=today,progress=last.progress if last else [],
                      current_cash=last.current_cash if fresh else None,
                      actual_monthly_income=last.actual_monthly_income if fresh else None,
                      actual_monthly_expenses=last.actual_monthly_expenses if fresh else None)
        result=check_in(check)
        eligible=select_notifications(result["alerts"],state.preferences,state.journal,now)
        remaining_capacity=max(0,10000-len(state.journal))
        for alert in eligible[:remaining_capacity]:
            record=DispatchRecord(alert_id=alert["id"],day=today.isoformat(),status="reserved")
            state.journal.append(record)
            reserved.append((record, state.subscription))
        return state
    store.update(reserve)
    outcomes=[]
    for record,subscription in reserved:
        current=store.read()
        if not current.preferences.enabled or current.subscription != subscription:
            outcome="failed"
        else:
            try:
                outcome=sender(subscription,generic_payload(record.alert_id))
            except Exception:
                outcome="failed"  # uncertain outcome is not automatically retried
            if outcome not in ("sent","failed","gone"):
                outcome="failed"
        def finalize(state):
            for item in state.journal:
                if item.alert_id==record.alert_id and item.status=="reserved":
                    item.status=outcome
            if outcome=="gone" and state.subscription==subscription:
                state.subscription=None
                state.preferences.enabled=False
            return state
        store.update(finalize)
        outcomes.append(outcome)
    return {"reserved":len(reserved),"sent":outcomes.count("sent"),
            "failed":outcomes.count("failed"),"expired_subscription":outcomes.count("gone")}


def main():
    parser=argparse.ArgumentParser(description="Worker local de alertas Web Push.")
    parser.add_argument("--interval-seconds",type=int,default=0,help="0: executar uma vez; 60-3600: repetir.")
    args=parser.parse_args()
    if args.interval_seconds != 0 and not 60 <= args.interval_seconds <= 3600:
        parser.error("Use 0 ou um intervalo de 60 a 3600 segundos.")
    if os.environ.get("RECOVERY_ENABLE_PUSH")!="1":
        print("Web Push desativado.");return
    key=os.environ["RECOVERY_STORAGE_KEY"].encode()
    path=os.environ["RECOVERY_DB_PATH"]
    private_key=os.environ["RECOVERY_VAPID_PRIVATE_KEY_FILE"]
    subject=os.environ["RECOVERY_VAPID_SUBJECT"]
    store=PrivateStore(path,key)
    while True:
        result=dispatch_once(store,datetime.now(timezone.utc),
                             lambda sub,payload:webpush_sender(sub,payload,private_key,subject))
        print(json.dumps(result),flush=True)
        if not args.interval_seconds:
            break
        time.sleep(args.interval_seconds)


if __name__=="__main__":
    main()
