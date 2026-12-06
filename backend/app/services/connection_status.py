from __future__ import annotations

from datetime import datetime, timezone


def is_ea_connected(last_heartbeat_at: datetime | None, now: datetime | None = None) -> bool:
    if last_heartbeat_at is None:
        return False
    heartbeat = last_heartbeat_at.replace(tzinfo=timezone.utc) if last_heartbeat_at.tzinfo is None else last_heartbeat_at
    age = ((now or datetime.now(timezone.utc)) - heartbeat).total_seconds()
    return -5 <= age <= 25
