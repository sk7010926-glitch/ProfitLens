"""Strict Pydantic v2 schemas for Phase 4 authentication and user management."""

from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class StrictSchema(BaseModel):
    """Base schema rejecting unexpected fields per SEC-05."""

    model_config = ConfigDict(extra="forbid")


class RegisterRequest(StrictSchema):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=512)


class LoginRequest(StrictSchema):
    email: EmailStr
    password: str = Field(min_length=1, max_length=512)


class VerifyEmailRequest(StrictSchema):
    token: str = Field(min_length=1, max_length=512)


class ResendVerificationRequest(StrictSchema):
    email: EmailStr | None = None


class ForgotPasswordRequest(StrictSchema):
    email: EmailStr


class ResetPasswordRequest(StrictSchema):
    token: str = Field(min_length=1, max_length=512)
    new_password: str = Field(min_length=1, max_length=512)


class UpdateProfileRequest(StrictSchema):
    full_name: str = Field(min_length=1, max_length=100)


class ChangePasswordRequest(StrictSchema):
    current_password: str = Field(min_length=1, max_length=512)
    new_password: str = Field(min_length=1, max_length=512)


class DeleteAccountRequest(StrictSchema):
    current_password: str = Field(min_length=1, max_length=512)


class UserOut(BaseModel):
    """Public user profile returned by auth endpoints (never exposes password_hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    email_verified: bool
    created_at: datetime


class QuotaSummaryOut(BaseModel):
    active_datasets: int
    max_datasets: int
    storage_used_bytes: int
    max_storage_bytes: int


class RegisterResponse(BaseModel):
    user: UserOut
    verification_sent: bool


class AuthUserResponse(BaseModel):
    user: UserOut


class MeResponse(BaseModel):
    user: UserOut
    quota: QuotaSummaryOut


class MessageResponse(BaseModel):
    message: str


class ChangePasswordResponse(BaseModel):
    message: str
    revoked_other_sessions: int
