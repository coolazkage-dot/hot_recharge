import React from 'react';
import { useAuth } from '../../context/AuthContext';
import { useNavigate } from 'react-router-dom';

export default function Header() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  return (
    <header className="app-header">
      <div className="brand-badge">
        <span className="brand-logo">HOT</span>
        <span className="app-id-tag">HOT-123456789-1.0</span>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
        <div style={{
          fontSize: '11px',
          fontWeight: '700',
          color: '#FFF',
          background: 'rgba(255,255,255,0.08)',
          padding: '4px 10px',
          borderRadius: '12px',
          border: '1px solid #2C2C38'
        }}>
          👤 {user?.full_name?.split(' ')[0] || 'User'}
        </div>
        <button
          onClick={handleLogout}
          style={{
            cursor: 'pointer',
            background: 'rgba(255,59,48,0.15)',
            color: '#FF3B30',
            border: '1px solid rgba(255,59,48,0.3)',
            fontSize: '11px',
            fontWeight: '700',
            padding: '4px 8px',
            borderRadius: '12px'
          }}
        >
          ↩ Out
        </button>
      </div>
    </header>
  );
}
