"""
Web Mobile View
High-fidelity mobile application interface rendered with FastAPI,
HTML5, CSS3, and reactive JavaScript.
Optimized for low-memory devices (sub-50ms latency, zero heavy frameworks).
Strictly requires authentication for access.
"""

from pathlib import Path
from typing import List, Dict, Any, Optional
import uuid

from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.config import config
from app.services.auth_service import get_current_user, require_auth
from app.services.storage_service import storage_service
from app.services.blockchain_service import blockchain_service
from app.viewmodels import (
    DashboardViewModel,
    RechargeViewModel,
    ZesaViewModel,
    HistoryViewModel,
    TokenWalletViewModel,
    WallpaperViewModel,
)
from app.models.recharge import RechargeRequest, CarrierNetwork
from app.models.zesa import ZesaPurchaseRequest

router = APIRouter()

# Shared ViewModels
dashboard_vm = DashboardViewModel()
recharge_vm = RechargeViewModel()
zesa_vm = ZesaViewModel()
history_vm = HistoryViewModel()
wallet_vm = TokenWalletViewModel()
wallpaper_vm = WallpaperViewModel()

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <title>HOT Recharge Mobile - CSZ Hackathon Edition</title>
  <link rel="stylesheet" href="/static/css/mobile.css">
</head>
<body>

  <!-- Mobile Frame Container (Simulates Low-End Android API 24 / iOS Device) -->
  <div class="device-container">
    
    <!-- Phone Top Status Bar -->
    <div class="status-bar">
      <span id="clock-display">09:41</span>
      <div class="status-bar-indicators">
        <span>4G</span>
        <span>📶</span>
        <span>🔋 92%</span>
      </div>
    </div>

    <!-- App Header with Branding, User Info & Logout -->
    <header class="app-header">
      <div class="brand-badge">
        <span class="brand-logo">HOT</span>
        <span class="app-id-tag">""" + config.APP_IDENTIFIER + """</span>
      </div>
      <div class="header-actions">
        <div class="user-badge" title="Logged-in User">
          <span>👤</span> <span id="header-user-name">{{USER_NAME}}</span>
        </div>
        <button class="logout-pill" onclick="logoutUser()" title="Sign Out">↩ Out</button>
      </div>
    </header>

    <!-- Sub-header Network Status & Connectivity Toggle -->
    <div style="display:flex; justify-content:space-between; align-items:center; padding:8px 16px; background:#14141c; border-bottom:1px solid #232330;">
      <span style="font-size:11px; color:#8E8E93; font-weight:600;">STATUS</span>
      <div id="offline-toggle" class="offline-pill online" title="Click to simulate Offline Encrypted Queue & USSD/SMS fallback">
        <span class="dot"></span> Online (HOT v3)
      </div>
    </div>

    <!-- App Scrollable Viewport -->
    <main class="app-viewport">
      
      <!-- User Wallet Balance Card -->
      <section class="stock-card">
        <div class="stock-title">
          <span>Personal Wallet Balance</span>
          <span style="color:#34C759; font-weight:700;">● Verified</span>
        </div>
        <div class="stock-balances-row">
          <div class="balance-item">
            <div class="balance-label">USD BALANCE</div>
            <div class="balance-val usd" id="wallet-usd-balance">$0.00</div>
          </div>
          <div class="balance-item">
            <div class="balance-label">ZWG BALANCE</div>
            <div class="balance-val zwg" id="wallet-zwg-balance">0.00 ZWG</div>
          </div>
        </div>
      </section>

      <!-- TAB 1: AIRTIME & VOUCHER RECHARGE -->
      <div id="recharge-tab" class="tab-pane active">
        
        <!-- Section: Airtime Recharge -->
        <div class="card-section">
          <div class="section-title">
            <span>📱 Recharge Airtime & Bundles</span>
            <span id="carrier-badge" class="carrier-badge carrier-unknown">AUTO DETECT</span>
          </div>

          <div class="input-group">
            <label class="input-label">Mobile Number</label>
            <input type="tel" id="recharge-phone" class="text-input" placeholder="e.g. 0771234567 (Econet / NetOne / Telecel)" value="0771234567">
          </div>

          <div class="input-group">
            <label class="input-label">Select Amount (USD)</label>
            <div class="amount-chips">
              <div class="chip-btn selected" data-amount="1.00">$1.00</div>
              <div class="chip-btn" data-amount="2.00">$2.00</div>
              <div class="chip-btn" data-amount="5.00">$5.00</div>
              <div class="chip-btn" data-amount="10.00">$10.00</div>
            </div>
            <input type="number" id="custom-amount" class="text-input" placeholder="Custom amount" value="1.00" step="0.5">
          </div>

          <button id="btn-submit-recharge" class="btn-primary" onclick="submitRecharge()">
            ⚡ Recharge Now
          </button>

          <div id="recharge-result"></div>
        </div>

        <!-- Section: Voucher Code Redemption -->
        <div class="card-section">
          <div class="section-title">
            <span>🎟️ Redeem Recharge Voucher Code</span>
            <span style="font-size:10px; color:#FF9500; font-weight:700;">Instant Wallet Credit</span>
          </div>
          <p style="font-size:11px; color:#8E8E93; margin-bottom:10px;">
            Enter a valid recharge voucher code (e.g. <code>HOT-AIR-5USD</code> or <code>HOT-ZWG-50</code>).
          </p>
          <div style="display:flex; gap:8px;">
            <input type="text" id="voucher-code-input" class="text-input" placeholder="e.g. HOT-AIR-5USD" style="text-transform:uppercase;">
            <button class="btn-secondary" onclick="redeemVoucherCode()">Redeem</button>
          </div>
          <div id="voucher-result" style="margin-top:10px;"></div>
        </div>
      </div>

      <!-- TAB 2: ZESA ELECTRICITY -->
      <div id="zesa-tab" class="tab-pane">
        <div class="card-section">
          <div class="section-title">
            <span>⚡ ZESA Prepaid Electricity</span>
            <span style="color:#FFB300; font-size:11px;">Token Generator</span>
          </div>

          <div class="input-group">
            <label class="input-label">11-Digit Meter Number</label>
            <div style="display:flex; gap:8px;">
              <input type="text" id="zesa-meter-input" class="text-input" placeholder="e.g. 04123456789" value="04123456789" maxlength="11">
              <button class="btn-secondary" onclick="verifyZesaMeter()">Verify</button>
            </div>
            <div id="meter-lookup-info"></div>
          </div>

          <div style="margin-bottom:12px;">
            <label class="input-label">Quick Saved Meters</label>
            <div id="saved-meters-chips" style="display:flex; flex-wrap:wrap; gap:6px;"></div>
          </div>

          <div class="input-group">
            <label class="input-label">Purchase Amount (USD)</label>
            <input type="number" id="zesa-amount-input" class="text-input" value="10.00" step="1">
          </div>

          <button id="btn-purchase-zesa" class="btn-primary" onclick="purchaseZesaToken()">
            ⚡ Buy Electricity Token
          </button>

          <div id="zesa-result"></div>
        </div>
      </div>

      <!-- TAB 3: WALLET & SAVED TOKENS -->
      <div id="wallet-tab" class="tab-pane">
        <div class="card-section">
          <div class="section-title">
            <span>💼 Deposit to Wallet</span>
            <span style="color:#34C759; font-size:11px;">Instant</span>
          </div>
          <div style="display:flex; gap:8px; margin-bottom:10px;">
            <input type="number" id="deposit-amount-input" class="text-input" placeholder="Amount (e.g. 10.00)" value="10.00">
            <select id="deposit-currency-select" class="text-input" style="width:90px;">
              <option value="USD">USD</option>
              <option value="ZWG">ZWG</option>
            </select>
            <button class="btn-primary" style="width:auto; padding:0 16px;" onclick="depositWalletFunds()">Deposit</button>
          </div>
          <div id="deposit-result"></div>
        </div>

        <div class="card-section">
          <div class="section-title">
            <span>💼 Token & PIN Vault</span>
            <span style="font-size:11px; color:#FFB300;">Offline Safe</span>
          </div>
          <p style="font-size:12px; color:#8E8E93; margin-bottom:12px;">
            Saved 20-digit ZESA tokens and recharge PINs with 1-tap copy and WhatsApp receipt sharing.
          </p>
          <div id="wallet-list-container">
            <div style="text-align:center; color:#666; padding:20px;">Loading wallet...</div>
          </div>
        </div>
      </div>

      <!-- TAB 4: VIRTUAL CARDS -->
      <div id="cards-tab" class="tab-pane">
        <div class="card-section">
          <div class="section-title">
            <span>💳 Virtual Payment Cards</span>
            <button class="btn-secondary" style="font-size:11px; padding:4px 8px;" onclick="createNewVirtualCard()">+ New Card</button>
          </div>
          
          <div id="virtual-cards-list">
            <div style="text-align:center; color:#666; padding:20px;">Loading cards...</div>
          </div>
        </div>
      </div>

      <!-- TAB 5: SECURITY INTERFACE -->
      <div id="security-tab" class="tab-pane">
        <div class="card-section">
          <div class="section-title">
            <span>🔐 Biometric & Security Protection</span>
          </div>

          <div class="switch-row">
            <div>
              <div style="font-size:13px; font-weight:700;">Biometric Authentication</div>
              <div style="font-size:11px; color:#8E8E93;">Face ID / Fingerprint prompt for transfers</div>
            </div>
            <label class="switch">
              <input type="checkbox" id="toggle-biometric" checked onchange="toggleBiometricSetting(this)">
              <span class="slider"></span>
            </label>
          </div>

          <div class="switch-row">
            <div>
              <div style="font-size:13px; font-weight:700;">App Security PIN</div>
              <div style="font-size:11px; color:#8E8E93;">4-digit PIN verification before checkout</div>
            </div>
            <button class="btn-secondary" style="font-size:11px; padding:4px 10px;" onclick="openSetPinModal()">Set PIN</button>
          </div>

          <div class="switch-row">
            <div>
              <div style="font-size:13px; font-weight:700;">Active Session</div>
              <div style="font-size:11px; color:#34C759;">● Current Device • Encrypted Cookie</div>
            </div>
            <span style="font-size:11px; color:#8E8E93;">Active Now</span>
          </div>
        </div>

        <div class="card-section">
          <div class="section-title">
            <span>🔑 Change Password</span>
          </div>
          <div class="input-group">
            <label class="input-label">Current Password</label>
            <input type="password" id="sec-current-pwd" class="text-input" placeholder="Current password">
          </div>
          <div class="input-group">
            <label class="input-label">New Password</label>
            <input type="password" id="sec-new-pwd" class="text-input" placeholder="Min. 6 characters">
          </div>
          <div class="input-group">
            <label class="input-label">Confirm New Password</label>
            <input type="password" id="sec-confirm-pwd" class="text-input" placeholder="Confirm new password">
          </div>
          <button class="btn-primary" onclick="submitPasswordChange()">Update Password</button>
          <div id="sec-pwd-result" style="margin-top:10px;"></div>
        </div>
      </div>

      <!-- TAB 6: BLOCKCHAIN EXPLORER -->
      <div id="chain-tab" class="tab-pane">
        <div class="card-section">
          <div class="section-title">
            <span>⛓️ Cryptographic Audit Ledger</span>
            <button class="btn-secondary" style="font-size:11px; padding:4px 8px;" onclick="verifyBlockchain()">Verify Chain</button>
          </div>
          <div id="chain-status-banner" style="background:#111118; border:1px solid #34C759; border-radius:10px; padding:10px; margin-bottom:12px; font-size:12px; color:#34C759; font-weight:700;">
            Checking chain integrity...
          </div>
          <p style="font-size:11px; color:#8E8E93; margin-bottom:12px;">
            Every confirmed transaction is mined into a SHA-256 tamper-evident block. Sensitive PII is cryptographically hashed for zero-knowledge privacy.
          </p>
          <div id="blockchain-feed">
            <div style="text-align:center; color:#666; padding:20px;">Loading blocks...</div>
          </div>
        </div>
      </div>

      <!-- TAB 7: TRANSACTION HISTORY -->
      <div id="history-tab" class="tab-pane">
        <div class="card-section">
          <div class="section-title">
            <span>📋 Transaction Audit & History</span>
            <button class="btn-secondary" style="font-size:11px; padding:4px 8px;" onclick="loadTransactions()">Refresh</button>
          </div>
          <div id="tx-list-container">
            <div style="text-align:center; color:#666; padding:20px;">Loading history...</div>
          </div>
        </div>
      </div>

      <!-- TAB 8: WALLPAPERS -->
      <div id="wallpaper-tab" class="tab-pane">
        <div class="card-section">
          <div class="section-title">
            <span>🎨 African Tech AMOLED Wallpapers</span>
            <span style="font-size:10px; background:#FF3B30; color:white; padding:2px 6px; border-radius:4px;">PRO</span>
          </div>
          <p style="font-size:12px; color:#8E8E93; margin-bottom:10px;">
            Vector-procedural wallpapers crafted for Zimbabwean coders & AMOLED energy-saving screens.
          </p>
          <div id="wallpapers-grid" class="wallpaper-grid">
            <div style="text-align:center; color:#666; padding:20px; grid-column:span 2;">Loading wallpapers...</div>
          </div>
        </div>
      </div>

    </main>

    <!-- Bottom App Navigation Bar -->
    <nav class="bottom-nav">
      <div class="nav-item active" data-tab="recharge-tab">
        <span class="nav-icon">📱</span>
        <span>Recharge</span>
      </div>
      <div class="nav-item" data-tab="zesa-tab">
        <span class="nav-icon">⚡</span>
        <span>ZESA</span>
      </div>
      <div class="nav-item" data-tab="wallet-tab">
        <span class="nav-icon">💼</span>
        <span>Wallet</span>
      </div>
      <div class="nav-item" data-tab="cards-tab">
        <span class="nav-icon">💳</span>
        <span>Cards</span>
      </div>
      <div class="nav-item" data-tab="security-tab">
        <span class="nav-icon">🔐</span>
        <span>Security</span>
      </div>
      <div class="nav-item" data-tab="chain-tab">
        <span class="nav-icon">⛓️</span>
        <span>Chain</span>
      </div>
      <div class="nav-item" data-tab="history-tab">
        <span class="nav-icon">📋</span>
        <span>History</span>
      </div>
    </nav>

  </div>

  <!-- Modal for PIN & Security Action -->
  <div id="security-modal" class="modal-overlay">
    <div class="modal-dialog">
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:14px;">
        <h3 id="modal-title" style="font-size:16px;">Set 4-Digit Security PIN</h3>
        <button onclick="closeModal()" style="background:none; border:none; color:#888; font-size:18px; cursor:pointer;">✕</button>
      </div>
      <div id="modal-body">
        <div class="input-group">
          <label class="input-label">Enter 4-Digit PIN</label>
          <input type="password" id="modal-pin-input" class="text-input" maxlength="4" placeholder="••••" style="text-align:center; font-size:24px; letter-spacing:8px;">
        </div>
        <button class="btn-primary" onclick="submitModalPin()">Save PIN</button>
      </div>
    </div>
  </div>

  <script src="/static/js/app.js"></script>
