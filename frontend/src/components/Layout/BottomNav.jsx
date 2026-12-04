import React from 'react';
import { NavLink } from 'react-router-dom';

const NAV_ITEMS = [
  { path: '/', icon: '📱', label: 'Recharge' },
  { path: '/zesa', icon: '⚡', label: 'ZESA' },
  { path: '/wallet', icon: '💼', label: 'Wallet' },
  { path: '/cards', icon: '💳', label: 'Cards' },
  { path: '/security', icon: '🔐', label: 'Security' },
  { path: '/chain', icon: '⛓️', label: 'Chain' },
  { path: '/history', icon: '📋', label: 'History' },
];

export default function BottomNav() {
  return (
    <nav className="bottom-nav">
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
