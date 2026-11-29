"""Explicit browser-origin policy, shared by application setup and HTTP tests."""

import os
from urllib.parse import urlsplit

from fastapi.middleware.cors import CORSMiddleware


def allowed_origins() -> list[str]:
    origins = [item.strip() for item in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",") if item.strip()]
    for origin in origins:
        try:
            parsed = urlsplit(origin)
            valid = (
                parsed.scheme in {"http", "https"} and parsed.hostname
                and not parsed.username and not parsed.password
                and not parsed.path and not parsed.query and not parsed.fragment
                and "*" not in origin and not any(c.isspace() for c in origin)
            )
            parsed.port  # Reject malformed/out-of-range port numbers.
        except ValueError:
            valid = False
        if not valid:
            raise RuntimeError("CORS_ALLOWED_ORIGINS requires comma-separated HTTP(S) origins without paths or wildcards")
    return list(dict.fromkeys(origins))


def configure_cors(app) -> None:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins(),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
