import { beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';

const Isi = () => <div data-testid="protected-content">Konten Terlindungi</div>;

/** Modul dimuat ulang agar keadaan dalam memori tidak terbawa antartes. */
async function bukaGerbang() {
  const { default: ConsentGate } = await import('@/components/ConsentGate');
  return render(<ConsentGate><Isi /></ConsentGate>);
}

describe('Blackbox: Mode demo', () => {
  beforeEach(() => {
    cleanup();
    sessionStorage.clear();
    vi.resetModules();
  });

  it('TC-BB-DM-01: Tombol "Lihat demo" langsung membuka sistem tanpa mengisi formulir', async () => {
    await bukaGerbang();
    expect(screen.queryByTestId('protected-content')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Lihat demo' }));

    expect(screen.getByTestId('protected-content')).toBeInTheDocument();
    expect(screen.queryByText('Persetujuan Responden')).not.toBeInTheDocument();
  });

  it('TC-BB-DM-02: Pengunjung demo tidak tercatat menyetujui formulir dan tidak diminta mengisi kuesioner', async () => {
    const kirim = vi.spyOn(globalThis, 'fetch');
    await bukaGerbang();
    fireEvent.click(screen.getByRole('button', { name: 'Lihat demo' }));

    expect(sessionStorage.getItem('ffl-consent')).toBeNull();
    expect(kirim).not.toHaveBeenCalled();
    expect(screen.queryByText(/kuesioner/i)).not.toBeInTheDocument();
    kirim.mockRestore();
  });

  it('TC-BB-DM-03: Pernyataan bukan saran investasi tampil sebelum dan selama demo', async () => {
    await bukaGerbang();
    expect(screen.getByText(/Angkanya bukan saran\s+investasi/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Lihat demo' }));
    expect(screen.getByRole('note', { name: 'Mode demo' })).toHaveTextContent(/bukan saran atau rekomendasi investasi/i);
  });

  it('TC-BB-DM-04: Demo tetap terbuka saat halaman dimuat ulang, dan bisa diakhiri untuk kembali ke formulir', async () => {
    sessionStorage.setItem('ffl-demo', 'yes');
    await bukaGerbang();
    expect(screen.getByTestId('protected-content')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Keluar dari demo' }));
    expect(screen.getByText('Persetujuan Responden')).toBeInTheDocument();
    expect(sessionStorage.getItem('ffl-demo')).toBeNull();
  });

  it('TC-BB-DM-05: Responden yang sudah menyetujui formulir tidak melihat pita demo', async () => {
    sessionStorage.setItem('ffl-demo', 'yes');
    sessionStorage.setItem('ffl-consent', 'yes');
    await bukaGerbang();

    expect(screen.getByTestId('protected-content')).toBeInTheDocument();
    expect(screen.queryByRole('note', { name: 'Mode demo' })).not.toBeInTheDocument();
  });
});
