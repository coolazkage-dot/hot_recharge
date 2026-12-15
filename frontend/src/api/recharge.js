import { api } from './client';

export const rechargeAirtime = (phone_number, amount, currency = 'USD', idempotency_key = undefined) =>
  api.post('/api/app/recharge/airtime', { phone_number, amount, currency, idempotency_key });

export const getBundles = () => api.get('/api/app/bundles');

export const rechargeBundle = (phone_number, bundle_id, currency = 'USD', idempotency_key = undefined) =>
  api.post('/api/app/recharge/bundle', { phone_number, bundle_id, currency, idempotency_key });

export const redeemVoucher = (code) =>
  api.post('/api/app/recharge/redeem-code', { code });

export const lookupZesaMeter = (meter_number) =>
  api.get(`/api/app/zesa/lookup/${encodeURIComponent(meter_number)}`);

export const purchaseZesa = (meter_number, amount, currency = 'USD', idempotency_key = undefined) =>
  api.post('/api/app/zesa/purchase', { meter_number, amount, currency, idempotency_key });

export const getSavedMeters = () => api.get('/api/app/zesa/saved-meters');

export const getBillers = () => api.get('/api/app/payments/billers');

export const makePayment = (biller_id, account_reference, amount, currency = 'USD', idempotency_key = undefined) =>
  api.post('/api/app/payments/pay', { biller_id, account_reference, amount, currency, idempotency_key });

export const getTransactions = () => api.get('/api/app/transactions');
export const setConnectivity = (online) => api.post(`/api/app/connectivity?online=${online ? 'true' : 'false'}`, {});
export const syncOfflineQueue = () => api.post('/api/app/offline/sync', {});
