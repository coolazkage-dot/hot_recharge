"""
Auth View — Login, Register, Logout, Password Management routes for HOT Recharge.
Hardened with rate limiting, server-side session revocation, strong validation,
and Light/Dark theme support without FOUC.
"""

import re
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field

from app.config import config
from app.services.auth_service import (
    SESSION_MAX_AGE,
    create_session_token,
    get_current_user,
    hash_password,
    require_auth,
    revoke_request_session,
    verify_password,
)
from app.services.rate_limiter import get_client_ip, rate_limiter
from app.services.storage_service import storage_service

router = APIRouter()

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{3,32}$")
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class LoginPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class RegisterPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str = Field(..., min_length=2, max_length=100)
    username: str = Field(..., min_length=3, max_length=32)
    email: str = Field(..., min_length=5, max_length=120)
    phone_number: Optional[str] = Field(default=None, max_length=20)
    password: str = Field(..., min_length=6, max_length=128)
    confirm_password: str = Field(..., min_length=6, max_length=128)


class PhoneUpdatePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    phone_number: str = Field(..., min_length=9, max_length=20)


class ChangePasswordPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class PasswordResetRequestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(..., min_length=5, max_length=120)


def _set_session_cookie(response: JSONResponse, token: str) -> None:
    response.set_cookie(
        key="hot_session",
        value=token,
        httponly=True,
        samesite="lax",
        secure=config.SECURE_COOKIES,
        max_age=SESSION_MAX_AGE,
        path="/",
    )


def _validate_password_strength(pwd: str) -> Optional[str]:
    if len(pwd) < 8:
        return "Password must be at least 8 characters."
    if not re.search(r"[A-Za-z]", pwd) or not re.search(r"\d", pwd):
        return "Password must include at least one letter and one number."
    return None


_THEME_HEAD_SCRIPT = """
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
"""

_AUTH_STYLES = """
<style>
  .auth-viewport {
    flex: 1;
    display: flex;
    flex-direction: column;
    justify-content: center;
    align-items: stretch;
    overflow-y: auto;
    padding: 16px 20px 24px;
  }
  .auth-brand { text-align: center; margin-bottom: 20px; }
  .auth-hot-badge {
    display: inline-block;
    background: var(--primary);
    color: #fff;
    font-size: 32px;
    font-weight: 900;
    letter-spacing: 2px;
    padding: 6px 18px;
    border-radius: 10px;
    margin-bottom: 6px;
  }
  .auth-recharge-text { display: block; font-size: 15px; font-weight: 700; color: var(--text-main); letter-spacing: 1px; }
  .auth-tagline { display: block; font-size: 11px; color: var(--text-muted); margin-top: 4px; }
  .auth-card {
    background: var(--card-bg);
    border: 1px solid var(--card-border);
    border-radius: 20px;
    padding: 24px 20px;
    box-shadow: var(--card-shadow);
  }
  .auth-title { font-size: 20px; font-weight: 800; color: var(--text-main); margin-bottom: 4px; }
  .auth-subtitle { font-size: 12px; color: var(--text-muted); margin-bottom: 18px; }
  .auth-field { margin-bottom: 14px; }
  .auth-field label {
    display: block;
    font-size: 11px;
    font-weight: 600;
    color: var(--text-muted);
    text-transform: uppercase;
    letter-spacing: 0.5px;
    margin-bottom: 6px;
  }
  .pwd-wrap { position: relative; display: flex; align-items: center; width: 100%; }
  .pwd-toggle-btn {
    position: absolute;
    right: 12px;
    background: transparent;
    border: none;
    color: var(--text-muted);
    cursor: pointer;
    font-size: 16px;
    padding: 4px;
  }
  .auth-btn {
    width: 100%;
    padding: 14px;
    background: linear-gradient(135deg, var(--primary) 0%, #c0392b 100%);
    color: #fff;
    border: none;
    border-radius: 12px;
    font-size: 15px;
    font-weight: 700;
    cursor: pointer;
    margin-top: 6px;
    letter-spacing: 0.5px;
    transition: opacity 0.2s;
  }
  .auth-btn:disabled { opacity: 0.6; cursor: not-allowed; }
  .auth-error {
    display: none;
    background: rgba(255, 59, 48, 0.12);
    border: 1px solid var(--primary);
    border-radius: 10px;
    color: var(--danger);
    font-size: 12px;
    padding: 10px 14px;
    margin-bottom: 14px;
    line-height: 1.4;
  }
  .auth-link-row { text-align: center; margin-top: 16px; font-size: 12px; color: var(--text-muted); }
  .auth-link { color: var(--secondary); font-weight: 700; text-decoration: none; }
  .auth-link:hover { text-decoration: underline; }
</style>
"""

