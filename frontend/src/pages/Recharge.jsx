import React, { useState, useEffect } from 'react';
import AppShell from '../components/Layout/AppShell';
import { getBalances, depositFunds } from '../api/wallet';
import { rechargeAirtime, redeemVoucher } from '../api/recharge';

export default function Recharge() {
  const [balances, setBalances] = useState({ usd: 0, zwg: 0 });
  const [phone, setPhone] = useState('0771234567');
  const [amount, setAmount] = useState(1.0);
  const [carrier, setCarrier] = useState('ECONET');
  const [carrierClass, setCarrierClass] = useState('carrier-econet');
  const [voucherCode, setVoucherCode] = useState('');
  const [rechargeMsg, setRechargeMsg] = useState(null);
  const [voucherMsg, setVoucherMsg] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    loadBalance();
  }, []);

  const loadBalance = async () => {
    try {
      const data = await getBalances();
      setBalances({
        usd: data.user_usd_balance ?? data.usd_balance ?? 0.0,
        zwg: data.user_zwg_balance ?? data.zwg_balance ?? 0.0,
      });
    } catch {
      // ignore
    }
  };

  const handlePhoneChange = (val) => {
    setPhone(val);
    const clean = val.trim().replace(/\s+/g, '');
    if (clean.startsWith('077') || clean.startsWith('078') || clean.startsWith('+26377') || clean.startsWith('+26378')) {
      setCarrier('ECONET');
      setCarrierClass('carrier-econet');
    } else if (clean.startsWith('071') || clean.startsWith('+26371')) {
      setCarrier('NETONE');
      setCarrierClass('carrier-netone');
    } else if (clean.startsWith('073') || clean.startsWith('+26373')) {
      setCarrier('TELECEL');
      setCarrierClass('carrier-telecel');
    } else {
      setCarrier('UNKNOWN');
      setCarrierClass('carrier-unknown');
    }
  };

  const handleRecharge = async () => {
    if (!phone || phone.length < 9) {
      alert('Please enter a valid mobile number');
      return;
    }
    setLoading(true);
    setRechargeMsg(null);
    try {
      const res = await rechargeAirtime(phone, amount, 'USD');
      if (res.success) {
        setRechargeMsg({
          type: 'success',
          text: res.message || `Recharged USD ${amount.toFixed(2)} to ${phone}`,
          pin: res.pin,
          ref: res.reference,
        });
        loadBalance();
      } else {
        setRechargeMsg({ type: 'error', text: res.error || 'Recharge failed' });
      }
    } catch (err) {
      setRechargeMsg({ type: 'error', text: err.message || 'Recharge request failed' });
    } finally {
      setLoading(false);
    }
  };

  const handleRedeemVoucher = async () => {
    if (!voucherCode.trim()) return;
    setVoucherMsg(null);
    try {
      const res = await redeemVoucher(voucherCode.trim());
      if (res.success) {
        setVoucherMsg({ type: 'success', text: res.message });
        setVoucherCode('');
        loadBalance();
      } else {
        setVoucherMsg({ type: 'error', text: res.error || 'Failed to redeem voucher' });
      }
    } catch (err) {
      setVoucherMsg({ type: 'error', text: err.message });
    }
  };

  return (
    <AppShell>
      {/* Wallet Balance Card */}
      <section className="stock-card">
        <div className="stock-title">
          <span>Personal Wallet Balance</span>
          <span style={{ color: '#34C759', fontWeight: '700' }}>● Live Sync</span>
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

      {/* Airtime Section */}
      <div className="card-section">
        <div className="section-title">
          <span>📱 Recharge Airtime & Bundles</span>
          <span style={{
            fontSize: '11px',
            fontWeight: '700',
            padding: '3px 8px',
            borderRadius: '12px',
            background: carrier === 'ECONET' ? '#0056B3' : carrier === 'NETONE' ? '#E65100' : '#444',
            color: '#fff'
          }}>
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
          <label className="input-label">Select Amount (USD)</label>
          <div style={{ display: 'flex', gap: '8px', marginBottom: '8px' }}>
            {[1, 2, 5, 10].map((amt) => (
              <div
                key={amt}
                onClick={() => setAmount(amt)}
                style={{
                  flex: 1,
                  padding: '8px',
                  borderRadius: '8px',
                  border: amount === amt ? '1px solid #FF3B30' : '1px solid #333344',
                  background: amount === amt ? '#FF3B30' : '#111117',
                  color: 'white',
                  textAlign: 'center',
                  cursor: 'pointer',
                  fontWeight: '700',
                  fontSize: '13px',
                }}
              >
                ${amt}.00
              </div>
            ))}
          </div>
        </div>

        <button className="btn-primary" onClick={handleRecharge} disabled={loading}>
          {loading ? 'Processing...' : '⚡ Recharge Now'}
        </button>

        {rechargeMsg && (
          <div style={{
            marginTop: '12px',
            padding: '12px',
            borderRadius: '10px',
            background: rechargeMsg.type === 'success' ? 'rgba(52,199,89,0.15)' : 'rgba(255,59,48,0.15)',
            border: rechargeMsg.type === 'success' ? '1px solid #34C759' : '1px solid #FF3B30',
          }}>
            <div style={{ color: rechargeMsg.type === 'success' ? '#34C759' : '#FF3B30', fontWeight: '700', fontSize: '13px' }}>
              {rechargeMsg.type === 'success' ? '✓ Recharge Successful!' : '✕ Recharge Failed'}
            </div>
            <div style={{ fontSize: '12px', color: '#FFF', marginTop: '4px' }}>{rechargeMsg.text}</div>
            {rechargeMsg.pin && (
              <div style={{
                fontFamily: 'monospace',
                fontSize: '16px',
                fontWeight: '900',
                color: '#FFD60A',
                background: '#0B0B10',
                padding: '8px',
                borderRadius: '6px',
                marginTop: '6px',
                textAlign: 'center',
              }}>
                PIN: {rechargeMsg.pin}
              </div>
            )}
            {rechargeMsg.ref && (
              <div style={{ fontSize: '10px', color: '#888', marginTop: '4px' }}>
                Ref: {rechargeMsg.ref} • Mined to Blockchain
              </div>
            )}
          </div>
        )}
      </div>

      {/* Voucher Code Redemption */}
      <div className="card-section">
        <div className="section-title">
          <span>🎟️ Redeem Voucher Code</span>
          <span style={{ fontSize: '10px', color: '#FF9500', fontWeight: '700' }}>Instant Credit</span>
        </div>
        <p style={{ fontSize: '11px', color: '#8E8E93', marginBottom: '10px' }}>
          Enter a voucher code (e.g. <code>HOT-AIR-5USD</code> or <code>HOT-ZWG-50</code>).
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
          <div style={{
            marginTop: '8px',
            fontSize: '12px',
            fontWeight: '700',
            color: voucherMsg.type === 'success' ? '#34C759' : '#FF3B30'
          }}>
            {voucherMsg.text}
          </div>
        )}
      </div>
    </AppShell>
  );
}
