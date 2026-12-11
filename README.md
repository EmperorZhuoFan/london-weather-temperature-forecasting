<div align="center">

<img src="frontend/public/img/hero-mild.jpg" alt="London skyline on a mild day" width="100%" />

# Mizzle

### London weather forecasting with a machine-learning model, end to end

Predicts London's daily mean temperature from the conditions you enter, then turns
the forecast into a themed report with activity ideas and a golf recommendation.

[**Live demo**](https://emperorzhuofan.github.io/london-weather-temperature-forecasting/) &nbsp;·&nbsp;
[How it works](#how-it-works) &nbsp;·&nbsp;
[Quick start](#quick-start) &nbsp;·&nbsp;
[API](#api) &nbsp;·&nbsp;
[MLOps](#mlops)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.142-009688?logo=fastapi&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-1.8-F7931E?logo=scikitlearn&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![Vite](https://img.shields.io/badge/Vite-8-646CFF?logo=vite&logoColor=white)
![MLflow](https://img.shields.io/badge/MLflow-3.16-0194E2?logo=mlflow&logoColor=white)
![DVC](https://img.shields.io/badge/DVC-pipeline-13ADC7?logo=dvc&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

</div>

---

## At a glance

<table>
  <tr>
    <td align="center"><h3>0.873</h3>R² on held-out data</td>
    <td align="center"><h3>1.55 °C</h3>Mean absolute error</td>
    <td align="center"><h3>2.01 °C</h3>RMSE</td>
    <td align="center"><h3>5</h3>Weather themes</td>
  </tr>
</table>

- **Forecast from your own conditions.** Enter cloud cover, sunshine, radiation, rainfall, pressure and snow depth for any date.
- **Honest uncertainty.** Every prediction comes with a range based on validation error, not just a single number.
- **The interface follows the weather.** The app changes its colours, photos and copy to match one of five weather categories.
- **Plans, not just numbers.** Suggests weather-appropriate activities and recommends golf for the day.
- **Built like a production service.** Reproducible DVC pipeline, MLflow tracking and a model registry, Evidently drift reports, and a prediction feedback loop.

## Five weather themes

<table>
  <tr>
    <td align="center" width="20%"><img src="frontend/public/img/hero-hot.jpg" alt="Hot" /><br /><b>Hot</b><br /><sub>≥ 23 °C</sub></td>
    <td align="center" width="20%"><img src="frontend/public/img/hero-mild.jpg" alt="Mild" /><br /><b>Mild</b><br /><sub>Light cloud, little rain</sub></td>
    <td align="center" width="20%"><img src="frontend/public/img/hero-cloudy.jpg" alt="Cloudy" /><br /><b>Cloudy</b><br /><sub>≥ 6 oktas</sub></td>
    <td align="center" width="20%"><img src="frontend/public/img/hero-rainy.jpg" alt="Rainy" /><br /><b>Rainy</b><br /><sub>≥ 1.5 mm rain</sub></td>
    <td align="center" width="20%"><img src="frontend/public/img/hero-cold.jpg" alt="Cold" /><br /><b>Cold</b><br /><sub>≤ 6 °C or snow</sub></td>
  </tr>
</table>

The API classifies each prediction with transparent rules, and the response explains which rule fired.

## How it works

```mermaid
flowchart LR
    U([User]) --> FE["React + Vite frontend<br/>mobile-first UI"]
    FE -- "POST /api/predict" --> API["FastAPI service"]
    API --> M["Linear regression<br/>trained at startup"]
    D[("london_weather.csv")] --> M
    API --> DB[("SQLite<br/>predictions + feedback")]
    DB --> MON["Evidently monitoring<br/>+ production metrics"]
```

1. When the API starts, it trains the linear-regression pipeline from `data/raw/london_weather.csv`, so no saved model file is needed.
2. Temperature lag features come from the dataset's history. For dates after the dataset ends (2020), the model uses averages for the same calendar days in earlier years.
3. Each prediction is stored with a stable model identifier, so it can later be matched against the observed temperature.

## Model performance

Chronological train/test split (80/20), from `artifacts/evaluation/evaluation_results.csv`:

| Model | MAE (°C) | RMSE (°C) | R² |
|---|---:|---:|---:|
| Baseline (median) | 4.75 | 5.72 | −0.02 |
| **Linear regression** (deployed) | **1.55** | **2.01** | **0.873** |
| Decision tree (max depth 5) | 1.58 | 2.01 | 0.874 |

The decision tree scores about the same, but linear regression is deployed because it is simpler, easier to interpret and more stable.

## Quick start

### Option A: Docker

```bash
docker compose up --build -d
```

Open **http://localhost:8443**. Nginx forwards `/api/` to the backend container, and Compose waits for the API health check before starting the frontend.

### Option B: Run locally

**1. Start the API** (from the repository root):

```bash
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.src.api:app --host 0.0.0.0 --port 8001
```

**2. Start the frontend** (in a second terminal):

```bash
cd frontend
pnpm install
pnpm dev -- --host 0.0.0.0
```

Open **http://localhost:8443**. Vite forwards `/api` requests to port 8001. To try it on a phone on the same Wi-Fi, open `http://<computer-ip>:8443`.

> [!NOTE]
> The API listens on **8001** when run locally and **8000** inside Docker. The frontend is always on **8443**.

## API

Interactive docs are at `http://localhost:8001/docs` once the API is running.

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Health check |
| `POST` | `/api/predict` | Predict mean temperature, range and weather category |
| `POST` | `/api/feedback` | Record the observed temperature for a past prediction |
| `GET` | `/api/monitoring/runs` | List monitoring pipeline runs |
| `GET` | `/api/monitoring/production-performance` | Metrics from labelled predictions for one model version |

<details>
<summary><b>Example prediction request</b></summary>

```json
POST /api/predict
{
  "date": "2026-07-22",
  "inputs": {
    "cloud": 1,
    "sunshine": 12,
    "radiation": 280,
    "precip": 0,
    "pressure": 1022,
    "snow": 0
  }
}
```

The response includes the predicted mean temperature, a `low`/`high` range, the weather `category` and the `rule` that chose it, plus `prediction_id`, `predicted_at` and `model_version` for feedback.

</details>

## MLOps

| Stage | Tooling | Command |
|---|---|---|
| Reproducible training | DVC (`dvc.yaml`, `params.yaml`) | `dvc repro` |
| Training pipeline | scikit-learn | `python -m backend.src.training.pipeline` |
| Experiment tracking and registry | MLflow (`mlflow.db`) | Results in `artifacts/mlflow_tracking/` |
| Drift and performance monitoring | Evidently | `python -m backend.src.monitoring.pipeline` |
| Monitoring dashboard | Evidently UI | `python -m backend.src.monitoring.ui` (opens at :8050) |
| Prediction feedback | FastAPI + SQLite | `POST /api/feedback` |
| Tests | pytest + GitHub Actions | `python -m pytest` |

Monitoring thresholds live in `backend/src/monitoring/thresholds.yaml`. If a metric crosses a threshold, the pipeline flags it for review; it does not treat it as an incident.

See **[docs/monitoring.md](docs/monitoring.md)** for the full monitoring, feedback, scheduling and troubleshooting guide.

## Configuration

| Variable | Used by | Default | Purpose |
|---|---|---|---|
| `VITE_API_URL` | Frontend build | Same origin | Base URL of an API hosted elsewhere |
| `VITE_BASE_PATH` | Frontend build | `/` | Base path for hosting under a subpath |
| `CORS_ORIGINS` | API | GitHub Pages origin | Comma-separated allowed browser origins |
| `MONITORING_DB_PATH` | API, monitoring | Local SQLite file | Where predictions and feedback are stored |
| `FRONTEND_PORT` / `BACKEND_PORT` | Docker Compose | `8443` / `8000` | Ports on your machine |

## Deployment

The **Deploy frontend to GitHub Pages** workflow publishes the frontend on every push to `main` that changes `frontend/`. It reads the repository variable `VITE_API_URL` (**Settings → Secrets and variables → Actions → Variables**) as the public HTTPS API address.

<details>
<summary><b>Demo the API from a laptop with a Cloudflare tunnel</b></summary>

1. Start the API on port 8001.
2. Run `cloudflared tunnel --url http://127.0.0.1:8001`.
3. Set `VITE_API_URL` to the `trycloudflare.com` URL it prints, then re-run the Pages workflow.

Quick-tunnel URLs change every time you restart, and predictions only work while the laptop and tunnel are running.

</details>

## Project structure

```text
.
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── src/
│       ├── api.py            # FastAPI app and prediction service
│       ├── analysis/         # Exploratory data analysis
│       ├── data/             # Loading and preparation
│       ├── features/         # Feature engineering (temperature lags)
│       ├── training/         # Training pipeline
│       ├── evaluation/       # Model evaluation
│       ├── mlops/            # MLflow tracking and registry
│       └── monitoring/       # Evidently reports, thresholds, feedback store
├── frontend/                 # React 19 + Vite + Tailwind CSS v4
├── data/                     # Raw and processed datasets (DVC)
├── artifacts/                # Evaluation results and MLflow artefacts
├── tests/                    # pytest suite
├── docs/                     # Monitoring guide and project report
├── dvc.yaml · params.yaml    # Reproducible pipeline
└── compose.yaml              # Two-container Docker setup
```

## Limitations

- The historical dataset ends in **2020**, and the app does not fetch live weather.
- `/api/feedback` has **no authentication**, so don't expose it publicly without adding it.
- The Docker setup has **no persistent volume** for the SQLite database.
- This is a portfolio and learning project, not a production forecasting service.

<div align="center">

---

<img src="docs/london-weather-qr.png" alt="QR code for the live demo" width="140" />

<sub>Scan to open the demo on your phone</sub>

</div>
