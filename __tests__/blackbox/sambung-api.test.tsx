import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';

const PAIR = ['BTCUSDT', 'ETHUSDT', 'BNBUSDT'];
const PRED = {
  tanggal_data: '2026-11-01', harga_terakhir: 1400000000, harga_prediksi: 1410000000, arah: 'naik',
  selisih_absolut: 10000000, selisih_persen: 0.71, mape_30h: 1.5, rentang_bawah: 1388850000, rentang_atas: 1431150000,
};
const JAWAB: Record<string, unknown> = {
  '/api/pairs': {
    tanggal_data: '2026-11-01', diperbarui: '2026-11-02T00:06:00+00:00',
    data: PAIR.map((pair) => ({ pair, harga: 1420000000, perubahan_24j_persen: -0.5, diperbarui: '2026-11-02T03:30:00+00:00' })),
  },
  '/api/risiko/acuan': { var_persen: -2, cvar_persen: -3, mdd_persen: -10, nilai_ilustratif: 100000000 },
  '/api/sentimen': { skor: 34, kategori: 'Takut', riwayat: Array.from({ length: 30 }, () => ({ skor: 40 })) },
  '/api/performa?pair=BTCUSDT': {
    periode_uji: { mulai: '2025-04-02', selesai: '2025-12-31', jumlah_hari: 274 },
    model: ['LSTM', 'GRU', 'XGBoost', 'Ensemble', 'ARIMA', 'Naive Random Walk'].map((nama, i) => ({
      nama, mae: 1478.1 + i, rmse: 2010.8 + i, mape: 1.4 + i / 10, akurasi_arah: nama === 'Naive Random Walk' ? null : 50 + i,
    })),
  },
  '/api/performa/bobot?pair=BTCUSDT': { deret: [{ lstm: 0.3, gru: 0.3, xgboost: 0.4 }, { lstm: 0.31, gru: 0.3, xgboost: 0.39 }] },
  '/api/validasi/kupiec': {
    hasil: ['Simulasi historis dasar', 'FHS tanpa penyesuaian rata-rata', 'FHS dengan penyesuaian rata-rata'].map((varian) => ({
      varian, jumlah_hari: 274, pelanggaran: 14, pelanggaran_diharapkan: 13.7, statistik_lr: 0.007, nilai_p: 0.934,
      kesimpulan: 'diterima', tanggal_pelanggaran: ['2025-05-19', '2025-06-01'],
    })),
  },
  '/api/risiko/portofolio': {
    nilai_portofolio: 500000000, bobot_terhitung: { BTCUSDT: 1, ETHUSDT: 0, BNBUSDT: 0 },
    varian: [
      { nama: 'Simulasi historis dasar', var_persen: -3, cvar_persen: -4, mdd_persen: -20 },
      { nama: 'FHS tanpa penyesuaian rata-rata', var_persen: -2.5, cvar_persen: -3.5, mdd_persen: -20 },
      { nama: 'FHS dengan penyesuaian rata-rata', diusulkan: true, var_persen: -2, cvar_persen: -3, mdd_persen: -20 },
    ],
    sebaran_harian: [-0.05, -0.01, 0.01, 0.02], contoh_pelanggaran: { tanggal: '2026-06-02', kerugian_persen: -5 },
  },
};

function jawaban(isi: unknown, status = 200) {
  return { ok: status < 400, status, json: async () => isi } as Response;
}

function pasangFetch(ganti: Record<string, () => Response> = {}) {
  const f = vi.fn(async (url: string, ..._sisa: [RequestInit?]) => { // eslint-disable-line @typescript-eslint/no-unused-vars
    if (ganti[url]) return ganti[url]();
    if (url.startsWith('/api/prediksi/')) return jawaban(url.endsWith('rincian')
      ? { model: ['LSTM', 'GRU', 'XGBoost'].map((nama) => ({ nama, harga_prediksi: 1410000000, bobot: 1 / 3 })) }
      : PRED);
    if (url.startsWith('/api/harga/')) {
      return jawaban({ tanggal_data: '2026-11-01', diperbarui: '2026-11-02T00:06:00+00:00', deret: [{ tanggal: '2026-10-31', penutupan: 1390000000 }, { tanggal: '2026-11-01', penutupan: 1400000000 }] });
    }
    return jawaban(JAWAB[url]);
  });
  vi.stubGlobal('fetch', f);
  return f;
}

async function muat(jalur: string) {
  vi.resetModules();
  vi.stubEnv('NEXT_PUBLIC_SAMPLE_MODE', 'false');
  const m = await import(`@/app/${jalur}`);
  return m.default;
}

