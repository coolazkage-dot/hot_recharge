// HOT Recharge Mobile App — Classic Shell Client (XSS-safe, Theme, Safe Dial, Glass Shatter)

let isOnline = true;
let currentCurrency = "USD";
let activeAmount = 1.0;
let modalActionCallback = null;
let bundlesCatalog = [];
let hasExistingPin = false;

function escapeHtml(value) {
  const str = String(value ?? "");
  return str
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

document.addEventListener("DOMContentLoaded", () => {
  setupThemeToggle();
  setupClock();
  setupTabs();
  setupCarrierDetection();
  setupAmountChips();
  setupOfflineToggle();
  fetchBalances();
  loadBundles();
  loadBillers();
  loadTransactions();
  loadSavedMeters();
  loadVirtualCards();
  loadBlockchain();
  loadSecurityStatus();
});

// ---------------- Light / Dark Theme Toggle ----------------
function setupThemeToggle() {
  const btn = document.getElementById("theme-toggle-btn");
  if (!btn) return;
  const syncBtn = () => {
    const cur = document.documentElement.getAttribute("data-theme") || "dark";
    btn.textContent = cur === "dark" ? "☀️" : "🌙";
    btn.setAttribute("aria-pressed", cur === "light" ? "true" : "false");
    btn.title = cur === "dark" ? "Switch to Light Mode" : "Switch to Dark Mode";
  };
  syncBtn();
  btn.addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme") || "dark";
    const next = cur === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    document.documentElement.style.colorScheme = next;
    try { localStorage.setItem("hot_theme", next); } catch (e) {}
    syncBtn();
  });
}

// ---------------- Clock ----------------
function setupClock() {
  const clockEl = document.getElementById("clock-display");
  function updateTime() {
    const now = new Date();
    const hrs = String(now.getHours()).padStart(2, "0");
    const mins = String(now.getMinutes()).padStart(2, "0");
    if (clockEl) clockEl.textContent = `${hrs}:${mins}`;
  }
  updateTime();
  setInterval(updateTime, 10000);
}

// ---------------- Global Secure Fetch ----------------
async function secureFetch(url, options = {}) {
  try {
    const res = await fetch(url, { credentials: "include", ...options });
    if (res.status === 401 && !url.includes("/verify-pin") && !url.includes("/set-pin")) {
      window.location.href = "/login";
      return null;
    }
    return res;
  } catch (err) {
    console.error("Network request error");
    throw err;
  }
}

async function logoutUser() {
  try {
    await secureFetch("/api/auth/logout", { method: "POST" });
  } finally {
    window.location.href = "/login";
  }
}

// ---------------- Tab Navigation ----------------
function setupTabs() {
  const navItems = document.querySelectorAll(".nav-item");
  navItems.forEach((item) => {
    item.addEventListener("click", () => {
      navItems.forEach((n) => n.classList.remove("active"));
      item.classList.add("active");
      const tabId = item.getAttribute("data-tab");
      document.querySelectorAll(".tab-pane").forEach((p) => p.classList.remove("active"));
      const targetPane = document.getElementById(tabId);
      if (targetPane) targetPane.classList.add("active");

      if (tabId === "history-tab") loadTransactions();
      if (tabId === "wallet-tab") { fetchBalances(); loadTokenWallet(); }
      if (tabId === "cards-tab") loadVirtualCards();
      if (tabId === "chain-tab") loadBlockchain();
      if (tabId === "wallpaper-tab") loadWallpapers();
      if (tabId === "security-tab") loadSecurityStatus();
    });
  });
}

// ---------------- Currency & Carrier Detection ----------------
function setAppCurrency(curr) {
  currentCurrency = curr;
  document.querySelectorAll(".curr-btn").forEach((b) => {
    b.classList.toggle("active", b.getAttribute("data-curr") === curr);
  });
  const zesaLbl = document.getElementById("zesa-curr-label");
  if (zesaLbl) zesaLbl.textContent = curr;
  renderBundles();
}

function detectCarrierFromPhone(val) {
  const clean = val.trim().replace(/\s+/g, "");
  if (clean.startsWith("077") || clean.startsWith("078") || clean.startsWith("+26377") || clean.startsWith("+26378")) {
    return { carrier: "ECONET", badgeClass: "carrier-econet" };
  }
  if (clean.startsWith("071") || clean.startsWith("+26371")) {
    return { carrier: "NETONE", badgeClass: "carrier-netone" };
  }
  if (clean.startsWith("073") || clean.startsWith("+26373")) {
    return { carrier: "TELECEL", badgeClass: "carrier-telecel" };
  }
  return { carrier: "UNKNOWN", badgeClass: "carrier-unknown" };
}

function setupCarrierDetection() {
  const phoneInput = document.getElementById("recharge-phone");
  const carrierBadge = document.getElementById("carrier-badge");
  if (!phoneInput || !carrierBadge) return;

  phoneInput.addEventListener("input", (e) => {
    const { carrier, badgeClass } = detectCarrierFromPhone(e.target.value);
    carrierBadge.textContent = carrier;
    carrierBadge.className = `carrier-badge ${badgeClass}`;
    renderBundles();
  });
}

function setupAmountChips() {
  document.querySelectorAll(".chip-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".chip-btn").forEach((b) => b.classList.remove("selected"));
      btn.classList.add("selected");
      activeAmount = parseFloat(btn.getAttribute("data-amount"));
      const customInput = document.getElementById("custom-amount");
      if (customInput) customInput.value = activeAmount;
    });
  });
}

function setupOfflineToggle() {
  const pill = document.getElementById("offline-toggle");
  if (!pill) return;

  const toggle = async () => {
    isOnline = !isOnline;
    if (isOnline) {
      pill.className = "offline-pill online";
      pill.innerHTML = `<span class="dot"></span> Online (HOT v3)`;
      const res = await secureFetch("/api/app/connectivity?online=true", { method: "POST" });
      const data = res ? await res.json().catch(() => ({})) : {};
      showToast(data.status || "Online: Live HOT v3 processing active.");
      fetchBalances();
      loadTransactions();
      loadBlockchain();
    } else {
      pill.className = "offline-pill offline";
      pill.innerHTML = `<span class="dot"></span> Offline (Queue)`;
      await secureFetch("/api/app/connectivity?online=false", { method: "POST" });
      showToast("Offline Mode: Transactions encrypted via AES-256-GCM + USSD/SMS fallback.");
    }
  };

  pill.addEventListener("click", toggle);
  pill.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      toggle();
    }
  });
}

