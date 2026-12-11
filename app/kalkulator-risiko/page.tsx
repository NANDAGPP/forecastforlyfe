'use client';

import { useEffect, useMemo, useState } from 'react';
import NavBar from '@/components/NavBar';
import BackgroundHills from '@/components/BackgroundHills';
import Reveal from '@/components/Reveal';
import TipDrawer, { type Tip } from '@/components/TipDrawer';
import Disclaimer from '@/components/Disclaimer';
import bento from '@/components/bento.module.css';
import styles from './page.module.css';
import StatusData, { KeteranganData } from '@/components/StatusData';
import { idr, pct, tanggalPanjang } from '@/lib/format';
import { useData } from '@/lib/useData';
import {
  KALKULATOR_GLOSSARY as GLOSS,
  SAMPLE_MODE,
  GalatApi,
  ambilAsetKalkulator,
  bacaIsian,
  contohAsetKalkulator,
  contohRisiko,
  hitungRisiko,
  type AsetKalkulator,
  type HasilRisiko,
} from '@/lib/api';

const INK = 'var(--ink)';
const DOWN = 'var(--down)';
const JEDA_KETIK_MS = 350;
const RISIKO_NOL: HasilRisiko = {
  total: 0, nilaiAset: {}, varR: 0, cvarR: 0, mddR: 0, mddUang: 0, sebaran: [], hariJendela: 250, metode: [], contoh: null,
};
const PENJELASAN_METODE: Record<string, { tag: string; desc: string }> = {
  'Simulasi historis dasar': { tag: 'simulasi historis', desc: 'Mengurutkan hasil harian apa adanya, lalu mengambil nilai pada peringkat 5 persen terburuk. Tidak mengandaikan bentuk sebaran tertentu, tetapi hanya mengenal kejadian yang sudah pernah terjadi.' },
  'FHS tanpa penyesuaian rata-rata': { tag: 'filtered historical simulation', desc: 'Menstandarkan hasil harian dengan volatilitas bersyarat, lalu mengalikan kembali residual terstandar dengan volatilitas terkini. Menangkap perubahan gejolak pasar dari waktu ke waktu, tanpa memperhitungkan rata-rata hasil harian.' },
  'FHS dengan penyesuaian rata-rata': { tag: 'filtered historical simulation + drift', desc: 'Sama seperti FHS tanpa penyesuaian, tetapi menambahkan perkiraan arah harga besok (drift). Hasilnya memperhitungkan baik perubahan gejolak maupun kecenderungan arah harga.' },
};

export default function KalkulatorRisikoPage() {
  const aset = useData(ambilAsetKalkulator, contohAsetKalkulator, 'kalkulator');
  return (
    <>
      <BackgroundHills />
      <div style={{ position: 'relative', zIndex: 1 }}>
        <NavBar variant="sub" subtitle="Kalkulator risiko portofolio" />
        {aset.data ? (
          <IsiKalkulator ASSETS={aset.data} tanggalData={aset.tanggalData} dariCadangan={aset.dariCadangan} />
        ) : (
          <div className={styles.container}>
            <StatusData keadaan={aset.keadaan} pesan={aset.pesan} />
          </div>
        )}
      </div>
    </>
  );
}

