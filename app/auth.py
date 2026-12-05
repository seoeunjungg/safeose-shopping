"""Verify credentials here; authorization is a separate check in shopping.py."""
import time
import jwt
from .config import Settings
from .errors import Problem

class TokenVerifier:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.keys = jwt.PyJWKClient(settings.oidc_backchannel + "/protocol/openid-connect/certs")

    def verify(self, token: str, audience: str | None = None) -> dict:
        s = self.settings
        try:
            if s.auth_mode == "preview":
                # Local signed test credential, NOT an OAuth login or production issuer.
                key, algorithms, issuer = s.preview_secret, ["HS256"], "safeose-local-preview"
            else:
                key = self.keys.get_signing_key_from_jwt(token).key
                algorithms, issuer = ["RS256"], s.issuer
            claims = jwt.decode(token, key, algorithms=algorithms,
                                audience=audience or s.audience, issuer=issuer,
                                options={"require": ["exp", "iat", "sub", "iss", "aud"]})
            if not isinstance(claims["sub"], str) or not claims["sub"]:
                raise jwt.InvalidTokenError()
            return claims
        except (jwt.PyJWTError, ValueError, TypeError):
            raise Problem(401, "invalid_token", "Please sign in again; the access token is missing, invalid, or expired.") from None


def preview_token(subject: str, settings: Settings) -> str:
    if settings.auth_mode != "preview":
        raise RuntimeError("Preview credentials are disabled")
    now = int(time.time())
    return jwt.encode({"sub": subject, "iss": "safeose-local-preview", "aud": settings.audience,
                       "iat": now, "exp": now + 3600, "scope": "shopping:read shopping:order"},
                      settings.preview_secret, algorithm="HS256")
