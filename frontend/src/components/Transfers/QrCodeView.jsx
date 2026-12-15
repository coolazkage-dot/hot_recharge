import React, { useMemo } from 'react';
import { generateQrMatrix } from '../../utils/qrCode';

export default function QrCodeView({ value, size = 180 }) {
  const matrix = useMemo(() => {
    if (!value) return null;
    try {
      return generateQrMatrix(value);
    } catch {
      return null;
    }
  }, [value]);

  if (!matrix) {
    return (
      <div style={{ padding: '16px', fontSize: '12px', color: 'var(--text-muted)', textAlign: 'center' }}>
        Unable to generate QR code for this payload.
      </div>
    );
  }

  const dim = matrix.length;
  const quiet = 2;
  const total = dim + quiet * 2;

  return (
    <div
      style={{
        display: 'inline-flex',
        padding: '10px',
        background: '#FFFFFF',
        borderRadius: '14px',
        boxShadow: '0 4px 14px rgba(0,0,0,0.18)',
      }}
    >
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${total} ${total}`}
        shapeRendering="crispEdges"
        role="img"
        aria-label="Payment Request QR Code"
      >
        <rect x="0" y="0" width={total} height={total} fill="#FFFFFF" />
        {matrix.map((row, r) =>
          row.map((cell, c) =>
            cell === 1 ? (
              <rect
                key={`${r}-${c}`}
                x={c + quiet}
                y={r + quiet}
                width={1}
                height={1}
                fill="#0F172A"
              />
            ) : null
          )
        )}
      </svg>
    </div>
  );
}
