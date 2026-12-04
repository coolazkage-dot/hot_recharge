import { api } from './client';

export const getBalances = () => api.get('/api/app/balances');
export const getWalletTokens = () => api.get('/api/app/wallet/tokens');
export const depositFunds = (amount, currency = 'USD') => api.post('/api/app/wallet/deposit', { amount, currency });
export const getCards = () => api.get('/api/app/cards');
export const createCard = (pin = '1234') => api.post('/api/app/cards/create', { pin });
export const toggleCard = (cardId) => api.post(`/api/app/cards/${cardId}/toggle-status`, {});
export const verifyCardPin = (cardId, pin) => api.post(`/api/app/cards/${cardId}/verify-pin`, { pin });
export const setSecurityPin = (pin) => api.post('/api/app/security/set-pin', { pin });
