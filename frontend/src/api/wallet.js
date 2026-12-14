import { api } from './client';

export const getBalances = () => api.get('/api/app/balances');
export const getWalletTokens = () => api.get('/api/app/wallet/tokens');
export const depositFunds = (amount, currency = 'USD') => api.post('/api/app/wallet/deposit', { amount, currency });
export const getCards = () => api.get('/api/app/cards');
export const createCard = (pin = '1234') => api.post('/api/app/cards/create', { pin });
export const toggleCard = (cardId) => api.post(`/api/app/cards/${encodeURIComponent(cardId)}/toggle-status`, {});
export const verifyCardPin = (cardId, pin) => api.post(`/api/app/cards/${encodeURIComponent(cardId)}/verify-pin`, { pin });
export const getSecurityStatus = () => api.get('/api/app/security/status');
export const setSecurityPin = (pin, current_pin = undefined) =>
  api.post('/api/app/security/set-pin', current_pin ? { pin, current_pin } : { pin });
export const verifySecurityPin = (pin) => api.post('/api/app/security/verify-pin', { pin });
export const updateBiometric = (enabled) => api.post('/api/app/security/biometric', { enabled });
export const getWallpapers = () => api.get('/api/app/wallpapers');
export const applyWallpaper = (wpId) => api.post(`/api/app/wallpapers/${encodeURIComponent(wpId)}/theme`, {});
