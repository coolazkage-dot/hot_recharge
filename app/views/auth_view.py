"""
Auth View — Login, Register, Logout routes for HOT Recharge.
Full-stack HTML pages + JSON API endpoints.
"""
import re
from typing import Any, Dict

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse

from app.config import config
from app.services.auth_service import (
    SESSION_MAX_AGE,
    create_session_token,
    get_current_user,
    hash_password,
    require_auth,
    verify_password,
)
from app.services.storage_service import storage_service

router = APIRouter()

# ---------------------------------------------------------------------------
# Shared HTML fragments
# ---------------------------------------------------------------------------

_STATUS_BAR = """
    <div class="status-bar">
      <span>09:41</span>
      <div class="status-bar-indicators">
        <span>4G</span><span>📶</span><span>🔋 92%</span>
      </div>
    </div>
"""

_HEADER = """
    <header class="app-header" style="justify-content:center; flex-direction:column; gap:2px; padding:10px 20px;">
      <div class="brand-badge">
        <span class="brand-logo">HOT</span>
        <span class="app-id-tag">{app_id}</span>
      </div>
    </header>
""".format(app_id=config.APP_IDENTIFIER)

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
  .auth-brand {
    text-align: center;
    margin-bottom: 24px;
  }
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
  .auth-recharge-text {
    display: block;
    font-size: 15px;
    font-weight: 700;
    color: var(--text-main);
    letter-spacing: 1px;
  }
  .auth-tagline {
    display: block;
    font-size: 11px;
    color: var(--text-muted);
    margin-top: 4px;
  }
  .auth-card {
    background: var(--card-bg);
    border: 1px solid var(--card-border);
    border-radius: 20px;
    padding: 28px 22px;
  }
  .auth-title {
    font-size: 20px;
    font-weight: 800;
    color: var(--text-main);
    margin-bottom: 4px;
  }
  .auth-subtitle {
    font-size: 12px;
    color: var(--text-muted);
    margin-bottom: 20px;
  }
  .auth-field {
    margin-bottom: 14px;
  }
  .auth-field label {
    display: block;
    font-size: 11px;
    font-weight: 600;
    color: var(--text-muted);
    text-transform: uppercase;
    letter-spacing: 0.5px;
    margin-bottom: 6px;
  }
  .pwd-wrap {
    position: relative;
    display: flex;
    align-items: center;
    width: 100%;
  }
  .pwd-toggle-btn {
    position: absolute;
    right: 12px;
    background: transparent;
    border: none;
    color: var(--text-muted);
    cursor: pointer;
    font-size: 16px;
    padding: 4px;
    outline: none;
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
  .auth-btn:active:not(:disabled) { opacity: 0.85; }
  .auth-error {
    display: none;
    background: rgba(255, 59, 48, 0.12);
    border: 1px solid var(--primary);
    border-radius: 10px;
    color: #ff6b6b;
    font-size: 12px;
    padding: 10px 14px;
    margin-bottom: 14px;
    line-height: 1.4;
  }
  .auth-link-row {
    text-align: center;
    margin-top: 18px;
    font-size: 12px;
    color: var(--text-muted);
  }
  .auth-link {
    color: var(--secondary);
    font-weight: 700;
    text-decoration: none;
  }
  .auth-link:hover { text-decoration: underline; }
</style>
"""

# ---------------------------------------------------------------------------
# Login page
# ---------------------------------------------------------------------------

LOGIN_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <title>HOT Recharge — Login</title>
  <link rel="stylesheet" href="/static/css/mobile.css">
  {auth_styles}
</head>
<body>
  <div class="device-container">
    {status_bar}
    {header}
    <main class="auth-viewport">
      <div class="auth-brand">
        <span class="auth-hot-badge">HOT</span>
        <span class="auth-recharge-text">Recharge</span>
        <span class="auth-tagline">Zimbabwe's #1 Mobile Money Platform</span>
      </div>
      <div class="auth-card">
        <div class="auth-title">Welcome Back</div>
        <div class="auth-subtitle">Sign in to your HOT Recharge account</div>
        <div class="auth-error" id="auth-error"></div>
        <div class="auth-field">
          <label>Username</label>
          <input type="text" id="f-username" class="text-input" placeholder="Enter your username" autocomplete="username">
        </div>
        <div class="auth-field">
          <label>Password</label>
          <div class="pwd-wrap">
            <input type="password" id="f-password" class="text-input" placeholder="Enter your password" autocomplete="current-password">
            <button type="button" class="pwd-toggle-btn" onclick="togglePwd('f-password', this)" title="Toggle password visibility">👁️</button>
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
        if (data.success) {{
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

    // Allow Enter key
    document.addEventListener('keydown', (e) => {{
      if (e.key === 'Enter') doLogin();
    }});
  </script>
</body>
</html>
""".format(auth_styles=_AUTH_STYLES, status_bar=_STATUS_BAR, header=_HEADER)

# ---------------------------------------------------------------------------
# Register page
# ---------------------------------------------------------------------------

REGISTER_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <title>HOT Recharge — Create Account</title>
  <link rel="stylesheet" href="/static/css/mobile.css">
  {auth_styles}
</head>
<body>
  <div class="device-container">
    {status_bar}
    {header}
    <main class="auth-viewport">
      <div class="auth-brand">
        <span class="auth-hot-badge">HOT</span>
        <span class="auth-recharge-text">Recharge</span>
        <span class="auth-tagline">Zimbabwe's #1 Mobile Money Platform</span>
      </div>
      <div class="auth-card">
        <div class="auth-title">Create Account</div>
        <div class="auth-subtitle">Join HOT Recharge today — it's free</div>
        <div class="auth-error" id="auth-error"></div>
        <div class="auth-field">
          <label>Full Name</label>
          <input type="text" id="f-fullname" class="text-input" placeholder="e.g. Tendai Moyo" autocomplete="name">
        </div>
        <div class="auth-field">
          <label>Username</label>
          <input type="text" id="f-username" class="text-input" placeholder="Choose a username" autocomplete="username">
        </div>
        <div class="auth-field">
          <label>Email Address</label>
          <input type="email" id="f-email" class="text-input" placeholder="your@email.com" autocomplete="email">
        </div>
        <div class="auth-field">
          <label>Password</label>
          <div class="pwd-wrap">
            <input type="password" id="f-password" class="text-input" placeholder="Choose a strong password" autocomplete="new-password">
            <button type="button" class="pwd-toggle-btn" onclick="togglePwd('f-password', this)" title="Toggle password visibility">👁️</button>
          </div>
        </div>
        <div class="auth-field">
          <label>Confirm Password</label>
          <div class="pwd-wrap">
            <input type="password" id="f-confirm" class="text-input" placeholder="Repeat your password" autocomplete="new-password">
            <button type="button" class="pwd-toggle-btn" onclick="togglePwd('f-confirm', this)" title="Toggle password visibility">👁️</button>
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
      if (password.length < 6) {{
        showError('Password must be at least 6 characters.');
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
        if (data.success) {{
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
""".format(auth_styles=_AUTH_STYLES, status_bar=_STATUS_BAR, header=_HEADER)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    # If already logged in, redirect to main app
    if get_current_user(request):
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url="/", status_code=302)
    return HTMLResponse(content=LOGIN_HTML)


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    if get_current_user(request):
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url="/", status_code=302)
    return HTMLResponse(content=REGISTER_HTML)


@router.post("/api/auth/login")
def api_login(payload: Dict[str, Any], request: Request):
    username = (payload.get("username") or "").strip()
    password = payload.get("password") or ""

    if not username or not password:
        return JSONResponse({"detail": "Username and password are required."}, status_code=400)

    user = storage_service.get_user_by_username(username)
    if user is None or not verify_password(password, user["password_hash"]):
        return JSONResponse({"detail": "Invalid username or password."}, status_code=401)

    token = create_session_token(user["id"])
    response = JSONResponse({"success": True, "redirect": "/"})
    response.set_cookie(
        key="hot_session",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=SESSION_MAX_AGE,
    )
    return response


@router.post("/api/auth/register")
def api_register(payload: Dict[str, Any], request: Request):
    full_name = (payload.get("full_name") or "").strip()
    username = (payload.get("username") or "").strip()
    email = (payload.get("email") or "").strip()
    password = payload.get("password") or ""
    confirm_password = payload.get("confirm_password") or ""

    # Server-side validation
    if not all([full_name, username, email, password, confirm_password]):
        return JSONResponse({"detail": "All fields are required."}, status_code=400)

    if len(username) < 3:
        return JSONResponse({"detail": "Username must be at least 3 characters."}, status_code=400)

    if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", email):
        return JSONResponse({"detail": "Invalid email address."}, status_code=400)

    if len(password) < 6:
        return JSONResponse({"detail": "Password must be at least 6 characters."}, status_code=400)

    if password != confirm_password:
        return JSONResponse({"detail": "Passwords do not match."}, status_code=400)

    if storage_service.username_exists(username):
        return JSONResponse({"detail": "Username is already taken."}, status_code=409)

    if storage_service.email_exists(email):
        return JSONResponse({"detail": "An account with this email already exists."}, status_code=409)

    hashed = hash_password(password)
    user_id = storage_service.create_user(full_name, username, email, hashed)

    token = create_session_token(user_id)
    response = JSONResponse({"success": True, "redirect": "/"})
    response.set_cookie(
        key="hot_session",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=SESSION_MAX_AGE,
    )
    return response


@router.post("/api/auth/logout")
def api_logout():
    response = JSONResponse({"success": True})
    response.delete_cookie("hot_session")
    return response


@router.get("/api/auth/me")
def api_me(request: Request):
    user = require_auth(request)
    return {
        "id": user["id"],
        "full_name": user["full_name"],
        "username": user["username"],
        "email": user["email"],
        "created_at": user["created_at"],
    }


@router.post("/api/auth/change-password")
def change_password(payload: Dict[str, Any], request: Request):
    user = require_auth(request)
    current_pwd = payload.get("current_password") or ""
    new_pwd = payload.get("new_password") or ""
    confirm_pwd = payload.get("confirm_password") or ""

    if not current_pwd or not new_pwd:
        return JSONResponse({"detail": "Current password and new password are required."}, status_code=400)
    if new_pwd != confirm_pwd:
        return JSONResponse({"detail": "New passwords do not match."}, status_code=400)
    if len(new_pwd) < 6:
        return JSONResponse({"detail": "New password must be at least 6 characters."}, status_code=400)

    # Verify existing password
    db_user = storage_service.get_user_by_id(user["id"])
    if not db_user or not verify_password(current_pwd, db_user["password_hash"]):
        return JSONResponse({"detail": "Incorrect current password."}, status_code=400)

    # Update password
    new_hash = hash_password(new_pwd)
    storage_service.update_user_password(user["id"], new_hash)
    return {"success": True, "message": "Password changed successfully."}


@router.post("/api/auth/request-reset")
def request_password_reset(payload: Dict[str, Any]):
    email = (payload.get("email") or "").strip()
    # Always return success to prevent email enumeration attacks
    return {
        "success": True,
        "message": f"If an account is associated with {email}, instructions to reset your password have been sent."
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
        "created_at": user["created_at"],
        "usd_balance": wallet["usd_balance"],
        "zwg_balance": wallet["zwg_balance"],
        "has_pin": has_pin
    }
