"""
Web Mobile View
High-fidelity mobile application interface rendered with FastAPI,
HTML5, CSS3, and reactive JavaScript, paired with hardened REST APIs
for both the Classic Mobile Shell (/) and the React SPA (/app).
"""

import html
import re
import threading
from typing import Dict, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field

from app.config import config
from app.models.recharge import CATALOG_BUNDLES
from app.services.auth_service import get_current_user, require_auth
from app.services.blockchain_service import blockchain_service
from app.services.offline_queue_service import offline_queue_service
from app.services.rate_limiter import get_client_ip, rate_limiter
from app.services.reconciliation_service import reconciliation_service
from app.services.storage_service import storage_service, to_money_decimal
from app.viewmodels import (
    DashboardViewModel,
    HistoryViewModel,
    PaymentViewModel,
    RechargeViewModel,
    TokenWalletViewModel,
    WallpaperViewModel,
    ZesaViewModel,
)

router = APIRouter()

_CONNECTIVITY_LOCK = threading.Lock()
_USER_ONLINE_STATE: Dict[int, bool] = {}

PIN_RE = re.compile(r"^\d{4}$")
METER_RE = re.compile(r"^\d{11}$")


def _get_user_online(user_id: int) -> bool:
    with _CONNECTIVITY_LOCK:
        return _USER_ONLINE_STATE.get(user_id, True)


def _set_user_online(user_id: int, online: bool) -> None:
    with _CONNECTIVITY_LOCK:
        _USER_ONLINE_STATE[user_id] = online


class AirtimeRechargePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone_number: str = Field(..., min_length=7, max_length=20)
    amount: float = Field(..., gt=0)
    currency: str = Field(
        default="USD",
        pattern="^(USD|ZWG|usd|zwg)$",
    )
    idempotency_key: Optional[str] = Field(default=None, max_length=64)


class BundleRechargePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bundle_id: str = Field(..., min_length=1, max_length=64)
    phone_number: str = Field(..., min_length=7, max_length=20)
    currency: str = Field(default="USD", pattern="^(USD|ZWG|usd|zwg)$")
    idempotency_key: Optional[str] = Field(default=None, max_length=64)

  

class BundleRechargePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bundle_id: str = Field(..., min_length=1, max_length=64)
    phone_number: str = Field(..., min_length=7, max_length=20)
    currency: str = Field(
        default="USD",
        pattern="^(USD|ZWG|usd|zwg)$",
    )
    idempotency_key: Optional[str] = Field(default=None, max_length=64)


class ZesaPurchasePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    meter_number: str = Field(..., min_length=11, max_length=11)
    amount: float = Field(..., gt=0)
    currency: str = Field(default="USD", pattern="^(USD|ZWG|usd|zwg)$")
    customer_phone: Optional[str] = Field(default="0771234567", max_length=20)
    idempotency_key: Optional[str] = Field(default=None, max_length=64)


class PaymentPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    biller_id: str = Field(..., min_length=2, max_length=64)
    account_reference: str = Field(..., min_length=3, max_length=64)
    amount: float = Field(..., gt=0)
    currency: str = Field(default="USD", pattern="^(USD|ZWG|usd|zwg)$")
    customer_phone: Optional[str] = Field(default="0771234567", max_length=20)
    idempotency_key: Optional[str] = Field(default=None, max_length=64)


class WalletDepositPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: float = Field(..., gt=0)
    currency: str = Field(default="USD", pattern="^(USD|ZWG|usd|zwg)$")


class RedeemCodePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(..., min_length=3, max_length=40)


class CreateCardPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pin: str = Field(default="1234", min_length=4, max_length=4)


class PinPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pin: str = Field(..., min_length=4, max_length=4)


class SetPinPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pin: str = Field(..., min_length=4, max_length=4)
    current_pin: Optional[str] = Field(default=None, min_length=4, max_length=4)


class BiometricPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool


# ---------------------------------------------------------------------------
# Classic Mobile Shell HTML Template (kept in sync with React SPA)
# ---------------------------------------------------------------------------

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>HOT Recharge Mobile — Competition Edition</title>
  <script>
    (function() {
      try {
        var saved = localStorage.getItem('hot_theme');
        var prefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
        var theme = (saved === 'light' || saved === 'dark') ? saved : (prefersDark ? 'dark' : 'light');
        document.documentElement.setAttribute('data-theme', theme);
        document.documentElement.style.colorScheme = theme;
      } catch (e) {
        document.documentElement.setAttribute('data-theme', 'dark');
      }
    })();
  </script>
  <link rel="stylesheet" href="/static/css/mobile.css">