async function fetchBalances() {
  try {
    const res = await secureFetch("/api/app/balances");
    if (!res) return;
    const data = await res.json();
    const usd = Number(data.user_usd_balance ?? data.usd_balance ?? 0);
    const zwg = Number(data.user_zwg_balance ?? data.zwg_balance ?? 0);
    const usdEl = document.getElementById("wallet-usd-balance");
    const zwgEl = document.getElementById("wallet-zwg-balance");
    if (usdEl) usdEl.textContent = `$${usd.toFixed(2)}`;
    if (zwgEl) zwgEl.textContent = `${zwg.toFixed(2)} ZWG`;
  } catch (e) {
    console.error("Failed to fetch balance");
  }
}

// ---------------- Bundles ----------------
async function loadBundles() {
  try {
    const res = await secureFetch("/api/app/bundles");
    if (!res || !res.ok) return;
    bundlesCatalog = await res.json();
    renderBundles();
  } catch (e) {}
}

function renderBundles() {
  const container = document.getElementById("bundles-list");
  if (!container) return;
  const phoneVal = document.getElementById("recharge-phone")?.value || "";
  const { carrier } = detectCarrierFromPhone(phoneVal);
  const filtered = carrier === "UNKNOWN" ? bundlesCatalog : bundlesCatalog.filter((b) => b.network === carrier);
  if (filtered.length === 0) {
    container.innerHTML = `<div class="empty-state">No bundles available for ${escapeHtml(carrier)}</div>`;
    return;
  }
  container.innerHTML = filtered
    .map((b) => {
      const price = currentCurrency === "USD" ? `$${Number(b.price_usd).toFixed(2)}` : `${Number(b.price_zwg).toFixed(2)} ZWG`;
      return `
        <div class="bundle-row">
          <div>
            <div style="font-size:12px; font-weight:700;">${escapeHtml(b.title)}</div>
            <div class="helper-sub">${escapeHtml(b.data_allowance)} • ${escapeHtml(b.validity)}</div>
          </div>
          <button class="btn-secondary" style="white-space:nowrap;" onclick="buyBundle('${escapeHtml(b.id)}')">Buy ${escapeHtml(price)}</button>
        </div>
      `;
    })
    .join("");
}

async function buyBundle(bundleId) {
  const phone = document.getElementById("recharge-phone").value.trim();
  const resultDiv = document.getElementById("recharge-result");
  try {
    const res = await secureFetch("/api/app/recharge/bundle", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        phone_number: phone,
        bundle_id: bundleId,
        currency: currentCurrency,
        idempotency_key: crypto.randomUUID ? crypto.randomUUID() : undefined,
      }),
    });
    if (!res) return;
    const data = await res.json();
    renderRechargeResponse(resultDiv, data);
    if (data.success && !data.offline_queued) {
      fetchBalances();
      loadTransactions();
      loadBlockchain();
    }
  } catch (e) {
    resultDiv.innerHTML = `<div style="color:var(--danger); padding:10px; font-size:12px;">Network error activating bundle.</div>`;
  }
}

function renderUssdSmsBlock(data) {
  if (!data.ussd_code && !data.sms_info) return "";
  const ussdHtml = data.ussd_code
    ? `<div><strong>USSD Zero-Data Dial:</strong> <code>${escapeHtml(data.ussd_code)}</code></div>`
    : "";
  const smsHtml = data.sms_info
    ? `<div style="margin-top:4px;"><strong>SMS Fallback (${escapeHtml(data.sms_info.recipient)}):</strong> <code>${escapeHtml(data.sms_info.body)}</code></div>`
    : "";
  return `<div class="ussd-fallback-box">${ussdHtml}${smsHtml}</div>`;
}

function renderRechargeResponse(resultDiv, data) {
  if (data.offline_queued) {
    resultDiv.innerHTML = `
      <div style="background: rgba(255,149,0,0.14); border:1px solid var(--warning); border-radius:10px; padding:12px; margin-top:12px;">
        <div style="color:var(--warning); font-weight:700; font-size:13px;">🔒 Offline Encrypted &amp; Queued</div>
        <div style="font-size:12px; margin-top:4px;">${escapeHtml(data.message)}</div>
        <div style="font-size:11px; color:var(--text-muted); margin-top:4px;">Ref: ${escapeHtml(data.reference)}</div>
        ${renderUssdSmsBlock(data)}
      </div>
    `;
  } else if (data.success) {
    resultDiv.innerHTML = `
      <div style="background: rgba(52,199,89,0.14); border:1px solid var(--success); border-radius:10px; padding:12px; margin-top:12px;">
        <div style="color:var(--success); font-weight:700; font-size:13px;">✓ Transaction Successful (Simulated Demo)</div>
        <div style="font-size:12px; margin-top:4px;">${escapeHtml(data.message)}</div>
        ${data.pin ? `<div class="token-display-box" style="margin:8px 0;"><div class="token-digits">${escapeHtml(data.pin)}</div><div class="helper-sub">Direct Top-up PIN</div></div>` : ""}
        <div style="font-size:11px; color:var(--text-muted);">Tx Ref: ${escapeHtml(data.reference)} • Mined to Audit Chain</div>
        ${renderUssdSmsBlock(data)}
      </div>
    `;
  } else {
    resultDiv.innerHTML = `<div style="color:var(--danger); padding:10px; font-size:12px; font-weight:600;">✕ ${escapeHtml(data.detail || data.error || "Transaction failed")}</div>`;
  }
}

// ---------------- Airtime Recharge ----------------
async function submitRecharge() {
  const phone = document.getElementById("recharge-phone").value.trim();
  const amount = parseFloat(document.getElementById("custom-amount").value || activeAmount);
  const resultDiv = document.getElementById("recharge-result");
  const btn = document.getElementById("btn-submit-recharge");

  if (!phone || phone.length < 9) {
    showToast("Please enter a valid mobile number (e.g. 0771234567)");
    return;
  }

  btn.disabled = true;
  btn.textContent = "Processing...";

  try {
    const res = await secureFetch("/api/app/recharge/airtime", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        phone_number: phone,
        amount: amount,
        currency: currentCurrency,
        idempotency_key: crypto.randomUUID ? crypto.randomUUID() : undefined,
      }),
    });
    if (!res) return;
    const data = await res.json();
    renderRechargeResponse(resultDiv, data);
    if (data.success && !data.offline_queued) {
      fetchBalances();
      loadTransactions();
      loadBlockchain();
    }
  } catch (e) {
    resultDiv.innerHTML = `<div style="color:var(--danger); padding:10px; font-size:12px;">Network error processing recharge</div>`;
  } finally {
    btn.disabled = false;
    btn.textContent = "⚡ Recharge Now";
  }
}

