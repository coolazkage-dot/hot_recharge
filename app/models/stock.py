"""
Stock Balance Models
Multi-currency merchant and user balances (USD and ZWG)
"""

from pydantic import BaseModel, Field

class StockBalance(BaseModel):
    usd_balance: float = Field(default=5.00, description="Available USD Float/Balance")
    zwg_balance: float = Field(default=50.00, description="Available ZWG Float/Balance")
    currency: str = Field(default="USD", description="Default view currency")
    commission_earned_usd: float = Field(default=0.00)
    commission_earned_zwg: float = Field(default=0.00)
    last_updated: str = ""

    def has_sufficient_balance(self, amount: float, currency: str) -> bool:
        if currency.upper() == "USD":
            return self.usd_balance >= amount
        elif currency.upper() == "ZWG":
            return self.zwg_balance >= amount
        return False

    def deduct(self, amount: float, currency: str) -> bool:
        if not self.has_sufficient_balance(amount, currency):
            return False
        if currency.upper() == "USD":
            self.usd_balance = round(self.usd_balance - amount, 2)
        else:
            self.zwg_balance = round(self.zwg_balance - amount, 2)
        return True

    def credit(self, amount: float, currency: str) -> None:
        if currency.upper() == "USD":
            self.usd_balance = round(self.usd_balance + amount, 2)
        else:
            self.zwg_balance = round(self.zwg_balance + amount, 2)