function IsiKalkulator({ ASSETS, tanggalData, dariCadangan }: { ASSETS: AsetKalkulator[]; tanggalData: string | null; dariCadangan: boolean }) {
  const [rawQty, setRawQty] = useState<string[]>(ASSETS.map((a) => a.contoh));
  const [dariServer, setDariServer] = useState<HasilRisiko | null>(null);
  const [galat, setGalat] = useState<string | null>(null);
  const [tip, setTip] = useState<Tip>(null);
  const [methodsOpen, setMethodsOpen] = useState(false);

  const setGlossTip = (k: keyof typeof GLOSS) => () => {
    const [title, body] = GLOSS[k];
    setTip({ title, body });
  };

  // KF-09: teks dikirim apa adanya sesudah jeda ketik, dan validasinya hanya di backend
  useEffect(() => {
    if (SAMPLE_MODE) return;
    let batal = false;
    const t = setTimeout(() => {
      hitungRisiko(Object.fromEntries(ASSETS.map((a, i) => [a.kode, rawQty[i]])))
        .then((h) => {
          if (batal) return;
          setDariServer(h);
          setGalat(null);
        })
        .catch((e: unknown) => {
          if (batal) return;
          setDariServer(null);
          setGalat(e instanceof GalatApi ? e.message : 'Terjadi kendala saat menghitung risiko. Coba lagi beberapa saat lagi.');
        });
    }, JEDA_KETIK_MS);
    return () => {
      batal = true;
      clearTimeout(t);
    };
  }, [ASSETS, rawQty]);

  const h = useMemo(() => (SAMPLE_MODE ? contohRisiko(ASSETS, rawQty) : dariServer ?? RISIKO_NOL), [ASSETS, rawQty, dariServer]);
  const hari = h.hariJendela;

  const data = useMemo(() => {
    const { total, varR, cvarR, mddR: dd } = h;

    const riskDefs = [
      { key: 'var' as const, label: 'Potensi kerugian maksimum', v: varR, plain: 'Dalam 95 dari 100 hari, kerugian diperkirakan tidak melebihi angka ini.' },
      { key: 'cvar' as const, label: 'Rata-rata kerugian bila melampaui batas', v: cvarR, plain: 'Bila hari buruk itu terjadi, sebesar inilah kerugian rata-ratanya.' },
      { key: 'dd' as const, label: 'Penurunan terdalam yang pernah terjadi', v: dd, plain: `Jarak dari nilai puncak ke titik terendah sesudahnya, pada ${hari} hari terakhir. Nilai Rupiah mengacu pada nilai portofolio Anda saat ini.` },
    ];
    const risks = riskDefs.map((r) => ({
      label: r.label,
      plain: r.plain,
      money: r.key === 'dd' ? idr(h.mddUang) : idr(total * r.v),
      pct: pct(r.v * 100) + (r.key === 'dd' ? ' dari nilai portofolio saat ini' : ' dari nilai portofolio'),
      tip: setGlossTip(r.key),
    }));

    // histogram
    const pctRets = h.sebaran.map((v) => v * 100);
    let lo = Math.min(...pctRets), hi = Math.max(...pctRets);
    if (!isFinite(lo) || lo === hi) { lo = -1; hi = 1; }
    const span = Math.max(Math.abs(lo), Math.abs(hi)) * 1.05;
    lo = -span; hi = span;
    const NB = 24, counts = new Array(NB).fill(0);
    pctRets.forEach((v) => {
      const b = Math.floor(((v - lo) / (hi - lo)) * NB);
      counts[Math.max(0, Math.min(NB - 1, b))]++;
    });
    const maxC = Math.max(...counts) || 1;
    const L = 46, R = 700, T = 12, B = 256;
    const bw = (R - L) / NB;
    const varPctVal = -varR * 100;
    const bars = counts.map((c, i) => {
      const h = (c / maxC) * (B - T);
      const center = lo + ((i + 0.5) / NB) * (hi - lo);
      return {
        x: (L + i * bw + 1.2).toFixed(1), w: (bw - 2.4).toFixed(1),
        y: (B - h).toFixed(1), h: Math.max(0, h).toFixed(1),
        fill: center <= varPctVal ? 'var(--bartail)' : 'var(--barfill)',
      };
    });
    const xOf = (p: number) => L + ((p - lo) / (hi - lo)) * (R - L);
    const varX = Math.max(L, Math.min(R, xOf(varPctVal)));
    const histTicksY = [0, 1, 2, 3].map((i) => {
      const c = (maxC * i) / 3, y = B - (c / maxC) * (B - T);
      return { y: y.toFixed(1), ty: (y + 4).toFixed(1), label: Math.round(c).toLocaleString('id-ID') };
    });
    const histTicksX = [0, 1, 2, 3, 4].map((i) => {
      const p = lo + ((hi - lo) * i) / 4;
      return { x: xOf(p).toFixed(1), label: (p > 0 ? '+' : '') + p.toFixed(1) + '%' };
    });

    const methods = h.metode.map((m) => ({
      name: m.nama, desc: PENJELASAN_METODE[m.nama].desc,
      tag: m.diusulkan ? 'dipakai di halaman ini' : PENJELASAN_METODE[m.nama].tag,
      money: idr(total * m.v), pct: pct(m.v * 100) + ' dari nilai portofolio',
      highlight: m.diusulkan,
    }));

    return {
      total, risks, bars, histTicksY, histTicksX, methods,
      varPctLabel: pct(varR * 100),
      varX, varAnchor: varX > 560 ? 'end' as const : 'start' as const,
      worstDate: h.contoh ? tanggalPanjang(h.contoh.tanggal) : null,
      worstMoney: h.contoh ? '−' + idr(total * h.contoh.rugi) : idr(0),
      worstPct: pct((h.contoh?.rugi ?? 0) * 100),
    };
  }, [h, hari]);

  const emptyPortfolio = data.total <= 0;
  const nilaiBaris = (a: AsetKalkulator, i: number) => h.nilaiAset[a.kode] ?? a.price * bacaIsian(rawQty[i]);

  return (
    <>
        <div className={styles.container}>
          <KeteranganData tanggalData={tanggalData} dariCadangan={dariCadangan} />
          <Reveal order={1} style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', textAlign: 'center', gap: 16, marginBottom: 38 }}>
            <span style={{ font: "400 12px 'IBM Plex Mono',monospace", letterSpacing: '.1em', textTransform: 'uppercase', color: 'var(--ink3)' }}>
              Artboard 3
            </span>
            <h1 className={styles.heading}>Berapa besar kerugian yang mungkin Anda tanggung?</h1>
            <p style={{ margin: 0, maxWidth: 660, font: "400 15.5px/1.65 'IBM Plex Sans',sans-serif", color: 'var(--ink2)', textWrap: 'pretty' }}>
              Masukkan jumlah kepemilikan Anda. Ketiga ukuran risiko dihitung ulang dalam Rupiah, memakai simulasi historis atas {hari} hari
              terakhir.
            </p>
          </Reveal>

          <div className={bento.grid}>
            <Reveal order={2} className={bento.full} style={{ background: 'var(--card)', borderRadius: 32, padding: '34px 34px 30px', boxShadow: 'var(--shadow)' }}>
              <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 20, flexWrap: 'wrap' }}>
                <span style={{ font: "400 12px 'IBM Plex Mono',monospace", letterSpacing: '.1em', textTransform: 'uppercase', color: 'var(--ink3)' }}>
                  Kepemilikan Anda
                </span>
                <button
                  onClick={() => setRawQty(ASSETS.map((a) => a.contoh))}
                  style={{ background: 'none', border: 'none', padding: 0, cursor: 'pointer', font: "400 13px 'IBM Plex Sans',sans-serif", color: 'var(--risk)', borderBottom: '1px solid var(--linkline)' }}
                >
                  Kembalikan ke contoh
                </button>
              </div>

              <div style={{ marginTop: 22, display: 'flex', flexDirection: 'column', gap: 12 }}>
                <div className={styles.holdingsHead}>
                  <span>Aset</span><span>Jumlah dimiliki</span><span style={{ textAlign: 'right' }}>Nilai sekarang</span>
                </div>
                {ASSETS.map((a, i) => (
                  <div key={a.id} className={styles.holdingsRow}>
                    <span style={{ display: 'flex', flexDirection: 'column', gap: 3, minWidth: 0 }}>
                      <span style={{ font: "400 15px 'IBM Plex Sans',sans-serif" }}>{a.pair}</span>
                      <span style={{ font: "400 12.5px 'IBM Plex Mono',monospace", color: 'var(--ink3)' }}>{idr(a.price)} / {a.short}</span>
                    </span>
                    <span style={{ display: 'flex', alignItems: 'center', gap: 9, minWidth: 0 }}>
                      <input
                        type="text"
                        inputMode="decimal"
                        autoComplete="off"
                        placeholder="0"
                        value={rawQty[i]}
                        onFocus={(e) => {
                          if (e.target.value === '0') {
                            e.target.select();
                          }
                        }}
                        onChange={(e) => {
                          const val = e.target.value;
                          setRawQty((s) => {
                            const q = s.slice();
                            q[i] = val;
                            return q;
                          });
                        }}
                        aria-label={'Jumlah ' + a.short + ' yang dimiliki'}
                        style={{ width: '100%', minWidth: 0, height: 48, padding: '0 14px', border: '1px solid var(--line)', background: 'var(--card)', borderRadius: 14, font: "400 17px 'IBM Plex Mono',monospace", color: 'var(--ink)' }}
                      />
                      <span style={{ font: "400 13px 'IBM Plex Mono',monospace", color: 'var(--ink3)', flex: 'none' }}>{a.short}</span>
                    </span>
                    <span style={{ font: "400 25px/1.15 'PP Editorial New','Instrument Serif',serif", textAlign: 'right', whiteSpace: 'nowrap' }}>
                      {idr(nilaiBaris(a, i))}
                    </span>
                  </div>
                ))}
              </div>

              <div style={{ marginTop: 24, paddingTop: 22, borderTop: '1px solid var(--line2)', display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 20, flexWrap: 'wrap' }}>
                <span style={{ font: "400 14.5px 'IBM Plex Sans',sans-serif", color: 'var(--ink2)' }}>Nilai portofolio yang dihitung</span>
                <span style={{ font: "400 clamp(30px, 9vw, 46px)/1 'PP Editorial New','Instrument Serif',serif", whiteSpace: 'nowrap' }}>{idr(data.total)}</span>
              </div>
              {galat ? (
                <p role="alert" style={{ margin: '14px 0 0', font: "400 14px/1.6 'IBM Plex Sans',sans-serif", color: 'var(--down)' }}>
                  {galat}
                </p>
              ) : SAMPLE_MODE && emptyPortfolio ? (
                <p style={{ margin: '14px 0 0', font: "400 14px/1.6 'IBM Plex Sans',sans-serif", color: 'var(--down)' }}>
                  Belum ada kepemilikan yang dimasukkan, jadi seluruh angka risiko di bawah bernilai nol.
                </p>
              ) : null}
            </Reveal>

            <Reveal order={3} className={bento.full} style={{ background: 'var(--card)', borderRadius: 26, padding: '30px 32px', boxShadow: 'var(--shadow)' }}>
              <span style={{ font: "400 12px 'IBM Plex Mono',monospace", letterSpacing: '.1em', textTransform: 'uppercase', color: 'var(--ink3)' }}>
                Hasil perhitungan risiko
              </span>
              <p style={{ margin: '9px 0 22px', font: "400 13.5px/1.55 'IBM Plex Sans',sans-serif", color: 'var(--ink3)' }}>
                Dihitung atas gabungan ketiga aset, dengan memperhitungkan bahwa harga ketiganya sering bergerak searah.
              </p>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(240px,1fr))', gap: 16 }}>
                {data.risks.map((r) => (
                  <div key={r.label} style={{ background: 'var(--surf2)', borderRadius: 18, padding: '20px 20px 19px', display: 'flex', flexDirection: 'column', gap: 8 }}>
                    <span style={{ display: 'flex', alignItems: 'flex-start', gap: 8 }}>
                      <span style={{ font: "400 13.5px/1.4 'IBM Plex Sans',sans-serif" }}>{r.label}</span>
                      <button
                        onClick={r.tip}
                        aria-label={'Penjelasan ' + r.label}
                        style={{
                          width: 20,
                          height: 20,
                          flex: 'none',
                          borderRadius: '50%',
                          border: 'none',
                          background: 'var(--card)',
                          color: 'var(--ink2)',
                          font: "500 11px 'IBM Plex Sans',sans-serif",
                          cursor: 'pointer',
                          display: 'inline-flex',
                          alignItems: 'center',
                          justifyContent: 'center',
                          padding: 0,
                          lineHeight: 1,
                        }}
                      >
                        ?
                      </button>
                    </span>
                    <span className={styles.riskMoney}>{r.money}</span>
                    <span style={{ font: "400 13px 'IBM Plex Mono',monospace", color: 'var(--ink2)' }}>{r.pct}</span>
                    <span style={{ font: "400 13px/1.55 'IBM Plex Sans',sans-serif", color: 'var(--ink2)', marginTop: 4, textWrap: 'pretty' }}>{r.plain}</span>
                  </div>
                ))}
              </div>
            </Reveal>

            <Reveal order={2} className={bento.span4} style={{ minWidth: 0, background: 'var(--card)', borderRadius: 26, padding: '28px 30px 22px', boxShadow: 'var(--shadow)' }}>
              <span style={{ font: "400 12px 'IBM Plex Mono',monospace", letterSpacing: '.1em', textTransform: 'uppercase', color: 'var(--ink3)' }}>
                Sebaran untung dan rugi harian
              </span>
              <p style={{ margin: '9px 0 0', font: "400 13.5px/1.55 'IBM Plex Sans',sans-serif", color: 'var(--ink3)', maxWidth: 560 }}>
                Setiap batang adalah banyaknya hari dengan hasil sebesar itu, dari {hari} hari terakhir. Garis putus-putus adalah batas kerugian
                maksimum {data.varPctLabel}; hari-hari di sebelah kirinya adalah kejadian yang melampaui batas.
              </p>
              <svg viewBox="0 0 720 300" style={{ width: '100%', height: 'auto', display: 'block', marginTop: 14, overflow: 'visible' }}>
                {data.histTicksY.map((t, i) => (
                  <g key={i}>
                    <line x1="46" y1={t.y} x2="700" y2={t.y} stroke="var(--surf2)" strokeWidth="1" />
                    <text x="0" y={t.ty} fill="var(--ink3)" style={{ font: "400 11.5px 'IBM Plex Mono',monospace" }}>{t.label}</text>
                  </g>
                ))}
                {data.bars.map((b, i) => (
                  <rect key={i} x={b.x} y={b.y} width={b.w} height={b.h} rx="3" fill={b.fill} className={styles.histBar} />
                ))}
                <line x1={data.varX.toFixed(1)} y1="12" x2={data.varX.toFixed(1)} y2="256" stroke="var(--down)" strokeWidth="1.6" strokeDasharray="5 4" className={styles.varLine} />
                <text x={(data.varX + 6).toFixed(1)} y="26" fill="var(--down)" textAnchor={data.varAnchor} style={{ font: "400 11.5px 'IBM Plex Mono',monospace" }} className={styles.varText}>
                  batas kerugian
                </text>
                <line x1="46" y1="256" x2="700" y2="256" stroke="var(--line)" strokeWidth="1" />
                {data.histTicksX.map((t, i) => (
                  <text key={i} x={t.x} y="278" fill="var(--ink3)" textAnchor="middle" style={{ font: "400 11.5px 'IBM Plex Mono',monospace" }}>{t.label}</text>
                ))}
                <text x="373" y="298" fill="var(--ink4)" textAnchor="middle" style={{ font: "400 11px 'IBM Plex Mono',monospace" }}>
                  hasil harian, persen dari nilai portofolio
                </text>
              </svg>
            </Reveal>

            <Reveal order={3} className={bento.span2} style={{ minWidth: 0, background: 'var(--card)', borderRadius: 26, padding: '28px 26px', boxShadow: 'var(--shadow)', display: 'flex', flexDirection: 'column' }}>
              <span style={{ font: "400 12px 'IBM Plex Mono',monospace", letterSpacing: '.1em', textTransform: 'uppercase', color: 'var(--ink3)' }}>
                Contoh saat batas terlampaui
              </span>
              <p style={{ margin: '9px 0 18px', font: "400 13.5px/1.55 'IBM Plex Sans',sans-serif", color: 'var(--ink3)' }}>
                {data.worstDate
                  ? 'Hari terburuk pada data yang dihitung. Kerugiannya melampaui batas kerugian di atas.'
                  : 'Pada data yang dihitung, tidak ada hari yang kerugiannya melampaui batas di atas.'}
              </p>
              <div hidden={!data.worstDate} style={{ display: data.worstDate ? 'flex' : 'none', flexDirection: 'column', gap: 14 }}>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <span style={{ font: "400 11.5px 'IBM Plex Mono',monospace", letterSpacing: '.08em', textTransform: 'uppercase', color: 'var(--ink4)' }}>Tanggal</span>
                  <span style={{ font: "400 15px 'IBM Plex Sans',sans-serif" }}>{data.worstDate}</span>
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <span style={{ font: "400 11.5px 'IBM Plex Mono',monospace", letterSpacing: '.08em', textTransform: 'uppercase', color: 'var(--ink4)' }}>Kerugian sehari</span>
                  <span style={{ font: "400 34px/1.1 'PP Editorial New','Instrument Serif',serif", color: DOWN, whiteSpace: 'nowrap' }}>{data.worstMoney}</span>
                  <span style={{ font: "400 13px 'IBM Plex Mono',monospace", color: 'var(--ink2)' }}>{data.worstPct} dari nilai portofolio</span>
                </div>
              </div>
              <div style={{ marginTop: 'auto', paddingTop: 20 }}>
                <div style={{ padding: '16px 18px', background: 'var(--surf2)', borderRadius: 16, display: 'flex', gap: 12, alignItems: 'flex-start' }}>
                  <span style={{ width: 28, height: 28, flex: 'none', borderRadius: '50%', background: 'var(--lime)', color: 'var(--onlime)', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', font: "500 14px 'IBM Plex Sans',sans-serif", padding: 0 }}>
                    !
                  </span>
                  <p style={{ margin: 0, font: "400 13.5px/1.6 'IBM Plex Sans',sans-serif", textWrap: 'pretty' }}>
                    Batas kerugian bukan batas yang tidak bisa dilewati. Sekitar 1 dari 20 hari akan melewatinya, dan besarnya bisa jauh
                    melampaui perkiraan.
                  </p>
                </div>
              </div>
            </Reveal>

            <Reveal order={4} className={bento.full} style={{ background: 'var(--card)', borderRadius: 26, padding: '28px 32px', boxShadow: 'var(--shadow)' }}>
              <button
                onClick={() => setMethodsOpen((v) => !v)}
                aria-expanded={methodsOpen}
                style={{ width: '100%', padding: 0, background: 'none', border: 'none', cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 20, textAlign: 'left' }}
              >
                <span style={{ display: 'flex', flexDirection: 'column', gap: 7 }}>
                  <span style={{ font: "400 12px 'IBM Plex Mono',monospace", letterSpacing: '.1em', textTransform: 'uppercase', color: 'var(--ink3)' }}>
                    Perbandingan metode perhitungan
                  </span>
                  <span style={{ font: "400 14.5px 'IBM Plex Sans',sans-serif", color: 'var(--ink2)' }}>
                    Tiga varian simulasi historis, dan hasilnya untuk portofolio Anda
                  </span>
                </span>
                <span
                  style={{
                    flex: 'none',
                    width: 38,
                    height: 38,
                    borderRadius: '50%',
                    background: 'var(--surf2)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: INK,
                    transform: methodsOpen ? 'rotate(180deg)' : 'none',
                    transition: 'transform .35s cubic-bezier(.19,.86,.24,1)',
                  }}
                >
                  <svg
                    width="14"
                    height="14"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2.5"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    style={{ display: 'block' }}
                  >
                    <polyline points="6 9 12 15 18 9" />
                  </svg>
                </span>
              </button>
              {methodsOpen && (
                <div className={styles.dropdownContent} style={{ marginTop: 24, display: 'flex', flexDirection: 'column', gap: 12 }}>
                  {data.methods.map((m) => (
                    <div key={m.name} style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 24, flexWrap: 'wrap', padding: '20px 22px', borderRadius: 18, background: m.highlight ? 'var(--surf2)' : 'var(--surf3)' }}>
                      <span style={{ display: 'flex', flexDirection: 'column', gap: 5, minWidth: 0 }}>
                        <span style={{ display: 'flex', alignItems: 'center', gap: 9, flexWrap: 'wrap' }}>
                          <span style={{ font: "400 15px 'IBM Plex Sans',sans-serif" }}>{m.name}</span>
                          <span style={{ padding: '4px 10px', borderRadius: 999, background: m.highlight ? 'var(--lime)' : 'var(--line2)', color: m.highlight ? 'var(--onlime)' : 'var(--ink)', font: "400 11.5px 'IBM Plex Mono',monospace" }}>
                            {m.tag}
                          </span>
                        </span>
                        <span style={{ font: "400 13.5px/1.6 'IBM Plex Sans',sans-serif", color: 'var(--ink2)', maxWidth: 720, textWrap: 'pretty' }}>{m.desc}</span>
                      </span>
                      <span style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 3, flex: 'none' }}>
                        <span style={{ font: "400 28px/1.1 'PP Editorial New','Instrument Serif',serif", whiteSpace: 'nowrap' }}>{m.money}</span>
                        <span style={{ font: "400 12.5px 'IBM Plex Mono',monospace", color: 'var(--ink3)' }}>{m.pct}</span>
                      </span>
                    </div>
                  ))}
                  <p style={{ margin: '6px 0 0', font: "400 13.5px/1.65 'IBM Plex Sans',sans-serif", color: 'var(--ink2)', maxWidth: 820, textWrap: 'pretty' }}>
                    Angka yang ditampilkan di bagian atas halaman memakai FHS dengan penyesuaian rata-rata, varian yang diusulkan penelitian
                    ini. Kedua varian FHS menambahkan pemodelan volatilitas bersyarat sehingga lebih peka terhadap perubahan gejolak
                    pasar. Selisih antar metode menunjukkan bahwa hasil perhitungan risiko bergantung pada asumsi yang dipilih.
                  </p>
                </div>
              )}
            </Reveal>

            <Reveal order={4} className={bento.full}>
              <Disclaimer text="Seluruh keluaran platform ini merupakan hasil pemodelan statistik untuk keperluan penelitian akademik. Bukan saran atau rekomendasi investasi." />
            </Reveal>
          </div>
        </div>

      <TipDrawer tip={tip} onClose={() => setTip(null)} />
    </>
  );
}
