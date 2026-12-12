/**
 * Identitas aktor yang sedang masuk, dipakai halaman /admin dan /super-admin.
 *
 * - ADMINISTRATOR berwenang atas operasional harian (/admin, KF-16 s.d. KF-18).
 * - SUPER_ADMINISTRATOR mewarisi kewenangan itu dan menambah tata kelola sistem
 *   (/super-admin, KF-19 s.d. KF-21).
 *
 * Berkas ini hanya menyediakan identitas untuk ditampilkan. Penjagaan rute ada di
 * proxy.ts, sedangkan sesi dan kata sandi ditangani di sisi server (lib/auth/).
 */

import { SAMPLE_MODE } from './api';
import type { SafeUser, UserRole } from './db/users';

export type PeranAktor = 'PENGGUNA' | 'ADMINISTRATOR' | 'SUPER_ADMINISTRATOR';

export interface Aktor {
  id: string;
  nama: string;
  surel: string;
  peran: PeranAktor;
  terakhirMasuk?: string;
}

const PERAN_AKTOR: Record<UserRole, PeranAktor> = {
  USER: 'PENGGUNA',
  ADMIN: 'ADMINISTRATOR',
  SUPER_ADMIN: 'SUPER_ADMINISTRATOR',
};

/** Aktor tiruan selama SAMPLE_MODE = true. */
const AKTOR_CONTOH: Aktor = {
  id: 'adm-01',
  nama: 'Operator Harian',
  surel: 'admin@contoh',
  peran: 'ADMINISTRATOR',
  terakhirMasuk: '2026-09-29T01:12:00Z',
};

/** Aktor dari sesi yang sedang aktif. Melempar galat kalau belum masuk. */
export async function getAktorSaatIni(): Promise<Aktor> {
  if (SAMPLE_MODE) return AKTOR_CONTOH;

  const res = await fetch('/api/auth/me');
  const { user } = (await res.json()) as { user: SafeUser | null };
  if (!user) throw new Error('Sesi tidak ditemukan. Silakan masuk kembali.');
  return { id: user.id, nama: user.name, surel: user.email, peran: PERAN_AKTOR[user.role] };
}
