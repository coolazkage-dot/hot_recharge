import React, { useState, useEffect, useCallback } from 'react';
import AppShell from '../components/Layout/AppShell';
import QrCodeView from '../components/Transfers/QrCodeView';
import {
  cancelPaymentRequest,
  createPaymentRequest,
  getNotifications,
  listPaymentRequests,
  markNotificationsRead,
} from '../api/transfers';
import { isStandaloneMobile } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useFeedback } from '../context/ToastContext';

const EXPIRY_OPTIONS = [
  { label: '15 mins', minutes: 15 },
  { label: '1 hour', minutes: 60 },
  { label: '24 hours', minutes: 1440 },
  { label: '7 days', minutes: 10080 },
];

function buildPaymentLink(requestId) {
  if (typeof window === 'undefined') return `/app/send?request=${requestId}`;
  if (isStandaloneMobile) {
    return `https://hot-recharge-mobile.onrender.com/app/send?request=${encodeURIComponent(requestId)}`;
  }
  return `${window.location.origin}/app/send?request=${encodeURIComponent(requestId)}`;
}

function buildPersonalPayLink(accountId) {
  if (!accountId) return '';
  if (typeof window === 'undefined') return `/app/send?to=${accountId}`;
  if (isStandaloneMobile) {
    return `https://hot-recharge-mobile.onrender.com/app/send?to=${encodeURIComponent(accountId)}`;
  }
  return `${window.location.origin}/app/send?to=${encodeURIComponent(accountId)}`;
}

