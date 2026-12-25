'use client';

const KEY = 'ffl-consent';
// Mode demo disimpan terpisah dari persetujuan, sehingga pengunjung demo tidak
// pernah tercatat sebagai responden.
const KEY_DEMO = 'ffl-demo';

type Listener = () => void;
let listeners: Listener[] = [];
// Cadangan dalam memori jika sessionStorage diblokir (mode privat, dsb.)
let grantedInMemory = false;
let demoInMemory = false;

export function subscribeConsent(cb: Listener) {
  listeners.push(cb);
  return () => {
    listeners = listeners.filter((l) => l !== cb);
  };
}

export function getConsentSnapshot(): boolean {
  try {
    return grantedInMemory || sessionStorage.getItem(KEY) === 'yes';
  } catch {
    return grantedInMemory;
  }
}

export function getConsentServerSnapshot(): boolean {
  return false;
}

export function grantConsent() {
  grantedInMemory = true;
  try {
    sessionStorage.setItem(KEY, 'yes');
  } catch {
    // ignore storage errors
  }
  listeners.forEach((l) => l());
}

export function getDemoSnapshot(): boolean {
  try {
    return demoInMemory || sessionStorage.getItem(KEY_DEMO) === 'yes';
  } catch {
    return demoInMemory;
  }
}

/** Membuka sistem tanpa formulir responden. */
export function startDemo() {
  demoInMemory = true;
  try {
    sessionStorage.setItem(KEY_DEMO, 'yes');
  } catch {
    // ignore storage errors
  }
  listeners.forEach((l) => l());
}

/** Kembali ke formulir responden. */
export function endDemo() {
  demoInMemory = false;
  try {
    sessionStorage.removeItem(KEY_DEMO);
  } catch {
    // ignore storage errors
  }
  listeners.forEach((l) => l());
}