// ---------------- Redeem Voucher Code (triggers Glass Shatter on success) ----------------
async function redeemVoucherCode() {
  const input = document.getElementById("voucher-code-input");
  const code = (input.value || "").trim();
  const resDiv = document.getElementById("voucher-result");
  if (!code) {
    showToast("Please enter a voucher code");
    return;
  }
  resDiv.innerHTML = `<span class="helper-sub">Validating code...</span>`;
  try {
    const res = await secureFetch("/api/app/recharge/redeem-code", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code }),
    });
    if (!res) return;
    const data = await res.json();
    if (data.success) {
      resDiv.innerHTML = `<div style="color:var(--success); font-size:12px; font-weight:700;">✓ ${escapeHtml(data.message)}</div>`;
      input.value = "";
      fetchBalances();
      loadTransactions();
      triggerGlassShatter();
      showToast(`Wallet credited with ${data.currency} ${Number(data.amount).toFixed(2)}!`);
    } else {
      resDiv.innerHTML = `<div style="color:var(--danger); font-size:12px;">✕ ${escapeHtml(data.error || data.detail || "Invalid voucher code.")}</div>`;
    }
  } catch (e) {
    resDiv.innerHTML = `<div style="color:var(--danger); font-size:12px;">Error redeeming code</div>`;
  }
}

// ---------------- ZESA Electricity ----------------
async function verifyZesaMeter() {
  const meter = document.getElementById("zesa-meter-input").value.trim();
  const infoDiv = document.getElementById("meter-lookup-info");
  if (meter.length !== 11) {
    showToast("11-digit meter number required");
    return;
  }
  infoDiv.innerHTML = `<span class="helper-sub">Verifying with ZETDC simulator...</span>`;
  try {
    const res = await secureFetch(`/api/app/zesa/lookup/${encodeURIComponent(meter)}`);
    if (!res) return;
    const data = await res.json();
    if (data.success) {
      infoDiv.innerHTML = `
        <div style="background:var(--surface-input); border:1px solid var(--card-border); border-radius:8px; padding:10px; margin-top:8px; font-size:12px;">
          <div><strong>Customer:</strong> <span style="color:var(--zesa);">${escapeHtml(data.customer_name)}</span></div>
          <div class="helper-sub">${escapeHtml(data.address)}</div>
          <div style="margin-top:4px;">Status: <span style="color:var(--success); font-weight:700;">${escapeHtml(data.meter_status)}</span></div>
        </div>
      `;
    } else {
      infoDiv.innerHTML = `<div style="color:var(--danger); font-size:12px; margin-top:6px;">${escapeHtml(data.error || "Meter lookup failed")}</div>`;
    }
  } catch (e) {
    infoDiv.innerHTML = `<div style="color:var(--danger); font-size:12px; margin-top:6px;">Connection error</div>`;
  }
}

async function purchaseZesaToken() {
  const meter = document.getElementById("zesa-meter-input").value.trim();
  const amount = parseFloat(document.getElementById("zesa-amount-input").value || 10.0);
  const resultDiv = document.getElementById("zesa-result");
  const btn = document.getElementById("btn-purchase-zesa");

  if (meter.length !== 11) {
    showToast("Valid 11-digit meter required");
    return;
  }

  btn.disabled = true;
  btn.textContent = "Purchasing token...";

  try {
    const res = await secureFetch("/api/app/zesa/purchase", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        meter_number: meter,
        amount: amount,
        currency: currentCurrency,
        idempotency_key: crypto.randomUUID ? crypto.randomUUID() : undefined,
      }),
    });
    if (!res) return;
    const data = await res.json();

    if (data.offline_queued) {
      resultDiv.innerHTML = `
        <div style="background: rgba(255,149,0,0.14); border:1px solid var(--warning); border-radius:10px; padding:12px; margin-top:12px;">
          <div style="color:var(--warning); font-weight:700;">Offline Encrypted Queue</div>
          <div style="font-size:12px; margin-top:4px;">${escapeHtml(data.message)}</div>
          ${renderUssdSmsBlock(data)}
        </div>
      `;
    } else if (data.success) {
      resultDiv.innerHTML = `
        <div style="background: rgba(52,199,89,0.14); border:1px solid var(--success); border-radius:10px; padding:12px; margin-top:12px;">
          <div style="color:var(--success); font-weight:700;">✓ ZESA Token Generated (Simulated Demo)</div>
          <div class="token-display-box">
            <div class="helper-sub">20-DIGIT PREPAID TOKEN</div>
            <div class="token-digits">${escapeHtml(data.token)}</div>
            <div style="font-size:12px; color:var(--zesa); font-weight:700;">${escapeHtml(data.kwh_units)} kWh Units</div>
          </div>
          <div style="display:flex; gap:8px;">
            <button class="btn-secondary" style="flex:1;" onclick="copyTokenToClipboard('${escapeHtml(data.token)}')">📋 Copy Token</button>
            <button class="btn-secondary" style="flex:1;" onclick="shareTokenWhatsApp('${escapeHtml(data.token)}', '${escapeHtml(meter)}', '${escapeHtml(currentCurrency)} ${amount.toFixed(2)}')">💬 WhatsApp</button>
          </div>
        </div>
      `;
      triggerGlassShatter();
      fetchBalances();
      loadTransactions();
      loadTokenWallet();
      loadSavedMeters();
      loadBlockchain();
    } else {
      resultDiv.innerHTML = `<div style="color:var(--danger); padding:10px; font-size:12px; font-weight:600;">✕ ${escapeHtml(data.detail || data.error || "Purchase failed")}</div>`;
    }
  } catch (e) {
    resultDiv.innerHTML = `<div style="color:var(--danger); padding:10px; font-size:12px;">Network error purchasing token</div>`;
  } finally {
    btn.disabled = false;
    btn.textContent = "⚡ Buy Electricity Token";
  }
}

