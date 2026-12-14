import React, { useState, useEffect, useCallback } from 'react';
import AppShell from '../components/Layout/AppShell';
import SafeDial from '../components/Security/SafeDial';
import { changePassword } from '../api/auth';
import { getSecurityStatus, setSecurityPin, updateBiometric } from '../api/wallet';
import { useFeedback } from '../context/ToastContext';

export default function Security() {
  const [biometrics, setBiometrics] = useState(true);
  const [hasPin, setHasPin] = useState(false);
  const [auditEvents, setAuditEvents] = useState([]);
  const [savingPin, setSavingPin] = useState(false);
  const [currentPwd, setCurrentPwd] = useState('');
  const [newPwd, setNewPwd] = useState('');
  const [confirmPwd, setConfirmPwd] = useState('');
  const [pwdMsg, setPwdMsg] = useState(null);
  const [pinMsg, setPinMsg] = useState(null);

  const { showToast, triggerGlassShatter } = useFeedback();

  const loadStatus = useCallback(async () => {
    try {
      const status = await getSecurityStatus();
      setHasPin(Boolean(status.has_pin));
      setBiometrics(Boolean(status.biometric_enabled));
      setAuditEvents(status.recent_audit_events || []);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadStatus();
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
