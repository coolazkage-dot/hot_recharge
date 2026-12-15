import React, { useState, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { login, getAppMeta } from '../api/auth';
import { APP_IDENTIFIER, getApiBaseUrl, isStandaloneMobile, setCustomApiBaseUrl } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';

export default function Login() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [appIdentifier, setAppIdentifier] = useState(APP_IDENTIFIER);
  const [serverUrl, setServerUrl] = useState(() => getApiBaseUrl());
  const [showServerConfig, setShowServerConfig] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const { checkAuth } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();

  useEffect(() => {
    getAppMeta()
      .then((m) => {
        if (m?.app_identifier) setAppIdentifier(m.app_identifier);
      })
      .catch(() => {});
  }, []);

  const handleSaveServerUrl = () => {
    try {
      const saved = setCustomApiBaseUrl(serverUrl);
      setServerUrl(saved);
      setError('');
      setShowServerConfig(false);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    if (!username.trim() || !password) {
      setError('Please enter both username and password.');
      return;
    }

    setLoading(true);
    try {
      const res = await login(username.trim(), password);
      if (res.success) {
        await checkAuth();
        navigate('/');
      } else {
        setError(res.detail || 'Invalid username or password.');
      }
    } catch (err) {
      setError(err.message || 'Login failed. Please check your credentials.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="device-container">
      <div className="status-bar">
        <span>09:41</span>
        <div className="status-bar-indicators">
          <span>4G</span><span>📶</span><span>🔋 92%</span>
        </div>
      </div>

      <header className="app-header" style={{ padding: '10px 18px' }}>
        <div className="brand-badge">
          <span className="brand-logo">HOT</span>
          <span className="app-id-tag">{appIdentifier}</span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          {!isStandaloneMobile && (
            <a
              href="/login"
              className="theme-toggle-btn"
              style={{ textDecoration: 'none', fontSize: '10px', width: 'auto', padding: '0 8px' }}
              title="Switch to Classic Mobile Shell"
            >
              Classic
            </a>
          )}
          <button
            type="button"
            className="theme-toggle-btn"
            onClick={toggleTheme}
            aria-label="Toggle color theme"
            aria-pressed={theme === 'light'}
          >
            {theme === 'dark' ? '☀️' : '🌙'}
          </button>
        </div>
      </header>

      <main className="auth-viewport">
        <div className="auth-brand">
          <span className="auth-hot-badge">HOT</span>
          <div style={{ fontSize: '15px', fontWeight: '700', color: 'var(--text-main)' }}>Recharge</div>
          <div style={{ fontSize: '11px', color: 'var(--text-muted)', marginTop: '4px' }}>
            Zimbabwe's Fintech &amp; Utility Recharge Suite
          </div>
        </div>

        <div className="auth-card">
          <div className="auth-title">Welcome Back</div>
          <div className="auth-subtitle">Sign in to your HOT Recharge account</div>

          {error && <div className="auth-error" role="alert">{error}</div>}

          <form onSubmit={handleSubmit}>
            <div className="input-group">
              <label className="input-label">Username</label>
              <input
                type="text"
                className="text-input"
                placeholder="Enter your username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                autoComplete="username"
              />
            </div>

            <div className="input-group">
              <label className="input-label">Password</label>
              <div className="pwd-wrapper">
                <input
                  type={showPassword ? 'text' : 'password'}
                  className="text-input"
                  placeholder="Enter your password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="current-password"
                />
                <button
                  type="button"
                  className="pwd-toggle"
                  onClick={() => setShowPassword(!showPassword)}
                  aria-label="Toggle password visibility"
                >
                  {showPassword ? '🔒' : '👁️'}
                </button>
              </div>
            </div>

            <button type="submit" className="btn-primary" disabled={loading} style={{ marginTop: '14px' }}>
              {loading ? 'Signing in...' : '🔑 Sign In'}
            </button>
          </form>

          <div className="auth-link-row">
            New user? <Link to="/register" className="auth-link">Create account →</Link>
          </div>
          {isStandaloneMobile && (
            <div style={{ marginTop: '12px', textAlign: 'center' }}>
              <button
                type="button"
                className="btn-secondary"
                style={{ fontSize: '11px', padding: '4px 10px' }}
                onClick={() => setShowServerConfig((v) => !v)}
              >
                ⚙️ {serverUrl ? 'Backend Server Configured' : 'Configure Backend Server URL'}
              </button>
              {showServerConfig && (
                <div style={{ marginTop: '8px', display: 'flex', gap: '6px' }}>
                  <input
                    type="url"
                    className="text-input"
                    placeholder="https://your-app.onrender.com"
                    value={serverUrl}
                    onChange={(e) => setServerUrl(e.target.value)}
                  />
                  <button type="button" className="btn-secondary" onClick={handleSaveServerUrl}>
                    Save
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