// ---------------- Deposit ----------------
async function depositWalletFunds() {
  const amtInput = document.getElementById("deposit-amount-input");
  const currSelect = document.getElementById("deposit-currency-select");
  const resDiv = document.getElementById("deposit-result");
  const amount = parseFloat(amtInput.value || 0);
  const currency = currSelect.value || "USD";

  if (!amount || amount <= 0) {
    showToast("Enter a positive deposit amount");
    return;
  }

  resDiv.innerHTML = `<span class="helper-sub">Processing simulated deposit...</span>`;
  try {
    const res = await secureFetch("/api/app/wallet/deposit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ amount, currency }),
    });
    if (!res) return;
    const data = await res.json();
    if (data.success) {
      resDiv.innerHTML = `<div style="color:var(--success); font-size:12px; font-weight:700; margin-top:6px;">✓ ${escapeHtml(data.message)}</div>`;
      fetchBalances();
      showToast(`Credited ${currency} ${amount.toFixed(2)} (Demo)`);
    } else {
      resDiv.innerHTML = `<div style="color:var(--danger); font-size:12px; margin-top:6px;">✕ ${escapeHtml(data.detail || "Deposit failed")}</div>`;
    }
  } catch (e) {
    resDiv.innerHTML = `<div style="color:var(--danger); font-size:12px;">Error depositing funds</div>`;
  }
}

// ---------------- Virtual Cards ----------------
async function loadVirtualCards() {
  const container = document.getElementById("virtual-cards-list");
  if (!container) return;
  try {
    const res = await secureFetch("/api/app/cards");
    if (!res) return;
    const cards = await res.json();
    if (cards.length === 0) {
      container.innerHTML = `<div class="empty-state">No virtual cards yet. Tap "+ New Card" to generate one.</div>`;
      return;
    }
    container.innerHTML = cards
      .map((c) => {
        const isFrozen = c.status === "FROZEN";
        const masked = c.card_number
          ? `${c.card_number.slice(0, 4)} •••• •••• ${c.card_number.slice(-4)}`
          : "4200 •••• •••• 1234";
        return `
          <div class="virtual-card-box ${isFrozen ? "frozen" : ""}" id="card-card-${escapeHtml(c.id)}">
            <div class="card-top">
              <div class="card-chip"></div>
              <div class="card-network">${escapeHtml(c.card_type || "VISA")}</div>
            </div>
            <div class="card-number-display" id="num-${escapeHtml(c.id)}">${escapeHtml(masked)}</div>
            <div class="card-bottom-row">
              <div>
                <div class="card-label">CARDHOLDER</div>
                <div class="card-val">${escapeHtml(c.card_holder)}</div>
              </div>
              <div>
                <div class="card-label">EXPIRES</div>
                <div class="card-val">${String(c.expiry_month).padStart(2, "0")}/${String(c.expiry_year).slice(-2)}</div>
              </div>
              <div>
                <div class="card-label">CVV</div>
                <div class="card-val" id="cvv-${escapeHtml(c.id)}" style="color:#FFD60A;">•••</div>
              </div>
              <div>
                <div class="card-label">STATUS</div>
                <div class="card-val" style="color:${isFrozen ? "#FF9500" : "#34C759"};">${escapeHtml(c.status)}</div>
              </div>
            </div>
          </div>
          <div style="display:flex; gap:8px; margin-bottom:16px;">
            <button class="btn-secondary" style="flex:1; font-size:12px;" onclick="viewCardDetailsPrompt('${escapeHtml(c.id)}')">👁️ Show Details</button>
            <button class="btn-secondary" style="flex:1; font-size:12px; color:${isFrozen ? "var(--success)" : "var(--warning)"};" onclick="toggleCardStatus('${escapeHtml(c.id)}')">
              ${isFrozen ? "🔓 Unfreeze" : "❄️ Freeze"}
            </button>
          </div>
        `;
      })
      .join("");
  } catch (e) {
    container.innerHTML = `<div style="color:var(--danger);">Error loading virtual cards</div>`;
  }
}

async function createNewVirtualCard() {
  try {
    const res = await secureFetch("/api/app/cards/create", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pin: "1234" }),
    });
    if (!res) return;
    const data = await res.json();
    if (data.success) {
      triggerGlassShatter();
      showToast("New virtual Visa card generated!");
      loadVirtualCards();
    } else {
      showToast(data.detail || "Unable to create virtual card");
    }
  } catch (e) {
    showToast("Error creating virtual card");
  }
}

async function toggleCardStatus(cardId) {
  try {
    const res = await secureFetch(`/api/app/cards/${encodeURIComponent(cardId)}/toggle-status`, { method: "POST" });
    if (!res) return;
    const data = await res.json();
    if (data.success) {
      showToast(`Card is now ${data.status}`);
      loadVirtualCards();
    }
  } catch (e) {
    showToast("Failed to toggle card status");
  }
}

function viewCardDetailsPrompt(cardId) {
  openModal("Verify Card PIN (Default: 1234)", async (pin) => {
    try {
      const res = await secureFetch(`/api/app/cards/${encodeURIComponent(cardId)}/verify-pin`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pin }),
      });
      if (!res) return;
      const data = await res.json();
      if (data.success) {
        closeModal();
        const numEl = document.getElementById(`num-${cardId}`);
        const cvvEl = document.getElementById(`cvv-${cardId}`);
        if (numEl) numEl.textContent = data.card_number;
        if (cvvEl) cvvEl.textContent = data.cvv;
        triggerGlassShatter();
        showToast("Card details unlocked!");
      } else {
        showToast(data.error || "Incorrect PIN");
      }
    } catch (e) {
      showToast("Verification failed");
    }
  });
}

// ---------------- Safe Dial Security PIN Controller ----------------
let dialState = {
  selectedDigit: 0,
  step: "new", // "current" | "new" | "confirm"
  currentPin: "",
  newPin: "",
  confirmPin: "",
};

async function loadSecurityStatus() {
  try {
    const res = await secureFetch("/api/app/security/status");
    if (!res || !res.ok) return;
    const data = await res.json();
    hasExistingPin = Boolean(data.has_pin);
    const badge = document.getElementById("pin-status-badge");
    if (badge) {
      badge.textContent = hasExistingPin ? "PIN Active" : "PIN Not Set";
      badge.style.color = hasExistingPin ? "var(--success)" : "var(--warning)";
    }
    const bioCb = document.getElementById("toggle-biometric");
    if (bioCb) bioCb.checked = Boolean(data.biometric_enabled);
    resetSafeDial();
  } catch (e) {}
}

function resetSafeDial() {
  dialState = {
    selectedDigit: 0,
    step: hasExistingPin ? "current" : "new",
    currentPin: "",
    newPin: "",
    confirmPin: "",
  };
  renderSafeDial();
}