_HEADER = """
    <header class="app-header" style="padding:10px 18px;">
      <div class="brand-badge">
        <span class="brand-logo">HOT</span>
        <span class="app-id-tag">{app_id}</span>
      </div>
      <div style="display:flex; align-items:center; gap:8px;">
        <a href="/app/login" class="theme-toggle-btn" style="text-decoration:none; font-size:11px; width:auto; padding:0 10px;" title="Switch to React App">SPA</a>
        <button type="button" id="theme-toggle-btn" class="theme-toggle-btn" aria-label="Toggle color theme" title="Switch Light/Dark theme">🌙</button>
      </div>
    </header>
""".format(app_id=config.APP_IDENTIFIER)

_THEME_TOGGLE_JS = """
    function syncThemeIcon() {
      var btn = document.getElementById('theme-toggle-btn');
      if (!btn) return;
      var cur = document.documentElement.getAttribute('data-theme') || 'dark';
      btn.textContent = cur === 'dark' ? '☀️' : '🌙';
      btn.setAttribute('aria-pressed', cur === 'light' ? 'true' : 'false');
      btn.title = cur === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode';
    }
    (function() {
      syncThemeIcon();
      var btn = document.getElementById('theme-toggle-btn');
      if (btn) {
        btn.addEventListener('click', function() {
          var cur = document.documentElement.getAttribute('data-theme') || 'dark';
          var next = cur === 'dark' ? 'light' : 'dark';
          document.documentElement.setAttribute('data-theme', next);
          document.documentElement.style.colorScheme = next;
          try { localStorage.setItem('hot_theme', next); } catch (e) {}
          syncThemeIcon();
        });
      }
    })();
"""

LOGIN_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>HOT Recharge — Login</title>
  {theme_head}
  <link rel="stylesheet" href="/static/css/mobile.css">
  {auth_styles}
