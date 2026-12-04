import React, { useState, useEffect } from 'react';
import AppShell from '../components/Layout/AppShell';
import { getChain, verifyChain } from '../api/blockchain';

export default function BlockchainExplorer() {
  const [chain, setChain] = useState([]);
  const [verified, setVerified] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    loadChain();
  }, []);

  const loadChain = async () => {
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
  };

  return (
    <AppShell>
      <div className="card-section">
        <div className="section-title">
          <span>⛓️ Cryptographic Audit Ledger</span>
          <button className="btn-secondary" style={{ fontSize: '11px', padding: '4px 8px' }} onClick={loadChain}>
            Refresh
          </button>
        </div>

        {verified && (
          <div style={{
            background: '#111118',
            border: `1px solid ${verified.valid ? '#34C759' : '#FF3B30'}`,
            borderRadius: '10px',
            padding: '10px',
            marginBottom: '12px',
            fontSize: '12px',
            fontWeight: '700',
            color: verified.valid ? '#34C759' : '#FF3B30'
          }}>
            {verified.valid ? `✓ Blockchain Verified: ${verified.block_count} Tamper-Proof Blocks` : '✕ Warning: Chain invalid!'}
          </div>
        )}

        <p style={{ fontSize: '11px', color: '#8E8E93', marginBottom: '12px' }}>
          Every confirmed transaction is mined into a SHA-256 tamper-evident block. Sensitive PII is cryptographically hashed for zero-knowledge privacy.
        </p>

        {loading ? (
          <div style={{ textAlign: 'center', color: '#666', padding: '20px' }}>Loading chain...</div>
        ) : (
          chain.slice().reverse().map((b) => {
            const isGenesis = b.block_index === 0;
            return (
              <div key={b.block_index} className={`block-chain-node ${isGenesis ? 'genesis' : ''}`}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '6px' }}>
                  <span style={{ fontSize: '11px', fontWeight: '800', background: '#252538', padding: '3px 8px', borderRadius: '6px' }}>
                    BLOCK #{b.block_index}
                  </span>
                  <span style={{ fontSize: '11px', fontWeight: '700', color: '#FF9500' }}>
                    {b.transaction_type}
                  </span>
                </div>
                <div style={{ fontSize: '11px', color: '#888' }}>
                  Tx Ref: <strong style={{ color: '#FFF' }}>{b.transaction_id}</strong>
                </div>
                {!isGenesis && (
                  <div style={{ fontSize: '11px', color: '#888' }}>
                    Amount: <strong style={{ color: '#FFD60A' }}>{b.amount} {b.currency}</strong>
                  </div>
                )}
                <div style={{ fontSize: '10px', color: '#888', marginTop: '6px' }}>HASH:</div>
                <div className="block-hash-text">{b.hash}</div>
                <div style={{ fontSize: '10px', color: '#888' }}>PREV HASH:</div>
                <div style={{ fontFamily: 'monospace', fontSize: '10px', color: '#666', wordBreak: 'break-all' }}>
                  {b.previous_hash}
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: '6px', fontSize: '10px', color: '#555' }}>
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
