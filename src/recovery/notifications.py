"""Supervised alert scheduling: opt-in, quiet hours, daily cap, stable IDs."""
from datetime import datetime, time
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import base64
from urllib.parse import urlsplit
from pydantic import Field, field_validator
from src.recovery.models import StrictModel


class NotificationPreferences(StrictModel):
    enabled: bool = False
    timezone: str = Field(default="America/Fortaleza", max_length=64)
    quiet_start_hour: int = Field(default=21, ge=0, le=23)
    quiet_end_hour: int = Field(default=8, ge=0, le=23)
    daily_limit: int = Field(default=3, ge=1, le=5)

    @field_validator("timezone")
    @classmethod
    def zone_exists(cls, v):
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Fuso horário IANA inválido.") from None
        return v


class DispatchRecord(StrictModel):
    alert_id: str
    day: str
    status: Literal["reserved", "sent", "failed", "gone"]


# Fixed, known browser push services. No arbitrary host, IP, userinfo, redirects
# or caller-controlled URL parameters outside the actual subscription endpoint.
PUSH_HOSTS = frozenset(("fcm.googleapis.com","updates.push.services.mozilla.com","web.push.apple.com"))


class SubscriptionKeys(StrictModel):
    p256dh: str = Field(max_length=120)
    auth: str = Field(max_length=40)

    @field_validator("p256dh","auth")
    @classmethod
    def validate_key(cls,v,info):
        try:
            raw = base64.b64decode(v + "=" * ((4-len(v)%4)%4), altchars=b"-_",validate=True)
        except (ValueError, UnicodeError):
            raise ValueError("Chave de assinatura Web Push inválida.") from None
        length = 65 if info.field_name == "p256dh" else 16
        if len(raw) != length or (length==65 and raw[0]!=4):
            raise ValueError("Chave de assinatura Web Push inválida.")
        return v


class PushSubscription(StrictModel):
    endpoint: str = Field(max_length=2048)
    keys: SubscriptionKeys

    @field_validator("endpoint")
    @classmethod
    def allowed_endpoint(cls,v):
        p=urlsplit(v)
        try:
            valid=(p.scheme=="https" and p.hostname in PUSH_HOSTS and p.port in (None,443)
                   and p.username is None and p.password is None and not p.fragment
                   and p.path.startswith("/") and len(p.path)>10
                   and not any(c.isspace() for c in v))
        except ValueError:
            valid=False
        if not valid:
            raise ValueError("Endpoint de Web Push indisponível ou não autorizado.")
        return v


def select_notifications(alerts: list[dict], prefs: NotificationPreferences, journal: list[DispatchRecord],
                         now: datetime) -> list[dict]:
    if now.tzinfo is None:
        raise ValueError("Hora de envio exige fuso.")
    if not prefs.enabled:
        return []
    local=now.astimezone(ZoneInfo(prefs.timezone))
    start,end=prefs.quiet_start_hour,prefs.quiet_end_hour
    hour=local.hour
    quiet = (start<=hour<end if start<end else (hour>=start or hour<end) if start>end else False)
    if quiet:
        return []
    day=local.date().isoformat()
    count=sum(j.day==day for j in journal)
    used={j.alert_id for j in journal}  # even failed/unknown attempts are not blindly retried
    eligible = [a for a in alerts if a["id"] not in used]
    # Priority order is deterministic, not sensitive amounts in the push body.
    eligible.sort(key=lambda a: ({"critica":0,"alta":1,"normal":2}.get(a["priority"],2),a["id"]))
    unique=[]
    for a in eligible:
        if a["id"] not in used:
            unique.append(a)
            used.add(a["id"])
    return unique[:max(0,prefs.daily_limit-count)]


def generic_payload(alert_id: str) -> dict:
    """Lock-screen preview contains no financial figures, contract names or URLs."""
    return {"title":"Sinergia IA", "body":"Há uma atualização no seu plano. Abra o painel para revisar.",
            "tag":"review-"+alert_id[:40]}
