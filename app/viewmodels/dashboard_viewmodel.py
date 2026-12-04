"""
Dashboard ViewModel (MVVM Architecture)
Coordinates stock balances, connectivity status, and offline queue health.
"""

from typing import Optional, Dict, Any
from app.models.stock import StockBalance
from app.services.storage_service import StorageService, storage_service
from app.services.hot_v3_client import HotV3ApiClient, hot_api_client
from app.services.offline_queue_service import OfflineQueueService, offline_queue_service

class DashboardViewModel:
    def __init__(
        self,
        storage: Optional[StorageService] = None,
        api_client: Optional[HotV3ApiClient] = None,
        queue_service: Optional[OfflineQueueService] = None
    ):
        self.storage = storage or storage_service
        self.client = api_client or hot_api_client
        self.queue_service = queue_service or offline_queue_service
        
        self.is_online: bool = True
        self.stock_balance: StockBalance = self.storage.get_stock_balance()
        self.pending_queue_count: int = 0
        self.is_syncing: bool = False
        self.status_message: Optional[str] = None

    def refresh_balances(self) -> StockBalance:
        if self.is_online:
            try:
                remote_balance = self.client.fetch_stock_balance()
                self.stock_balance = remote_balance
                self.storage.update_stock_balance(remote_balance)
            except Exception:
                # Network failure: use local cached balance
                self.stock_balance = self.storage.get_stock_balance()
        else:
            self.stock_balance = self.storage.get_stock_balance()

        self.update_queue_status()
        return self.stock_balance

    def toggle_connectivity(self, online: bool):
        """Simulates switching between online (4G/WiFi) and offline (no data)"""
        self.is_online = online
        if online:
            self.sync_offline_queue()
        else:
            self.status_message = "Offline mode activated. Transactions will be encrypted & queued."

    def update_queue_status(self):
        items = self.storage.get_pending_queue_items()
        self.pending_queue_count = len(items)

    def sync_offline_queue(self) -> Dict[str, int]:
        if not self.is_online:
            return {"success": 0, "failed": 0}
        
        self.is_syncing = True
        try:
            success, failed = self.queue_service.process_queue()
            self.update_queue_status()
            self.refresh_balances()
            self.status_message = f"Sync complete: {success} processed, {failed} pending."
            return {"success": success, "failed": failed}
        finally:
            self.is_syncing = False
