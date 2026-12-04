"""
History ViewModel (MVVM Architecture)
Manages recent transaction query, search, filtering, and audit log.
"""

from typing import List, Optional
from app.models.transaction import TransactionRecord, TransactionStatus, TransactionCategory
from app.services.storage_service import StorageService, storage_service

class HistoryViewModel:
    def __init__(self, storage: Optional[StorageService] = None):
        self.storage = storage or storage_service
        self.transactions: List[TransactionRecord] = []
        self.selected_filter: Optional[str] = "ALL"  # ALL, AIRTIME, BUNDLE, ZESA, OFFLINE

    def load_transactions(self) -> List[TransactionRecord]:
        self.transactions = self.storage.get_transactions(limit=100)
        return self.get_filtered_transactions()

    def set_filter(self, filter_name: str) -> List[TransactionRecord]:
        self.selected_filter = filter_name.upper()
        return self.get_filtered_transactions()

    def get_filtered_transactions(self) -> List[TransactionRecord]:
        if not self.transactions:
            self.transactions = self.storage.get_transactions(limit=100)

        if self.selected_filter == "ALL" or not self.selected_filter:
            return self.transactions
        elif self.selected_filter == "OFFLINE":
            return [tx for tx in self.transactions if tx.is_offline]
        elif self.selected_filter in ["AIRTIME", "BUNDLE", "ZESA"]:
            return [tx for tx in self.transactions if tx.category.value == self.selected_filter]
        return self.transactions

    def get_summary_stats(self) -> dict:
        total = len(self.transactions)
        successful = sum(1 for tx in self.transactions if tx.status == TransactionStatus.SUCCESS)
        failed = sum(1 for tx in self.transactions if tx.status == TransactionStatus.FAILED)
        offline = sum(1 for tx in self.transactions if tx.status == TransactionStatus.OFFLINE_QUEUED)
        return {
            "total": total,
            "successful": successful,
            "failed": failed,
            "offline_queued": offline
        }
