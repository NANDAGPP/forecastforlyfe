import '@testing-library/jest-dom/vitest';
import { tmpdir } from 'node:os';
import { vi } from 'vitest';

// sandi awal khusus pengujian, dipakai seed.ts dan __tests__/unit/db.test.ts
process.env.SEED_SANDI_SUPER_ADMIN ??= 'uji-super-admin';
process.env.SEED_SANDI_ADMIN ??= 'uji-admin';
process.env.SEED_SANDI_USER ??= 'uji-user';
// basis data sementara per proses pengujian
process.env.FFL_DB_PATH ??= `${tmpdir()}/ffl-uji-${process.pid}.db`;

// Polyfill window.matchMedia for JSDOM
Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  }),
});

// Polyfill IntersectionObserver for JSDOM
class MockIntersectionObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
window.IntersectionObserver = MockIntersectionObserver as unknown as typeof IntersectionObserver;

// Polyfill HTMLMediaElement.prototype.play and pause for JSDOM
window.HTMLMediaElement.prototype.play = () => Promise.resolve();
window.HTMLMediaElement.prototype.pause = () => {};

// Mock next/navigation for JSDOM
vi.mock('next/navigation', () => ({
  usePathname: () => '/',
  useRouter: () => ({
    push: vi.fn(),
    replace: vi.fn(),
    prefetch: vi.fn(),
    back: vi.fn(),
  }),
  useSearchParams: () => new URLSearchParams(),
}));

