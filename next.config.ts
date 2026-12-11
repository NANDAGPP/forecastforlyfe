import type { NextConfig } from "next";

// /api/* yang tidak punya route Next.js (prediksi, harga, risiko, sentimen, performa,
// validasi) diteruskan ke FastAPI. Rewrite "fallback" dicek paling akhir, sehingga
// /api/auth, /api/admin, dan /api/super tetap ditangani Next.js.
//
// - Vercel: API_BACKEND_URL=https://forecastforlyfe-api.vercel.app (dibaca saat build)
// - Laptop (next dev): bawaan http://127.0.0.1:8000, bisa diganti dengan API_LOKAL
// - VPS: API_BACKEND_URL dikosongkan, karena Nginx yang meneruskan /api/ ke FastAPI
const API_BACKEND =
  process.env.API_BACKEND_URL ||
  (process.env.NODE_ENV === "production" ? "" : process.env.API_LOKAL || "http://127.0.0.1:8000");

const nextConfig: NextConfig = {
  async rewrites() {
    if (!API_BACKEND) return [];
    return {
      beforeFiles: [],
      afterFiles: [],
      fallback: [{ source: "/api/:path*", destination: `${API_BACKEND.replace(/\/+$/, "")}/api/:path*` }],
    };
  },
};

export default nextConfig;
