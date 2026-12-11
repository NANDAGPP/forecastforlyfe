/**
 * lib/api.ts
 * ─────────────────────────────────────────────────────────────
 * Data tiruan dan pemanggilan backend untuk seluruh halaman.
 * Halaman pengguna memanggil /api di domain yang sama lewat
 * fungsi ambil*; mode contoh memakai fungsi contoh*.
 * ─────────────────────────────────────────────────────────────
 */

import { rng, series } from './rng';
import type { PeranAktor } from './auth';

// ── Mode data contoh ────────────────────────────────────────
// NEXT_PUBLIC_SAMPLE_MODE=false saat build mengaktifkan data asli dan penjagaan rute.
export const SAMPLE_MODE = process.env.NEXT_PUBLIC_SAMPLE_MODE !== 'false';

// ── Warna referensi (CSS custom properties) ─────────────────
export const UP = 'var(--up)';
export const DOWN = 'var(--down)';
export const RISK = 'var(--risk)';
export const INK = 'var(--ink)';

// ═════════════════════════════════════════════════════════════
//  DASBOR — KF-02 s.d. KF-08
// ═════════════════════════════════════════════════════════════

export const DASHBOARD_ASSETS = [
  {
    id: 'BTC', pair: 'BTC/USDT', short: 'BTC', price: 1752430000, chg: 1.86, fc: 1786900000, mape: 2.4, seed: 7,
    models: [['LSTM', 1791200000, 41], ['GRU', 1778400000, 33], ['XGBoost', 1774050000, 26]] as [string, number, number][],
  },
  {
    id: 'ETH', pair: 'ETH/USDT', short: 'ETH', price: 62480000, chg: -0.94, fc: 61905000, mape: 3.1, seed: 23,
    models: [['LSTM', 61620000, 29], ['GRU', 62140000, 38], ['XGBoost', 61980000, 33]] as [string, number, number][],
  },
  {
    id: 'BNB', pair: 'BNB/USDT', short: 'BNB', price: 11235000, chg: 0.42, fc: 11310500, mape: 3.8, seed: 55,
    models: [['LSTM', 11352000, 24], ['GRU', 11284000, 31], ['XGBoost', 11301000, 45]] as [string, number, number][],
  },
];

export const RISK_META = [
  {
    label: 'Potensi kerugian maksimum', tech: 'VaR 95%',
    plain: 'Dalam 95 dari 100 hari, kerugian diperkirakan tidak melebihi angka ini.',
    tip: 'Potensi kerugian maksimum (istilah teknis: Value at Risk / VaR 95%) adalah batas kerugian harian yang jarang dilewati. Dari 100 hari, sekitar 95 hari kerugian Anda diperkirakan lebih kecil dari angka ini. Sisanya, 5 hari, bisa lebih besar.',
  },
  {
    label: 'Rata-rata kerugian bila melampaui batas', tech: 'CVaR 95%',
    plain: 'Bila hari buruk itu terjadi, sebesar inilah kerugian rata-ratanya.',
    tip: 'Rata-rata kerugian bila melampaui batas (istilah teknis: Conditional VaR / Expected Shortfall) menjawab pertanyaan: kalau kerugian ternyata melewati batas tadi, seberapa besar rata-ratanya? Angka ini selalu lebih besar daripada potensi kerugian maksimum.',
  },
  {
    label: 'Penurunan terdalam yang pernah terjadi', tech: 'Maximum Drawdown',
    plain: 'Jarak dari nilai puncak ke titik terendah sesudahnya, pada data historis. Nilai Rupiah dihitung dari nilai contoh portofolio.',
    tip: 'Penurunan terdalam yang pernah terjadi (istilah teknis: Maximum Drawdown) mengukur seberapa jauh harga pernah jatuh dari puncaknya sebelum kembali naik, berdasarkan data masa lalu. Ini bukan ramalan, melainkan catatan sejarah.',
  },
];

export const DASHBOARD_GLOSSARY: Record<string, [string, string]> = {
  LSTM: ['LSTM', 'Model pembelajaran mesin yang mengingat pola urutan harga dalam jangka panjang (istilah teknis: Long Short-Term Memory). Ia cenderung baik saat harga bergerak dalam tren yang jelas.'],
  GRU: ['GRU', 'Model sejenis LSTM namun lebih sederhana (istilah teknis: Gated Recurrent Unit). Biasanya lebih tenang saat harga bergerak naik-turun tanpa arah.'],
  XGBoost: ['XGBoost', 'Model berbasis pohon keputusan yang membaca indikator-indikator harga sebagai masukan. Ia tidak melihat urutan waktu seperti dua model sebelumnya.'],
  Gabungan: ['Gabungan', 'Hasil akhir: rata-rata ketiga perkiraan model, ditimbang sesuai ketepatan masing-masing model belakangan ini. Angka inilah yang ditampilkan sebagai perkiraan harga besok.'],
  bobot: ['Mengapa bobotnya berbeda?', 'Bobot dihitung ulang setiap hari dari tingkat kesalahan tiap model pada 30 hari terakhir. Model yang belakangan lebih sering tepat mendapat bobot lebih besar. Karena itu bobot hari ini bisa berbeda dari kemarin.'],
  sentimen: ['Sentimen pasar', 'Skor 0–100 yang merangkum suasana hati pasar dari beberapa sumber publik: pergerakan harga, volume, dan volatilitas. Skor rendah berarti pelaku pasar sedang takut, skor tinggi berarti terlalu percaya diri. Skor ini bukan perkiraan harga.'],
  kalkulator: ['Hitung untuk portofolio saya', 'Membuka kalkulator risiko portofolio. Di sana Anda memasukkan jumlah kepemilikan tiap aset, lalu ketiga ukuran risiko dihitung ulang dalam Rupiah.'],
};

/** KF-07: Indikator risiko PORTOFOLIO ACUAN (bobot seimbang 1/3 tiap aset, diseimbangkan ulang harian) */
export function dashboardRiskOf(n: number = 180) {
  const btc = series(7, 1752430000, n);
  const eth = series(23, 62480000, n);
  const bnb = series(55, 11235000, n);

  const rets: number[] = [];
  for (let t = 1; t < btc.length; t++) {
    const rBtc = (btc[t] - btc[t - 1]) / btc[t - 1];
    const rEth = (eth[t] - eth[t - 1]) / eth[t - 1];
    const rBnb = (bnb[t] - bnb[t - 1]) / bnb[t - 1];
    rets.push((rBtc + rEth + rBnb) / 3);
  }

  const sorted = rets.slice().sort((a, b) => a - b);
  const k = Math.max(0, Math.floor(0.05 * sorted.length) - 1);
  const tail = sorted.slice(0, k + 1);
  const varPct = -sorted[k] * 100;
  const cvarPct = -(tail.reduce((x, y) => x + y, 0) / tail.length) * 100;

  let cum = 1.0, peak = 1.0, maxDd = 0;
  for (let t = 0; t < rets.length; t++) {
    cum *= (1 + rets[t]);
    if (cum > peak) peak = cum;
    const d = (peak - cum) / peak;
    if (d > maxDd) maxDd = d;
  }
  const ddPct = maxDd * 100;

  return [varPct, cvarPct, ddPct];
}

