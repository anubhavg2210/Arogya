"""Google ID token verification and injectable FastAPI auth dependencies.

Security rules:
- Never log raw tokens, authorization headers, or health data.
- Never trust user_id/email sent in request JSON as proof of identity.
- Return HTTP 503 if GOOGLE_CLIENT_ID is not configured or google-auth is missing.
- Return HTTP 401 for missing, malformed, expired, or invalid tokens.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from fastapi import Depends, Header

from app.config import Settings, get_settings
from app.exceptions import ForbiddenError, ServiceUnavailableError, UnauthorizedError
from app.repositories.user_data_base import UserDataRepository
from app.repositories.user_data_provider import get_user_data_repository
from app.schemas.family_plans import UserProfile

_VALID_GOOGLE_ISSUERS = frozenset(
    {"accounts.google.com", "https://accounts.google.com"}
)


@dataclass(frozen=True)
class VerifiedGoogleIdentity:
    """Claims extracted from a verified Google ID token."""

    google_sub: str
    email: str | None = None
    name: str | None = None
    avatar_url: str | None = None


class TokenVerifier(ABC):
    """Injectable token verifier interface so tests never disable auth in runtime."""

    @abstractmethod
    def verify_id_token(self, token: str, *, client_id: str) -> VerifiedGoogleIdentity:
        """Verify token signature, issuer, audience, and expiry."""


class GoogleIDTokenVerifier(TokenVerifier):
    """Verifies Google ID tokens using the maintained ``google-auth`` library."""

    def verify_id_token(self, token: str, *, client_id: str) -> VerifiedGoogleIdentity:
        try:
            from google.auth.exceptions import GoogleAuthError  # type: ignore[import-untyped]
            from google.auth.transport import requests as google_requests  # type: ignore[import-untyped]
            from google.oauth2 import id_token  # type: ignore[import-untyped]
        except ImportError as exc:
            raise ServiceUnavailableError(
                code="auth_unavailable",
                message="Google authentication library (google-auth) is not installed.",
                details={},
            ) from exc

        try:
            claims = id_token.verify_oauth2_token(
                token,
                google_requests.Request(),
                audience=client_id,
            )
        except ValueError as exc:
            msg = str(exc).lower()
            if "expired" in msg:
                raise UnauthorizedError(
                    code="token_expired",
                    message="Google ID token has expired.",
                    details={},
                ) from exc
            if "audience" in msg:
                raise UnauthorizedError(
                    code="invalid_token_audience",
                    message="Google ID token audience does not match GOOGLE_CLIENT_ID.",
                    details={},
                ) from exc
            raise UnauthorizedError(
                code="invalid_token",
                message="Google ID token verification failed.",
                details={},
            ) from exc
        except GoogleAuthError as exc:
            raise UnauthorizedError(
                code="invalid_token",
                message="Google ID token verification failed.",
                details={},
            ) from exc

        issuer = claims.get("iss")
        if issuer not in _VALID_GOOGLE_ISSUERS:
            raise UnauthorizedError(
                code="invalid_token_issuer",
                message="Google ID token issuer is invalid.",
                details={},
            )

        audience = claims.get("aud")
        if audience != client_id:
            raise UnauthorizedError(
                code="invalid_token_audience",
                message="Google ID token audience does not match GOOGLE_CLIENT_ID.",
                details={},
            )

        sub = claims.get("sub")
        if not isinstance(sub, str) or not sub.strip():
            raise UnauthorizedError(
                code="invalid_token",
                message="Google ID token is missing required 'sub' claim.",
                details={},
            )

        email = claims.get("email") if isinstance(claims.get("email"), str) else None
        name = claims.get("name") if isinstance(claims.get("name"), str) else None
        picture = (
            claims.get("picture") if isinstance(claims.get("picture"), str) else None
        )

        return VerifiedGoogleIdentity(
            google_sub=sub.strip(),
            email=email,
            name=name,
            avatar_url=picture,
        )


def get_token_verifier() -> TokenVerifier:
    """FastAPI dependency returning the active TokenVerifier."""
    return GoogleIDTokenVerifier()


def _extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise UnauthorizedError(
            code="authentication_required",
            message="Missing Authorization header. Provide 'Authorization: Bearer <token>'.",
            details={},
        )
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise UnauthorizedError(
            code="invalid_authorization_header",
            message="Authorization header must use the format 'Bearer <token>'.",
            details={},
        )
    return parts[1].strip()


def get_current_identity(
    authorization: str | None = Header(default=None, alias="Authorization"),
    settings: Settings = Depends(get_settings),
    verifier: TokenVerifier = Depends(get_token_verifier),
) -> VerifiedGoogleIdentity:
    """Verify the Bearer Google ID token and return its verified identity claims."""
    if not settings.google_client_id:
        raise ServiceUnavailableError(
            code="auth_not_configured",
            message=(
                "Google authentication is not configured on this server. "
                "Set GOOGLE_CLIENT_ID in the server environment."
            ),
            details={},
        )

    token = _extract_bearer_token(authorization)
    return verifier.verify_id_token(token, client_id=settings.google_client_id)


def get_current_user(
    identity: VerifiedGoogleIdentity = Depends(get_current_identity),
    repo: UserDataRepository = Depends(get_user_data_repository),
) -> UserProfile:
    """Resolve the verified token identity to an internal user record."""
    return repo.get_or_create_user(
        google_sub=identity.google_sub,
        name=identity.name,
        email=identity.email,
        avatar_url=identity.avatar_url,
    )


def require_admin_identity(
    identity: VerifiedGoogleIdentity = Depends(get_current_identity),
    settings: Settings = Depends(get_settings),
) -> VerifiedGoogleIdentity:
    """Enforce server-side admin allowlist against verified Google token claims only.

    Never trusts ``is_admin``, ``role``, ``email``, or ``user_id`` from request bodies.
    """
    if not settings.admin_google_subs and not settings.admin_emails:
        raise ServiceUnavailableError(
            code="admin_auth_not_configured",
            message=(
                "Admin authorization is not configured on this server. "
                "Set ADMIN_GOOGLE_SUBS or ADMIN_EMAILS in the server environment."
            ),
            details={},
        )

    sub_allowed = identity.google_sub in settings.admin_google_subs
    email_allowed = bool(
        identity.email and identity.email.strip().lower() in settings.admin_emails
    )
    if not (sub_allowed or email_allowed):
        raise ForbiddenError(
            code="admin_forbidden",
            message="Authenticated user is not authorized for admin operations.",
            details={},
        )
    return identity
