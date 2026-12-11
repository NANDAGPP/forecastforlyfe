# Forecastforlyfe

A web platform that gives novice crypto traders a next-day price forecast and a daily portfolio loss limit (Value at Risk) for BTC/USDT, ETH/USDT, and BNB/USDT in one place. Built as my undergraduate thesis in Information Systems at Universitas Negeri Surabaya.

**Live demo:** <https://forecatforlyfe-app.vercel.app>

## Paper

The calculation engine implements the method from my paper:

> Pratama, N. G. P., & Utami, A. W. *Cryptocurrency Price Forecasting with A Multi-Model Ensemble and Portfolio Risk Assessment Using Filtered Historical Simulation.* Equivalent: Jurnal Ilmiah Sosial Teknik (SINTA 2). Accepted for Vol. 8 No. 6, 2026.

## How it works

### Forecasting track

- 17 price-level-independent features from daily OHLCV data (Binance) and the Crypto Fear and Greed Index (Alternative.me).
- Three base models (LSTM, GRU, XGBoost) forecast the next-day percentage price change.
- An ensemble combines them with inverse-MAPE weights, recomputed daily from the last 30 days.
- Benchmarks: ARIMA(1,0,1), a naive random walk, and a simple average ensemble.

### Risk track

- Equally weighted portfolio, rebalanced daily, with a 250-day window and 95% confidence.
- Three VaR variants: historical simulation, filtered historical simulation (FHS) with GARCH(1,1), and FHS with the ensemble's return projection added as drift.
- CVaR and maximum drawdown are reported alongside VaR.
- Backtests: Kupiec POF, Christoffersen independence, and conditional coverage. A variant is accepted only if it passes all three.

## Findings

- The ensemble is **not** significantly more accurate than its benchmarks (Diebold-Mariano and Clark-West tests), and behaves almost like a simple average.
- All three VaR variants pass the Kupiec test in both the test and validation periods.
- The drift adjustment does not improve VaR consistently. It is closest to the expected violation rate on the test data, but it fails the Christoffersen tests in the validation period.

## Reproducibility

The server code reproduces every figure in Tables 4 to 7 of the paper from the saved research forecasts (224 values checked, 0 mismatches):

```bash
cd backend
python -m skripsi_server.hitung_ulang_artikel
```

The output is saved in [`backend/hasil/bukti_rumus_artikel.txt`](backend/hasil/bukti_rumus_artikel.txt). [`backend/skripsi_server/evaluasi.py`](backend/skripsi_server/evaluasi.py) maps each equation in the paper to the function that implements it.

## Repository layout

| Path | Contents |
| --- | --- |
| `/` | Next.js frontend (TypeScript): dashboard, risk calculator, model performance, validation, admin pages |
| `backend/skripsi_server` | FastAPI service and daily batch: features, model inference, ensemble, risk, backtests |
| `backend/skrip-skripsi` | Research notebooks: data collection, training, evaluation, risk validation |
| `backend/hasil` | Research results served by the API |
| `backend/deploy` | systemd, Nginx, and PostgreSQL setup for a VPS |

## Running locally

Frontend (Node.js 24):

```bash
npm install
npm run dev
npm test
```

Backend (Python 3.13):

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-kunci.txt -r requirements-server.txt -r requirements-uji.txt
python -m skripsi_server.batch_harian          # daily batch: fetch data, forecast, compute risk
uvicorn skripsi_server.api:app --port 8000     # API
python -m pytest tests
```

Environment variables:

- `SESSION_SECRET` is required in production.
- `SEED_SANDI_SUPER_ADMIN`, `SEED_SANDI_ADMIN`, and `SEED_SANDI_USER` set the initial account passwords. If they are empty, random passwords are generated and printed once in the server log.

VPS deployment is described in [`backend/README_SERVER.md`](backend/README_SERVER.md).

## Hosted deployment

| Part | Where | Notes |
| --- | --- | --- |
| Frontend | Vercel project `forecatforlyfe-app`, <https://forecatforlyfe-app.vercel.app> | Next.js from the repository root. `API_BACKEND_URL` sends the data routes under `/api/*` to the API, and `NEXT_PUBLIC_SAMPLE_MODE=false` turns on real data and route guards. |
| API | Vercel project `forecastforlyfe-api`, <https://forecastforlyfe-api.vercel.app> | FastAPI with root directory `backend/` (`index.py`, `vercel.json`), Singapore region (`sin1`) because Binance blocks some regions with HTTP 451. Only the API libraries are installed (`backend/requirements.txt`). |
| Database | Neon PostgreSQL `forecastforlyfe-db`, Singapore | Created from the Vercel Marketplace. `DATABASE_URL` is injected into the API project. |
| Daily batch | GitHub Actions, [`.github/workflows/batch-harian.yml`](.github/workflows/batch-harian.yml) | Runs at 00:05 UTC. It needs torch and XGBoost, which exceed Vercel's 500 MB Python function limit. Requires the repository secret `DATABASE_URL` (the unpooled Neon URL). |

Both Vercel projects are connected to this repository, so a push to `main` deploys them. The API skips the build when nothing under `backend/` changed (`ignoreCommand` in `backend/vercel.json`).

On Vercel there is no long-running process, so the price ticker refreshes on request (at most once a minute per instance) instead of in a background thread.

## Disclaimer

All outputs are results of statistical modelling for academic research. They are not investment advice.