</head>
<body>

  <div class="device-container">

    <div class="status-bar">
      <span id="clock-display">09:41</span>
      <div class="status-bar-indicators">
        <span>4G</span>
        <span>📶</span>
        <span>🔋 92%</span>
      </div>
    </div>

    <header class="app-header">
      <div class="brand-badge">
        <span class="brand-logo">HOT</span>
        <span class="app-id-tag">""" + html.escape(config.APP_IDENTIFIER) + """</span>
      </div>
      <div class="header-actions">
        <a href="/app" class="theme-toggle-btn" style="text-decoration:none; font-size:10px; width:auto; padding:0 8px;" title="Open React SPA">SPA</a>
        <button type="button" id="theme-toggle-btn" class="theme-toggle-btn" aria-label="Toggle color theme" title="Toggle Light/Dark theme">🌙</button>
        <div class="user-badge" title="Logged-in User">
          <span>👤</span> <span id="header-user-name">{{USER_NAME}}</span>
        </div>
        <button class="logout-pill" onclick="logoutUser()" title="Sign Out">↩ Out</button>
      </div>
    </header>

    <div class="sub-header-bar">
      <div style="display:flex; align-items:center; gap:6px;">
        <span class="sub-label">STATUS</span>
        """ + ('<span class="demo-pill" title="Simulated local provider mode">DEMO SANDBOX</span>' if config.SIMULATED_PROVIDER_MODE else '<span class="demo-pill" style="background:rgba(52,199,89,0.16); color:var(--success); border-color:var(--success);">LIVE HOT v3</span>') + """
      </div>
      <div id="offline-toggle" class="offline-pill online" role="button" tabindex="0" title="Click to toggle Online / Offline Encrypted Queue &amp; USSD/SMS fallback">
        <span class="dot"></span> Online (HOT v3)
      </div>
    </div>

    <main class="app-viewport">

      <section class="stock-card">
        <div class="stock-title">
          <span>Personal Wallet Balance</span>
          <span style="color:var(--success); font-weight:700;">● Verified</span>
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

      <!-- TAB 1: AIRTIME, BUNDLES & VOUCHER RECHARGE -->
      <div id="recharge-tab" class="tab-pane active">
        <div class="card-section">
          <div class="section-title">
            <span>📱 Recharge Airtime &amp; Bundles</span>
            <span id="carrier-badge" class="carrier-badge carrier-econet">ECONET</span>
          </div>

          <div class="input-group">
            <label class="input-label" for="recharge-phone">Mobile Number</label>
            <input type="tel" id="recharge-phone" class="text-input" placeholder="e.g. 0771234567 (Econet / NetOne / Telecel)" value="0771234567">
          </div>

          <div class="input-group">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
              <label class="input-label" style="margin-bottom:0;">Currency &amp; Amount</label>
              <div class="currency-toggle" role="group" aria-label="Currency selection">
                <button type="button" class="curr-btn active" data-curr="USD" onclick="setAppCurrency('USD')">USD</button>
                <button type="button" class="curr-btn" data-curr="ZWG" onclick="setAppCurrency('ZWG')">ZWG</button>
              </div>
            </div>
            <div class="amount-chips">
              <div class="chip-btn selected" data-amount="1.00">$1.00</div>
              <div class="chip-btn" data-amount="2.00">$2.00</div>
              <div class="chip-btn" data-amount="5.00">$5.00</div>
              <div class="chip-btn" data-amount="10.00">$10.00</div>
            </div>
            <input type="number" id="custom-amount" class="text-input" placeholder="Custom amount" value="1.00" step="0.5" min="0.5">
          </div>

          <button id="btn-submit-recharge" class="btn-primary" onclick="submitRecharge()">
            ⚡ Recharge Now
          </button>

          <div id="recharge-result"></div>
        </div>

        <div class="card-section">
          <div class="section-title">
            <span>📦 Quick Data &amp; Combo Bundles</span>
            <span style="font-size:10px; color:var(--secondary); font-weight:700;">Auto-Filtered</span>
          </div>
          <div id="bundles-list" style="display:flex; flex-direction:column; gap:8px;">
            <div style="text-align:center; color:var(--text-muted); padding:10px; font-size:12px;">Loading bundles...</div>
          </div>
        </div>

        <div class="card-section">
          <div class="section-title">
            <span>🎟️ Redeem Recharge Voucher Code</span>
            <span style="font-size:10px; color:var(--secondary); font-weight:700;">Instant Wallet Credit</span>
          </div>
          <p class="helper-text">
            Enter a demo voucher code (e.g. <code>HOT-AIR-5USD</code> or <code>HOT-ZWG-50</code>).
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
            <span style="color:var(--zesa); font-size:11px;">Token Generator</span>
          </div>

          <div class="input-group">
            <label class="input-label" for="zesa-meter-input">11-Digit Meter Number</label>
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
            <label class="input-label" for="zesa-amount-input">Purchase Amount (<span id="zesa-curr-label">USD</span>)</label>
            <input type="number" id="zesa-amount-input" class="text-input" value="10.00" step="1" min="1">
          </div>

          <button id="btn-purchase-zesa" class="btn-primary" onclick="purchaseZesaToken()">
            ⚡ Buy Electricity Token
          </button>

          <div id="zesa-result"></div>
        </div>
      </div>

      <!-- TAB 2B: BILL & MERCHANT PAYMENTS -->
      <div id="payments-tab" class="tab-pane">
        <div class="card-section">
          <div class="section-title">
            <span>💸 Bill &amp; Merchant Payments</span>
            <span style="color:var(--secondary); font-size:11px;">HOT Pay</span>
          </div>
          <div class="input-group">
            <label class="input-label" for="payment-biller-select">Biller / Merchant</label>
            <select id="payment-biller-select" class="text-input"></select>
          </div>
          <div class="input-group">
            <label class="input-label" for="payment-account-input">Account / Policy / Till Number</label>
            <input type="text" id="payment-account-input" class="text-input" placeholder="e.g. 104829301" value="104829301">
          </div>
          <div class="input-group">
            <label class="input-label" for="payment-amount-input">Payment Amount</label>
            <input type="number" id="payment-amount-input" class="text-input" value="5.00" step="0.5" min="0.5">
          </div>
          <button id="btn-submit-payment" class="btn-primary" onclick="submitBillPayment()">
            💸 Make Payment
          </button>
          <div id="payment-result"></div>
        </div>
      </div>

      <!-- TAB 3: WALLET & SAVED TOKENS -->
      <div id="wallet-tab" class="tab-pane">
        <div class="card-section">
          <div class="section-title">
            <span>💼 Demo Wallet Top-Up</span>
            <span style="color:var(--success); font-size:11px;">Simulated Credit</span>
          </div>
          <div style="display:flex; gap:8px; margin-bottom:10px;">
            <input type="number" id="deposit-amount-input" class="text-input" placeholder="Amount (e.g. 10.00)" value="10.00" min="0.5" step="0.5">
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
            <span>💼 Token &amp; PIN Vault</span>
            <span style="font-size:11px; color:var(--zesa);">Offline Safe</span>
          </div>
          <p class="helper-text">
            Saved 20-digit ZESA tokens and recharge PINs with 1-tap copy and WhatsApp receipt sharing.
          </p>
          <div id="wallet-list-container">
            <div class="empty-state">Loading wallet...</div>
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
            <div class="empty-state">Loading cards...</div>
          </div>
        </div>
      </div>

      <!-- TAB 5: SECURITY & SAFE DIAL -->
      <div id="security-tab" class="tab-pane">
        <div class="card-section">
          <div class="section-title">
            <span>🔐 Safe Dial — App Security PIN</span>
            <span id="pin-status-badge" class="status-pill-neutral">Checking...</span>
          </div>
          <p class="helper-text">
            Rotate the Safe Dial (mouse, touch, or keyboard ←/→/0-9/Enter) to set or update your 4-digit App Security PIN. Never stored locally; verified via server-side bcrypt &amp; lockout protection.
          </p>
          <div id="safe-dial-host"></div>
          <div id="sec-pin-result" style="margin-top:10px;"></div>
        </div>

        <div class="card-section">
          <div class="section-title">
            <span>🛡️ Account Protection</span>
          </div>

          <div class="switch-row">
            <div>
              <div style="font-size:13px; font-weight:700;">Biometric Prompt Preference</div>
              <div class="helper-sub">Persisted account security preference</div>
            </div>
            <label class="switch">
              <input type="checkbox" id="toggle-biometric" checked onchange="toggleBiometricSetting(this)">
              <span class="slider"></span>
            </label>
          </div>

          <div class="switch-row">
            <div>
              <div style="font-size:13px; font-weight:700;">Active Session</div>
              <div style="font-size:11px; color:var(--success);">● Current Device • Revocable HttpOnly Session</div>
            </div>
            <span class="helper-sub">Active Now</span>
          </div>
        </div>

        <div class="card-section">
          <div class="section-title">
            <span>🔑 Change Password</span>
          </div>
          <div class="input-group">
            <label class="input-label" for="sec-current-pwd">Current Password</label>
            <input type="password" id="sec-current-pwd" class="text-input" placeholder="Current password" autocomplete="current-password">
          </div>
          <div class="input-group">
            <label class="input-label" for="sec-new-pwd">New Password</label>
            <input type="password" id="sec-new-pwd" class="text-input" placeholder="Min. 8 chars with letter &amp; number" autocomplete="new-password">
          </div>
          <div class="input-group">
            <label class="input-label" for="sec-confirm-pwd">Confirm New Password</label>
            <input type="password" id="sec-confirm-pwd" class="text-input" placeholder="Confirm new password" autocomplete="new-password">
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
          <div id="chain-status-banner" class="chain-banner">
            Checking chain integrity...
          </div>
          <p class="helper-text">
            Every confirmed transaction is mined into a SHA-256 tamper-evident block. Sensitive PII is hashed with SHA-256 before storage.
          </p>
          <div id="blockchain-feed">
            <div class="empty-state">Loading blocks...</div>
          </div>
        </div>
      </div>

      <!-- TAB 7: TRANSACTION HISTORY -->
      <div id="history-tab" class="tab-pane">
        <div class="card-section">
          <div class="section-title">
            <span>📋 Transaction Audit &amp; History</span>
            <button class="btn-secondary" style="font-size:11px; padding:4px 8px;" onclick="loadTransactions()">Refresh</button>
          </div>
          <div id="tx-list-container">
            <div class="empty-state">Loading history...</div>
          </div>
        </div>
      </div>

      <!-- TAB 8: WALLPAPERS -->
      <div id="wallpaper-tab" class="tab-pane">
        <div class="card-section">
          <div class="section-title">
            <span>🎨 African Tech AMOLED Wallpapers</span>
            <span style="font-size:10px; background:var(--primary); color:white; padding:2px 6px; border-radius:4px;">VECTOR</span>
          </div>
          <p class="helper-text">
            Procedural vector SVG wallpapers crafted for ultra-low memory footprint.
          </p>
          <div id="wallpapers-grid" class="wallpaper-grid">
            <div class="empty-state" style="grid-column:span 2;">Loading wallpapers...</div>
          </div>
        </div>
      </div>

    </main>

    <nav class="bottom-nav" aria-label="Main navigation">
      <div class="nav-item active" data-tab="recharge-tab">
        <span class="nav-icon">📱</span>
        <span>Recharge</span>
      </div>
      <div class="nav-item" data-tab="zesa-tab">
        <span class="nav-icon">⚡</span>
        <span>ZESA</span>
      </div>
      <div class="nav-item" data-tab="payments-tab">
        <span class="nav-icon">💸</span>
        <span>Pay</span>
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
      <div class="nav-item" data-tab="wallpaper-tab">
        <span class="nav-icon">🎨</span>
        <span>Themes</span>
      </div>
    </nav>

  </div>

  <!-- Modal for Card PIN Verification -->
  <div id="security-modal" class="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="modal-title">
    <div class="modal-dialog">
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:14px;">
        <h3 id="modal-title" style="font-size:16px;">Verify Card PIN</h3>
        <button onclick="closeModal()" aria-label="Close modal" style="background:none; border:none; color:var(--text-muted); font-size:18px; cursor:pointer;">✕</button>
      </div>
      <div id="modal-body">
        <div class="input-group">
          <label class="input-label" for="modal-pin-input">Enter 4-Digit Card PIN</label>
          <input type="password" id="modal-pin-input" class="text-input" maxlength="4" placeholder="••••" style="text-align:center; font-size:24px; letter-spacing:8px;">
        </div>
        <button class="btn-primary" onclick="submitModalPin()">Verify PIN</button>
      </div>
    </div>
  </div>

  <!-- Glass Shatter Celebration Overlay -->
  <div id="glass-shatter-overlay" class="glass-shatter-overlay" aria-hidden="true"></div>

  <script src="/static/js/app.js"></script>