</head>
<body>
  <div class="device-container">
    <div class="status-bar">
      <span>09:41</span>
      <div class="status-bar-indicators">
        <span>4G</span><span>📶</span><span>🔋 92%</span>
      </div>
    </div>
    {header}
    <main class="auth-viewport">
      <div class="auth-brand">
        <span class="auth-hot-badge">HOT</span>
        <span class="auth-recharge-text">Recharge</span>
        <span class="auth-tagline">Zimbabwe's Fintech &amp; Utility Recharge Suite</span>
      </div>
      <div class="auth-card">
        <div class="auth-title">Welcome Back</div>
        <div class="auth-subtitle">Sign in to your HOT Recharge account</div>
        <div class="auth-error" id="auth-error" role="alert"></div>
        <div class="auth-field">
          <label for="f-username">Username</label>
          <input type="text" id="f-username" class="text-input" placeholder="Enter your username" autocomplete="username">
        </div>
        <div class="auth-field">
          <label for="f-password">Password</label>
          <div class="pwd-wrap">
            <input type="password" id="f-password" class="text-input" placeholder="Enter your password" autocomplete="current-password">
            <button type="button" class="pwd-toggle-btn" onclick="togglePwd('f-password', this)" aria-label="Toggle password visibility">👁️</button>
          </div>
        </div>
        <button class="auth-btn" id="login-btn" onclick="doLogin()">🔑 Sign In</button>
        <div class="auth-link-row">
          New user? <a class="auth-link" href="/register">Create account →</a>
        </div>
      </div>
    </main>
  </div>

  <script>
    {theme_toggle_js}
    function togglePwd(id, btn) {{
      const el = document.getElementById(id);
      if (!el) return;
      if (el.type === 'password') {{
        el.type = 'text';
        btn.textContent = '🔒';
      }} else {{
        el.type = 'password';
        btn.textContent = '👁️';
      }}
    }}

    async function doLogin() {{
      const username = document.getElementById('f-username').value.trim();
      const password = document.getElementById('f-password').value;
      const errorDiv = document.getElementById('auth-error');
      const btn = document.getElementById('login-btn');

      errorDiv.style.display = 'none';

      if (!username || !password) {{
        showError('Please fill in all fields.');
        return;
      }}

      btn.disabled = true;
      btn.textContent = 'Signing in...';

      try {{
        const res = await fetch('/api/auth/login', {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify({{ username, password }})
        }});
        const data = await res.json();
        if (res.ok && data.success) {{
          window.location.href = data.redirect || '/';
        }} else {{
          showError(data.detail || 'Login failed. Please try again.');
        }}
      }} catch (e) {{
        showError('Network error. Please try again.');
      }} finally {{
        btn.disabled = false;
        btn.textContent = '🔑 Sign In';
      }}
    }}

    function showError(msg) {{
      const div = document.getElementById('auth-error');
      div.textContent = msg;
      div.style.display = 'block';
    }}

    document.addEventListener('keydown', (e) => {{
      if (e.key === 'Enter') doLogin();
    }});
  </script>
