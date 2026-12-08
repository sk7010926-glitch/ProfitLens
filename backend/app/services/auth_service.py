"""Authentication, passphrase policy, Argon2id hashing, and session lifecycle service."""

from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
import re
import secrets
import uuid

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Response
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.concurrency import ConcurrencyGuards
from app.core.config import Settings
from app.core.exceptions import (
    AuthenticationError,
    BadRequestError,
    ConflictError,
    ValidationAppError,
)
from app.core.logging import get_logger
from app.core.rate_limiter import PostgresRateLimiter
from app.db.models import (
    AuthSession,
    DatasetSession,
    EmailVerificationToken,
    PasswordResetToken,
    PendingBlobDeletion,
    User,
    ValidationErrorReport,
)
from app.services.blob_store import DatasetBlobStore
from app.services.email_service import EmailService

SESSION_COOKIE_NAME = "profitlens_session"
_COMMON_PASSWORDS_FILE = (
    Path(__file__).resolve().parents[1] / "core" / "common_passwords.txt"
)
_EMAIL_VERIFICATION_TTL = timedelta(hours=24)
_PASSWORD_RESET_TTL = timedelta(minutes=15)
_LAST_SEEN_THROTTLE = timedelta(seconds=60)

logger = get_logger("profitlens.auth")


def _load_common_passwords() -> frozenset[str]:
    """Load bundled offline compromised/common password blocklist."""
    if not _COMMON_PASSWORDS_FILE.is_file():
        return frozenset()
    return frozenset(
        line.strip().lower()
        for line in _COMMON_PASSWORDS_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    )


COMMON_PASSWORDS = _load_common_passwords()


def normalize_email(raw_email: str) -> str:
    """Normalize email address consistently before lookup or storage."""
    return raw_email.strip().lower()


def hash_token(raw_token: str) -> str:
    """Hash opaque session, verification, or reset tokens with SHA-256."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_token_pair() -> tuple[str, str]:
    """Generate 256-bit CSPRNG token and its SHA-256 hex digest."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)


