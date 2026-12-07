"""HTTP middleware package for ProfitLens."""

from app.middleware.request_guard import register_request_middleware

__all__ = ["register_request_middleware"]
