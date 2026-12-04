"""
Auth ViewModel (MVVM Architecture)
Manages user registration, login, and anonymous judging identity.
"""

from typing import Optional, Dict, Any
from app.config import config
from app.models.user import UserRegistration, UserLogin, UserProfile
from app.services.hot_v3_client import HotV3ApiClient, hot_api_client

class AuthViewModel:
    def __init__(self, api_client: Optional[HotV3ApiClient] = None):
        self.client = api_client or hot_api_client
        self.current_user: Optional[UserProfile] = None
        self.is_loading: bool = False
        self.error_message: Optional[str] = None
        self.app_identifier: str = config.APP_IDENTIFIER

    def register(self, reg_data: UserRegistration) -> bool:
        self.is_loading = True
        self.error_message = None
        try:
            res = self.client.register_account(reg_data)
            self.current_user = UserProfile(
                account_id=reg_data.account_id,
                full_name=reg_data.full_name,
                email=reg_data.email,
                phone_number=reg_data.phone_number,
                token=res.get("token")
            )
            return True
        except Exception as e:
            self.error_message = f"Registration failed: {str(e)}"
            return False
        finally:
            self.is_loading = False

    def login(self, creds: UserLogin) -> bool:
        self.is_loading = True
        self.error_message = None
        try:
            res = self.client.login_account(creds)
            self.current_user = UserProfile(
                account_id=creds.account_id,
                full_name=res.get("full_name", "HOT User"),
                email=f"{creds.account_id.lower()}@hot.co.zw",
                phone_number="0771234567",
                token=res.get("token")
            )
            return True
        except Exception as e:
            self.error_message = f"Login failed: {str(e)}"
            return False
        finally:
            self.is_loading = False

    def logout(self):
        self.current_user = None
        self.error_message = None

    @property
    def is_authenticated(self) -> bool:
        return self.current_user is not None
