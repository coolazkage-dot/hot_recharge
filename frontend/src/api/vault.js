import { api } from './client';

export const getVaultStatus = () => api.get('/api/app/vault/status');

export const createVaultChallenge = (payload) =>
  api.post('/api/app/vault/challenge', payload);

export const enrollBiometricKey = (payload) =>
  api.post('/api/app/vault/biometric/enroll', payload);

export const listBiometricKeys = () =>
  api.get('/api/app/vault/biometric/keys');

export const revokeBiometricKey = (keyId) =>
  api.request(`/api/app/vault/biometric/keys/${encodeURIComponent(keyId)}`, {
    method: 'DELETE',
  });

export const updateAppLockSettings = (app_lock_enabled, app_lock_timeout_seconds) =>
  api.post('/api/app/vault/app-lock/settings', {
    app_lock_enabled,
    app_lock_timeout_seconds,
  });
