import React, { useState, useEffect, useCallback } from 'react';
import AppShell from '../components/Layout/AppShell';
import { lookupZesaMeter, purchaseZesa, getSavedMeters } from '../api/recharge';
import { useAuth } from '../context/AuthContext';
import { useFeedback } from '../context/ToastContext';
import { enqueueDeviceOfflineTx } from '../services/offlineVault';

export default function ZesaPage() {
  const [meter, setMeter] = useState('04123456789');
  const [amount, setAmount] = useState('10.00');
  const [currency, setCurrency] = useState('USD');
  const [customerInfo, setCustomerInfo] = useState(null);
  const [savedMeters, setSavedMeters] = useState([]);
  const [result, setResult] = useState(null);
  const [errorMsg, setErrorMsg] = useState('');
  const [loading, setLoading] = useState(false);

  const { user } = useAuth();
  const { showToast, triggerGlassShatter, isOnline } = useFeedback();

  const loadSaved = useCallback(async () => {
    try {
      const data = await getSavedMeters();
      setSavedMeters(data || []);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadSaved();
  }, [loadSaved]);

  const handleVerify = async () => {
    setErrorMsg('');
    if (meter.length !== 11) {
      setErrorMsg('ZESA meter number must be exactly 11 digits.');
      return;
    }
    setCustomerInfo(null);
    try {
      const res = await lookupZesaMeter(meter);
      if (res.success) {
        setCustomerInfo(res);
      } else {
        setErrorMsg(res.error || 'Meter lookup failed');
      }
    } catch (err) {
      setErrorMsg(err.message || 'Verification failed');
    }
  };

  const handlePurchase = async () => {
    setErrorMsg('');
    if (meter.length !== 11) {
      setErrorMsg('Please enter a valid 11-digit meter number.');
      return;
    }
    const amt = parseFloat(amount);
    if (!amt || amt <= 0) {
      setErrorMsg('Please enter a positive purchase amount.');
      return;
    }

    const idem = window.crypto?.randomUUID ? window.crypto.randomUUID() : undefined;
    const payload = { meter_number: meter, amount: amt, currency, idempotency_key: idem };

    setLoading(true);
    setResult(null);
    try {
      if (!isOnline) {
        const queued = await enqueueDeviceOfflineTx('ZESA', '/api/app/zesa/purchase', payload, {
          target: meter,
          label: `ZESA Meter ${meter}`,
        });
        setResult(queued);
        return;
      }

      const res = await purchaseZesa(meter, amt, currency, idem);
      if (res.success) {
        setResult(res);
        if (!res.offline_queued) {
          triggerGlassShatter();
        }
        loadSaved();
      } else {
        setErrorMsg(res.error || res.detail || 'Purchase failed');
      }
    } catch (err) {
      if (err?.isOffline) {
        const queued = await enqueueDeviceOfflineTx('ZESA', '/api/app/zesa/purchase', payload, {
          target: meter,
          label: `ZESA Meter ${meter}`,
        });
        setResult(queued);
      } else {
        setErrorMsg(err.message || 'Purchase failed');
      }
    } finally {
      setLoading(false);
    }
  };

  const copyToken = (token) => {
    navigator.clipboard
      .writeText(token)
      .then(() => showToast('ZESA token copied to clipboard!'))
      .catch(() => showToast(`Token: ${token}`));
  };

  const shareWhatsApp = (res) => {
    const text = encodeURIComponent(
      `*HOT Recharge ZESA Token*\nMeter: ${meter}\nAmount: ${res.currency} ${Number(res.amount).toFixed(2)}\nToken: ${res.token}\nUnits: ${res.kwh_units} kWh`
    );
    window.open(`https://wa.me/?text=${text}`, '_blank', 'noopener,noreferrer');
  };

  return (
    <AppShell>
      <div className="card-section">
        <div className="section-title">
          <span>⚡ ZESA Prepaid Electricity</span>
          <span style={{ color: 'var(--zesa)', fontSize: '11px' }}>Token Generator</span>
        </div>

        <div className="input-group">
          <label className="input-label">11-Digit Meter Number</label>
          <div style={{ display: 'flex', gap: '8px' }}>
            <input
              type="text"
              className="text-input"
              placeholder="e.g. 04123456789"
              value={meter}
              onChange={(e) => setMeter(e.target.value.replace(/\D/g, '').slice(0, 11))}
              maxLength={11}
            />
            <button className="btn-secondary" onClick={handleVerify}>
              Verify
            </button>
          </div>
        </div>

        {customerInfo && (
          <div
            style={{
              background: 'var(--surface-input)',
              border: '1px solid var(--card-border)',
              borderRadius: '8px',
              padding: '10px',
              marginBottom: '12px',
              fontSize: '12px',
            }}
          >
            <div>
              <strong>Customer:</strong> <span style={{ color: 'var(--zesa)' }}>{customerInfo.customer_name}</span>
            </div>
            <div className="helper-sub">{customerInfo.address}</div>
            <div style={{ color: 'var(--success)', fontWeight: '700', marginTop: '4px' }}>
              Status: {customerInfo.meter_status}
            </div>
          </div>
        )}

        {savedMeters.length > 0 && (
          <div style={{ marginBottom: '12px' }}>
            <label className="input-label">Saved Meters</label>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
              {savedMeters.map((m) => (
                <button
                  key={m.meter_number}
                  className="btn-secondary"
                  style={{ fontSize: '11px', padding: '4px 8px' }}
                  onClick={() => setMeter(m.meter_number)}
                >
                  ★ {m.nickname} ({m.meter_number.slice(-4)})
                </button>
              ))}
            </div>
          </div>
        )}

        <div className="input-group">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
            <label className="input-label" style={{ marginBottom: 0 }}>Purchase Amount ({currency})</label>
            <div className="currency-toggle">
              {['USD', 'ZWG'].map((c) => (
                <button
                  key={c}
                  type="button"
                  className={`curr-btn ${currency === c ? 'active' : ''}`}
                  onClick={() => setCurrency(c)}
                >
                  {c}
                </button>
              ))}
            </div>
          </div>
          <input
            type="number"
            className="text-input"
            value={amount}
            min="1"
            step="1"
            onChange={(e) => setAmount(e.target.value)}
          />
        </div>

        <button className="btn-primary" onClick={handlePurchase} disabled={loading}>
          {loading ? 'Processing...' : '⚡ Buy Electricity Token'}
        </button>

        {errorMsg && (
          <div style={{ color: 'var(--danger)', fontSize: '12px', fontWeight: '700', marginTop: '10px' }}>
            ✕ {errorMsg}
          </div>
        )}

        {result && result.offline_queued && (
          <div
            style={{
              marginTop: '12px',
              padding: '12px',
              borderRadius: '10px',
              background: 'rgba(255,149,0,0.14)',
              border: '1px solid var(--warning)',
            }}
          >
            <div style={{ color: 'var(--warning)', fontWeight: '700' }}>🔒 Offline Encrypted Queue</div>
            <div style={{ fontSize: '12px', marginTop: '4px' }}>{result.message}</div>
            {(result.ussd_code || result.sms_info) && (
              <div className="ussd-fallback-box">
                {result.ussd_code && (
                  <div>
                    <strong>USSD:</strong>{' '}
                    <a href={`tel:${encodeURIComponent(result.ussd_code)}`} style={{ color: 'var(--secondary)', fontWeight: '700' }}>
                      {result.ussd_code}
                    </a>
                  </div>
                )}
                {result.sms_info && (
                  <div style={{ marginTop: '4px' }}>
                    <strong>SMS ({result.sms_info.recipient}):</strong>{' '}
                    <a href={result.sms_info.sms_uri} style={{ color: 'var(--secondary)', fontWeight: '700' }}>
                      {result.sms_info.body}
                    </a>
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {result && !result.offline_queued && (
          <div
            style={{
              marginTop: '12px',
              padding: '12px',
              borderRadius: '10px',
              background: 'rgba(52,199,89,0.14)',
              border: '1px solid var(--success)',
            }}
          >
            <div style={{ color: 'var(--success)', fontWeight: '700' }}>
              {user?.simulated_mode === false ? '✓ ZESA Token Generated' : '✓ ZESA Token Generated (Simulated Demo)'}
            </div>
            <div
              style={{
                fontFamily: 'monospace',
                fontSize: '17px',
                fontWeight: '900',
                color: 'var(--token-color)',
                background: 'var(--token-bg)',
                padding: '12px',
                borderRadius: '8px',
                margin: '8px 0',
                textAlign: 'center',
                letterSpacing: '1px',
              }}
            >
              {result.token}
            </div>
            <div style={{ fontSize: '12px', color: 'var(--zesa)', fontWeight: '700', textAlign: 'center', marginBottom: '10px' }}>
              {result.kwh_units} kWh Units
            </div>
            <div style={{ display: 'flex', gap: '8px' }}>
              <button className="btn-secondary" style={{ flex: 1 }} onClick={() => copyToken(result.token)}>
                📋 Copy Token
              </button>
              <button className="btn-secondary" style={{ flex: 1 }} onClick={() => shareWhatsApp(result)}>
                💬 WhatsApp
              </button>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
