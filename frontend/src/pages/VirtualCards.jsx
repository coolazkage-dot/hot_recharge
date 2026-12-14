import React, { useState, useEffect, useCallback } from 'react';
import AppShell from '../components/Layout/AppShell';
import { getCards, createCard, toggleCard, verifyCardPin } from '../api/wallet';
import { useFeedback } from '../context/ToastContext';

export default function VirtualCards() {
  const [cards, setCards] = useState([]);
  const [revealed, setRevealed] = useState({});
  const [pinPrompt, setPinPrompt] = useState(null);
  const [pinInput, setPinInput] = useState('');
  const [pinError, setPinError] = useState('');
  const [verifying, setVerifying] = useState(false);

  const { showToast, triggerGlassShatter } = useFeedback();

  const loadCards = useCallback(async () => {
    try {
      const data = await getCards();
      setCards(data || []);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadCards();
  }, [loadCards]);

  const handleCreate = async () => {
    try {
      const res = await createCard('1234');
      if (res.success) {
        triggerGlassShatter();
        showToast('New virtual Visa card generated!');
        loadCards();
      } else {
        showToast(res.detail || 'Unable to create virtual card');
      }
    } catch (err) {
      showToast(err.message || 'Error creating virtual card');
    }
  };

  const handleToggle = async (cardId) => {
    try {
      const res = await toggleCard(cardId);
      if (res.success) {
        showToast(`Card is now ${res.status}`);
        loadCards();
      }
    } catch (err) {
      showToast(err.message || 'Failed to update card status');
    }
  };

  const handleVerifyPin = async (e) => {
    if (e) e.preventDefault();
    if (!pinPrompt) return;
    if (pinInput.length !== 4) {
      setPinError('Enter your 4-digit card PIN.');
      return;
    }
    setVerifying(true);
    setPinError('');
    try {
      const res = await verifyCardPin(pinPrompt, pinInput);
      if (res.success) {
        setRevealed((prev) => ({ ...prev, [pinPrompt]: res }));
        setPinPrompt(null);
        setPinInput('');
        triggerGlassShatter();
        showToast('Card details unlocked!');
      } else {
        setPinError(res.error || 'Incorrect PIN (default 1234)');
      }
    } catch (err) {
      setPinError(err.message || 'Incorrect PIN');
    } finally {
      setVerifying(false);
    }
  };

  return (
    <AppShell>
      <div className="card-section">
        <div className="section-title">
          <span>💳 Virtual Payment Cards</span>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
            <span className="demo-pill">SIMULATED</span>
            <button
              type="button"
              className="btn-secondary"
              style={{ fontSize: '11px', padding: '4px 8px' }}
              onClick={handleCreate}
            >
              + New Card
            </button>
          </div>
        </div>

        {cards.length === 0 ? (
          <div className="empty-state">No cards found. Tap &quot;+ New Card&quot; to generate one.</div>
        ) : (
          cards.map((c) => {
            const isFrozen = c.status === 'FROZEN';
            const details = revealed[c.id];
            const num =
              details?.card_number ||
              (c.card_number ? `${c.card_number.slice(0, 4)} •••• •••• ${c.card_number.slice(-4)}` : '4200 •••• •••• 1234');
            const cvv = details?.cvv || '•••';

            return (
              <div key={c.id} style={{ marginBottom: '20px' }}>
                <div className={`virtual-card-box ${isFrozen ? 'frozen' : ''}`}>
                  <div className="card-top">
                    <div className="card-chip" />
                    <div className="card-network">{c.card_type || 'VISA'}</div>
                  </div>
                  <div className="card-number-display">{num}</div>
                  <div className="card-bottom-row">
                    <div>
                      <div className="card-label">CARDHOLDER</div>
                      <div className="card-val">{c.card_holder}</div>
                    </div>
                    <div>
                      <div className="card-label">EXPIRES</div>
                      <div className="card-val">
                        {String(c.expiry_month).padStart(2, '0')}/{String(c.expiry_year).slice(-2)}
                      </div>
                    </div>
                    <div>
                      <div className="card-label">CVV</div>
                      <div className="card-val" style={{ color: '#FFD60A' }}>{cvv}</div>
                    </div>
                    <div>
                      <div className="card-label">STATUS</div>
                      <div className="card-val" style={{ color: isFrozen ? '#FF9500' : '#34C759' }}>
                        {c.status}
                      </div>
                    </div>
                  </div>
                </div>

                <div style={{ display: 'flex', gap: '8px' }}>
                  <button
                    type="button"
                    className="btn-secondary"
                    style={{ flex: 1, fontSize: '12px' }}
                    onClick={() => {
                      if (details) {
                        const copy = { ...revealed };
                        delete copy[c.id];
                        setRevealed(copy);
                      } else {
                        setPinError('');
                        setPinInput('');
                        setPinPrompt(c.id);
                      }
                    }}
                  >
                    {details ? '🔒 Hide Details' : '👁️ Show Details'}
                  </button>
                  <button
                    type="button"
                    className="btn-secondary"
                    style={{ flex: 1, fontSize: '12px', color: isFrozen ? 'var(--success)' : 'var(--warning)' }}
                    onClick={() => handleToggle(c.id)}
                  >
                    {isFrozen ? '🔓 Unfreeze' : '❄️ Freeze'}
                  </button>
                </div>
              </div>
            );
          })
        )}
      </div>

      {pinPrompt && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="card-pin-modal-title"
          onKeyDown={(e) => {
            if (e.key === 'Escape') {
              setPinPrompt(null);
              setPinInput('');
              setPinError('');
            }
          }}
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(0,0,0,0.75)',
            display: 'flex',
            justifyContent: 'center',
            alignItems: 'center',
            zIndex: 9999,
            padding: '20px',
          }}
        >
          <form
            onSubmit={handleVerifyPin}
            style={{
              background: 'var(--card-bg)',
              border: '1px solid var(--card-border)',
              borderRadius: '16px',
              padding: '20px',
              width: '100%',
              maxWidth: '320px',
              boxShadow: 'var(--card-shadow)',
            }}
          >
            <h4 id="card-pin-modal-title" style={{ marginBottom: '6px', color: 'var(--text-main)' }}>
              Enter 4-Digit Card PIN
            </h4>
            <p className="helper-sub" style={{ marginBottom: '12px' }}>
              Default sandbox card PIN is 1234.
            </p>
            <input
              type="password"
              className="text-input"
              maxLength={4}
              placeholder="••••"
              autoFocus
              style={{ textAlign: 'center', fontSize: '24px', letterSpacing: '8px', marginBottom: '10px' }}
              value={pinInput}
              onChange={(e) => setPinInput(e.target.value.replace(/\D/g, '').slice(0, 4))}
            />
            {pinError && (
              <div style={{ color: 'var(--danger)', fontSize: '12px', fontWeight: '600', marginBottom: '10px' }}>
                ✕ {pinError}
              </div>
            )}
            <div style={{ display: 'flex', gap: '8px' }}>
              <button
                type="button"
                className="btn-secondary"
                style={{ flex: 1 }}
                onClick={() => {
                  setPinPrompt(null);
                  setPinInput('');
                  setPinError('');
                }}
              >
                Cancel
              </button>
              <button type="submit" className="btn-primary" style={{ flex: 1 }} disabled={verifying}>
                {verifying ? '...' : 'Verify'}
              </button>
            </div>
          </form>
        </div>
      )}
    </AppShell>
  );
}