</body>
</html>
"""

# ---------------------------------------------------------------------------
# Route: Main Dashboard (Strictly Authentication Guarded)
# ---------------------------------------------------------------------------

@router.get("/", response_class=HTMLResponse)
def index(request: Request):
    user = get_current_user(request)
    if user is None:
        # Strict protection: Redirect unauthenticated browser requests to Login
        return RedirectResponse(url="/login", status_code=302)
    rendered = HTML_TEMPLATE.replace("{{USER_NAME}}", user.get("full_name", "HOT User"))
    return HTMLResponse(content=rendered)

# ---------------------------------------------------------------------------
# Protected App APIs
# ---------------------------------------------------------------------------

@router.get("/api/app/balances")
def get_balances(request: Request):
    user = require_auth(request)
    # Refresh system stock balances
    bal = dashboard_vm.refresh_balances()
    # Get user specific wallet
    wallet = storage_service.get_or_create_wallet(user["id"])
    return {
        "usd_balance": bal.usd_balance,
        "zwg_balance": bal.zwg_balance,
        "user_usd_balance": wallet["usd_balance"],
        "user_zwg_balance": wallet["zwg_balance"],
        "last_updated": bal.last_updated
    }

@router.post("/api/app/connectivity")
def set_connectivity(online: bool, request: Request):
    require_auth(request)
    dashboard_vm.toggle_connectivity(online)
    return {"online": dashboard_vm.is_online, "status": dashboard_vm.status_message}

@router.post("/api/app/recharge/airtime")
def recharge_airtime(payload: Dict[str, Any], request: Request):
    user = require_auth(request)
    phone = payload.get("phone_number", "")
    amount = float(payload.get("amount", 1.0))
    currency = payload.get("currency", "USD")

    recharge_vm.on_phone_number_changed(phone)
    recharge_vm.selected_amount = amount
    recharge_vm.selected_currency = currency
    res = recharge_vm.execute_airtime_recharge(is_online=dashboard_vm.is_online)

    # When transaction is confirmed, mine a cryptographic blockchain integrity record
    if res.get("success") and not res.get("offline_queued"):
        try:
            tx_ref = res.get("reference", f"HOT-AIR-{uuid.uuid4().hex[:8].upper()}")
            # Critical Privacy Rule: recipient phone number is hashed inside blockchain_service
            blockchain_service.add_transaction_block(
                transaction_id=tx_ref,
                tx_type="AIRTIME",
                recipient=phone,
                amount=amount,
                currency=currency
            )
        except Exception:
            pass  # Blockchain mining log
    return res

@router.get("/api/app/zesa/lookup/{meter_number}")
def zesa_lookup(meter_number: str, request: Request):
    require_auth(request)
    lookup = zesa_vm.lookup_meter(meter_number)
    if lookup:
        return {"success": True, **lookup.model_dump()}
    return {"success": False, "error": zesa_vm.error_message}

@router.post("/api/app/zesa/purchase")
def zesa_purchase(payload: Dict[str, Any], request: Request):
    user = require_auth(request)
    meter = payload.get("meter_number", "")
    amount = float(payload.get("amount", 10.0))
    currency = payload.get("currency", "USD")

    zesa_vm.meter_number = meter
    zesa_vm.amount = amount
    zesa_vm.currency = currency
    res = zesa_vm.purchase_token(is_online=dashboard_vm.is_online)

    # When ZESA token purchase is confirmed, mine blockchain record
    if res.get("success") and not res.get("offline_queued"):
        try:
            tx_ref = res.get("reference", f"HOT-ZESA-{uuid.uuid4().hex[:8].upper()}")
            blockchain_service.add_transaction_block(
                transaction_id=tx_ref,
                tx_type="ZESA",
                recipient=meter,
                amount=amount,
                currency=currency
            )
        except Exception:
            pass
    return res

@router.get("/api/app/zesa/saved-meters")
def get_saved_meters(request: Request):
    require_auth(request)
    return zesa_vm.get_saved_meters()

@router.get("/api/app/transactions")
def get_transactions(request: Request):
    require_auth(request)
    txs = history_vm.load_transactions()
    return [tx.model_dump() for tx in txs]

@router.get("/api/app/wallet/tokens")
def get_wallet_tokens(request: Request):
    require_auth(request)
    return wallet_vm.get_purchased_tokens_and_pins()

@router.get("/api/app/wallet/balance")
def get_user_wallet_balance(request: Request):
    user = require_auth(request)
    wallet = storage_service.get_or_create_wallet(user["id"])
    return {
        "success": True,
        "usd_balance": wallet["usd_balance"],
        "zwg_balance": wallet["zwg_balance"]
    }

@router.post("/api/app/wallet/deposit")
def deposit_user_wallet(payload: Dict[str, Any], request: Request):
    user = require_auth(request)
    amount = float(payload.get("amount", 10.0))
    currency = payload.get("currency", "USD")
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Deposit amount must be positive.")
    wallet = storage_service.deposit_to_wallet(user["id"], amount, currency)
    return {
        "success": True,
        "message": f"Successfully deposited {currency} {amount:.2f}",
        "usd_balance": wallet["usd_balance"],
        "zwg_balance": wallet["zwg_balance"]
    }

@router.post("/api/app/recharge/redeem-code")
def redeem_recharge_code(payload: Dict[str, Any], request: Request):
    user = require_auth(request)
    code = (payload.get("code") or "").strip()
    if not code:
        return JSONResponse({"success": False, "error": "Recharge voucher code is required."}, status_code=400)
    result = storage_service.redeem_voucher(code, user["id"])
    if not result.get("success"):
        return JSONResponse(result, status_code=400)
    return result

@router.get("/api/app/cards")
def get_virtual_cards(request: Request):
    user = require_auth(request)
    cards = storage_service.get_user_cards(user["id"])
    # Redact raw cvv and pin in standard list response
    sanitized = []
    for c in cards:
        item = dict(c)
        item.pop("pin_hash", None)
        item["masked_cvv"] = "***"
        sanitized.append(item)
    return sanitized

@router.post("/api/app/cards/create")
def create_virtual_card(payload: Dict[str, Any], request: Request):
    user = require_auth(request)
    pin = payload.get("pin", "1234")
    card = storage_service.create_virtual_card(
        user_id=user["id"],
        card_holder=user["full_name"],
        pin=pin
    )
    card.pop("pin_hash", None)
    return {"success": True, "card": card}

@router.post("/api/app/cards/{card_id}/toggle-status")
def toggle_virtual_card_status(card_id: str, request: Request):
    user = require_auth(request)
    new_status = storage_service.toggle_card_status(card_id, user["id"])
    if not new_status:
        raise HTTPException(status_code=404, detail="Card not found.")
    return {"success": True, "card_id": card_id, "status": new_status}

@router.post("/api/app/cards/{card_id}/verify-pin")
def verify_card_pin(card_id: str, payload: Dict[str, Any], request: Request):
    user = require_auth(request)
    pin = payload.get("pin", "")
    valid = storage_service.verify_card_pin(card_id, user["id"], pin)
    if not valid:
        return {"success": False, "error": "Invalid PIN"}
    # Retrieve unmasked card details
    with storage_service._get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM virtual_cards WHERE id = ? AND user_id = ?", (card_id, user["id"]))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Card not found.")
        return {
            "success": True,
            "card_number": row["card_number"],
            "cvv": row["cvv"],
            "expiry": f"{row['expiry_month']:02d}/{str(row['expiry_year'])[-2:]}",
            "status": row["status"]
        }

@router.post("/api/app/security/set-pin")
def set_security_pin(payload: Dict[str, Any], request: Request):
    user = require_auth(request)
    pin = (payload.get("pin") or "").strip()
    if len(pin) != 4 or not pin.isdigit():
        return JSONResponse({"detail": "PIN must be exactly 4 digits."}, status_code=400)
    import hashlib
    pin_hash = hashlib.sha256(pin.encode()).hexdigest()
    storage_service.set_user_pin(user["id"], pin_hash)
    return {"success": True, "message": "App security PIN set successfully."}

@router.post("/api/app/security/verify-pin")
def verify_security_pin(payload: Dict[str, Any], request: Request):
    user = require_auth(request)
    pin = (payload.get("pin") or "").strip()
    stored_hash = storage_service.get_user_pin_hash(user["id"])
    if not stored_hash:
        return {"success": True, "message": "No PIN set."}
    import hashlib
    pin_hash = hashlib.sha256(pin.encode()).hexdigest()
    if pin_hash != stored_hash:
        return JSONResponse({"success": False, "detail": "Incorrect PIN."}, status_code=401)
    return {"success": True, "message": "PIN verified."}

@router.get("/api/app/wallpapers")
def get_wallpapers(request: Request):
    require_auth(request)
    return [w.model_dump() for w in wallpaper_vm.get_wallpapers()]

@router.post("/api/app/wallpapers/{wp_id}/theme")
def apply_wallpaper_theme(wp_id: str, request: Request):
    require_auth(request)
    wp = wallpaper_vm.get_wallpaper_by_id(wp_id)
    if not wp:
        raise HTTPException(status_code=404, detail="Wallpaper not found")
    data_uri = wallpaper_vm.get_wallpaper_data_uri(wp_id)
    return {"success": True, "title": wp.title, "data_uri": data_uri}