function getActiveDialBuffer() {
  if (dialState.step === "current") return dialState.currentPin;
  if (dialState.step === "new") return dialState.newPin;
  return dialState.confirmPin;
}

function setActiveDialBuffer(val) {
  if (dialState.step === "current") dialState.currentPin = val;
  else if (dialState.step === "new") dialState.newPin = val;
  else dialState.confirmPin = val;
}

function renderSafeDial() {
  const host = document.getElementById("safe-dial-host");
  if (!host) return;

  const buf = getActiveDialBuffer();
  const stageLabel =
    dialState.step === "current"
      ? "Step 1/3: Enter Current 4-Digit PIN"
      : dialState.step === "new"
      ? hasExistingPin
        ? "Step 2/3: Dial New 4-Digit PIN"
        : "Step 1/2: Dial New 4-Digit PIN"
      : hasExistingPin
      ? "Step 3/3: Confirm New 4-Digit PIN"
      : "Step 2/2: Confirm New 4-Digit PIN";

  const dotsHtml = [0, 1, 2, 3]
    .map((i) => `<span class="safe-dial-dot ${i < buf.length ? "filled" : ""}"></span>`)
    .join("");

  const digitsHtml = Array.from({ length: 10 }, (_, d) => {
    const angleDeg = d * 36 - 90;
    const rad = (angleDeg * Math.PI) / 180;
    const radius = 84;
    const x = 105 + radius * Math.cos(rad);
    const y = 105 + radius * Math.sin(rad);
    const activeClass = d === dialState.selectedDigit ? "active" : "";
    return `<button type="button" class="safe-dial-digit ${activeClass}" style="left:${x.toFixed(1)}px; top:${y.toFixed(1)}px;" onclick="selectDialDigit(${d}, true)" aria-label="Digit ${d}">${d}</button>`;
  }).join("");

  const rotorDeg = dialState.selectedDigit * 36;

  host.innerHTML = `
    <div class="safe-dial-wrapper">
      <div class="safe-dial-stage-label">${escapeHtml(stageLabel)}</div>
      <div class="safe-dial-dots" aria-label="${buf.length} of 4 digits entered">${dotsHtml}</div>
      <div
        id="safe-dial-ring"
        class="safe-dial-ring"
        tabindex="0"
        role="slider"
        aria-label="Interactive Safe Dial"
        aria-valuemin="0"
        aria-valuemax="9"
        aria-valuenow="${dialState.selectedDigit}"
      >
        <div class="safe-dial-rotor" style="transform: rotate(${rotorDeg}deg);">
          <div class="safe-dial-needle"></div>
        </div>
        ${digitsHtml}
        <button type="button" class="safe-dial-center" onclick="lockInDialDigit()" title="Enter selected digit">
          <span style="font-size:22px; line-height:1;">${dialState.selectedDigit}</span>
          <span style="font-size:9px; color:var(--text-muted); margin-top:2px;">LOCK IN</span>
        </button>
      </div>
      <div class="safe-dial-actions">
        <button type="button" class="btn-secondary" style="flex:1;" onclick="backspaceDialDigit()">⌫ Undo</button>
        <button type="button" class="btn-secondary" style="flex:1;" onclick="resetSafeDial()">Reset</button>
      </div>
    </div>
  `;

  const ring = document.getElementById("safe-dial-ring");
  if (ring) {
    ring.addEventListener("keydown", handleSafeDialKeydown);
    ring.addEventListener("pointerdown", handleSafeDialPointerDown);
  }
}

function handleSafeDialKeydown(e) {
  if (e.key === "ArrowRight" || e.key === "ArrowUp") {
    e.preventDefault();
    selectDialDigit((dialState.selectedDigit + 1) % 10, false);
  } else if (e.key === "ArrowLeft" || e.key === "ArrowDown") {
    e.preventDefault();
    selectDialDigit((dialState.selectedDigit + 9) % 10, false);
  } else if (/^[0-9]$/.test(e.key)) {
    e.preventDefault();
    selectDialDigit(parseInt(e.key, 10), true);
  } else if (e.key === "Backspace") {
    e.preventDefault();
    backspaceDialDigit();
  } else if (e.key === "Enter" || e.key === " ") {
    e.preventDefault();
    lockInDialDigit();
  }
}

function handleSafeDialPointerDown(e) {
  if (e.target.closest(".safe-dial-digit") || e.target.closest(".safe-dial-center")) return;
  const ring = document.getElementById("safe-dial-ring");
  if (!ring) return;
  const updateFromEvent = (ev) => {
    const rect = ring.getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    const angle = Math.atan2(ev.clientY - cy, ev.clientX - cx) * (180 / Math.PI) + 90;
    const norm = ((angle % 360) + 360) % 360;
    const digit = Math.round(norm / 36) % 10;
    if (digit !== dialState.selectedDigit) {
      dialState.selectedDigit = digit;
      renderSafeDial();
    }
  };
  updateFromEvent(e);
  const onMove = (ev) => updateFromEvent(ev);
  const onUp = () => {
    window.removeEventListener("pointermove", onMove);
    window.removeEventListener("pointerup", onUp);
  };
  window.addEventListener("pointermove", onMove);
  window.addEventListener("pointerup", onUp);
}

function selectDialDigit(digit, autoLock) {
  dialState.selectedDigit = digit;
  if (autoLock) {
    lockInDialDigit();
  } else {
    renderSafeDial();
    document.getElementById("safe-dial-ring")?.focus();
  }
}

function backspaceDialDigit() {
  const buf = getActiveDialBuffer();
  if (buf.length > 0) {
    setActiveDialBuffer(buf.slice(0, -1));
    renderSafeDial();
  }
}

