import { getDb } from './index';

export function getConfigValue(key: string, defaultValue: string = ''): string {
  const db = getDb();
  const row = db.prepare('SELECT value FROM system_configs WHERE key = ?').get(key) as { value: string } | undefined;
  return row ? row.value : defaultValue;
}

export function setConfig(key: string, value: string, category: 'APP' | 'GLOBAL_PARAMS' | 'ENVIRONMENT') {
  const db = getDb();
  const now = new Date().toISOString();
  const stmt = db.prepare(
    `INSERT INTO system_configs (key, value, category, updated_at)
     VALUES (?, ?, ?, ?)
     ON CONFLICT(key) DO UPDATE SET value = excluded.value, category = excluded.category, updated_at = excluded.updated_at`
  );
  stmt.run(key, value, category, now);
}
