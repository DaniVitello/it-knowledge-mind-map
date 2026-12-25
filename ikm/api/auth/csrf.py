# -*- coding: utf-8 -*-
"""CSRF protection (L2, layer 14)."""
from __future__ import annotations

from typing import Set

from ikm.contracts.errors import AbortStage


class CSRFDeniedError(AbortStage):
    pass


class CSRFValidator:
    """Validates CSRF tokens and allowed origins."""

    def __init__(self, allowed_origins: Set[str], token_length: int = 32):
        self.allowed_origins = allowed_origins
        self.token_length = token_length
        self._tokens: dict[str, str] = {}  # session_hash -> csrf_token

    def generate_token(self, session_hash: str) -> str:
        """Generates a CSRF token for the session."""
        import secrets
        token = secrets.token_urlsafe(self.token_length)
        self._tokens[session_hash] = token
        return token

    def get_token(self, session_hash: str) -> str:
        """Returns the session's CSRF token, or generates a new one."""
        if session_hash not in self._tokens:
            return self.generate_token(session_hash)
        return self._tokens[session_hash]

    def validate_origin(self, origin: str) -> bool:
        """Checks that the Origin is in the allowed list."""
        if not origin:
            return False
        return origin in self.allowed_origins

    def validate_token(self, session_hash: str, token: str) -> bool:
        """Checks the CSRF token against the one stored for the session."""
        expected = self._tokens.get(session_hash)
        if not expected:
            return False
        # Constant-time comparison
        import hmac
        return hmac.compare_digest(expected, token)

    def validate(self, origin: str, session_hash: str, token: str) -> bool:
        """Full validation: origin + token."""
        if not self.validate_origin(origin):
            raise CSRFDeniedError("origin_denied", stage="auth",
                                  detail={"origin": origin})
        if not self.validate_token(session_hash, token):
            raise CSRFDeniedError("token_invalid", stage="auth")
        return True

    def invalidate(self, session_hash: str) -> None:
        """Invalidates the session's CSRF token."""
        self._tokens.pop(session_hash, None)
