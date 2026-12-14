import React, { useState, useEffect, useCallback } from 'react';
import AppShell from '../components/Layout/AppShell';
import { getChain, verifyChain } from '../api/blockchain';

export default function BlockchainExplorer() {
  const [chain, setChain] = useState([]);
  const [verified, setVerified] = useState(null);
  const [loading, setLoading] = useState(false);

  const loadChain = useCallback(async () => {
    setLoading(true);
    try {
      const [c, v] = await Promise.all([getChain(), verifyChain()]);
      setChain(c.chain || []);
      setVerified(v);
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadChain();
  }, [loadChain]);

  return (
    <AppShell>
      <div className="card-section">
        <div className="section-title">
          <span>⛓️ Cryptographic Audit Ledger</span>
          <button type="button" className="btn-secondary" style={{ fontSize: '11px', padding: '4px 8px' }} onClick={loadChain}>
            Refresh
          </button>
        </div>

        {verified && (
          <div
            style={{
              background: 'var(--surface-input)',
              border: `1px solid ${verified.valid ? 'var(--success)' : 'var(--danger)'}`,
              borderRadius: '10px',
              padding: '10px',
              marginBottom: '12px',
              fontSize: '12px',
              fontWeight: '700',
              color: verified.valid ? 'var(--success)' : 'var(--danger)',
            }}
          >
            {verified.valid
              ? `✓ Audit Chain Verified: ${verified.block_count} Tamper-Evident Blocks`
              : '✕ Warning: Chain verification failed!'}
          </div>
        )}

        <p className="helper-text">
          Every confirmed transaction is mined into a local SHA-256 tamper-evident block. Sensitive identifiers are hashed for privacy.
        </p>

        {loading ? (
          <div className="empty-state">Loading audit chain...</div>
        ) : chain.length === 0 ? (
          <div className="empty-state">No blocks recorded yet</div>
        ) : (
          chain
            .slice()
            .reverse()
            .map((b) => {
              const isGenesis = b.block_index === 0;
              return (
                <div key={b.block_index} className={`block-chain-node ${isGenesis ? 'genesis' : ''}`}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '6px' }}>
                    <span
                      style={{
                        fontSize: '11px',
                        fontWeight: '800',
                        background: 'var(--surface-elevated)',
                        color: 'var(--text-main)',
                        padding: '3px 8px',
                        borderRadius: '6px',
                      }}
                    >
                      BLOCK #{b.block_index}
                    </span>
                    <span style={{ fontSize: '11px', fontWeight: '700', color: 'var(--secondary)' }}>
                      {b.transaction_type}
                    </span>
                  </div>
                  <div className="helper-sub">
                    Tx Ref: <strong style={{ color: 'var(--text-main)' }}>{b.transaction_id}</strong>
                  </div>
                  {!isGenesis && (
                    <div className="helper-sub">
                      Amount: <strong style={{ color: 'var(--zesa)' }}>{b.amount} {b.currency}</strong>
                    </div>
                  )}
                  <div className="helper-sub" style={{ marginTop: '6px' }}>HASH:</div>
                  <div className="block-hash-text">{b.hash}</div>
                  <div className="helper-sub">PREV HASH:</div>
                  <div style={{ fontFamily: 'monospace', fontSize: '10px', color: 'var(--text-muted)', wordBreak: 'break-all' }}>
                    {b.previous_hash}
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: '6px', fontSize: '10px', color: 'var(--text-muted)' }}>
                    <span>PoW Nonce: {b.nonce}</span>
                    <span>{b.timestamp?.slice(0, 19).replace('T', ' ')}</span>
                  </div>
                </div>
              );
            })
        )}
      </div>
    </AppShell>
  );
}
