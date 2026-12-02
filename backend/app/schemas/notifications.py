from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

NotificationChannel = Literal["TELEGRAM", "WEB", "MT_PANEL", "FCM"]


class NotificationPreferenceOut(BaseModel):
    id: UUID
    user_id: UUID
    risk_alerts_channels: list[str]
    trade_qna_channels: list[str]
    debrief_channels: list[str]
    scalper_throttle_enabled: bool
    throttle_window_mins: int
    throttle_max_trades: int
    registered_devices_count: int


class NotificationPreferenceUpdate(BaseModel):
    risk_alerts_channels: list[NotificationChannel] | None = None
    trade_qna_channels: list[NotificationChannel] | None = None
    debrief_channels: list[NotificationChannel] | None = None
    scalper_throttle_enabled: bool | None = None
    throttle_window_mins: int | None = Field(default=None, ge=5, le=120)
    throttle_max_trades: int | None = Field(default=None, ge=1, le=20)


class FcmDeviceRegisterRequest(BaseModel):
    device_token: str = Field(..., min_length=16, max_length=512)
    platform: Literal["android", "ios", "web"] = "android"
    device_name: str | None = Field(default=None, max_length=120)