export function sentimentHistory(end: number, n: number) {
  const rnd = rng(97);
  const out: number[] = [];
  let v = 58;
  for (let i = 0; i < n; i++) {
    v += (rnd() - 0.5) * 11 - (v - 44) * 0.06;
    out.push(Math.max(22, Math.min(68, v)));
  }
  out.push(end);
  return out;
}

// ═════════════════════════════════════════════════════════════
//  KALKULATOR RISIKO — KF-09 s.d. KF-11
// ═════════════════════════════════════════════════════════════

export const KALKULATOR_ASSETS = [
  { id: 'BTC', pair: 'BTC/USDT', short: 'BTC', price: 1752430000, seed: 7, step: 0.001, def: 0.05 },
  { id: 'ETH', pair: 'ETH/USDT', short: 'ETH', price: 62480000, seed: 23, step: 0.01, def: 0.8 },
  { id: 'BNB', pair: 'BNB/USDT', short: 'BNB', price: 11235000, seed: 55, step: 0.1, def: 4 },
];

export const KALKULATOR_GLOSSARY: Record<string, [string, string]> = {
  var: [
    'Potensi kerugian maksimum (VaR 95%)',
    'Batas kerugian harian yang jarang dilewati. Dari 100 hari, sekitar 95 hari kerugian Anda diperkirakan lebih kecil dari angka ini. Sisanya, 5 hari, bisa lebih besar. Angka ini dihitung dari hasil harian 250 hari terakhir pada peringkat 5 persen terburuk, sesudah disesuaikan dengan gejolak pasar terkini.',
  ],
  cvar: [
    'Rata-rata kerugian bila melampaui batas (CVaR 95%)',
    'Menjawab pertanyaan: kalau kerugian ternyata melewati batas tadi, seberapa besar rata-ratanya? Dihitung sebagai rata-rata dari seluruh hari yang kerugiannya melebihi batas. Angka ini selalu lebih besar daripada potensi kerugian maksimum.',
  ],
  dd: [
    'Penurunan terdalam yang pernah terjadi (Maximum Drawdown)',
    'Mengukur seberapa jauh nilai portofolio pernah jatuh dari puncaknya sebelum kembali naik, berdasarkan data 250 hari terakhir. Ini bukan ramalan, melainkan catatan sejarah. Nilai Rupiah mengacu pada nilai portofolio Anda saat ini, bukan pada nilai puncak.',
  ],
};

// ═════════════════════════════════════════════════════════════
//  PERFORMA MODEL — KF-12, KF-13
// ═════════════════════════════════════════════════════════════

export const PERFORMA_ASSETS = [
  { pair: 'BTC/USDT', short: 'BTC', price: 1752430000, seed: 7, scale: 1 },
  { pair: 'ETH/USDT', short: 'ETH', price: 62480000, seed: 23, scale: 1.28 },
  { pair: 'BNB/USDT', short: 'BNB', price: 11235000, seed: 55, scale: 1.55 },
];

export const PERFORMA_MODELS = [
  { name: 'Gabungan tiga model', tag: 'ensemble', kind: 'main' as const, mape: 2.4, mae: 2.1, dir: 58.9, note: 'Rata-rata tertimbang dari LSTM, GRU, dan XGBoost.' },
  { name: 'LSTM', tag: 'pembelajaran mesin', kind: 'ml' as const, mape: 2.7, mae: 2.4, dir: 57.2, note: 'Mengingat pola urutan harga jangka panjang.' },
  { name: 'GRU', tag: 'pembelajaran mesin', kind: 'ml' as const, mape: 2.9, mae: 2.5, dir: 56.1, note: 'Serupa LSTM, strukturnya lebih sederhana.' },
  { name: 'XGBoost', tag: 'pembelajaran mesin', kind: 'ml' as const, mape: 3.1, mae: 2.7, dir: 54.8, note: 'Membaca indikator harga, tanpa urutan waktu.' },
  { name: 'ARIMA', tag: 'pembanding', kind: 'base' as const, mape: 3.5, mae: 3.0, dir: 52.8, note: 'Model statistik klasik yang memodelkan tren dan korelasi antar waktu.' },
  { name: 'Naive random walk', tag: 'pembanding', kind: 'base' as const, mape: 3.9, mae: 3.4, dir: 50.6, note: 'Menyalin harga hari ini sebagai perkiraan besok.' },
];

export const PERFORMA_GLOSSARY: Record<string, [string, string]> = {
  mape: [
    'Rata-rata kesalahan (MAPE)',
    'Rata-rata seberapa jauh perkiraan meleset dari harga sebenarnya, dinyatakan dalam persen. Kesalahan 2 persen berarti perkiraan rata-rata meleset sekitar 2 persen dari harga, ke atas maupun ke bawah. Semakin kecil semakin baik.',
  ],
  mae: [
    'Selisih mutlak rata-rata (MAE)',
    'Rata-rata jarak antara perkiraan dan harga sebenarnya dalam USDT, tanpa membedakan arah kesalahan (atas atau bawah). Berbeda dari RMSE yang memberi bobot lebih besar pada kesalahan yang besar. Semakin kecil semakin baik.',
  ],
  arah: [
    'Arah benar',
    'Seberapa sering model menebak dengan benar bahwa harga akan naik atau turun, tanpa memperhatikan besarnya. Menebak secara acak akan menghasilkan sekitar 50 persen. Angka 55 persen berarti model benar pada sekitar 55 dari 100 hari.',
  ],
  rmse: [
    'Selisih rata-rata (RMSE)',
    'Rata-rata jarak antara perkiraan dan harga sebenarnya, dinyatakan dalam USDT. Ukuran ini memberi bobot lebih besar pada kesalahan yang besar, sehingga satu hari yang meleset jauh akan menaikkan angka ini lebih banyak daripada beberapa hari yang meleset sedikit.',
  ],
};

/** KF-13 — Riwayat pergerakan bobot ensemble sepanjang periode pengujian */
export function weightHistory(n: number = 180) {
  const rnd = rng(314);
  const out: { day: number; lstm: number; gru: number; xgboost: number }[] = [];
  let wL = 41, wG = 33, wX = 26;
  for (let i = 0; i < n; i++) {
    wL += (rnd() - 0.5) * 4.5;
    wG += (rnd() - 0.5) * 3.8;
    wX += (rnd() - 0.5) * 4.0;
    wL = Math.max(18, Math.min(52, wL));
    wG = Math.max(16, Math.min(48, wG));
    wX = Math.max(14, Math.min(46, wX));
    const total = wL + wG + wX;
    out.push({
      day: i,
      lstm: Math.round((wL / total) * 1000) / 10,
      gru: Math.round((wG / total) * 1000) / 10,
      xgboost: Math.round((wX / total) * 1000) / 10,
    });
  }
  return out;
}

// ═════════════════════════════════════════════════════════════
//  VALIDASI — KF-14  (Uji Kupiec / POF)
// ═════════════════════════════════════════════════════════════

export type KupiecResult = {
  asset: string;
  pair: string;
  method: string;
  confidence: number;
  totalDays: number;
  expectedViolations: number;
  actualViolations: number;
  lrStatistic: number;
  criticalValue: number;
  pValue: number;
  pass: boolean;
  violationDays: number[];
};