export default function ReceiveMoney() {
  const [amount, setAmount] = useState('5.00');
  const [currency, setCurrency] = useState('USD');
  const [description, setDescription] = useState('');
  const [expiresMinutes, setExpiresMinutes] = useState(60);

  const [creating, setCreating] = useState(false);
  const [selectedRequest, setSelectedRequest] = useState(null);
  const [requests, setRequests] = useState([]);
  const [incoming, setIncoming] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [tab, setTab] = useState('PENDING'); // PENDING | COMPLETED | INCOMING
  const [errorMsg, setErrorMsg] = useState('');

  const { user } = useAuth();
  const { showToast, triggerGlassShatter } = useFeedback();

  const loadData = useCallback(async () => {
    try {
      const [reqData, notifData] = await Promise.all([
        listPaymentRequests(),
        getNotifications(),
      ]);
      setRequests(reqData.requests || []);
      setIncoming(reqData.incoming_transfers || []);
      setNotifications(notifData.notifications || []);
      setUnreadCount(notifData.unread_count || 0);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadData();
    const timer = setInterval(loadData, 15000);
    return () => clearInterval(timer);
  }, [loadData]);

  const handleCreateRequest = async (e) => {
    e.preventDefault();
    setErrorMsg('');
    const amt = parseFloat(amount);
    if (!amt || amt <= 0) {
      setErrorMsg('Please enter a positive amount.');
      return;
    }

    setCreating(true);
    try {
      const res = await createPaymentRequest({
        amount: amt,
        currency,
        description: description.trim(),
        expires_in_minutes: expiresMinutes,
      });
      if (res.success && res.request) {
        setSelectedRequest(res.request);
        setDescription('');
        triggerGlassShatter();
        showToast('Payment request & QR code generated!');
        loadData();
      } else {
        setErrorMsg(res.detail || 'Failed to create payment request.');
      }
    } catch (err) {
      setErrorMsg(err.message || 'Failed to create payment request.');
    } finally {
      setCreating(false);
    }
  };

  const handleCopy = async (text, label = 'Copied!') => {
    try {
      await navigator.clipboard.writeText(text);
      showToast(label);
    } catch {
      showToast('Copy failed.');
    }
  };

  const handleShareLink = async (req) => {
    const link = buildPaymentLink(req.request_id);
    const text = `Pay ${req.currency} ${Number(req.amount).toFixed(2)} to ${user?.full_name || 'me'} on HOT Recharge${req.description ? ` (${req.description})` : ''}: ${link}`;
    if (navigator.share) {
      try {
        await navigator.share({ title: `HOT Payment Request ${req.request_id}`, text, url: link });
        return;
      } catch {
        // fallback
      }
    }
    handleCopy(link, 'Payment link copied!');
  };

  const handleCancelRequest = async (requestId) => {
    try {
      const res = await cancelPaymentRequest(requestId);
      if (res.success) {
        showToast('Payment request cancelled.');
        if (selectedRequest?.request_id === requestId) {
          setSelectedRequest(null);
        }
        loadData();
      }
    } catch (err) {
      showToast(err.message || 'Failed to cancel request.');
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await markNotificationsRead();
      setUnreadCount(0);
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
    } catch {
      // ignore
    }
  };

  const pendingReqs = requests.filter((r) => r.status === 'PENDING');
  const completedReqs = requests.filter((r) => r.status === 'COMPLETED');

  return (
    <AppShell>
      {/* Account Identity Card */}
      <div className="balance-card" style={{ marginBottom: '12px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <span style={{ fontSize: '11px', fontWeight: 700, color: 'rgba(255,255,255,0.75)', letterSpacing: '0.6px' }}>
            RECEIVE MONEY
          </span>
          <button
            type="button"
            onClick={() => handleCopy(user?.hot_account_id || '', 'HOT Account ID copied!')}
            style={{
              background: 'rgba(255,255,255,0.16)',
              border: 'none',
              borderRadius: '8px',
              color: '#fff',
              fontSize: '11px',
              fontWeight: 700,
              padding: '4px 8px',
              cursor: 'pointer',
            }}
          >
            {user?.hot_account_id || 'HOT-ID'} 📋
          </button>
        </div>
        <div style={{ fontSize: '13px', color: 'rgba(255,255,255,0.9)', marginTop: '6px' }}>
          Share your HOT Account ID{user?.phone_number ? ` or phone (${user.phone_number})` : ''}, or let senders scan your personal QR code.
        </div>
      </div>

      {/* Personal HOT Account QR Code */}
      {user?.hot_account_id && (
        <div className="card-section" style={{ textAlign: 'center', marginBottom: '12px' }}>
          <div className="section-title">
            <span>📲 My Personal HOT QR Code</span>
            <span style={{ fontSize: '11px', color: 'var(--success)', fontWeight: 700 }}>Instant Pay</span>
          </div>
          <div style={{ display: 'flex', justifyContent: 'center', margin: '8px 0' }}>
            <QrCodeView value={buildPersonalPayLink(user.hot_account_id)} size={160} />
          </div>
          <div style={{ fontSize: '13px', fontWeight: 700, color: 'var(--text-main)' }}>
            {user.full_name}
          </div>
          <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginBottom: '10px' }}>
            {user.hot_account_id}{user.phone_number ? ` • ${user.phone_number}` : ''}
          </div>
          <div style={{ display: 'flex', gap: '8px' }}>
            <button
              type="button"
              className="btn-secondary"
              style={{ flex: 1, fontSize: '12px' }}
              onClick={() => handleCopy(buildPersonalPayLink(user.hot_account_id), 'Personal payment link copied!')}
            >
              📋 Copy Pay Link
            </button>
            <button
              type="button"
              className="btn-primary"
              style={{ flex: 1, fontSize: '12px' }}
              onClick={async () => {
                const link = buildPersonalPayLink(user.hot_account_id);
                if (navigator.share) {
                  try {
                    await navigator.share({
                      title: `Pay ${user.full_name} on HOT Recharge`,
                      text: `Send money to ${user.full_name} (${user.hot_account_id}) on HOT Recharge: ${link}`,
                      url: link,
                    });
                    return;
                  } catch {
                    // fallback
                  }
                }
                handleCopy(link, 'Personal payment link copied!');
              }}
            >
              📤 Share My QR Link
            </button>
          </div>
        </div>
      )}

      {/* Notifications Alert Strip */}
      {notifications.length > 0 && (
        <div className="card-section" style={{ marginBottom: '12px' }}>
          <div className="section-title">
            <span>
              🔔 Payment Notifications{' '}
              {unreadCount > 0 && (
                <span
                  style={{
                    background: 'var(--primary)',
                    color: '#fff',
                    borderRadius: '999px',
                    fontSize: '10px',
                    padding: '2px 7px',
                    marginLeft: '4px',
                  }}
                >
                  {unreadCount} new
                </span>
              )}
            </span>
            {unreadCount > 0 && (
              <button
                type="button"
                onClick={handleMarkAllRead}
                style={{ background: 'none', border: 'none', color: 'var(--secondary)', fontSize: '11px', fontWeight: 700, cursor: 'pointer' }}
              >
                Mark all read
              </button>
            )}
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', maxHeight: '150px', overflowY: 'auto' }}>
            {notifications.slice(0, 5).map((n) => (
              <div
                key={n.id}
                style={{
                  padding: '8px 10px',
                  borderRadius: '10px',
                  background: n.is_read ? 'var(--surface-input)' : 'rgba(52, 199, 89, 0.12)',
                  border: `1px solid ${n.is_read ? 'var(--card-border)' : 'var(--success)'}`,
                  fontSize: '12px',
                }}
              >
                <div style={{ fontWeight: 700, color: 'var(--text-main)' }}>{n.title}</div>
                <div style={{ color: 'var(--text-muted)', fontSize: '11px', marginTop: '2px' }}>{n.message}</div>
                {n.reference_id && (
                  <div style={{ fontSize: '10px', color: 'var(--secondary)', marginTop: '2px' }}>
                    Ref: {n.reference_id}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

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

      {/* Create Payment Request */}
      <div className="card-section">
        <div className="section-title">
          <span>Create Payment Request</span>
        </div>
        <form onSubmit={handleCreateRequest}>
          <div style={{ display: 'flex', gap: '8px', marginBottom: '10px' }}>
            {['USD', 'ZWG'].map((curr) => (
              <button
                key={curr}
                type="button"
                onClick={() => setCurrency(curr)}
                className={currency === curr ? 'btn-primary' : 'btn-secondary'}
                style={{ flex: 1, padding: '9px' }}
              >
                {curr}
              </button>
            ))}
          </div>

          <div style={{ display: 'flex', gap: '8px', marginBottom: '10px' }}>
            <div style={{ flex: 1 }}>
              <label htmlFor="req-amount" style={{ fontSize: '11px', color: 'var(--text-muted)', fontWeight: 600 }}>
                AMOUNT ({currency})
              </label>
              <input
                id="req-amount"
                type="number"
                step="0.01"
                min="0.01"
                className="text-input"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
              />
            </div>
            <div style={{ flex: 1 }}>
              <label htmlFor="req-expiry" style={{ fontSize: '11px', color: 'var(--text-muted)', fontWeight: 600 }}>
                EXPIRES IN
              </label>
              <select
                id="req-expiry"
                className="text-input"
                value={expiresMinutes}
                onChange={(e) => setExpiresMinutes(Number(e.target.value))}
              >
                {EXPIRY_OPTIONS.map((opt) => (
                  <option key={opt.minutes} value={opt.minutes}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div style={{ marginBottom: '12px' }}>
            <label htmlFor="req-desc" style={{ fontSize: '11px', color: 'var(--text-muted)', fontWeight: 600 }}>
              DESCRIPTION (OPTIONAL)
            </label>
            <input
              id="req-desc"
              type="text"
              maxLength={140}
              className="text-input"
              placeholder="e.g. Invoice #104, Shared taxi"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </div>

          <button type="submit" className="btn-primary" disabled={creating}>
            {creating ? 'Generating...' : 'Generate QR & Payment Link'}
          </button>
        </form>
      </div>

      {/* Active QR & Shareable Link Card */}
      {selectedRequest && (
        <div className="card-section" style={{ textAlign: 'center' }}>
          <div className="section-title">
            <span>Payment QR Code</span>
            <span style={{ fontSize: '11px', fontWeight: 700, color: 'var(--secondary)' }}>
              {selectedRequest.request_id}
            </span>
          </div>
          <div style={{ margin: '8px 0 12px' }}>
            <QrCodeView value={buildPaymentLink(selectedRequest.request_id)} size={172} />
          </div>
          <div style={{ fontSize: '16px', fontWeight: 800, color: 'var(--text-main)' }}>
            {selectedRequest.currency} {Number(selectedRequest.amount).toFixed(2)}
          </div>
          {selectedRequest.description && (
            <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>
              {selectedRequest.description}
            </div>
          )}
          <div style={{ fontSize: '11px', color: 'var(--text-muted)', marginTop: '4px', marginBottom: '12px' }}>
            Status: <strong>{selectedRequest.status}</strong> • Expires:{' '}
            {new Date(selectedRequest.expires_at).toLocaleString()}
          </div>
          <div style={{ display: 'flex', gap: '8px' }}>
            <button
              type="button"
              className="btn-secondary"
              style={{ flex: 1 }}
              onClick={() => handleCopy(buildPaymentLink(selectedRequest.request_id), 'Payment link copied!')}
            >
              🔗 Copy Link
            </button>
            <button
              type="button"
              className="btn-primary"
              style={{ flex: 1 }}
              onClick={() => handleShareLink(selectedRequest)}
            >
              📤 Share
            </button>
          </div>
        </div>
      )}

      {/* Tracking Tabs: Pending | Completed | Incoming */}
      <div className="card-section">
        <div style={{ display: 'flex', gap: '6px', marginBottom: '12px' }}>
          {[
            { id: 'PENDING', label: `Pending (${pendingReqs.length})` },
            { id: 'COMPLETED', label: `Completed (${completedReqs.length})` },
            { id: 'INCOMING', label: `Incoming (${incoming.length})` },
          ].map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={tab === t.id ? 'btn-primary' : 'btn-secondary'}
              style={{ flex: 1, padding: '8px 6px', fontSize: '11px' }}
            >
              {t.label}
            </button>
          ))}
        </div>

        {tab === 'PENDING' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {pendingReqs.length === 0 && (
              <div style={{ fontSize: '12px', color: 'var(--text-muted)', textAlign: 'center', padding: '12px' }}>
                No pending payment requests.
              </div>
            )}
            {pendingReqs.map((r) => (
              <div
                key={r.request_id}
                style={{
                  padding: '10px 12px',
                  borderRadius: '10px',
                  background: 'var(--surface-input)',
                  border: '1px solid var(--card-border)',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  gap: '8px',
                }}
              >
                <div>
                  <div style={{ fontSize: '13px', fontWeight: 700 }}>
                    {r.currency} {Number(r.amount).toFixed(2)}{' '}
                    <span style={{ fontSize: '11px', color: 'var(--secondary)' }}>• {r.request_id}</span>
                  </div>
                  <div style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
                    {r.description || 'No description'} • Exp: {new Date(r.expires_at).toLocaleString()}
                  </div>
                </div>
                <div style={{ display: 'flex', gap: '6px' }}>
                  <button
                    type="button"
                    className="btn-secondary"
                    style={{ padding: '6px 10px', fontSize: '11px' }}
                    onClick={() => setSelectedRequest(r)}
                  >
                    QR
                  </button>
                  <button
                    type="button"
                    className="btn-secondary"
                    style={{ padding: '6px 10px', fontSize: '11px', color: 'var(--danger)' }}
                    onClick={() => handleCancelRequest(r.request_id)}
                  >
                    Cancel
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        {tab === 'COMPLETED' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {completedReqs.length === 0 && (
              <div style={{ fontSize: '12px', color: 'var(--text-muted)', textAlign: 'center', padding: '12px' }}>
                No completed payment requests yet.
              </div>
            )}
            {completedReqs.map((r) => (
              <div
                key={r.request_id}
                style={{
                  padding: '10px 12px',
                  borderRadius: '10px',
                  background: 'var(--surface-input)',
                  border: '1px solid var(--success)',
                  fontSize: '12px',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <strong>{r.currency} {Number(r.amount).toFixed(2)}</strong>
                  <span style={{ color: 'var(--success)', fontWeight: 700 }}>PAID</span>
                </div>
                <div style={{ color: 'var(--text-muted)', fontSize: '11px', marginTop: '2px' }}>
                  From: {r.payer_name || 'HOT User'} ({r.payer_account_id || '—'})
                </div>
                <div style={{ color: 'var(--text-muted)', fontSize: '11px' }}>
                  Ref: {r.transaction_id || r.request_id} • {r.completed_at ? new Date(r.completed_at).toLocaleString() : ''}
                </div>
              </div>
            ))}
          </div>
        )}

        {tab === 'INCOMING' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {incoming.length === 0 && (
              <div style={{ fontSize: '12px', color: 'var(--text-muted)', textAlign: 'center', padding: '12px' }}>
                No incoming transfers received yet.
              </div>
            )}
            {incoming.map((tx) => (
              <div
                key={tx.id}
                style={{
                  padding: '10px 12px',
                  borderRadius: '10px',
                  background: 'var(--surface-input)',
                  border: '1px solid var(--card-border)',
                  fontSize: '12px',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <strong style={{ color: 'var(--success)' }}>
                    +{tx.currency} {Number(tx.amount).toFixed(2)}
                  </strong>
                  <span style={{ fontSize: '11px', color: 'var(--text-muted)' }}>{tx.reference}</span>
                </div>
                <div style={{ color: 'var(--text-main)', fontSize: '12px', marginTop: '2px' }}>
                  From: {tx.sender_name || 'HOT User'} ({tx.sender_account_id})
                </div>
                {tx.description && (
                  <div style={{ color: 'var(--text-muted)', fontSize: '11px' }}>{tx.description}</div>
                )}
                <div style={{ color: 'var(--text-muted)', fontSize: '10px', marginTop: '2px' }}>
                  {new Date(tx.created_at).toLocaleString()}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