async function lockInDialDigit() {
  const resDiv = document.getElementById("sec-pin-result");
  const buf = getActiveDialBuffer();
  if (buf.length >= 4) return;
  const updated = buf + String(dialState.selectedDigit);
  setActiveDialBuffer(updated);

  if (updated.length < 4) {
    renderSafeDial();
    return;
  }

  if (dialState.step === "current") {
    dialState.step = "new";
    renderSafeDial();
    return;
  }
  if (dialState.step === "new") {
    dialState.step = "confirm";
    renderSafeDial();
    return;
  }

  // Confirm step completed
  if (dialState.newPin !== dialState.confirmPin) {
    if (resDiv) resDiv.innerHTML = `<div style="color:var(--danger); font-size:12px; font-weight:700;">✕ PINs did not match. Please dial again.</div>`;
    resetSafeDial();
    return;
  }

  try {
    const payload = hasExistingPin
      ? { current_pin: dialState.currentPin, pin: dialState.newPin }
      : { pin: dialState.newPin };
    const res = await secureFetch("/api/app/security/set-pin", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = res ? await res.json() : {};
    if (res && res.ok && data.success) {
      hasExistingPin = true;
      if (resDiv) resDiv.innerHTML = `<div style="color:var(--success); font-size:12px; font-weight:700;">✓ ${escapeHtml(data.message)}</div>`;
      triggerGlassShatter();
      loadSecurityStatus();
    } else {
      if (resDiv) resDiv.innerHTML = `<div style="color:var(--danger); font-size:12px; font-weight:700;">✕ ${escapeHtml(data.detail || "Failed to update PIN.")}</div>`;
      resetSafeDial();
    }
  } catch (e) {
    if (resDiv) resDiv.innerHTML = `<div style="color:var(--danger); font-size:12px;">Network error saving PIN.</div>`;
    resetSafeDial();
  }
}

async function toggleBiometricSetting(cb) {
  try {
    const res = await secureFetch("/api/app/security/biometric", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: cb.checked }),
    });
    if (res && res.ok) {
      showToast(cb.checked ? "Biometric preference ENABLED." : "Biometric preference DISABLED.");
    }
  } catch (e) {}
}

async function submitPasswordChange() {
  const current_password = document.getElementById("sec-current-pwd").value;
  const new_password = document.getElementById("sec-new-pwd").value;
  const confirm_password = document.getElementById("sec-confirm-pwd").value;
  const resDiv = document.getElementById("sec-pwd-result");

  if (!current_password || !new_password) {
    showToast("Please enter current and new password");
    return;
  }

  try {
    const res = await secureFetch("/api/auth/change-password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ current_password, new_password, confirm_password }),
    });
    if (!res) return;
    const data = await res.json();
    if (data.success) {
      resDiv.innerHTML = `<div style="color:var(--success); font-size:12px; font-weight:700;">✓ Password updated successfully!</div>`;
      document.getElementById("sec-current-pwd").value = "";
      document.getElementById("sec-new-pwd").value = "";
      document.getElementById("sec-confirm-pwd").value = "";
    } else {
      resDiv.innerHTML = `<div style="color:var(--danger); font-size:12px;">✕ ${escapeHtml(data.detail || "Password change failed")}</div>`;
    }
  } catch (e) {
    resDiv.innerHTML = `<div style="color:var(--danger); font-size:12px;">Error changing password</div>`;
  }
}

// ---------------- Blockchain Explorer ----------------
async function loadBlockchain() {
  const feed = document.getElementById("blockchain-feed");
  const banner = document.getElementById("chain-status-banner");
  if (!feed) return;

  try {
    const [chainRes, verifyRes] = await Promise.all([
      secureFetch("/api/app/blockchain/chain"),
      secureFetch("/api/app/blockchain/verify"),
    ]);
    if (!chainRes || !verifyRes) return;

    const chainData = await chainRes.json();
    const verifyData = await verifyRes.json();

    if (banner) {
      if (verifyData.valid) {
        banner.style.color = "var(--success)";
        banner.style.borderColor = "var(--success)";
        banner.textContent = `✓ Audit Chain Verified: ${verifyData.block_count} Tamper-Evident Blocks`;
      } else {
        banner.style.color = "var(--danger)";
        banner.style.borderColor = "var(--danger)";
        banner.textContent = `✕ Integrity Warning: Chain verification failed!`;
      }
    }

    const blocks = chainData.chain || [];
    feed.innerHTML = blocks
      .map((b) => {
        const isGenesis = b.block_index === 0;
        return `
          <div class="block-chain-node ${isGenesis ? "genesis" : ""}">
            <div class="block-header-line">
              <span class="block-idx-badge">BLOCK #${escapeHtml(b.block_index)}</span>
              <span style="font-size:11px; font-weight:700; color:var(--secondary);">${escapeHtml(b.transaction_type)}</span>
            </div>
            <div class="helper-sub">Transaction Ref: <strong style="color:var(--text-main);">${escapeHtml(b.transaction_id)}</strong></div>
            ${!isGenesis ? `<div class="helper-sub">Amount: <strong style="color:var(--zesa);">${escapeHtml(b.amount)} ${escapeHtml(b.currency)}</strong></div>` : ""}
            <div class="helper-sub" style="margin-top:4px;">HASH:</div>
            <div class="block-hash-text">${escapeHtml(b.hash)}</div>
            <div class="helper-sub">PREV HASH:</div>
            <div style="font-family:monospace; font-size:10px; color:var(--text-muted); word-break:break-all;">${escapeHtml(b.previous_hash)}</div>
            <div style="display:flex; justify-content:space-between; margin-top:6px; font-size:10px; color:var(--text-muted);">
              <span>Nonce: ${escapeHtml(b.nonce)}</span>
              <span>${escapeHtml((b.timestamp || "").slice(0, 19).replace("T", " "))}</span>
            </div>
          </div>
        `;
      })
      .reverse()
      .join("");
  } catch (e) {
    if (feed) feed.innerHTML = `<div style="color:var(--danger);">Error loading audit ledger</div>`;
  }
}

async function verifyBlockchain() {
  showToast("Validating SHA-256 blocks & linkage...");
  await loadBlockchain();
}

// ---------------- Modal Helpers ----------------
function openModal(title, callback) {
  const modal = document.getElementById("security-modal");
  const titleEl = document.getElementById("modal-title");
  const inputEl = document.getElementById("modal-pin-input");
  if (titleEl) titleEl.textContent = title;
  if (inputEl) {
    inputEl.value = "";
    inputEl.focus();
  }
  modalActionCallback = callback;
  if (modal) modal.classList.add("active");
}

function closeModal() {
  const modal = document.getElementById("security-modal");
  if (modal) modal.classList.remove("active");
  modalActionCallback = null;
}

function submitModalPin() {
  const pin = (document.getElementById("modal-pin-input").value || "").trim();
  if (modalActionCallback) modalActionCallback(pin);
}