export function kupiecTestResults(): KupiecResult[] {
  const specs = [
    { asset: 'BTC', pair: 'BTC/USDT' },
    { asset: 'ETH', pair: 'ETH/USDT' },
    { asset: 'BNB', pair: 'BNB/USDT' },
  ];
  const methods = [
    'Simulasi historis dasar',
    'FHS tanpa penyesuaian rata-rata',
    'FHS dengan penyesuaian rata-rata',
  ];
  const totalDays = 180;
  const p0 = 0.05;
  const expected = Math.round(totalDays * p0); // 9
  const critical = 3.841; // chi-squared(1) at 95%

  // pre-determined realistic violation counts (most pass, a couple marginal)
  const counts = [
    [8, 10, 9],  // BTC: all reasonable
    [7, 11, 8],  // ETH: all reasonable
    [12, 9, 10], // BNB: 12 is slightly high but still passes
  ];

  const rnd = rng(2718);
  const results: KupiecResult[] = [];

  for (let a = 0; a < 3; a++) {
    for (let m = 0; m < 3; m++) {
      const N = counts[a][m];
      const pHat = N / totalDays;
      const lr = N > 0 && N < totalDays
        ? 2 * (N * Math.log(pHat / p0) + (totalDays - N) * Math.log((1 - pHat) / (1 - p0)))
        : 0;
      const lrAbs = Math.abs(Math.round(lr * 1000) / 1000);
      const pass = lrAbs < critical;

      // approximate p-value from chi-squared(1)
      const x = lrAbs;
      const pVal = Math.max(0.001, Math.exp(-0.5 * x) * (1 + 0.33 * x));
      const pValue = Math.min(0.999, Math.round(pVal * 1000) / 1000);

      // generate violation days spread across the period
      const days: number[] = [];
      for (let v = 0; v < N; v++) {
        let d = Math.floor(rnd() * totalDays);
        while (days.includes(d)) d = (d + 1) % totalDays;
        days.push(d);
      }
      days.sort((a, b) => a - b);

      results.push({
        asset: specs[a].asset,
        pair: specs[a].pair,
        method: methods[m],
        confidence: 95,
        totalDays,
        expectedViolations: expected,
        actualViolations: N,
        lrStatistic: lrAbs,
        criticalValue: critical,
        pValue,
        pass,
        violationDays: days,
      });
    }
  }
  return results;
}

// ═════════════════════════════════════════════════════════════
//  CARA KERJA SISTEM — KF-15
// ═════════════════════════════════════════════════════════════

export const TRACKS = [
  {
    kicker: 'Jalur pertama', title: 'Perkiraan harga besok', dot: 'var(--up)',
    steps: [
      { n: '1', title: 'Menyiapkan data', body: 'Harga harian dan indeks sentimen dirapikan, lalu diubah ke bentuk yang bisa dibaca model: perubahan harian, rata-rata bergerak, dan beberapa indikator umum.' },
      { n: '2', title: 'Tiga model menghitung sendiri-sendiri', body: 'LSTM, GRU, dan XGBoost masing-masing menghasilkan satu angka perkiraan. Ketiganya tidak saling melihat hasil yang lain.' },
      { n: '3', title: 'Menggabungkan dengan bobot', body: 'Ketiga angka dirata-rata, tetapi model yang belakangan lebih sering tepat diberi bobot lebih besar. Bobot dihitung ulang setiap hari dari kesalahan 30 hari terakhir.' },
    ],
    output: 'Satu angka perkiraan untuk besok, disertai rentang kemungkinan berdasarkan rata-rata kesalahan pengujian.',
  },
  {
    kicker: 'Jalur kedua', title: 'Ukuran risiko', dot: 'var(--risk)',
    steps: [
      { n: '1', title: 'Menghitung untung rugi harian', body: 'Nilai portofolio dihitung ulang untuk setiap hari pada 250 hari terakhir, lalu selisih antar hari dicatat sebagai untung atau rugi.' },
      { n: '2', title: 'Mengurutkan dari terburuk', body: 'Seluruh hasil harian diurutkan. Nilai pada peringkat 5 persen terburuk menjadi batas kerugian, dan rata-rata di bawah batas itu menjadi kerugian bila batas terlampaui.' },
      { n: '3', title: 'Menelusuri penurunan terdalam', body: 'Nilai portofolio ditelusuri dari puncak ke titik terendah sesudahnya, untuk mengetahui penurunan terburuk yang pernah terjadi.' },
    ],
    output: 'Tiga angka dalam Rupiah: batas kerugian, kerugian bila batas terlampaui, dan penurunan terdalam.',
  },
];

export const FAQS = [
  { q: 'Mengapa perkiraannya bisa meleset?', a: 'Model belajar dari pola harga masa lalu. Ketika terjadi hal yang belum pernah ada dalam data itu, misalnya perubahan aturan atau kabar besar yang mendadak, model tidak memiliki rujukan dan perkiraannya bisa jauh dari kenyataan. Pada pengujian, rata-rata kesalahannya sekitar 2 sampai 4 persen tergantung asetnya.' },
  { q: 'Mengapa bobot ketiga model berubah setiap hari?', a: 'Tidak ada satu model yang selalu unggul. Ada masa harga bergerak dalam tren jelas, dan ada masa harga naik turun tanpa arah. Model yang cocok untuk keadaan pertama belum tentu cocok untuk yang kedua. Dengan menimbang ulang setiap hari berdasarkan ketepatan 30 hari terakhir, sistem mengikuti keadaan pasar yang sedang berlangsung.' },
  { q: 'Apakah angka risiko berarti kerugian saya tidak akan melebihi itu?', a: 'Tidak. Batas kerugian adalah nilai yang jarang dilewati, bukan yang tidak mungkin dilewati. Dari 100 hari, sekitar 5 hari akan melewatinya, dan pada hari-hari itu kerugiannya bisa jauh lebih besar. Karena itu ditampilkan juga rata-rata kerugian saat batas terlampaui.' },
  { q: 'Dari mana skor sentimen berasal?', a: 'Skor 0 sampai 100 dihitung dari beberapa sumber publik: seberapa besar pergerakan harga, volume perdagangan, dan tingkat gejolaknya. Skor rendah menandakan pelaku pasar sedang takut, skor tinggi menandakan terlalu percaya diri. Skor ini menggambarkan suasana pasar, bukan arah harga.' },
  { q: 'Apakah data saya disimpan?', a: 'Platform ini tidak meminta pendaftaran akun dan tidak menyimpan angka yang Anda masukkan pada kalkulator. Perhitungan berlangsung selama halaman terbuka, dan hilang saat halaman ditutup.' },
  { q: 'Mengapa tidak ada tombol beli atau jual?', a: 'Platform ini dibangun untuk penelitian mengenai keterpahaman keluaran model, bukan sebagai layanan keuangan. Menambahkan fasilitas transaksi akan mengubah sifatnya dan menimbulkan kewajiban perizinan yang berada di luar lingkup penelitian ini.' },
];

