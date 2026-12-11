'use client';

import { useEffect, useMemo, useState } from 'react';
import { GalatApi, SAMPLE_MODE, type HasilAmbil } from './api';

export type KeadaanData = 'memuat' | 'siap' | 'kosong' | 'gagal';

export type StatusAmbil<T> = {
  keadaan: KeadaanData;
  data: T | null;
  pesan: string | null;
  tanggalData: string | null;
  diperbarui: string | null;
  dariCadangan: boolean;
};

const AWAL = { keadaan: 'memuat', data: null, pesan: null, tanggalData: null, diperbarui: null, dariCadangan: false } as const;

/**
 * Empat keadaan halaman: memuat, siap, kosong, dan gagal. Data yang tidak mutakhir tetap
 * berkeadaan siap; penandanya dibaca dari tanggalData lewat dataTidakMutakhir().
 * Dalam mode contoh data langsung tersedia, jadi tidak ada keadaan memuat.
 */
export function useData<T>(ambil: () => Promise<HasilAmbil<T>>, contoh: () => T, kunci: string): StatusAmbil<T> {
  const [hasil, setHasil] = useState<{ kunci: string; status: StatusAmbil<T> } | null>(null);

  // eslint-disable-next-line react-hooks/exhaustive-deps -- kunci sudah mewakili isi contoh
  const dataContoh = useMemo(() => (SAMPLE_MODE ? contoh() : null), [kunci]);

  useEffect(() => {
    if (SAMPLE_MODE) return;
    let batal = false;
    ambil()
      .then((h) => {
        if (batal) return;
        setHasil({ kunci, status: { keadaan: 'siap', pesan: null, ...h } });
      })
      .catch((e: unknown) => {
        if (batal) return;
        const g = e instanceof GalatApi ? e : new GalatApi('galat_server', 'Terjadi kendala saat memuat data. Muat ulang halaman.', 0);
        const keadaan = g.galat === 'data_belum_tersedia' || g.galat === 'data_kosong' ? 'kosong' : 'gagal';
        setHasil({ kunci, status: { ...AWAL, keadaan, pesan: g.message } });
      });
    return () => {
      batal = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- ambil dibuat ulang tiap render, kunci yang menentukan
  }, [kunci]);

  if (SAMPLE_MODE) return { ...AWAL, keadaan: 'siap', data: dataContoh };
  return hasil?.kunci === kunci ? hasil.status : AWAL;
}
