import { tanggalPanjang } from '@/lib/format';
import { dataTidakMutakhir } from '@/lib/api';
import type { KeadaanData } from '@/lib/useData';

const TEKS_MEMUAT = 'Memuat data terbaru…';

/** Kotak keterangan dengan gaya yang sama seperti kotak catatan di halaman. */
function Kotak({ children, peran }: { children: React.ReactNode; peran: 'status' | 'alert' }) {
  return (
    <div role={peran} style={{ padding: '16px 18px', background: 'var(--surf2)', borderRadius: 16, display: 'flex', gap: 12, alignItems: 'flex-start' }}>
      <span style={{ width: 28, height: 28, flex: 'none', borderRadius: '50%', background: 'var(--lime)', color: 'var(--onlime)', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', font: "500 14px 'IBM Plex Sans',sans-serif" }}>
        !
      </span>
      <p style={{ margin: 0, font: "400 13.5px/1.6 'IBM Plex Sans',sans-serif", color: 'var(--ink)', textWrap: 'pretty' }}>{children}</p>
    </div>
  );
}

/** Pengganti isi halaman selama data belum siap: memuat, kosong, atau gagal. */
export default function StatusData({ keadaan, pesan }: { keadaan: KeadaanData; pesan: string | null }) {
  if (keadaan === 'siap') return null;
  return <Kotak peran={keadaan === 'memuat' ? 'status' : 'alert'}>{keadaan === 'memuat' ? TEKS_MEMUAT : pesan}</Kotak>;
}

/** Tampil kalau data dari cadangan peramban, atau tanggal_data sudah tertinggal. */
export function KeteranganData({ tanggalData, dariCadangan }: { tanggalData: string | null; dariCadangan: boolean }) {
  if (!tanggalData) return null;
  if (!dariCadangan && !dataTidakMutakhir(tanggalData)) return null;
  const tanggal = tanggalPanjang(tanggalData);
  return (
    <div style={{ marginBottom: 22 }}>
      <Kotak peran="status">
        {dariCadangan
          ? `Layanan data sedang tidak merespons. Yang ditampilkan adalah data terakhir yang tersimpan, per ${tanggal}.`
          : `Data belum mutakhir. Yang ditampilkan adalah data terakhir per ${tanggal}, karena proses harian belum selesai.`}
      </Kotak>
    </div>
  );
}
