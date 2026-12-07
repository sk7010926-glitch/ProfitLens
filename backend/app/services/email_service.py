"""Transactional email abstraction supporting safe local dev/test & cloud adapters."""

from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger("profitlens.email")


@dataclass(frozen=True)
class DispatchedEmail:
    """In-memory representation of a rendered verification or reset email."""

    to_email: str
    subject: str
    purpose: str
    token: str
    body_text: str


class EmailService(ABC):
    """Abstract email sender for verification and password-reset flows."""

    @abstractmethod
    def send_verification_email(self, *, to_email: str, token: str) -> None:
        """Dispatch single-use email verification instructions."""

    @abstractmethod
    def send_password_reset_email(self, *, to_email: str, token: str) -> None:
        """Dispatch single-use password-reset instructions."""


class ConsoleEmailService(EmailService):
    """Safe local/test email adapter keeping PII/tokens out of structured logs."""

    def __init__(self, *, max_outbox: int = 200) -> None:
        self.outbox: deque[DispatchedEmail] = deque(maxlen=max_outbox)

    def send_verification_email(self, *, to_email: str, token: str) -> None:
        self.outbox.append(
            DispatchedEmail(
                to_email=to_email,
                subject="Verify your ProfitLens email address",
                purpose="email_verification",
                token=token,
                body_text=(
                    "Submit this one-time verification code via POST /api/auth/verify-email "
                    f"(valid for 24 hours): {token}"
                ),
            )
        )
        logger.info(
            "Verification email queued in local outbox",
            extra={"event": "EMAIL_DISPATCHED", "purpose": "email_verification"},
        )

    def send_password_reset_email(self, *, to_email: str, token: str) -> None:
        self.outbox.append(
            DispatchedEmail(
                to_email=to_email,
                subject="Reset your ProfitLens password",
                purpose="password_reset",
                token=token,
                body_text=(
                    "Submit this one-time reset token via POST /api/auth/reset-password "
                    f"(valid for 15 minutes): {token}"
                ),
            )
        )
        logger.info(
            "Password reset email queued in local outbox",
            extra={"event": "EMAIL_DISPATCHED", "purpose": "password_reset"},
        )


def create_email_service(cfg: Settings) -> EmailService:
    """Create configured EmailService instance (local console adapter by default)."""
    # Cloud adapters (brevo/resend) plug in here once API keys are configured in deployment.
    del cfg
    return ConsoleEmailService()
