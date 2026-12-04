import React, { useState, useEffect } from 'react';
import AppShell from '../components/Layout/AppShell';
import { getTransactions } from '../api/recharge';

export default function History() {
  const [txs, setTxs] = useState([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    loadTxs();
  }, []);

  const loadTxs = async () => {
    setLoading(true);
    try {
      const data = await getTransactions();
      setTxs(data || []);
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  };

  return (
    <AppShell>
      <div className="card-section">
        <div className="section-title">
          <span>📋 Transaction Audit & History</span>
          <button className="btn-secondary" style={{ fontSize: '11px', padding: '4px 8px' }} onClick={loadTxs}>
            Refresh
          </button>
        </div>

        {loading ? (
          <div style={{ textAlign: 'center', color: '#666', padding: '20px' }}>Loading history...</div>
        ) : txs.length === 0 ? (
          <div style={{ textAlign: 'center', color: '#666', padding: '20px' }}>No transactions recorded yet</div>
        ) : (
          txs.map((tx) => (
            <div
              key={tx.id}
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                padding: '12px 0',
                borderBottom: '1px solid #252533'
              }}
            >
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <span style={{
                    fontSize: '10px',
                    fontWeight: '700',
                    padding: '2px 6px',
                    borderRadius: '4px',
                    background: tx.category === 'ZESA' ? '#FF9500' : '#007AFF',
                    color: '#FFF'
                  }}>
                    {tx.category}
                  </span>
                  <strong>{tx.target_identifier}</strong>
                </div>
                <div style={{ fontSize: '11px', color: '#8E8E93', marginTop: '2px' }}>
                  {tx.created_at?.slice(0, 16).replace('T', ' ')} • Ref: {tx.external_reference || tx.id.slice(0, 8)}
                </div>
              </div>
              <div style={{ textAlign: 'right' }}>
                <div style={{ fontWeight: '700', fontSize: '14px' }}>
                  {tx.currency} {Number(tx.amount).toFixed(2)}
                </div>
                <div style={{
                  fontSize: '12px',
                  fontWeight: '600',
                  color: tx.status === 'SUCCESS' ? '#34C759' : '#FF9500'
                }}>
                  {tx.status}
                </div>
              </div>
            </div>
          ))
        )}
      </div>
    </AppShell>
  );
}
