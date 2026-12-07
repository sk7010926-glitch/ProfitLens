"""PostgreSQL-backed sliding/window rate limiter and daily email circuit breaker."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import case, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.exceptions import RateLimitExceededError
from app.db.models import RateLimitBucket


class PostgresRateLimiter:
    """Atomic PostgreSQL rate-limit counters stored in rate_limit_buckets."""

    def check_not_exceeded(
        self,
        db: Session,
        *,
        bucket_key: str,
        limit: int,
        message: str = "Too many requests. Please wait before trying again.",
    ) -> None:
        """Raise 429 RateLimitExceededError if active bucket already reached limit."""
        now = datetime.now(timezone.utc)
        row = db.execute(
            select(RateLimitBucket.count, RateLimitBucket.expires_at).where(
                RateLimitBucket.bucket_key == bucket_key
            )
        ).first()
        if row and row.expires_at > now and row.count >= limit:
            retry_after = max(1, int((row.expires_at - now).total_seconds()))
            raise RateLimitExceededError(
                retry_after_seconds=retry_after,
                code="TOO_MANY_REQUESTS",
                message=message,
            )

    def increment_bucket(
        self,
        db: Session,
        *,
        bucket_key: str,
        window_seconds: int,
    ) -> tuple[int, datetime]:
        """Atomically increment (or reset if expired) a PostgreSQL rate-limit bucket."""
        now = datetime.now(timezone.utc)
        new_expires = now + timedelta(seconds=window_seconds)
        existing_expires = RateLimitBucket.expires_at

        stmt = pg_insert(RateLimitBucket).values(
            bucket_key=bucket_key,
            count=1,
            window_start=now,
            expires_at=new_expires,
        )
        upsert = stmt.on_conflict_do_update(
            index_elements=[RateLimitBucket.bucket_key],
            set_={
                "count": case(
                    (existing_expires <= now, 1),
                    else_=RateLimitBucket.count + 1,
                ),
                "window_start": case(
                    (existing_expires <= now, now),
                    else_=RateLimitBucket.window_start,
                ),
                "expires_at": case(
                    (existing_expires <= now, new_expires),
                    else_=RateLimitBucket.expires_at,
                ),
            },
        ).returning(RateLimitBucket.count, RateLimitBucket.expires_at)

        row = db.execute(upsert).one()
        db.commit()
        return int(row.count), row.expires_at

    def consume(
        self,
        db: Session,
        *,
        bucket_key: str,
        limit: int,
        window_seconds: int,
        message: str = "Too many requests. Please wait before trying again.",
    ) -> int:
        """Atomically increment bucket and raise 429 if limit is exceeded."""
        count, expires_at = self.increment_bucket(
            db, bucket_key=bucket_key, window_seconds=window_seconds
        )
        if count > limit:
            now = datetime.now(timezone.utc)
            retry_after = max(1, int((expires_at - now).total_seconds()))
            raise RateLimitExceededError(
                retry_after_seconds=retry_after,
                code="TOO_MANY_REQUESTS",
                message=message,
            )
        return count

    def clear_bucket(self, db: Session, *, bucket_key: str) -> None:
        """Delete a rate-limit bucket (used after successful login)."""
        bucket = db.get(RateLimitBucket, bucket_key)
        if bucket is not None:
            db.delete(bucket)
            db.commit()
