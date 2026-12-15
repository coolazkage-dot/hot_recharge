import React, { useState, useEffect, useCallback } from 'react';
import AppShell from '../components/Layout/AppShell';
import { api } from '../api/client';
import { getTransactions, syncOfflineQueue } from '../api/recharge';
import { useFeedback } from '../context/ToastContext';
import { listDeviceQueuedItems, syncDeviceOfflineQueue } from '../services/offlineVault';

const FILTERS = ['ALL', 'AIRTIME', 'BUNDLE', 'ZESA', 'PAYMENT', 'VOUCHER', 'DEPOSIT', 'OFFLINE'];
const HISTORY_CACHE_KEY = 'hot_tx_history_cache';

export default function History() {
  const [txs, setTxs] = useState(() => {
    try {
      const cached = localStorage.getItem(HISTORY_CACHE_KEY);
      return cached ? JSON.parse(cached) : [];
    } catch {
      return [];
    }
  });
  const [filter, setFilter] = useState('ALL');
  const [loading, setLoading] = useState(false);

  const { showToast } = useFeedback();

  const loadTxs = useCallback(async () => {
    setLoading(true);
    const deviceQueued = listDeviceQueuedItems();
    try {
      const data = await getTransactions();
      const serverList = data || [];
      const seenKeys = new Set(serverList.map((t) => t.idempotency_key).filter(Boolean));
      const merged = [...deviceQueued.filter((d) => !seenKeys.has(d.idempotency_key)), ...serverList];
      setTxs(merged);
      try {
        localStorage.setItem(HISTORY_CACHE_KEY, JSON.stringify(merged.slice(0, 100)));
      } catch {
        // ignore storage quota errors
      }
    } catch {
      // Keep offline cached + device queued transactions visible when network is unavailable
      setTxs((prev) => {
        const seenKeys = new Set(prev.map((t) => t.idempotency_key).filter(Boolean));
        return [...deviceQueued.filter((d) => !seenKeys.has(d.idempotency_key)), ...prev];
      });
    } finally {
      setLoading(false);
    }
  }, []);

  const copyTokenOrPin = (value) => {
    navigator.clipboard
      ?.writeText(value)
      .then(() => showToast('Token / PIN copied to clipboard!'))
      .catch(() => showToast(`Copied: ${value}`));
  };

  useEffect(() => {
    loadTxs();
  }, [loadTxs]);

  const handleSyncOffline = async () => {
    try {
      const dev = await syncDeviceOfflineQueue((p, b) => api.post(p, b));
      const res = await syncOfflineQueue();
      const total = (dev.synced || 0) + (res.synced || 0);
      showToast(`Synced ${total} offline transaction(s)`);
      loadTxs();
    } catch (err) {
      showToast(err.message || 'Sync failed');
    }
  };

  const filtered = txs.filter((tx) => {
    if (filter === 'ALL') return true;
    if (filter === 'OFFLINE') return Boolean(tx.is_offline) || tx.status === 'OFFLINE_QUEUED';
    return tx.category === filter;
  });

  return (
    <AppShell>
      <div className="card-section">
        <div className="section-title">
          <span>📋 Transaction Audit &amp; History</span>
          <div style={{ display: 'flex', gap: '6px' }}>
            <button type="button" className="btn-secondary" style={{ fontSize: '11px', padding: '4px 8px' }} onClick={handleSyncOffline}>
              Sync Queue
            </button>
            <button type="button" className="btn-secondary" style={{ fontSize: '11px', padding: '4px 8px' }} onClick={loadTxs}>
              Refresh
            </button>
          </div>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginBottom: '10px' }}>
          {FILTERS.map((f) => (
            <button
              key={f}
              type="button"
              className="btn-secondary"
              style={{
                fontSize: '10px',
                padding: '4px 8px',
                borderColor: filter === f ? 'var(--primary)' : undefined,
                color: filter === f ? 'var(--primary)' : undefined,
              }}
              onClick={() => setFilter(f)}
            >
              {f}
            </button>
          ))}
        </div>

        {loading ? (
          <div className="empty-state">Loading history...</div>
        ) : filtered.length === 0 ? (
          <div className="empty-state">No transactions match this filter</div>
        ) : (
          filtered.map((tx) => {
            const catColor =
              tx.category === 'ZESA'
                ? 'var(--zesa)'
                : tx.category === 'VOUCHER' || tx.category === 'DEPOSIT'
                ? 'var(--success)'
                : '#007AFF';
            const statusColor =
              tx.status === 'SUCCESS'
                ? 'var(--success)'
                : tx.status === 'FAILED'
                ? 'var(--danger)'
                : 'var(--warning)';

            return (
              <div
                key={tx.id}
                style={{
                  padding: '12px 0',
                  borderBottom: '1px solid var(--card-border)',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                      <span
                        style={{
                          fontSize: '10px',
                          fontWeight: '700',
                          padding: '2px 6px',
                          borderRadius: '4px',
                          background: catColor,
                          color: '#FFF',
                        }}
                      >
                        {tx.category}
                      </span>
                      <strong style={{ color: 'var(--text-main)' }}>{tx.target_identifier}</strong>
                    </div>
                    <div className="helper-sub" style={{ marginTop: '2px' }}>
                      {tx.created_at?.slice(0, 16).replace('T', ' ')} • Ref: {tx.external_reference || tx.id.slice(0, 8)}
                    </div>
                  </div>
                  <div style={{ textAlign: 'right' }}>
                    <div style={{ fontWeight: '700', fontSize: '14px', color: 'var(--text-main)' }}>
                      {tx.currency} {Number(tx.amount).toFixed(2)}
                    </div>
                    <span
                      style={{
                        display: 'inline-block',
                        marginTop: '2px',
                        fontSize: '10px',
                        fontWeight: '800',
                        padding: '2px 7px',
                        borderRadius: '999px',
                        color: '#FFF',
                        background: statusColor,
                      }}
                    >
                      {tx.status}
                    </span>
                  </div>
                </div>

                {tx.status === 'FAILED' && (tx.error_message || tx.failure_reason) && (
                  <div style={{ marginTop: '6px', fontSize: '11px', color: 'var(--danger)', fontWeight: '600' }}>
                    Reason: {tx.error_message || tx.failure_reason}
                  </div>
                )}

                {tx.token_or_pin && (
                  <div
                    style={{
                      marginTop: '8px',
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      gap: '8px',
                      background: 'var(--token-bg)',
                      padding: '6px 10px',
                      borderRadius: '6px',
                    }}
                  >
                    <code style={{ fontSize: '12px', fontWeight: '800', color: 'var(--token-color)' }}>
                      {tx.token_or_pin}
                    </code>
                    <button
                      type="button"
                      className="btn-secondary"
                      style={{ fontSize: '10px', padding: '3px 8px' }}
                      onClick={() => copyTokenOrPin(tx.token_or_pin)}
                    >
                      📋 Copy
                    </button>
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>
    </AppShell>
  );
}
