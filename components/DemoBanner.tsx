'use client';

import { endDemo } from '@/lib/consentStore';

/** Pita di atas setiap halaman selama mode demo. Tidak bisa ditutup. */
export default function DemoBanner() {
  return (
    <div
      role="note"
      aria-label="Mode demo"
      style={{
        position: 'relative',
        zIndex: 1,
        background: 'var(--surf2)',
        borderBottom: '1px solid color-mix(in srgb, var(--ink) 9%, transparent)',
        padding: '10px clamp(14px, 3vw, 28px)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        flexWrap: 'wrap',
        gap: '4px 16px',
        font: "400 13px/1.55 'IBM Plex Sans',sans-serif",
        color: 'var(--ink2)',
      }}
    >
      <span>
        <strong style={{ fontWeight: 500, color: 'var(--ink)' }}>Mode demo.</strong> Seluruh angka merupakan hasil
        pemodelan statistik, bukan saran atau rekomendasi investasi.
      </span>
      <button
        type="button"
        onClick={endDemo}
        style={{
          padding: 0,
          border: 'none',
          borderBottom: '1px solid var(--linkline)',
          background: 'none',
          font: 'inherit',
          color: 'var(--ink)',
          cursor: 'pointer',
        }}
      >
        Keluar dari demo
      </button>
    </div>
  );
}
