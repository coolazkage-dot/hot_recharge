import React, { useEffect, useRef, useState } from 'react';

export default function SafeDial({ hasExistingPin, onSubmitPin, disabled = false }) {
  const [selectedDigit, setSelectedDigit] = useState(0);
  const [step, setStep] = useState(hasExistingPin ? 'current' : 'new');
  const [currentPin, setCurrentPin] = useState('');
  const [newPin, setNewPin] = useState('');
  const [confirmPin, setConfirmPin] = useState('');
  const [localError, setLocalError] = useState('');
  const ringRef = useRef(null);

  useEffect(() => {
    if (!currentPin && !newPin && !confirmPin) {
      setStep(hasExistingPin ? 'current' : 'new');
    }
  }, [hasExistingPin, currentPin, newPin, confirmPin]);

  const activeBuffer = step === 'current' ? currentPin : step === 'new' ? newPin : confirmPin;

  const setActiveBuffer = (val) => {
    if (step === 'current') setCurrentPin(val);
    else if (step === 'new') setNewPin(val);
    else setConfirmPin(val);
  };

  const resetAll = (nextHasPin = hasExistingPin) => {
    setStep(nextHasPin ? 'current' : 'new');
    setCurrentPin('');
    setNewPin('');
    setConfirmPin('');
    setLocalError('');
  };

  const handleLockDigit = async (digitToLock = selectedDigit) => {
    if (disabled || activeBuffer.length >= 4) return;
    setLocalError('');
    const updated = activeBuffer + String(digitToLock);
    setActiveBuffer(updated);

    if (updated.length < 4) return;

    if (step === 'current') {
      setStep('new');
      return;
    }
    if (step === 'new') {
      setStep('confirm');
      return;
    }

    if (newPin !== updated) {
      setLocalError('PINs did not match. Please dial your new PIN again.');
      resetAll(hasExistingPin);
      return;
    }

    const ok = await onSubmitPin({
      pin: updated,
      currentPin: hasExistingPin ? currentPin : undefined,
    });
    if (ok) {
      resetAll(true);
    } else {
      resetAll(hasExistingPin);
    }
  };

  const handleBackspace = () => {
    if (activeBuffer.length > 0) {
      setActiveBuffer(activeBuffer.slice(0, -1));
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === 'ArrowRight' || e.key === 'ArrowUp') {
      e.preventDefault();
      setSelectedDigit((d) => (d + 1) % 10);
    } else if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') {
      e.preventDefault();
      setSelectedDigit((d) => (d + 9) % 10);
    } else if (/^[0-9]$/.test(e.key)) {
      e.preventDefault();
      const num = parseInt(e.key, 10);
      setSelectedDigit(num);
      handleLockDigit(num);
    } else if (e.key === 'Backspace') {
      e.preventDefault();
      handleBackspace();
    } else if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      handleLockDigit(selectedDigit);
    }
  };

  const handlePointerDown = (e) => {
    if (e.target.closest('.safe-dial-digit') || e.target.closest('.safe-dial-center')) return;
    const ring = ringRef.current;
    if (!ring) return;

    const updateAngle = (ev) => {
      const rect = ring.getBoundingClientRect();
      const cx = rect.left + rect.width / 2;
      const cy = rect.top + rect.height / 2;
      const angle = (Math.atan2(ev.clientY - cy, ev.clientX - cx) * 180) / Math.PI + 90;
      const norm = ((angle % 360) + 360) % 360;
      const digit = Math.round(norm / 36) % 10;
      setSelectedDigit(digit);
    };

    updateAngle(e);
    const onMove = (ev) => updateAngle(ev);
    const onUp = () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  };

  const stageLabel =
    step === 'current'
      ? 'Step 1/3: Dial Current 4-Digit PIN'
      : step === 'new'
      ? hasExistingPin
        ? 'Step 2/3: Dial New 4-Digit PIN'
        : 'Step 1/2: Dial New 4-Digit PIN'
      : hasExistingPin
      ? 'Step 3/3: Confirm New 4-Digit PIN'
      : 'Step 2/2: Confirm New 4-Digit PIN';

  return (
    <div className="safe-dial-wrapper">
      <div className="safe-dial-stage-label">{stageLabel}</div>

      <div className="safe-dial-dots" aria-label={`${activeBuffer.length} of 4 digits entered`}>
        {[0, 1, 2, 3].map((i) => (
          <span key={i} className={`safe-dial-dot ${i < activeBuffer.length ? 'filled' : ''}`} />
        ))}
      </div>

      <div
        ref={ringRef}
        className="safe-dial-ring"
        tabIndex={0}
        role="slider"
        aria-label="Interactive Safe Dial"
        aria-valuemin={0}
        aria-valuemax={9}
        aria-valuenow={selectedDigit}
        onKeyDown={handleKeyDown}
        onPointerDown={handlePointerDown}
      >
        <div className="safe-dial-rotor" style={{ transform: `rotate(${selectedDigit * 36}deg)` }}>
          <div className="safe-dial-needle" />
        </div>

        {Array.from({ length: 10 }, (_, d) => {
          const rad = ((d * 36 - 90) * Math.PI) / 180;
          const x = 105 + 84 * Math.cos(rad);
          const y = 105 + 84 * Math.sin(rad);
          return (
            <button
              key={d}
              type="button"
              className={`safe-dial-digit ${d === selectedDigit ? 'active' : ''}`}
              style={{ left: `${x.toFixed(1)}px`, top: `${y.toFixed(1)}px` }}
              onClick={() => {
                setSelectedDigit(d);
                handleLockDigit(d);
              }}
              aria-label={`Digit ${d}`}
            >
              {d}
            </button>
          );
        })}

        <button
          type="button"
          className="safe-dial-center"
          onClick={() => handleLockDigit(selectedDigit)}
          title="Lock in selected digit"
          disabled={disabled}
        >
          <span style={{ fontSize: '22px', lineHeight: 1 }}>{selectedDigit}</span>
          <span style={{ fontSize: '9px', color: 'var(--text-muted)', marginTop: '2px' }}>LOCK IN</span>
        </button>
      </div>

      {localError && (
        <div style={{ color: 'var(--danger)', fontSize: '12px', fontWeight: '700', textAlign: 'center' }}>
          ✕ {localError}
        </div>
      )}

      <div className="safe-dial-actions">
        <button type="button" className="btn-secondary" style={{ flex: 1 }} onClick={handleBackspace}>
          ⌫ Undo
        </button>
        <button type="button" className="btn-secondary" style={{ flex: 1 }} onClick={() => resetAll(hasExistingPin)}>
          Reset
        </button>
      </div>
    </div>
  );
}