// ---------------- History ----------------
async function loadTransactions() {
  const container = document.getElementById("tx-list-container");
  if (!container) return;
  try {
    const res = await secureFetch("/api/app/transactions");
    if (!res) return;
    const txs = await res.json();
    if (txs.length === 0) {
      container.innerHTML = `<div class="empty-state">No transactions recorded yet</div>`;
      return;
    }
    container.innerHTML = txs
      .map((tx) => {
        let badgeClass = "cat-airtime";
        if (tx.category === "ZESA") badgeClass = "cat-zesa";
        if (tx.category === "BUNDLE") badgeClass = "cat-bundle";
        if (tx.category === "VOUCHER") badgeClass = "cat-voucher";

        let statusClass = "tx-status-success";
        if (tx.status === "FAILED") statusClass = "tx-status-failed";
        if (tx.status === "OFFLINE_QUEUED") statusClass = "tx-status-offline";

        return `
          <div class="tx-item">
            <div>
              <div>
                <span class="tx-cat-badge ${badgeClass}">${escapeHtml(tx.category)}</span>
                <strong>${escapeHtml(tx.target_identifier)}</strong>
              </div>
              <div class="helper-sub" style="margin-top:2px;">
                ${escapeHtml((tx.created_at || "").slice(0, 16).replace("T", " "))} • Ref: ${escapeHtml(tx.external_reference || tx.id.slice(0, 8))}
              </div>
            </div>
            <div style="text-align:right;">
              <div style="font-weight:700; font-size:14px;">${escapeHtml(tx.currency)} ${Number(tx.amount).toFixed(2)}</div>
              <div class="${statusClass}">${escapeHtml(tx.status)}</div>
            </div>
          </div>
        `;
      })
      .join("");
  } catch (e) {
    container.innerHTML = `<div style="color:var(--danger);">Error loading history</div>`;
  }
}

// ---------------- Token Wallet ----------------
async function loadTokenWallet() {
  const container = document.getElementById("wallet-list-container");
  if (!container) return;
  try {
    const res = await secureFetch("/api/app/wallet/tokens");
    if (!res) return;
    const items = await res.json();
    if (items.length === 0) {
      container.innerHTML = `<div class="empty-state">No saved tokens in wallet yet</div>`;
      return;
    }
    container.innerHTML = items
      .map(
        (item) => `
      <div class="card-section" style="border-left: 4px solid var(--zesa); margin-bottom:10px;">
        <div style="display:flex; justify-content:space-between; margin-bottom:6px;">
          <strong style="color:var(--zesa); font-size:13px;">${escapeHtml(item.category)} • ${escapeHtml(item.target)}</strong>
          <span style="font-size:12px; font-weight:700;">${escapeHtml(item.amount)}</span>
        </div>
        <div style="font-family:monospace; font-size:15px; font-weight:900; color:var(--token-color); background:var(--token-bg); padding:8px; border-radius:6px; margin-bottom:8px; word-break:break-all;">
          ${escapeHtml(item.token_or_pin)}
        </div>
        <div style="display:flex; gap:8px;">
          <button class="btn-secondary" style="font-size:11px; padding:6px 10px;" onclick="copyTokenToClipboard('${escapeHtml(item.token_or_pin)}')">📋 Copy</button>
          <button class="btn-secondary" style="font-size:11px; padding:6px 10px;" onclick="shareTokenWhatsApp('${escapeHtml(item.token_or_pin)}', '${escapeHtml(item.target)}', '${escapeHtml(item.amount)}')">💬 WhatsApp</button>
        </div>
      </div>
    `
      )
      .join("");
  } catch (e) {
    container.innerHTML = `<div style="color:var(--danger);">Failed to load tokens</div>`;
  }
}

// ---------------- Wallpapers ----------------
async function loadWallpapers() {
  const grid = document.getElementById("wallpapers-grid");
  if (!grid) return;
  try {
    const res = await secureFetch("/api/app/wallpapers");
    if (!res) return;
    const wallpapers = await res.json();
    grid.innerHTML = wallpapers
      .map(
        (wp) => `
      <div class="wallpaper-card" onclick="previewAndApplyWallpaper('${escapeHtml(wp.id)}')">
        <div class="wallpaper-thumb">
          <img src="data:image/svg+xml;utf8,${encodeURIComponent(wp.svg_data)}" alt="${escapeHtml(wp.title)}" style="width:100%; height:100%; object-fit:cover;" />
        </div>
        <div class="wallpaper-meta">
          <div class="wallpaper-title">${escapeHtml(wp.title)}</div>
          <div class="wallpaper-cat">${escapeHtml(wp.category)}</div>
          <button class="btn-secondary" style="width:100%; font-size:11px; padding:6px;" onclick="event.stopPropagation(); previewAndApplyWallpaper('${escapeHtml(wp.id)}')">Apply Theme</button>
        </div>
      </div>
    `
      )
      .join("");
  } catch (e) {
    grid.innerHTML = `<div style="color:var(--danger);">Failed to load wallpapers</div>`;
  }
}

async function previewAndApplyWallpaper(wpId) {
  try {
    const res = await secureFetch(`/api/app/wallpapers/${encodeURIComponent(wpId)}/theme`, { method: "POST" });
    if (!res) return;
    const data = await res.json();
    if (data.success) {
      const container = document.querySelector(".device-container");
      container.style.backgroundImage = `url("${data.data_uri}")`;
      container.style.backgroundSize = "cover";
      container.style.backgroundPosition = "center";
      showToast(`Wallpaper applied: ${data.title}!`);
    }
  } catch (e) {
    showToast("Failed to apply wallpaper");
  }
}

async function loadSavedMeters() {
  const container = document.getElementById("saved-meters-chips");
  if (!container) return;
  try {
    const res = await secureFetch("/api/app/zesa/saved-meters");
    if (!res) return;
    const meters = await res.json();
    if (meters.length === 0) {
      container.innerHTML = `<span class="helper-sub">No saved meters yet</span>`;
      return;
    }
    container.innerHTML = meters
      .map(
        (m) => `
      <button class="btn-secondary" style="font-size:11px; padding:4px 8px;" onclick="selectSavedMeter('${escapeHtml(m.meter_number)}')">
        ★ ${escapeHtml(m.nickname)} (${escapeHtml(m.meter_number.slice(-4))})
      </button>
    `
      )
      .join(" ");
  } catch (e) {}
}

function selectSavedMeter(meter) {
  const input = document.getElementById("zesa-meter-input");
  if (input) {
    input.value = meter;
    verifyZesaMeter();
  }
}

function copyTokenToClipboard(token) {
  navigator.clipboard
    .writeText(token)
    .then(() => showToast("Token copied to clipboard!"))
    .catch(() => showToast("Token: " + token));
}

