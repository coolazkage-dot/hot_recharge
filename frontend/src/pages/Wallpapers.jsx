import React, { useEffect, useState, useCallback } from 'react';
import AppShell from '../components/Layout/AppShell';
import { getWallpapers, applyWallpaper } from '../api/wallet';
import { useFeedback } from '../context/ToastContext';

export default function Wallpapers() {
  const [wallpapers, setWallpapers] = useState([]);
  const [category, setCategory] = useState('ALL');
  const [loading, setLoading] = useState(false);

  const { showToast, wallpaperUri, setWallpaperUri } = useFeedback();

  const loadWallpapers = useCallback(async () => {
    setLoading(true);
    try {
      const data = await getWallpapers();
      setWallpapers(data || []);
    } catch {
      showToast('Failed to load wallpapers');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadWallpapers();
  }, [loadWallpapers]);

  const handleApply = async (wp) => {
    try {
      const res = await applyWallpaper(wp.id);
      if (res.success && res.data_uri) {
        setWallpaperUri(res.data_uri);
        showToast(`Wallpaper applied: ${res.title}!`);
      }
    } catch (err) {
      showToast(err.message || 'Failed to apply wallpaper');
    }
  };

  const handleReset = () => {
    setWallpaperUri(null);
    showToast('Default theme backdrop restored');
  };

  const categories = ['ALL', ...Array.from(new Set(wallpapers.map((w) => w.category).filter(Boolean)))];
  const visible = category === 'ALL' ? wallpapers : wallpapers.filter((w) => w.category === category);

  return (
    <AppShell>
      <div className="card-section">
        <div className="section-title">
          <span>🎨 African Tech SVG Themes</span>
          {wallpaperUri && (
            <button type="button" className="btn-secondary" style={{ fontSize: '11px', padding: '4px 8px' }} onClick={handleReset}>
              Reset Backdrop
            </button>
          )}
        </div>
        <p className="helper-text">
          Ultra-lightweight procedural SVG wallpapers (&lt; 3 KB) engineered for AMOLED battery savings and low-RAM devices.
        </p>

        {categories.length > 1 && (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginBottom: '12px' }}>
            {categories.map((cat) => (
              <button
                key={cat}
                type="button"
                className="btn-secondary"
                style={{
                  fontSize: '11px',
                  padding: '4px 10px',
                  borderColor: category === cat ? 'var(--primary)' : undefined,
                  color: category === cat ? 'var(--primary)' : undefined,
                }}
                onClick={() => setCategory(cat)}
              >
                {cat}
              </button>
            ))}
          </div>
        )}

        {loading ? (
          <div className="empty-state">Loading procedural wallpapers...</div>
        ) : visible.length === 0 ? (
          <div className="empty-state">No wallpapers available</div>
        ) : (
          <div className="wallpaper-grid">
            {visible.map((wp) => (
              <div
                key={wp.id}
                className="wallpaper-card"
                role="button"
                tabIndex={0}
                onClick={() => handleApply(wp)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    handleApply(wp);
                  }
                }}
              >
                <div className="wallpaper-thumb">
                  <img
                    src={`data:image/svg+xml;utf8,${encodeURIComponent(wp.svg_data)}`}
                    alt={wp.title}
                    style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                  />
                </div>
                <div className="wallpaper-meta">
                  <div style={{ fontSize: '12px', fontWeight: '700', color: 'var(--text-main)' }}>{wp.title}</div>
                  <div className="helper-sub" style={{ marginBottom: '6px' }}>{wp.category}</div>
                  <button
                    type="button"
                    className="btn-secondary"
                    style={{ width: '100%', fontSize: '11px', padding: '6px' }}
                    onClick={(e) => {
                      e.stopPropagation();
                      handleApply(wp);
                    }}
                  >
                    Apply Theme
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