def _opaque_bucket_hash(value: str) -> str:
    """Produce non-reversible identifier hash for rate-limit bucket keys."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:24]


def validate_password(
    password: str,
    *,
    email: str | None = None,
    full_name: str | None = None,
    current_password: str | None = None,
) -> None:
    """Enforce ProfitLens 15-128 char modern passphrase and offline blocklist policy."""
    issues: list[str] = []

    if len(password) < 15 or len(password) > 128:
        issues.append("Password must be between 15 and 128 characters long.")
    if len(password.encode("utf-8")) > 512:
        issues.append("Password exceeds maximum encoded byte length (512 bytes).")
    if password.strip() == "":
        issues.append("Password cannot consist only of whitespace.")
    if password and len(set(password)) <= 1:
        issues.append("Password cannot repeat a single character.")

    lowered = password.lower()
    if "profitlens" in lowered:
        issues.append("Password cannot contain the application name.")

    if email:
        norm_email = normalize_email(email)
        local_part = norm_email.split("@", 1)[0]
        if norm_email in lowered or (len(local_part) >= 4 and local_part in lowered):
            issues.append("Password cannot contain your email address or username.")

    if full_name:
        tokens = [
            tok
            for tok in re.split(r"[^a-z0-9]+", full_name.strip().lower())
            if len(tok) >= 4
        ]
        if any(tok in lowered for tok in tokens):
            issues.append("Password cannot contain parts of your display name.")

    if lowered.strip() in COMMON_PASSWORDS:
        issues.append(
            "This passphrase appears in a common or compromised password list."
        )

    if current_password is not None and password == current_password:
        issues.append("New password must differ from your current password.")

    if issues:
        raise ValidationAppError(
            code="PASSWORD_POLICY_FAILED",
            message=issues[0],
            details=[{"issue": msg} for msg in issues],
        )


def set_session_cookie(response: Response, raw_token: str, cfg: Settings) -> None:
    """Attach strictly host-only HttpOnly SameSite=Lax auth session cookie."""
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        max_age=cfg.auth_absolute_ttl_hours * 3600,
        path="/api",
        httponly=True,
        samesite="lax",
        secure=cfg.cookie_secure,
    )


def clear_session_cookie(response: Response, cfg: Settings) -> None:
    """Expire the host-only auth session cookie cleanly."""
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/api",
        httponly=True,
        samesite="lax",
        secure=cfg.cookie_secure,
    )


class AuthService:
    """Handles registration, Argon2id verification, sessions, email tokens, and accounts."""

    def __init__(
        self,
        *,
        cfg: Settings,
        concurrency: ConcurrencyGuards,
        rate_limiter: PostgresRateLimiter,
        email_service: EmailService,
    ) -> None:
        self.cfg = cfg
        self.concurrency = concurrency
        self.rate_limiter = rate_limiter
        self.email_service = email_service
        self._hasher = PasswordHasher(
            memory_cost=cfg.argon2_memory_cost_kib,
            time_cost=2,
            parallelism=1,
        )
        self._dummy_hash = self._hasher.hash(
            "profitlens-constant-time-unknown-email-guard"
        )

    def hash_password(self, password: str) -> str:
        """Hash password with Argon2id under bounded auth-hash concurrency."""
        with self.concurrency.acquire("auth_hash"):
            return self._hasher.hash(password)

    def verify_password(self, stored_hash: str, candidate: str) -> bool:
        """Verify candidate password against stored Argon2id PHC hash safely."""
        with self.concurrency.acquire("auth_hash"):
            try:
                return bool(self._hasher.verify(stored_hash, candidate))
            except (VerifyMismatchError, InvalidHashError, VerificationError):
                return False

    def _consume_email_limits(
        self, db: Session, *, purpose: str, norm_email: str
    ) -> None:
        email_hash = _opaque_bucket_hash(norm_email)
        self.rate_limiter.consume(
            db,
            bucket_key=f"email:{purpose}:{email_hash}",
            limit=3,
            window_seconds=3600,
            message="Too many verification or recovery emails requested. Please wait.",
        )
        day_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        self.rate_limiter.consume(
            db,
            bucket_key=f"email:daily:{day_key}",
            limit=self.cfg.max_daily_emails,
            window_seconds=86400,
            message="Daily email quota reached. Please try again tomorrow.",
        )

    def _create_session(self, db: Session, *, user_id: uuid.UUID) -> tuple[AuthSession, str]:
        now = datetime.now(timezone.utc)
        raw_token, token_digest = generate_token_pair()
        session = AuthSession(
            token_hash=token_digest,
            user_id=user_id,
            created_at=now,
            last_seen_at=now,
            expires_at=now + timedelta(hours=self.cfg.auth_absolute_ttl_hours),
        )
        db.add(session)
        return session, raw_token

    def register_user(
        self,
        db: Session,
        *,
        email: str,
        full_name: str,
        password: str,
        client_ip: str,
    ) -> tuple[User, str, bool]:
        """Register new unverified user, issue verification token, and start session."""
        ip_hash = _opaque_bucket_hash(client_ip)
        self.rate_limiter.consume(
            db,
            bucket_key=f"reg:hr:{ip_hash}",
            limit=3,
            window_seconds=3600,
            message="Too many registration attempts from this network. Please wait.",
        )
        self.rate_limiter.consume(
            db,
            bucket_key=f"reg:day:{ip_hash}",
            limit=10,
            window_seconds=86400,
            message="Daily registration limit reached from this network.",
        )

        norm_email = normalize_email(email)
        clean_name = full_name.strip()
        if not clean_name or len(clean_name) > 100:
            raise ValidationAppError(
                code="VALIDATION_FAILED",
                message="Display name must be between 1 and 100 characters.",
            )

        validate_password(password, email=norm_email, full_name=clean_name)

        existing = db.execute(
            select(User.id).where(User.email == norm_email)
        ).scalar_one_or_none()
        if existing is not None:
            raise ConflictError(
                code="EMAIL_ALREADY_EXISTS",
                message="An account with this email address already exists.",
            )

        self._consume_email_limits(db, purpose="verify", norm_email=norm_email)

        pw_hash = self.hash_password(password)
        now = datetime.now(timezone.utc)
        raw_verify_token, verify_digest = generate_token_pair()

        user = User(
            email=norm_email,
            full_name=clean_name,
            password_hash=pw_hash,
            email_verified=False,
            is_active=True,
        )
        db.add(user)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise ConflictError(
                code="EMAIL_ALREADY_EXISTS",
                message="An account with this email address already exists.",
            ) from exc

        db.add(
            EmailVerificationToken(
                user_id=user.id,
                token_hash=verify_digest,
                expires_at=now + _EMAIL_VERIFICATION_TTL,
            )
        )
        _, raw_session_token = self._create_session(db, user_id=user.id)
        db.commit()
        db.refresh(user)

        self.email_service.send_verification_email(
            to_email=user.email, token=raw_verify_token
        )
        logger.info(
            "User registered",
            extra={"event": "REGISTER", "user_id": str(user.id)},
        )
        return user, raw_session_token, True

    def verify_email_token(self, db: Session, *, raw_token: str) -> None:
        """Consume single-use 24h verification token and mark user verified."""
        now = datetime.now(timezone.utc)
        token_digest = hash_token(raw_token.strip())
        row = db.execute(
            select(EmailVerificationToken).where(
                EmailVerificationToken.token_hash == token_digest
            )
        ).scalar_one_or_none()

        if row is None or row.used_at is not None or row.expires_at <= now:
            raise BadRequestError(
                code="INVALID_TOKEN",
                message="Verification link is invalid or has expired.",
            )

        user = db.get(User, row.user_id)
        if user is None or not user.is_active:
            raise BadRequestError(
                code="INVALID_TOKEN",
                message="Verification link is invalid or has expired.",
            )

        row.used_at = now
        user.email_verified = True
        db.commit()

        logger.info(
            "User email verified",
            extra={"event": "EMAIL_VERIFIED", "user_id": str(user.id)},
        )

    def resend_verification(
        self,
        db: Session,
        *,
        email: str,
    ) -> None:
        """Re-issue single-use 24h verification token under email & daily limits."""
        norm_email = normalize_email(email)
        self._consume_email_limits(db, purpose="verify", norm_email=norm_email)

        user = db.execute(
            select(User).where(User.email == norm_email, User.is_active.is_(True))
        ).scalar_one_or_none()
        if user is None or user.email_verified:
            return

        now = datetime.now(timezone.utc)
        db.execute(
            update(EmailVerificationToken)
            .where(
                EmailVerificationToken.user_id == user.id,
                EmailVerificationToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
        raw_token, token_digest = generate_token_pair()
        db.add(
            EmailVerificationToken(
                user_id=user.id,
                token_hash=token_digest,
                expires_at=now + _EMAIL_VERIFICATION_TTL,
            )
        )
        db.commit()
        self.email_service.send_verification_email(to_email=user.email, token=raw_token)

    def login_user(
        self,
        db: Session,
        *,
        email: str,
        password: str,
        client_ip: str,
    ) -> tuple[User, str]:
        """Authenticate email + password with constant-cost unknown-email defense."""
        norm_email = normalize_email(email)
        fail_bucket = (
            f"login:fail:{_opaque_bucket_hash(client_ip)}:{_opaque_bucket_hash(norm_email)}"
        )
        self.rate_limiter.check_not_exceeded(
            db,
            bucket_key=fail_bucket,
            limit=5,
            message="Too many failed login attempts. Please wait one minute.",
        )

        user = db.execute(
            select(User).where(User.email == norm_email, User.is_active.is_(True))
        ).scalar_one_or_none()

        if user is None:
            self.verify_password(self._dummy_hash, password)
            self.rate_limiter.increment_bucket(
                db, bucket_key=fail_bucket, window_seconds=60
            )
            logger.warning(
                "Authentication failed for unknown/inactive account",
                extra={"event": "LOGIN_FAILURE"},
            )
            raise AuthenticationError(
                code="INVALID_CREDENTIALS",
                message="Invalid email or password.",
            )

        if not self.verify_password(user.password_hash, password):
            self.rate_limiter.increment_bucket(
                db, bucket_key=fail_bucket, window_seconds=60
            )
            logger.warning(
                "Authentication failed due to invalid credentials",
                extra={"event": "LOGIN_FAILURE", "user_id": str(user.id)},
            )
            raise AuthenticationError(
                code="INVALID_CREDENTIALS",
                message="Invalid email or password.",
            )

        if self._hasher.check_needs_rehash(user.password_hash):
            user.password_hash = self.hash_password(password)

        self.rate_limiter.clear_bucket(db, bucket_key=fail_bucket)
        _, raw_token = self._create_session(db, user_id=user.id)
        db.commit()
        db.refresh(user)

        logger.info(
            "User signed in",
            extra={"event": "LOGIN_SUCCESS", "user_id": str(user.id)},
        )
        return user, raw_token

    def request_password_reset(self, db: Session, *, email: str) -> None:
        """Issue single-use 15m password reset token without revealing account existence."""
        norm_email = normalize_email(email)
        self._consume_email_limits(db, purpose="reset", norm_email=norm_email)

        user = db.execute(
            select(User).where(User.email == norm_email, User.is_active.is_(True))
        ).scalar_one_or_none()
        if user is None:
            return

        now = datetime.now(timezone.utc)
        db.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
        raw_token, token_digest = generate_token_pair()
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=token_digest,
                expires_at=now + _PASSWORD_RESET_TTL,
            )
        )
        db.commit()
        self.email_service.send_password_reset_email(
            to_email=user.email, token=raw_token
        )

    def reset_password_with_token(
        self,
        db: Session,
        *,
        raw_token: str,
        new_password: str,
    ) -> None:
        """Verify 15m single-use token, update Argon2id hash, and revoke ALL sessions."""
        now = datetime.now(timezone.utc)
        token_digest = hash_token(raw_token.strip())
        row = db.execute(
            select(PasswordResetToken).where(
                PasswordResetToken.token_hash == token_digest
            )
        ).scalar_one_or_none()

        if row is None or row.used_at is not None or row.expires_at <= now:
            raise BadRequestError(
                code="INVALID_TOKEN",
                message="Password reset link is invalid or has expired.",
            )

        user = db.get(User, row.user_id)
        if user is None or not user.is_active:
            raise BadRequestError(
                code="INVALID_TOKEN",
                message="Password reset link is invalid or has expired.",
            )

        validate_password(new_password, email=user.email, full_name=user.full_name)
        user.password_hash = self.hash_password(new_password)
        row.used_at = now

        db.execute(
            update(AuthSession)
            .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()

        logger.info(
            "Password reset completed and all sessions revoked",
            extra={"event": "PASSWORD_RESET", "user_id": str(user.id)},
        )

    def validate_session_token(
        self, db: Session, *, raw_token: str | None
    ) -> tuple[AuthSession, User]:
        """Validate host-only session cookie token, idle TTL, and absolute TTL."""
        if not raw_token:
            raise AuthenticationError(
                code="AUTH_REQUIRED",
                message="Authentication is required.",
                clear_session_cookie=True,
            )

        token_digest = hash_token(raw_token)
        result = db.execute(
            select(AuthSession, User)
            .join(User, User.id == AuthSession.user_id)
            .where(AuthSession.token_hash == token_digest)
        ).first()
        if result is None:
            raise AuthenticationError(
                code="AUTH_SESSION_EXPIRED",
                message="Your session has expired. Please log in again.",
                clear_session_cookie=True,
            )

        auth_session, user = result
        now = datetime.now(timezone.utc)
        idle_cutoff = auth_session.last_seen_at + timedelta(
            minutes=self.cfg.auth_idle_ttl_minutes
        )

        if (
            not user.is_active
            or auth_session.revoked_at is not None
            or auth_session.expires_at <= now
            or idle_cutoff <= now
        ):
            if auth_session.revoked_at is None:
                auth_session.revoked_at = now
                db.commit()
            raise AuthenticationError(
                code="AUTH_SESSION_EXPIRED",
                message="Your session has expired. Please log in again.",
                clear_session_cookie=True,
            )

        if now - auth_session.last_seen_at >= _LAST_SEEN_THROTTLE:
            auth_session.last_seen_at = now
            db.commit()

        return auth_session, user

    def logout_session(self, db: Session, *, raw_token: str | None) -> None:
        """Revoke current server-side session if present."""
        if not raw_token:
            return
        now = datetime.now(timezone.utc)
        token_digest = hash_token(raw_token)
        session = db.execute(
            select(AuthSession).where(
                AuthSession.token_hash == token_digest,
                AuthSession.revoked_at.is_(None),
            )
        ).scalar_one_or_none()
        if session is not None:
            session.revoked_at = now
            db.commit()
            logger.info(
                "User signed out",
                extra={"event": "LOGOUT", "user_id": str(session.user_id)},
            )

    def update_profile(self, db: Session, *, user: User, full_name: str) -> User:
        """Update authenticated user's display name."""
        clean_name = full_name.strip()
        if not clean_name or len(clean_name) > 100:
            raise ValidationAppError(
                code="VALIDATION_FAILED",
                message="Display name must be between 1 and 100 characters.",
            )
        user.full_name = clean_name
        db.commit()
        db.refresh(user)
        return user

    def change_password(
        self,
        db: Session,
        *,
        user: User,
        current_session: AuthSession,
        current_password: str,
        new_password: str,
    ) -> int:
        """Verify current password, update Argon2id hash, and revoke other sessions."""
        if not self.verify_password(user.password_hash, current_password):
            raise AuthenticationError(
                code="INVALID_CREDENTIALS",
                message="Current password is incorrect.",
            )

        validate_password(
            new_password,
            email=user.email,
            full_name=user.full_name,
            current_password=current_password,
        )

        now = datetime.now(timezone.utc)
        user.password_hash = self.hash_password(new_password)
        revoked_result = db.execute(
            update(AuthSession)
            .where(
                AuthSession.user_id == user.id,
                AuthSession.id != current_session.id,
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        db.commit()
        revoked_count = int(revoked_result.rowcount or 0)

        logger.info(
            "User password changed",
            extra={
                "event": "PASSWORD_CHANGE",
                "user_id": str(user.id),
                "revoked_other_sessions": revoked_count,
            },
        )
        return revoked_count

    def get_user_quota_summary(self, db: Session, *, user_id: uuid.UUID) -> dict[str, int]:
        """Return active dataset count and compressed byte usage for authenticated user."""
        row = db.execute(
            select(
                func.count(DatasetSession.dataset_id),
                func.coalesce(func.sum(DatasetSession.compressed_size_bytes), 0),
            ).where(
                DatasetSession.owner_user_id == user_id,
                DatasetSession.status.in_(("uploading", "active")),
            )
        ).one()
        report_bytes = db.execute(
            select(func.coalesce(func.sum(ValidationErrorReport.compressed_size_bytes), 0)).where(
                ValidationErrorReport.owner_user_id == user_id,
                ValidationErrorReport.status == "active",
            )
        ).scalar_one()
        return {
            "active_datasets": int(row[0] or 0),
            "max_datasets": self.cfg.max_user_datasets,
            "storage_used_bytes": int(row[1] or 0) + int(report_bytes or 0),
            "max_storage_bytes": self.cfg.max_user_storage_mb * 1024 * 1024,
        }

    def delete_account(
        self,
        db: Session,
        *,
        user: User,
        current_password: str,
        blob_store: DatasetBlobStore,
    ) -> None:
        """Re-authenticate, queue blobs in outbox, cascade DB user deletion, and purge blobs."""
        if not self.verify_password(user.password_hash, current_password):
            raise AuthenticationError(
                code="INVALID_CREDENTIALS",
                message="Current password is incorrect.",
            )

        user_id_str = str(user.id)
        blob_keys = list(
            db.execute(
                select(DatasetSession.blob_key).where(
                    DatasetSession.owner_user_id == user.id
                )
            ).scalars()
        )
        report_keys = list(
            db.execute(
                select(ValidationErrorReport.blob_key).where(
                    ValidationErrorReport.owner_user_id == user.id
                )
            ).scalars()
        )
        unique_keys = list(dict.fromkeys(k for k in (blob_keys + report_keys) if k))

        if unique_keys:
            now = datetime.now(timezone.utc)
            stmt = pg_insert(PendingBlobDeletion).values(
                [
                    {
                        "id": uuid.uuid4(),
                        "blob_key": key,
                        "retry_count": 0,
                        "next_retry_at": now,
                    }
                    for key in unique_keys
                ]
            )
            db.execute(stmt.on_conflict_do_nothing(index_elements=["blob_key"]))

        db.delete(user)
        db.commit()

        logger.info(
            "User account deleted and DB records cascaded",
            extra={
                "event": "ACCOUNT_DELETED",
                "user_id": user_id_str,
                "queued_blobs": len(unique_keys),
            },
        )

        for key in unique_keys:
            try:
                blob_store.delete_prefix(key)
                outbox_row = db.execute(
                    select(PendingBlobDeletion).where(
                        PendingBlobDeletion.blob_key == key
                    )
                ).scalar_one_or_none()
                if outbox_row is not None:
                    db.delete(outbox_row)
                    db.commit()
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                logger.warning(
                    "Deferred blob deletion retained in outbox",
                    extra={
                        "event": "BLOB_DELETE_DEFERRED",
                        "error_type": exc.__class__.__name__,
                    },
                )

    def admin_reset_password_cli(
        self,
        db: Session,
        *,
        email: str,
        new_password: str,
    ) -> str:
        """Local admin password reset helper revoking all active sessions."""
        norm_email = normalize_email(email)
        user = db.execute(
            select(User).where(User.email == norm_email)
        ).scalar_one_or_none()
        if user is None:
            raise BadRequestError(
                code="USER_NOT_FOUND",
                message="No account found for the supplied email.",
            )

        validate_password(new_password, email=user.email, full_name=user.full_name)
        now = datetime.now(timezone.utc)
        user.password_hash = self.hash_password(new_password)
        db.execute(
            update(AuthSession)
            .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()

        logger.info(
            "Local CLI password reset completed",
            extra={"event": "CLI_PASSWORD_RESET", "user_id": str(user.id)},
        )
        return str(user.id)
