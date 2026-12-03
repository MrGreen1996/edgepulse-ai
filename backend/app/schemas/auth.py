from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=2, max_length=120, description="Username or E.164 phone number")
    password: str = Field(..., min_length=4, max_length=128)
    device_info: dict[str, Any] | None = None


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., min_length=16)


class LogoutRequest(BaseModel):
    refresh_token: str | None = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=4, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class MagicLoginRequest(BaseModel):
    token: str = Field(..., min_length=16)
    device_info: dict[str, Any] | None = None


class TelegramMiniAppAuthRequest(BaseModel):
    init_data: str = Field(..., min_length=10)
    device_info: dict[str, Any] | None = None


class InternalTelegramRegisterRequest(BaseModel):
    telegram_id: int
    contact_user_id: int
    phone_number: str = Field(..., min_length=5, max_length=32)
    full_name: str | None = Field(default=None, max_length=150)
    telegram_username: str | None = Field(default=None, max_length=64)
    locale: str = Field(default="fa", pattern="^(fa|en)$")


class UserSummary(BaseModel):
    id: UUID
    telegram_id: int | None
    phone_number: str
    username: str
    full_name: str | None
    locale: str
    timezone: str
    role: str
    onboarding_completed: bool = False
    tour_completed: bool = False
    history_import_consent: str = "PENDING"
    created_at: datetime


class TokenPairResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    expires_at: datetime
    user: UserSummary