export const LIMITS = [
  { title: 'Hanya sehari ke depan', body: 'Model dilatih untuk memperkirakan harga penutupan besok. Perkiraan untuk seminggu atau sebulan ke depan tidak tersedia, karena ketepatannya menurun tajam seiring bertambahnya jarak waktu.' },
  { title: 'Tiga aset saja', body: 'Sistem diuji pada BTC, ETH, dan BNB. Aset lain memiliki pola dan tingkat gejolak berbeda, sehingga model ini belum tentu berlaku untuknya.' },
  { title: 'Tidak membaca berita', body: 'Masukan model hanya berupa angka harga, turunannya, dan indeks sentimen. Kabar, kebijakan, dan peristiwa di luar itu tidak diperhitungkan, padahal keduanya sering menjadi penyebab pergerakan terbesar.' },
];

// ═════════════════════════════════════════════════════════════
//  PENGELOLAAN ADMINISTRATOR & SUPER ADMIN — KF-16 s.d. KF-21
// ═════════════════════════════════════════════════════════════

// ── KF-16: Status Proses Batch Harian ────────────────────────
export type BatchStatusRecord = {
  tanggal: string;
  mulai: string;
  selesai?: string;
  lama_detik: number;
  status: 'berhasil' | 'gagal' | 'berjalan';
  catatan: string | null;
};

export type BatchStatusResponse = {
  terakhir: BatchStatusRecord;
  riwayat: BatchStatusRecord[];
};

export const INITIAL_BATCH_STATUS: BatchStatusResponse = {
  terakhir: {
    tanggal: '2026-09-29',
    mulai: '2026-09-29T00:05:00Z',
    selesai: '2026-09-29T00:11:32Z',
    lama_detik: 392,
    status: 'berhasil',
    catatan: null,
  },
  riwayat: [
    {
      tanggal: '2026-09-28',
      mulai: '2026-09-28T00:05:00Z',
      lama_detik: 377,
      status: 'berhasil',
      catatan: null,
    },
    {
      tanggal: '2026-09-27',
      mulai: '2026-09-27T00:05:00Z',
      lama_detik: 127,
      status: 'gagal',
      catatan: 'API bursa tidak merespons setelah tiga kali percobaan.',
    },
    {
      tanggal: '2026-09-26',
      mulai: '2026-09-26T00:05:00Z',
      lama_detik: 412,
      status: 'berhasil',
      catatan: null,
    },
    {
      tanggal: '2026-09-25',
      mulai: '2026-09-25T00:05:00Z',
      lama_detik: 385,
      status: 'berhasil',
      catatan: null,
    },
    {
      tanggal: '2026-09-24',
      mulai: '2026-09-24T00:05:00Z',
      lama_detik: 431,
      status: 'berhasil',
      catatan: null,
    },
    {
      tanggal: '2026-09-23',
      mulai: '2026-09-23T00:05:00Z',
      lama_detik: 216,
      status: 'gagal',
      catatan: 'Galat integritas data: Ketidaksesuaian data candlestick dari sumber',
    },
    {
      tanggal: '2026-09-22',
      mulai: '2026-09-22T00:05:00Z',
      lama_detik: 399,
      status: 'berhasil',
      catatan: null,
    },
    {
      tanggal: '2026-09-21',
      mulai: '2026-09-21T00:05:00Z',
      lama_detik: 364,
      status: 'berhasil',
      catatan: null,
    },
    {
      tanggal: '2026-09-20',
      mulai: '2026-09-20T00:05:00Z',
      lama_detik: 448,
      status: 'berhasil',
      catatan: null,
    },
    {
      tanggal: '2026-09-19',
      mulai: '2026-09-19T00:05:00Z',
      lama_detik: 382,
      status: 'berhasil',
      catatan: null,
    },
    {
      tanggal: '2026-09-18',
      mulai: '2026-09-18T00:05:00Z',
      lama_detik: 420,
      status: 'berhasil',
      catatan: null,
    },
    {
      tanggal: '2026-09-17',
      mulai: '2026-09-17T00:05:00Z',
      lama_detik: 368,
      status: 'berhasil',
      catatan: null,
    },
    {
      tanggal: '2026-09-16',
      mulai: '2026-09-16T00:05:00Z',
      lama_detik: 395,
      status: 'berhasil',
      catatan: null,
    },
  ],
};

// ── KF-17: Pemicu Pelatihan Ulang Model ───────────────────────
export type RetrainResponse = {
  diterima: boolean;
  id_proses: string;
  pesan: string;
};

// ── KF-18: Pengelolaan Daftar Pair ───────────────────────────
export type MonitoredPair = {
  pair: string;
  nama: string;
  dipantau: boolean;
  data_mulai: string;
  data_terakhir: string;
};

export const INITIAL_PAIRS: MonitoredPair[] = [
  {
    pair: 'BTCUSDT',
    nama: 'Bitcoin',
    dipantau: true,
    data_mulai: '2021-01-01',
    data_terakhir: '2026-09-28',
  },
  {
    pair: 'ETHUSDT',
    nama: 'Ethereum',
    dipantau: true,
    data_mulai: '2021-01-01',
    data_terakhir: '2026-09-28',
  },
  {
    pair: 'BNBUSDT',
    nama: 'BNB Coin',
    dipantau: true,
    data_mulai: '2021-01-01',
    data_terakhir: '2026-09-28',
  },
];

// ── KF-19: Pengelolaan Akun Administrator ────────────────────
export type AdminAccount = {
  id: string;
  nama: string;
  surel: string;
  peran: PeranAktor;
  aktif: boolean;
  dibuat: string;
  terakhir_masuk: string | null;
};

export const INITIAL_ACCOUNTS: AdminAccount[] = [
  {
    id: 'adm-01',
    nama: 'Operator Harian',
    surel: 'admin@contoh',
    peran: 'ADMINISTRATOR',
    aktif: true,
    dibuat: '2026-09-01T03:00:00Z',
    terakhir_masuk: '2026-09-29T01:12:00Z',
  },
  {
    id: 'adm-02',
    nama: 'Operator Cadangan',
    surel: 'operator2@contoh',
    peran: 'ADMINISTRATOR',
    aktif: true,
    dibuat: '2026-09-05T08:30:00Z',
    terakhir_masuk: '2026-09-28T14:20:00Z',
  },
  {
    id: 'super-01',
    nama: 'Super Administrator Utama',
    surel: 'superadmin@contoh',
    peran: 'SUPER_ADMINISTRATOR',
    aktif: true,
    dibuat: '2026-08-15T00:00:00Z',
    terakhir_masuk: '2026-09-30T06:00:00Z',
  },
];

// ── KF-20: Konfigurasi Operasional Sistem ────────────────────
export type OperationalConfig = {
  tingkat_kepercayaan: number;
  jendela_bobot_hari: number;
  portofolio_ilustratif: number;
  waktu_batch: string;
};

export const INITIAL_CONFIG: OperationalConfig = {
  tingkat_kepercayaan: 0.95,
  jendela_bobot_hari: 30,
  portofolio_ilustratif: 100000000,
  waktu_batch: '00:05',
};

// ── KF-21: Log Tindakan Administrator ────────────────────────
export type AuditLogEntry = {
  waktu: string;
  aktor: string;
  tindakan: string;
  sasaran: string;
  hasil: 'berhasil' | 'gagal';
};

