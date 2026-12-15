import React from 'react';
import { useAuth } from '../../context/AuthContext';
import { useTheme } from '../../context/ThemeContext';
import { useNavigate } from 'react-router-dom';
import { APP_IDENTIFIER, isStandaloneMobile } from '../../api/client';

export default function Header() {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  return (
    <header className="app-header">
      <div className="brand-badge">
        <span className="brand-logo">HOT</span>
        <span className="app-id-tag">{user?.app_identifier || APP_IDENTIFIER}</span>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
        {!isStandaloneMobile && (
          <a
            href="/"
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
          title={theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
        >
          {theme === 'dark' ? '☀️' : '🌙'}
        </button>
        <div
          style={{
            fontSize: '11px',
            fontWeight: '700',
            color: 'var(--text-main)',
            background: 'var(--surface-input)',
            padding: '4px 8px',
            borderRadius: '12px',
            border: '1px solid var(--card-border)',
          }}
        >
          👤 {user?.full_name?.split(' ')[0] || 'User'}
        </div>
        <button
          onClick={handleLogout}
          style={{
            cursor: 'pointer',
            background: 'rgba(255,59,48,0.14)',
            color: 'var(--danger)',
            border: '1px solid rgba(255,59,48,0.3)',
            fontSize: '11px',
            fontWeight: '700',
            padding: '4px 8px',
            borderRadius: '12px',
          }}
        >
          ↩ Out
        </button>
      </div>
    </header>
  );
}
