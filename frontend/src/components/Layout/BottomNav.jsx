import React from 'react';
import { NavLink } from 'react-router-dom';

const NAV_ITEMS = [
  { path: '/', icon: '📱', label: 'Recharge' },
  { path: '/send', icon: '📤', label: 'Send' },
  { path: '/receive', icon: '📥', label: 'Receive' },
  { path: '/zesa', icon: '⚡', label: 'ZESA' },
  { path: '/payments', icon: '💸', label: 'Pay' },
  { path: '/wallet', icon: '💼', label: 'Wallet' },
  { path: '/cards', icon: '💳', label: 'Cards' },
  { path: '/security', icon: '🔐', label: 'Security' },
  { path: '/chain', icon: '⛓️', label: 'Chain' },
  { path: '/history', icon: '📋', label: 'History' },
  { path: '/wallpapers', icon: '🎨', label: 'Themes' },
];

export default function BottomNav() {
  return (
    <nav className="bottom-nav" aria-label="Main navigation">
      {NAV_ITEMS.map((item) => (
        <NavLink
          key={item.path}
          to={item.path}
          className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}
          end={item.path === '/'}
        >
          <span className="nav-icon">{item.icon}</span>
          <span>{item.label}</span>
        </NavLink>
      ))}
    </nav>
  );
}