export type AuditLogResponse = {
  total: number;
  halaman: number;
  data: AuditLogEntry[];
};

export const INITIAL_AUDIT_LOGS: AuditLogEntry[] = [
  {
    waktu: '2026-09-29T08:12:00Z',
    aktor: 'admin@contoh',
    tindakan: 'Memicu pelatihan ulang model',
    sasaran: 'BTC/USDT',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-28T21:40:00Z',
    aktor: 'admin@contoh',
    tindakan: 'Memicu pelatihan ulang model',
    sasaran: 'ETH/USDT',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-28T14:03:00Z',
    aktor: 'superadmin@contoh',
    tindakan: 'Mengubah nilai portofolio ilustratif pada dasbor',
    sasaran: 'Rp 100.000.000 → Rp 150.000.000',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-28T10:15:00Z',
    aktor: 'admin@contoh',
    tindakan: 'Menambah pasangan aset',
    sasaran: 'ADA/USDT',
    hasil: 'gagal',
  },
  {
    waktu: '2026-09-27T16:20:00Z',
    aktor: 'superadmin@contoh',
    tindakan: 'Mengubah waktu eksekusi batch',
    sasaran: '00:00 → 00:05 WIB',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-27T01:30:00Z',
    aktor: 'admin@contoh',
    tindakan: 'Memicu pelatihan ulang model',
    sasaran: 'BTC/USDT',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-26T11:00:00Z',
    aktor: 'superadmin@contoh',
    tindakan: 'Mengubah panjang jendela bobot',
    sasaran: 'Jendela bobot 120 hari (maksimum 90 hari)',
    hasil: 'gagal',
  },
  {
    waktu: '2026-09-25T14:10:00Z',
    aktor: 'superadmin@contoh',
    tindakan: 'Reset kata sandi administrator',
    sasaran: 'adm-02 (operator2@contoh)',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-25T09:45:00Z',
    aktor: 'admin@contoh',
    tindakan: 'Memicu pelatihan ulang model',
    sasaran: 'ETH/USDT',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-24T17:30:00Z',
    aktor: 'superadmin@contoh',
    tindakan: 'Memperbarui nama akun administrator',
    sasaran: 'adm-01 (Operator Harian)',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-24T08:05:00Z',
    aktor: 'admin@contoh',
    tindakan: 'Memicu pelatihan ulang model',
    sasaran: 'BNB/USDT',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-23T08:15:00Z',
    aktor: 'admin@contoh',
    tindakan: 'Memicu pelatihan ulang model',
    sasaran: 'BTC/USDT',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-22T15:20:00Z',
    aktor: 'superadmin@contoh',
    tindakan: 'Memperbarui alamat surel administrator',
    sasaran: 'adm-02 (operator2@forecatforlyfe.id)',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-22T13:40:00Z',
    aktor: 'admin@contoh',
    tindakan: 'Memicu pelatihan ulang model',
    sasaran: 'BNB/USDT',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-21T10:00:00Z',
    aktor: 'superadmin@contoh',
    tindakan: 'Menonaktifkan akun administrator',
    sasaran: 'adm-02 (operator2@contoh)',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-21T07:30:00Z',
    aktor: 'admin@contoh',
    tindakan: 'Memicu pelatihan ulang model',
    sasaran: 'ETH/USDT',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-20T16:45:00Z',
    aktor: 'admin@contoh',
    tindakan: 'Memicu pelatihan ulang model',
    sasaran: 'BNB/USDT',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-20T11:10:00Z',
    aktor: 'superadmin@contoh',
    tindakan: 'Mengaktifkan kembali akun administrator',
    sasaran: 'adm-02 (operator2@contoh)',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-19T14:25:00Z',
    aktor: 'admin@contoh',
    tindakan: 'Mengaktifkan kembali pemantauan pasangan aset',
    sasaran: 'BNB/USDT',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-18T18:00:00Z',
    aktor: 'admin@contoh',
    tindakan: 'Menonaktifkan pemantauan pasangan aset',
    sasaran: 'BNB/USDT',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-17T09:12:00Z',
    aktor: 'admin@contoh',
    tindakan: 'Memicu pelatihan ulang model',
    sasaran: 'BTC/USDT',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-16T00:07:30Z',
    aktor: 'admin@contoh',
    tindakan: 'Memicu pelatihan ulang model',
    sasaran: 'BTC/USDT (ditolak karena proses batch harian sedang berjalan)',
    hasil: 'gagal',
  },
  {
    waktu: '2026-09-15T11:20:00Z',
    aktor: 'admin@contoh',
    tindakan: 'Memicu pelatihan ulang model',
    sasaran: 'ETH/USDT',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-14T08:30:00Z',
    aktor: 'superadmin@contoh',
    tindakan: 'Memperbarui nama akun administrator',
    sasaran: 'adm-02 (Operator Cadangan)',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-12T13:15:00Z',
    aktor: 'superadmin@contoh',
    tindakan: 'Mengubah nilai portofolio ilustratif pada dasbor',
    sasaran: 'Rp 75.000.000 → Rp 100.000.000',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-10T10:00:00Z',
    aktor: 'admin@contoh',
    tindakan: 'Memicu pelatihan ulang model',
    sasaran: 'BNB/USDT',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-08T16:40:00Z',
    aktor: 'superadmin@contoh',
    tindakan: 'Reset kata sandi administrator',
    sasaran: 'adm-01 (admin@contoh)',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-05T08:30:00Z',
    aktor: 'superadmin@contoh',
    tindakan: 'Membuat akun administrator baru',
    sasaran: 'adm-02 (operator2@contoh)',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-02T14:10:00Z',
    aktor: 'superadmin@contoh',
    tindakan: 'Reset kata sandi administrator',
    sasaran: 'adm-01 (admin@contoh)',
    hasil: 'berhasil',
  },
  {
    waktu: '2026-09-01T03:00:00Z',
    aktor: 'superadmin@contoh',
    tindakan: 'Membuat akun administrator baru',
    sasaran: 'adm-01 (admin@contoh)',
    hasil: 'berhasil',
  },
];

// ═════════════════════════════════════════════════════════════
//  SAMBUNGAN KE BACKEND — halaman pengguna KF-02 s.d. KF-14
//  Dasbor, kalkulator, performa, dan validasi membaca lewat
//  fungsi di bawah. Mode contoh memakai fungsi contoh*, jadi
//  bentuk data yang diterima halaman sama pada kedua mode.
// ═════════════════════════════════════════════════════════════

const PESAN_PUTUS = 'Tidak dapat menghubungi layanan data. Periksa koneksi Anda, lalu muat ulang halaman.';
const PESAN_KOSONG = 'Data belum tersedia. Data akan muncul setelah proses harian berikutnya selesai.';
const AWALAN_CADANGAN = 'ffl-data:';
const MENIT_WIB = 7 * 60;

export class GalatApi extends Error {
  constructor(public galat: string, pesan: string, public status: number) {
    super(pesan);
  }
}

export type HasilAmbil<T> = { data: T; tanggalData: string | null; diperbarui: string | null; dariCadangan: boolean };

