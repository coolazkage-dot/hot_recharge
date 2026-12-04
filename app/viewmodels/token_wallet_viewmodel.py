"""
Token & Voucher Wallet ViewModel (MVVM Architecture)
Specialized viewmodel for managing purchased ZESA electricity tokens,
airtime voucher PINs, and formatting instant WhatsApp / SMS sharing.
"""

from typing import List, Dict, Any, Optional
from app.models.transaction import TransactionRecord, TransactionStatus
from app.services.storage_service import StorageService, storage_service

class TokenWalletViewModel:
    def __init__(self, storage: Optional[StorageService] = None):
        self.storage = storage or storage_service

    def get_purchased_tokens_and_pins(self) -> List[Dict[str, Any]]:
        txs = self.storage.get_transactions(limit=100)
        items = []
        for tx in txs:
            if tx.status == TransactionStatus.SUCCESS and tx.token_or_pin:
                items.append({
                    "id": tx.id,
                    "category": tx.category.value,
                    "target": tx.target_identifier,
                    "recipient": tx.recipient_name or tx.target_identifier,
                    "token_or_pin": tx.token_or_pin,
                    "amount": f"{tx.currency} {tx.amount:.2f}",
                    "date": tx.completed_at or tx.created_at,
                    "share_text": self.generate_share_receipt(tx)
                })
        return items

    def generate_share_receipt(self, tx: TransactionRecord) -> str:
        """Generates standard formatted text receipt for WhatsApp/SMS sharing"""
        if tx.category.value == "ZESA":
            return (
                f"⚡ ZESA ELECTRICITY TOKEN ⚡\n"
                f"--------------------------\n"
                f"Meter: {tx.target_identifier}\n"
                f"Name: {tx.recipient_name or 'Consumer'}\n"
                f"Token: {tx.token_or_pin}\n"
                f"Amount: {tx.currency} {tx.amount:.2f}\n"
                f"Ref: {tx.external_reference or tx.id}\n"
                f"HOT Recharge | Your Code. The Next Recharge."
            )
        else:
            return (
                f"📱 RECHARGE PIN VOUCHER 📱\n"
                f"--------------------------\n"
                f"Network: {tx.network or 'Mobile'}\n"
                f"Recipient: {tx.target_identifier}\n"
                f"PIN Voucher: {tx.token_or_pin}\n"
                f"Amount: {tx.currency} {tx.amount:.2f}\n"
                f"Ref: {tx.external_reference or tx.id}\n"
                f"HOT Recharge | CSZ Hackathon Edition"
            )
