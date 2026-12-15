/**
 * Native Android & Web Bridge for HOT Vault Biometrics, Keystore & Contacts.
 * Uses Capacitor HotVaultPlugin on Android; gracefully falls back on Web.
 */

const DEVICE_ID_KEY = 'hot_vault_device_id';
const ENROLLED_KEY_ID_STORAGE = 'hot_vault_key_id';
const ENROLLED_ALIAS_STORAGE = 'hot_vault_key_alias';

function getHotVaultPlugin() {
  if (typeof window === 'undefined') return null;
  return window.Capacitor?.Plugins?.HotVault || null;
}

export function isNativeAndroid() {
  if (typeof window === 'undefined') return false;
  return Boolean(
    window.Capacitor?.isNativePlatform?.() &&
    window.Capacitor?.getPlatform?.() === 'android'
  );
}

export function getOrCreateDeviceId() {
  if (typeof window === 'undefined') return 'web-device';
  let id = window.localStorage.getItem(DEVICE_ID_KEY);
  if (!id) {
    id = window.crypto?.randomUUID
      ? window.crypto.randomUUID()
      : `dev-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
    window.localStorage.setItem(DEVICE_ID_KEY, id);
  }
  return id;
}

export function getStoredEnrolledKey() {
  if (typeof window === 'undefined') return null;
  const keyId = window.localStorage.getItem(ENROLLED_KEY_ID_STORAGE);
  const alias = window.localStorage.getItem(ENROLLED_ALIAS_STORAGE);
  if (!keyId || !alias) return null;
  return { keyId, alias };
}

export function setStoredEnrolledKey(keyId, alias) {
  if (typeof window === 'undefined') return;
  window.localStorage.setItem(ENROLLED_KEY_ID_STORAGE, keyId);
  window.localStorage.setItem(ENROLLED_ALIAS_STORAGE, alias);
}

export function clearStoredEnrolledKey() {
  if (typeof window === 'undefined') return;
  window.localStorage.removeItem(ENROLLED_KEY_ID_STORAGE);
  window.localStorage.removeItem(ENROLLED_ALIAS_STORAGE);
}

export async function checkBiometricAvailability() {
  const plugin = getHotVaultPlugin();
  if (plugin?.isBiometricAvailable) {
    try {
      const res = await plugin.isBiometricAvailable();
      return {
        available: Boolean(res?.available),
        strongAvailable: Boolean(res?.strongAvailable),
        native: true,
      };
    } catch {
      return { available: false, strongAvailable: false, native: true };
    }
  }
  if (typeof window !== 'undefined' && window.PublicKeyCredential?.isUserVerifyingPlatformAuthenticatorAvailable) {
    try {
      const ok = await window.PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable();
      return { available: Boolean(ok), strongAvailable: false, native: false };
    } catch {
      return { available: false, strongAvailable: false, native: false };
    }
  }
  return { available: false, strongAvailable: false, native: false };
}

export async function enrollNativeBiometricKey(aliasSuffix) {
  const plugin = getHotVaultPlugin();
  if (!plugin?.enrollBiometricKey) {
    throw new Error('Hardware-backed Android Keystore biometrics require the HOT Recharge Android app.');
  }
  return plugin.enrollBiometricKey({ alias: aliasSuffix });
}

export async function signVaultChallengeWithBiometric({ alias, challenge, title, subtitle }) {
  const plugin = getHotVaultPlugin();
  if (!plugin?.signChallengeWithBiometric) {
    return { authenticated: false, usePin: true, error: 'Native biometric signer unavailable.' };
  }
  return plugin.signChallengeWithBiometric({ alias, challenge, title, subtitle });
}

export async function authenticateAppLockWithBiometric({ title, subtitle } = {}) {
  const plugin = getHotVaultPlugin();
  if (plugin?.authenticateAppLock) {
    return plugin.authenticateAppLock({
      title: title || 'Unlock HOT Recharge',
      subtitle: subtitle || 'Use fingerprint or face to access your wallet',
    });
  }
  return { authenticated: false, usePin: true, error: 'Biometric prompt requires Android device.' };
}

export async function pickDeviceContacts() {
  const plugin = getHotVaultPlugin();
  if (plugin?.getContacts) {
    const res = await plugin.getContacts();
    return {
      supported: true,
      permission: res?.permission || 'granted',
      contacts: Array.isArray(res?.contacts) ? res.contacts : [],
    };
  }
  if (typeof navigator !== 'undefined' && navigator.contacts?.select) {
    try {
      const picked = await navigator.contacts.select(['name', 'tel'], { multiple: false });
      const contacts = (picked || [])
        .map((c) => ({
          name: Array.isArray(c.name) ? c.name[0] : c.name || 'Contact',
          phone: Array.isArray(c.tel) ? c.tel[0] : c.tel || '',
        }))
        .filter((c) => c.phone);
      return { supported: true, permission: 'granted', contacts };
    } catch {
      return { supported: true, permission: 'denied', contacts: [] };
    }
  }
  return { supported: false, permission: 'unavailable', contacts: [] };
}