</body>
</html>
"""


@router.get("/", response_class=HTMLResponse)
def index(request: Request):
    user = get_current_user(request)
    if user is None:
        return RedirectResponse(url="/login", status_code=302)
    safe_name = html.escape(user.get("full_name", "HOT User"))
    rendered = HTML_TEMPLATE.replace("{{USER_NAME}}", safe_name)
    return HTMLResponse(content=rendered)


# ---------------------------------------------------------------------------
# Protected App APIs (All strictly authenticated & user-scoped)
# ---------------------------------------------------------------------------

@router.get("/api/app/meta")
def get_app_meta():
    return {
        "app_identifier": config.APP_IDENTIFIER,
        "app_name": config.APP_NAME,
        "simulated_mode": config.SIMULATED_PROVIDER_MODE,
    }


@router.get("/api/app/balances")
def get_balances(request: Request):
    user = require_auth(request)
    dash_vm = DashboardViewModel()
    bal = dash_vm.refresh_balances()
    wallet = storage_service.get_or_create_wallet(user["id"])
    return {
        "usd_balance": bal.usd_balance,
        "zwg_balance": bal.zwg_balance,
        "user_usd_balance": wallet["usd_balance"],
        "user_zwg_balance": wallet["zwg_balance"],
        "stock_balances": [
            {"label": "HOT USD Stock Float", "currency": "USD", "balance": bal.usd_balance, "networks": "Econet / NetOne / Telecel / TelOne / ZESA"},
            {"label": "HOT ZWG Stock Float", "currency": "ZWG", "balance": bal.zwg_balance, "networks": "Econet / NetOne / Telecel / TelOne / ZESA"},
        ],
        "last_updated": bal.last_updated,
        "simulated_mode": config.SIMULATED_PROVIDER_MODE,
    }


@router.post("/api/app/connectivity")
def set_connectivity(online: bool, request: Request):
    user = require_auth(request)
    _set_user_online(user["id"], online)
    sync_stats = {"success": 0, "failed": 0}
    if online:
        s, f = offline_queue_service.process_queue(user_id=user["id"])
        sync_stats = {"success": s, "failed": f}
        msg = f"Online mode active. Synced {s} queued item(s)."
    else:
        msg = "Offline mode activated. Transactions will be AES-256-GCM encrypted & queued."
    return {"online": online, "status": msg, "sync": sync_stats}


@router.post("/api/app/offline/sync")
def sync_user_offline_queue(request: Request):
    user = require_auth(request)
    s, f = offline_queue_service.process_queue(user_id=user["id"])
    return {"success": True, "synced": s, "failed": f}


@router.get("/api/app/bundles")
def list_bundles(request: Request):
    require_auth(request)
    return [b.model_dump() for b in CATALOG_BUNDLES]


@router.post("/api/app/recharge/airtime")
def recharge_airtime(payload: AirtimeRechargePayload, request: Request, user: dict = Depends(require_auth)):
    ip = get_client_ip(request)
    allowed, retry_after = rate_limiter.check_and_record(f"recharge:{user['id']}", 30, 60)
    if not allowed:
        return JSONResponse(
            {"success": False, "error": f"Rate limit exceeded. Wait {retry_after}s."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    vm = RechargeViewModel()
    vm.on_phone_number_changed(payload.phone_number)
    vm.selected_amount = payload.amount
    vm.selected_currency = payload.currency.upper()

    is_online = _get_user_online(user["id"])
    res = vm.execute_airtime_recharge(
        is_online=is_online,
        user_id=user["id"],
        idempotency_key=payload.idempotency_key,
    )

    if res.get("success") and not res.get("offline_queued") and not res.get("duplicate_prevented") and not res.get("pending"):
        try:
            tx_ref = res.get("reference", f"HOT-AIR-{uuid.uuid4().hex[:8].upper()}")
            blockchain_service.add_transaction_block(
                transaction_id=tx_ref,
                tx_type="AIRTIME",
                recipient=payload.phone_number,
                amount=payload.amount,
                currency=payload.currency.upper(),
                user_id=user["id"],
            )
            storage_service.log_audit(
                "AIRTIME_RECHARGE",
                user_id=user["id"],
                details={"reference": tx_ref, "amount": payload.amount, "currency": payload.currency.upper()},
                ip_address=ip,
            )
        except Exception:
            pass
    if not res.get("success"):
        return JSONResponse(res, status_code=400)
    return res


@router.post("/api/app/recharge/bundle")
def recharge_bundle(payload: BundleRechargePayload, request: Request, user: dict = Depends(require_auth)):
    allowed, retry_after = rate_limiter.check_and_record(f"bundle:{user['id']}", 30, 60)
    if not allowed:
        return JSONResponse(
            {"success": False, "error": f"Rate limit exceeded. Wait {retry_after}s."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )
    bundle = next((b for b in CATALOG_BUNDLES if b.id == payload.bundle_id), None)
    if not bundle:
        return JSONResponse({"success": False, "error": "Invalid bundle_id selected."}, status_code=400)

    vm = RechargeViewModel()
    vm.on_phone_number_changed(payload.phone_number)
    vm.selected_currency = payload.currency.upper()

    is_online = _get_user_online(user["id"])
    res = vm.execute_bundle_recharge(
        bundle=bundle,
        is_online=is_online,
        user_id=user["id"],
        idempotency_key=payload.idempotency_key,
    )

    if res.get("success") and not res.get("offline_queued") and not res.get("duplicate_prevented") and not res.get("pending"):
        try:
            tx_ref = res.get("reference", f"HOT-BND-{uuid.uuid4().hex[:8].upper()}")
            blockchain_service.add_transaction_block(
                transaction_id=tx_ref,
                tx_type="BUNDLE",
                recipient=payload.phone_number,
                amount=res.get("amount", bundle.price_usd),
                currency=payload.currency.upper(),
                user_id=user["id"],
            )
        except Exception:
            pass
    if not res.get("success"):
        return JSONResponse(res, status_code=400)
    return res


@router.get("/api/app/zesa/lookup/{meter_number}")
def zesa_lookup(meter_number: str, request: Request):
    require_auth(request)
    if not METER_RE.match(meter_number):
        return JSONResponse({"success": False, "error": "ZESA meter must be exactly 11 digits."}, status_code=400)
    vm = ZesaViewModel()
    lookup = vm.lookup_meter(meter_number)
    if lookup:
        return {"success": True, "simulated": config.SIMULATED_PROVIDER_MODE, **lookup.model_dump()}
    return JSONResponse({"success": False, "error": vm.error_message or "Lookup failed."}, status_code=400)


@router.post("/api/app/zesa/purchase")
def zesa_purchase(payload: ZesaPurchasePayload, request: Request, user: dict = Depends(require_auth)):
    allowed, retry_after = rate_limiter.check_and_record(f"zesa:{user['id']}", 30, 60)
    if not allowed:
        return JSONResponse(
            {"success": False, "error": f"Rate limit exceeded. Wait {retry_after}s."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )
    if not METER_RE.match(payload.meter_number):
        return JSONResponse({"success": False, "error": "ZESA meter must be exactly 11 digits."}, status_code=400)

    vm = ZesaViewModel()
    vm.meter_number = payload.meter_number
    vm.amount = payload.amount
    vm.currency = payload.currency.upper()
    if payload.customer_phone:
        vm.customer_phone = payload.customer_phone

    is_online = _get_user_online(user["id"])
    res = vm.purchase_token(
        is_online=is_online,
        user_id=user["id"],
        idempotency_key=payload.idempotency_key,
    )

    if res.get("success") and not res.get("offline_queued") and not res.get("duplicate_prevented") and not res.get("pending"):
        try:
            tx_ref = res.get("reference", f"HOT-ZESA-{uuid.uuid4().hex[:8].upper()}")
            blockchain_service.add_transaction_block(
                transaction_id=tx_ref,
                tx_type="ZESA",
                recipient=payload.meter_number,
                amount=payload.amount,
                currency=payload.currency.upper(),
                user_id=user["id"],
            )
            storage_service.log_audit(
                "ZESA_PURCHASE",
                user_id=user["id"],
                details={"reference": tx_ref, "amount": payload.amount, "currency": payload.currency.upper()},
                ip_address=get_client_ip(request),
            )
        except Exception:
            pass
    if not res.get("success"):
        return JSONResponse(res, status_code=400)
    return res


@router.get("/api/app/payments/billers")
def list_payment_billers(request: Request):
    require_auth(request)
    vm = PaymentViewModel()
    return [b.model_dump() for b in vm.get_billers()]


@router.post("/api/app/payments/pay")
def make_payment(payload: PaymentPayload, request: Request, user: dict = Depends(require_auth)):
    allowed, retry_after = rate_limiter.check_and_record(f"payment:{user['id']}", 30, 60)
    if not allowed:
        return JSONResponse(
            {"success": False, "error": f"Rate limit exceeded. Wait {retry_after}s."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    vm = PaymentViewModel()
    vm.biller_id = payload.biller_id
    vm.account_reference = payload.account_reference
    vm.amount = payload.amount
    vm.currency = payload.currency.upper()
    if payload.customer_phone:
        vm.customer_phone = payload.customer_phone

    is_online = _get_user_online(user["id"])
    res = vm.execute_payment(
        is_online=is_online,
        user_id=user["id"],
        idempotency_key=payload.idempotency_key,
    )

    if res.get("success") and not res.get("offline_queued") and not res.get("duplicate_prevented") and not res.get("pending"):
        try:
            tx_ref = res.get("reference", f"HOT-PAY-{uuid.uuid4().hex[:8].upper()}")
            blockchain_service.add_transaction_block(
                transaction_id=tx_ref,
                tx_type="PAYMENT",
                recipient=payload.account_reference,
                amount=payload.amount,
                currency=payload.currency.upper(),
                user_id=user["id"],
            )
            storage_service.log_audit(
                "BILL_PAYMENT",
                user_id=user["id"],
                details={
                    "reference": tx_ref,
                    "biller_id": payload.biller_id,
                    "amount": payload.amount,
                    "currency": payload.currency.upper(),
                },
                ip_address=get_client_ip(request),
            )
        except Exception:
            pass
    if not res.get("success"):
        return JSONResponse(res, status_code=400)
    return res


@router.get("/api/app/zesa/saved-meters")
def get_saved_meters(request: Request):
    user = require_auth(request)
    vm = ZesaViewModel()
    return vm.get_saved_meters(user_id=user["id"])


@router.get("/api/app/transactions")
def get_transactions(request: Request):
    user = require_auth(request)
    try:
        reconciliation_service.reconcile_unconfirmed(user_id=user["id"], limit=10)
    except Exception:
        pass  # listing history must never fail because the provider is down
    vm = HistoryViewModel()
    txs = vm.load_transactions(user_id=user["id"])
    return [tx.model_dump() for tx in txs]


@router.get("/api/app/wallet/tokens")
def get_wallet_tokens(request: Request):
    user = require_auth(request)
    vm = TokenWalletViewModel()
    return vm.get_purchased_tokens_and_pins(user_id=user["id"])


@router.get("/api/app/wallet/balance")
def get_user_wallet_balance(request: Request):
    user = require_auth(request)
    wallet = storage_service.get_or_create_wallet(user["id"])
    return {
        "success": True,
        "usd_balance": wallet["usd_balance"],
        "zwg_balance": wallet["zwg_balance"],
        "simulated_mode": config.SIMULATED_PROVIDER_MODE,
    }


@router.post("/api/app/wallet/deposit")
def deposit_user_wallet(payload: WalletDepositPayload, request: Request, user: dict = Depends(require_auth)):
    if not config.SIMULATED_PROVIDER_MODE:
        raise HTTPException(
            status_code=403,
            detail="Self-service demo deposits are disabled in live production mode.",
        )

    allowed, retry_after = rate_limiter.check_and_record(f"deposit:{user['id']}", 20, 60)
    if not allowed:
        return JSONResponse(
            {"detail": f"Rate limit exceeded. Wait {retry_after}s."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    try:
        dec_amt = to_money_decimal(payload.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    curr = payload.currency.upper()
    wallet = storage_service.credit_wallet_atomic(user["id"], float(dec_amt), curr)
    storage_service.log_audit(
        "DEMO_WALLET_DEPOSIT",
        user_id=user["id"],
        details={"amount": float(dec_amt), "currency": curr},
        ip_address=get_client_ip(request),
    )
    return {
        "success": True,
        "simulated": True,
        "message": f"[DEMO] Credited {curr} {float(dec_amt):.2f} to wallet.",
        "usd_balance": wallet["usd_balance"],
        "zwg_balance": wallet["zwg_balance"],
    }


@router.post("/api/app/recharge/redeem-code")
def redeem_recharge_code(payload: RedeemCodePayload, request: Request, user: dict = Depends(require_auth)):
    allowed, retry_after = rate_limiter.check_and_record(f"redeem:{user['id']}", 15, 60)
    if not allowed:
        return JSONResponse(
            {"success": False, "error": f"Too many voucher attempts. Wait {retry_after}s."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    code = payload.code.strip()
    if not code:
        return JSONResponse({"success": False, "error": "Recharge voucher code is required."}, status_code=400)
    result = storage_service.redeem_voucher(code, user["id"])
    if not result.get("success"):
        return JSONResponse(result, status_code=400)
    storage_service.log_audit(
        "VOUCHER_REDEEMED",
        user_id=user["id"],
        details={"code": result["code"], "amount": result["amount"], "currency": result["currency"]},
        ip_address=get_client_ip(request),
    )
    return result


@router.get("/api/app/cards")
def get_virtual_cards(request: Request):
    user = require_auth(request)
    cards = storage_service.get_user_cards(user["id"])
    sanitized = []
    for c in cards:
        item = {
            "id": c["id"],
            "user_id": c["user_id"],
            "card_holder": c["card_holder"],
            "card_number": f"{c['card_number'][:4]}••••••••{c['card_number'][-4:]}",
            "card_type": c["card_type"],
            "expiry_month": c["expiry_month"],
            "expiry_year": c["expiry_year"],
            "masked_cvv": "***",
            "balance": c["balance"],
            "currency": c["currency"],
            "status": c["status"],
            "created_at": c["created_at"],
        }
        sanitized.append(item)
    return sanitized


@router.post("/api/app/cards/create")
def create_virtual_card(payload: CreateCardPayload, request: Request, user: dict = Depends(require_auth)):
    if not PIN_RE.match(payload.pin):
        raise HTTPException(status_code=400, detail="Card PIN must be exactly 4 digits.")
    existing = storage_service.get_user_cards(user["id"])
    if len(existing) >= 10:
        raise HTTPException(status_code=400, detail="Maximum limit of 10 virtual cards reached.")
    card = storage_service.create_virtual_card(
        user_id=user["id"],
        card_holder=user["full_name"],
        pin=payload.pin,
    )
    storage_service.log_audit(
        "VIRTUAL_CARD_CREATED",
        user_id=user["id"],
        details={"card_id": card["id"]},
        ip_address=get_client_ip(request),
    )
    return {
        "success": True,
        "simulated": True,
        "card": {
            "id": card["id"],
            "card_holder": card["card_holder"],
            "card_number": f"{card['card_number'][:4]}••••••••{card['card_number'][-4:]}",
            "card_type": card["card_type"],
            "expiry_month": card["expiry_month"],
            "expiry_year": card["expiry_year"],
            "masked_cvv": "***",
            "status": card["status"],
        },
    }


@router.post("/api/app/cards/{card_id}/toggle-status")
def toggle_virtual_card_status(card_id: str, request: Request):
    user = require_auth(request)
    new_status = storage_service.toggle_card_status(card_id, user["id"])
    if not new_status:
        raise HTTPException(status_code=404, detail="Card not found.")
    storage_service.log_audit(
        "VIRTUAL_CARD_STATUS_TOGGLED",
        user_id=user["id"],
        details={"card_id": card_id, "status": new_status},
        ip_address=get_client_ip(request),
    )
    return {"success": True, "card_id": card_id, "status": new_status}


@router.post("/api/app/cards/{card_id}/verify-pin")
def verify_card_pin(card_id: str, payload: PinPayload, request: Request, user: dict = Depends(require_auth)):
    allowed, retry_after = rate_limiter.check_and_record(f"cardpin:{user['id']}:{card_id}", 10, 60)
    if not allowed:
        return JSONResponse(
            {"success": False, "error": f"Too many attempts. Wait {retry_after}s."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    valid, details, err_msg = storage_service.verify_card_pin_with_details(card_id, user["id"], payload.pin)
    if not valid or not details:
        storage_service.log_audit(
            "CARD_PIN_FAILED",
            severity="WARNING",
            user_id=user["id"],
            details={"card_id": card_id},
            ip_address=get_client_ip(request),
        )
        return JSONResponse({"success": False, "error": err_msg or "Invalid PIN"}, status_code=401)

    storage_service.log_audit(
        "CARD_DETAILS_UNLOCKED",
        user_id=user["id"],
        details={"card_id": card_id},
        ip_address=get_client_ip(request),
    )
    return {"success": True, **details}


@router.get("/api/app/security/status")
def get_security_status(request: Request):
    user = require_auth(request)
    has_pin = storage_service.get_user_pin_hash(user["id"]) is not None
    events = storage_service.get_audit_logs(user["id"], limit=10)
    return {
        "has_pin": has_pin,
        "biometric_enabled": bool(user.get("biometric_enabled", 1)),
        "recent_audit_events": events,
    }


@router.post("/api/app/security/biometric")
def update_biometric_preference(payload: BiometricPayload, request: Request, user: dict = Depends(require_auth)):
    storage_service.set_user_biometric(user["id"], payload.enabled)
    storage_service.log_audit(
        "BIOMETRIC_PREF_UPDATED",
        user_id=user["id"],
        details={"enabled": payload.enabled},
        ip_address=get_client_ip(request),
    )
    return {"success": True, "biometric_enabled": payload.enabled}


@router.post("/api/app/security/set-pin")
def set_security_pin(payload: SetPinPayload, request: Request, user: dict = Depends(require_auth)):
    allowed, retry_after = rate_limiter.check_and_record(f"setpin:{user['id']}", 10, 60)
    if not allowed:
        return JSONResponse(
            {"detail": f"Too many PIN update attempts. Wait {retry_after}s."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    pin = payload.pin.strip()
    if not PIN_RE.match(pin):
        return JSONResponse({"detail": "PIN must be exactly 4 digits."}, status_code=400)

    has_existing_pin = storage_service.get_user_pin_hash(user["id"]) is not None
    if has_existing_pin:
        if not payload.current_pin or not PIN_RE.match(payload.current_pin.strip()):
            return JSONResponse(
                {"detail": "Current 4-digit PIN is required to update your security PIN."},
                status_code=400,
            )
        ok, err_msg = storage_service.verify_user_pin_with_lockout(user["id"], payload.current_pin.strip())
        if not ok:
            storage_service.log_audit(
                "APP_PIN_CHANGE_DENIED",
                severity="WARNING",
                user_id=user["id"],
                ip_address=get_client_ip(request),
            )
            return JSONResponse({"detail": err_msg or "Incorrect current PIN."}, status_code=401)

    storage_service.set_user_pin(user["id"], pin)
    storage_service.log_audit(
        "APP_PIN_UPDATED" if has_existing_pin else "APP_PIN_SET",
        user_id=user["id"],
        ip_address=get_client_ip(request),
    )
    return {
        "success": True,
        "has_pin": True,
        "message": "App security PIN updated successfully." if has_existing_pin else "App security PIN set successfully.",
    }


@router.post("/api/app/security/verify-pin")
def verify_security_pin(payload: PinPayload, request: Request, user: dict = Depends(require_auth)):
    allowed, retry_after = rate_limiter.check_and_record(f"verifypin:{user['id']}", 10, 60)
    if not allowed:
        return JSONResponse(
            {"success": False, "detail": f"Too many PIN attempts. Wait {retry_after}s."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    pin = payload.pin.strip()
    if not PIN_RE.match(pin):
        return JSONResponse({"success": False, "detail": "PIN must be 4 digits."}, status_code=400)

    stored_hash = storage_service.get_user_pin_hash(user["id"])
    if not stored_hash:
        return JSONResponse({"success": False, "detail": "No App Security PIN is configured."}, status_code=400)

    ok, err_msg = storage_service.verify_user_pin_with_lockout(user["id"], pin)
    if not ok:
        storage_service.log_audit(
            "APP_PIN_VERIFY_FAILED",
            severity="WARNING",
            user_id=user["id"],
            ip_address=get_client_ip(request),
        )
        return JSONResponse({"success": False, "detail": err_msg or "Incorrect PIN."}, status_code=401)

    storage_service.log_audit("APP_PIN_VERIFIED", user_id=user["id"], ip_address=get_client_ip(request))
    return {"success": True, "message": "PIN verified."}


@router.get("/api/app/wallpapers")
def get_wallpapers(request: Request):
    require_auth(request)
    vm = WallpaperViewModel()
    return [w.model_dump() for w in vm.get_wallpapers()]


@router.post("/api/app/wallpapers/{wp_id}/theme")
def apply_wallpaper_theme(wp_id: str, request: Request):
    require_auth(request)
    vm = WallpaperViewModel()
    wp = vm.get_wallpaper_by_id(wp_id)
    if not wp:
        raise HTTPException(status_code=404, detail="Wallpaper not found")
    data_uri = vm.get_wallpaper_data_uri(wp_id)
    return {"success": True, "title": wp.title, "data_uri": data_uri}