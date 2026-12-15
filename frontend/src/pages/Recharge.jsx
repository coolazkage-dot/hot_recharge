import React, { useState, useEffect, useCallback } from 'react';
import AppShell from '../components/Layout/AppShell';
import { getBalances } from '../api/wallet';
import { getBundles, rechargeAirtime, rechargeBundle, redeemVoucher } from '../api/recharge';
import { useAuth } from '../context/AuthContext';
import { useFeedback } from '../context/ToastContext';
import { enqueueDeviceOfflineTx } from '../services/offlineVault';

function detectCarrier(val) {
  let clean = val.trim().replace(/[\s-]+/g, '');
  if (clean.startsWith('+263')) clean = '0' + clean.slice(4);
  if (clean.startsWith('077') || clean.startsWith('078')) return 'ECONET';
  if (clean.startsWith('071')) return 'NETONE';
  if (clean.startsWith('073')) return 'TELECEL';
  if (
    clean.startsWith('024') ||
    clean.startsWith('029') ||
    clean.startsWith('08677')
  ) {
    return 'TELONE';
  }
  return 'UNKNOWN';
}

export default function Recharge() {
  const [balances, setBalances] = useState({ usd: 0, zwg: 0 });
  const [phone, setPhone] = useState('0771234567');
  const [amount, setAmount] = useState(1.0);
  const [currency, setCurrency] = useState('USD');
  const [carrier, setCarrier] = useState('ECONET');
  const [bundles, setBundles] = useState([]);
  const [voucherCode, setVoucherCode] = useState('');
  const [rechargeMsg, setRechargeMsg] = useState(null);
  const [voucherMsg, setVoucherMsg] = useState(null);
  const [loading, setLoading] = useState(false);

  const { user } = useAuth();
  const { showToast, triggerGlassShatter, isOnline } = useFeedback();

  const loadData = useCallback(async () => {
    try {
      const [data, bData] = await Promise.all([getBalances(), getBundles()]);
      setBalances({
        usd: data.user_usd_balance ?? data.usd_balance ?? 0.0,
        zwg: data.user_zwg_balance ?? data.zwg_balance ?? 0.0,
      });
      setBundles(bData || []);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handlePhoneChange = (val) => {
    setPhone(val);
    setCarrier(detectCarrier(val));
  };

  const handleRecharge = async () => {
    if (!phone || phone.trim().length < 9) {
      showToast('Please enter a valid Zimbabwe mobile number');
      return;
    }
    const idem = window.crypto?.randomUUID ? window.crypto.randomUUID() : undefined;
    const payload = { phone_number: phone.trim(), amount: Number(amount), currency, idempotency_key: idem };
    setLoading(true);
    setRechargeMsg(null);
    try {
      if (!isOnline) {
        const queued = await enqueueDeviceOfflineTx('AIRTIME', '/api/app/recharge/airtime', payload, {
          target: phone.trim(),
          label: `${carrier} Airtime`,
        });
        setRechargeMsg({
          type: 'offline',
          text: queued.message,
          ref: queued.reference,
          ussd: queued.ussd_code,
          sms: queued.sms_info,
        });
        return;
      }

      const res = await rechargeAirtime(phone.trim(), Number(amount), currency, idem);
      if (res.offline_queued) {
        setRechargeMsg({
          type: 'offline',
          text: res.message,
          ref: res.reference,
          ussd: res.ussd_code,
          sms: res.sms_info,
        });
      } else if (res.success) {
        setRechargeMsg({
          type: 'success',
          text: res.message,
          pin: res.pin,
          ref: res.reference,
          ussd: res.ussd_code,
          sms: res.sms_info,
        });
        loadData();
      } else {
        setRechargeMsg({ type: 'error', text: res.error || 'Recharge failed' });
      }
    } catch (err) {
      if (err?.isOffline) {
        const queued = await enqueueDeviceOfflineTx('AIRTIME', '/api/app/recharge/airtime', payload, {
          target: phone.trim(),
          label: `${carrier} Airtime`,
        });
        setRechargeMsg({
          type: 'offline',
          text: queued.message,
          ref: queued.reference,
          ussd: queued.ussd_code,
          sms: queued.sms_info,
        });
      } else {
        setRechargeMsg({ type: 'error', text: err.message || 'Recharge request failed' });
      }
    } finally {
      setLoading(false);
    }
  };

  const handleBuyBundle = async (bundleId) => {
    if (!phone || phone.trim().length < 9) {
      showToast('Please enter a valid mobile number first');
      return;
    }
    const idem = window.crypto?.randomUUID ? window.crypto.randomUUID() : undefined;
    const selectedB = bundles.find((b) => b.id === bundleId);
    const estAmt = selectedB ? (currency === 'USD' ? selectedB.price_usd : selectedB.price_zwg) : Number(amount);
    const payload = { phone_number: phone.trim(), bundle_id: bundleId, currency, amount: estAmt, idempotency_key: idem };
    setLoading(true);
    setRechargeMsg(null);
    try {
      if (!isOnline) {
        const queued = await enqueueDeviceOfflineTx('BUNDLE', '/api/app/recharge/bundle', payload, {
          target: phone.trim(),
          label: selectedB?.title || bundleId,
        });
        setRechargeMsg({ type: 'offline', text: queued.message, ref: queued.reference, ussd: queued.ussd_code, sms: queued.sms_info });
        return;
      }

      const res = await rechargeBundle(phone.trim(), bundleId, currency, idem);
      if (res.offline_queued) {
        setRechargeMsg({ type: 'offline', text: res.message, ref: res.reference, ussd: res.ussd_code, sms: res.sms_info });
      } else if (res.success) {
        setRechargeMsg({ type: 'success', text: res.message, ref: res.reference, ussd: res.ussd_code, sms: res.sms_info });
        loadData();
      } else {
        setRechargeMsg({ type: 'error', text: res.error || 'Bundle activation failed' });
      }
    } catch (err) {
      if (err?.isOffline) {
        const queued = await enqueueDeviceOfflineTx('BUNDLE', '/api/app/recharge/bundle', payload, {
          target: phone.trim(),
          label: selectedB?.title || bundleId,
        });
        setRechargeMsg({ type: 'offline', text: queued.message, ref: queued.reference, ussd: queued.ussd_code, sms: queued.sms_info });
      } else {
        setRechargeMsg({ type: 'error', text: err.message || 'Bundle request failed' });
      }
    } finally {
      setLoading(false);
    }
  };

  const handleRedeemVoucher = async () => {
    if (!voucherCode.trim()) {
      showToast('Enter a voucher code');
      return;
    }
    setVoucherMsg(null);
    try {
      const res = await redeemVoucher(voucherCode.trim());
      if (res.success) {
        setVoucherMsg({ type: 'success', text: res.message });
        setVoucherCode('');
        triggerGlassShatter();
        showToast(`Redeemed ${res.currency} ${Number(res.amount).toFixed(2)}!`);
        loadData();
      } else {
        setVoucherMsg({ type: 'error', text: res.error || 'Failed to redeem voucher' });
      }
    } catch (err) {
      setVoucherMsg({ type: 'error', text: err.message });
    }
  };

  const visibleBundles = carrier === 'UNKNOWN' ? bundles : bundles.filter((b) => b.network === carrier);

  return (
    <AppShell>
      <section className="stock-card">
        <div className="stock-title">
          <span>Personal Wallet Balance</span>
          <span style={{ color: 'var(--success)', fontWeight: '700' }}>● Verified</span>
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
          <span>📱 Recharge Airtime &amp; Bundles</span>
          <span
            style={{
              fontSize: '10px',
              fontWeight: '700',
              padding: '3px 8px',
              borderRadius: '12px',
              background:
                carrier === 'ECONET'
                  ? 'var(--econet)'
                  : carrier === 'NETONE'
                  ? 'var(--netone)'
                  : carrier === 'TELECEL'
                  ? 'var(--telecel)'
                  : carrier === 'TELONE'
                  ? '#8B5CF6'
                  : '#64748B',
              color: '#fff',
            }}
          >
            {carrier}
          </span>
        </div>

        <div className="input-group">
          <label className="input-label">Mobile Number</label>
          <input
            type="tel"
            className="text-input"
            placeholder="e.g. 0771234567"
            value={phone}
            onChange={(e) => handlePhoneChange(e.target.value)}
          />
        </div>

        <div className="input-group">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
            <label className="input-label" style={{ marginBottom: 0 }}>Currency &amp; Amount</label>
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
            {[1, 2, 5, 10].map((amt) => (
              <button
                key={amt}
                type="button"
                onClick={() => setAmount(amt)}
                style={{
                  flex: 1,
                  padding: '8px',
                  borderRadius: '8px',
                  border: Number(amount) === amt ? '1px solid var(--primary)' : '1px solid var(--input-border)',
                  background: Number(amount) === amt ? 'var(--primary)' : 'var(--surface-input)',
                  color: Number(amount) === amt ? '#fff' : 'var(--text-main)',
                  textAlign: 'center',
                  cursor: 'pointer',
                  fontWeight: '700',
                  fontSize: '13px',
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

        <button className="btn-primary" onClick={handleRecharge} disabled={loading}>
          {loading ? 'Processing...' : '⚡ Recharge Now'}
        </button>

        {rechargeMsg && (
          <div
            style={{
              marginTop: '12px',
              padding: '12px',
              borderRadius: '10px',
              background:
                rechargeMsg.type === 'success'
                  ? 'rgba(52,199,89,0.14)'
                  : rechargeMsg.type === 'offline'
                  ? 'rgba(255,149,0,0.14)'
                  : 'rgba(255,59,48,0.14)',
              border: `1px solid ${
                rechargeMsg.type === 'success'
                  ? 'var(--success)'
                  : rechargeMsg.type === 'offline'
                  ? 'var(--warning)'
                  : 'var(--danger)'
              }`,
            }}
          >
            <div
              style={{
                color:
                  rechargeMsg.type === 'success'
                    ? 'var(--success)'
                    : rechargeMsg.type === 'offline'
                    ? 'var(--warning)'
                    : 'var(--danger)',
                fontWeight: '700',
                fontSize: '13px',
              }}
            >
              {rechargeMsg.type === 'success'
                ? user?.simulated_mode === false
                  ? '✓ Transaction Successful'
                  : '✓ Transaction Successful (Simulated Demo)'
                : rechargeMsg.type === 'offline'
                ? '🔒 Offline Encrypted & Queued'
                : '✕ Transaction Failed'}
            </div>
            <div style={{ fontSize: '12px', marginTop: '4px' }}>{rechargeMsg.text}</div>
            {rechargeMsg.pin && (
              <div
                style={{
                  fontFamily: 'monospace',
                  fontSize: '16px',
                  fontWeight: '900',
                  color: 'var(--token-color)',
                  background: 'var(--token-bg)',
                  padding: '8px',
                  borderRadius: '6px',
                  marginTop: '6px',
                  textAlign: 'center',
                }}
              >
                <div>PIN: {rechargeMsg.pin}</div>
                <button
                  type="button"
                  className="btn-secondary"
                  style={{ marginTop: '6px', fontSize: '11px', padding: '4px 10px' }}
                  onClick={() => {
                    navigator.clipboard
                      ?.writeText(rechargeMsg.pin)
                      .then(() => showToast('Voucher PIN copied!'))
                      .catch(() => showToast(`PIN: ${rechargeMsg.pin}`));
                  }}
                >
                  📋 Copy PIN
                </button>
              </div>
            )}
            {rechargeMsg.ref && (
              <div className="helper-sub" style={{ marginTop: '4px' }}>
                Ref: {rechargeMsg.ref}
              </div>
            )}
            {(rechargeMsg.ussd || rechargeMsg.sms) && (
              <div className="ussd-fallback-box">
                {rechargeMsg.ussd && (
                  <div>
                    <strong>USSD Zero-Data Dial:</strong>{' '}
                    <a href={`tel:${encodeURIComponent(rechargeMsg.ussd)}`} style={{ color: 'var(--secondary)', fontWeight: '700' }}>
                      {rechargeMsg.ussd}
                    </a>
                  </div>
                )}
                {rechargeMsg.sms && (
                  <div style={{ marginTop: '4px' }}>
                    <strong>SMS ({rechargeMsg.sms.recipient}):</strong>{' '}
                    <a href={rechargeMsg.sms.sms_uri} style={{ color: 'var(--secondary)', fontWeight: '700' }}>
                      {rechargeMsg.sms.body}
                    </a>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Bundles */}
      <div className="card-section">
        <div className="section-title">
          <span>📦 Quick Data &amp; Combo Bundles</span>
          <span style={{ fontSize: '10px', color: 'var(--secondary)', fontWeight: '700' }}>Auto-Filtered</span>
        </div>
        {visibleBundles.length === 0 ? (
          <div className="empty-state">No bundles for {carrier}</div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {visibleBundles.map((b) => (
              <div key={b.id} className="bundle-row">
                <div>
                  <div style={{ fontSize: '12px', fontWeight: '700' }}>{b.title}</div>
                  <div className="helper-sub">
                    {b.data_allowance} • {b.validity}
                  </div>
                </div>
                <button className="btn-secondary" disabled={loading} onClick={() => handleBuyBundle(b.id)}>
                  Buy {currency === 'USD' ? `$${Number(b.price_usd).toFixed(2)}` : `${Number(b.price_zwg).toFixed(2)} ZWG`}
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Voucher Redemption */}
      <div className="card-section">
        <div className="section-title">
          <span>🎟️ Redeem Voucher Code</span>
          <span style={{ fontSize: '10px', color: 'var(--secondary)', fontWeight: '700' }}>Instant Credit</span>
        </div>
        <p className="helper-text">
          Enter a demo voucher code (e.g. <code>HOT-AIR-5USD</code> or <code>HOT-ZWG-50</code>).
        </p>
        <div style={{ display: 'flex', gap: '8px' }}>
          <input
            type="text"
            className="text-input"
            placeholder="e.g. HOT-AIR-5USD"
            value={voucherCode}
            onChange={(e) => setVoucherCode(e.target.value)}
            style={{ textTransform: 'uppercase' }}
          />
          <button className="btn-secondary" onClick={handleRedeemVoucher}>
            Redeem
          </button>
        </div>
        {voucherMsg && (
          <div
            style={{
              marginTop: '8px',
              fontSize: '12px',
              fontWeight: '700',
              color: voucherMsg.type === 'success' ? 'var(--success)' : 'var(--danger)',
            }}
          >
            {voucherMsg.text}
          </div>
        )}
      </div>
    </AppShell>
  );
}
