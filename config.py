import os
from datetime import timedelta


def _secret_key() -> str:
    key = os.environ.get("SECRET_KEY", "")
    if len(key) < 32:
        raise RuntimeError(
            "Defina a variável de ambiente SECRET_KEY com pelo menos 32 caracteres. "
            'Para gerar: python -c "import secrets; print(secrets.token_hex(32))"'
        )
    return key


class Config:
    SECRET_KEY = _secret_key()

    FIREBASE_CREDENTIALS = os.environ.get("FIREBASE_CREDENTIALS", "")

    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "1") == "1"
    TRUST_PROXY = os.environ.get("TRUST_PROXY", "0") == "1"
    CACHE_TTL_SECONDS = float(os.environ.get("CACHE_TTL_SECONDS", "0"))
    MAX_CONTENT_LENGTH = 1024 * 1024
