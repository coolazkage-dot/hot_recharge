import React, { useState, useEffect } from 'react';
import Header from './Header';
import BottomNav from './BottomNav';

export default function AppShell({ children }) {
  const [clock, setClock] = useState('09:41');

  useEffect(() => {
    const updateTime = () => {
      const now = new Date();
      const hrs = String(now.getHours()).padStart(2, '0');
      const mins = String(now.getMinutes()).padStart(2, '0');
      setClock(`${hrs}:${mins}`);
    };
    updateTime();
    const interval = setInterval(updateTime, 10000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div className="device-container">
      <div className="status-bar">
        <span>{clock}</span>
        <div className="status-bar-indicators">
          <span>4G</span>
          <span>📶</span>
          <span>🔋 92%</span>
        </div>
      </div>
      <Header />
      <main className="app-viewport">
        {children}
      </main>
      <BottomNav />
    </div>
  );
}
