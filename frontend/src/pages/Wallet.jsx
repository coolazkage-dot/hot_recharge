import React, { useState, useEffect, useCallback } from 'react';
import AppShell from '../components/Layout/AppShell';
import { getBalances, depositFunds, getWalletTokens } from '../api/wallet';
import { useFeedback } from '../context/ToastContext';

export default function Wallet() {
  const [balances, setBalances] = useState({ usd: 0, zwg: 0, stockUsd: 0, stockZwg: 0, stockBalances: [] });
  const [tokens, setTokens] = useState([]);
  const [depositAmount, setDepositAmount] = useState('10.00');
  const [depositCurrency, setDepositCurrency] = useState('USD');
  const [depositMsg, setDepositMsg] = useState(null);
  const [loading, setLoading] = useState(false);

  const { showToast } = useFeedback();

  const loadData = useCallback(async () => {
    try {
      const [bal, tks] = await Promise.all([getBalances(), getWalletTokens()]);
      setBalances({
        usd: bal.user_usd_balance ?? bal.usd_balance ?? 0.0,
        zwg: bal.user_zwg_balance ?? bal.zwg_balance ?? 0.0,
        stockUsd: bal.usd_balance ?? 0.0,
        stockZwg: bal.zwg_balance ?? 0.0,
        stockBalances: Array.isArray(bal.stock_balances) ? bal.stock_balances : [],
      });
      setTokens(tks || []);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleDeposit = async () => {
    const amt = parseFloat(depositAmount);
    if (!amt || amt <= 0) {
      setDepositMsg({ type: 'error', text: 'Please enter a positive amount.' });
      return;
    }
    setLoading(true);
    setDepositMsg(null);
    try {
      const res = await depositFunds(amt, depositCurrency);
      if (res.success) {
        setDepositMsg({ type: 'success', text: res.message });
        showToast(`Credited ${depositCurrency} ${amt.toFixed(2)} (Demo Sandbox)`);
        loadData();
      } else {
        setDepositMsg({ type: 'error', text: res.detail || 'Deposit failed' });
      }
    } catch (err) {
      setDepositMsg({ type: 'error', text: err.message });
    } finally {
      setLoading(false);
    }
  };

  const copyToClipboard = (token) => {
    navigator.clipboard
      .writeText(token)
      .then(() => showToast('Token copied to clipboard!'))
      .catch(() => showToast(`Token: ${token}`));
  };

  const shareWhatsApp = (item) => {
    const text = encodeURIComponent(
      `*HOT Recharge Receipt*\nTarget: ${item.target}\nAmount: ${item.amount}\nToken/PIN: ${item.token_or_pin}\n_Powered by HOT Recharge_`
    );
    window.open(`https://wa.me/?text=${text}`, '_blank', 'noopener,noreferrer');
  };

  return (
    <AppShell>
      <section className="stock-card">
        <div className="stock-title">
          <span>Available Wallet Funds</span>
          <span style={{ color: '#34C759', fontWeight: '700' }}>● Active</span>
        </div>
        <div className="stock-balances-row">
          <div className="balance-item">
            <div className="balance-label">WALLET USD</div>
            <div className="balance-val usd">${balances.usd.toFixed(2)}</div>
          </div>
          <div className="balance-item">
            <div className="balance-label">WALLET ZWG</div>
            <div className="balance-val zwg">{balances.zwg.toFixed(2)} ZWG</div>
          </div>
        </div>
      </section>

      <div className="card-section">
        <div className="section-title">
          <span>📊 HOT v3 Provider Stock Balances</span>
          <span style={{ fontSize: '10px', color: 'var(--success)', fontWeight: '700' }}>All Networks</span>
        </div>
        <div className="stock-balances-row" style={{ marginBottom: '10px' }}>
          <div className="balance-item">
            <div className="balance-label">PROVIDER USD STOCK</div>
            <div className="balance-val usd">${balances.stockUsd.toFixed(2)}</div>
          </div>
          <div className="balance-item">
            <div className="balance-label">PROVIDER ZWG STOCK</div>
            <div className="balance-val zwg">{balances.stockZwg.toFixed(2)} ZWG</div>
          </div>
        </div>
        {balances.stockBalances.length > 0 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
            {balances.stockBalances.map((sb) => (
              <div
                key={sb.label}
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  fontSize: '12px',
                  padding: '8px 10px',
                  background: 'var(--surface-input)',
                  borderRadius: '8px',
                  border: '1px solid var(--card-border)',
                }}
              >
                <div>
                  <strong style={{ color: 'var(--text-main)' }}>{sb.label}</strong>
                  <div className="helper-sub">{sb.networks}</div>
                </div>
                <strong style={{ color: sb.currency === 'USD' ? 'var(--success)' : 'var(--zesa)' }}>
                  {sb.currency === 'USD' ? `$${Number(sb.balance).toFixed(2)}` : `${Number(sb.balance).toFixed(2)} ZWG`}
                </strong>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="card-section">
        <div className="section-title">
          <span>💼 Simulated Wallet Deposit</span>
          <span className="demo-pill">DEMO SANDBOX</span>
        </div>
        <p className="helper-text">
          Top up your sandbox wallet balance for testing airtime, bundles, and ZESA purchases.
        </p>
        <div style={{ display: 'flex', gap: '8px' }}>
          <input
            type="number"
            className="text-input"
            placeholder="Amount"
            min="0.01"
            step="0.01"
            value={depositAmount}
            onChange={(e) => setDepositAmount(e.target.value)}
          />
          <select
            className="text-input"
            style={{ width: '90px' }}
            value={depositCurrency}
            onChange={(e) => setDepositCurrency(e.target.value)}
          >
            <option value="USD">USD</option>
            <option value="ZWG">ZWG</option>
          </select>
          <button
            type="button"
            className="btn-primary"
            style={{ width: 'auto', padding: '0 16px' }}
            onClick={handleDeposit}
            disabled={loading}
          >
            {loading ? '...' : 'Deposit'}
          </button>
        </div>
        {depositMsg && (
          <div
            style={{
              marginTop: '8px',
              fontSize: '12px',
              fontWeight: '700',
              color: depositMsg.type === 'success' ? 'var(--success)' : 'var(--danger)',
            }}
          >
            {depositMsg.text}
          </div>
        )}
      </div>

      <div className="card-section">
        <div className="section-title">
          <span>💼 Token &amp; PIN Vault</span>
          <span style={{ fontSize: '11px', color: 'var(--zesa)' }}>Offline Safe</span>
        </div>
        <p className="helper-text">
          Saved 20-digit ZESA tokens and airtime vouchers with 1-tap copy and WhatsApp sharing.
        </p>

        {tokens.length === 0 ? (
          <div className="empty-state">No saved tokens in wallet yet</div>
        ) : (
          tokens.map((item) => (
            <div
              key={item.id || `${item.category}-${item.token_or_pin}`}
              style={{
                background: 'var(--surface-input)',
                border: '1px solid var(--card-border)',
                borderLeft: '4px solid var(--zesa)',
                borderRadius: '10px',
                padding: '12px',
                marginBottom: '10px',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '4px' }}>
                <strong style={{ color: 'var(--zesa)', fontSize: '12px' }}>
                  {item.category} • {item.target}
                </strong>
                <span style={{ fontSize: '12px', fontWeight: '700', color: 'var(--text-main)' }}>{item.amount}</span>
              </div>
              <div
                style={{
                  fontFamily: 'monospace',
                  fontSize: '15px',
                  fontWeight: '900',
                  color: 'var(--token-color)',
                  background: 'var(--token-bg)',
                  padding: '8px',
                  borderRadius: '6px',
                  marginBottom: '8px',
                  wordBreak: 'break-all',
                }}
              >
                {item.token_or_pin}
              </div>
              <div style={{ display: 'flex', gap: '8px' }}>
                <button
                  type="button"
                  className="btn-secondary"
                  style={{ fontSize: '11px', padding: '5px 10px' }}
                  onClick={() => copyToClipboard(item.token_or_pin)}
                >
                  📋 Copy
                </button>
                <button
                  type="button"
                  className="btn-secondary"
                  style={{ fontSize: '11px', padding: '5px 10px' }}
                  onClick={() => shareWhatsApp(item)}
                >
                  💬 WhatsApp
                </button>
              </div>
            </div>
          ))
        )}
      </div>
    </AppShell>
  );
}
