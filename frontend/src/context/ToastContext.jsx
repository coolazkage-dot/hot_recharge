import React, { createContext, useCallback, useContext, useState } from 'react';

const FeedbackContext = createContext(null);

export function FeedbackProvider({ children }) {
  const [toast, setToast] = useState(null);
  const [shatterKey, setShatterKey] = useState(0);
  const [wallpaperUri, setWallpaperUri] = useState(null);
  const [isOnline, setIsOnline] = useState(true);

  const showToast = useCallback((message, type = 'info') => {
    const id = Date.now();
    setToast({ id, message, type });
    setTimeout(() => {
      setToast((curr) => (curr && curr.id === id ? null : curr));
    }, 3200);
  }, []);

  const triggerGlassShatter = useCallback(() => {
    if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      return;
    }
    setShatterKey((k) => k + 1);
  }, []);

  return (
    <FeedbackContext.Provider
      value={{
        toast,
        showToast,
        shatterKey,
        triggerGlassShatter,
        wallpaperUri,
        setWallpaperUri,
        isOnline,
        setIsOnline,
      }}
    >
      {children}
    </FeedbackContext.Provider>
  );
}

// eslint-disable-next-line react/only-export-components
export const useFeedback = () => useContext(FeedbackContext);