/** Semua galat backend berbentuk {galat, pesan}. Pesannya ditampilkan apa adanya. */
export async function panggilApi<T>(url: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url, init);
  } catch {
    throw new GalatApi('koneksi_gagal', PESAN_PUTUS, 0);
  }
  let isi: unknown;
  try {
    isi = await res.json();
  } catch {
    throw new GalatApi('jawaban_tidak_terbaca', PESAN_PUTUS, res.status);
  }
  if (!res.ok) {
    const g = isi as { galat?: string; pesan?: string };
    throw new GalatApi(g.galat ?? 'galat_server', g.pesan ?? PESAN_PUTUS, res.status);
  }
  return isi as T;
}

function bacaCadangan<T>(url: string): T | null {
  try {
    const s = localStorage.getItem(AWALAN_CADANGAN + url);
    return s ? (JSON.parse(s) as T) : null;
  } catch {
    return null;
  }
}

function tulisCadangan(url: string, isi: unknown) {
  try {
    localStorage.setItem(AWALAN_CADANGAN + url, JSON.stringify(isi));
  } catch {
    // penyimpanan peramban diblokir atau penuh: halaman tetap berjalan tanpa cadangan
  }
}

/**
 * Subbab 3.5.6: kalau API tidak merespons, tampilkan data terakhir yang tersimpan.
 * Hanya jawaban GET data publik yang disimpan. Isian kalkulator tidak pernah masuk ke sini.
 */
async function ambilGet<T>(url: string): Promise<{ isi: T; dariCadangan: boolean }> {
  try {
    const isi = await panggilApi<T>(url);
    tulisCadangan(url, isi);
    return { isi, dariCadangan: false };
  } catch (e) {
    const lama = e instanceof GalatApi && (e.status === 0 || e.status >= 500) ? bacaCadangan<T>(url) : null;
    if (lama === null) throw e;
    return { isi: lama, dariCadangan: true };
  }
}

/** Candle harian ditutup 00:00 UTC, jadi tanggal_data normalnya kemarin (UTC). */
export function dataTidakMutakhir(tanggalData: string, sekarang: Date = new Date()): boolean {
  const hariIni = Date.UTC(sekarang.getUTCFullYear(), sekarang.getUTCMonth(), sekarang.getUTCDate());
  return (hariIni - Date.parse(tanggalData + 'T00:00:00Z')) / 86400000 >= 2;
}

export function waktuWib(iso: string): string {
  const d = new Date(iso);
  const w = new Date(d.getTime() + MENIT_WIB * 60000);
  const tanggal = new Intl.DateTimeFormat('id-ID', { day: 'numeric', month: 'short', timeZone: 'UTC' }).format(w);
  const jam = String(w.getUTCHours()).padStart(2, '0') + '.' + String(w.getUTCMinutes()).padStart(2, '0');
  return `${tanggal}, ${jam} WIB`;
}

const pairTampil = (kode: string) => kode.replace('USDT', '/USDT');
const simbol = (kode: string) => kode.replace('USDT', '');

// ── Dasbor ───────────────────────────────────────────────────

export type Arah = 'naik' | 'turun' | 'datar';

export type AsetDasbor = {
  id: string; kode: string; pair: string; short: string; seed: number;
  price: number; chg: number; waktuHarga: string | null;
  close: number; tanggalClose: string | null;
  fc: number; arah: Arah; selisih: number; selisihPersen: number;
  mape: number; rentangBawah: number; rentangAtas: number;
  models: [string, number, number][];
};

export type DataDasbor = {
  aset: AsetDasbor[];
  risiko: { varPersen: number; cvarPersen: number; mddPersen: number; nilai: number };
  sentimen: { skor: number; kategori: string; riwayat: number[] };
};

export const TEKS_SENTIMEN: Record<string, string> = {
  'Sangat Takut': 'Pelaku pasar sedang sangat takut. Secara historis, keadaan seperti ini disertai pergerakan harga yang jauh lebih bergejolak dari biasanya.',
  Takut: 'Pelaku pasar sedang cenderung takut. Secara historis, keadaan seperti ini disertai pergerakan harga yang lebih bergejolak dari biasanya.',
  Netral: 'Pelaku pasar sedang berada di tengah, tidak condong takut maupun serakah.',
  Serakah: 'Pelaku pasar sedang cenderung serakah. Keadaan seperti ini sering muncul saat harga sudah naik cukup jauh.',
  'Sangat Serakah': 'Pelaku pasar sedang sangat serakah. Keadaan seperti ini sering muncul saat harga sudah naik sangat jauh.',
};

type JawabPairs = { tanggal_data: string; diperbarui: string; data: { pair: string; harga: number; perubahan_24j_persen: number; diperbarui: string }[] };
type JawabPrediksi = { tanggal_data: string; harga_terakhir: number; harga_prediksi: number; arah: Arah; selisih_absolut: number; selisih_persen: number; mape_30h: number; rentang_bawah: number; rentang_atas: number };
type JawabRincian = { model: { nama: string; harga_prediksi: number; bobot: number }[] };
type JawabAcuan = { var_persen: number; cvar_persen: number; mdd_persen: number; nilai_ilustratif: number };
type JawabSentimen = { skor: number; kategori: string; riwayat: { skor: number }[] };

export async function ambilDasbor(): Promise<HasilAmbil<DataDasbor>> {
  const [pairs, acuan, sentimen] = await Promise.all([
    ambilGet<JawabPairs>('/api/pairs'), ambilGet<JawabAcuan>('/api/risiko/acuan'), ambilGet<JawabSentimen>('/api/sentimen'),
  ]);
  if (pairs.isi.data.length === 0) throw new GalatApi('data_kosong', PESAN_KOSONG, 200);
  let dariCadangan = pairs.dariCadangan || acuan.dariCadangan || sentimen.dariCadangan;
  const aset = await Promise.all(pairs.isi.data.map(async (p): Promise<AsetDasbor> => {
    const [pr, ri] = await Promise.all([
      ambilGet<JawabPrediksi>(`/api/prediksi/${p.pair}`), ambilGet<JawabRincian>(`/api/prediksi/${p.pair}/rincian`),
    ]);
    dariCadangan = dariCadangan || pr.dariCadangan || ri.dariCadangan;
    const x = pr.isi;
    return {
      id: simbol(p.pair), kode: p.pair, pair: pairTampil(p.pair), short: simbol(p.pair), seed: 0,
      price: p.harga, chg: p.perubahan_24j_persen, waktuHarga: p.diperbarui,
      close: x.harga_terakhir, tanggalClose: x.tanggal_data,
      fc: x.harga_prediksi, arah: x.arah, selisih: x.selisih_absolut, selisihPersen: x.selisih_persen,
      mape: x.mape_30h, rentangBawah: x.rentang_bawah, rentangAtas: x.rentang_atas,
      models: ri.isi.model.map((m) => [m.nama, m.harga_prediksi, m.bobot * 100]),
    };
  }));
  const a = acuan.isi, s = sentimen.isi;
  return {
    data: {
      aset,
      risiko: { varPersen: Math.abs(a.var_persen), cvarPersen: Math.abs(a.cvar_persen), mddPersen: Math.abs(a.mdd_persen), nilai: a.nilai_ilustratif },
      sentimen: { skor: s.skor, kategori: s.kategori, riwayat: s.riwayat.map((r) => r.skor) },
    },
    tanggalData: pairs.isi.tanggal_data, diperbarui: pairs.isi.diperbarui, dariCadangan,
  };
}

