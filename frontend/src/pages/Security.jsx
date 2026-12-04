import React, { useState } from 'react';
import AppShell from '../components/Layout/AppShell';
import { changePassword } from '../api/auth';
import { setSecurityPin } from '../api/wallet';

export default function Security() {
  const [biometrics, setBiometrics] = useState(true);
  const [pin, setPin] = useState('');
  const [currentPwd, setCurrentPwd] = useState('');
  const [newPwd, setNewPwd] = useState('');
  const [confirmPwd, setConfirmPwd] = useState('');
  const [pwdMsg, setPwdMsg] = useState(null);
  const [pinMsg, setPinMsg] = useState(null);

  const handleSetPin = async () => {
    if (pin.length !== 4) {
      alert('PIN must be exactly 4 digits');
      return;
    }
    try {
      const res = await setSecurityPin(pin);
      if (res.success) {
        setPinMsg({ type: 'success', text: 'App PIN saved successfully!' });
        setPin('');
      }
    } catch (err) {
      setPinMsg({ type: 'error', text: err.message });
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
        setCurrentPwd('');
        setNewPwd('');
        setConfirmPwd('');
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
        </div>

        {/* Biometrics */}
        <div style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          padding: '12px 0',
          borderBottom: '1px solid #252533'
        }}>
          <div>
            <div style={{ fontSize: '13px', fontWeight: '700' }}>Biometric Authentication</div>
            <div style={{ fontSize: '11px', color: '#8E8E93' }}>Face ID / Fingerprint prompt for transactions</div>
          </div>
          <button
            className="btn-secondary"
            style={{
              fontSize: '11px',
              padding: '4px 10px',
              background: biometrics ? '#34C759' : '#333'
            }}
            onClick={() => setBiometrics(!biometrics)}
          >
            {biometrics ? 'ENABLED' : 'DISABLED'}
          </button>
        </div>

        {/* Security PIN */}
        <div style={{ padding: '12px 0' }}>
          <div style={{ fontSize: '13px', fontWeight: '700', marginBottom: '4px' }}>App Security PIN</div>
          <div style={{ display: 'flex', gap: '8px' }}>
            <input
              type="password"
              className="text-input"
              maxLength={4}
              placeholder="4-digit PIN"
              value={pin}
              onChange={(e) => setPin(e.target.value.replace(/\D/g, '').slice(0, 4))}
            />
            <button className="btn-secondary" onClick={handleSetPin}>Set PIN</button>
          </div>
          {pinMsg && (
            <div style={{ fontSize: '11px', color: pinMsg.type === 'success' ? '#34C759' : '#FF3B30', marginTop: '4px' }}>
              {pinMsg.text}
            </div>
          )}
        </div>
      </div>

      {/* Password Management */}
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
            />
          </div>
          <div className="input-group">
            <label className="input-label">New Password</label>
            <input
              type="password"
              className="text-input"
              value={newPwd}
              onChange={(e) => setNewPwd(e.target.value)}
            />
          </div>
          <div className="input-group">
            <label className="input-label">Confirm New Password</label>
            <input
              type="password"
              className="text-input"
              value={confirmPwd}
              onChange={(e) => setConfirmPwd(e.target.value)}
            />
          </div>
          <button type="submit" className="btn-primary">Update Password</button>
          {pwdMsg && (
            <div style={{
              fontSize: '12px',
              fontWeight: '700',
              marginTop: '8px',
              color: pwdMsg.type === 'success' ? '#34C759' : '#FF3B30'
            }}>
              {pwdMsg.text}
            </div>
          )}
        </form>
      </div>
    </AppShell>
  );
}
