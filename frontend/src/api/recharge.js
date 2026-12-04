import { api } from './client';

export const rechargeAirtime = (phone_number, amount, currency = 'USD') =>
  api.post('/api/app/recharge/airtime', { phone_number, amount, currency });

export const redeemVoucher = (code) =>
  api.post('/api/app/recharge/redeem-code', { code });

export const lookupZesaMeter = (meter_number) =>
  api.get(`/api/app/zesa/lookup/${meter_number}`);

export const purchaseZesa = (meter_number, amount, currency = 'USD') =>
  api.post('/api/app/zesa/purchase', { meter_number, amount, currency });

export const getSavedMeters = () => api.get('/api/app/zesa/saved-meters');
export const getTransactions = () => api.get('/api/app/transactions');
