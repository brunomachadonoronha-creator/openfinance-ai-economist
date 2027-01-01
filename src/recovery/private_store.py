"""Explicit opt-in encrypted single-operator storage. Never exposed by the public demo."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
from typing import Annotated, Callable
from cryptography.fernet import Fernet, InvalidToken
from pydantic import Field
from src.recovery.models import CheckIn, RecoveryInput, StrictModel
from src.recovery.notifications import DispatchRecord, NotificationPreferences, PushSubscription


class PrivateState(StrictModel):
    case: RecoveryInput | None = None
    last_check_in: CheckIn | None = None
    subscription: PushSubscription | None = None
    preferences: NotificationPreferences = Field(default_factory=NotificationPreferences)
    journal: Annotated[list[DispatchRecord], Field(max_length=10000)] = Field(default_factory=list)


class PrivateStore:
    def __init__(self, path: str | Path, key: bytes):
        self.path=Path(path)
        self.fernet=Fernet(key)
        try:
            fd=os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
            os.close(fd)
        except FileExistsError:
            pass
        with closing(sqlite3.connect(self.path,timeout=10)) as c,c:
            c.execute("CREATE TABLE IF NOT EXISTS recovery_private_v1 (id INTEGER PRIMARY KEY CHECK(id=1), encrypted BLOB NOT NULL)")
            c.execute("INSERT OR IGNORE INTO recovery_private_v1 VALUES (1,?)", (self._encode(PrivateState()),))

    def _encode(self,state):
        return self.fernet.encrypt(state.model_dump_json().encode())

    def _decode(self,value):
        try:
            return PrivateState.model_validate_json(self.fernet.decrypt(value))
        except (InvalidToken,ValueError):
            raise RuntimeError("Não foi possível decifrar o estado local.") from None

    def read(self) -> PrivateState:
        with closing(sqlite3.connect(self.path,timeout=10)) as c:
            return self._decode(c.execute("SELECT encrypted FROM recovery_private_v1 WHERE id=1").fetchone()[0])

    def update(self, mutator: Callable[[PrivateState], PrivateState]) -> PrivateState:
        with closing(sqlite3.connect(self.path,timeout=10)) as c,c:
            c.execute("BEGIN IMMEDIATE")
            state=self._decode(c.execute("SELECT encrypted FROM recovery_private_v1 WHERE id=1").fetchone()[0])
            new=mutator(state)
            new=PrivateState.model_validate(new.model_dump())
            c.execute("UPDATE recovery_private_v1 SET encrypted=? WHERE id=1", (self._encode(new),))
            return new