</body>
</html>
""".format(
    theme_head=_THEME_HEAD_SCRIPT,
    auth_styles=_AUTH_STYLES,
    header=_HEADER,
    theme_toggle_js=_THEME_TOGGLE_JS,
)

REGISTER_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>HOT Recharge — Create Account</title>
  {theme_head}
  <link rel="stylesheet" href="/static/css/mobile.css">
  {auth_styles}
</head>
<body>
  <div class="device-container">
    <div class="status-bar">
      <span>09:41</span>
      <div class="status-bar-indicators">
        <span>4G</span><span>📶</span><span>🔋 92%</span>
      </div>
    </div>
    {header}
    <main class="auth-viewport">
      <div class="auth-brand">
        <span class="auth-hot-badge">HOT</span>
        <span class="auth-recharge-text">Recharge</span>
        <span class="auth-tagline">Zimbabwe's Fintech &amp; Utility Recharge Suite</span>
      </div>
      <div class="auth-card">
        <div class="auth-title">Create Account</div>
        <div class="auth-subtitle">Join HOT Recharge today — demo wallet pre-loaded</div>
        <div class="auth-error" id="auth-error" role="alert"></div>
        <div class="auth-field">
          <label for="f-fullname">Full Name</label>
          <input type="text" id="f-fullname" class="text-input" placeholder="e.g. Tendai Moyo" autocomplete="name">
        </div>
        <div class="auth-field">
          <label for="f-username">Username</label>
          <input type="text" id="f-username" class="text-input" placeholder="3-32 letters, numbers, _ . -" autocomplete="username">
        </div>
        <div class="auth-field">
          <label for="f-email">Email Address</label>
          <input type="email" id="f-email" class="text-input" placeholder="your@email.com" autocomplete="email">
        </div>
        <div class="auth-field">
          <label for="f-password">Password</label>
          <div class="pwd-wrap">
            <input type="password" id="f-password" class="text-input" placeholder="Min. 8 chars with letter &amp; number" autocomplete="new-password">
            <button type="button" class="pwd-toggle-btn" onclick="togglePwd('f-password', this)" aria-label="Toggle password visibility">👁️</button>
          </div>
        </div>
        <div class="auth-field">
          <label for="f-confirm">Confirm Password</label>
          <div class="pwd-wrap">
            <input type="password" id="f-confirm" class="text-input" placeholder="Repeat your password" autocomplete="new-password">
            <button type="button" class="pwd-toggle-btn" onclick="togglePwd('f-confirm', this)" aria-label="Toggle password visibility">👁️</button>
          </div>
        </div>
        <button class="auth-btn" id="register-btn" onclick="doRegister()">🚀 Create Account</button>
        <div class="auth-link-row">
          Already have an account? <a class="auth-link" href="/login">Login →</a>
        </div>
      </div>
    </main>
  </div>

  <script>
    {theme_toggle_js}
    function togglePwd(id, btn) {{
      const el = document.getElementById(id);
      if (!el) return;
      if (el.type === 'password') {{
        el.type = 'text';
        btn.textContent = '🔒';
      }} else {{
        el.type = 'password';
        btn.textContent = '👁️';
      }}
    }}

    function isValidEmail(email) {{
      return /^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$/.test(email);
    }}

    async function doRegister() {{
      const full_name = document.getElementById('f-fullname').value.trim();
      const username = document.getElementById('f-username').value.trim();
      const email = document.getElementById('f-email').value.trim();
      const password = document.getElementById('f-password').value;
      const confirm_password = document.getElementById('f-confirm').value;
      const btn = document.getElementById('register-btn');

      hideError();

      if (!full_name || !username || !email || !password || !confirm_password) {{
        showError('Please fill in all fields.');
        return;
      }}
      if (!isValidEmail(email)) {{
        showError('Please enter a valid email address.');
        return;
      }}
      if (password !== confirm_password) {{
        showError('Passwords do not match.');
        return;
      }}
      if (password.length < 8) {{
        showError('Password must be at least 8 characters and include a letter and number.');
        return;
      }}
      if (username.length < 3) {{
        showError('Username must be at least 3 characters.');
        return;
      }}

      btn.disabled = true;
      btn.textContent = 'Creating account...';

      try {{
        const res = await fetch('/api/auth/register', {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify({{ full_name, username, email, password, confirm_password }})
        }});
        const data = await res.json();
        if (res.ok && data.success) {{
          window.location.href = data.redirect || '/';
        }} else {{
          showError(data.detail || 'Registration failed. Please try again.');
        }}
      }} catch (e) {{
        showError('Network error. Please try again.');
      }} finally {{
        btn.disabled = false;
        btn.textContent = '🚀 Create Account';
      }}
    }}

    function showError(msg) {{
      const div = document.getElementById('auth-error');
      div.textContent = msg;
      div.style.display = 'block';
    }}

    function hideError() {{
      const div = document.getElementById('auth-error');
      div.style.display = 'none';
    }}
  </script>
</body>
</html>
""".format(
    theme_head=_THEME_HEAD_SCRIPT,
    auth_styles=_AUTH_STYLES,
    header=_HEADER,
    theme_toggle_js=_THEME_TOGGLE_JS,
)


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    if get_current_user(request):
        return RedirectResponse(url="/", status_code=302)
    return HTMLResponse(content=LOGIN_HTML)


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    if get_current_user(request):
        return RedirectResponse(url="/", status_code=302)
    return HTMLResponse(content=REGISTER_HTML)


