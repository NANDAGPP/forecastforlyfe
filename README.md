<div align="center">

<img src="public/logo.png" alt="" width="84">

# Forecastforlyfe

Next-day price forecasts and one-day portfolio risk estimates for BTC/USDT, ETH/USDT, and BNB/USDT

[**Live application**](https://forecatforlyfe-app.vercel.app) &nbsp;·&nbsp; [Results](#results) &nbsp;·&nbsp; [Architecture](#architecture) &nbsp;·&nbsp; [Run locally](#running-locally)

![Next.js 16](https://img.shields.io/badge/Next.js-16-1f2937)
![TypeScript](https://img.shields.io/badge/TypeScript-5-1f2937)
![Python 3.13](https://img.shields.io/badge/Python-3.13-1f2937)
![FastAPI](https://img.shields.io/badge/FastAPI-1f2937)
![PyTorch](https://img.shields.io/badge/PyTorch-2.11-1f2937)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-1f2937)

</div>

I built Forecastforlyfe for my undergraduate thesis in Information Systems at Universitas Negeri Surabaya, Indonesia. It covers the full path from data collection and model training to a deployed web application. The interface is in Indonesian.

In testing, the ensemble model was not significantly more accurate than a naive benchmark. All three Value at Risk (VaR) variants passed the Kupiec test in both evaluation periods, but one of them failed a test for clustered violations. See [Results](#results).

![Dashboard with the forecast and risk estimates](docs/images/dashboard.png)

| Portfolio risk calculator | VaR validation |
| :---: | :---: |
| ![Risk calculator with loss estimates and a return histogram](docs/images/calculator.png) | ![Validation page with Kupiec test results](docs/images/validation.png) |

## Overview

The project has three parts:

1. **Research.** Notebooks that collect data, train the models, and evaluate forecasts and risk estimates on held-out periods.
2. **Batch and API.** A Python service that runs the trained models on new data, stores the results, and serves them over HTTP.
3. **Web interface.** A Next.js application for readers without a quantitative background. It includes a dashboard, a portfolio risk calculator, and pages that show how the models performed in testing.

## Architecture

```mermaid
flowchart LR
    binance[Binance OHLCV] --> batch
    fng[Fear and Greed Index] --> batch
    batch["Daily batch<br/>GitHub Actions"] --> db[("PostgreSQL<br/>Neon")]
    db --> api["FastAPI<br/>Vercel, Singapore"]
    api --> web["Next.js<br/>Vercel"]
    web --> user([Browser])
```

| Component | Design decision |
| --- | --- |
| Daily batch | A scheduled GitHub Actions workflow that requires the `DATABASE_URL` repository secret. It runs outside the API because PyTorch and XGBoost exceed the 500 MB limit for Python functions on Vercel. Each run is saved in a single transaction, so a failed run leaves the previous results intact. |
| API | Reads stored results and does not load the models. Two things happen on request: the portfolio risk calculation and a price refresh from Binance, at most once a minute per instance. |
| Frontend | Forwards data requests to the API through a rewrite, so the browser uses a single origin. If the batch is late, the interface shows the date of the latest available data. |

The same code also runs on a single Linux server with systemd and Nginx. See [`backend/README_SERVER.md`](backend/README_SERVER.md) (in Indonesian).

## Method

**Forecasting.** LSTM, GRU, and XGBoost each predict the next-day percentage price change from 17 features derived from daily OHLCV data and the Crypto Fear and Greed Index. The ensemble weights each model by the inverse of its MAPE over the previous 30 days. The benchmarks are ARIMA(1,0,1) and a naive random walk.

**Risk.** One-day 95% VaR and CVaR are estimated for an equally weighted portfolio over a 250-day window, using three variants:

- historical simulation (HS)
- filtered historical simulation with GARCH(1,1) volatility (FHS)
- FHS with the ensemble's projected return added as drift (FHS + drift)

**Evaluation.** Training data ends on 1 July 2024. The validation period runs from 2 July 2024 to 1 April 2025, and the test period from 2 April to 31 December 2025, with 274 days in each.

## Results

### Forecast accuracy, test period

| Pair | Ensemble MAPE | Naive MAPE | Ensemble directional accuracy |
| --- | ---: | ---: | ---: |
| BTC/USDT | 1.436% | 1.436% | 49.3% |
| ETH/USDT | 2.591% | 2.594% | 51.8% |
| BNB/USDT | 1.825% | 1.832% | 55.8% |

- None of the 15 pairwise comparisons (Diebold-Mariano and Clark-West) shows a significant difference between the ensemble and another model at the 5% level.
- Pooled directional accuracy is 52.3% (n = 822, p = 0.098), which is not distinguishable from chance at the 5% level. BNB/USDT alone gives p = 0.030, without correction for multiple comparisons.

### VaR backtests

A violation is a day on which the portfolio lost more than its VaR limit. With 274 days and a 95% confidence level, about 13.7 violations are expected.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/var-backtest-dark.svg">
  <img src="docs/images/var-backtest-light.svg" alt="Daily portfolio returns in the test period with the VaR limit. Losses exceeded the limit on 14 of 274 days." width="100%">
</picture>

| Variant | Violations, validation | Violations, test | Kupiec | Christoffersen independence |
| --- | ---: | ---: | --- | --- |
| HS | 18 | 11 | Passes both periods | Passes both periods |
| FHS | 18 | 12 | Passes both periods | Passes both periods |
| FHS + drift | 19 | 14 | Passes both periods | Fails in validation (p = 0.029) |

FHS + drift is closest to the expected count in the test period, but its validation violations are clustered. The drift adjustment did not give a consistent improvement across the two periods.

The underlying figures are in [`backend/hasil`](backend/hasil). The chart is drawn from them by [`docs/plot_var_backtest.py`](docs/plot_var_backtest.py).

## Reproducing the paper's figures

The following command recomputes Tables 4 to 7 of the paper from the saved research forecasts and compares each value with the one in the paper. The recorded run checked 224 values and found no differences ([output](backend/hasil/bukti_rumus_artikel.txt)).

```bash
cd backend
python -m skripsi_server.hitung_ulang_artikel
```

This verifies the evaluation and risk calculations. It does not retrain the models.

## Running locally

Requirements: Node.js 24 and Python 3.13. On macOS, XGBoost also needs OpenMP (`brew install libomp`).

**API**

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install --extra-index-url https://download.pytorch.org/whl/cpu \
  -r requirements-kunci.txt -r requirements-server.txt -r requirements-uji.txt
python -m skripsi_server.batch_harian        # downloads data and fills a local SQLite database
uvicorn skripsi_server.api:app --port 8000   # API docs at http://localhost:8000/docs
```

`requirements-kunci.txt` pins the CPU build of PyTorch for Linux and Windows. On macOS, replace `torch==2.11.0+cpu` with `torch==2.11.0`.

**Frontend**, in a second terminal:

```bash
npm install
NEXT_PUBLIC_SAMPLE_MODE=false npm run dev    # http://localhost:3000
```

Without `NEXT_PUBLIC_SAMPLE_MODE=false`, the frontend uses built-in sample data and does not need the API.

**Tests**

```bash
npm test                                     # frontend, Vitest
cd backend && python -m pytest tests         # API, batch, and risk calculations
```

<details>
<summary><b>Environment variables</b></summary>

| Variable | Used by | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | API, batch | PostgreSQL connection string. SQLite is used when it is empty. |
| `API_BACKEND_URL` | Frontend build | Address of the API in production. |
| `NEXT_PUBLIC_SAMPLE_MODE` | Frontend build | Set to `false` to use real data and enable route protection. |
| `SESSION_SECRET` | Frontend | Signs session tokens. Required in production. |
| `SEED_SANDI_SUPER_ADMIN`, `SEED_SANDI_ADMIN`, `SEED_SANDI_USER` | Frontend | Initial account passwords. Random values are generated and logged when they are empty. |

</details>

## Repository structure

| Path | Contents |
| --- | --- |
| `app/`, `components/`, `lib/` | Next.js application |
| `__tests__/` | Frontend tests |
| `backend/skripsi_server/` | API, daily batch, feature engineering, model inference, risk, and evaluation |
| `backend/skrip-skripsi/` | Research notebooks, from data collection to evaluation |
| `backend/model/`, `backend/hasil/` | Trained models and research results |
| `backend/tests/` | Backend tests |
| `.github/workflows/` | Scheduled daily batch |

Code identifiers and comments are in Indonesian. Common terms: *ramalan* (forecast), *risiko* (risk), *bobot* (weight), *kurs* (exchange rate), *hasil* (results), *galat* (error), *uji* (test).

## Limitations

- The models use daily data for three pairs and are not retrained automatically.
- The performance page does not yet show the daily forecast series or the error distribution, because the API does not provide them.
- The admin console is a prototype. Login, sessions, and role-based access work, but batch status, pair management, account management, configuration, the activity log, and the retraining button use placeholder data and are not connected to the API.
- On Vercel, account data is kept in temporary storage and returns to its initial state when an instance restarts.
- Estimates of loss describe historical behaviour. Actual losses can exceed the VaR figure.

## Publication

Pratama, N. G. P., & Utami, A. W. "Cryptocurrency Price Forecasting with A Multi-Model Ensemble and Portfolio Risk Assessment Using Filtered Historical Simulation." *Equivalent: Jurnal Ilmiah Sosial Teknik*, 8(6), 2026. Accepted for publication. The journal is indexed in SINTA 2, Indonesia's national journal accreditation system.

## Disclaimer

This project is academic research. Its outputs are not investment advice.

## Author

Nanda Gustisyah Putra Pratama, [github.com/NANDAGPP](https://github.com/NANDAGPP)