export function contohDasbor(): DataDasbor {
  const [varPersen, cvarPersen, mddPersen] = dashboardRiskOf(180);
  const skor = 43;
  return {
    aset: DASHBOARD_ASSETS.map((a) => ({
      id: a.id, kode: a.id + 'USDT', pair: a.pair, short: a.short, seed: a.seed,
      price: a.price, chg: a.chg, waktuHarga: null, close: a.price, tanggalClose: null,
      fc: a.fc, arah: a.fc >= a.price ? 'naik' : 'turun', selisih: Math.abs(a.fc - a.price),
      selisihPersen: (Math.abs(a.fc - a.price) / a.price) * 100,
      mape: a.mape, rentangBawah: a.fc * (1 - a.mape / 100), rentangAtas: a.fc * (1 + a.mape / 100), models: a.models,
    })),
    risiko: { varPersen, cvarPersen, mddPersen, nilai: 100000000 },
    sentimen: { skor, kategori: 'Takut', riwayat: sentimentHistory(skor, 29) },
  };
}

export type TitikHarga = { tanggal: string; nilai: number };

export async function ambilDeret(kode: string, rentang: number): Promise<HasilAmbil<TitikHarga[]>> {
  const { isi, dariCadangan } = await ambilGet<{ tanggal_data: string; diperbarui: string; deret: { tanggal: string; penutupan: number }[] }>(
    `/api/harga/${kode}?rentang=${rentang}`
  );
  if (isi.deret.length === 0) throw new GalatApi('data_kosong', PESAN_KOSONG, 200);
  return { data: isi.deret.map((d) => ({ tanggal: d.tanggal, nilai: d.penutupan })), tanggalData: isi.tanggal_data, diperbarui: isi.diperbarui, dariCadangan };
}

export function contohDeret(seed: number, harga: number, rentang: number): TitikHarga[] {
  const penuh = series(seed, harga, 180);
  const s = penuh.slice(penuh.length - rentang);
  const hariIni = Date.now();
  return s.map((nilai, i) => ({ tanggal: new Date(hariIni - (s.length - 1 - i) * 86400000).toISOString().slice(0, 10), nilai }));
}

// ── Kalkulator ───────────────────────────────────────────────

export type AsetKalkulator = { id: string; kode: string; pair: string; short: string; price: number; contoh: string };

/** Besaran kerugian ditulis positif sebagai pecahan, seperti perhitungan halaman selama ini. */
export type HasilRisiko = {
  total: number; nilaiAset: Record<string, number>;
  varR: number; cvarR: number; mddR: number; mddUang: number;
  sebaran: number[]; hariJendela: number;
  metode: { nama: string; v: number; diusulkan: boolean }[];
  contoh: { tanggal: string; rugi: number } | null;
};

type JawabPortofolio = {
  nilai_portofolio: number; bobot_terhitung: Record<string, number>;
  varian: { nama: string; diusulkan?: boolean; var_persen: number; cvar_persen: number; mdd_persen: number }[];
  sebaran_harian: number[]; contoh_pelanggaran: { tanggal: string; kerugian_persen: number } | null;
};

const contohIsian = (a: { def: number }) => String(a.def).replace('.', ',');

export async function ambilAsetKalkulator(): Promise<HasilAmbil<AsetKalkulator[]>> {
  const hasil = await Promise.all(KALKULATOR_ASSETS.map((a) => ambilGet<JawabPrediksi>(`/api/prediksi/${a.id}USDT`)));
  return {
    data: KALKULATOR_ASSETS.map((a, i) => ({ id: a.id, kode: a.id + 'USDT', pair: a.pair, short: a.short, price: hasil[i].isi.harga_terakhir, contoh: contohIsian(a) })),
    tanggalData: hasil[0].isi.tanggal_data, diperbarui: null, dariCadangan: hasil.some((h) => h.dariCadangan),
  };
}

export function contohAsetKalkulator(): AsetKalkulator[] {
  return KALKULATOR_ASSETS.map((a) => ({ id: a.id, kode: a.id + 'USDT', pair: a.pair, short: a.short, price: a.price, contoh: contohIsian(a) }));
}

/** KF-09: teks dikirim apa adanya. Validasinya hanya di backend. */
export async function hitungRisiko(kepemilikan: Record<string, string>): Promise<HasilRisiko> {
  const j = await panggilApi<JawabPortofolio>('/api/risiko/portofolio', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ kepemilikan }),
  });
  const utama = j.varian.find((v) => v.diusulkan) ?? j.varian[0];
  const mddR = Math.abs(utama.mdd_persen) / 100;
  return {
    total: j.nilai_portofolio,
    nilaiAset: Object.fromEntries(Object.entries(j.bobot_terhitung).map(([p, b]) => [p, b * j.nilai_portofolio])),
    varR: Math.abs(utama.var_persen) / 100, cvarR: Math.abs(utama.cvar_persen) / 100,
    mddR, mddUang: mddR * j.nilai_portofolio,
    sebaran: j.sebaran_harian, hariJendela: j.sebaran_harian.length,
    metode: j.varian.map((v) => ({ nama: v.nama, v: Math.abs(v.var_persen) / 100, diusulkan: !!v.diusulkan })),
    contoh: j.contoh_pelanggaran && { tanggal: j.contoh_pelanggaran.tanggal, rugi: Math.abs(j.contoh_pelanggaran.kerugian_persen) / 100 },
  };
}

export function bacaIsian(teks: string): number {
  const n = parseFloat(teks.trim().replace(',', '.'));
  return !isFinite(n) || n < 0 ? 0 : n;
}