@router.post("/api/auth/login")
def api_login(payload: LoginPayload, request: Request):
    ip = get_client_ip(request)
    username = payload.username.strip()
    password = payload.password

    allowed, retry_after = rate_limiter.check_and_record(f"login:{ip}:{username.lower()}", 10, 60)
    if not allowed:
        storage_service.log_audit("LOGIN_RATE_LIMITED", severity="WARNING", details={"username": username}, ip_address=ip)
        return JSONResponse(
            {"detail": f"Too many login attempts. Please wait {retry_after}s."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    user = storage_service.get_user_by_username(username)
    if user is None or not user.get("is_active", 1) or not verify_password(password, user["password_hash"]):
        storage_service.log_audit("LOGIN_FAILED", severity="WARNING", details={"username": username}, ip_address=ip)
        return JSONResponse({"detail": "Invalid username or password."}, status_code=401)

    # Session fixation protection: revoke any existing session before issuing a fresh one
    revoke_request_session(request)
    ua = request.headers.get("user-agent", "")
    token = create_session_token(user["id"], user_agent=ua)
    storage_service.log_audit("LOGIN_SUCCESS", severity="INFO", user_id=user["id"], ip_address=ip)

    response = JSONResponse({"success": True, "redirect": "/", "token": token})
    _set_session_cookie(response, token)
    return response


@router.post("/api/auth/register")
def api_register(payload: RegisterPayload, request: Request):
    ip = get_client_ip(request)
    allowed, retry_after = rate_limiter.check_and_record(f"register:{ip}", 10, 60)
    if not allowed:
        return JSONResponse(
            {"detail": f"Too many registration attempts. Please wait {retry_after}s."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    full_name = payload.full_name.strip()
    username = payload.username.strip()
    email = payload.email.strip().lower()
    password = payload.password
    confirm_password = payload.confirm_password

    if not all([full_name, username, email, password, confirm_password]):
        return JSONResponse({"detail": "All fields are required."}, status_code=400)

    if not USERNAME_RE.match(username):
        return JSONResponse(
            {"detail": "Username must be 3-32 characters (letters, numbers, _, ., -)."},
            status_code=400,
        )

    if not EMAIL_RE.match(email):
        return JSONResponse({"detail": "Invalid email address."}, status_code=400)

    pwd_err = _validate_password_strength(password)
    if pwd_err:
        return JSONResponse({"detail": pwd_err}, status_code=400)

    if password != confirm_password:
        return JSONResponse({"detail": "Passwords do not match."}, status_code=400)

    if storage_service.username_exists(username):
        return JSONResponse({"detail": "Username is already taken."}, status_code=409)

    if storage_service.email_exists(email):
        return JSONResponse({"detail": "An account with this email already exists."}, status_code=409)

    phone_number = (payload.phone_number or "").strip() or None
    if phone_number:
        if not re.match(r"^(07[1378]\d{7}|\+?2637[1378]\d{7})$", phone_number):
            return JSONResponse({"detail": "Invalid Zimbabwe mobile number (use 077/078/071/073...)."}, status_code=400)
        if storage_service.phone_exists(phone_number):
            return JSONResponse({"detail": "An account with this phone number already exists."}, status_code=409)

    hashed = hash_password(password)
    user_id = storage_service.create_user(full_name, username, email, hashed, phone_number=phone_number)

    revoke_request_session(request)
    ua = request.headers.get("user-agent", "")
    token = create_session_token(user_id, user_agent=ua)
    storage_service.log_audit("USER_REGISTERED", severity="INFO", user_id=user_id, ip_address=ip)

    response = JSONResponse({"success": True, "redirect": "/", "token": token})
    _set_session_cookie(response, token)
    return response


@router.post("/api/auth/logout")
def api_logout(request: Request):
    user = get_current_user(request)
    revoke_request_session(request)
    if user:
        storage_service.log_audit("LOGOUT", severity="INFO", user_id=user["id"], ip_address=get_client_ip(request))
    response = JSONResponse({"success": True})
    response.delete_cookie("hot_session", path="/")
    return response


@router.get("/api/auth/me")
def api_me(request: Request):
    user = require_auth(request)
    return {
        "id": user["id"],
        "full_name": user["full_name"],
        "username": user["username"],
        "email": user["email"],
        "phone_number": user.get("phone_number"),
        "hot_account_id": user.get("hot_account_id") or f"HOT-{100000 + user['id']:06d}",
        "biometric_enabled": bool(user.get("biometric_enabled", 1)),
        "app_lock_enabled": bool(user.get("app_lock_enabled", 0)),
        "app_lock_timeout_seconds": int(user.get("app_lock_timeout_seconds") or 60),
        "has_pin": storage_service.get_user_pin_hash(user["id"]) is not None,
        "role": user.get("role", "USER"),
        "app_identifier": config.APP_IDENTIFIER,
        "simulated_mode": config.SIMULATED_PROVIDER_MODE,
        "created_at": user["created_at"],
    }


@router.post("/api/auth/phone")
def update_phone(payload: PhoneUpdatePayload, user: dict = Depends(require_auth)):
    raw_phone = payload.phone_number.strip()
    if not re.match(r"^(07[1378]\d{7}|\+?2637[1378]\d{7})$", raw_phone):
        return JSONResponse({"detail": "Invalid Zimbabwe mobile number (use 077/078/071/073...)."}, status_code=400)
    try:
        normalized = storage_service.update_user_phone(user["id"], raw_phone)
        return {"success": True, "phone_number": normalized}
    except ValueError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=409)


@router.post("/api/auth/change-password")
def change_password(payload: ChangePasswordPayload, request: Request, user: dict = Depends(require_auth)):
    ip = get_client_ip(request)
    allowed, retry_after = rate_limiter.check_and_record(f"chgpwd:{user['id']}", 5, 60)
    if not allowed:
        return JSONResponse(
            {"detail": f"Too many password change attempts. Wait {retry_after}s."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    current_pwd = payload.current_password
    new_pwd = payload.new_password
    confirm_pwd = payload.confirm_password

    if new_pwd != confirm_pwd:
        return JSONResponse({"detail": "New passwords do not match."}, status_code=400)

    pwd_err = _validate_password_strength(new_pwd)
    if pwd_err:
        return JSONResponse({"detail": pwd_err}, status_code=400)

    db_user = storage_service.get_user_by_id(user["id"])
    if not db_user or not verify_password(current_pwd, db_user["password_hash"]):
        storage_service.log_audit("PASSWORD_CHANGE_FAILED", severity="WARNING", user_id=user["id"], ip_address=ip)
        return JSONResponse({"detail": "Incorrect current password."}, status_code=400)

    new_hash = hash_password(new_pwd)
    storage_service.update_user_password(user["id"], new_hash)
    # Revoke all existing sessions and rotate current session cookie
    storage_service.revoke_all_user_sessions(user["id"])
    new_token = create_session_token(user["id"], user_agent=request.headers.get("user-agent", ""))
    storage_service.log_audit("PASSWORD_CHANGED", severity="INFO", user_id=user["id"], ip_address=ip)

    response = JSONResponse({"success": True, "message": "Password changed successfully.", "token": new_token})
    _set_session_cookie(response, new_token)
    return response


@router.post("/api/auth/request-reset")
def request_password_reset(payload: PasswordResetRequestPayload, request: Request):
    ip = get_client_ip(request)
    rate_limiter.check_and_record(f"reset:{ip}", 5, 60)
    # Non-enumerating generic response; email delivery requires external SMTP integration
    return {
        "success": True,
        "simulated": True,
        "message": "If an account is associated with that email address, password reset instructions would be dispatched via configured email service.",
    }


@router.get("/api/auth/profile")
def get_user_profile(request: Request):
    user = require_auth(request)
    wallet = storage_service.get_or_create_wallet(user["id"])
    has_pin = storage_service.get_user_pin_hash(user["id"]) is not None
    return {
        "id": user["id"],
        "full_name": user["full_name"],
        "username": user["username"],
        "email": user["email"],
        "phone_number": user.get("phone_number"),
        "hot_account_id": user.get("hot_account_id") or f"HOT-{100000 + user['id']:06d}",
        "role": user.get("role", "USER"),
        "biometric_enabled": bool(user.get("biometric_enabled", 1)),
        "created_at": user["created_at"],
        "usd_balance": wallet["usd_balance"],
        "zwg_balance": wallet["zwg_balance"],
        "has_pin": has_pin,
        "app_identifier": config.APP_IDENTIFIER,
        "simulated_mode": config.SIMULATED_PROVIDER_MODE,
    }
