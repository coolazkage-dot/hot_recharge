"""
CLI Terminal View
Interactive command-line mobile simulator for testing and headless evaluation.
"""

import sys
from app.config import config
from app.viewmodels import (
    DashboardViewModel,
    RechargeViewModel,
    ZesaViewModel,
    HistoryViewModel,
    TokenWalletViewModel,
    WallpaperViewModel,
)

def run_cli():
    dash_vm = DashboardViewModel()
    rech_vm = RechargeViewModel()
    zesa_vm = ZesaViewModel()
    hist_vm = HistoryViewModel()
    wall_vm = WallpaperViewModel()

    print("=" * 60)
    print(f" HOT RECHARGE MOBILE - CLI SIMULATOR")
    print(f" Hackathon Identifier: {config.APP_IDENTIFIER}")
    print(f" Target Constraint: Android API 24 / < 2GB RAM")
    print("=" * 60)

    while True:
        bal = dash_vm.refresh_balances()
        print(f"\n[Float: USD ${bal.usd_balance:.2f} | ZWG {bal.zwg_balance:.2f}] [Status: {'ONLINE' if dash_vm.is_online else 'OFFLINE'}]")
        print("1. Recharge Airtime")
        print("2. Purchase ZESA Electricity Token")
        print("3. View Recent Transactions")
        print("4. View Token & PIN Wallet")
        print("5. Browse Cool Wallpapers")
        print("6. Toggle Online/Offline Simulation")
        print("7. Sync Offline Queue")
        print("0. Exit")
        
        choice = input("\nSelect Option [0-7]: ").strip()
        if choice == "0":
            print("Exiting...")
            break
        elif choice == "1":
            phone = input("Enter Phone Number (e.g. 0771234567): ").strip()
            amount = float(input("Enter Amount in USD (e.g. 1.00): ") or "1.00")
            rech_vm.on_phone_number_changed(phone)
            rech_vm.selected_amount = amount
            res = rech_vm.execute_airtime_recharge(is_online=dash_vm.is_online)
            print(">> Result:", res)
        elif choice == "2":
            meter = input("Enter 11-Digit ZESA Meter Number: ").strip()
            lookup = zesa_vm.lookup_meter(meter)
            if lookup:
                print(f">> Verified: {lookup.customer_name} ({lookup.address})")
                amt = float(input("Enter Amount in USD: ") or "10.00")
                zesa_vm.amount = amt
                res = zesa_vm.purchase_token(is_online=dash_vm.is_online)
                print(">> Result:", res)
            else:
                print(f">> Lookup Failed: {zesa_vm.error_message}")
        elif choice == "3":
            txs = hist_vm.load_transactions()
            print(f"\n--- Recent Transactions ({len(txs)}) ---")
            for t in txs[:10]:
                print(f"[{t.status.value}] {t.category.value} -> {t.target_identifier} | {t.currency} {t.amount:.2f} | Ref: {t.external_reference or t.id}")
        elif choice == "4":
            tokens = wall_vm = TokenWalletViewModel().get_purchased_tokens_and_pins()
            print(f"\n--- Token & Voucher Wallet ({len(tokens)}) ---")
            for item in tokens:
                print(f"[{item['category']}] {item['target']} -> {item['token_or_pin']} ({item['amount']})")
        elif choice == "5":
            wps = WallpaperViewModel().get_wallpapers()
            print(f"\n--- Cool Wallpapers Catalog ({len(wps)}) ---")
            for w in wps:
                print(f"* [{w.id}] {w.title} ({w.category}) - {w.description}")
        elif choice == "6":
            dash_vm.toggle_connectivity(not dash_vm.is_online)
            print(f">> Connectivity changed: {'ONLINE' if dash_vm.is_online else 'OFFLINE'}")
        elif choice == "7":
            stats = dash_vm.sync_offline_queue()
            print(f">> Sync Result: {stats}")
        else:
            print("Invalid option, try again.")

if __name__ == "__main__":
    run_cli()