/** Perhitungan lokal mode contoh: simulasi historis dan FHS-EWMA atas deret tiruan. */
export function contohRisiko(aset: AsetKalkulator[], isian: string[]): HasilRisiko {
  const N = 180;
  const qty = isian.map(bacaIsian);
  const benih = KALKULATOR_ASSETS.map((a) => a.seed);
  const total = aset.reduce((sum, a, i) => sum + a.price * qty[i], 0);
  const paths = aset.map((a, i) => series(benih[i], a.price, N));
  const port: number[] = [];
  for (let t = 0; t <= N; t++) port.push(aset.reduce((sum, a, i) => sum + paths[i][t] * qty[i], 0));

  const rets: number[] = [];
  for (let t = 1; t <= N; t++) rets.push(port[t - 1] > 0 ? (port[t] - port[t - 1]) / port[t - 1] : 0);
  const sorted = rets.slice().sort((x, y) => x - y);
  const k = Math.max(0, Math.floor(0.05 * sorted.length) - 1);
  const varR = total > 0 ? -sorted[k] : 0;
  const tail = sorted.slice(0, k + 1);
  const cvarR = total > 0 && tail.length ? -(tail.reduce((s, v) => s + v, 0) / tail.length) : 0;

  let peak = port[0], dd = 0;
  for (let t = 0; t <= N; t++) {
    if (port[t] > peak) peak = port[t];
    const d = peak > 0 ? (peak - port[t]) / peak : 0;
    if (d > dd) dd = d;
  }
  if (total <= 0) dd = 0;

  const mean = rets.reduce((s, v) => s + v, 0) / rets.length;
  const sd = Math.sqrt(rets.reduce((s, v) => s + (v - mean) * (v - mean), 0) / (rets.length - 1)) || 0;
  const lambda = 0.94;
  const sigmas: number[] = [sd];
  for (let t = 1; t < rets.length; t++) {
    sigmas.push(Math.sqrt(lambda * sigmas[t - 1] ** 2 + (1 - lambda) * rets[t - 1] ** 2));
  }
  const sigmaT = sigmas[sigmas.length - 1] || sd;
  const stdRets = rets.map((r, t) => (sigmas[t] > 1e-12 ? r / sigmas[t] : 0));
  const kuantil = (deret: number[]) => {
    const s = deret.slice().sort((a, b) => a - b);
    return total > 0 ? -s[Math.max(0, Math.floor(0.05 * s.length) - 1)] : 0;
  };

  const metode = [
    { nama: 'Simulasi historis dasar', v: varR, diusulkan: false },
    { nama: 'FHS tanpa penyesuaian rata-rata', v: kuantil(stdRets.map((z) => z * sigmaT)), diusulkan: false },
    { nama: 'FHS dengan penyesuaian rata-rata', v: kuantil(stdRets.map((z) => mean + z * sigmaT)), diusulkan: true },
  ];
  const worstIdx = rets.indexOf(sorted[0]);
  const tanggal = new Date(Date.now() - (N - 1 - worstIdx) * 86400000).toISOString().slice(0, 10);
  return {
    total, nilaiAset: Object.fromEntries(aset.map((a, i) => [a.kode, a.price * qty[i]])),
    varR: metode[2].v, cvarR, mddR: dd, mddUang: total * dd, sebaran: rets, hariJendela: N, metode,
    contoh: total > 0 ? { tanggal, rugi: Math.abs(sorted[0]) } : null,
  };
}

// ── Performa ─────────────────────────────────────────────────

type KunciModel = 'Ensemble' | 'LSTM' | 'GRU' | 'XGBoost' | 'ARIMA' | 'Naive Random Walk';
const URUTAN_MODEL: KunciModel[] = ['Ensemble', 'LSTM', 'GRU', 'XGBoost', 'ARIMA', 'Naive Random Walk'];

export type BarisPerforma = { mape: number; mae: number; rmse: number; arah: number | null };

export type DataPerforma = {
  baris: BarisPerforma[];
  satuanUsdt: boolean;
  periode: { mulai: string | null; selesai: string | null; hari: number };
  bobot: { lstm: number; gru: number; xgboost: number }[];
  /** Deret perkiraan harian hanya ada pada mode contoh; kontrak API belum menyediakannya. */
  grafik: { actual: number[]; pred: number[] } | null;
};

export async function ambilPerforma(kode: string): Promise<HasilAmbil<DataPerforma>> {
  const [p, b] = await Promise.all([
    ambilGet<{ periode_uji: { mulai: string; selesai: string; jumlah_hari: number }; model: { nama: string; mae: number; rmse: number; mape: number; akurasi_arah: number | null }[] }>(`/api/performa?pair=${kode}`),
    ambilGet<{ deret: { lstm: number; gru: number; xgboost: number }[] }>(`/api/performa/bobot?pair=${kode}`),
  ]);
  const baris = URUTAN_MODEL.map((nama) => {
    const m = p.isi.model.find((x) => x.nama === nama);
    if (!m) throw new GalatApi('data_kosong', PESAN_KOSONG, 200);
    return { mape: m.mape, mae: m.mae, rmse: m.rmse, arah: m.akurasi_arah };
  });
  return {
    data: {
      baris, satuanUsdt: true, grafik: null,
      periode: { mulai: p.isi.periode_uji.mulai, selesai: p.isi.periode_uji.selesai, hari: p.isi.periode_uji.jumlah_hari },
      bobot: b.isi.deret.map((d) => ({ lstm: d.lstm * 100, gru: d.gru * 100, xgboost: d.xgboost * 100 })),
    },
    tanggalData: null, diperbarui: null, dariCadangan: p.dariCadangan || b.dariCadangan,
  };
}

export function contohPerforma(idx: number): DataPerforma {
  const a = PERFORMA_ASSETS[idx];
  const baris = PERFORMA_MODELS.map((m) => ({
    mape: m.mape * a.scale, mae: m.mae * a.scale,
    arah: Math.max(49, m.dir - (a.scale - 1) * 9),
    rmse: a.price * ((m.mape * a.scale) / 100) * 1.32,
  }));
  const actual = series(a.seed, a.price, 180);
  const prnd = rng(a.seed + 991);
  const mainErr = baris[0].mape / 100;
  const pred = actual.map((v, i) => (i === 0 ? v : actual[i - 1] * (1 + (prnd() - 0.5) * mainErr * 3.1)));
  return { baris, satuanUsdt: false, periode: { mulai: null, selesai: null, hari: 180 }, bobot: weightHistory(180), grafik: { actual, pred } };
}

// ── Validasi ─────────────────────────────────────────────────

export type BarisKupiec = {
  method: string; pass: boolean; actualViolations: number; expectedViolations: number;
  totalDays: number; lrStatistic: number; pValue: number; criticalValue: number; violationDays: number[];
};

export type DataKupiec = { rows: BarisKupiec[]; hari: number; mulai: string | null };

const NILAI_KRITIS = 3.841;

export async function ambilKupiec(): Promise<HasilAmbil<DataKupiec>> {
  const [k, p] = await Promise.all([
    ambilGet<{ hasil: { varian: string; jumlah_hari: number; pelanggaran: number; pelanggaran_diharapkan: number; statistik_lr: number; nilai_p: number; kesimpulan: string; tanggal_pelanggaran: string[] }[] }>('/api/validasi/kupiec'),
    ambilGet<{ periode_uji: { mulai: string } }>('/api/performa?pair=BTCUSDT'),
  ]);
  if (k.isi.hasil.length === 0) throw new GalatApi('data_kosong', PESAN_KOSONG, 200);
  // tanggal pelanggaran adalah hari yang dinilai, yaitu sehari sesudah tanggal ramalan
  const awal = Date.parse(p.isi.periode_uji.mulai + 'T00:00:00Z') + 86400000;
  const rows = k.isi.hasil.map((h) => ({
    method: h.varian, pass: h.kesimpulan === 'diterima', actualViolations: h.pelanggaran,
    expectedViolations: h.pelanggaran_diharapkan, totalDays: h.jumlah_hari, lrStatistic: h.statistik_lr,
    pValue: h.nilai_p, criticalValue: NILAI_KRITIS,
    violationDays: h.tanggal_pelanggaran.map((t) => Math.round((Date.parse(t + 'T00:00:00Z') - awal) / 86400000)),
  }));
  return {
    data: { rows, hari: rows[0].totalDays, mulai: new Date(awal).toISOString().slice(0, 10) },
    tanggalData: null, diperbarui: null, dariCadangan: k.dariCadangan || p.dariCadangan,
  };
}

export function contohKupiec(): DataKupiec {
  return { rows: kupiecTestResults().filter((r) => r.asset === 'BTC'), hari: 180, mulai: null };
}
