import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { register } from '../api/auth';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';

export default function Register() {
  const [fullName, setFullName] = useState('');
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const { checkAuth } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    if (!fullName.trim() || !username.trim() || !email.trim() || !password || !confirmPassword) {
      setError('Please fill in all fields.');
      return;
    }

    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      setError('Please enter a valid email address.');
      return;
    }

    if (username.trim().length < 3) {
      setError('Username must be at least 3 characters.');
      return;
    }

    if (password.length < 8) {
      setError('Password must be at least 8 characters and include a letter and number.');
      return;
    }

    if (password !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }

    setLoading(true);
    try {
      const res = await register({
        full_name: fullName.trim(),
        username: username.trim(),
        email: email.trim(),
        password,
        confirm_password: confirmPassword,
      });

      if (res.success) {
        await checkAuth();
        navigate('/');
      } else {
        setError(res.detail || 'Registration failed.');
      }
    } catch (err) {
      setError(err.message || 'Registration failed. Please check your details.');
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
          <span className="app-id-tag">HOT-123456789-1.0</span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <a
            href="/register"
            className="theme-toggle-btn"
            style={{ textDecoration: 'none', fontSize: '10px', width: 'auto', padding: '0 8px' }}
          >
            Classic
          </a>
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
          <div className="auth-title">Create Account</div>
          <div className="auth-subtitle">Join HOT Recharge today — demo wallet pre-loaded</div>

          {error && <div className="auth-error" role="alert">{error}</div>}

          <form onSubmit={handleSubmit}>
            <div className="input-group">
              <label className="input-label">Full Name</label>
              <input
                type="text"
                className="text-input"
                placeholder="e.g. Tendai Moyo"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                autoComplete="name"
              />
            </div>

            <div className="input-group">
              <label className="input-label">Username</label>
              <input
                type="text"
                className="text-input"
                placeholder="Choose a username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                autoComplete="username"
              />
            </div>

            <div className="input-group">
              <label className="input-label">Email Address</label>
              <input
                type="email"
                className="text-input"
                placeholder="your@email.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                autoComplete="email"
              />
            </div>

            <div className="input-group">
              <label className="input-label">Password</label>
              <div className="pwd-wrapper">
                <input
                  type={showPassword ? 'text' : 'password'}
                  className="text-input"
                  placeholder="Min. 8 chars with letter & number"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="new-password"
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

            <div className="input-group">
              <label className="input-label">Confirm Password</label>
              <div className="pwd-wrapper">
                <input
                  type={showPassword ? 'text' : 'password'}
                  className="text-input"
                  placeholder="Repeat your password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  autoComplete="new-password"
                />
              </div>
            </div>

            <button type="submit" className="btn-primary" disabled={loading} style={{ marginTop: '14px' }}>
              {loading ? 'Creating account...' : '🚀 Create Account'}
            </button>
          </form>

          <div className="auth-link-row">
            Already have an account? <Link to="/login" className="auth-link">Login →</Link>
          </div>
        </div>
      </main>
    </div>
  );
}
