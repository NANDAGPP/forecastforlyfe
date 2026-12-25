import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { NextRequest } from 'next/server';

/** Rute pengelola harus meminta masuk saat situs dibangun dengan data asli. */
describe('proxy: rute pengelola tanpa sesi', () => {
  beforeEach(() => {
    vi.resetModules();
    vi.stubEnv('NEXT_PUBLIC_SAMPLE_MODE', 'false');
  });
  afterEach(() => vi.unstubAllEnvs());

  const minta = async (jalur: string) => {
    const { proxy } = await import('@/proxy');
    return proxy(new NextRequest(new URL(jalur, 'https://contoh.test')));
  };

  it.each(['/admin', '/super-admin'])('%s dialihkan ke halaman masuk', async (jalur) => {
    const res = await minta(jalur);
    expect(res.status).toBe(307);
    const tujuan = new URL(res.headers.get('location')!);
    expect(tujuan.pathname).toBe('/login');
    expect(tujuan.searchParams.get('callbackUrl')).toBe(jalur);
  });

  it.each(['/api/admin/pairs', '/api/super/akun'])('%s menolak dengan 401', async (jalur) => {
    expect((await minta(jalur)).status).toBe(401);
  });
});
