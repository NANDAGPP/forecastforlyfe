import type { NextConfig } from "next";

// Khusus pengembangan lokal (next dev): di VPS, Nginx meneruskan /api/ ke FastAPI.
// Di laptop tidak ada Nginx, jadi /api/* yang tidak punya route Next.js
// (prediksi, harga, risiko, sentimen, performa, validasi) diteruskan ke FastAPI.
// Rewrite "fallback" dicek paling akhir, sehingga /api/auth, /api/admin, dan
// /api/super tetap ditangani Next.js. Build produksi tidak memakai rewrite ini.
const API_LOKAL = process.env.API_LOKAL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  async rewrites() {
    if (process.env.NODE_ENV === "production") return [];
    return {
      beforeFiles: [],
      afterFiles: [],
      fallback: [{ source: "/api/:path*", destination: `${API_LOKAL}/api/:path*` }],
    };
  },
};

export default nextConfig;