function shareTokenWhatsApp(token, target, amount) {
  const text = encodeURIComponent(`*HOT Recharge Receipt*\nTarget: ${target}\nAmount: ${amount}\nToken/PIN: ${token}\n_Powered by HOT Recharge_`);
  window.open(`https://wa.me/?text=${text}`, "_blank", "noopener,noreferrer");
}

// ---------------- Glass Shatter Visual Effect ----------------
const SHARD_PRESETS = [
  { tx: "-120px", ty: "-130px", rot: "-95deg", w: "68px", h: "56px", clip: "polygon(0 0, 100% 18%, 62% 100%)" },
  { tx: "110px", ty: "-120px", rot: "85deg", w: "62px", h: "64px", clip: "polygon(15% 0, 100% 10%, 82% 100%, 0 70%)" },
  { tx: "-145px", ty: "25px", rot: "-140deg", w: "72px", h: "50px", clip: "polygon(0 25%, 95% 0, 75% 100%, 10% 80%)" },
  { tx: "145px", ty: "30px", rot: "125deg", w: "66px", h: "54px", clip: "polygon(10% 0, 100% 35%, 80% 100%, 0 65%)" },
  { tx: "-90px", ty: "130px", rot: "-70deg", w: "60px", h: "66px", clip: "polygon(20% 0, 100% 20%, 60% 100%, 0 85%)" },
  { tx: "95px", ty: "135px", rot: "110deg", w: "64px", h: "58px", clip: "polygon(0 15%, 88% 0, 100% 85%, 25% 100%)" },
  { tx: "0px", ty: "-150px", rot: "45deg", w: "52px", h: "62px", clip: "polygon(50% 0, 100% 60%, 30% 100%, 0 40%)" },
  { tx: "10px", ty: "155px", rot: "-55deg", w: "56px", h: "54px", clip: "polygon(12% 0, 95% 25%, 65% 100%, 0 70%)" },
];

function triggerGlassShatter() {
  if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    return;
  }
  const overlay = document.getElementById("glass-shatter-overlay");
  if (!overlay) return;
  overlay.innerHTML = `<div class="glass-crack-flash"></div>`;
  SHARD_PRESETS.forEach((s) => {
    const el = document.createElement("div");
    el.className = "glass-shard";
    el.style.setProperty("--tx", s.tx);
    el.style.setProperty("--ty", s.ty);
    el.style.setProperty("--rot", s.rot);
    el.style.setProperty("--shard-w", s.w);
    el.style.setProperty("--shard-h", s.h);
    el.style.setProperty("--shard-clip", s.clip);
    overlay.appendChild(el);
  });
  overlay.classList.add("active");
  setTimeout(() => {
    overlay.classList.remove("active");
    overlay.innerHTML = "";
  }, 900);
}

// ---------------- Bill & Merchant Payments ----------------
async function loadBillers() {
  const sel = document.getElementById("payment-biller-select");
  if (!sel) return;
  try {
    const res = await secureFetch("/api/app/payments/billers");
    if (!res || !res.ok) return;
    const billers = await res.json();
    sel.innerHTML = billers
      .map((b) => `<option value="${escapeHtml(b.id)}" data-sample="${escapeHtml(b.sample_account)}">${escapeHtml(b.name)} (${escapeHtml(b.category)})</option>`)
      .join("");
    sel.addEventListener("change", () => {
      const opt = sel.options[sel.selectedIndex];
      const acctInput = document.getElementById("payment-account-input");
      if (opt && acctInput && opt.dataset.sample) {
        acctInput.placeholder = `e.g. ${opt.dataset.sample}`;
      }
    });
  } catch (e) {}
}

async function submitBillPayment() {
  const sel = document.getElementById("payment-biller-select");
  const acctInput = document.getElementById("payment-account-input");
  const amtInput = document.getElementById("payment-amount-input");
  const resultEl = document.getElementById("payment-result");
  const btn = document.getElementById("btn-submit-payment");
  if (!sel || !acctInput || !amtInput || !resultEl) return;

  const biller_id = sel.value;
  const account_reference = acctInput.value.trim();
  const amount = parseFloat(amtInput.value);
  if (!biller_id || account_reference.length < 3 || !amount || amount <= 0) {
    showToast("Enter valid biller, account reference, and positive amount");
    return;
  }

  if (btn) btn.disabled = true;
  try {
    const idem = window.crypto && window.crypto.randomUUID ? window.crypto.randomUUID() : undefined;
    const res = await secureFetch("/api/app/payments/pay", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        biller_id,
        account_reference,
        amount,
        currency: currentCurrency,
        idempotency_key: idem,
      }),
    });
    const data = res ? await res.json() : {};
    if (data.success) {
      resultEl.innerHTML = `
        <div class="result-card success" style="margin-top:10px;">
          <div style="font-weight:700; color:var(--success);">${data.offline_queued ? "🔒 Offline Encrypted &amp; Queued" : "✓ Payment Successful"}</div>
          <div style="font-size:12px; margin-top:4px;">${escapeHtml(data.message)}</div>
          ${data.receipt_code ? `<div style="font-family:monospace; font-size:13px; margin-top:6px;">Receipt: ${escapeHtml(data.receipt_code)}</div>` : ""}
        </div>`;
      triggerGlassShatter();
      fetchBalances();
      loadTransactions();
    } else {
      resultEl.innerHTML = `<div class="result-card error" style="margin-top:10px;">✕ ${escapeHtml(data.error || data.detail || "Payment failed")}</div>`;
    }
  } catch (err) {
    resultEl.innerHTML = `<div class="result-card error" style="margin-top:10px;">✕ Network error</div>`;
  } finally {
    if (btn) btn.disabled = false;
  }
}

function showToast(msg) {
  const toast = document.createElement("div");
  toast.className = "toast-box";
  toast.style.position = "fixed";
  toast.style.bottom = "80px";
  toast.style.left = "50%";
  toast.style.transform = "translateX(-50%)";
  toast.style.background = "var(--card-bg)";
  toast.style.color = "var(--text-main)";
  toast.style.padding = "10px 18px";
  toast.style.borderRadius = "20px";
  toast.style.boxShadow = "0 8px 24px rgba(0,0,0,0.35)";
  toast.style.fontSize = "13px";
  toast.style.fontWeight = "600";
  toast.style.zIndex = "9999";
  toast.style.border = "1px solid var(--primary)";
  toast.textContent = msg;
  document.body.appendChild(toast);
  setTimeout(() => toast.remove(), 3200);
}
