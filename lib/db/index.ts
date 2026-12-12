import { DatabaseSync } from 'node:sqlite';
import fs from 'node:fs';
import path from 'node:path';
import { seedDatabase } from './seed';

let dbInstance: DatabaseSync | null = null;

const DATA_DIR = process.env.VERCEL
  ? path.join('/tmp', 'data')
  : path.join(process.cwd(), 'data');
// FFL_DB_PATH dipakai pengujian supaya data/app.db lokal tidak tersentuh
const DB_PATH = process.env.FFL_DB_PATH || path.join(DATA_DIR, 'app.db');

export function getDb(): DatabaseSync {
  if (dbInstance) return dbInstance;

  if (!fs.existsSync(DATA_DIR)) {
    fs.mkdirSync(DATA_DIR, { recursive: true });
  }

  const bundledDb = path.join(process.cwd(), 'data', 'app.db');
  if (process.env.VERCEL && !fs.existsSync(DB_PATH) && fs.existsSync(bundledDb)) {
    try {
      fs.copyFileSync(bundledDb, DB_PATH);
    } catch {
      // fallback jika copy gagal, DatabaseSync akan inisialisasi baru
    }
  }

  const db = new DatabaseSync(DB_PATH);
  db.exec('PRAGMA foreign_keys = ON;');

  // Inisialisasi tabel dari schema jika belum ada
  initSchema(db);
  seedDatabase(db);

  dbInstance = db;
  return dbInstance;
}

function initSchema(db: DatabaseSync) {
  const schemaPath = path.join(process.cwd(), 'lib', 'db', 'schema.sql');
  if (fs.existsSync(schemaPath)) {
    const schemaSql = fs.readFileSync(schemaPath, 'utf8');
    db.exec(schemaSql);
  }
}
