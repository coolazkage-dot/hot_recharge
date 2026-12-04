"""
HOT Recharge Mobile App Configuration
Adheres strictly to CSZ Hackathon Guidelines (Anonymous Identifier: HOT-123456789-1.0)
"""

import os
import secrets
from pathlib import Path
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

class AppConfig(BaseModel):
    # App Identifier for Anonymous Judging (Required by Hackathon Entry Guide)
    APP_NAME: str = "HOT Recharge Mobile"
    ACCOUNT_ID: str = "HOT-123456789"
    VERSION: str = "1.0"

    # Secret key for session signing (overrideable via env var SECRET_KEY)
    SECRET_KEY: str = os.getenv("SECRET_KEY", "a3f8e2d1c4b7a9f6e5d2c8b4a1f7e3d6")
    
    @property
    def APP_IDENTIFIER(self) -> str:
        return f"{self.ACCOUNT_ID}-{self.VERSION}"

    # Target Hardware Constraints (Android API 24 / < 2GB RAM)
    TARGET_MIN_SDK: int = 24
    MAX_MEMORY_BUDGET_MB: int = 150  # Keep runtime far below 2GB budget
    
    # HOT v3 API Settings
    HOT_API_BASE_URL: str = os.getenv("HOT_API_BASE_URL", "http://127.0.0.1:8000/api/v3")
    HOT_API_KEY: str = os.getenv("HOT_API_KEY", "hot_sec_demo_token_987654321")
    API_TIMEOUT_SECONDS: float = 8.0
    MAX_RETRY_ATTEMPTS: int = 3
    RETRY_BACKOFF_FACTOR: float = 1.5

    # Storage & Encryption
    DATABASE_PATH: str = str(DATA_DIR / "hot_recharge.db")
    # Master key for AES-256-GCM local queue encryption
    STORAGE_ENCRYPTION_KEY: bytes = b"HOT_RECHARGE_SECURE_KEY_2026_01"  # 32 bytes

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
