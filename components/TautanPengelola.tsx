import Link from 'next/link';

const gaya: React.CSSProperties = { color: 'inherit', textDecoration: 'none' };

/**
 * Tautan pengelola di kaki halaman publik. Kedua halaman tujuannya dijaga
 * proxy.ts dan meminta masuk terlebih dahulu.
 */
export default function TautanPengelola() {
  return (
    <footer
      style={{
        position: 'relative',
        zIndex: 1,
        padding: '0 20px 24px',
        display: 'flex',
        justifyContent: 'center',
        gap: 16,
        font: "400 12px 'IBM Plex Sans',sans-serif",
        color: 'var(--ink3)',
      }}
    >
      <Link href="/admin" prefetch={false} style={gaya}>Admin</Link>
      <Link href="/super-admin" prefetch={false} style={gaya}>Super Admin</Link>
    </footer>
  );
}
