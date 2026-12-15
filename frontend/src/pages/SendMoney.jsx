import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import AppShell from '../components/Layout/AppShell';
import HotVaultPanel from '../components/Transfers/HotVaultModal';
import { getBalances } from '../api/wallet';
import {
  getPaymentRequest,
  lookupRecipient,
  payPaymentRequest,
  quoteTransfer,
  sendMoney,
} from '../api/transfers';
import { pickDeviceContacts } from '../services/nativeBridge';
import { useAuth } from '../context/AuthContext';
import { useFeedback } from '../context/ToastContext';

const RECENT_KEY = 'hot_recent_p2p_recipients';
const QUICK_AMOUNTS_USD = ['2', '5', '10', '20', '50'];
const QUICK_AMOUNTS_ZWG = ['50', '100', '250', '500', '1000'];

function loadRecentRecipients() {
  try {
    const raw = window.localStorage.getItem(RECENT_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.slice(0, 5) : [];
  } catch {
    return [];
  }
}

function saveRecentRecipient(recip) {
  if (!recip?.hot_account_id) return;
  try {
    const prev = loadRecentRecipients().filter((r) => r.hot_account_id !== recip.hot_account_id);
    const next = [
      {
        hot_account_id: recip.hot_account_id,
        full_name: recip.full_name,
        masked_phone: recip.masked_phone,
      },
      ...prev,
    ].slice(0, 5);
    window.localStorage.setItem(RECENT_KEY, JSON.stringify(next));
  } catch {
    // ignore
  }
}

export default function SendMoney() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const requestIdParam = searchParams.get('request');
  const toParam = searchParams.get('to');

  // Steps: RECIPIENT | AMOUNT | REVIEW | VAULT | PROCESSING | RECEIPT | FAILED
  const [step, setStep] = useState('RECIPIENT');

  const [query, setQuery] = useState('');
  const [lookingUp, setLookingUp] = useState(false);
  const [recipient, setRecipient] = useState(null);
  const [isSelf, setIsSelf] = useState(false);
  const [recentRecipients, setRecentRecipients] = useState(loadRecentRecipients);

  const [contactsModalOpen, setContactsModalOpen] = useState(false);
  const [contacts, setContacts] = useState([]);
  const [contactSearch, setContactSearch] = useState('');
  const [loadingContacts, setLoadingContacts] = useState(false);

  const [amount, setAmount] = useState('5.00');
  const [currency, setCurrency] = useState('USD');
  const [description, setDescription] = useState('');
  const [quote, setQuote] = useState(null);
  const [balances, setBalances] = useState({ usd: 0, zwg: 0 });

  const [activeRequest, setActiveRequest] = useState(null);
  const [receipt, setReceipt] = useState(null);
  const [failureInfo, setFailureInfo] = useState(null);
  const [errorMsg, setErrorMsg] = useState('');

  const { user } = useAuth();
  const { showToast, triggerGlassShatter } = useFeedback();

  const loadBalances = useCallback(async () => {
    try {
      const bal = await getBalances();
      setBalances({
        usd: bal.user_usd_balance ?? bal.usd_balance ?? 0,
        zwg: bal.user_zwg_balance ?? bal.zwg_balance ?? 0,
      });
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadBalances();
  }, [loadBalances]);

  const performLookup = useCallback(async (searchValue, advanceToAmount = false) => {
    const q = (searchValue || '').trim();
    if (!q) {
      setErrorMsg('Enter a mobile number, HOT Account ID, or username.');
      return;
    }
    setErrorMsg('');
    setLookingUp(true);
    try {
      const res = await lookupRecipient(q);
      if (res.found) {
        setRecipient(res.recipient);
        setIsSelf(Boolean(res.is_self));
        if (res.is_self) {
          setErrorMsg('You cannot transfer money to your own account.');
        } else if (advanceToAmount) {
          setStep('AMOUNT');
        }
      }
    } catch (err) {
      setRecipient(null);
      setErrorMsg(err.message || 'Recipient not found on HOT Recharge.');
    } finally {
      setLookingUp(false);
    }
  }, []);

  // Pre-fill from ?to=<hot_account_id> (Personal Account QR)
  useEffect(() => {
    if (toParam && !requestIdParam) {
      setQuery(toParam);
      performLookup(toParam, false);
    }
  }, [toParam, requestIdParam, performLookup]);

  // Pre-fill from ?request=<REQ-...> (Payment Request QR / Link)
  useEffect(() => {
    if (!requestIdParam) {
      setActiveRequest(null);
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const res = await getPaymentRequest(requestIdParam);
        if (cancelled) return;
        const req = res.request;
        setActiveRequest(req);
        setRecipient(req.requester);
        setIsSelf(Boolean(req.is_own_request));
        setAmount(String(req.amount));
        setCurrency(req.currency);
        setDescription(req.description || '');
        if (req.status === 'PENDING' && !req.is_own_request) {
          setStep('REVIEW');
        } else {
          setErrorMsg(
            req.is_own_request
              ? 'You cannot pay your own payment request.'
              : `This payment request is ${req.status.toLowerCase()}.`
          );
        }
      } catch (err) {
        if (!cancelled) setErrorMsg(err.message || 'Payment request not found.');
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [requestIdParam]);

  // Live fee & limit quote
  useEffect(() => {
    const num = parseFloat(amount);
    if (!num || num <= 0) {
      setQuote(null);
      return;
    }
    const timer = setTimeout(async () => {
      try {
        const q = await quoteTransfer(num, currency);
        setQuote(q);
      } catch {
        setQuote(null);
      }
    }, 200);
    return () => clearTimeout(timer);
  }, [amount, currency]);

  const handleOpenContacts = async () => {
    setErrorMsg('');
    setLoadingContacts(true);
    try {
      const res = await pickDeviceContacts();
      if (!res.supported) {
        showToast('Contact picker is available on Android or supported mobile browsers. Enter number manually.');
        return;
      }
      if (res.permission === 'denied') {
        setErrorMsg('Contacts permission was denied. Please enter the recipient mobile number manually.');
        return;
      }
      if (res.contacts.length === 1) {
        const picked = res.contacts[0];
        setQuery(picked.phone);
        await performLookup(picked.phone, false);
        return;
      }
      setContacts(res.contacts);
      setContactSearch('');
      setContactsModalOpen(true);
    } catch (err) {
      setErrorMsg(err.message || 'Unable to access contacts.');
    } finally {
      setLoadingContacts(false);
    }
  };

  const handleSelectContact = async (c) => {
    setContactsModalOpen(false);
    setQuery(c.phone);
    await performLookup(c.phone, false);
  };

  const handleProceedToAmount = () => {
    setErrorMsg('');
    if (!recipient) {
      setErrorMsg('Please verify a recipient before continuing.');
      return;
    }
    if (isSelf) {
      setErrorMsg('You cannot transfer money to your own account.');
      return;
    }
    setStep('AMOUNT');
  };

  const handleProceedToReview = () => {
    setErrorMsg('');
    const num = parseFloat(amount);
    if (!num || num <= 0) {
      setErrorMsg('Enter a valid positive amount.');
      return;
    }
    if (quote && !quote.sufficient_balance) {
      setErrorMsg(`Insufficient ${currency} balance (need ${currency} ${quote.total_debit.toFixed(2)} including fee).`);
      return;
    }
    if (quote && !quote.within_daily_limit) {
      setErrorMsg(`Exceeds remaining 24h limit (${currency} ${quote.remaining_daily_limit.toFixed(2)}).`);
      return;
    }
    setStep('REVIEW');
  };

  const handleVaultAuthorize = async (vaultProof) => {
    setErrorMsg('');
    setFailureInfo(null);
    setStep('PROCESSING');

    const idem = window.crypto?.randomUUID ? window.crypto.randomUUID() : `p2p-${Date.now()}`;
    try {
      let res;
      if (activeRequest) {
        res = await payPaymentRequest(activeRequest.request_id, {
          ...vaultProof,
          idempotency_key: idem,
        });
      } else {
        res = await sendMoney({
          recipient_query: recipient.hot_account_id,
          amount: parseFloat(amount),
          currency,
          description: description.trim(),
          ...vaultProof,
          idempotency_key: idem,
        });
      }

      if (res?.success && res?.receipt) {
        saveRecentRecipient(recipient);
        setRecentRecipients(loadRecentRecipients());
        setReceipt(res.receipt);
        setStep('RECEIPT');
        triggerGlassShatter();
        showToast('Money sent successfully!');
        loadBalances();
      } else {
        setFailureInfo({
          status: 'FAILED',
          reason: res?.detail || 'The transfer could not be completed.',
        });
        setStep('FAILED');
      }
    } catch (err) {
      setFailureInfo({
        status: 'FAILED',
        reason: err.message || 'Transfer authorization or processing failed.',
      });
      setStep('FAILED');
    }
  };

  const handleDownloadReceipt = () => {
    if (!receipt) return;
    const html = `<!doctype html>
<html><head><meta charset="utf-8"><title>HOT Recharge Receipt ${receipt.reference}</title>
<style>body{font-family:system-ui,sans-serif;background:#f5f7fa;padding:24px;color:#111}
.card{max-width:440px;margin:0 auto;background:#fff;border-radius:16px;padding:24px;box-shadow:0 6px 24px rgba(0,0,0,.08)}
.ok{color:#00a859;font-weight:800;font-size:18px;margin-bottom:4px}
.row{display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px solid #eee;font-size:14px}
</style></head><body><div class="card">
<div class="ok">✔ Money Sent Successfully</div>
<div style="font-size:12px;color:#666;margin-bottom:16px">HOT Recharge Digital Receipt</div>
<div class="row"><span>Recipient</span><strong>${receipt.recipient_name}</strong></div>
<div class="row"><span>Account / Mobile</span><strong>${receipt.recipient_masked_phone || receipt.recipient_account_id}</strong></div>
<div class="row"><span>Amount Sent</span><strong>${receipt.currency} ${Number(receipt.amount).toFixed(2)}</strong></div>
<div class="row"><span>Fee</span><strong>${receipt.currency} ${Number(receipt.fee).toFixed(2)}</strong></div>
<div class="row"><span>Total Deducted</span><strong>${receipt.currency} ${Number(receipt.total_debited).toFixed(2)}</strong></div>
<div class="row"><span>Reference</span><strong>${receipt.reference}</strong></div>
<div class="row"><span>Date &amp; Time</span><strong>${new Date(receipt.timestamp).toLocaleString()}</strong></div>
<div class="row" style="border:none"><span>Updated Balance</span><strong>${receipt.currency} ${Number(receipt.currency === 'USD' ? receipt.usd_balance : receipt.zwg_balance).toFixed(2)}</strong></div>
</div></body></html>`;
    const blob = new Blob([html], { type: 'text/html' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `HOT-Receipt-${receipt.reference}.html`;
    a.click();
    URL.revokeObjectURL(url);
    showToast('Receipt downloaded!');
  };

  const handleShareReceipt = async () => {
    if (!receipt) return;
    const text = [
      'HOT Recharge Digital Receipt',
      'Status: Money Sent Successfully',
      `To: ${receipt.recipient_name} (${receipt.recipient_masked_phone || receipt.recipient_account_id})`,
      `Amount: ${receipt.currency} ${Number(receipt.amount).toFixed(2)}`,
      `Fee: ${receipt.currency} ${Number(receipt.fee).toFixed(2)}`,
      `Total Deducted: ${receipt.currency} ${Number(receipt.total_debited).toFixed(2)}`,
      `Reference: ${receipt.reference}`,
      `Date: ${new Date(receipt.timestamp).toLocaleString()}`,
    ].join('\n');

    if (navigator.share) {
      try {
        await navigator.share({ title: `HOT Receipt ${receipt.reference}`, text });
        return;
      } catch {
        // fallback
      }
    }
    try {
      await navigator.clipboard.writeText(text);
      showToast('Receipt copied to clipboard!');
    } catch {
      showToast('Unable to copy receipt.');
    }
  };

  const handleReset = () => {
    setStep('RECIPIENT');
    setReceipt(null);
    setFailureInfo(null);
    setErrorMsg('');
    if (requestIdParam || toParam) {
      setSearchParams({});
      setActiveRequest(null);
      setRecipient(null);
      setQuery('');
    }
  };

  const stepIndex = { RECIPIENT: 1, AMOUNT: 2, REVIEW: 3, VAULT: 4, PROCESSING: 5, RECEIPT: 6, FAILED: 6 }[step] || 1;
  const filteredContacts = contacts.filter(
    (c) =>
      c.name.toLowerCase().includes(contactSearch.toLowerCase()) ||
      c.phone.includes(contactSearch)
  );
  const feeVal = quote?.fee ?? activeRequest?.fee ?? 0;
  const totalDebitVal = quote?.total_debit ?? activeRequest?.total_debit ?? parseFloat(amount || '0');

  return (
    <AppShell>
      {/* Wallet Balance Header */}
      <div className="balance-card" style={{ marginBottom: '12px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <span style={{ fontSize: '11px', fontWeight: 700, color: 'rgba(255,255,255,0.8)', letterSpacing: '0.6px' }}>
            SEND MONEY
          </span>
          <span style={{ fontSize: '11px', color: 'rgba(255,255,255,0.9)', fontWeight: 600 }}>
            Step {Math.min(stepIndex, 6)} of 6
          </span>
        </div>
        <div className="balance-grid" style={{ marginTop: '8px' }}>
          <div className="balance-item">
            <span className="bal-label">USD Wallet</span>
            <span className="bal-val">${Number(balances.usd).toFixed(2)}</span>
          </div>
          <div className="balance-item">
            <span className="bal-label">ZWG Wallet</span>
            <span className="bal-val">ZWG {Number(balances.zwg).toFixed(2)}</span>
          </div>
        </div>
      </div>

      {/* Progress Pills */}
      <div style={{ display: 'flex', gap: '4px', marginBottom: '12px' }}>
        {['Recipient', 'Amount', 'Review', 'Vault', 'Done'].map((lbl, idx) => {
          const active = stepIndex >= idx + 1;
          return (
            <div key={lbl} style={{ flex: 1, textAlign: 'center' }}>
              <div
                style={{
                  height: '4px',
                  borderRadius: '2px',
                  background: active ? 'var(--accent-primary)' : 'var(--card-border)',
                  marginBottom: '4px',
                }}
              />
              <span style={{ fontSize: '10px', fontWeight: active ? 700 : 500, color: active ? 'var(--text-main)' : 'var(--text-muted)' }}>
                {lbl}
              </span>
            </div>
          );
        })}
      </div>

      {errorMsg && (
        <div
          role="alert"
          style={{
            background: 'rgba(255, 59, 48, 0.12)',
            border: '1px solid var(--danger)',
            borderRadius: '10px',
            color: 'var(--danger)',
            fontSize: '12px',
            padding: '10px 12px',
            marginBottom: '12px',
          }}
        >
          {errorMsg}
        </div>
      )}

      {/* STEP 1: SELECT RECIPIENT */}
      {step === 'RECIPIENT' && (
        <div className="card-section">
          <div className="section-title">
            <span>1. Select Recipient</span>
            <button
              type="button"
              className="btn-secondary"
              style={{ fontSize: '11px', padding: '5px 10px' }}
              onClick={handleOpenContacts}
              disabled={loadingContacts}
            >
              {loadingContacts ? 'Loading...' : '📒 Contacts'}
            </button>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              performLookup(query, false);
            }}
          >
            <label className="input-label" htmlFor="recipient-input">
              Mobile Number, HOT Account ID, or Username
            </label>
            <div style={{ display: 'flex', gap: '8px' }}>
              <input
                id="recipient-input"
                type="text"
                className="text-input"
                placeholder="e.g. 0771234567 or HOT-100002"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                style={{ flex: 1 }}
              />
              <button type="submit" className="btn-secondary" disabled={lookingUp} style={{ whiteSpace: 'nowrap' }}>
                {lookingUp ? 'Checking...' : 'Verify'}
              </button>
            </div>
          </form>

          {recentRecipients.length > 0 && (
            <div style={{ marginTop: '12px' }}>
              <div style={{ fontSize: '11px', color: 'var(--text-muted)', marginBottom: '6px' }}>Recent Recipients</div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                {recentRecipients.map((r) => (
                  <button
                    key={r.hot_account_id}
                    type="button"
                    className="btn-secondary"
                    style={{ fontSize: '11px', padding: '5px 10px' }}
                    onClick={() => {
                      setQuery(r.hot_account_id);
                      performLookup(r.hot_account_id, false);
                    }}
                  >
                    {r.full_name}
                  </button>
                ))}
              </div>
            </div>
          )}

          {recipient && !isSelf && (
            <div
              style={{
                marginTop: '14px',
                padding: '12px',
                borderRadius: '12px',
                background: 'rgba(0, 168, 89, 0.1)',
                border: '1px solid var(--success)',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div>
                  <div style={{ fontSize: '11px', color: 'var(--success)', fontWeight: 700 }}>✔ VERIFIED RECIPIENT</div>
                  <div style={{ fontSize: '15px', fontWeight: 800, color: 'var(--text-main)', marginTop: '2px' }}>
                    {recipient.full_name}
                  </div>
                  <div style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>
                    {recipient.masked_phone || recipient.hot_account_id} • {recipient.hot_account_id}
                  </div>
                </div>
                <button
                  type="button"
                  className="btn-secondary"
                  style={{ fontSize: '11px', padding: '5px 10px' }}
                  onClick={() => {
                    setRecipient(null);
                    setQuery('');
                    setErrorMsg('');
                  }}
                >
                  Cancel
                </button>
              </div>
              <button
                type="button"
                className="btn-primary"
                style={{ marginTop: '12px' }}
                onClick={handleProceedToAmount}
              >
                Continue to Amount →
              </button>
            </div>
          )}
        </div>
      )}

      {/* Contacts Drawer/Modal */}
      {contactsModalOpen && (
        <div className="card-section" style={{ border: '1.5px solid var(--accent-primary)' }}>
          <div className="section-title">
            <span>Select from Contacts</span>
            <button type="button" className="btn-secondary" style={{ fontSize: '11px', padding: '4px 8px' }} onClick={() => setContactsModalOpen(false)}>
              Close
            </button>
          </div>
          <input
            type="text"
            className="text-input"
            placeholder="Search name or phone..."
            value={contactSearch}
            onChange={(e) => setContactSearch(e.target.value)}
            style={{ marginBottom: '10px' }}
          />
          <div style={{ maxHeight: '220px', overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: '6px' }}>
            {filteredContacts.length === 0 ? (
              <div style={{ fontSize: '12px', color: 'var(--text-muted)', padding: '8px 0' }}>No matching contacts found.</div>
            ) : (
              filteredContacts.map((c) => (
                <button
                  key={c.phone}
                  type="button"
                  onClick={() => handleSelectContact(c)}
                  style={{
                    textAlign: 'left',
                    padding: '10px',
                    borderRadius: '10px',
                    border: '1px solid var(--card-border)',
                    background: 'var(--surface-elevated)',
                    color: 'var(--text-main)',
                    cursor: 'pointer',
                  }}
                >
                  <div style={{ fontWeight: 700, fontSize: '13px' }}>{c.name}</div>
                  <div style={{ fontSize: '11px', color: 'var(--text-muted)' }}>{c.phone}</div>
                </button>
              ))
            )}
          </div>
        </div>
      )}

      {/* STEP 2: ENTER AMOUNT */}
      {step === 'AMOUNT' && recipient && (
        <div className="card-section">
          <div className="section-title">
            <span>2. Enter Amount</span>
            <button type="button" className="btn-secondary" style={{ fontSize: '11px', padding: '4px 10px' }} onClick={() => setStep('RECIPIENT')}>
              Change Recipient
            </button>
          </div>

          <div style={{ padding: '10px 12px', borderRadius: '10px', background: 'var(--surface-elevated)', marginBottom: '12px' }}>
            <div style={{ fontSize: '11px', color: 'var(--text-muted)' }}>Sending to</div>
            <div style={{ fontSize: '14px', fontWeight: 700, color: 'var(--text-main)' }}>
              {recipient.full_name} ({recipient.masked_phone || recipient.hot_account_id})
            </div>
          </div>

          <div style={{ display: 'flex', gap: '8px', marginBottom: '12px' }}>
            {['USD', 'ZWG'].map((curr) => (
              <button
                key={curr}
                type="button"
                onClick={() => setCurrency(curr)}
                className={currency === curr ? 'btn-primary' : 'btn-secondary'}
                style={{ flex: 1, padding: '10px' }}
              >
                {curr} ({curr === 'USD' ? `$${Number(balances.usd).toFixed(2)}` : `ZWG ${Number(balances.zwg).toFixed(2)}`})
              </button>
            ))}
          </div>

          <label className="input-label" htmlFor="send-amount">Amount ({currency})</label>
          <input
            id="send-amount"
            type="number"
            step="0.01"
            min="0.01"
            className="text-input"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            style={{ fontSize: '22px', fontWeight: 800, textAlign: 'center' }}
          />

          <div style={{ display: 'flex', gap: '6px', marginTop: '8px', flexWrap: 'wrap' }}>
            {(currency === 'USD' ? QUICK_AMOUNTS_USD : QUICK_AMOUNTS_ZWG).map((qAmt) => (
              <button
                key={qAmt}
                type="button"
                className="btn-secondary"
                style={{ fontSize: '12px', padding: '5px 10px', flex: 1 }}
                onClick={() => setAmount(qAmt)}
              >
                {currency === 'USD' ? `$${qAmt}` : qAmt}
              </button>
            ))}
          </div>

          <label className="input-label" htmlFor="send-desc" style={{ marginTop: '12px' }}>
            Payment Description (Optional)
          </label>
          <input
            id="send-desc"
            type="text"
            maxLength={140}
            className="text-input"
            placeholder="e.g. Groceries, Rent, Utilities"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />

          {quote && (
            <div style={{ marginTop: '12px', padding: '10px 12px', borderRadius: '10px', background: 'var(--surface-elevated)', fontSize: '12px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '4px' }}>
                <span style={{ color: 'var(--text-muted)' }}>Transfer Fee</span>
                <strong>{currency} {quote.fee.toFixed(2)}</strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '4px' }}>
                <span style={{ color: 'var(--text-muted)' }}>Total to be Deducted</span>
                <strong style={{ color: 'var(--accent-primary)' }}>{currency} {quote.total_debit.toFixed(2)}</strong>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px' }}>
                <span style={{ color: 'var(--text-muted)' }}>24h Remaining Limit</span>
                <span>{currency} {quote.remaining_daily_limit.toFixed(2)}</span>
              </div>
            </div>
          )}

          <div style={{ display: 'flex', gap: '8px', marginTop: '14px' }}>
            <button type="button" className="btn-secondary" style={{ flex: 1 }} onClick={() => setStep('RECIPIENT')}>
              Back
            </button>
            <button type="button" className="btn-primary" style={{ flex: 2 }} onClick={handleProceedToReview}>
              Review Transfer →
            </button>
          </div>
        </div>
      )}

      {/* STEP 3: TRANSACTION REVIEW SCREEN */}
      {step === 'REVIEW' && recipient && (
        <div className="card-section">
          <div className="section-title">
            <span>3. Review Transaction</span>
            <span style={{ fontSize: '11px', color: 'var(--text-muted)' }}>Confirm details</span>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', fontSize: '13px', background: 'var(--surface-elevated)', padding: '14px', borderRadius: '12px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-muted)' }}>Recipient Name</span>
              <strong>{recipient.full_name}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-muted)' }}>Mobile / Account ID</span>
              <strong>{recipient.masked_phone || recipient.hot_account_id}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-muted)' }}>Amount Being Sent</span>
              <strong>{currency} {Number(amount).toFixed(2)}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-muted)' }}>Currency</span>
              <strong>{currency}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-muted)' }}>Transaction Fee</span>
              <strong>{currency} {Number(feeVal).toFixed(2)}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', borderTop: '1px solid var(--card-border)', paddingTop: '8px' }}>
              <span style={{ fontWeight: 700 }}>Total to be Deducted</span>
              <strong style={{ color: 'var(--accent-primary)', fontSize: '15px' }}>{currency} {Number(totalDebitVal).toFixed(2)}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-muted)' }}>Description</span>
              <span>{description.trim() || '—'}</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-muted)' }}>Sender Wallet</span>
              <span>{currency} Wallet ({user?.hot_account_id || 'HOT'})</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-muted)' }}>Transaction Date</span>
              <span>{new Date().toLocaleDateString()}</span>
            </div>
          </div>

          <div style={{ display: 'flex', gap: '8px', marginTop: '14px' }}>
            <button
              type="button"
              className="btn-secondary"
              style={{ flex: 1 }}
              onClick={() => setStep(activeRequest ? 'RECIPIENT' : 'AMOUNT')}
            >
              Back &amp; Edit
            </button>
            <button type="button" className="btn-primary" style={{ flex: 2 }} onClick={() => setStep('VAULT')}>
              Authorize with HOT Vault →
            </button>
          </div>
        </div>
      )}

      {/* STEP 4: HOT VAULT AUTHORIZATION */}
      {step === 'VAULT' && recipient && (
        <HotVaultPanel
          actionType={activeRequest ? 'PAY_REQUEST' : 'P2P_SEND'}
          recipient={recipient}
          amount={amount}
          currency={currency}
          description={description}
          requestId={activeRequest?.request_id}
          fee={feeVal}
          totalDebit={totalDebitVal}
          onAuthorize={handleVaultAuthorize}
          onCancel={() => setStep('REVIEW')}
        />
      )}

      {/* STEP 5: PROCESSING SCREEN */}
      {step === 'PROCESSING' && (
        <div className="card-section" style={{ textAlign: 'center', padding: '36px 20px' }}>
          <div
            style={{
              width: '56px',
              height: '56px',
              margin: '0 auto 16px',
              borderRadius: '50%',
              border: '4px solid var(--card-border)',
              borderTopColor: 'var(--accent-primary)',
              animation: 'spin 0.9s linear infinite',
            }}
          />
          <style>{`@keyframes spin { to { transform: rotate(360deg); } }`}</style>
          <div style={{ fontSize: '16px', fontWeight: 800, color: 'var(--text-main)' }}>
            Processing Transfer...
          </div>
          <p className="helper-text" style={{ marginTop: '6px' }}>
            HOT Vault is verifying your authorization and settling funds securely. Please do not close the app.
          </p>
        </div>
      )}

      {/* STEP 6: SUCCESSFUL TRANSACTION RECEIPT */}
      {step === 'RECEIPT' && receipt && (
        <div className="card-section" style={{ border: '1.5px solid var(--success)' }}>
          <div style={{ textAlign: 'center', marginBottom: '14px' }}>
            <div
              style={{
                width: '52px',
                height: '52px',
                borderRadius: '50%',
                background: 'rgba(0, 168, 89, 0.15)',
                color: 'var(--success)',
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontSize: '26px',
                fontWeight: 800,
              }}
            >
              ✓
            </div>
            <h2 style={{ fontSize: '18px', fontWeight: 800, color: 'var(--success)', margin: '8px 0 2px' }}>
              Money Sent Successfully
            </h2>
            <div style={{ fontSize: '24px', fontWeight: 800, color: 'var(--text-main)' }}>
              {receipt.currency} {Number(receipt.amount).toFixed(2)}
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', fontSize: '13px', background: 'var(--surface-elevated)', padding: '14px', borderRadius: '12px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-muted)' }}>Recipient</span>
              <strong>{receipt.recipient_name}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-muted)' }}>Mobile / Account</span>
              <strong>{receipt.recipient_masked_phone || receipt.recipient_account_id}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-muted)' }}>Amount Sent</span>
              <strong>{receipt.currency} {Number(receipt.amount).toFixed(2)}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-muted)' }}>Transaction Fee</span>
              <strong>{receipt.currency} {Number(receipt.fee).toFixed(2)}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-muted)' }}>Total Deducted</span>
              <strong>{receipt.currency} {Number(receipt.total_debited).toFixed(2)}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-muted)' }}>Reference</span>
              <strong style={{ fontFamily: 'monospace' }}>{receipt.reference}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span style={{ color: 'var(--text-muted)' }}>Date &amp; Time</span>
              <span>{new Date(receipt.timestamp).toLocaleString()}</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', borderTop: '1px solid var(--card-border)', paddingTop: '8px' }}>
              <span style={{ color: 'var(--text-muted)' }}>Updated Balance</span>
              <strong style={{ color: 'var(--accent-primary)' }}>
                {receipt.currency} {Number(receipt.currency === 'USD' ? receipt.usd_balance : receipt.zwg_balance).toFixed(2)}
              </strong>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px', marginTop: '14px' }}>
            <button type="button" className="btn-secondary" onClick={handleDownloadReceipt}>
              ⬇ Download Receipt
            </button>
            <button type="button" className="btn-secondary" onClick={handleShareReceipt}>
              📤 Share Receipt
            </button>
            <button type="button" className="btn-secondary" onClick={() => navigate('/history')}>
              📋 Transaction Details
            </button>
            <button type="button" className="btn-primary" onClick={() => navigate('/')}>
              🏠 Dashboard
            </button>
          </div>
          <button type="button" className="btn-secondary" style={{ width: '100%', marginTop: '8px' }} onClick={handleReset}>
            Send Another Transfer
          </button>
        </div>
      )}

      {/* FAILURE SCREEN (NEVER SHOWS SUCCESS) */}
      {step === 'FAILED' && (
        <div className="card-section" style={{ border: '1.5px solid var(--danger)', textAlign: 'center' }}>
          <div style={{ fontSize: '36px', marginBottom: '6px' }}>❌</div>
          <h2 style={{ fontSize: '17px', fontWeight: 800, color: 'var(--danger)', margin: '0 0 6px' }}>
            Transfer {failureInfo?.status || 'FAILED'}
          </h2>
          <p className="helper-text" style={{ color: 'var(--text-main)' }}>
            {failureInfo?.reason || 'The transaction could not be completed.'}
          </p>
          <div style={{ display: 'flex', gap: '8px', marginTop: '14px' }}>
            <button type="button" className="btn-secondary" style={{ flex: 1 }} onClick={() => setStep('REVIEW')}>
              Edit Details
            </button>
            <button type="button" className="btn-primary" style={{ flex: 1 }} onClick={() => setStep('VAULT')}>
              Retry Authorization
            </button>
          </div>
        </div>
      )}
    </AppShell>
  );
}
