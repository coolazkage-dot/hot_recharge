import React, { useState, useEffect, useCallback } from 'react';
import { createVaultChallenge } from '../../api/vault';
import {
  checkBiometricAvailability,
  getStoredEnrolledKey,
  signVaultChallengeWithBiometric,
} from '../../services/nativeBridge';

export default function HotVaultPanel({
  actionType,
  recipient,
  amount,
  currency,
  description,
  requestId,
  fee,
  totalDebit,
  onAuthorize,
  onCancel,
}) {
  const [challenge, setChallenge] = useState(null);
  const [loadingChallenge, setLoadingChallenge] = useState(true);
  const [challengeError, setChallengeError] = useState('');
  const [secondsLeft, setSecondsLeft] = useState(120);

  const [pin, setPin] = useState('');
  const [biometricAvailable, setBiometricAvailable] = useState(false);
  const [enrolledKey, setEnrolledKey] = useState(null);
  const [biometricBusy, setBiometricBusy] = useState(false);
  const [authError, setAuthError] = useState('');

  const initChallenge = useCallback(async () => {
    setLoadingChallenge(true);
    setChallengeError('');
    setAuthError('');
    try {
      const res = await createVaultChallenge({
        action_type: actionType,
        recipient_query: actionType === 'P2P_SEND' ? recipient?.hot_account_id : undefined,
        amount: actionType === 'P2P_SEND' ? Number(amount) : undefined,
        currency,
        description: description || '',
        request_id: requestId || undefined,
      });
      setChallenge(res);
      setSecondsLeft(res.expires_in_seconds || 120);
    } catch (err) {
      setChallengeError(err.message || 'Unable to initialize HOT Vault authorization.');
    } finally {
      setLoadingChallenge(false);
    }
  }, [actionType, recipient?.hot_account_id, amount, currency, description, requestId]);

  useEffect(() => {
    initChallenge();
  }, [initChallenge]);

  useEffect(() => {
    checkBiometricAvailability().then((info) => {
      setBiometricAvailable(Boolean(info.available && info.strongAvailable));
    });
    setEnrolledKey(getStoredEnrolledKey());
  }, []);

  useEffect(() => {
    if (!challenge) return;
    const timer = setInterval(() => {
      setSecondsLeft((prev) => {
        if (prev <= 1) {
          clearInterval(timer);
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => clearInterval(timer);
  }, [challenge]);

  const handleBiometricAuthorize = async () => {
    if (!challenge || secondsLeft <= 0 || !enrolledKey) return;
    setAuthError('');
    setBiometricBusy(true);
    try {
      const signedPayload = `${challenge.challenge_id}:${challenge.nonce}:${challenge.payload_hash}`;
      const res = await signVaultChallengeWithBiometric({
        alias: enrolledKey.alias.replace(/^hot_vault_/, ''),
        challenge: signedPayload,
        title: 'HOT Vault Authorization',
        subtitle: `Authorize ${currency} ${Number(totalDebit).toFixed(2)} to ${recipient?.full_name}`,
      });
      if (res?.authenticated && res?.signature) {
        onAuthorize({
          vault_challenge_id: challenge.challenge_id,
          payload_hash: challenge.payload_hash,
          auth_method: 'BIOMETRIC_KEY',
          key_id: enrolledKey.keyId,
          biometric_signature: res.signature,
        });
      } else {
        setAuthError(res?.error || 'Biometric cancelled. Enter your 4-digit HOT PIN below.');
      }
    } catch (err) {
      setAuthError(err.message || 'Biometric verification failed. Use your HOT PIN.');
    } finally {
      setBiometricBusy(false);
    }
  };

  const handlePinAuthorize = (e) => {
    e.preventDefault();
    if (!challenge || secondsLeft <= 0) {
      setAuthError('Authorization challenge expired. Request a new challenge.');
      return;
    }
    if (!/^\d{4}$/.test(pin)) {
      setAuthError('Enter your 4-digit HOT transaction PIN.');
      return;
    }
    setAuthError('');
    onAuthorize({
      vault_challenge_id: challenge.challenge_id,
      payload_hash: challenge.payload_hash,
      auth_method: 'PIN',
      pin,
    });
  };

  const canUseHardwareBiometric = Boolean(biometricAvailable && enrolledKey);

  return (
    <div className="card-section" style={{ border: '1.5px solid var(--accent-primary)' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <span style={{ fontSize: '20px' }}>🛡️</span>
          <div>
            <div style={{ fontSize: '14px', fontWeight: 800, color: 'var(--text-main)' }}>HOT Vault Authorization</div>
            <div style={{ fontSize: '11px', color: 'var(--text-muted)' }}>Single-use cryptographic approval</div>
          </div>
        </div>
        {challenge && (
          <span
            style={{
              fontSize: '11px',
              fontWeight: 700,
              padding: '3px 8px',
              borderRadius: '999px',
              background: secondsLeft > 20 ? 'rgba(0, 168, 89, 0.14)' : 'rgba(255, 59, 48, 0.14)',
              color: secondsLeft > 20 ? 'var(--success)' : 'var(--danger)',
            }}
          >
            {secondsLeft > 0 ? `${secondsLeft}s` : 'Expired'}
          </span>
        )}
      </div>

      {loadingChallenge ? (
        <div style={{ padding: '20px 0', textAlign: 'center', fontSize: '13px', color: 'var(--text-muted)' }}>
          Generating bound HOT Vault challenge...
        </div>
      ) : challengeError ? (
        <div style={{ padding: '12px', borderRadius: '10px', background: 'rgba(255,59,48,0.1)', color: 'var(--danger)', fontSize: '12px' }}>
          {challengeError}
          <div style={{ marginTop: '10px', display: 'flex', gap: '8px' }}>
            <button type="button" className="btn-secondary" onClick={onCancel}>Back</button>
            <button type="button" className="btn-primary" onClick={initChallenge}>Retry</button>
          </div>
        </div>
      ) : (
        <>
          <div
            style={{
              background: 'var(--surface-elevated)',
              borderRadius: '10px',
              padding: '10px 12px',
              fontSize: '12px',
              marginBottom: '12px',
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '4px' }}>
              <span style={{ color: 'var(--text-muted)' }}>Paying</span>
              <strong style={{ color: 'var(--text-main)' }}>{recipient?.full_name}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '4px' }}>
              <span style={{ color: 'var(--text-muted)' }}>Amount + Fee</span>
              <strong style={{ color: 'var(--accent-primary)' }}>
                {currency} {Number(totalDebit).toFixed(2)} (incl. {Number(fee).toFixed(2)})
              </strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px' }}>
              <span style={{ color: 'var(--text-muted)' }}>Bound Ref</span>
              <span style={{ fontFamily: 'monospace', color: 'var(--text-secondary)' }}>{challenge.tx_reference}</span>
            </div>
          </div>

          {secondsLeft === 0 && (
            <div style={{ marginBottom: '12px', padding: '10px', borderRadius: '8px', background: 'rgba(255, 149, 0, 0.14)', color: 'var(--warning)', fontSize: '12px' }}>
              This authorization challenge expired.{' '}
              <button
                type="button"
                onClick={initChallenge}
                style={{ background: 'none', border: 'none', color: 'var(--accent-primary)', fontWeight: 700, cursor: 'pointer', textDecoration: 'underline' }}
              >
                Refresh Challenge
              </button>
            </div>
          )}

          {authError && (
            <div role="alert" style={{ marginBottom: '10px', padding: '9px 11px', borderRadius: '8px', background: 'rgba(255,59,48,0.12)', color: 'var(--danger)', fontSize: '12px' }}>
              {authError}
            </div>
          )}

          {canUseHardwareBiometric && (
            <button
              type="button"
              className="btn-primary"
              disabled={biometricBusy || secondsLeft === 0}
              onClick={handleBiometricAuthorize}
              style={{ marginBottom: '12px', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '8px' }}
            >
              <span>👆</span>
              <span>{biometricBusy ? 'Waiting for Biometrics...' : 'Authorize with Biometrics'}</span>
            </button>
          )}

          <form onSubmit={handlePinAuthorize}>
            <label className="input-label" htmlFor="vault-pin-input">
              {canUseHardwareBiometric ? 'Or authorize with 4-Digit HOT PIN' : 'Enter 4-Digit HOT Transaction PIN'}
            </label>
            <input
              id="vault-pin-input"
              type="password"
              inputMode="numeric"
              maxLength={4}
              autoComplete="off"
              className="text-input"
              placeholder="••••"
              value={pin}
              onChange={(e) => setPin(e.target.value.replace(/\D/g, '').slice(0, 4))}
              style={{ textAlign: 'center', fontSize: '22px', letterSpacing: '10px' }}
            />
            <div style={{ display: 'flex', gap: '8px', marginTop: '12px' }}>
              <button type="button" className="btn-secondary" style={{ flex: 1 }} onClick={onCancel}>
                Back
              </button>
              <button
                type="submit"
                className="btn-primary"
                style={{ flex: 2 }}
                disabled={pin.length !== 4 || secondsLeft === 0}
              >
                Authorize &amp; Send
              </button>
            </div>
          </form>
        </>
      )}
    </div>
  );
}
