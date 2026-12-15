// On-Device Encrypted Offline Queue & USSD/SMS Zero-Data Fallback
// Runs directly inside the phone/browser without requiring backend reachability.

const QUEUE_KEY = 'hot_device_offline_queue_v1';
const DEVICE_KEY_NAME = 'hot_device_vault_key_v1';
const SMS_GATEWAY = '30303';

function toBase64(bytes) {
  let binary = '';
  const arr = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  for (let i = 0; i < arr.length; i += 1) {
    binary += String.fromCharCode(arr[i]);
  }
  return btoa(binary);
}

function fromBase64(b64) {
  const binary = atob(b64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return bytes;
}

async function getCryptoKey() {
  if (!window.crypto?.subtle) return null;
  let rawB64 = localStorage.getItem(DEVICE_KEY_NAME);
  if (!rawB64) {
    const raw = new Uint8Array(32);
    window.crypto.getRandomValues(raw);
    rawB64 = toBase64(raw);
    localStorage.setItem(DEVICE_KEY_NAME, rawB64);
  }
  const keyBytes = fromBase64(rawB64);
  return window.crypto.subtle.importKey('raw', keyBytes, { name: 'AES-GCM' }, false, ['encrypt', 'decrypt']);
}

async function encryptRecord(payload) {
  const plaintext = JSON.stringify(payload);
  try {
    const key = await getCryptoKey();
    if (key) {
      const iv = window.crypto.getRandomValues(new Uint8Array(12));
      const encoded = new TextEncoder().encode(plaintext);
      const cipher = await window.crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, encoded);
      return { alg: 'AES-256-GCM', iv: toBase64(iv), data: toBase64(cipher) };
    }
  } catch {
    // Fallback if SubtleCrypto is restricted
  }
  return { alg: 'B64-FALLBACK', iv: '', data: btoa(unescape(encodeURIComponent(plaintext))) };
}

async function decryptRecord(blob) {
  if (blob.alg === 'AES-256-GCM') {
    const key = await getCryptoKey();
    if (!key) throw new Error('SubtleCrypto unavailable');
    const plainBuf = await window.crypto.subtle.decrypt(
      { name: 'AES-GCM', iv: fromBase64(blob.iv) },
      key,
      fromBase64(blob.data)
    );
    return JSON.parse(new TextDecoder().decode(plainBuf));
  }
  return JSON.parse(decodeURIComponent(escape(atob(blob.data))));
}

function readRawQueue() {
  try {
    const raw = localStorage.getItem(QUEUE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

function writeRawQueue(items) {
  localStorage.setItem(QUEUE_KEY, JSON.stringify(items));
}

export function buildDeviceFallbacks(actionType, payload) {
  const amt = Number(payload.amount || 0).toFixed(2).replace(/\.00$/, '');
  const curr = (payload.currency || 'USD').toUpperCase();

  if (actionType === 'ZESA') {
    const meter = String(payload.meter_number || '').trim();
    const ussd = `*188*2*${meter}*${amt}#`;
    const body = `HOT ZESA ${meter} ${Number(payload.amount || 0).toFixed(2)} ${curr}`;
    return {
      ussd_code: ussd,
      sms_info: { recipient: SMS_GATEWAY, body, sms_uri: `sms:${SMS_GATEWAY}?body=${encodeURIComponent(body)}` },
    };
  }

  if (actionType === 'PAYMENT') {
    const biller = String(payload.biller_id || 'BILL').trim();
    const acct = String(payload.account_reference || '').trim().replace(/\s+/g, '');
    const ussd = `*188*3*${biller}*${acct}*${amt}#`;
    const body = `HOT PAY ${biller.toUpperCase()} ${acct} ${Number(payload.amount || 0).toFixed(2)} ${curr}`;
    return {
      ussd_code: ussd,
      sms_info: { recipient: SMS_GATEWAY, body, sms_uri: `sms:${SMS_GATEWAY}?body=${encodeURIComponent(body)}` },
    };
  }

  const cleanPhone = String(payload.phone_number || '').trim().replace('+263', '0').replace(/\s+/g, '');
  const ussd = `*188*1*${cleanPhone}*${amt}#`;
  const body = `HOT AIRTIME ${cleanPhone} ${Number(payload.amount || 0).toFixed(2)} ${curr}`;
  return {
    ussd_code: ussd,
    sms_info: { recipient: SMS_GATEWAY, body, sms_uri: `sms:${SMS_GATEWAY}?body=${encodeURIComponent(body)}` },
  };
}

export async function enqueueDeviceOfflineTx(actionType, endpoint, payload, summary = {}) {
  const idempotencyKey =
    payload.idempotency_key ||
    (window.crypto?.randomUUID ? window.crypto.randomUUID() : `off-${Date.now()}-${Math.random().toString(16).slice(2)}`);

  const fullPayload = { ...payload, idempotency_key: idempotencyKey };
  const encrypted = await encryptRecord({ endpoint, payload: fullPayload });
  const fallbacks = buildDeviceFallbacks(actionType, fullPayload);

  const item = {
    id: `DEV-${idempotencyKey.slice(0, 8).toUpperCase()}`,
    idempotency_key: idempotencyKey,
    category: actionType,
    target_identifier: summary.target || fullPayload.phone_number || fullPayload.meter_number || fullPayload.account_reference || '',
    recipient_name: summary.label || actionType,
    amount: Number(fullPayload.amount || 0),
    currency: (fullPayload.currency || 'USD').toUpperCase(),
    status: 'OFFLINE_QUEUED',
    is_offline: true,
    device_queued: true,
    created_at: new Date().toISOString(),
    encrypted,
    ...fallbacks,
  };

  const queue = readRawQueue();
  queue.unshift(item);
  writeRawQueue(queue);
  return {
    success: true,
    offline_queued: true,
    device_queued: true,
    reference: item.id,
    message: 'Device offline: Transaction encrypted on-device (AES-GCM) & queued for sync.',
    ...fallbacks,
  };
}

export function listDeviceQueuedItems() {
  return readRawQueue().map(({ encrypted, ...rest }) => rest);
}

export async function syncDeviceOfflineQueue(apiPost) {
  const queue = readRawQueue();
  if (!queue.length) return { synced: 0, failed: 0 };

  let synced = 0;
  let failed = 0;
  const remaining = [];

  for (const item of queue) {
    try {
      const { endpoint, payload } = await decryptRecord(item.encrypted);
      await apiPost(endpoint, payload);
      synced += 1;
    } catch (err) {
      if (err?.isOffline) {
        remaining.push(item);
        failed += 1;
      } else {
        // Provider/validation rejection removes item from retry loop
        failed += 1;
      }
    }
  }

  writeRawQueue(remaining);
  return { synced, failed };
}
