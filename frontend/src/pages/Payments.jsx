import React, { useState, useEffect, useCallback } from 'react';
import AppShell from '../components/Layout/AppShell';
import { getBillers, makePayment } from '../api/recharge';
import { getBalances } from '../api/wallet';
import { useAuth } from '../context/AuthContext';
import { useFeedback } from '../context/ToastContext';
import { enqueueDeviceOfflineTx } from '../services/offlineVault';

const FALLBACK_BILLERS = [
  { id: 'city-harare', name: 'City of Harare Water & Rates', category: 'MUNICIPAL', account_label: 'Account Number', sample_account: '104829301', description: 'Pay municipal water, refuse, and property rates.' },
  { id: 'zinwa-water', name: 'ZINWA Prepaid / Postpaid Water', category: 'WATER', account_label: 'ZINWA Account / Meter', sample_account: 'ZW-902184', description: 'National water utility bill settlement.' },
  { id: 'telone-bill', name: 'TelOne Landline & Fibre Bill', category: 'INTERNET', account_label: 'TelOne Account / Phone', sample_account: '0242123456', description: 'Settle TelOne ADSL, Fibre, or landline invoice.' },
  { id: 'nyaradzo-life', name: 'Nyaradzo Funeral Policy', category: 'INSURANCE', account_label: 'Policy Number', sample_account: 'NYR-448291', description: 'Monthly policy premium payment.' },
  { id: 'dstv-zw', name: 'DStv Zimbabwe Subscription', category: 'TV', account_label: 'Smartcard / IUC Number', sample_account: '7028491023', description: 'Instant DStv bouquet renewal.' },
  { id: 'hot-merchant', name: 'HOT Merchant Till Payment', category: 'MERCHANT', account_label: 'Merchant Till Code', sample_account: 'TILL-88412', description: 'Direct merchant till / retail checkout payment.' },
];

