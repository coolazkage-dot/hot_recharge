import React, { useState, useEffect } from 'react';
import Header from './Header';
import BottomNav from './BottomNav';
import GlassShatter from '../Effects/GlassShatter';
import { useAuth } from '../../context/AuthContext';
import { useFeedback } from '../../context/ToastContext';
import { api } from '../../api/client';
import { setConnectivity } from '../../api/recharge';
import { syncDeviceOfflineQueue } from '../../services/offlineVault';

export default function AppShell({ children }) {
  const [clock, setClock] = useState('09:41');
  const { user } = useAuth();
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
    if (next) {
      let deviceSynced = 0;
      try {
        const dev = await syncDeviceOfflineQueue((p, b) => api.post(p, b));
        deviceSynced = dev.synced || 0;
      } catch {
        // ignore
      }
      try {
        const res = await setConnectivity(true);
        const total = deviceSynced + (res.sync?.success || 0);
        showToast(total > 0 ? `Online mode active. Synced ${total} queued item(s).` : (res.status || 'Online mode active'));
      } catch {
        showToast(deviceSynced > 0 ? `Synced ${deviceSynced} device item(s)` : 'Online mode active');
      }
    } else {
      try {
        await setConnectivity(false);
      } catch {
        // Offline locally even if server unreachable
      }
      showToast('Offline mode active. Transactions encrypted on-device.');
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
          {user?.simulated_mode === false ? (
            <span className="demo-pill" style={{ background: 'rgba(52,199,89,0.16)', color: 'var(--success)', borderColor: 'var(--success)' }}>
              LIVE HOT v3
            </span>
          ) : (
            <span className="demo-pill" title="Simulated local provider mode">DEMO SANDBOX</span>
          )}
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
