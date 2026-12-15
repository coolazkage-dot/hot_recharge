import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useAuth } from '../../context/AuthContext';
import { verifySecurityPin } from '../../api/wallet';
import {
  authenticateAppLockWithBiometric,
  checkBiometricAvailability,
} from '../../services/nativeBridge';

const UNLOCK_STORAGE_KEY = 'hot_app_unlocked_at';

export default function AppLockGate({ children }) {
  const { user, logout } = useAuth();
  const appLockEnabled = Boolean(user?.app_lock_enabled);
  const timeoutSeconds = Number(user?.app_lock_timeout_seconds ?? 60);

  const [locked, setLocked] = useState(() => appLockEnabled);
  const [biometricAvailable, setBiometricAvailable] = useState(false);
  const [pin, setPin] = useState('');
  const [checking, setChecking] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const lastActivityRef = useRef(Date.now());
  const backgroundedAtRef = useRef(null);

  // Sync lock state when user or app_lock_enabled changes
  useEffect(() => {
    if (!appLockEnabled) {
      setLocked(false);
      return;
    }
    const unlockedAt = Number(window.sessionStorage.getItem(UNLOCK_STORAGE_KEY) || '0');
    if (!unlockedAt || Date.now() - unlockedAt > Math.max(timeoutSeconds, 5) * 1000) {
      setLocked(true);
    }
  }, [appLockEnabled, timeoutSeconds]);

  useEffect(() => {
    checkBiometricAvailability().then((info) => {
      setBiometricAvailable(Boolean(info.available));
    });
  }, []);

  const triggerBiometricUnlock = useCallback(async () => {
    if (!biometricAvailable) return;
    setErrorMsg('');
    setChecking(true);
    try {
      const res = await authenticateAppLockWithBiometric({
        title: 'Unlock HOT Recharge',
        subtitle: 'Verify your identity to access your wallet',
      });
      if (res?.authenticated) {
        window.sessionStorage.setItem(UNLOCK_STORAGE_KEY, String(Date.now()));
        lastActivityRef.current = Date.now();
        setLocked(false);
        setPin('');
      } else if (res?.error && !res?.usePin) {
        setErrorMsg(res.error);
      }
    } catch {
      setErrorMsg('Biometric unlock unavailable. Please enter your HOT PIN.');
    } finally {
      setChecking(false);
    }
  }, [biometricAvailable]);

  // Prompt biometric automatically when locked on supported Android devices
  useEffect(() => {
    if (locked && appLockEnabled && biometricAvailable) {
      triggerBiometricUnlock();
    }
  }, [locked, appLockEnabled, biometricAvailable, triggerBiometricUnlock]);

  // Inactivity & background/foreground auto-lock
  useEffect(() => {
    if (!appLockEnabled || locked) return;

    const markActive = () => {
      lastActivityRef.current = Date.now();
    };

    const events = ['pointerdown', 'keydown', 'touchstart', 'scroll'];
    events.forEach((ev) => window.addEventListener(ev, markActive, { passive: true }));

    const effectiveTimeoutMs = Math.max(timeoutSeconds, 10) * 1000;
    const inactivityTimer = setInterval(() => {
      if (Date.now() - lastActivityRef.current >= effectiveTimeoutMs) {
        window.sessionStorage.removeItem(UNLOCK_STORAGE_KEY);
        setLocked(true);
      }
    }, 5000);

    const handleVisibility = () => {
      if (document.visibilityState === 'hidden') {
        backgroundedAtRef.current = Date.now();
      } else if (document.visibilityState === 'visible' && backgroundedAtRef.current) {
        const elapsedMs = Date.now() - backgroundedAtRef.current;
        backgroundedAtRef.current = null;
        if (elapsedMs >= timeoutSeconds * 1000) {
          window.sessionStorage.removeItem(UNLOCK_STORAGE_KEY);
          setLocked(true);
        }
      }
    };
    document.addEventListener('visibilitychange', handleVisibility);

    return () => {
      events.forEach((ev) => window.removeEventListener(ev, markActive));
      clearInterval(inactivityTimer);
      document.removeEventListener('visibilitychange', handleVisibility);
    };
  }, [appLockEnabled, locked, timeoutSeconds]);

  const handlePinUnlock = async (e) => {
    e.preventDefault();
    setErrorMsg('');
    if (!/^\d{4}$/.test(pin)) {
      setErrorMsg('Enter your 4-digit HOT App Security PIN.');
      return;
    }
    setChecking(true);
    try {
      const res = await verifySecurityPin(pin);
      if (res?.success) {
        window.sessionStorage.setItem(UNLOCK_STORAGE_KEY, String(Date.now()));
        lastActivityRef.current = Date.now();
        setLocked(false);
        setPin('');
      } else {
        setErrorMsg(res?.detail || 'Incorrect PIN.');
      }
    } catch (err) {
      setErrorMsg(err.message || 'PIN verification failed.');
    } finally {
      setChecking(false);
    }
  };

  if (!appLockEnabled || !locked) {
    return children;
  }

  return (
    <div
      style={{
        minHeight: '100vh',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '20px',
        background: 'var(--bg-body)',
      }}
    >
      <div
        className="card-section"
        style={{
          width: '100%',
          maxWidth: '380px',
          textAlign: 'center',
          padding: '28px 22px',
          border: '1.5px solid var(--accent-primary)',
        }}
      >
        <div style={{ fontSize: '40px', marginBottom: '8px' }}>🔐</div>
        <h1 style={{ fontSize: '20px', fontWeight: 800, color: 'var(--text-main)', margin: '0 0 4px' }}>
          HOT Recharge Locked
        </h1>
        <p className="helper-text" style={{ marginBottom: '18px' }}>
          Signed in as <strong>{user?.full_name || user?.username}</strong>. Authenticate to view balances and make payments.
        </p>

        {errorMsg && (
          <div
            role="alert"
            style={{
              marginBottom: '12px',
              padding: '9px 12px',
              borderRadius: '10px',
              background: 'rgba(255, 59, 48, 0.12)',
              color: 'var(--danger)',
              fontSize: '12px',
            }}
          >
            {errorMsg}
          </div>
        )}

        {biometricAvailable && (
          <button
            type="button"
            className="btn-primary"
            disabled={checking}
            onClick={triggerBiometricUnlock}
            style={{ marginBottom: '14px', width: '100%' }}
          >
            {checking ? 'Authenticating...' : '👆 Unlock with Biometrics'}
          </button>
        )}

        <form onSubmit={handlePinUnlock}>
          <label className="input-label" htmlFor="applock-pin">
            {biometricAvailable ? 'Or unlock with 4-Digit HOT PIN' : 'Enter 4-Digit HOT PIN'}
          </label>
          <input
            id="applock-pin"
            type="password"
            inputMode="numeric"
            maxLength={4}
            autoComplete="off"
            className="text-input"
            placeholder="••••"
            value={pin}
            onChange={(e) => setPin(e.target.value.replace(/\D/g, '').slice(0, 4))}
            style={{ textAlign: 'center', fontSize: '24px', letterSpacing: '10px' }}
          />
          <button
            type="submit"
            className="btn-primary"
            disabled={checking || pin.length !== 4}
            style={{ width: '100%', marginTop: '12px' }}
          >
            {checking ? 'Verifying...' : 'Unlock Wallet'}
          </button>
        </form>

        <button
          type="button"
          className="btn-secondary"
          onClick={logout}
          style={{ width: '100%', marginTop: '10px', fontSize: '12px' }}
        >
          Sign Out
        </button>
      </div>
    </div>
  );
}
