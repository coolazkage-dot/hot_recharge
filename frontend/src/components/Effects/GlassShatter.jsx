import React, { useEffect, useState } from 'react';

const SHARDS = [
  { tx: '-120px', ty: '-130px', rot: '-95deg', w: '68px', h: '56px', clip: 'polygon(0 0, 100% 18%, 62% 100%)' },
  { tx: '110px', ty: '-120px', rot: '85deg', w: '62px', h: '64px', clip: 'polygon(15% 0, 100% 10%, 82% 100%, 0 70%)' },
  { tx: '-145px', ty: '25px', rot: '-140deg', w: '72px', h: '50px', clip: 'polygon(0 25%, 95% 0, 75% 100%, 10% 80%)' },
  { tx: '145px', ty: '30px', rot: '125deg', w: '66px', h: '54px', clip: 'polygon(10% 0, 100% 35%, 80% 100%, 0 65%)' },
  { tx: '-90px', ty: '130px', rot: '-70deg', w: '60px', h: '66px', clip: 'polygon(20% 0, 100% 20%, 60% 100%, 0 85%)' },
  { tx: '95px', ty: '135px', rot: '110deg', w: '64px', h: '58px', clip: 'polygon(0 15%, 88% 0, 100% 85%, 25% 100%)' },
  { tx: '0px', ty: '-150px', rot: '45deg', w: '52px', h: '62px', clip: 'polygon(50% 0, 100% 60%, 30% 100%, 0 40%)' },
  { tx: '10px', ty: '155px', rot: '-55deg', w: '56px', h: '54px', clip: 'polygon(12% 0, 95% 25%, 65% 100%, 0 70%)' },
];

function isLowRamOrReducedMotion() {
  if (typeof window === 'undefined') return false;
  if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    return true;
  }
  if (localStorage.getItem('hot_low_ram') === 'true') {
    return true;
  }
  if (typeof navigator !== 'undefined' && navigator.deviceMemory && navigator.deviceMemory <= 2) {
    return true;
  }
  return document.documentElement.classList.contains('low-ram');
}

export default function GlassShatter({ triggerKey }) {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    if (!triggerKey) return;
    if (isLowRamOrReducedMotion()) {
      return;
    }
    setVisible(true);
    const timer = setTimeout(() => setVisible(false), 900);
    return () => clearTimeout(timer);
  }, [triggerKey]);

  if (!visible) return null;

  return (
    <div className="glass-shatter-overlay" aria-hidden="true">
      <div className="glass-crack-flash" />
      {SHARDS.map((s, idx) => (
        <div
          key={`${triggerKey}-${idx}`}
          className="glass-shard"
          style={{
            '--tx': s.tx,
            '--ty': s.ty,
            '--rot': s.rot,
            '--shard-w': s.w,
            '--shard-h': s.h,
            '--shard-clip': s.clip,
          }}
        />
      ))}
    </div>
  );
}
