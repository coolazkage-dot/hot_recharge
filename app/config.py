"""
HOT Recharge Mobile App Configuration
Adheres strictly to CSZ Hackathon Guidelines (Anonymous Identifier: HOT-123456789-1.0)
"""

import hashlib
import os
import secrets
from pathlib import Path
from typing import List
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def _load_or_create_dev_secret(env_var: str, filename: str) -> str:
    """
    Loads a secret from the environment. In non-production mode, persists a
    randomly generated secret in data/<filename> so no secret is hardcoded in
    source code while preserving local session continuity across restarts.
    """
    val = os.getenv(env_var, "").strip()
    if val:
        return val

    env = os.getenv("HOT_ENV", "development").strip().lower()
    if env == "production":
        raise RuntimeError(f"{env_var} environment variable must be set in production mode.")

    secret_file = DATA_DIR / filename
    if secret_file.exists():
        stored = secret_file.read_text(encoding="utf-8").strip()
        if stored:
            return stored

    generated = secrets.token_hex(32)
    secret_file.write_text(generated, encoding="utf-8")
    return generated


def _load_storage_key() -> bytes:
    """Derives a 256-bit (32-byte) AES-GCM key from env or local dev keyfile."""
    raw = _load_or_create_dev_secret("STORAGE_ENCRYPTION_KEY", ".local_storage_key")
    return hashlib.sha256(raw.encode("utf-8")).digest()


def _parse_cors_origins() -> List[str]:
    raw = os.getenv(
        "CORS_ORIGINS",
        ",".join(
            [
                "http://127.0.0.1:8000",
                "http://localhost:8000",
                "http://127.0.0.1:3000",
                "http://localhost:3000",
                "https://localhost",
                "http://localhost",
                "capacitor://localhost",
                "ionic://localhost",
            ]
        ),
    )
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def _resolve_app_identifier() -> tuple[str, str, str]:
    """
    Resolves (ACCOUNT_ID, VERSION, APP_IDENTIFIER) from APP_IDENTIFIER or HOT_ACCOUNT_ID.
    Accepts either a full identifier ("HOT-123456789-1.0") or a raw numeric AccountId ("123456789").
    """
    version = os.getenv("HOT_APP_VERSION", "1.0").strip() or "1.0"
    raw_identifier = os.getenv("APP_IDENTIFIER", "").strip()
    if raw_identifier:
        if raw_identifier.startswith("HOT-") and raw_identifier.count("-") >= 2:
            parts = raw_identifier.split("-")
            return f"HOT-{parts[1]}", parts[-1], raw_identifier
        numeric = raw_identifier.removeprefix("HOT-")
        return f"HOT-{numeric}", version, f"HOT-{numeric}-{version}"

    raw_account = os.getenv("HOT_ACCOUNT_ID", "123456789").strip() or "123456789"
    numeric = raw_account.removeprefix("HOT-")
    return f"HOT-{numeric}", version, f"HOT-{numeric}-{version}"


_RESOLVED_ACCOUNT_ID, _RESOLVED_VERSION, _RESOLVED_APP_IDENTIFIER = _resolve_app_identifier()


class AppConfig(BaseModel):
    # App Identifier for Anonymous Judging (Required by Hackathon Entry Guide)
    APP_NAME: str = "HOT Recharge Mobile"
    ACCOUNT_ID: str = _RESOLVED_ACCOUNT_ID
    VERSION: str = _RESOLVED_VERSION

    # Environment & Runtime
    ENV: str = os.getenv("HOT_ENV", "development").strip().lower()
    HOST: str = os.getenv("HOST", "127.0.0.1")
    PORT: int = int(os.getenv("PORT", "8000"))
    SIMULATED_PROVIDER_MODE: bool = os.getenv("HOT_SIMULATED_MODE", "true").lower() == "true"

    # Security Keys (loaded from environment; auto-generated locally in dev only)
    SECRET_KEY: str = _load_or_create_dev_secret("SECRET_KEY", ".local_secret")
    STORAGE_ENCRYPTION_KEY: bytes = _load_storage_key()
    SECURE_COOKIES: bool = os.getenv("SECURE_COOKIES", "false").lower() == "true" or (
        os.getenv("HOT_ENV", "development").strip().lower() == "production"
    )
    CORS_ORIGINS: List[str] = _parse_cors_origins()
    TRUST_PROXY_HEADERS: bool = os.getenv("TRUST_PROXY_HEADERS", "false").lower() == "true"
    EXPOSE_API_DOCS: bool = os.getenv("EXPOSE_API_DOCS", "true").lower() == "true"

    @property
    def APP_IDENTIFIER(self) -> str:
        return f"{self.ACCOUNT_ID}-{self.VERSION}"

    # Target Hardware Constraints (Android API 24 / < 2GB RAM)
    TARGET_MIN_SDK: int = 24
    MAX_MEMORY_BUDGET_MB: int = 150

    # HOT v3 API Settings
    HOT_API_BASE_URL: str = os.getenv("HOT_API_BASE_URL", "http://127.0.0.1:8000/api/v3")
    HOT_API_KEY: str = _load_or_create_dev_secret("HOT_API_KEY", ".local_api_key")
    API_TIMEOUT_SECONDS: float = float(os.getenv("API_TIMEOUT_SECONDS", "8.0"))
    MAX_RETRY_ATTEMPTS: int = int(os.getenv("HOT_MAX_RETRY_ATTEMPTS", "3"))
    RETRY_BACKOFF_FACTOR: float = float(os.getenv("HOT_RETRY_BACKOFF_FACTOR", "1.5"))
    # Seconds an UNCONFIRMED transaction must age before "not found at provider" is trusted enough to refund
    RECONCILE_GRACE_SECONDS: int = int(os.getenv("HOT_RECONCILE_GRACE_SECONDS", "900"))
    # Background reconciliation loop interval (0 disables)
    RECONCILE_INTERVAL_SECONDS: int = int(os.getenv("HOT_RECONCILE_INTERVAL_SECONDS", "120"))

    # Storage & Financial Limits
    DATABASE_PATH: str = os.getenv("DATABASE_PATH", str(DATA_DIR / "hot_recharge.db"))
    MAX_SINGLE_TX_AMOUNT: float = float(os.getenv("MAX_SINGLE_TX_AMOUNT", "5000.00"))
    SESSION_MAX_AGE_SECONDS: int = int(os.getenv("SESSION_MAX_AGE_SECONDS", str(60 * 60 * 24 * 7)))

    # Currencies supported
    CURRENCIES: list[str] = ["USD", "ZWG"]

    # Carriers supported in Zimbabwe
    CARRIER_PREFIXES: dict[str, str] = {
        "077": "ECONET",
        "078": "ECONET",
        "071": "NETONE",
        "073": "TELECEL",
        "+26377": "ECONET",
        "+26378": "ECONET",
        "+26371": "NETONE",
        "+26373": "TELECEL",
    }


config = AppConfig()

# Live-mode safety: never run against the embedded simulator by accident.
if not config.SIMULATED_PROVIDER_MODE and config.ENV == "production":
    if not os.getenv("HOT_API_BASE_URL", "").strip():
        raise RuntimeError("HOT_API_BASE_URL must be set when HOT_SIMULATED_MODE=false in production.")
    if not config.HOT_API_BASE_URL.lower().startswith("https://"):
        raise RuntimeError("HOT_API_BASE_URL must use https:// in live production mode.")
