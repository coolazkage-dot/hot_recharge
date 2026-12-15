import { api } from './client';

export const lookupRecipient = (query) =>
  api.get(`/api/app/transfers/lookup?query=${encodeURIComponent(query)}`);

export const quoteTransfer = (amount, currency = 'USD') =>
  api.get(`/api/app/transfers/quote?amount=${encodeURIComponent(amount)}&currency=${encodeURIComponent(currency)}`);

export const sendMoney = (payload) =>
  api.post('/api/app/transfers/send', payload);

export const listPaymentRequests = () =>
  api.get('/api/app/requests');

export const createPaymentRequest = (payload) =>
  api.post('/api/app/requests', payload);

export const getPaymentRequest = (requestId) =>
  api.get(`/api/app/requests/${encodeURIComponent(requestId)}`);

export const payPaymentRequest = (requestId, payload) =>
  api.post(`/api/app/requests/${encodeURIComponent(requestId)}/pay`, payload);

export const cancelPaymentRequest = (requestId) =>
  api.post(`/api/app/requests/${encodeURIComponent(requestId)}/cancel`, {});

export const getNotifications = () =>
  api.get('/api/app/notifications');

export const markNotificationsRead = (notificationId = null) =>
  api.post(
    notificationId
      ? `/api/app/notifications/read?notification_id=${encodeURIComponent(notificationId)}`
      : '/api/app/notifications/read',
    {}
  );
