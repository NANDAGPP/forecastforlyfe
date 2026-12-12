import { series } from './rng';

export function riskOf(seed: number, price: number) {
  const s = series(seed, price, 180);
  const r: number[] = [];
  for (let t = 1; t < s.length; t++) r.push((s[t] - s[t - 1]) / s[t - 1]);
  const so = r.slice().sort((a, b) => a - b);
  const k = Math.max(0, Math.floor(0.05 * so.length) - 1);
  const tail = so.slice(0, k + 1);
  let peak = s[0], dd = 0;
  for (let t = 0; t < s.length; t++) {
    if (s[t] > peak) peak = s[t];
    const d = (peak - s[t]) / peak;
    if (d > dd) dd = d;
  }
  return [-so[k] * 100, -(tail.reduce((x, y) => x + y, 0) / tail.length) * 100, dd * 100];
}
