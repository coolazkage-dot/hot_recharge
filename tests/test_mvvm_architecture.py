"""
Unit tests for MVVM Architecture and State Transitions
"""

from app.viewmodels import (
    DashboardViewModel,
    RechargeViewModel,
    ZesaViewModel,
    HistoryViewModel,
    TokenWalletViewModel,
)
from app.models.recharge import CarrierNetwork

def test_carrier_auto_detection_in_viewmodel():
    vm = RechargeViewModel()
    
    assert vm.on_phone_number_changed("0771234567") == CarrierNetwork.ECONET
    assert vm.on_phone_number_changed("+263781234567") == CarrierNetwork.ECONET
    assert vm.on_phone_number_changed("0719876543") == CarrierNetwork.NETONE
    assert vm.on_phone_number_changed("0735555555") == CarrierNetwork.TELECEL
    assert vm.on_phone_number_changed("04123456") == CarrierNetwork.UNKNOWN

def test_zesa_viewmodel_validation():
    vm = ZesaViewModel()
    
    # Invalid meter length
    assert vm.lookup_meter("12345") is None
    assert "11 digits" in vm.error_message

    # Valid 11 digits
    res = vm.lookup_meter("04123456789")
    assert res is not None
    assert res.customer_name is not None

def test_dashboard_viewmodel_stock():
    dash = DashboardViewModel()
    bal = dash.refresh_balances()
    assert bal.usd_balance >= 0
    assert bal.zwg_balance >= 0