describe('Blackbox: Halaman pengguna tersambung ke backend (SAMPLE_MODE=false)', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-11-02T10:00:00Z') });
  });

  afterEach(() => {
    cleanup();
    vi.useRealTimers();
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it('TC-SB-01: Dasbor memberi label dua sumber harga (KF-02, KF-03)', async () => {
    pasangFetch();
    const Halaman = await muat('page');
    render(<Halaman />);
    expect(screen.getByText('Memuat data terbaru…')).toBeInTheDocument();
    expect((await screen.findAllByText(/Harga saat ini · 2 Nov, 10\.30 WIB/)).length).toBe(3);
    expect(screen.getByText(/dibanding Harga penutupan 1 November 2026: Rp 1\.400\.000\.000/)).toBeInTheDocument();
  });

  it('TC-SB-02: MDD rupiah dasbor dihitung dari nilai ilustratif (KF-07)', async () => {
    pasangFetch();
    const Halaman = await muat('page');
    render(<Halaman />);
    expect(await screen.findByText('Rp 10.000.000')).toBeInTheDocument();
  });

  it('TC-SB-03: Backend belum punya data menampilkan keadaan kosong beserta pesannya', async () => {
    const pesan = 'Data belum tersedia. Data akan muncul setelah proses harian berikutnya selesai.';
    pasangFetch({ '/api/pairs': () => jawaban({ galat: 'data_belum_tersedia', pesan }, 503) });
    const Halaman = await muat('page');
    render(<Halaman />);
    expect(await screen.findByRole('alert')).toHaveTextContent(pesan);
  });

  it('TC-SB-04: API mati tanpa cadangan menampilkan keadaan gagal', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('gagal'); }));
    const Halaman = await muat('page');
    render(<Halaman />);
    expect(await screen.findByRole('alert')).toHaveTextContent(/Tidak dapat menghubungi layanan data/);
  });

  it('TC-SB-05: API mati dengan cadangan menampilkan data terakhir dan tanggalnya (subbab 3.5.6)', async () => {
    pasangFetch();
    const Halaman = await muat('page');
    const { unmount } = render(<Halaman />);
    await screen.findAllByText(/Harga saat ini/);
    await screen.findByText('perkiraan');
    unmount();

    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('gagal'); }));
    render(<Halaman />);
    expect(await screen.findByText(/Layanan data sedang tidak merespons.*1 November 2026/)).toBeInTheDocument();
    expect(screen.getAllByText(/Harga saat ini/).length).toBe(3);
  });

  it('TC-SB-06: tanggal_data yang tertinggal menampilkan keterangan belum mutakhir', async () => {
    vi.setSystemTime(new Date('2026-11-05T10:00:00Z'));
    pasangFetch();
    const Halaman = await muat('page');
    render(<Halaman />);
    expect(await screen.findByText(/Data belum mutakhir.*1 November 2026/)).toBeInTheDocument();
  });

  it('TC-SB-07: Kalkulator mengirim teks apa adanya dan menampilkan pesan dari backend (KF-09)', async () => {
    const pesan = 'Gunakan angka, dengan koma sebagai pemisah desimal. Contoh: 0,25';
    const f = pasangFetch({ '/api/risiko/portofolio': () => jawaban({ galat: 'bukan_angka', pesan }, 422) });
    const Halaman = await muat('kalkulator-risiko/page');
    render(<Halaman />);
    const btc = await screen.findByLabelText(/Jumlah BTC yang dimiliki/i);
    expect(btc).toHaveAttribute('inputmode', 'decimal');
    fireEvent.change(btc, { target: { value: '1.000,5' } });
    expect(btc).toHaveValue('1.000,5');
    expect(await screen.findByRole('alert')).toHaveTextContent(pesan);
    const kirim = f.mock.calls.filter(([u]) => u === '/api/risiko/portofolio').at(-1);
    expect(JSON.parse(kirim?.[1]?.body as string).kepemilikan.BTCUSDT).toBe('1.000,5');
  });

  it('TC-SB-08: MDD rupiah kalkulator mengacu pada nilai portofolio saat ini (KF-10, KF-11)', async () => {
    pasangFetch();
    const Halaman = await muat('kalkulator-risiko/page');
    render(<Halaman />);
    expect(await screen.findByText('Rp 100.000.000')).toBeInTheDocument();
    expect(screen.getByText(/20,00% dari nilai portofolio saat ini/)).toBeInTheDocument();
    expect(screen.getByText('2 Juni 2026')).toBeInTheDocument();
    expect(screen.getByText('−Rp 25.000.000')).toBeInTheDocument();
  });

  it('TC-SB-09: contoh_pelanggaran null tidak menampilkan angka', async () => {
    pasangFetch({ '/api/risiko/portofolio': () => jawaban({ ...(JAWAB['/api/risiko/portofolio'] as object), contoh_pelanggaran: null }) });
    const Halaman = await muat('kalkulator-risiko/page');
    render(<Halaman />);
    expect(await screen.findByText(/tidak ada hari yang kerugiannya melampaui batas/)).toBeInTheDocument();
  });

  it('TC-SB-10: Isian kalkulator tidak tersimpan di peramban', async () => {
    pasangFetch();
    const Halaman = await muat('kalkulator-risiko/page');
    render(<Halaman />);
    const btc = await screen.findByLabelText(/Jumlah BTC yang dimiliki/i);
    fireEvent.change(btc, { target: { value: '7,77' } });
    await waitFor(() => expect(screen.getByText('Rp 100.000.000')).toBeInTheDocument());
    expect(JSON.stringify({ ...localStorage })).not.toContain('7,77');
  });

  it('TC-SB-11: Akurasi arah Naive tertulis tidak berlaku, MAE dan RMSE dalam USDT (KF-12)', async () => {
    pasangFetch();
    const Halaman = await muat('performa-model/page');
    render(<Halaman />);
    expect(await screen.findByText('tidak berlaku*')).toBeInTheDocument();
    expect(screen.getByText(/Arah benar tidak berlaku untuk naive random walk/)).toBeInTheDocument();
    expect(screen.getByText('1.478,10 USDT')).toBeInTheDocument();
    expect(screen.getAllByText(/Deret perkiraan harian belum disediakan/).length).toBe(2);
  });

  it('TC-SB-12: Validasi menampilkan tiga baris portofolio acuan tanpa pilihan aset (KF-14)', async () => {
    pasangFetch();
    const Halaman = await muat('validasi/page');
    render(<Halaman />);
    expect(await screen.findByText(/Hasil uji Kupiec — portofolio acuan/)).toBeInTheDocument();
    expect(screen.getAllByText('Lolos').length).toBe(3);
    expect(screen.queryByRole('button', { name: 'ETH' })).not.toBeInTheDocument();
    expect(screen.getAllByText(/dari 274 hari/).length).toBe(3);
  });
});