export default function Payments() {
  const [billers, setBillers] = useState(FALLBACK_BILLERS);
  const [billerId, setBillerId] = useState(FALLBACK_BILLERS[0].id);
  const [accountRef, setAccountRef] = useState(FALLBACK_BILLERS[0].sample_account);
  const [amount, setAmount] = useState('5.00');
  const [currency, setCurrency] = useState('USD');
  const [balances, setBalances] = useState({ usd: 0, zwg: 0 });
  const [result, setResult] = useState(null);
  const [errorMsg, setErrorMsg] = useState('');
  const [loading, setLoading] = useState(false);

  const { user } = useAuth();
  const { showToast, triggerGlassShatter, isOnline } = useFeedback();

  const loadData = useCallback(async () => {
    try {
      const [bList, bal] = await Promise.all([getBillers(), getBalances()]);
      if (Array.isArray(bList) && bList.length > 0) {
        setBillers(bList);
      }
      setBalances({
        usd: bal.user_usd_balance ?? bal.usd_balance ?? 0,
        zwg: bal.user_zwg_balance ?? bal.zwg_balance ?? 0,
      });
    } catch {
      // Keep fallback billers visible offline
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const selectedBiller = billers.find((b) => b.id === billerId) || billers[0];

  const handleSelectBiller = (id) => {
    setBillerId(id);
    const next = billers.find((b) => b.id === id);
    if (next?.sample_account) {
      setAccountRef(next.sample_account);
    }
    setResult(null);
    setErrorMsg('');
  };

  const handlePay = async () => {
    setErrorMsg('');
    setResult(null);
    if (!accountRef || accountRef.trim().length < 3) {
      setErrorMsg(`Please enter a valid ${selectedBiller?.account_label || 'account reference'}.`);
      return;
    }
    const amt = parseFloat(amount);
    if (!amt || amt <= 0) {
      setErrorMsg('Please enter a positive payment amount.');
      return;
    }

    const idem = window.crypto?.randomUUID ? window.crypto.randomUUID() : undefined;
    const payload = {
      biller_id: billerId,
      account_reference: accountRef.trim(),
      amount: amt,
      currency,
      idempotency_key: idem,
    };

    setLoading(true);
    try {
      if (!isOnline) {
        const queued = await enqueueDeviceOfflineTx('PAYMENT', '/api/app/payments/pay', payload, {
          target: accountRef.trim(),
          label: selectedBiller?.name || billerId,
        });
        setResult(queued);
        showToast('Payment encrypted & queued on device');
        return;
      }

      const res = await makePayment(billerId, accountRef.trim(), amt, currency, idem);
      if (res.success) {
        setResult(res);
        if (!res.offline_queued) {
          triggerGlassShatter();
        }
        loadData();
      } else {
        setErrorMsg(res.error || res.detail || 'Payment failed');
      }
    } catch (err) {
      if (err?.isOffline) {
        const queued = await enqueueDeviceOfflineTx('PAYMENT', '/api/app/payments/pay', payload, {
          target: accountRef.trim(),
          label: selectedBiller?.name || billerId,
        });
        setResult(queued);
        showToast('No connection — payment encrypted on device');
      } else {
        setErrorMsg(err.message || 'Payment failed');
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <AppShell>
      <section className="stock-card">
        <div className="stock-title">
          <span>Wallet Balance for Payments</span>
          <span style={{ color: 'var(--success)', fontWeight: '700' }}>● Ready</span>
        </div>
        <div className="stock-balances-row">
          <div className="balance-item">
            <div className="balance-label">USD BALANCE</div>
            <div className="balance-val usd">${balances.usd.toFixed(2)}</div>
          </div>
          <div className="balance-item">
            <div className="balance-label">ZWG BALANCE</div>
            <div className="balance-val zwg">{balances.zwg.toFixed(2)} ZWG</div>
          </div>
        </div>
      </section>

      <div className="card-section">
        <div className="section-title">
          <span>💸 Bill &amp; Merchant Payments</span>
          <span style={{ color: 'var(--secondary)', fontSize: '11px', fontWeight: '700' }}>HOT Pay</span>
        </div>

        <div className="input-group">
          <label className="input-label">Select Biller / Merchant</label>
          <select
            className="text-input"
            value={billerId}
            onChange={(e) => handleSelectBiller(e.target.value)}
          >
            {billers.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name} ({b.category})
              </option>
            ))}
          </select>
          {selectedBiller && (
            <div className="helper-sub" style={{ marginTop: '4px' }}>
              {selectedBiller.description}
            </div>
          )}
        </div>

        <div className="input-group">
          <label className="input-label">{selectedBiller?.account_label || 'Account Reference'}</label>
          <input
            type="text"
            className="text-input"
            placeholder={`e.g. ${selectedBiller?.sample_account || '104829301'}`}
            value={accountRef}
            onChange={(e) => setAccountRef(e.target.value)}
          />
        </div>

        <div className="input-group">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
            <label className="input-label" style={{ marginBottom: 0 }}>Payment Amount ({currency})</label>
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
          <div style={{ display: 'flex', gap: '8px', marginBottom: '8px' }}>
            {[5, 10, 20, 50].map((amt) => (
              <button
                key={amt}
                type="button"
                onClick={() => setAmount(String(amt))}
                style={{
                  flex: 1,
                  padding: '8px',
                  borderRadius: '8px',
                  border: Number(amount) === amt ? '1px solid var(--primary)' : '1px solid var(--input-border)',
                  background: Number(amount) === amt ? 'var(--primary)' : 'var(--surface-input)',
                  color: Number(amount) === amt ? '#fff' : 'var(--text-main)',
                  fontWeight: '700',
                  fontSize: '12px',
                  cursor: 'pointer',
                }}
              >
                {currency === 'USD' ? `$${amt}` : `${amt} ZWG`}
              </button>
            ))}
          </div>
          <input
            type="number"
            className="text-input"
            value={amount}
            min="0.5"
            step="0.5"
            onChange={(e) => setAmount(e.target.value)}
          />
        </div>

        <button className="btn-primary" onClick={handlePay} disabled={loading}>
          {loading ? 'Processing...' : '💸 Make Payment'}
        </button>

        {errorMsg && (
          <div style={{ color: 'var(--danger)', fontSize: '12px', fontWeight: '700', marginTop: '10px' }}>
            ✕ {errorMsg}
          </div>
        )}

        {result && (
          <div
            style={{
              marginTop: '12px',
              padding: '12px',
              borderRadius: '10px',
              background: result.offline_queued ? 'rgba(255,149,0,0.14)' : 'rgba(52,199,89,0.14)',
              border: `1px solid ${result.offline_queued ? 'var(--warning)' : 'var(--success)'}`,
            }}
          >
            <div style={{ color: result.offline_queued ? 'var(--warning)' : 'var(--success)', fontWeight: '700', fontSize: '13px' }}>
              {result.offline_queued
                ? '🔒 Offline Encrypted & Queued'
                : user?.simulated_mode === false
                ? '✓ Payment Successful'
                : '✓ Payment Successful (Demo)'}
            </div>
            <div style={{ fontSize: '12px', marginTop: '4px' }}>{result.message}</div>
            {result.receipt_code && (
              <div style={{ fontFamily: 'monospace', fontSize: '13px', fontWeight: '800', marginTop: '6px' }}>
                Receipt: {result.receipt_code}
              </div>
            )}
            {result.reference && (
              <div className="helper-sub" style={{ marginTop: '4px' }}>
                Ref: {result.reference}
              </div>
            )}
            {(result.ussd_code || result.sms_info) && (
              <div className="ussd-fallback-box" style={{ marginTop: '8px' }}>
                {result.ussd_code && (
                  <div>
                    <strong>USSD Zero-Data Dial:</strong>{' '}
                    <a href={`tel:${encodeURIComponent(result.ussd_code)}`} style={{ color: 'var(--secondary)', fontWeight: '700' }}>
                      {result.ussd_code}
                    </a>
                  </div>
                )}
                {result.sms_info && (
                  <div style={{ marginTop: '4px' }}>
                    <strong>SMS Fallback ({result.sms_info.recipient}):</strong>{' '}
                    <a href={result.sms_info.sms_uri} style={{ color: 'var(--secondary)', fontWeight: '700' }}>
                      Send SMS
                    </a>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </AppShell>
  );
}
