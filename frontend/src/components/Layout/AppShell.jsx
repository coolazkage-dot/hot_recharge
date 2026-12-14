import React, { useState, useEffect } from 'react';
import Header from './Header';
import BottomNav from './BottomNav';
import GlassShatter from '../Effects/GlassShatter';
import { useFeedback } from '../../context/ToastContext';
import { setConnectivity } from '../../api/recharge';

export default function AppShell({ children }) {
  const [clock, setClock] = useState('09:41');
  const { toast, showToast, shatterKey, wallpaperUri, isOnline, setIsOnline } = useFeedback();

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

  const handleToggleConnectivity = async () => {
    const next = !isOnline;
    setIsOnline(next);
    try {
      const res = await setConnectivity(next);
      showToast(res.status || (next ? 'Online mode active' : 'Offline encrypted queue active'));
    } catch {
      showToast(next ? 'Online mode active' : 'Offline mode active');
    }
  };

  return (
    <div
      className="device-container"
      style={
        wallpaperUri
          ? { backgroundImage: `url("${wallpaperUri}")`, backgroundSize: 'cover', backgroundPosition: 'center' }
          : undefined
      }
    >
      <div className="status-bar">
        <span>{clock}</span>
        <div className="status-bar-indicators">
          <span>4G</span>
          <span>📶</span>
          <span>🔋 92%</span>
        </div>
      </div>
      <Header />
      <div className="sub-header-bar">
        <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
          <span className="sub-label">STATUS</span>
          <span className="demo-pill" title="Simulated local provider mode">DEMO SANDBOX</span>
        </div>
        <button
          type="button"
          className={`offline-pill ${isOnline ? 'online' : 'offline'}`}
          onClick={handleToggleConnectivity}
        >
          <span className="dot" /> {isOnline ? 'Online (HOT v3)' : 'Offline (Queue)'}
        </button>
      </div>
      <main className="app-viewport">{children}</main>
      <BottomNav />
      <GlassShatter triggerKey={shatterKey} />
      {toast && (
        <div className="toast-box" role="status" aria-live="polite">
          {toast.message}
        </div>
      )}
    </div>
  );
}
