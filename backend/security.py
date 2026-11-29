"""Validate authentication configuration without exposing secret values."""

import os


def load_jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET", "")
    if len(secret.strip().encode("utf-8")) < 32:
        raise RuntimeError("JWT_SECRET must be configured with at least 32 random bytes")
    return secret
