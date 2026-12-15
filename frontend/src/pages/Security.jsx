import React, { useState, useEffect, useCallback } from 'react';
import AppShell from '../components/Layout/AppShell';
import SafeDial from '../components/Security/SafeDial';
import { changePassword } from '../api/auth';
import { getSecurityStatus, setSecurityPin, updateBiometric } from '../api/wallet';
import {
  enrollBiometricKey,
  getVaultStatus,
  revokeBiometricKey,
  updateAppLockSettings,
} from '../api/vault';
import {
  checkBiometricAvailability,
  clearStoredEnrolledKey,
  enrollNativeBiometricKey,
  getOrCreateDeviceId,
  setStoredEnrolledKey,
} from '../services/nativeBridge';
import { useAuth } from '../context/AuthContext';
import { useFeedback } from '../context/ToastContext';

const TIMEOUT_OPTIONS = [
  { label: 'Immediate (on background)', seconds: 0 },
  { label: '30 seconds', seconds: 30 },
  { label: '1 minute', seconds: 60 },
  { label: '5 minutes', seconds: 300 },
  { label: '15 minutes', seconds: 900 },
];

export default function Security() {
  const [biometrics, setBiometrics] = useState(true);
  const [hasPin, setHasPin] = useState(false);
  const [appLockEnabled, setAppLockEnabled] = useState(false);
  const [appLockTimeout, setAppLockTimeout] = useState(60);
  const [enrolledKeys, setEnrolledKeys] = useState([]);
  const [vaultLocked, setVaultLocked] = useState(false);
  const [biometricHardware, setBiometricHardware] = useState({ available: false, strongAvailable: false, native: false });
  const [enrollPin, setEnrollPin] = useState('');
  const [enrollingKey, setEnrollingKey] = useState(false);

  const [auditEvents, setAuditEvents] = useState([]);
  const [savingPin, setSavingPin] = useState(false);
  const [currentPwd, setCurrentPwd] = useState('');
  const [newPwd, setNewPwd] = useState('');
  const [confirmPwd, setConfirmPwd] = useState('');
  const [pwdMsg, setPwdMsg] = useState(null);
  const [pinMsg, setPinMsg] = useState(null);

  const { checkAuth } = useAuth();
  const { showToast, triggerGlassShatter } = useFeedback();

  const loadStatus = useCallback(async () => {
    try {
      const [status, vault] = await Promise.all([
        getSecurityStatus(),
        getVaultStatus().catch(() => null),
      ]);
      setHasPin(Boolean(status.has_pin));
      setBiometrics(Boolean(status.biometric_enabled));
      setAuditEvents(status.recent_audit_events || []);
      if (vault) {
        setAppLockEnabled(Boolean(vault.app_lock_enabled));
        setAppLockTimeout(Number(vault.app_lock_timeout_seconds ?? 60));
        setEnrolledKeys(vault.enrolled_keys || []);
        setVaultLocked(Boolean(vault.vault_locked));
      }
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadStatus();
    checkBiometricAvailability().then(setBiometricHardware);
  }, [loadStatus]);

  const handleToggleBiometric = async () => {
    const next = !biometrics;
    try {
      const res = await updateBiometric(next);
      if (res.success) {
        setBiometrics(next);
        showToast(next ? 'Biometric preference ENABLED' : 'Biometric preference DISABLED');
        loadStatus();
      }
    } catch (err) {
      showToast(err.message || 'Failed to update biometric preference');
    }
  };

  const handleToggleAppLock = async () => {
    if (!hasPin && !appLockEnabled) {
      showToast('Please set your 4-digit App Security PIN first before enabling App Lock.');
      return;
    }
    const next = !appLockEnabled;
    try {
      const res = await updateAppLockSettings(next, appLockTimeout);
      if (res.success) {
        setAppLockEnabled(next);
        await checkAuth();
        showToast(next ? 'Biometric App Lock ENABLED' : 'Biometric App Lock DISABLED');
      }
    } catch (err) {
      showToast(err.message || 'Failed to update App Lock setting');
    }
  };

  const handleChangeTimeout = async (e) => {
    const secs = Number(e.target.value);
    setAppLockTimeout(secs);
    try {
      await updateAppLockSettings(appLockEnabled, secs);
      await checkAuth();
      showToast('Auto-lock timeout updated');
    } catch (err) {
      showToast(err.message || 'Failed to update timeout');
    }
  };

  const handleEnrollBiometricKey = async (e) => {
    e.preventDefault();
    if (!/^\d{4}$/.test(enrollPin)) {
      showToast('Enter your 4-digit HOT PIN to enroll device biometrics.');
      return;
    }
    setEnrollingKey(true);
    try {
      const deviceId = getOrCreateDeviceId();
      const nativeRes = await enrollNativeBiometricKey(deviceId);
      const serverRes = await enrollBiometricKey({
        device_id: deviceId,
        device_label: 'Android Device',
        key_type: nativeRes.keyType || 'ANDROID_KEYSTORE_ECDSA',
        public_key_pem: nativeRes.publicKeyPem,
        pin: enrollPin,
      });
      if (serverRes.success && serverRes.key) {
        setStoredEnrolledKey(serverRes.key.key_id, nativeRes.alias);
        setEnrollPin('');
        triggerGlassShatter();
        showToast('Hardware biometric key enrolled for HOT Vault!');
        loadStatus();
      }
    } catch (err) {
      showToast(err.message || 'Failed to enroll biometric key.');
    } finally {
      setEnrollingKey(false);
    }
  };

  const handleRevokeKey = async (keyId) => {
    try {
      await revokeBiometricKey(keyId);
      clearStoredEnrolledKey();
      showToast('Device biometric key revoked.');
      loadStatus();
    } catch (err) {
      showToast(err.message || 'Failed to revoke key.');
    }
  };

  const handleDialSubmitPin = async ({ pin, currentPin }) => {
    setSavingPin(true);
    setPinMsg(null);
    try {
      const res = await setSecurityPin(pin, currentPin);
      if (res.success) {
        setPinMsg({ type: 'success', text: res.message || 'App PIN saved successfully!' });
        triggerGlassShatter();
        showToast('Security PIN updated!');
        await loadStatus();
        return true;
      }
      setPinMsg({ type: 'error', text: res.detail || 'Failed to save App PIN.' });
      return false;
    } catch (err) {
      setPinMsg({ type: 'error', text: err.message || 'Failed to save App PIN.' });
      return false;
    } finally {
      setSavingPin(false);
    }
  };

  const handleChangePassword = async (e) => {
    e.preventDefault();
    setPwdMsg(null);
    if (!currentPwd || !newPwd || !confirmPwd) {
      setPwdMsg({ type: 'error', text: 'Please fill in all password fields.' });
      return;
    }
    if (newPwd !== confirmPwd) {
      setPwdMsg({ type: 'error', text: 'New passwords do not match.' });
      return;
    }
    try {
      const res = await changePassword(currentPwd, newPwd, confirmPwd);
      if (res.success) {
        setPwdMsg({ type: 'success', text: 'Password changed successfully!' });
        showToast('Password updated!');
        setCurrentPwd('');
        setNewPwd('');
        setConfirmPwd('');
        loadStatus();
      } else {
        setPwdMsg({ type: 'error', text: res.detail || 'Failed to update password.' });
      }
    } catch (err) {
      setPwdMsg({ type: 'error', text: err.message });
    }
  };

  return (
    <AppShell>
      <div className="card-section">
        <div className="section-title">
          <span>🔐 Security Controls</span>
          <span style={{ fontSize: '11px', fontWeight: '700', color: hasPin ? 'var(--success)' : 'var(--warning)' }}>
            {hasPin ? '● PIN Active' : '○ PIN Not Set'}
          </span>
        </div>

        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            padding: '12px 0',
            borderBottom: '1px solid var(--card-border)',
          }}
        >
          <div>
            <div style={{ fontSize: '13px', fontWeight: '700', color: 'var(--text-main)' }}>Biometric Authentication</div>
            <div className="helper-sub">Face ID / Fingerprint prompt preference</div>
          </div>
          <button
            type="button"
            className="btn-secondary"
            style={{
              fontSize: '11px',
              padding: '5px 12px',
              background: biometrics ? 'var(--success)' : 'var(--surface-elevated)',
              color: biometrics ? '#fff' : 'var(--text-main)',
              borderColor: biometrics ? 'var(--success)' : 'var(--card-border)',
            }}
            onClick={handleToggleBiometric}
          >
            {biometrics ? 'ENABLED' : 'DISABLED'}
          </button>
        </div>

        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            padding: '12px 0',
            borderBottom: '1px solid var(--card-border)',
          }}
        >
          <div>
            <div style={{ fontSize: '13px', fontWeight: '700', color: 'var(--text-main)' }}>Biometric App Lock</div>
            <div className="helper-sub">Lock wallet on launch, inactivity, and background</div>
          </div>
          <button
            type="button"
            className="btn-secondary"
            style={{
              fontSize: '11px',
              padding: '5px 12px',
              background: appLockEnabled ? 'var(--success)' : 'var(--surface-elevated)',
              color: appLockEnabled ? '#fff' : 'var(--text-main)',
              borderColor: appLockEnabled ? 'var(--success)' : 'var(--card-border)',
            }}
            onClick={handleToggleAppLock}
          >
            {appLockEnabled ? 'LOCK ON' : 'LOCK OFF'}
          </button>
        </div>

        {appLockEnabled && (
          <div style={{ padding: '10px 0', borderBottom: '1px solid var(--card-border)' }}>
            <label className="input-label" htmlFor="autolock-timeout">Auto-Lock Timeout</label>
            <select
              id="autolock-timeout"
              className="text-input"
              value={appLockTimeout}
              onChange={handleChangeTimeout}
            >
              {TIMEOUT_OPTIONS.map((opt) => (
                <option key={opt.seconds} value={opt.seconds}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
        )}

        <div style={{ padding: '12px 0', borderBottom: '1px solid var(--card-border)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
            <div>
              <div style={{ fontSize: '13px', fontWeight: '700', color: 'var(--text-main)' }}>🛡️ HOT Vault Biometric Key</div>
              <div className="helper-sub">
                {vaultLocked
                  ? 'Vault temporarily locked due to suspicious activity'
                  : 'Hardware-backed Android Keystore transaction signing'}
              </div>
            </div>
            <span style={{ fontSize: '11px', fontWeight: 700, color: enrolledKeys.length > 0 ? 'var(--success)' : 'var(--text-muted)' }}>
              {enrolledKeys.length > 0 ? `${enrolledKeys.length} Active` : 'Not Enrolled'}
            </span>
          </div>

          {biometricHardware.native && biometricHardware.strongAvailable ? (
            <form onSubmit={handleEnrollBiometricKey} style={{ display: 'flex', gap: '8px', marginTop: '8px' }}>
              <input
                type="password"
                inputMode="numeric"
                maxLength={4}
                className="text-input"
                placeholder="4-digit PIN"
                value={enrollPin}
                onChange={(e) => setEnrollPin(e.target.value.replace(/\D/g, '').slice(0, 4))}
                style={{ flex: 1 }}
              />
              <button type="submit" className="btn-primary" disabled={enrollingKey || enrollPin.length !== 4}>
                {enrollingKey ? 'Enrolling...' : 'Enroll Device Key'}
              </button>
            </form>
          ) : (
            <div className="helper-sub" style={{ marginTop: '4px' }}>
              Hardware Keystore biometric signing activates automatically on supported Android devices. PIN fallback is active.
            </div>
          )}

          {enrolledKeys.map((k) => (
            <div key={k.key_id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '8px', fontSize: '11px', padding: '6px 8px', borderRadius: '8px', background: 'var(--surface-elevated)' }}>
              <span>{k.device_label} ({k.key_id.slice(0, 10)})</span>
              <button type="button" className="btn-secondary" style={{ fontSize: '10px', padding: '3px 8px' }} onClick={() => handleRevokeKey(k.key_id)}>
                Revoke
              </button>
            </div>
          ))}
        </div>

        <div style={{ paddingTop: '14px' }}>
          <div style={{ fontSize: '13px', fontWeight: '700', marginBottom: '4px', color: 'var(--text-main)' }}>
            Safe Dial — App Security PIN
          </div>
          <p className="helper-text">
            Rotate or use Arrow keys / 0–9 to dial your 4-digit security PIN. Verified on the backend with bcrypt &amp; lockout protection.
          </p>

          <SafeDial hasExistingPin={hasPin} onSubmitPin={handleDialSubmitPin} disabled={savingPin} />

          {pinMsg && (
            <div
              style={{
                fontSize: '12px',
                fontWeight: '700',
                textAlign: 'center',
                color: pinMsg.type === 'success' ? 'var(--success)' : 'var(--danger)',
                marginTop: '8px',
              }}
            >
              {pinMsg.type === 'success' ? '✓ ' : '✕ '}
              {pinMsg.text}
            </div>
          )}
        </div>
      </div>

      <div className="card-section">
        <div className="section-title">
          <span>🔑 Change Password</span>
        </div>
        <form onSubmit={handleChangePassword}>
          <div className="input-group">
            <label className="input-label">Current Password</label>
            <input
              type="password"
              className="text-input"
              value={currentPwd}
              onChange={(e) => setCurrentPwd(e.target.value)}
              autoComplete="current-password"
            />
          </div>
          <div className="input-group">
            <label className="input-label">New Password</label>
            <input
              type="password"
              className="text-input"
              value={newPwd}
              onChange={(e) => setNewPwd(e.target.value)}
              autoComplete="new-password"
            />
          </div>
          <div className="input-group">
            <label className="input-label">Confirm New Password</label>
            <input
              type="password"
              className="text-input"
              value={confirmPwd}
              onChange={(e) => setConfirmPwd(e.target.value)}
              autoComplete="new-password"
            />
          </div>
          <button type="submit" className="btn-primary">Update Password</button>
          {pwdMsg && (
            <div
              style={{
                fontSize: '12px',
                fontWeight: '700',
                marginTop: '8px',
                color: pwdMsg.type === 'success' ? 'var(--success)' : 'var(--danger)',
              }}
            >
              {pwdMsg.text}
            </div>
          )}
        </form>
      </div>

      {auditEvents.length > 0 && (
        <div className="card-section">
          <div className="section-title">
            <span>🛡️ Recent Security Audit Events</span>
          </div>
          {auditEvents.slice(0, 6).map((ev, idx) => (
            <div
              key={`${ev.created_at}-${idx}`}
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                padding: '7px 0',
                borderBottom: '1px solid var(--card-border)',
                fontSize: '11px',
              }}
            >
              <span style={{ fontWeight: '700', color: ev.severity === 'WARNING' ? 'var(--warning)' : 'var(--text-main)' }}>
                {ev.event_type}
              </span>
              <span className="helper-sub">{ev.created_at?.slice(0, 19).replace('T', ' ')}</span>
            </div>
          ))}
        </div>
      )}
    </AppShell>
  );
}
